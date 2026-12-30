"""Command line: ``r1 asm``, ``r1 disasm``, ``r1 run``, ``r1 panel``, and
``r1 genie``.
"""

from __future__ import annotations

import argparse
import contextlib
import secrets
import signal
import sys
import threading
import webbrowser
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

from . import asm, isa, octfile, tapefile
from .contour import prepare_demo as prepare_contour_demo
from .cpu import Halt, Machine
from .devices import MagTape, self_loading_tape
from .era import Era
from .genie import Dialect, GenieError, dialect_for_era, objfile
from .genie.compiler import compile_file
from .genie.reconstruction import DOCS_PAGE, note
from .genie.run import default_entry, entry_name, prepare_1967
from .genie.run import run as run_genie
from .panel.runner import QueueFull, Runner
from .panel.server import PanelServer, serve, tape_from_listing
from .panel.state import PanelState
from .scope import FORMATS, Scope, write_frames
from .scope_format import prepare_demo as prepare_text_demo
from .spirel import Spirel
from .stereo import prepare_demo as prepare_stereo_demo
from .word import to_octal

if TYPE_CHECKING:
    from collections.abc import Sequence


def assemble(
    path: str, output: str | None, *, symbols: bool, ap2: bool = False
) -> int:
    """Assemble an AP1 source file into a listing (``.oct``).

    Parameters
    ----------
    path
        Path of the source file.
    output
        File to write the listing to; `None` means standard output.
    symbols
        Whether to print the symbol table after the listing.
    ap2
        Whether the source is AP2 even without the ``.ap2`` suffix.

    Returns
    -------
    int
        Exit status: 1 if the source has an error.
    """
    try:
        prog = asm.assemble_file(path, ap2=True if ap2 else None)
    except asm.AssemblyError as exc:
        print(f"{path}: {exc}", file=sys.stderr)
        return 1
    text = prog.listing()
    if output is None:
        print(text, end="")
    else:
        Path(output).write_text(text)
    if symbols:
        for sym in sorted(prog.symbols.values(), key=lambda s: s.name):
            if sym.name[0] in "%=":
                continue
            kind = "relative" if sym.relocatable else "absolute"
            print(f"{sym.name:<8} {sym.value & 0o77777:05o}  {kind}")
    return 0


def disasm(path: str) -> int:
    """Print the disassembly of every word in a listing.

    Parameters
    ----------
    path
        Path of a transcribed listing (``.oct``).

    Returns
    -------
    int
        Exit status.
    """
    for addr, word in sorted(octfile.load(path).items()):
        print(f"{addr:05o}  {to_octal(word)}  {isa.disassemble(word)}")
    return 0


class TapeMount(NamedTuple):
    """A ``--mag-tape UNIT=PATH[:ro]`` option."""

    unit: int
    path: Path
    read_only: bool


def parse_mag_tape(spec: str) -> TapeMount:
    """Parse ``UNIT=PATH`` or ``UNIT=PATH:ro`` (units 0-3).

    Raises
    ------
    argparse.ArgumentTypeError
        If the unit is not 0-3 or the path is missing.
    """
    unit_text, sep, path_text = spec.partition("=")
    read_only = path_text.endswith(":ro")
    if read_only:
        path_text = path_text[: -len(":ro")]
    if not sep or unit_text not in {"0", "1", "2", "3"} or not path_text:
        msg = f"{spec!r}: use UNIT=PATH or UNIT=PATH:ro, with UNIT 0-3"
        raise argparse.ArgumentTypeError(msg)
    return TapeMount(int(unit_text), Path(path_text), read_only)


class ScopeOutput(NamedTuple):
    """Where ``--scope`` writes the scope's frames, and in what formats."""

    directory: Path
    formats: tuple[str, ...]


def parse_scope_formats(spec: str) -> tuple[str, ...]:
    """Parse ``--scope-format``: ``svg``, ``png`` or both, comma separated.

    Raises
    ------
    argparse.ArgumentTypeError
        If a format is not one of `scope.FORMATS`, or none is given.
    """
    kinds = tuple(dict.fromkeys(k.strip() for k in spec.split(",")))
    if not kinds or any(k not in FORMATS for k in kinds):
        msg = f"{spec!r}: use svg, png or svg,png"
        raise argparse.ArgumentTypeError(msg)
    return kinds


def _write_scope(scope: Scope, output: ScopeOutput | None) -> None:
    """Write the scope's frames for ``--scope``, and say how many."""
    if output is None:
        return
    write_frames(scope, output.directory, output.formats)
    n = len(scope.frames())
    print(
        f"{output.directory}: {n} scope frame{'' if n == 1 else 's'}",
        file=sys.stderr,
    )


def _mount_tapes(m: Machine, mounts: list[TapeMount]) -> None:
    """Mount each tape file on its unit; a missing file is a blank tape."""
    for mount in mounts:
        tape = tapefile.load(mount.path) if mount.path.exists() else MagTape()
        tape.not_write = mount.read_only
        m.mount_mag_tape(mount.unit, tape)


def _save_tapes(m: Machine, mounts: list[TapeMount]) -> None:
    """Write back each tape that was not mounted read-only."""
    for mount in mounts:
        if not mount.read_only:
            tapefile.save(m.mag_tapes[mount.unit], mount.path)


def _listing_tape(words: dict[int, int]) -> list[int]:
    """Return the self-loading tape ``r1 run`` makes from a listing."""
    origin, block = octfile.contiguous(words)
    return self_loading_tape(origin, block, block[-1])


def run(
    path: str,
    start: int | None,
    steps: int,
    *,
    trace: bool,
    era: Era | None = None,
    mag_tapes: list[TapeMount] | None = None,
    scope: ScopeOutput | None = None,
) -> int:
    """Load a listing, run it, and print the final state and output.

    Parameters
    ----------
    path
        Path of a transcribed listing (``.oct``).
    start
        Address to start at. If `None`, a self-loading paper tape is built
        from the listing (whose last word must be the start order) and
        booted with the console LOAD switch.
    steps
        Maximum number of orders to obey.
    trace
        Whether to print a trace of every order obeyed.
    era
        Era whose machine to emulate (see `r1_emulator.era.Era`); `None`
        for the most compatible superset.
    mag_tapes
        Tape files to mount. A missing file mounts a blank tape. After the
        run each tape not mounted read-only is written back to its file.
    scope
        Where to write the scope's frames after the run (``--scope``);
        `None` to write none.

    Returns
    -------
    int
        Exit status.
    """
    words = octfile.load(path)
    m = Machine(era=era)
    mounts = mag_tapes or []
    _mount_tapes(m, mounts)
    if trace:
        m.trace = []
    if start is None:
        m.reader.mount(_listing_tape(words))
        m.load_paper_tape()
    else:
        for addr, word in words.items():
            m.mem[addr] = word
        m.start(start)
    halt = m.run(steps)
    _save_tapes(m, mounts)
    if m.trace:
        print("\n".join(m.trace))
    print(f"halted: {halt.value} {m.halt_detail}".rstrip())
    print(m.registers())
    for line in m.typewriter:
        print(f"typewriter: {line}")
    for line in m.printer.lines:
        print(f"printer: {line}")
    _write_scope(m.scope, scope)
    return 0


def genie(
    paths: list[str],
    *,
    era: Era | None,
    run: bool,
    entry: str | None,
    data: str | None,
    steps: int,
    scope: ScopeOutput | None = None,
    typewriter: str | None = None,
) -> int:
    """Compile GENIE files and, with RUN, run them.

    Each FILE is compiled on its own, and ``FILE.ap1`` (the generated
    assembly) and ``FILE.oct`` (the assembled programs) are written beside
    it.  The compiler's comments go to standard error.

    Parameters
    ----------
    paths
        GENIE source files.
    era
        Era whose GENIE to compile (``1963`` for 1964 GENIE); `None` for
        the superset, which is 1967 GENIE.
    run
        Whether to run the programs of every file, printing the printer's
        lines on standard output.
    entry
        Program the run tape executes, in its source or AP1 spelling (see
        ``genie.run.entry_name``); `None` for ``genie.run.default_entry``.
    data
        File whose text is typed as Flexowriter frames after the run tape,
        for DATA; `None` for none.
    steps
        Maximum number of orders to obey.
    scope
        Where to write the scope's frames after the run (``--scope``);
        `None` to write none.
    typewriter
        File whose lines are typed at the console typewriter, each ended
        by a carriage return (``--typewriter``); `None` to ask at the
        terminal, if standard input is one (planner's call 127).

    Returns
    -------
    int
        Exit status: 1 for an error in a file or the data, a refused era,
        or a run that does not end normally.
    """
    try:
        dialect = dialect_for_era(era)
        programs = _compile_genie(paths, dialect)
    except ValueError as exc:  # GenieError is a ValueError
        print(exc, file=sys.stderr)
        return 1
    if not run:
        return 0
    return _genie_run(
        programs,
        entry,
        data,
        steps,
        dialect=dialect,
        era=era,
        scope=scope,
        typewriter=typewriter,
    )


def _compile_genie(
    paths: Sequence[str], dialect: Dialect
) -> list[objfile.CompiledProgram]:
    """Compile each of PATHS on its own, writing ``.ap1`` and ``.oct``
    files beside it and the comments to standard error, for ``r1 genie``
    and ``r1 panel``; return the programs of all of them.

    Raises
    ------
    ValueError
        At the first file that cannot be read or compiled, with the
        message to print: the path, then the error (a `GenieError` with
        no line is about no one file and has no path).
    """
    programs: list[objfile.CompiledProgram] = []
    for path in paths:
        try:
            compiled = compile_file(path, dialect)
        except (ValueError, OSError) as exc:  # GenieError is a ValueError
            if isinstance(exc, GenieError) and not exc.line:
                raise ValueError(str(exc)) from exc
            raise ValueError(f"{path}: {exc}") from exc
        for comment in compiled.comments:
            print(f"{path}: {comment}", file=sys.stderr)
        Path(path).with_suffix(".ap1").write_text(compiled.ap1)
        Path(path).with_suffix(".oct").write_text(
            objfile.dumps(compiled.programs)
        )
        programs += compiled.programs
    return programs


def _typewriter_keys(path: str | None) -> str:
    """Return the keys ``--typewriter PATH`` types: each line, then a
    carriage return (planner's call 127).
    """
    if path is None:
        return ""
    return "".join(f"{line}\n" for line in Path(path).read_text().splitlines())


def _terminal_prompt() -> str | None:
    """Ask at the terminal for a line SAMPLE waits for; `None` if standard
    input is not a terminal or has ended (planner's call 130).
    """
    if not sys.stdin.isatty():
        return None
    print(
        "r1: the typewriter's blue light is on; type a line", file=sys.stderr
    )
    try:
        return input()
    except EOFError:
        return None


def _echo(line: str) -> None:
    """Print a line shown on the scope or typed, as it comes (call 132)."""
    print(line, flush=True)


def _genie_run(
    programs: list[objfile.CompiledProgram],
    entry: str | None,
    data: str | None,
    steps: int,
    *,
    dialect: Dialect,
    era: Era | None,
    scope: ScopeOutput | None = None,
    typewriter: str | None = None,
) -> int:
    """Run compiled PROGRAMS for ``r1 genie``; return the exit status.

    1964 GENIE runs under the 1964 Genie SPIREL on the 8K machine, 1967
    GENIE under the 1968 SPIREL on ERA's machine (`genie.run.run`).

    Each error is labelled by what failed: ``--entry NAME`` for a name
    that is no program's, the data path for the data.  A run that ends
    normally but leaves some of the data unread fails too.  A run that
    used reconstructed parts ends with `genie.reconstruction.note`'s line
    on standard error, after everything else (planner's call 114).
    """
    try:
        name = (
            default_entry(programs)
            if entry is None
            else entry_name(programs, entry)
        )
    except ValueError as exc:
        label = "" if entry is None else f"--entry {entry}: "
        print(f"{label}{exc}", file=sys.stderr)
        return 1
    try:
        keys = _typewriter_keys(typewriter)
    except OSError as exc:
        print(f"{typewriter}: {exc}", file=sys.stderr)
        return 1
    try:
        text = "" if data is None else Path(data).read_text()
        result = run_genie(
            programs,
            dialect,
            entry=name,
            data=text,
            steps=steps,
            era=era,
            keys=keys,
            prompt=_terminal_prompt if typewriter is None else None,
            on_text=_echo,
        )
    except (OSError, ValueError) as exc:  # only the data can fail here
        print(f"{data}: {exc}", file=sys.stderr)
        return 1
    for line in result.printer:
        print(line)
    _write_scope(result.spirel.machine.scope, scope)
    status = 0
    if result.halt is not Halt.HTR or result.detail:
        print(
            f"halted: {result.halt.value} {result.detail}".rstrip(),
            file=sys.stderr,
        )
        status = 1
    elif result.unread_data:
        print(
            f"{data}: the run ended before reading all of the data",
            file=sys.stderr,
        )
        status = 1
    if result.reconstructions:  # planner's call 114
        print(note(result.reconstructions), file=sys.stderr)
    return status


def parse_listen(spec: str) -> tuple[str, int]:
    """Parse ``HOST:PORT`` or ``:PORT`` (host 127.0.0.1) for ``--listen``.

    ``HOST`` may be an IPv6 address in brackets; port 0 means a free port.

    Raises
    ------
    argparse.ArgumentTypeError
        If there is no port or it is not 0-65535.
    """
    host, sep, port_text = spec.rpartition(":")
    host = host.removeprefix("[").removesuffix("]") or "127.0.0.1"
    if not sep or not port_text.isdecimal() or int(port_text) > 65535:
        msg = f"{spec!r}: use HOST:PORT or :PORT, with PORT 0-65535"
        raise argparse.ArgumentTypeError(msg)
    return host, int(port_text)


def build_panel(
    path: str | Sequence[str] | None,
    *,
    era: Era | None = None,
    mag_tapes: list[TapeMount] | None = None,
    listen: tuple[str, int] = ("127.0.0.1", 0),
    certfile: str | None = None,
    keyfile: str | None = None,
    access_key: str | None = None,
    entry: str | None = None,
    data: str | None = None,
    typewriter: str | None = None,
    demo: str | None = None,
) -> tuple[Runner, PanelServer]:
    """Build the machine, its runner and the bound server for ``r1 panel``.

    Nothing is started. The machine is off, any mag tapes are mounted and
    the listing, if one is given, waits in the reader (it is not loaded).

    GENIE source (``.genie`` files) is compiled as ``r1 genie`` compiles
    it, and the programs are loaded under the 1968 SPIREL
    (`genie.run.prepare_1967`).  The machine is then on and stopped, with
    CC at SPIREL's reader (21) and the run tape and DATA in the reader, so
    CONTINUE runs the program (planner's call 133).  It starts on, since
    switching on clears the registers SPIREL set up.

    Parameters
    ----------
    path
        Listing (``.oct``) to place in the reader, GENIE source files, or
        `None`.  One path is one file.
    era
        Era whose machine to emulate; `None` for the superset.  GENIE
        source is 1967 GENIE, so not 1963 (1964 GENIE has no ACCEPT or
        DISPLAY), 1961 or 1962.
    mag_tapes
        Tape files to mount, as for `run`.
    listen
        Host and port to bind; port 0 picks a free one.
    certfile, keyfile
        PEM files to serve HTTPS, both or neither.
    access_key
        Key that requests must carry, or `None` for open access.
    entry, data, typewriter
        For GENIE source, as for ``r1 genie --run``: the program to run,
        a file of text for DATA and a file of lines typed ahead at the
        typewriter.
    demo
        A prepared machine to start instead of a file, one of `DEMOS`
        (planner's call 153): on and stopped, with CC at its driver, so
        CONTINUE runs it.

    Returns
    -------
    tuple
        The runner (not started) and the server (not serving).

    Raises
    ------
    ValueError
        If a file cannot be read or compiled, the era has no 1967 GENIE,
        or ENTRY, DATA or TYPEWRITER are given without GENIE source.
    """
    paths = [path] if isinstance(path, str) else list(path or [])
    if demo is not None:
        if paths or (entry, data, typewriter) != (None, None, None):
            msg = "--demo takes no files, --entry, --data or --typewriter"
            raise ValueError(msg)
        runner = _demo_panel(demo, era=era)
        _mount_tapes(runner.machine, mag_tapes or [])
    elif paths and all(p.endswith(".genie") for p in paths):
        runner = _genie_panel(
            paths, era=era, entry=entry, data=data, typewriter=typewriter
        )
        _mount_tapes(runner.machine, mag_tapes or [])
    else:
        if len(paths) > 1 or any(p.endswith(".genie") for p in paths):
            msg = "give one listing (.oct), or GENIE source (.genie) only"
            raise ValueError(msg)
        if (entry, data, typewriter) != (None, None, None):
            msg = "--entry, --data and --typewriter are for GENIE source"
            raise ValueError(msg)
        m = Machine(era=era)
        _mount_tapes(m, mag_tapes or [])
        runner = Runner(m, PanelState())
        if paths:
            runner.place_tape(tape_from_listing(Path(paths[0]).read_text()))
    server = serve(
        runner,
        *listen,
        certfile=certfile,
        keyfile=keyfile,
        access_key=access_key,
    )
    return runner, server


DEMOS = {
    "stereo": prepare_stereo_demo,
    "contour": prepare_contour_demo,
    "text": prepare_text_demo,
}
"""The prepared machines ``r1 panel --demo`` starts, each with what sets it
up under a `Spirel` and returns its driver's address."""


def _demo_panel(demo: str, *, era: Era | None) -> Runner:
    """Prepare DEMO for `build_panel`; return the runner.

    stereo: *224 STEREO PLOT on `stereo.demo_rows`, under the library
    harness (planner's calls 153 and 157).  contour: *225 SCOPE CONTOUR
    PLOT on the same surface (planner's call 162).  text: *244 SCOPE
    FORMAT READ reading a typed tape and *245 SCOPE FORMAT PLOT drawing
    it (the user's ruling, 2026-12-29).  The machine is on and
    stopped, FETCH primed, CC at the driver's ``TSR``.
    """
    if demo not in DEMOS:
        msg = f"unknown demo {demo!r}: choose from {', '.join(DEMOS)}"
        raise ValueError(msg)
    m = Machine(era=era)
    if not m.rules.has_scope:
        msg = f"--era {int(era or 0)}: the machine had no scope before 1963"
        raise ValueError(msg)
    s = Spirel(m)
    start = DEMOS[demo](s)

    def stop_note() -> str:
        if not s.reconstructions_used:
            return ""
        names = ", ".join(sorted(s.reconstructions_used))
        return (
            f"r1 panel --demo {demo}: this run used reconstructed parts: "
            f"{names} (see {DOCS_PAGE})"
        )

    runner = Runner(m, PanelState(power=True), stop_note=stop_note)
    m.reset()  # stopped, FETCH primed: CONTINUE starts at CC
    m.b[0] = start
    return runner


def _genie_panel(
    paths: list[str],
    *,
    era: Era | None,
    entry: str | None,
    data: str | None,
    typewriter: str | None,
) -> Runner:
    """Compile and load GENIE PATHS for `build_panel`; return the runner.

    The runner keeps the layout alive, and its stop note is the
    reconstruction note of the run so far (planner's calls 114 and 133).
    """
    if era == Era.Y1963:
        msg = (
            "--era 1963: the panel runs 1967 GENIE, and 1964 GENIE has no "
            "ACCEPT or DISPLAY; run it with r1 genie --run"
        )
        raise ValueError(msg)
    programs = _compile_genie(paths, dialect_for_era(era))
    name = None if entry is None else entry_name(programs, entry)
    prepared = prepare_1967(
        programs,
        entry=name,
        data="" if data is None else Path(data).read_text(),
        era=era,
        keys=_typewriter_keys(typewriter),
    )
    s = prepared.spirel

    def stop_note() -> str:
        used = s.reconstructions_used
        return note(used) if used else ""

    m = s.machine
    runner = Runner(m, PanelState(power=True), stop_note=stop_note)
    m.reset()  # stopped, FETCH primed: CONTINUE starts at CC
    m.b[0] = s.reader
    runner.place_tape(prepared.frames)
    return runner


def panel(
    path: str | Sequence[str] | None,
    *,
    era: Era | None = None,
    mag_tapes: list[TapeMount] | None = None,
    listen: tuple[str, int] = ("127.0.0.1", 0),
    certfile: str | None = None,
    keyfile: str | None = None,
    access_key: str | None = None,
    open_browser: bool = True,
    stop: threading.Event | None = None,
    entry: str | None = None,
    data: str | None = None,
    typewriter: str | None = None,
    demo: str | None = None,
) -> int:
    """Serve the front panel until stopped, then save the mag tapes.

    Parameters
    ----------
    path, era, mag_tapes, listen, certfile, keyfile, access_key
        As for `build_panel`.
    entry, data, typewriter, demo
        As for `build_panel`.
    open_browser
        Whether to open the URL in the default browser.
    stop
        Event that ends the run; `None` means a private one, so only
        Ctrl-C or SIGTERM ends it.

    Returns
    -------
    int
        Exit status: 1 if the listing, the GENIE source or the server
        could not be set up.
    """
    stop = threading.Event() if stop is None else stop
    mounts = mag_tapes or []
    try:
        runner, server = build_panel(
            path,
            era=era,
            mag_tapes=mounts,
            listen=listen,
            certfile=certfile,
            keyfile=keyfile,
            access_key=access_key,
            entry=entry,
            data=data,
            typewriter=typewriter,
            demo=demo,
        )
    except (OSError, ValueError, QueueFull) as exc:
        print(f"r1 panel: {exc}", file=sys.stderr)
        return 1
    server_thread = threading.Thread(
        target=server.serve_forever, name="r1-panel-server", daemon=True
    )
    # SIGTERM (systemd, kill, docker stop) ends the run as Ctrl-C does,
    # saving the tapes; only the main thread may set a handler.
    on_main = threading.current_thread() is threading.main_thread()
    previous = (
        signal.signal(signal.SIGTERM, lambda *_: stop.set())
        if on_main
        else None
    )
    try:
        print(f"R1 front panel at {server.url}", flush=True)
        runner.start()
        server_thread.start()
        if open_browser:
            with contextlib.suppress(Exception):
                webbrowser.open(server.url)
        stop.wait()
    except KeyboardInterrupt:
        pass
    finally:
        if server_thread.is_alive():
            server.shutdown()
        server.server_close()
        if runner.is_alive():
            runner.stop()
            runner.join()
        if server_thread.is_alive():
            server_thread.join()
        _save_tapes(runner.machine, mounts)
        if on_main:
            signal.signal(signal.SIGTERM, previous)
    line = runner.stop_note() if runner.stop_note is not None else ""
    if line:  # planner's calls 114 and 133
        print(line, file=sys.stderr)
    return 0


def _add_scope_options(parser: argparse.ArgumentParser) -> None:
    """Add ``--scope`` and ``--scope-format`` to PARSER."""
    parser.add_argument(
        "--scope",
        metavar="DIR",
        help="write each frame the display scope shows (PLT, ADV) as a "
        "picture in DIR: frame-0001.svg and so on",
    )
    parser.add_argument(
        "--scope-format",
        type=parse_scope_formats,
        default=("svg",),
        metavar="FORMATS",
        help="picture formats for --scope: svg (the default), png, or svg,png",
    )


def _add_typewriter_option(parser: argparse.ArgumentParser) -> None:
    """Add ``--typewriter`` to PARSER."""
    parser.add_argument(
        "--typewriter",
        metavar="PATH",
        help="lines typed at the console typewriter for SAMPLE and ACCEPT, "
        "each ended by a carriage return; default: ask at the terminal",
    )


def _check_typewriter(
    p: argparse.ArgumentParser, args: argparse.Namespace
) -> None:
    """Exit if ``r1 genie``'s ``--typewriter`` is given without ``--run``."""
    if args.cmd == "genie" and args.typewriter is not None and not args.run:
        p.error("--typewriter needs --run")


def _scope_output(
    p: argparse.ArgumentParser, args: argparse.Namespace
) -> ScopeOutput | None:
    """Return ``--scope``'s output, or `None`; exit if it, or
    ``--typewriter``, cannot be used.
    """
    _check_typewriter(p, args)
    if getattr(args, "scope", None) is None:
        return None
    if args.cmd == "genie" and not args.run:
        p.error("--scope needs --run")
    return ScopeOutput(Path(args.scope), args.scope_format)


def _add_panel_parser(sub: Any) -> None:
    """Add ``r1 panel`` and its options to the subparsers SUB."""
    pn = sub.add_parser("panel", help="operate the R1 from a web browser")
    pn.add_argument(
        "file",
        nargs="*",
        help="listing (.oct) to put in the reader, or 1967 GENIE source "
        "(.genie) to compile and load under SPIREL, ready to run",
    )
    pn.add_argument(
        "--era",
        type=int,
        choices=[int(e) for e in Era],
        metavar="YEAR",
        help="emulate the machine as it was in YEAR (as for r1 run)",
    )
    pn.add_argument(
        "--mag-tape",
        type=parse_mag_tape,
        action="append",
        default=[],
        metavar="UNIT=PATH[:ro]",
        help="mount a tape file on unit 0-3 (as for r1 run); saved on exit "
        "unless :ro",
    )
    pn.add_argument(
        "--listen",
        type=parse_listen,
        default=("127.0.0.1", 0),
        metavar="HOST:PORT",
        help="address to serve on (default 127.0.0.1:0, a free port); "
        ":PORT means 127.0.0.1",
    )
    pn.add_argument("--tls-cert", metavar="PEM", help="serve HTTPS")
    pn.add_argument("--tls-key", metavar="PEM", help="key for --tls-cert")
    pn.add_argument(
        "--access-key",
        action="store_true",
        help="require a random key, which is put in the printed URL",
    )
    pn.add_argument(
        "--no-browser", action="store_true", help="do not open a browser"
    )
    pn.add_argument(
        "--entry",
        metavar="NAME",
        help="for GENIE source: the program to run (as for r1 genie)",
    )
    pn.add_argument(
        "--data",
        metavar="PATH",
        help="for GENIE source: text for DATA, after the run tape",
    )
    pn.add_argument(
        "--typewriter",
        metavar="PATH",
        help="for GENIE source: lines typed ahead at the console "
        "typewriter for ACCEPT; default: type them in the browser",
    )
    pn.add_argument(
        "--demo",
        choices=DEMOS,
        help="start a prepared machine, stopped, ready for CONTINUE: "
        "stereo is *224 STEREO PLOT drawing a surface from the right, "
        "then, after CONTINUE, from the left; contour is *225 drawing "
        "the same surface's level curves; text is *244 reading a typed "
        "tape and *245 drawing it, over and over on the 1963 and 1966 "
        "scope until sense light 15 is turned off",
    )


def _panel_command(
    p: argparse.ArgumentParser, args: argparse.Namespace
) -> int:
    """Check ``r1 panel``'s arguments, exiting on a misuse, and serve."""
    if (args.tls_cert is None) != (args.tls_key is None):
        p.error("--tls-cert and --tls-key go together")
    units = [mount.unit for mount in args.mag_tape]
    if len(units) != len(set(units)):
        p.error("--mag-tape: each unit can be mounted once")
    genie_files = [f for f in args.file if f.endswith(".genie")]
    if genie_files and len(genie_files) != len(args.file):
        p.error("give one listing (.oct), or GENIE source (.genie) only")
    if not genie_files and len(args.file) > 1:
        p.error("give one listing (.oct) at a time")
    if not genie_files and (args.entry or args.data or args.typewriter):
        p.error("--entry, --data and --typewriter are for GENIE source")
    if args.demo is not None and args.file:
        p.error("--demo takes no files")
    return panel(
        args.file,
        era=None if args.era is None else Era(args.era),
        mag_tapes=args.mag_tape,
        listen=args.listen,
        certfile=args.tls_cert,
        keyfile=args.tls_key,
        access_key=secrets.token_urlsafe(16) if args.access_key else None,
        open_browser=not args.no_browser,
        entry=args.entry,
        data=args.data,
        typewriter=args.typewriter,
        demo=args.demo,
    )


def main(argv: list[str] | None = None) -> int:
    """Run the ``r1`` command.

    Parameters
    ----------
    argv
        Command-line arguments; `None` means ``sys.argv[1:]``.

    Returns
    -------
    int
        Exit status.
    """
    p = argparse.ArgumentParser(prog="r1", description="Rice R1 emulator")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("asm", help="assemble AP1 source into a listing")
    a.add_argument("file")
    a.add_argument("-o", "--output", help="write the listing here")
    a.add_argument(
        "--symbols", action="store_true", help="print the symbol table"
    )
    a.add_argument(
        "--ap2",
        action="store_true",
        help="the source is AP2 (implied by the .ap2 suffix)",
    )
    d = sub.add_parser(
        "disasm", help="disassemble a transcribed listing (.oct)"
    )
    d.add_argument("file")
    r = sub.add_parser("run", help="load and run a listing (.oct)")
    r.add_argument("file")
    r.add_argument(
        "--start",
        type=lambda s: int(s, 8),
        help="octal start address; default is to boot a self-loading tape",
    )
    r.add_argument("--steps", type=int, default=1_000_000)
    r.add_argument("--trace", action="store_true")
    r.add_argument(
        "--era",
        type=int,
        choices=[int(e) for e in Era],
        metavar="YEAR",
        help="emulate the machine as it was in YEAR, one of "
        + ", ".join(str(int(e)) for e in Era)
        + "; default is the most compatible superset",
    )
    r.add_argument(
        "--mag-tape",
        type=parse_mag_tape,
        action="append",
        default=[],
        metavar="UNIT=PATH[:ro]",
        help="mount a tape file (.r1tape) on unit 0-3; repeatable. A "
        "missing file is a blank tape; the tape is saved back after the "
        "run unless :ro (NOT WRITE)",
    )
    _add_scope_options(r)
    _add_panel_parser(sub)
    g = sub.add_parser(
        "genie", help="compile GENIE source into AP1 and octal, and run it"
    )
    g.add_argument("file", nargs="+")
    g.add_argument(
        "--era",
        type=int,
        choices=[int(e) for e in Era],
        metavar="YEAR",
        help="1963 compiles 1964 GENIE; 1966, 1968 and the default are "
        "1967 GENIE, run on the 24K machine; 1961 and 1962 have none",
    )
    g.add_argument(
        "--run", action="store_true", help="run the compiled programs"
    )
    g.add_argument(
        "--entry",
        metavar="NAME",
        help="program to run, by its source spelling (Px) or its AP1 "
        "spelling (P.X); default: the last program taking at most one "
        "parameter",
    )
    g.add_argument(
        "--data",
        metavar="PATH",
        help="text for DATA, read as Flexowriter frames from the paper "
        "tape reader",
    )
    g.add_argument("--steps", type=int, default=5_000_000)
    _add_scope_options(g)
    _add_typewriter_option(g)
    args = p.parse_args(argv)
    scope = _scope_output(p, args)
    if args.cmd == "genie":
        return genie(
            args.file,
            era=None if args.era is None else Era(args.era),
            run=args.run,
            entry=args.entry,
            data=args.data,
            steps=args.steps,
            scope=scope,
            typewriter=args.typewriter,
        )
    if args.cmd == "panel":
        return _panel_command(p, args)
    if args.cmd == "asm":
        return assemble(
            args.file, args.output, symbols=args.symbols, ap2=args.ap2
        )
    if args.cmd == "disasm":
        return disasm(args.file)
    units = [mount.unit for mount in args.mag_tape]
    if len(units) != len(set(units)):
        p.error("--mag-tape: each unit can be mounted once")
    return run(
        args.file,
        args.start,
        args.steps,
        trace=args.trace,
        era=None if args.era is None else Era(args.era),
        mag_tapes=args.mag_tape,
        scope=scope,
    )


if __name__ == "__main__":
    sys.exit(main())

"""Command line: ``r1 asm``, ``r1 disasm`` and ``r1 run``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import NamedTuple

from . import asm, isa, octfile, tapefile
from .cpu import Machine
from .devices import MagTape, self_loading_tape
from .era import Era
from .word import to_octal


def assemble(path: str, output: str | None, *, symbols: bool) -> int:
    """Assemble an AP1 source file into a listing (``.oct``).

    Parameters
    ----------
    path
        Path of the source file.
    output
        File to write the listing to; `None` means standard output.
    symbols
        Whether to print the symbol table after the listing.

    Returns
    -------
    int
        Exit status: 1 if the source has an error.
    """
    try:
        prog = asm.assemble_file(path)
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


def run(
    path: str,
    start: int | None,
    steps: int,
    *,
    trace: bool,
    era: Era | None = None,
    mag_tapes: list[TapeMount] | None = None,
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

    Returns
    -------
    int
        Exit status.
    """
    words = octfile.load(path)
    m = Machine(era=era)
    mounts = mag_tapes or []
    for mount in mounts:
        tape = tapefile.load(mount.path) if mount.path.exists() else MagTape()
        tape.not_write = mount.read_only
        m.mount_mag_tape(mount.unit, tape)
    if trace:
        m.trace = []
    if start is None:
        origin, block = octfile.contiguous(words)
        m.reader.mount(self_loading_tape(origin, block, block[-1]))
        m.load_paper_tape()
    else:
        for addr, word in words.items():
            m.mem[addr] = word
        m.start(start)
    halt = m.run(steps)
    for mount in mounts:
        if not mount.read_only:
            tapefile.save(m.mag_tapes[mount.unit], mount.path)
    if m.trace:
        print("\n".join(m.trace))
    print(f"halted: {halt.value} {m.halt_detail}".rstrip())
    print(m.registers())
    for line in m.typewriter:
        print(f"typewriter: {line}")
    for line in m.printer.lines:
        print(f"printer: {line}")
    return 0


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
    args = p.parse_args(argv)
    if args.cmd == "asm":
        return assemble(args.file, args.output, symbols=args.symbols)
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
    )


if __name__ == "__main__":
    sys.exit(main())

"""Run compiled GENIE programs from a run tape.

`run_1964` sets up the 1964 Genie SPIREL layout with the runtime
stand-ins (`runtime64.install`), loads the programs as SPIREL's symbolic
load does (planner's call 12), and mounts a run tape that executes the
entry program (1964 p.57), followed by the data.  `run_1967` does the
same for 1967 GENIE under the 1968 SPIREL layout, with the library
entered by name (`runtime67.install67`) and each program loaded with its
reference words before word 1 (planner's call 43).  A run whose
programs call SCOPE gets it, with *120 and BINDC, after its programs
(`scope.load_scope`; planner's call 138).  `run` picks one by dialect.
DATA text is typed as Flexowriter frames; the stand-ins read the frames,
never the text.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..asm import ap2_name
from ..cpu import Halt, Machine
from ..devices import (
    FLEX_CR,
    FLEX_FEED,
    FLEX_LOWER_CASE,
    FLEX_SPACE,
    FLEX_TAB,
    FLEX_UPPER_CASE,
    flex_frames,
)
from ..spirel import GenieSpirel, GenieSpirel1964, Spirel1968, run_tape
from .dialect import Dialect
from .runtime64 import install
from .runtime67 import install67
from .scope import load_scope

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from ..era import Era
    from .objfile import CompiledProgram

__all__ = [
    "LoadError",
    "Prepared",
    "RunResult",
    "default_entry",
    "entry_name",
    "prepare_1967",
    "run",
    "run_1964",
    "run_1967",
]


@dataclass
class RunResult[S: GenieSpirel = GenieSpirel1964]:
    """How a run ended, and what it printed and punched.

    S is the layout the programs ran under: a bare ``RunResult`` is a
    1964 run's, as `run_1964` gives; `run_1967` gives a `Spirel1968`'s.
    """

    halt: Halt
    detail: str
    printer: list[str]
    punch: list[int]
    spirel: S
    unread_data: bool = False
    """Whether the run tape reader stopped before the end of DATA's text.

    Feeds, case shifts and blank space do not count.
    """
    reconstructions: frozenset[str] = frozenset()
    """The reconstructions the run used (planner's call 114)."""


_BLANK = frozenset(
    (
        FLEX_CR,
        FLEX_FEED,
        FLEX_LOWER_CASE,
        FLEX_SPACE,
        FLEX_TAB,
        FLEX_UPPER_CASE,
    )
)


def default_entry(programs: Sequence[CompiledProgram]) -> str:
    """Return the name of the program a run tape executes by default.

    That is the last of PROGRAMS that takes at most one parameter, since
    the run tape gives its program the one dummy parameter T7 = 0 (1964
    p.57); a program whose parameter count is not known (read from a
    ``.oct`` file) may be it.  Choosing by parameters rather than only by
    position is our choice.

    Raises
    ------
    ValueError
        If there are no PROGRAMS, or none of them takes one parameter.
    """
    if not programs:
        msg = "no programs to run"
        raise ValueError(msg)
    for p in reversed(programs):
        if p.params is None or p.params <= 1:
            return p.name
    names = ", ".join(sorted(p.name for p in programs))
    msg = (
        f"no program takes one parameter, as a run tape's program does "
        f"(1964 p.57) ({names}): name one with --entry"
    )
    raise ValueError(msg)


def entry_name(programs: Sequence[CompiledProgram], entry: str) -> str:
    """Return the AP1 spelling of program ENTRY among PROGRAMS.

    ENTRY may be the AP1 spelling (``P.X``) or the source spelling
    (``Px``), which `ap2_name` converts (1964 p.6).  The two cannot be
    confused: a source name has no ``.``, and an upper-case name is spelled
    the same in both.  This is our choice; the run tape itself carries the
    AP1 spelling (1964 p.57).

    Raises
    ------
    ValueError
        If no program has that name.
    """
    names = [p.name for p in programs]
    for name in (entry, ap2_name(entry)):
        if name in names:
            return name
    msg = f"no program named {entry} ({', '.join(sorted(names))})"
    raise ValueError(msg)


def run_1964(
    programs: Sequence[CompiledProgram],
    *,
    entry: str | None = None,
    data: str = "",
    data_frames: Sequence[int] = (),
    steps: int = 5_000_000,
) -> RunResult[GenieSpirel1964]:
    """Load PROGRAMS and run ENTRY (by default, see `default_entry`).

    The reader holds the run tape, then DATA typed as Flexowriter frames,
    then DATA_FRAMES (a punched tape for READ, say).  A normal end is
    `Halt.HTR` with an empty detail.

    A program that cannot be loaded, because the external names overflow
    the Symbol Table (1964 p.38), ends the run before it starts, as a hang
    with a ``GENIE:`` detail, as the other failures of SPIREL's stand-ins
    do.

    Raises
    ------
    ValueError
        Before running, if DATA has a character with no Flexowriter code,
        or if there is no ENTRY and no `default_entry`.
    """
    tape = run_tape(entry if entry is not None else default_entry(programs))
    text = flex_frames(data)
    s = GenieSpirel1964()
    install(s)
    for p in programs:
        try:
            s.load_program(p.name, list(p.words), p.refs, p.fixed)
        except ValueError as exc:
            detail = f"GENIE: loading {p.name}: {exc}"
            return RunResult(Halt.HANG, detail, [], [], s)
    try:
        load_scope(s, programs)
    except (ValueError, MemoryError) as exc:
        detail = f"GENIE: loading SCOPE: {exc}"
        return RunResult(Halt.HANG, detail, [], [], s)
    return _run(s, tape, text, data_frames=data_frames, steps=steps)


class LoadError(ValueError):
    """A program could not be loaded into a layout (`prepare_1967`).

    The message is the run's detail, ``GENIE: loading NAME: ...``.
    """

    def __init__(self, detail: str, spirel: Spirel1968) -> None:
        super().__init__(detail)
        self.spirel = spirel
        """The layout the program would not load into."""


@dataclass
class Prepared:
    """A 1967 layout with its programs loaded, and the reader's frames."""

    spirel: Spirel1968
    tape: list[int]
    """The run tape (1964 p.57)."""
    text: list[int]
    """DATA's text as Flexowriter frames."""
    data_frames: list[int]
    """Frames after the text (a punched tape for READ, say)."""

    @property
    def frames(self) -> list[int]:
        """Everything for the reader, in order."""
        return self.tape + self.text + self.data_frames


def prepare_1967(
    programs: Sequence[CompiledProgram],
    *,
    entry: str | None = None,
    data: str = "",
    data_frames: Sequence[int] = (),
    era: Era | None = None,
    keys: str = "",
    prompt: Callable[[], str | None] | None = None,
    on_text: Callable[[str], None] | None = None,
) -> Prepared:
    """Set up a 1968 SPIREL with 1967 PROGRAMS loaded, ready to run ENTRY.

    The arguments are `run_1967`'s.  Nothing is mounted or run: the
    caller puts `Prepared.frames` in the reader and starts the machine at
    the layout's reader (``spirel.reader``), as `run_1967` does and the
    panel lets the operator do (planner's call 133).

    Raises
    ------
    ValueError
        If DATA has a character with no Flexowriter code, or if there is
        no ENTRY and no `default_entry`.
    LoadError
        If a program cannot be loaded.
    """
    tape = run_tape(entry if entry is not None else default_entry(programs))
    text = flex_frames(data)
    s = Spirel1968(None if era is None else Machine(era=era))
    s.machine.keys.extend(keys)
    s.machine.typewriter_prompt = prompt
    s.machine.scope.on_text = on_text
    install67(s)
    for p in programs:
        try:
            s.load_program(
                p.name, list(p.words), p.refs, p.fixed, prefix=p.prefix
            )
        except ValueError as exc:
            raise LoadError(f"GENIE: loading {p.name}: {exc}", s) from exc
    try:
        load_scope(s, programs)
    except (ValueError, MemoryError) as exc:
        raise LoadError(f"GENIE: loading SCOPE: {exc}", s) from exc
    return Prepared(s, tape, text, list(data_frames))


def run_1967(
    programs: Sequence[CompiledProgram],
    *,
    entry: str | None = None,
    data: str = "",
    data_frames: Sequence[int] = (),
    steps: int = 5_000_000,
    era: Era | None = None,
    keys: str = "",
    prompt: Callable[[], str | None] | None = None,
    on_text: Callable[[str], None] | None = None,
) -> RunResult[Spirel1968]:
    """Load 1967 PROGRAMS under the 1968 SPIREL and run ENTRY.

    As `run_1964`, on a `Spirel1968` with the 1967 library installed
    (`install67`), on ERA's machine (`None`: the 24K machine of 1968).
    Each program is loaded with its reference words before word 1; the
    run tape activates STEX and executes ENTRY by name, and the reader
    starts at 21 (planner's calls 21, 25 and 58).  The set-up is
    `prepare_1967`'s.

    KEYS are typed at the console typewriter before the run, PROMPT is
    asked for a line when SAMPLE has none (`Machine.typewriter_prompt`),
    and ON_TEXT is given each line shown on the scope or typed
    (`Scope.on_text`; planner's calls 127, 130 and 132).

    Raises
    ------
    ValueError
        Before running, if DATA has a character with no Flexowriter code,
        or if there is no ENTRY and no `default_entry`.
    """
    try:
        p = prepare_1967(
            programs,
            entry=entry,
            data=data,
            data_frames=data_frames,
            era=era,
            keys=keys,
            prompt=prompt,
            on_text=on_text,
        )
    except LoadError as exc:
        return RunResult(Halt.HANG, str(exc), [], [], exc.spirel)
    return _run(
        p.spirel, p.tape, p.text, data_frames=p.data_frames, steps=steps
    )


def run(
    programs: Sequence[CompiledProgram],
    dialect: Dialect,
    *,
    entry: str | None = None,
    data: str = "",
    data_frames: Sequence[int] = (),
    steps: int = 5_000_000,
    era: Era | None = None,
    keys: str = "",
    prompt: Callable[[], str | None] | None = None,
    on_text: Callable[[str], None] | None = None,
) -> RunResult[GenieSpirel1964] | RunResult[Spirel1968]:
    """Run PROGRAMS of DIALECT: `run_1964` or `run_1967`.

    ERA is the machine's for 1967 GENIE; 1964 GENIE always runs on the 8K
    machine of 1963.  KEYS, PROMPT and ON_TEXT are `run_1967`'s: 1964
    GENIE has no typed input, so they are not used for it.
    """
    if dialect is Dialect.GENIE_1964:
        return run_1964(
            programs,
            entry=entry,
            data=data,
            data_frames=data_frames,
            steps=steps,
        )
    return run_1967(
        programs,
        entry=entry,
        data=data,
        data_frames=data_frames,
        steps=steps,
        era=era,
        keys=keys,
        prompt=prompt,
        on_text=on_text,
    )


def _run[S: GenieSpirel](
    s: S,
    tape: list[int],
    text: list[int],
    *,
    data_frames: Sequence[int],
    steps: int,
) -> RunResult[S]:
    """Mount TAPE, then TEXT and DATA_FRAMES, and run S's reader."""
    frames = tape + text + list(data_frames)
    m = s.machine
    m.reader.mount(frames)
    m.start(s.reader)
    halt = m.run(steps)
    read_to = max(len(tape), s.run_tape_stop)
    unread = not _BLANK.issuperset(
        m.reader.frames[read_to : len(tape) + len(text)]
    )
    return RunResult(
        halt,
        m.halt_detail,
        list(m.printer.lines),
        list(m.punch.frames),
        s,
        unread,
        frozenset(s.reconstructions_used),
    )

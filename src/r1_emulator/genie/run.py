"""Run compiled 1964 GENIE programs from a run tape.

`run_1964` sets up the 1964 Genie SPIREL layout with the runtime
stand-ins (`runtime64.install`), loads the programs as SPIREL's symbolic
load does (planner's call 12), and mounts a run tape that executes the
entry program (1964 p.57), followed by the data.  DATA text is typed as
Flexowriter frames; the stand-ins read the frames, never the text.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..asm import ap2_name
from ..cpu import Halt
from ..devices import flex_frames
from ..spirel import SPIREL_ENTRY, GenieSpirel1964, run_tape
from .runtime64 import install

if TYPE_CHECKING:
    from collections.abc import Sequence

    from .objfile import CompiledProgram

__all__ = ["RunResult", "entry_name", "run_1964"]


@dataclass
class RunResult:
    """How a run ended, and what it printed and punched."""

    halt: Halt
    detail: str
    printer: list[str]
    punch: list[int]
    spirel: GenieSpirel1964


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
) -> RunResult:
    """Load PROGRAMS and run ENTRY (the last program by default).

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
        or if there are no PROGRAMS and no ENTRY.
    """
    if entry is None and not programs:
        msg = "no programs to run"
        raise ValueError(msg)
    frames = run_tape(entry or programs[-1].name) + flex_frames(data)
    frames += data_frames
    s = GenieSpirel1964()
    install(s)
    m = s.machine
    for p in programs:
        try:
            s.load_program(p.name, list(p.words), p.refs, p.fixed)
        except ValueError as exc:
            detail = f"GENIE: loading {p.name}: {exc}"
            return RunResult(Halt.HANG, detail, [], [], s)
    m.reader.mount(frames)
    m.start(SPIREL_ENTRY)
    halt = m.run(steps)
    return RunResult(
        halt, m.halt_detail, list(m.printer.lines), list(m.punch.frames), s
    )

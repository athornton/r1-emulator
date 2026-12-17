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

from ..cpu import Halt
from ..devices import flex_frames
from ..spirel import SPIREL_ENTRY, GenieSpirel1964, run_tape
from .runtime64 import install

if TYPE_CHECKING:
    from collections.abc import Sequence

    from .objfile import CompiledProgram

__all__ = ["RunResult", "run_1964"]


@dataclass
class RunResult:
    """How a run ended, and what it printed and punched."""

    halt: Halt
    detail: str
    printer: list[str]
    punch: list[int]
    spirel: GenieSpirel1964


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

    Raises
    ------
    ValueError
        Before running, if DATA has a character with no Flexowriter code.
    """
    frames = run_tape(entry or programs[-1].name) + flex_frames(data)
    frames += data_frames
    s = GenieSpirel1964()
    install(s)
    for p in programs:
        s.load_program(p.name, list(p.words), p.refs, p.fixed)
    m = s.machine
    m.reader.mount(frames)
    m.start(SPIREL_ENTRY)
    halt = m.run(steps)
    return RunResult(
        halt, m.halt_detail, list(m.printer.lines), list(m.punch.frames), s
    )

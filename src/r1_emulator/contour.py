"""*225 and *226, the contour plotters: load them and run them.

*225 SCOPE CONTOUR PLOT and *226 PRINTER CONTOUR PLOT (Gary Sitton, August
1964; CHM 102726235 p.74-92) plot the level curves of a function of two
variables, a standard SPIREL matrix of floats: *225 on the scope, *226 on
the printer, level k marked by the k-th letter.  Both print the lower and
upper limits and the level spacing first.  The transcriptions are
``programs/spirel-225-contour-plot.ap1`` (listing 8/17/64) and
``programs/spirel-226-contour-plot.ap1`` (listing 01/03/68), shipped as
``data/spirel-22N-contour-plot.oct`` (planner's calls 158-163).
"""

from __future__ import annotations

import importlib.resources

from . import octfile
from .cpu import SL, Halt
from .spirel import Spirel
from .stereo import DEMO_MATRIX, demo_rows
from .word import SHORT_MASK

__all__ = [
    "DEMO_LEVELS",
    "DEMO_MATRIX",
    "DEMO_REFINEMENT",
    "DEMO_TOLERANCE",
    "PRINTER_CONTOUR",
    "SCOPE_CONTOUR",
    "SL12",
    "contour_plot",
    "load_contour",
    "prepare_demo",
]

SCOPE_CONTOUR = 0o225
"""*225, the scope version."""

PRINTER_CONTOUR = 0o226
"""*226, the printer version."""

SL12 = 0o10
"""Sense light 12: *225 reverses its plot; *226 (1968) takes its limits
from the B6 list (p.74, and its pencilled "B6 list input option")."""

DEMO_REFINEMENT = 16
"""The demo's B2: 129 points each way, in the write-up's 100-200."""

DEMO_LEVELS = 10
"""The demo's B3, the write-up's own example: levels A to J on paper."""

DEMO_TOLERANCE = 10
"""The demo's B4: a point within 10% of a level's spacing is plotted."""

_FILES = {
    SCOPE_CONTOUR: "spirel-225-contour-plot.oct",
    PRINTER_CONTOUR: "spirel-226-contour-plot.oct",
}


def load_contour(s: Spirel, number: int) -> int:
    """Load *225 or *226 into S with what it calls; return word 1.

    Besides *126 XCWD, *136 SAVE and *137 UNSAVE, which the harness has,
    both call *127 SETPM (modes 1, 2 and 3) to print their limits, and
    *226 prints its map through XCWD; so the printer stand-ins and the
    print matrix *116 are set up if they are not yet.
    """
    data = importlib.resources.files(__package__) / "data"
    words = octfile.parse((data / _FILES[number]).read_text(encoding="utf-8"))
    first = s.load_words(
        number, [words.get(k, 0) for k in range(1, max(words) + 1)]
    )
    if 0o127 not in s.stand_ins:
        s.use_printer_stand_ins()
    if not s.machine.mem[0o116]:
        s.print_matrix()
    return first


def _set_up(
    s: Spirel,
    number: int,
    matrix: int,
    *,
    refinement: int,
    levels: int,
    tolerance: int,
    sl12: bool,
    limits: tuple[int, int] | None,
) -> None:
    """Set B1-B4 and SL12 (p.74); push LIMITS for *226's B6-list option."""
    m = s.machine
    m.b[1] = matrix
    m.b[2] = refinement & SHORT_MASK
    m.b[3] = levels & SHORT_MASK
    m.b[4] = tolerance & SHORT_MASK
    if limits is not None:
        if number != PRINTER_CONTOUR:
            msg = "only *226 takes its limits from the B6 list"
            raise ValueError(msg)
        low, high = limits
        # *226 pops the lower limit first (lines 10-15: CLA B6-1,B6-1).
        for value in (high, low):
            m.write(m.b[6], value)
            m.b[6] = (m.b[6] + 1) & SHORT_MASK
        sl12 = True
    lights = m.lights(SL) & ~SL12
    m.set_lights(SL, lights | (SL12 if sl12 else 0))


def contour_plot(
    s: Spirel,
    number: int,
    matrix: int,
    *,
    refinement: int,
    levels: int,
    tolerance: int,
    reverse: bool = False,
    limits: tuple[int, int] | None = None,
    steps: int = 50_000_000,
) -> Halt:
    """Run *225 or *226 (loaded) on the matrix labelled at MATRIX.

    REVERSE turns SL12 on for *225's reversed plot.  LIMITS, floats
    (lower, upper), are for *226: they go on the B6 list with SL12 on,
    in place of the matrix's own minimum and maximum.  *225's plot ends
    up in a film frame of its own.

    Returns
    -------
    Halt
        `Halt.HTR` when the program returned.
    """
    _set_up(
        s,
        number,
        matrix,
        refinement=refinement,
        levels=levels,
        tolerance=tolerance,
        sl12=reverse,
        limits=limits,
    )
    halt = s.call(number, steps)
    if number == SCOPE_CONTOUR:
        s.machine.scope.advance()
    return halt


def prepare_demo(s: Spirel) -> int:
    """Set S up to run *225 on the demo surface; return the driver.

    The surface is *224's demo, a 9 x 9 Gaussian bump (`stereo.demo_rows`),
    with `DEMO_REFINEMENT`, `DEMO_LEVELS` and `DEMO_TOLERANCE`.  The driver
    is ``TSR *225`` and an HTR to itself: starting it prints the limits
    and draws the level curves, then stops (planner's call 162).
    """
    load_contour(s, SCOPE_CONTOUR)
    s.matrix(DEMO_MATRIX, demo_rows())
    _set_up(
        s,
        SCOPE_CONTOUR,
        DEMO_MATRIX,
        refinement=DEMO_REFINEMENT,
        levels=DEMO_LEVELS,
        tolerance=DEMO_TOLERANCE,
        sl12=False,
        limits=None,
    )
    return s.driver(SCOPE_CONTOUR)

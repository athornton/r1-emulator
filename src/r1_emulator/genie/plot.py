"""PLOT, the 1967 library's plot on the line printer (LIB67 p.129-130).

PLOT is a declared stand-in whose layout is ours (planner's call 90):
`plot_lines` makes the printer lines of one call, and `plot`, registered
by name in `runtime67.STAND_INS_67`, sends them to the emulated printer
as SCRIBE does.  None of this is the original code.

What p.129-130 show: each form of the call is drawn beside its text as
a sketch of the coordinates, two ruled lines crossing with arrowheads
and the typed labels "increasing A_i", "increasing B_i" and "increasing
i", and dots for the points.  The lines are continuous and the arrows
drawn, which a chain printer's characters cannot make, and in the
PLOT(Z,B) sketch points stand left of the vertical line, though every
x-value there is an index k >= 1.  We read the sketches as showing the
directions of the axes, not as output, and PLOT prints no axes: only
the points.
"""

from __future__ import annotations

import math
from fractions import Fraction
from typing import TYPE_CHECKING

from ..cpu import Halt
from ..word import SHORT_MASK
from .forms import standard
from .matrices import error_line
from .reconstruction import used
from .runtime import STAR, number, return_via_pf, rows

if TYPE_CHECKING:
    from collections.abc import Sequence

    from ..cpu import Machine
    from ..spirel import GenieSpirel

__all__ = ["PAGE_LINES", "PAGE_WIDTH", "plot", "plot_lines"]

PAGE_LINES = 60
"""The lines printed on a page of the R1's printer.

RECONSTRUCTION printer-page: the R1 printer's page. Evidence: BMO
VII-21 gives 108 print positions (`devices.Printer`); no description
of the printer's paper survives in our sources, and the photographs
show that it was not an IBM 1403; LIB67 p.129 makes PLOT(A,B) "one
page". Ours: a 1403-like chain printer on standard 11-inch forms, 6
lines to the inch, 66 lines to a page, of which 60 are printed, the
rest the skip over the fold (planner's call 90). Better evidence
replaces the number here, and only here.
"""

PAGE_WIDTH = 108
"""The print positions of a line (BMO VII-21; `devices.Printer`)."""


def _place(value: float, low: float, high: float, span: int) -> int:
    """Return VALUE's place, 1 ... SPAN, LOW at 1 and HIGH at SPAN, the
    nearest one, a half going to the lower place.  A constant (LOW =
    HIGH) is in the middle place.
    """
    if high == low:
        offset = Fraction(span - 1, 2)
    else:
        offset = (
            (Fraction(value) - Fraction(low))
            * (span - 1)
            / (Fraction(high) - Fraction(low))
        )
    return 1 + math.ceil(offset - Fraction(1, 2))


def _line(positions: Sequence[int]) -> str:
    """Return a printer line with ``*`` at POSITIONS (from 1)."""
    chars = [" "] * PAGE_WIDTH
    for p in positions:
        chars[p - 1] = "*"
    return "".join(chars).rstrip()


def plot_lines(
    x: Sequence[float] | None, y: Sequence[float] | None
) -> list[str]:
    """Return the printer lines of PLOT(A,B), A's values X and B's Y; a
    None is Z, the indices (LIB67 p.129-130).  Both None is an error,
    `plot`'s to report: it gives no lines.

    RECONSTRUCTION plot-layout: what PLOT prints. Evidence: LIB67
    p.129-130 give the directions (x from min on the left to max on the
    right; y from max at the top to min at the bottom, or for PLOT(A,Z)
    the indices from min at the top), "one-page plot" for PLOT(A,B) and
    PLOT(Z,B), "plot on one or more pages ... one point per index value"
    for PLOT(A,Z), and sketches of the axes' directions (the module's
    docstring); not the characters, the scaling, or whether axes are
    printed. Ours (planner's call 90): a ``*`` for each point at the
    nearest of the `PAGE_WIDTH` positions and, for one page, of the
    `PAGE_LINES` (reconstruction printer-page) lines, min to max scaled
    linearly to the first and last, a half going toward the left and
    the top; a constant vector in the middle position or line; for
    PLOT(A,Z) one line per index, on as many pages as it takes; the
    points k in the index range of both vectors; no axes, labels or
    scale; a page skip before the plot, which the emulated printer does
    not record.
    """
    if y is None:
        if x is None:
            return []
        low, high = min(x), max(x)
        return [_line([_place(v, low, high, PAGE_WIDTH)]) for v in x]
    xs: Sequence[float] = (
        [float(k) for k in range(1, len(y) + 1)] if x is None else x
    )
    n = min(len(xs), len(y))
    xs, ys = xs[:n], y[:n]
    x_low, x_high = min(xs), max(xs)
    y_low, y_high = min(ys), max(ys)
    page: list[list[int]] = [[] for _ in range(PAGE_LINES)]
    for u, v in zip(xs, ys, strict=True):
        # Down the page from max at the top: the line of -v.
        line = _place(-v, -y_high, -y_low, PAGE_LINES)
        page[line - 1].append(_place(u, x_low, x_high, PAGE_WIDTH))
    return [_line(positions) for positions in page]


def _operand(
    s: GenieSpirel, m: Machine, at: int
) -> tuple[bool, list[float] | None]:
    """Return whether the operand whose codeword address is AT will do,
    and its vector floated, None for Z (AT = 0).  It will not do if it
    is null or not a vector, or if the run has stopped.
    """
    if at == 0:
        return True, None
    if not standard(s, m, "PLOT", at):
        return False, None
    words = rows(s, at)
    if words is None or m.mem[at] & STAR or not words[0]:
        return False, None
    return True, [float(number(w)) for w in words[0]]


def plot(s: GenieSpirel, m: Machine) -> None:
    """PLOT(A,B): plot on the printer (LIB67 p.129-130).

    The addresses of A's and B's codewords are on the B6-list, and are
    dropped; Z is 0 there, "actually zero on the B6-list".  A null
    operand or a non-vector prints ``ERROR IN PLOT OPERAND`` and does
    nothing (planner's calls 89, 90), and so do two Z's: "If both
    arguments are Z, an error message is printed" (p.130).  "No vector
    operands are destroyed."  An integer vector is plotted by its
    values.
    """
    b6 = m.b[6] - 2
    m.b[6] = b6
    a_ok, a = _operand(s, m, m.mem[b6] & SHORT_MASK)
    b_ok, b = _operand(s, m, m.mem[b6 + 1] & SHORT_MASK)
    if m.halt is Halt.HANG:
        return
    if not (a_ok and b_ok) or (a is None and b is None):
        error_line(m, "PLOT", "OPERAND")
        return_via_pf(m)
        return
    used(s, "printer-page")
    m.printer.lines.extend(plot_lines(a, b))
    return_via_pf(m)

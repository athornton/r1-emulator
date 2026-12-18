"""The 1967 GENIE examples run with drivers and data of ours.

PFIT (1967 p.55-64) runs under `1967-pfit-driver.genie`.  The manual gives
no data or output (planner's call 22): the reference is a line-by-line
Python replica of the program in exact arithmetic (`pfit_reference`),
kept to the program's text, bug and all (planner's call 39: line 65 adds
the weight).  The coefficients are also checked against the weighted
least-squares fit itself, computed from the abscissae alone.
"""

from __future__ import annotations

import math
from fractions import Fraction
from pathlib import Path

import pytest

from r1_emulator.cpu import Halt
from r1_emulator.genie.library import Shape
from r1_emulator.genie.run import RunResult, run_1967
from r1_emulator.genie.runtime import rows
from r1_emulator.genie.runtime67 import format_print_1967
from r1_emulator.spirel import Spirel1968
from r1_emulator.word import float_value, float_word

from .support import linalg
from .support.genie import assert_printout, compile67

PROGRAMS = Path(__file__).parents[1] / "programs" / "genie"


def _as_read(values: list[float]) -> list[float]:
    """Return VALUES as DATA leaves them, rounded to R1 words."""
    return [float_value(float_word(v)) for v in values]


# The data of 1967-pfit.data and 1967-pfit-linear.data, as read: 1.1 is
# not an R1 word, and the reference starts from the words PFIT sees.
X = _as_read([0.0, 0.5, 1.0, 1.5, 2.0, 2.5])
Y = _as_read([1.1, 1.4, 2.2, 3.4, 4.9, 7.1])
W = _as_read([1.0, 1.0, 2.0, 1.0, 0.5, 1.0])

type _Pfit = tuple[
    list[Fraction], list[Fraction], list[Fraction], Fraction, linalg.Matrix
]


def pfit_reference(
    xd: list[list[float]], yd: list[float], wg: list[float], mc: int
) -> _Pfit:
    """Return PFIT's (COEFS, YCALC, RESID, SQSUM, SIGMA), line by line
    (1967 p.57-58), in exact arithmetic, for COEFS of length MC.
    """
    xdata = linalg.fractions(xd)
    ydata, wghts = [Fraction(y) for y in yd], [Fraction(w) for w in wg]
    n, m, h = len(ydata), mc, len(xdata)  # lines 7-11
    # Lines 14-45: XDATA gains m - h rows, row i the row above times
    # row h, so rows h+1 ... m are higher powers.
    xdata += [[Fraction(0)] * n for _ in range(m - h)]
    for j in range(n):
        for i in range(h, m):
            xdata[i][j] = xdata[i - 1][j] * xdata[h - 1][j]
    resid = [w * y for w, y in zip(wghts, ydata, strict=True)]  # 46-51
    sigma = linalg.transpose(xdata)  # 47
    sigma = [[x * w for x in r] for r, w in zip(sigma, wghts, strict=True)]
    coefs = [r[0] for r in linalg.product(xdata, [[r] for r in resid])]  # 56
    sigma = linalg.product(xdata, sigma)  # 57
    coefs = linalg.solve(sigma, coefs)  # 60
    ycalc = [
        r[0]
        for r in linalg.product(linalg.transpose(xdata), [[c] for c in coefs])
    ]  # 61
    resid = [y - c for y, c in zip(ydata, ycalc, strict=True)]  # 62
    sqsum = Fraction(0)  # 63-66, line 65 as printed (planner's call 39)
    for w, r in zip(wghts, resid, strict=True):
        sqsum = sqsum + w + r**2
    scale = sqsum / (n - m)  # 67
    sigma = [[x * scale for x in r] for r in linalg.inverse(sigma)]
    return coefs, ycalc, resid, sqsum, sigma


def weighted_fit(degree: int) -> list[Fraction]:
    """Return the polynomial of DEGREE that minimises sum w (y - p(x))^2,
    from the normal equations (spec goal 2), independently of PFIT.
    """
    x, y, w = (linalg.fractions([v])[0] for v in (X, Y, W))
    a = [
        [
            sum(
                (wk * xk ** (i + j) for wk, xk in zip(w, x, strict=True)),
                Fraction(0),
            )
            for j in range(degree + 1)
        ]
        for i in range(degree + 1)
    ]
    b = [
        sum(
            (wk * yk * xk**i for wk, xk, yk in zip(w, x, y, strict=True)),
            Fraction(0),
        )
        for i in range(degree + 1)
    ]
    return linalg.solve(a, b)


def run_pfit(data: str) -> RunResult[Spirel1968]:
    """Compile PFIT and its driver and run RUNPF with DATA's file."""
    pfit = compile67((PROGRAMS / "1967-pfit.genie").read_text())
    driver = compile67((PROGRAMS / "1967-pfit-driver.genie").read_text())
    return run_1967(
        [*pfit.programs, *driver.programs],
        entry="RUNPF",
        data=(PROGRAMS / data).read_text(),
    )


def _vector(values: list[Fraction]) -> list[list[int]]:
    return [[float_word(float(v)) for v in values]]


def _matrix(values: linalg.Matrix) -> list[list[int]]:
    return [[float_word(float(v)) for v in r] for r in values]


def check_pfit(data: str, mc: int) -> None:
    result = run_pfit(data)
    assert result.halt is Halt.HTR, result.detail
    assert result.detail == ""
    coefs, ycalc, resid, sqsum, sigma = pfit_reference(
        [[1.0] * len(X), X], Y, W, mc
    )
    want = format_print_1967(
        [
            ("CF", Shape.VECTOR, _vector(coefs)),
            ("YC", Shape.VECTOR, _vector(ycalc)),
            ("RS", Shape.VECTOR, _vector(resid)),
            ("SQ", Shape.SCALAR, [[float_word(float(sqsum))]]),
            ("SG", Shape.MATRIX, _matrix(sigma)),
        ]
    )
    data_lines = ["DATA MC", "DATA XD", "DATA YD", "DATA WG"]
    # The R1 keeps a value to about 2^-40 of it (7.1 is held to 1.5e-12)
    # and its arithmetic truncates, so results of size 7 differ from
    # the exact ones by a few 1e-12.  RESID = YDATA - YCALC cancels: its
    # elements, near 0.02, carry errors of that size, so an absolute
    # tolerance of 1e-11 is added to the relative one.
    assert_printout(result.printer, [*data_lines, *want], abs_tol=1e-11)
    s = result.spirel
    vt = s.lookup("CF")
    assert vt is not None
    got = rows(s, vt)
    assert got is not None
    fit = weighted_fit(mc - 1)
    assert len(got[0]) == len(fit)
    for word, c in zip(got[0], fit, strict=True):
        assert math.isclose(float_value(word), float(c), rel_tol=1e-11)


@pytest.mark.xfail(
    strict=True,
    reason=(
        "line 26 as transcribed (#34+B3+1) puts the new row's codeword at"
        " 45, not in XDATA's block; the run stops at TRAN.  Read as"
        " #B4+B3+1 (and the back-translation's word 42 as @B3+B4+1), PFIT"
        " runs and this passes: a ruling is asked for (task-9-report.md)."
    ),
)
def test_pfit_runs() -> None:
    check_pfit("1967-pfit.data", 3)


def test_pfit_linear_skips_ap2() -> None:
    # m = h = 2: j = 0, so PFIT jumps to WATE past its AP2 block (1967
    # p.57 line 13).
    check_pfit("1967-pfit-linear.data", 2)

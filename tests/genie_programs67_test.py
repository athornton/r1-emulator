"""The 1967 GENIE examples run with drivers and data of ours.

EXAMPLE3, F and ADAMS (1967 p.65-74) run with `1967-example3.data`.  As
PFIT's, the reference is a line-by-line replica (`adams_reference`) of
the program as printed (planner's call 39): it does not integrate
y'' = F, and the replica keeps every line that makes it so.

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

from r1_emulator.asm import assemble
from r1_emulator.cpu import Halt
from r1_emulator.genie.library import Shape
from r1_emulator.genie.run import RunResult, run_1967
from r1_emulator.genie.runtime import rows
from r1_emulator.genie.runtime67 import format_print_1967
from r1_emulator.genie.scribe import scribe_lines
from r1_emulator.spirel import Spirel1968
from r1_emulator.word import float_value, float_word, int_to_word

from .support import linalg
from .support.genie import (
    assert_printout,
    compile67,
    fields,
    prefix_name,
    program,
)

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


def test_pfit_runs() -> None:
    check_pfit("1967-pfit.data", 3)


def test_pfit_linear_skips_ap2() -> None:
    # m = h = 2: j = 0, so PFIT jumps to WATE past its AP2 block (1967
    # p.57 line 13).
    check_pfit("1967-pfit-linear.data", 2)


# ---------------------------------------------------------------- ADAMS


def _word(x: float) -> float:
    """Return X as an R1 word holds it."""
    return float_value(float_word(x))


def adams_reference(
    x0: float,
    y0: float,
    z0: float,
    xe: float,
    *,
    m: int = 6,
    h: float = 0.01,
) -> tuple[float, float, float]:
    """Return ADAMS's (X, Y, ZED), line by line (1967 p.68-69; the
    file's lines 32-83), in Python floats.

    As printed (planner's calls 23 and 39), in the file's line numbers
    (the comments too): line 68 (listing 105) ``CC=#NSHIFT if
    J=C`` is FALSE, so lines 69-71 always run, and their last store,
    ``W_(M+2)``, is one past W's end; it is never read (subscripts are
    not checked, milestone 1's choice).  R is FIX's, rounded half away
    from zero (planner's call 62).
    """

    def f(xx: float, yy: float, zz: float) -> float:  # line 30
        tmp = xx + yy + zz
        return zz * (math.sin(tmp) + math.cos(tmp) + yy**2 + 2)

    xx, yy, zz = x0, y0, z0
    b = [0.0, 1.0, 0.5, 5 / 12, 3 / 8, 251 / 720, 95 / 288, 19087 / 60480]
    c = [0.0, 0.5, 1 / 6, 1 / 8, 19 / 180, 3 / 32, 863 / 10080, 275 / 3456]
    w = [0.0] * (m + 3)  # lines 38-40; W_(M+2) is past the end
    we, r, decide = 1e10, m, True  # line 48
    while True:  # LOOP: CC=#ADMINT (line 49)
        x, y, zed = xx, yy, zz  # ADMINT, line 59
        for j in range(1, r + 2):  # line 60
            if j != 1:  # line 61
                for v in range(m, 0, -1):  # lines 62-64
                    w[v + 1] = w[v]
            w[1] = f(x, y, zed)  # L14, line 65
            for v in range(2, m + 2):  # lines 69-71, line 68 FALSE
                w[v + 1] = w[v]
            p = q = 0.0  # NSHIFT, line 72
            for v in range(1, m + 2):  # lines 73-76
                p = p + b[v] * w[v]
                q = q + c[v] * w[v]
            x = x + h  # lines 77-79
            y = y + h * (zed + q * h)
            zed = zed + p * h
        if not decide:  # line 81
            return x, y, zed
        beta = abs(w[m] - we) > 1e-7  # RLINT, line 50
        we = w[m]
        for _ in range(m, 0, -1):  # lines 52-56
            for v in range(2, m + 1):
                w[v] = w[v] - w[v + 1]
        if beta:  # line 57
            continue
        t = (xe - xx) / h  # line 58
        r = int(math.copysign(math.floor(abs(t) + 0.5), t))
        decide = False


_EXAMPLE3_DATA = [  # 1967-example3.data, as read
    tuple(_as_read(v)) for v in ([0.0, 0.0, 0.1, 0.5], [0.0, 0.1, 0.0, 0.2])
]


def _format(label: str) -> str:
    """Return EXAMPLE3's FORMAT LABEL's text line (1967 p.68)."""
    lines = (PROGRAMS / "1967-example3.genie").read_text().splitlines()
    k = next(
        k for k, s in enumerate(lines) if s.split()[:2] == [label, "FORMAT"]
    )
    return lines[k + 1]


def test_example3_runs() -> None:
    # Review Focus 4; planner's call 50.  EXAMPLE3 loops until the data
    # tape ends: the run stops so, and the lines printed are kept.  Its
    # SLN +00002 (listing line 14) turns SL14 on, so DATA prints no
    # monitoring lines (1967 p.39); SPA #7 (line 25) spaces a blank line.
    cs = compile67((PROGRAMS / "1967-example3.genie").read_text())
    result = run_1967(
        cs.programs,
        entry="EXAMPLE3",
        data=(PROGRAMS / "1967-example3.data").read_text(),
    )
    assert result.halt is Halt.HANG
    assert result.detail == "GENIE: DATA: the data tape ended"
    m, h = 6, _word(0.01)
    want = scribe_lines(_format("HEADER"), [])
    for x0, y0, z0, xe in _EXAMPLE3_DATA:
        x, y, zed = adams_reference(x0, y0, z0, xe, m=m, h=h)
        values = [(float_word(v), False) for v in (h, x0, y0, z0)]
        want += scribe_lines(_format("IN"), [(int_to_word(m), True), *values])
        out = [(float_word(v), False) for v in (x, y, zed)]
        want += scribe_lines(_format("OUT"), out)
        want.append("")
    assert result.printer == want
    # The fixed-point fields, read off for the record.
    assert result.printer == [
        "M        H             X0               Y0               Z0",
        "6     0.0100           0.00000          0.00000          0.10000",
        "                       0.51000          0.69197          3.62888",
        "",
        "6     0.0100           0.00000          0.10000          0.00000",
        "                       0.21000          0.10000          0.00000",
        "",
    ]


@pytest.mark.parametrize("data", _EXAMPLE3_DATA)
def test_adams_matches_the_replica(data: tuple[float, ...]) -> None:
    # X, Y and ZED after one data set.  The first set takes nine passes
    # of seven steps before BETA (line 50) is FALSE, then 51 steps; the
    # R1's truncating arithmetic leaves the results within 2e-11 of the
    # replica's floats (1.3e-11 measured, on ZED).
    cs = compile67((PROGRAMS / "1967-example3.genie").read_text())
    text = "".join(f"{v!r}\n" for v in data)
    result = run_1967(cs.programs, entry="EXAMPLE3", data=text)
    assert result.detail == "GENIE: DATA: the data tape ended"
    s = result.spirel
    want = adams_reference(*data)
    for name, value in zip(("X", "Y", "ZED"), want, strict=True):
        vt = s.lookup(name)
        assert vt is not None
        got = float_value(s.machine.mem[vt])
        assert math.isclose(got, value, rel_tol=2e-11, abs_tol=1e-14), name


def test_example3_reference_words() -> None:
    # 1967 p.70 (EXAMP, 77764-77777) and p.71 (F).
    cs = compile67((PROGRAMS / "1967-example3.genie").read_text())
    assert [prefix_name(w) for w in program(cs, "EXAMP").prefix] == [
        *("ZED", "Y", "X", "ADAMS", "XE", "Z0", "Y0", "X0"),
        *("←INOU", "H", "M", "SCRIB"),
    ]
    assert [prefix_name(w) for w in program(cs, "F").prefix] == ["COS", "SIN"]


def test_example3_frames() -> None:
    # 1967 p.70: EXAMP's sequences and their first words.
    cs = compile67((PROGRAMS / "1967-example3.genie").read_text())
    p = program(cs, "EXAMP")
    symbols = assemble(p.ap1).symbols
    at = {name: symbols[name].value for name in symbols}
    assert {k: at[k] for k in ("LOOP", "HEADE", "IN", "OUT", "END")} == {
        "LOOP": 0o15,
        "HEADE": 0o51,
        "IN": 0o61,
        "OUT": 0o72,
        "END": 0o103,
    }
    first = p.words[0]
    assert fields(first) == fields(0o47_21641_00_0001_00000)
    assert 1 + 1 + (first & 0o77777) == at["END"]  # CC-relative: END
    assert p.words[at["END"] - 1] == 0o01_01000_00_4000_00000
    assert p.words[at["LOOP"] - 1] == 0o01_40001_00_4000_00004
    assert p.words[at["HEADE"] - 1] == 0o00_00000_00_0000_00007
    assert p.words[at["IN"] - 1] == 0o00_00500_00_0000_00010
    assert p.words[at["OUT"] - 1] == 0o00_00300_00_0000_00010

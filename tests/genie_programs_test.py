"""Run the 1964 GENIE programs of ``programs/genie`` with their drivers."""

from __future__ import annotations

import math
from pathlib import Path

from r1_emulator.cpu import SL, Halt, light
from r1_emulator.genie import Dialect
from r1_emulator.genie.compiler import compile_file
from r1_emulator.genie.library import Shape
from r1_emulator.genie.run import RunResult, run_1964
from r1_emulator.genie.runtime64 import format_lines
from r1_emulator.word import float_word, int_to_word

from .support.genie import assert_printout

PROGRAMS = Path(__file__).resolve().parents[1] / "programs" / "genie"
HALFPI = 1.570796  # SUBR's LET HALFPI (1964 p.61)


def run_files(*names: str, entry: str, data: str = "") -> RunResult:
    """Compile the files NAMES of programs/genie and run ENTRY."""
    programs = [
        p
        for name in names
        for p in compile_file(PROGRAMS / name, Dialect.GENIE_1964).programs
    ]
    return run_1964(programs, entry=entry, data=data)


def word(x: float) -> int:
    """Return the word a value is stored as: an int unconverted."""
    return int_to_word(x) if isinstance(x, int) else float_word(x)


def test_poly_driver() -> None:
    data = (PROGRAMS / "1964-poly.data").read_text()
    result = run_files(
        "1964-poly.genie", "1964-poly-driver.genie", entry="RUNPO", data=data
    )
    assert result.halt is Halt.HTR, result.detail
    assert result.detail == ""
    assert_printout(
        result.printer,
        [
            "DATA Q",
            "P     +2.500000000000e+00",
            "DATA Q",
            "P     +1.500000000000e+01",
            "DATA Q",
            "P     +1.875000000000e+00",
            "DATA Q",
            "P     +1.875000000000e+00",
        ],
    )
    assert result.spirel.machine.lights(SL) == 0


def test_remnd_driver() -> None:
    result = run_files(
        "1964-subr.genie", "1964-remnd-driver.genie", entry="RUNRE"
    )
    assert result.halt is Halt.HTR, result.detail
    assert_printout(
        result.printer,
        ["RX    +5.000000000000e-01", "RY    +5.000000000000e-01"],
    )


# ------------------------------------------------------------------ SUBR


def subr_reference(
    sclr: float, v1: list[float], v2: list[float]
) -> tuple[float | None, list[float], list[float], list[float] | None, bool]:
    """Follow SUBR (1964 p.61) line by line.

    Return (DPROD, V1, SCNT, VPRIME, SL1 at the end); DPROD is None if it
    is not computed, VPRIME None if it is not created.  INT is floor (the
    driver's INT), and an element set to the integer 0 stays an int.
    """
    lng1, lng2 = len(v1), len(v2)
    sl1 = False
    dprod = None
    v1 = list(v1)
    if lng1 != lng2 or lng1 <= 0:  # CC=#ARND
        sl1 = True  # ARND SLN +40000
    else:
        dprod = sum(a * b for a, b in zip(v1, v2, strict=True))
        v1 = [sclr * a for a in v1]
    scnt: list[float] = [0.0] * lng1  # EVN EXECUTE VSPACE(SCNT,LNG1)
    j = 1
    while True:  # COMPA
        q = v1[j - 1] / HALFPI
        if q - math.floor(q) < 0.001:  # REMND(V1_j,HALFPI) < 0.001
            scnt[j - 1] = 0.0  # LOW
            sl1 = True
        else:
            scnt[j - 1] = 1.0 / math.cos(v1[j - 1])
        j += 1
        if j > lng1:
            break
    vprime: list[float] | None = None
    if not sl1:  # COMPB CC=#OMIT if SL^1
        vprime = []
        for a, b, c in zip(v1, v2, scnt, strict=True):
            if not c < b:  # SCNT_j !< V2_j
                vprime.append(b)
            elif abs(b) < 0.05:
                vprime.append(0)
            else:
                vprime.append(a)
    return dprod, v1, scnt, vprime, False  # OMIT SLF +40000


def subr_printout(sclr: float, v1: list[float], v2: list[float]) -> list[str]:
    """Return the lines RUNSU prints: DATA monitoring, SUBR's PRINT."""
    dprod, v1, scnt, vprime, _ = subr_reference(sclr, v1, v2)
    assert dprod is not None
    lines = ["DATA SC", "DATA A", "DATA B"]
    lines += format_lines("SCLR", Shape.SCALAR, [[word(sclr)]])
    lines += format_lines("DPROD", Shape.SCALAR, [[word(dprod)]])
    for name, values in (("V1", v1), ("SCNT", scnt), ("VPRIM", vprime)):
        rows = None if values is None else [[word(x) for x in values]]
        lines += format_lines(name, Shape.VECTOR, rows)
    return lines


def test_subr_reference() -> None:
    dprod, v1, scnt, vprime, sl1 = subr_reference(
        2.0, [0.5, 1.0, 2.0], [0.25, -2.0, 0.01]
    )
    assert dprod is not None
    assert math.isclose(dprod, -1.855)
    assert v1 == [1.0, 2.0, 4.0]
    assert scnt == [1 / math.cos(x) for x in (1.0, 2.0, 4.0)]
    assert vprime == [0.25, 2.0, 0]
    assert isinstance(vprime[2], int)
    assert not sl1
    _, _, scnt, vprime, _ = subr_reference(
        2.0, [0.5, 3.14159265, 1.0], [0.25, -2.0, 0.01]
    )
    assert scnt[1] == 0.0
    assert vprime is None


def test_subr_runs() -> None:
    data = (PROGRAMS / "1964-subr.data").read_text()
    result = run_files(
        "1964-subr.genie", "1964-subr-driver.genie", entry="RUNSU", data=data
    )
    assert result.halt is Halt.HTR, result.detail
    assert result.detail == ""
    want = subr_printout(2.0, [0.5, 1.0, 2.0], [0.25, -2.0, 0.01])
    assert_printout(result.printer, want)
    assert result.printer[-1].split()[-1] == "+0"  # VPRIME_3, the integer 0
    assert result.spirel.machine.lights(SL) == 0


def test_subr_low_path() -> None:
    data = (PROGRAMS / "1964-subr-low.data").read_text()
    result = run_files(
        "1964-subr.genie", "1964-subr-driver.genie", entry="RUNSU", data=data
    )
    assert result.halt is Halt.HTR, result.detail
    want = subr_printout(2.0, [0.5, 3.14159265, 1.0], [0.25, -2.0, 0.01])
    assert_printout(result.printer, want)
    assert result.printer[-1] == "VPRIM"  # never created: the name only
    scnt = result.printer[result.printer.index("SCNT") + 1].split()
    assert scnt[2] == "+0"  # SCNT_2 = 0.0 on LOW
    assert not result.spirel.machine.light_on(SL, light(1))  # SL1, OMIT's SLF
    assert result.spirel.machine.lights(SL) == 0


# ----------------------------------------------------------------- NEWTN


def newtn_reference(
    coef: list[float], guess: list[float]
) -> tuple[list[float], list[float]]:
    """Replicate NEWTN (1964 p.72): Horner's rule over one coefficient
    vector, the 1.001 perturbation, at most 20 iterations and the DELF = 0
    exit.  Return (GUESS, POFR).
    """
    n = len(coef)
    guess = list(guess)
    pofr = [0.0] * n
    for j in range(n):
        ga = guess[j]
        fn = fo = go = 0.0
        for k in range(1, 21):
            fn = 1.0
            for c in coef:
                fn = c + fn * ga
            if k == 1:  # CC = #INIT if 1<K
                fo, go = fn, ga
                ga = 1.001 * ga
                continue
            gs, delf = ga, fn - fo  # INIT
            if delf == 0:
                break  # QUIT
            ga = ga - fn * (ga - go) / delf
            go, fo = gs, fn
        guess[j] = ga
        pofr[j] = fn
    return guess, pofr


def test_newtn_runs() -> None:
    # Review Focus 1, with the one-subscript reading of NEWTN's line 15
    # (COEF_M): COEF is one vector, here x^2 - 3x + 2, roots 1 and 2.
    data = (PROGRAMS / "1964-newtn.data").read_text()
    result = run_files(
        "1964-newtn.genie",
        "1964-newtn-driver.genie",
        entry="RUNNE",
        data=data,
    )
    assert result.halt is Halt.HTR, result.detail
    guess, pofr = newtn_reference([-3.0, 2.0], [0.8, 3.3])
    assert math.isclose(guess[0], 1.0, rel_tol=1e-9)
    assert math.isclose(guess[1], 2.0, rel_tol=1e-9)
    printer = result.printer
    assert printer[:3] == ["DATA C", "DATA G", "G"]
    assert printer[4] == "POFR"
    assert len(printer) == 6
    g = [float(x) for x in printer[3].split()[1:]]
    p = [float(x) for x in printer[5].split()[1:]]
    for got, want in zip(g, guess, strict=True):
        assert math.isclose(got, want, rel_tol=1e-9)
    for got, want in zip(p, pofr, strict=True):
        assert math.isclose(got, want, abs_tol=1e-9)

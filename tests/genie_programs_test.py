"""Run the 1964 GENIE programs of ``programs/genie`` with their drivers."""

from __future__ import annotations

from pathlib import Path

from r1_emulator.cpu import SL, Halt
from r1_emulator.genie import Dialect
from r1_emulator.genie.compiler import compile_file
from r1_emulator.genie.run import run_1964

from .support.genie import assert_printout, compile64

PROGRAMS = Path(__file__).resolve().parents[1] / "programs" / "genie"

# A copy of the DEFINE, FUNCTIONS and REMND lines of 1964-subr.genie
# (1964 p.61).  SUBR itself needs vector code, which comes later; then
# this test compiles the file instead.
REMND_COPY = """\
    DEFINE
    FUNCTIONS REMND,INT
    REMND(A,B) = A/B - INT(A/B)
    DEFINE
LEAVE
"""


def test_poly_driver() -> None:
    programs = [
        p
        for name in ("1964-poly.genie", "1964-poly-driver.genie")
        for p in compile_file(PROGRAMS / name, Dialect.GENIE_1964).programs
    ]
    data = (PROGRAMS / "1964-poly.data").read_text()
    result = run_1964(programs, entry="RUNPO", data=data)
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
    driver = (PROGRAMS / "1964-remnd-driver.genie").read_text()
    programs = compile64(REMND_COPY).programs + compile64(driver).programs
    result = run_1964(programs, entry="RUNRE")
    assert result.halt is Halt.HTR, result.detail
    assert_printout(
        result.printer,
        ["RX    +5.000000000000e-01", "RY    +5.000000000000e-01"],
    )

"""Run the 1964 GENIE demo programs of ``programs/genie`` (demos-1964.md).

Each demo's ``.expected.txt`` holds its exact printer lines; floats are
compared within `assert_printout`'s tolerance.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from r1_emulator.cpu import Halt
from r1_emulator.genie import Dialect
from r1_emulator.genie.compiler import compile_file
from r1_emulator.genie.run import RunResult, run_1964

from .support.genie import assert_printout

PROGRAMS = Path(__file__).resolve().parents[1] / "programs" / "genie"
DEMOS = (
    "arith",
    "functions",
    "control",
    "booleans",
    "io",
    "matrices",
    "scope",
)


def run_demo(name: str, data_frames: tuple[int, ...] = ()) -> RunResult:
    """Compile and run ``demo-1964-NAME.genie``, with its data if any."""
    path = PROGRAMS / f"demo-1964-{name}.genie"
    data = path.with_suffix(".data")
    programs = compile_file(path, Dialect.GENIE_1964).programs
    return run_1964(
        programs,
        data=data.read_text() if data.exists() else "",
        data_frames=data_frames,
    )


def expected(name: str) -> list[str]:
    """Return the printer lines ``demo-1964-NAME.expected.txt`` holds."""
    path = PROGRAMS / f"demo-1964-{name}.expected.txt"
    return path.read_text().splitlines()


@pytest.mark.parametrize("name", DEMOS)
def test_demo(name: str) -> None:
    result = run_demo(name)
    assert result.halt is Halt.HTR, result.detail
    assert result.detail == ""
    assert_printout(result.printer, expected(name))


def test_demo_io_read() -> None:
    # io punches KEEP (SPIREL's scalar form); io-read READs that tape.
    punched = run_demo("io").punch
    assert punched
    result = run_demo("io-read", tuple(punched))
    assert result.halt is Halt.HTR, result.detail
    assert result.detail == ""
    assert_printout(result.printer, expected("io-read"))


def test_demo_scope_draws_one_frame() -> None:
    # Sine against XS and cosine against its index, on one picture:
    # 65 + 65 data points, an 11 x 11 grid, two axes of 128 dots and 454
    # dots of label (demos-1964.md).
    frames = run_demo("scope").spirel.machine.scope.frames()
    assert [len(f) for f in frames] == [65 + 65 + 121 + 2 * 128 + 454]

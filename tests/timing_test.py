"""The timing model used to run the emulator at the real machine's speed."""

from __future__ import annotations

import pytest

from r1_emulator.era import Era
from r1_emulator.timing import Timing, timing_for


def test_electrostatic_order_is_25_us() -> None:
    assert timing_for(Era.Y1962).order_seconds == pytest.approx(25e-6)


def test_superset_uses_ampex() -> None:
    assert timing_for(None).order_seconds == pytest.approx(7e-6)


def test_rca_core_order_is_9_us() -> None:
    assert timing_for(Era.Y1966).order_seconds == pytest.approx(9e-6)


def test_ampex_era_order_is_7_us() -> None:
    assert timing_for(Era.Y1968).order_seconds == pytest.approx(7e-6)


@pytest.mark.parametrize("era", [Era.Y1961, Era.Y1963])
def test_electrostatic_before_1966(era: Era) -> None:
    assert timing_for(era).order_seconds == pytest.approx(25e-6)


def test_printer_is_300_lines_a_minute() -> None:
    assert timing_for(None).printer_line_seconds == pytest.approx(0.2)
    assert timing_for(Era.Y1962).printer_line_seconds == pytest.approx(0.2)


def test_timing_is_frozen() -> None:
    timing = timing_for(None)
    assert isinstance(timing, Timing)
    with pytest.raises(AttributeError):
        timing.order_seconds = 1.0  # type: ignore[misc]

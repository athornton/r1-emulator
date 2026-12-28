"""BINDC (*155), binary to decimal, as a stand-in (planner's call 137)."""

from __future__ import annotations

import pytest

from r1_emulator.asm import printer_char
from r1_emulator.cpu import Halt
from r1_emulator.genie.bindc import BINDC, bindc_text, install
from r1_emulator.spirel import GenieSpirel1964, Spirel1968
from r1_emulator.word import WORD_MASK, float_word, int_to_word


def hexad_text(t4: int, t5: int) -> str:
    return "".join(
        printer_char(t >> 6 * (8 - k) & 0o77)
        for t in (t4, t5)
        for k in range(9)
    )


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (0, "                +0"),
        (1, "                +1"),
        (-1, "                -1"),
        (-469, "              -469"),
        (2**47 - 1, "  +140737488355327"),
    ],
)
def test_integers_are_blanks_a_sign_and_digits(value: int, text: str) -> None:
    assert bindc_text(int_to_word(value)) == text


def test_minus_zero() -> None:
    minus_zero = WORD_MASK >> 6  # exponent +0, mantissa all ones
    assert bindc_text(minus_zero) == "                -0"


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (46.9, "+4.690000000000+01"),
        (-46.9, "-4.690000000000+01"),
        (1.5e-30, "+1.500000000000-30"),
        (-1.0, "-1.000000000000+00"),
        (2 / 3, "+6.666666666667-01"),
    ],
)
def test_floats_take_eighteen_characters(value: float, text: str) -> None:
    got = bindc_text(float_word(value))
    assert got == text
    assert len(got) == 18


@pytest.mark.parametrize("layout", [GenieSpirel1964, Spirel1968])
def test_the_call_fills_t4_and_t5(
    layout: type[GenieSpirel1964 | Spirel1968],
) -> None:
    s = layout()
    install(s)
    m = s.machine
    m.a[4] = float_word(-46.9)
    m.a[6], m.a[7] = 0o123, 0o456
    bs = list(m.b[1:7])
    assert s.call(BINDC) is Halt.HTR
    assert hexad_text(m.a[4], m.a[5]) == "-4.690000000000+01"
    assert (m.a[6], m.a[7]) == (0o123, 0o456)
    assert list(m.b[1:7]) == bs
    assert "bindc-form" in s.reconstructions_used


def test_install_is_once_and_named() -> None:
    s = GenieSpirel1964()
    install(s)
    pointer = s.take(0)
    install(s)
    assert s.take(0) == pointer
    assert "*155" in s.stand_in_names()


def test_not_provided_unless_installed() -> None:
    assert BINDC not in GenieSpirel1964().stand_ins
    assert BINDC not in Spirel1968().stand_ins

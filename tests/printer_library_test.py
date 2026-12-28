"""Run the SPIREL library's printer routines transcribed from 102726235.

Each routine is loaded into a `r1_emulator.spirel.Spirel` machine with
the print matrix *116, called with ``TSR *P``, and what it sets up or
prints is compared with a model of its write-up.  See
programs/spirel-231-exint.md and the other ``.md`` files for the pages.
"""

from __future__ import annotations

import random
from fractions import Fraction
from pathlib import Path

import pytest

from r1_emulator.asm import assemble, assemble_file
from r1_emulator.cpu import IL, SL, Halt
from r1_emulator.devices import PRINTER_CHARS
from r1_emulator.spirel import PRINT_MATRIX, PRINT_MATRIX_LENGTH, Spirel
from r1_emulator.word import (
    EXP_BITS,
    MAG_BITS,
    exponent,
    float_word,
    int_to_word,
    mant_to_int,
    oc_to_int,
)

PROGRAMS = Path(__file__).parent.parent / "programs"
WIDTH = 108
"""Printer positions on a line."""


def spirel_with(number: int, slug: str) -> Spirel:
    s = Spirel()
    s.load(number, PROGRAMS / f"spirel-{number:o}-{slug}.oct")
    s.print_matrix()
    return s


def set_up(s: Spirel, text: str) -> None:
    """Put ``text`` in the print matrix, position 1 first; blanks are holes."""
    m = s.machine
    base = m.mem[PRINT_MATRIX] & 0o77777
    for col, ch in enumerate(text):
        if ch == " ":
            continue
        code = PRINTER_CHARS.index(ch)
        bit = 107 - col
        word = base + 2 * code + (0 if bit >= 54 else 1)
        m.mem[word] |= 1 << (bit % 54)


def octal_matches_source(slug: str) -> None:
    """Check that the ``.ap1`` assembles to the ``.oct`` word for word."""
    words = assemble_file(PROGRAMS / f"spirel-{slug}.ap1").block()
    listing = {}
    for line in (PROGRAMS / f"spirel-{slug}.oct").read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        addr, rest = line.split(None, 1)
        listing[int(addr, 8)] = int(rest.split(";")[0].replace(" ", ""), 8)
    assert words == [listing[k] for k in range(1, len(words) + 1)]


# --- the print matrix (planner's call 143) ----------------------------------


def test_print_matrix_is_a_cleared_block_at_116() -> None:
    s = Spirel()
    first = s.print_matrix()
    cw = s.machine.mem[PRINT_MATRIX]
    assert cw >> 39 == PRINT_MATRIX_LENGTH
    assert cw & 0o77777 == first
    assert s.machine.mem[first : first + PRINT_MATRIX_LENGTH] == [0] * 0o200
    assert s.print_matrix_line() == ""


def test_prn_prints_the_print_matrix() -> None:
    s = Spirel()
    s.print_matrix()
    set_up(s, "  12.5")
    orders = assemble(" PRN *116\n HTR CC\n END\n").block()
    start = s.take(len(orders))
    s.machine.load_words(start, orders)
    s.machine.start(start)
    s.machine.run(2)
    assert s.machine.printer.lines == ["  12.5"]


# --- *231 EXACT INTEGER PRINT (p.143-146) -----------------------------------


POINT = 93
"""*231 puts the decimal point in print position 93 (p.143)."""


def exint_model(word: int) -> str | None:
    """Return what p.143 says *231 sets up for ``word``; None for a hang.

    Exponents 06-37 are exact, 01-05 give the integer part, 00 gives
    ``0.``, and 40-77 (negative) hang on a Class 5.  The minus sign is
    immediately to the left of the digits.
    """
    e = oc_to_int(exponent(word), EXP_BITS)
    if e < 0 or exponent(word) == 0o77:
        return None
    m = mant_to_int(word)
    value = Fraction(m, 1 << MAG_BITS) * 256**e
    digits = str(abs(value.numerator) // value.denominator)
    if m < 0:
        digits = "-" + digits
    return " " * (POINT - 1 - len(digits)) + digits + "."


def exint(s: Spirel, word: int) -> Halt:
    s.machine.a[7] = word
    return s.call(0o231, 1_000_000)


def test_exint_octal_matches_its_source() -> None:
    octal_matches_source("231-exint")


@pytest.mark.parametrize(
    "x",
    [
        1.0,
        2.0,
        3.75,
        255.5,
        12345.0,
        -12345.0,
        -3.75,
        2.0**40 + 1,
        1e20,
        -(2.0**60),
        2.0**247 * 1.5,
        -(2.0**247),
    ],
)
def test_exint_sets_up_the_exact_integer(x: float) -> None:
    s = spirel_with(0o231, "exint")
    word = float_word(x)
    assert exint(s, word) is Halt.HTR
    assert s.print_matrix_line() == exint_model(word)


def test_exint_in_every_positive_exponent() -> None:
    rng = random.Random(231)
    for e in range(0o40):
        for _ in range(4):
            mant = rng.randrange(1 << (MAG_BITS - 8), 1 << MAG_BITS)
            if rng.random() < 0.5:
                mant = -mant
            word = int_to_word(mant, e)
            s = spirel_with(0o231, "exint")
            assert exint(s, word) is Halt.HTR, f"exponent {e:o}"
            assert s.print_matrix_line() == exint_model(word)


def test_exint_of_exponent_zero_is_zero() -> None:
    s = spirel_with(0o231, "exint")
    assert exint(s, int_to_word(12345)) is Halt.HTR
    assert s.print_matrix_line() == " " * (POINT - 2) + "0."


@pytest.mark.parametrize("x", [0.5, 1 / 512, -1 / 512, 2.0**-100])
def test_exint_hangs_on_a_negative_exponent(x: float) -> None:
    s = spirel_with(0o231, "exint")
    assert exint(s, float_word(x)) is Halt.HANG
    assert s.machine.halt_detail == "class 5 OP3=4"
    assert s.machine.u == (1 << 54) - 1
    assert s.print_matrix_line() == ""


def test_exint_leaves_positions_1_to_6_and_94_to_108() -> None:
    s = spirel_with(0o231, "exint")
    set_up(s, "ABCDEF" + " " * (POINT - 6) + "GHIJKLMNOPQRSTU")
    assert exint(s, float_word(-987.0)) is Halt.HTR
    want = exint_model(float_word(-987.0))
    assert want is not None
    assert s.print_matrix_line() == "ABCDEF" + want[6:] + "GHIJKLMNOPQRSTU"


def test_exint_adds_to_what_the_matrix_holds() -> None:
    """It ORs its digits in and clears nothing; SPIREL clears PM (p.80)."""
    s = spirel_with(0o231, "exint")
    set_up(s, " " * 9 + "X")
    assert exint(s, float_word(5.0)) is Halt.HTR
    want = exint_model(float_word(5.0))
    assert want is not None
    assert s.print_matrix_line() == want[:9] + "X" + want[10:]


def test_exint_restores_registers_and_turns_lights_off() -> None:
    s = spirel_with(0o231, "exint")
    m = s.machine
    m.a[4:7] = [11, 22, 33]
    m.b[1:6] = [1, 2, 3, 4, 5]
    m.set_lights(SL, 0o77777)
    m.set_lights(IL, 0o77777)
    assert exint(s, float_word(-5.0)) is Halt.HTR
    assert m.a[4:7] == [11, 22, 33]
    assert m.b[1:6] == [1, 2, 3, 4, 5]
    assert m.lights(SL) == 0o77776  # sense light 15 off
    assert m.lights(IL) == 0o73777  # indicator light 4 (MOV) off

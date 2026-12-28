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
from r1_emulator.cpu import IL, SL, Halt, Switch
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


# --- *211 DEC PRINT (p.133-139) ---------------------------------------------


def decprn_format(columns: list[tuple[int, int]]) -> list[int]:
    """Return the format words for ``(spacing, places)`` columns (p.133).

    Each column is three triads, two of spacing and one of places, six
    columns to a word, and the last word is zero.
    """
    triads = [(sp << 3 | pl) for sp, pl in columns]
    words = []
    for k in range(0, len(triads), 6):
        group = triads[k : k + 6] + [0] * (6 - len(triads[k : k + 6]))
        word = 0
        for t in group:
            word = word << 9 | t
        words.append(word)
    if words[-1]:
        words.append(0)
    return words


def decprn_field(word: int, places: int) -> tuple[str, str]:
    """Return a number's integer digits (with sign) and its fraction.

    Integers (exponent 00) print with no point.  A float is rounded to
    ``places`` places, and its sign is kept when it rounds to zero.
    """
    if exponent(word) == 0:
        return str(mant_to_int(word)), ""
    value = Fraction(mant_to_int(word), 1 << MAG_BITS) * 256 ** oc_to_int(
        exponent(word), EXP_BITS
    )
    scaled = int(abs(value) * 10**places + Fraction(1, 2))
    whole, frac = divmod(scaled, 10**places)
    sign = "-" if value < 0 else ""
    return sign + str(whole), "." + (f"{frac:0{places}d}" if places else "")


def decprn_model(
    words: list[int], columns: list[tuple[int, int]], *, point: bool = True
) -> list[str]:
    """Return the lines p.133-134 say *211 prints for ``words``.

    Each column's right-most integer position is the previous one's plus
    its spacing, starting from position 1.  The point follows it, then the
    decimal places; the sign is just left of the digits.  With
    ``point=False`` (SL13 locked on) a float's point and places are left
    out.
    """
    lines = []
    for k in range(0, len(words), len(columns)):
        line = [" "] * WIDTH
        rmip = 1
        for word, (spacing, places) in zip(
            words[k : k + len(columns)], columns, strict=False
        ):
            rmip += spacing
            whole, frac = decprn_field(word, places)
            if not point:
                frac = ""
            for i, ch in enumerate(reversed(whole)):
                line[rmip - 1 - i] = ch
            for i, ch in enumerate(frac):
                line[rmip + i] = ch
        lines.append("".join(line).rstrip())
    return lines


def decprn(
    s: Spirel,
    words: list[int],
    columns: list[tuple[int, int]],
    *,
    lights: int = 0,
    count_form: bool = False,
) -> Halt:
    """Call *211 on ``words`` as a vector at *232, as p.134 does."""
    m = s.machine
    first = s.vector(0o232, words)
    source = " TSR *211\n"
    source += "".join(f" OCT {w:o}\n" for w in decprn_format(columns))
    source += " HTR CC\n END\n"
    orders = assemble(source).block()
    start = s.take(len(orders))
    m.load_words(start, orders)
    m.b[3] = len(columns)
    if count_form:
        m.a[7] = len(words) << 39 | (first - 1)
    else:
        m.a[7] = m.mem[0o232]
    m.set_lights(SL, lights)
    m.start(start)
    halt = m.run(5_000_000)
    if halt is Halt.HTR and m.cc != start + len(orders):
        return Halt.HANG
    return halt


def floats(*xs: float) -> list[int]:
    return [float_word(x) for x in xs]


SL13, SL14, SL15 = 0o00004, 0o00002, 0o00001
"""Sense lights 13, 14 and 15 (light 1 is the high-order bit)."""


def test_decprn_octal_matches_its_source() -> None:
    octal_matches_source("211-decprn")


def test_decprn_the_first_calling_sequence_on_p134() -> None:
    """Seven columns, one place, 10 (octal) apart, from 20 past position 1."""
    s = spirel_with(0o211, "decprn")
    columns = [(0o20, 1)] + [(0o10, 1)] * 6
    xs = floats(1.3, -2.5, 3.14159, 100.0, 0.06, -0.04, 12345.678)
    xs += floats(7, 8, 9, 10, 11, 12, 13.5)
    assert decprn(s, xs, columns, lights=SL15) is Halt.HTR
    assert s.machine.printer.lines == decprn_model(xs, columns)
    assert s.machine.printer.lines == [
        "                1.3    -2.5     3.1   100.0     0.1    -0.0 12345.7",
        "                7.0     8.0     9.0    10.0    11.0    12.0    13.5",
    ]
    assert s.print_matrix_line() == ""  # cleared after printing


def test_decprn_the_second_calling_sequence_on_p134() -> None:
    """SL14: ten columns set up, not printed, from a count and address."""
    s = spirel_with(0o211, "decprn")
    columns = [(0o20, 1)] + [(0o10, 1)] * 9
    xs = floats(*(k + 0.3 for k in range(1, 15)))
    assert decprn(s, xs[:10], columns, lights=SL14, count_form=True) is (
        Halt.HTR
    )
    assert s.machine.printer.lines == []
    assert [s.print_matrix_line()] == decprn_model(xs[:10], columns)


@pytest.mark.parametrize("places", range(8))
def test_decprn_rounds_to_each_number_of_places(places: int) -> None:
    rng = random.Random(211 + places)
    xs: list[float] = []
    while len(xs) < 12:
        x = rng.uniform(-9999, 9999) / 10 ** rng.randrange(0, 4)
        frac = abs(x) * 10**places % 1
        if 0.01 < frac < 0.49 or 0.51 < frac < 0.99:  # away from a tie
            xs.append(x)
    columns = [(0o16, places)] * 3
    s = spirel_with(0o211, "decprn")
    assert decprn(s, floats(*xs), columns) is Halt.HTR
    assert s.machine.printer.lines == decprn_model(floats(*xs), columns)


def test_decprn_spacings() -> None:
    columns = [(1, 0), (0o12, 2), (0o25, 3), (0o7, 0), (0o14, 1), (0o40, 4)]
    columns += [(0o11, 1)]
    xs = floats(3, 2.5, -1.125, 9, 0.72, 1.0625, -4)
    s = spirel_with(0o211, "decprn")
    assert decprn(s, xs, columns) is Halt.HTR
    assert s.machine.printer.lines == decprn_model(xs, columns)


def test_decprn_prints_integers_without_a_point() -> None:
    columns = [(5, 0), (5, 2), (5, 7)]
    ns = [int_to_word(n) for n in (0, 7, -42, 123456, -1, 99)]
    s = spirel_with(0o211, "decprn")
    assert decprn(s, ns, columns) is Halt.HTR
    assert s.machine.printer.lines == ["     0    7  -42", "123456   -1   99"]
    assert s.machine.printer.lines == decprn_model(ns, columns)


def test_decprn_a_float_with_no_places_keeps_its_point() -> None:
    columns = [(5, 0)] * 3
    xs = floats(5.0, -5.6, 0.4)
    s = spirel_with(0o211, "decprn")
    assert decprn(s, xs, columns, lights=SL13) is Halt.HTR
    assert s.machine.printer.lines == ["     5.  -6.   0."]


def test_decprn_with_sense_light_13_locked_on() -> None:
    """No point, and no places either; the write-up names only the point."""
    columns = [(5, 0), (5, 0), (5, 0), (5, 1)]
    xs = floats(5.0, -5.6, 0.4, 2.31)
    s = spirel_with(0o211, "decprn")
    s.machine.set_toggle(SL, 13, Switch.UP)
    assert decprn(s, xs, columns) is Halt.HTR
    assert s.machine.printer.lines == ["     5   -6    0    2"]
    assert s.machine.printer.lines == decprn_model(xs, columns, point=False)


def test_decprn_rounds_a_tie_down() -> None:
    """TENTH is 0.1 cut short, so a half rounds down (a difference)."""
    s = spirel_with(0o211, "decprn")
    assert decprn(s, floats(1.25, 0.125), [(3, 1), (5, 2)]) is Halt.HTR
    assert s.machine.printer.lines == ["   1.2  0.12"]


def test_decprn_a_short_last_line() -> None:
    columns = [(6, 1)] * 3
    xs = floats(1.5, 2.5, 3.5, 4.5, 5.5)
    s = spirel_with(0o211, "decprn")
    assert decprn(s, xs, columns) is Halt.HTR
    assert s.machine.printer.lines == decprn_model(xs, columns)


def test_decprn_clears_the_matrix_on_entry_unless_sl14() -> None:
    columns = [(5, 1)]
    for lights, kept in ((0, False), (SL14, True)):
        s = spirel_with(0o211, "decprn")
        set_up(s, " " * 20 + "X")
        assert decprn(s, floats(2.5), columns, lights=lights) is Halt.HTR
        if kept:
            assert s.print_matrix_line() == "     2.5" + " " * 12 + "X"
        else:
            assert s.machine.printer.lines == ["     2.5"]


def test_decprn_sl15_restores_the_page() -> None:
    for lights, pag in ((0, False), (SL15, True)):
        s = spirel_with(0o211, "decprn")
        s.machine.trace = []
        assert decprn(s, floats(1.5), [(4, 1)], lights=lights) is Halt.HTR
        assert any("PAG" in t for t in s.machine.trace) is pag


def test_decprn_restores_the_other_registers() -> None:
    s = spirel_with(0o211, "decprn")
    m = s.machine
    m.a[4:7] = [11, 22, 33]
    m.b[1:3] = [1, 2]
    m.b[4:6] = [4, 5]
    assert decprn(s, floats(1.5, 2.5), [(4, 1), (4, 1)]) is Halt.HTR
    assert m.a[4:7] == [11, 22, 33]
    assert [m.b[1], m.b[2], m.b[4], m.b[5]] == [1, 2, 4, 5]

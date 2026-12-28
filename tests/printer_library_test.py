"""Run the SPIREL library's printer routines transcribed from 102726235.

Each routine is loaded into a `r1_emulator.spirel.Spirel` machine with
the print matrix *116, called with ``TSR *P``, and what it sets up or
prints is compared with a model of its write-up.  See
programs/spirel-231-exint.md and the other ``.md`` files for the pages.
"""

from __future__ import annotations

import math
import random
import re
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


# --- *252 PRINTER GENERAL PLOT (p.94-107) -----------------------------------

AXES, OPEN_GRID, CLOSED_GRID, BORDER, NO_TITLE, Y_RANGE, X_RANGE = (
    0o40000 >> k for k in range(7)
)
"""Sense lights 1-7, *252's options (p.94)."""

FIELD = 101
"""Plot lines and plot columns: 100 x 100 at a resolution of 2 (p.94)."""

TITLE = " " * 54 + "Y VS X"
"""The title SETPM sets up at print position 55 (listing lines 210-212)."""


def plotter(
    *,
    values: list[float] | None = None,
    rows: list[list[float]] | None = None,
    lights: int = 0,
    ranges: tuple[float, float, float, float] | None = None,
) -> tuple[Spirel, list[str]]:
    """Plot a vector (against its index) or a two-row matrix with *252.

    ``ranges`` is (T4, T5, T6, T7): Y max and min, X max and min, used with
    SL6 and SL7.  Returns the machine and the printed lines.
    """
    s = spirel_with(0o252, "plotter")
    s.use_printer_stand_ins()
    if rows is not None:
        s.matrix(0o250, [[float_word(v) for v in row] for row in rows])
    else:
        assert values is not None
        s.vector(0o250, [float_word(v) for v in values])
    m = s.machine
    m.b[1] = 0o250
    m.set_lights(SL, lights)
    if ranges is not None:
        m.a[4:8] = [float_word(v) for v in ranges]
    assert s.call(0o252, 5_000_000) is Halt.HTR, m.halt_detail
    return s, m.printer.lines


def plot_field(lines: list[str], *, title: bool = True) -> list[str]:
    """Return the 101 lines of the plot itself, padded to 108 positions."""
    start = 1 if title else 0
    return [line.ljust(WIDTH) for line in lines[start : start + FIELD]]


def plotted(field: list[str]) -> set[tuple[int, int]]:
    """Return the (line, column) of every point, counted from 0."""
    return {
        (row, col)
        for row, line in enumerate(field)
        for col, ch in enumerate(line[7:], start=7)
        if ch == "*"
    }


def plot_step(v: float, lo: float, hi: float) -> int:
    """Where *252 puts V between LO and HI: 0-100 (listing lines 157-200).

    It scales to 1-201 and halves, dropping the fraction: a resolution
    of 2 (p.94).
    """
    return int(((v - lo) / (hi - lo) * 200 + 1) / 2)


def plot_model(
    xs: list[float],
    ys: list[float],
    x_range: tuple[float, float],
    y_range: tuple[float, float],
) -> set[tuple[int, int]]:
    """Return the points of p.94: Y up the page, X across from column 8."""
    return {
        (100 - plot_step(y, *y_range), 7 + plot_step(x, *x_range))
        for x, y in zip(xs, ys, strict=True)
    }


def scale_factor(top: float) -> float:
    """Return the power of ten that brings |TOP| into [1, 9.9995)."""
    q = math.floor(math.log10(abs(top)))
    if abs(top) / 10.0**q >= 9.9995:  # TENSCL's bound
        q += 1
    return 10.0**q


def factors(lines: list[str]) -> tuple[float, float]:
    """Return the vertical and horizontal scale factors printed last.

    Their digits are BINDC's, a stand-in (reconstruction bindc-form), so
    only their values are checked.
    """
    found = re.fullmatch(
        r" {9}MULTIPLY VERTICAL SCALE BY (\S{18}) {7}"
        r"MULTIPLY HORIZONTAL SCALE BY (\S{18})",
        lines[-1],
    )
    assert found, lines[-1]
    return tuple(  # type: ignore[return-value]
        float(text[:-3] + "e" + text[-3:]) for text in found.groups()
    )


def test_plotter_octal_matches_its_source() -> None:
    octal_matches_source("252-plotter")


def test_plotter_plots_a_vector_against_its_index() -> None:
    ys = [3.0, -1.5, 7.25, 4.0, 0.5, 9.0, 2.0, -2.0, 6.5, 5.0, 8.0, 1.0]
    xs = [float(k) for k in range(1, len(ys) + 1)]
    _, lines = plotter(values=ys)
    assert lines[0] == TITLE
    field = plot_field(lines)
    assert plotted(field) == plot_model(xs, ys, (1, 12), (-2, 9))


def test_plotter_plots_the_rows_of_a_matrix_against_each_other() -> None:
    xs = [0.3, 2.9, 1.7, -0.8, 4.4, 3.6, 1.1]
    ys = [12.5, -3.0, 40.0, 7.5, 22.0, 31.0, 0.0]
    _, lines = plotter(rows=[xs, ys])
    field = plot_field(lines)
    assert plotted(field) == plot_model(xs, ys, (-0.8, 4.4), (-3, 40))


def test_plotter_labels_ten_intervals_with_scaled_values() -> None:
    ys = [float(k) for k in range(1, 11)]
    _, lines = plotter(values=ys)
    field = plot_field(lines)
    labels = [field[row][:6] for row in range(0, FIELD, 10)]
    assert labels == [f"{(10 - 0.9 * j) / 10:+.3f}" for j in range(11)]
    assert all(field[row][:7].isspace() for row in range(FIELD) if row % 10)
    xs = [(1 + 0.9 * j) / 10 for j in range(11)]
    assert lines[-3] == "".join(f"  {x:+.3f}  " for x in xs).rstrip()
    assert factors(lines) == (10.0, 10.0)


@pytest.mark.parametrize(
    ("top", "bottom"),
    [(100.0, 1.0), (0.04, 0.003), (-250.0, -7.0), (9.9999, 0)],
)
def test_plotter_scale_factors(top: float, bottom: float) -> None:
    ys = [bottom, (top + bottom) / 2, top]
    _, lines = plotter(values=ys)
    big = max(abs(top), abs(bottom))
    assert factors(lines) == pytest.approx((scale_factor(big), 1.0))


def test_plotter_the_title_is_left_to_the_caller_with_sl5() -> None:
    _, lines = plotter(values=[1.0, 2.0, 3.0], lights=NO_TITLE)
    assert TITLE not in lines
    assert len(lines) == FIELD + 4  # field, blank, X labels, blank, factors
    assert lines[0].startswith("+3.000")


def test_plotter_axes_within_the_range_of_the_data() -> None:
    xs = [float(x) for x in range(-5, 6)]
    ys = [2 * x + 1 for x in xs]
    _, lines = plotter(rows=[xs, ys], lights=AXES)
    field = plot_field(lines)
    # ZTEST and YZTEST step a tenth of a scale division at a time and stop
    # within half a step of zero (listing lines 236-264).
    zero_row = round(11 * 100 / 20)
    zero_col = 7 + round(5 * 100 / 10)
    for row, line in enumerate(field):
        if row == zero_row:
            ticks = "".join(line[7 + 10 * k] for k in range(11))
            assert set(ticks) <= {"+", "*"}
            assert set(line[7:]) <= {"+", "-", "*", ","}
        else:
            assert line[zero_col] in {",", "*"}
    # A point on the vertical axis is struck over by its comma (code 32):
    # SETUP clears only "+" and "-" under points, and our printer shows
    # the higher code where two are struck at one position.
    model = plot_model(xs, ys, (-5, 5), (-9, 11))
    on_axis = {(row, col) for row, col in model if col == zero_col}
    assert on_axis == {(50, zero_col)}
    assert field[50][zero_col] == ","
    assert plotted(field) == model - on_axis


def test_plotter_no_axes_outside_the_range_of_the_data() -> None:
    _, lines = plotter(values=[2.0, 5.0, 3.0], lights=AXES)
    field = plot_field(lines)
    assert all(set(line[7:]) <= {" ", "*"} for line in field)


def test_plotter_open_grid() -> None:
    _, lines = plotter(values=[2.0, 5.0, 3.0], lights=OPEN_GRID)
    field = plot_field(lines)
    for row, line in enumerate(field):
        marks = {col: ch for col, ch in enumerate(line[7:], 7) if ch != " "}
        grid = {7 + 10 * k: "+" for k in range(11)} if row % 10 == 0 else {}
        assert {c: ch for c, ch in marks.items() if ch != "*"} == {
            c: ch for c, ch in grid.items() if marks.get(c) != "*"
        }


def test_plotter_closed_grid() -> None:
    _, lines = plotter(values=[2.0, 5.0, 3.0], lights=CLOSED_GRID)
    field = plot_field(lines)
    rule = ("+" + "-" * 9) * 10 + "+"
    rules = "," + ("         ,") * 10
    for row, line in enumerate(field):
        want = rule if row % 10 == 0 else rules
        got = line[7:]
        assert all(g in {w, "*"} for g, w in zip(got, want, strict=True))


def test_plotter_border() -> None:
    _, lines = plotter(values=[2.0, 5.0, 3.0], lights=BORDER)
    field = plot_field(lines)
    rule = ("+" + "-" * 9) * 10 + "+"
    for row in (0, 100):
        got = field[row][7:]
        assert all(g in {w, "*"} for g, w in zip(got, rule, strict=True))
    for line in field[1:100]:
        assert line[7] in {",", "*"}
        assert line[107] in {",", "*"}
        assert set(line[8:107]) <= {" ", "*"}


def test_plotter_takes_its_ranges_from_t4_to_t7_with_sl6_and_sl7() -> None:
    ys = [3.0, 7.0, 12.0, 15.0]
    xs = [1.0, 2.0, 3.0, 4.0]
    _, lines = plotter(
        values=ys, lights=Y_RANGE | X_RANGE, ranges=(20.0, 0.0, 8.0, 0.0)
    )
    field = plot_field(lines)
    assert plotted(field) == plot_model(xs, ys, (0, 8), (0, 20))
    assert field[0][:6] == "+2.000"
    assert field[100][:6] == "+0.000"
    assert lines[-3].split() == [f"{0.8 * j:+.3f}" for j in range(11)]
    assert factors(lines) == (10.0, 1.0)


def test_plotter_restores_registers_and_lights() -> None:
    s = spirel_with(0o252, "plotter")
    s.use_printer_stand_ins()
    s.vector(0o250, [float_word(v) for v in (1.0, 4.0, 2.0)])
    m = s.machine
    m.a[4:8] = [11, 22, 33, 44]
    m.b[1:6] = [0o250, 2, 3, 4, 5]
    m.set_lights(SL, AXES | BORDER | 0o77)
    assert s.call(0o252, 5_000_000) is Halt.HTR
    assert m.a[4:8] == [11, 22, 33, 44]
    assert m.b[1:6] == [0o250, 2, 3, 4, 5]
    assert m.lights(SL) == AXES | BORDER | 0o77


def test_plotter_used_bindc_and_the_matrix_form_of_xcwd() -> None:
    s, _ = plotter(values=[1.0, 2.0])
    assert {0o126, 0o127, 0o152, 0o155} <= s.stand_ins
    assert s.reconstructions_used == {"bindc-form"}


# --- the stand-ins *252 needs (planner's call 145) --------------------------


def test_matrix_lays_out_a_standard_matrix() -> None:
    s = Spirel()
    m = s.machine
    first = s.matrix(0o250, [[1, 2, 3], [4, 5, 6]])
    assert m.mem[0o250] == (2 << 39 | 1 << 27 | 0o4402 << 15 | first - 1)
    for p in range(2):
        row = m.mem[first + p]
        assert row >> 27 == 3 << 12 | 1
        assert row >> 15 & 0o7777 == 0o0004
    s.machine.b[1], s.machine.b[2] = 2, 3
    prog = assemble(" SB1 @2\n SB2 @3\n CLA *250\n HTR CC\n END\n").block()
    start = s.take(len(prog))
    m.load_words(start, prog)
    m.start(start)
    assert m.run(100) is Halt.HTR
    assert m.u == 6


def test_xcwd_04yz_makes_a_matrix_of_zeros() -> None:
    s = Spirel()
    m = s.machine
    m.a[7] = 3 << 39 | 0o0420 << 27 | 5 << 15 | 0o250
    _xcwd_call(s)
    assert m.mem[0o250] >> 39 == 3
    first = (m.mem[0o250] & 0o77777) + 1
    for p in range(3):
        row = m.mem[first + p]
        assert row >> 39 == 5
        start = (row & 0o77777) + 1
        assert m.mem[start : start + 5] == [0] * 5


def _xcwd_call(s: Spirel) -> None:
    prog = assemble(" TSR *126\n HTR CC\n END\n").block()
    start = s.take(len(prog))
    s.machine.load_words(start, prog)
    s.machine.start(start)
    assert s.machine.run(100) is Halt.HTR


def test_setpm_sets_up_hexads_and_prints() -> None:
    s = Spirel()
    s.use_printer_stand_ins()
    s.print_matrix()
    m = s.machine
    word = 0o252525404142250102  # "   ABC 12", 25 the blank
    m.a[7] = word
    m.b[1], m.b[3] = 1, 0o77775  # position -2: the first three are lost
    s.call(0o127)
    assert m.b[3] == 7
    assert s.print_matrix_line() == "ABC 12"
    m.a[7] = word
    m.b[1], m.b[3] = 1, 103  # positions 109 and up are lost
    s.call(0o127)
    m.b[1] = 2
    s.call(0o127)
    assert m.printer.lines == ["ABC 12" + " " * 99 + "ABC"]
    assert m.b[3] == 1
    assert s.print_matrix_line() == ""
    m.b[1] = 4  # short decimal integer: no caller yet
    with pytest.raises(NotImplementedError):
        s.call(0o127)


def test_setpm_mode_3_sets_up_decimal() -> None:
    # (B1) = 3: "general long decimal format of (T7) in 18-position field
    # at print position (B3), and increment (B3) by 18" (SP68 p.III-6),
    # through BINDC; *225 and *226 print their limits this way.
    s = Spirel()
    s.use_printer_stand_ins()
    s.print_matrix()
    m = s.machine
    m.a[7] = float_word(-2.5)
    m.b[1], m.b[3] = 3, 2
    s.call(0o127)
    assert m.b[3] == 20
    assert s.print_matrix_line() == " -2.500000000000+00"
    assert "bindc-form" in s.reconstructions_used


@pytest.mark.parametrize(
    ("p", "q", "want"),
    [(1.0, 3, 1000.0), (2.5, 0o77775, 0.025), (-4.0, 0, -4.0)],
)
def test_pwrtn_multiplies_by_a_power_of_ten(
    p: float, q: int, want: float
) -> None:
    s = Spirel()
    s.use_printer_stand_ins()
    m = s.machine
    m.a[5] = float_word(p)
    m.b[2] = q
    assert s.call(0o152) is Halt.HTR
    assert m.a[5] == float_word(want)
    assert m.b[7] == 0


def test_pwrtn_out_of_range() -> None:
    s = Spirel()
    s.use_printer_stand_ins()
    m = s.machine
    m.a[5] = float_word(1.0)
    m.b[2] = 75
    assert s.call(0o152) is Halt.HTR
    assert m.a[5] == 0
    assert m.b[7] == 1

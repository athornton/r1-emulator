"""*120 FIGDSP, the scope's figurative display (102726235 p.14-28).

The transcription runs as shipped (``data/spirel-120-figdsp.oct``), under
both GENIE SPIRELs, and each call is compared with a model of the
write-up's rules (p.15-16): the field's characters, in cells of a grid
of YLIM lines by XLIM positions over the -1 to +1 square, each drawn
dot by dot from the character table (p.18, ``scope-font-120.txt``).
"""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path

import pytest

from r1_emulator import octfile
from r1_emulator.asm import assemble
from r1_emulator.cpu import Halt
from r1_emulator.genie.bindc import bindc_text, install
from r1_emulator.sample import key_hexad
from r1_emulator.scope import glyph_rows
from r1_emulator.spirel import GenieSpirel1964, Spirel1968
from r1_emulator.word import float_word, int_to_word, to_octal

PROGRAMS = Path(__file__).parent.parent / "programs"
FIGDSP = 0o120
BLANK = 0o25
LAYOUTS = [GenieSpirel1964, Spirel1968]
#: (YLIM, XLIM) for each size (p.16).
SIZES = [(6, 9), (12, 18), (18, 27), (24, 36), (30, 45)]
#: Dot spacing for each size, as a fraction of the square's width 2: the
#: printed DINCR (p.22, p.26).  The pencilled notes say 1/54 ... 1/270;
#: the fifth word is 1/288, and is run as printed.
DOTS = [54, 108, 162, 216, 288]
TOLERANCE = 1e-9

type Layout = type[GenieSpirel1964 | Spirel1968]


def shipped() -> dict[int, int]:
    text = files("r1_emulator").joinpath("data/spirel-120-figdsp.oct")
    return octfile.parse(text.read_text())


def figdsp_words() -> list[int]:
    words = shipped()
    return [words[k] for k in range(1, max(words) + 1)]


class Run:
    """One call of *120 on a new layout."""

    def __init__(
        self,
        layout: Layout,
        mode: int,
        t7: int,
        *,
        line: int = 1,
        position: int = 1,
        size: int = 0,
    ) -> None:
        s = layout()
        install(s)
        s.load_words(FIGDSP, figdsp_words())
        m = s.machine
        m.b[1:5] = [mode & 0o77777, line & 0o77777, position & 0o77777, size]
        m.a[7] = t7
        t4_7 = list(m.a[4:7])
        self.halt = s.call(FIGDSP)
        self.b = list(m.b[1:5])
        self.points = [p.unit() for p in m.scope.screen]
        self.frames = len(m.scope.film)
        self.t4_6_kept = list(m.a[4:7]) == t4_7


def model(
    text: list[int], *, line: int = 1, position: int = 1, size: int = 0
) -> list[tuple[float, float]]:
    """Return the dots the write-up's rules draw for hexads TEXT."""
    ylim, xlim = SIZES[size]
    dot = 2 / DOTS[size]
    dots: list[tuple[float, float]] = []
    if not 1 <= line <= ylim:
        return []
    for k, hexad in enumerate(text):
        cell = position + k
        if not 1 <= cell <= xlim:
            continue
        x0 = -1 + (cell - 1) * 2 / xlim
        y0 = 1 - (line - 1) * 2 / ylim
        dots.extend(
            (x0 + c * dot, y0 - r * dot)
            for r, row in enumerate(glyph_rows(hexad))
            for c in range(6)
            if row >> (5 - c) & 1
        )
    return dots


def same_dots(
    got: list[tuple[float, float]], want: list[tuple[float, float]]
) -> bool:
    if len(got) != len(want):
        return False
    return all(
        abs(gx - wx) < TOLERANCE and abs(gy - wy) < TOLERANCE
        for (gx, gy), (wx, wy) in zip(sorted(got), sorted(want), strict=True)
    )


def hexads(text: str) -> list[int]:
    out = [BLANK if ch == " " else key_hexad(ch) for ch in text]
    assert None not in out
    return [h for h in out if h is not None]


def word_hexads(word: int) -> list[int]:
    return [word >> 6 * (8 - k) & 0o77 for k in range(9)]


def digits(word: int, n: int) -> list[int]:
    return [word >> 3 * (n - 1 - k) & 7 for k in range(n)]


# ---------------------------------------------------------- transcription


def test_corrected_source_assembles_to_the_shipped_octal() -> None:
    source = (PROGRAMS / "spirel-120-figdsp-corrected.ap1").read_text()
    words = {k: assemble(source).words.get(k, 0) for k in range(1, 0o315)}
    table = shipped()
    for code in range(0o100):
        words[0o160 + code] = table[0o160 + code]
    assert {a: to_octal(w) for a, w in words.items()} == {
        a: to_octal(w) for a, w in table.items()
    }


def test_table_holds_the_character_table() -> None:
    table = shipped()
    for code in range(0o100):
        rows = [table[0o160 + code] >> 6 * (8 - r) & 0o77 for r in range(9)]
        assert rows == glyph_rows(code)


def test_corrections_change_only_the_listed_words() -> None:
    printed = octfile.load(PROGRAMS / "spirel-120-figdsp.oct")
    corrected = shipped()
    code = [a for a in printed if a < 0o160 and printed[a] != corrected[a]]
    assert code == [
        0o20, 0o21, 0o22, 0o23, 0o25, 0o30,
        0o37, 0o40, 0o41, 0o42, 0o43, 0o44,
        0o45, 0o46, 0o50, 0o51, 0o52,
    ]  # fmt: skip
    assert all(printed[a] == corrected[a] for a in printed if a >= 0o260)


# ---------------------------------------------------------- the modes


@pytest.mark.parametrize("layout", LAYOUTS)
def test_hexad_field(layout: Layout) -> None:
    t7 = 0o405060616263646566  # E F G H I J K L M
    run = Run(layout, 1, t7, line=2, position=3, size=1)
    assert run.halt is Halt.HTR
    want = model(word_hexads(t7), line=2, position=3, size=1)
    assert same_dots(run.points, want)
    assert run.b == [1, 2, 3 + 9, 1]
    assert run.t4_6_kept


@pytest.mark.parametrize("layout", LAYOUTS)
def test_long_octal_field(layout: Layout) -> None:
    t7 = 0o123456701234567012
    run = Run(layout, 0, t7, size=1)
    assert same_dots(run.points, model(digits(t7, 18), size=1))
    assert run.b == [0, 1, 1 + 18, 1]


@pytest.mark.parametrize("layout", LAYOUTS)
def test_short_octal_field_is_the_rightmost_five_triads(
    layout: Layout,
) -> None:
    t7 = 0o123456701234567012
    run = Run(layout, 0o77776, t7)  # -1 in ones' complement
    assert same_dots(run.points, model(digits(t7 & 0o77777, 5)))
    assert run.b == [0o77776, 1, 1 + 5, 0]


@pytest.mark.parametrize("layout", LAYOUTS)
@pytest.mark.parametrize("word", [float_word(-46.9), int_to_word(-469)])
def test_long_decimal_field(layout: Layout, word: int) -> None:
    run = Run(layout, 3, word, size=1)
    assert same_dots(run.points, model(hexads(bindc_text(word)), size=1))
    assert run.b == [3, 1, 1 + 18, 1]


@pytest.mark.parametrize("layout", LAYOUTS)
@pytest.mark.parametrize(
    ("word", "text"),
    [(float_word(-46.9), "-4.690+01"), (int_to_word(-469), "     -469")],
)
def test_short_decimal_field(layout: Layout, word: int, text: str) -> None:
    """``±X.XXX±XX`` for a float; an integer's last nine characters."""
    run = Run(layout, 4, word, size=1)
    assert same_dots(run.points, model(hexads(text), size=1))
    assert run.b == [4, 1, 1 + 9, 1]


@pytest.mark.parametrize("layout", LAYOUTS)
def test_mode_2_advances_the_film(layout: Layout) -> None:
    run = Run(layout, 2, 0)
    assert run.halt is Halt.HTR
    assert run.points == []
    assert run.frames == 1
    assert run.b == [2, 1, 1, 0]


# ---------------------------------------------------------- the grid


@pytest.mark.parametrize("layout", LAYOUTS)
@pytest.mark.parametrize("size", range(5))
def test_sizes_place_the_last_cell(layout: Layout, size: int) -> None:
    ylim, xlim = SIZES[size]
    t7 = 0o102525252525252525  # 8, then blanks
    run = Run(layout, 1, t7, line=ylim, position=xlim, size=size)
    want = model([0o10], line=ylim, position=xlim, size=size)
    assert same_dots(run.points, want)
    assert run.points
    assert all(
        -1 - TOLERANCE <= v <= 1 + TOLERANCE for p in run.points for v in p
    )


@pytest.mark.parametrize("layout", LAYOUTS)
def test_a_field_is_truncated_at_the_right(layout: Layout) -> None:
    t7 = 0o010203040506070011
    run = Run(layout, 1, t7, position=7)
    text = word_hexads(t7)
    assert same_dots(run.points, model(text, position=7))
    assert len(run.points) == len(model(text[:3], position=7))


@pytest.mark.parametrize("layout", LAYOUTS)
@pytest.mark.parametrize(("line", "position"), [(7, 1), (1, 10)])
def test_a_field_off_the_area_is_suppressed(
    layout: Layout, line: int, position: int
) -> None:
    run = Run(layout, 1, 0o010203040506070011, line=line, position=position)
    assert run.halt is Halt.HTR
    assert run.points == []
    assert run.b[0:2] == [1, line]


@pytest.mark.parametrize("layout", LAYOUTS)
@pytest.mark.parametrize("position", [0, -1])
def test_a_field_starting_left_of_the_area_is_cut(
    layout: Layout, position: int
) -> None:
    t7 = 0o010203040506070011
    ones = position if position >= 0 else 0o77777 + position  # 0o77776
    run = Run(layout, 1, t7, position=ones)
    assert same_dots(run.points, model(word_hexads(t7), position=position))
    assert run.points

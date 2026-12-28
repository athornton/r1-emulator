"""The display scope: PLT and ADV, and SPIREL's PLOT (planner's calls
123-126).
"""

import argparse
import struct
import zlib
from pathlib import Path

import pytest

from r1_emulator.asm import assemble
from r1_emulator.cli import main, parse_scope_formats
from r1_emulator.cpu import Halt, Machine
from r1_emulator.era import Era
from r1_emulator.genie.run import run_1967
from r1_emulator.scope import (
    FULL_SCALE,
    IMAGE_SIZE,
    PLOT_CELLS,
    Point,
    Scope,
    character,
    coordinate,
    glyph_rows,
    png,
    svg,
    write_frames,
)
from r1_emulator.spirel import Spirel1968
from r1_emulator.word import MAG_MASK, WORD_MASK, int_to_word

from .support.genie import compile67

ONE = 0o003777777777777777  # *120's ONE (102726235 p.22)


def fraction(numerator: int, denominator: int) -> int:
    """Return a fixed-point fraction word, as *120's constants are."""
    return int_to_word(numerator * ONE // denominator)


def negative(word: int) -> int:
    """Return a word's ones'-complement negative, mantissa only."""
    return word ^ (1 << 48) - 1


def run(source: str, *, era: Era | None = None, **regs: int) -> Machine:
    """Assemble SOURCE at 1000, set T4-T7 from REGS, and run it."""
    m = Machine(era=era)
    for addr, word in assemble(f" ORG 1000\n{source} END\n").words.items():
        m.mem[addr] = word
    for name, value in regs.items():
        m.a[int(name[1])] = value
    m.start(0o1000)
    assert m.run(1000) is Halt.HTR
    return m


def test_coordinate_is_the_signed_mantissa() -> None:
    assert coordinate(ONE) == MAG_MASK
    assert coordinate(fraction(1, 2)) == ONE // 2
    assert coordinate(0) == 0
    # The exponent field is not used.
    assert coordinate(ONE | 0o77 << 48) == MAG_MASK


def test_a_negative_coordinate_is_left_of_or_below_the_centre() -> None:
    # *120 puts column 0 at X = -ONE and its last line's foot at Y =
    # -ONE; *224 reverses a picture by negating X.
    third = fraction(1, 3)
    assert coordinate(negative(third)) == -coordinate(third)
    assert coordinate(negative(ONE)) == -MAG_MASK  # the left edge
    assert coordinate(negative(0)) == 0  # minus zero is the centre


def test_120_s_grid_spans_the_screen() -> None:
    # *120 size 2 (102726235 p.21-22): column c at c XINCR - ONE, line l
    # at ONE - l YINCR, with XINCR = 2/27 and YINCR = 2/18.
    xincr, yincr = 0o000227550227550227, 0o000343434343434343
    assert round(coordinate(xincr) * 27 / FULL_SCALE, 9) == 2
    assert round(coordinate(yincr) * 18 / FULL_SCALE, 9) == 2
    left, top = Point(coordinate(negative(ONE)), coordinate(ONE)).unit()
    assert left == pytest.approx(-1)
    assert top == pytest.approx(1)


def test_plt_takes_x_from_the_prefix_and_y_from_the_operand() -> None:
    x, y = fraction(1, 4), fraction(3, 4)
    m = run("        T4  PLT  T5\n        HTR  CC\n", t4=x, t5=y)
    assert m.scope.screen == [Point(coordinate(x), coordinate(y))]
    assert m.scope.film == []
    assert m.scope.frames() == [m.scope.screen]


def test_a_negated_prefix_mirrors_the_point() -> None:
    x, y = fraction(1, 4), fraction(1, 2)
    m = run(
        "        T4  PLT  T5\n        -T4  PLT  T5\n        HTR  CC\n",
        t4=x,
        t5=y,
    )
    # *224's reversed plot (102726235 p.67): a mirror about the centre.
    (right, left) = m.scope.screen
    assert left.y == right.y
    assert left.x == -right.x


def test_adv_closes_a_frame_of_film() -> None:
    m = run(
        "        T4  PLT  T5\n        ADV\n        ADV\n"
        "        T5  PLT  T4\n        HTR  CC\n",
        t4=fraction(1, 9),
        t5=fraction(5, 6),
    )
    first, blank = m.scope.film
    assert len(first) == 1
    assert blank == []  # an empty frame is still a frame of film
    assert len(m.scope.screen) == 2  # the storage tube keeps both
    assert len(m.scope.frames()) == 3


def test_erase_clears_the_screen_and_closes_a_frame() -> None:
    scope = Scope()
    scope.erase()
    assert scope.film == []  # nothing on the film: no frame
    assert scope.erasures == 1
    scope.plot(ONE, ONE)
    scope.erase()
    assert scope.screen == []
    assert scope.film == [[Point(MAG_MASK, MAG_MASK)]]
    assert scope.erasures == 2
    assert scope.frames() == scope.film


def test_point_unit_is_a_fraction_from_the_centre() -> None:
    assert Point(0, FULL_SCALE // 2).unit() == (0.0, 0.5)
    assert Point(-FULL_SCALE // 4, 0).unit() == (-0.25, 0.0)


def test_text_goes_to_on_text() -> None:
    lines: list[str] = []
    scope = Scope()
    scope.text("ignored")
    scope.on_text = lines.append
    scope.text("X     +1")
    assert lines == ["X     +1"]


@pytest.mark.parametrize("era", [Era.Y1961, Era.Y1962])
def test_before_1963_the_orders_do_nothing(era: Era) -> None:
    m = run(
        "        T4  PLT  T5\n        ADV\n        HTR  CC\n",
        era=era,
        t4=ONE,
        t5=ONE,
    )
    assert m.scope.screen == []
    assert m.scope.film == []


@pytest.mark.parametrize("era", [Era.Y1963, Era.Y1968, None])
def test_from_1963_the_orders_plot(era: Era | None) -> None:
    m = run("        T4  PLT  T5\n        HTR  CC\n", era=era, t4=ONE, t5=0)
    assert m.scope.screen == [Point(MAG_MASK, 0)]


def test_another_scope_code_hangs() -> None:
    m = Machine()
    m.mem[0o1000] = 0o16710000000000000 & WORD_MASK  # OP1 = 7, OP2 = 1
    m.start(0o1000)
    assert m.run(10) is Halt.HANG
    assert m.halt_detail == "class 6 OP1=7 OP2=1"


def test_a_square_from_memory() -> None:
    # A square's corners, centre to top right, then ADV: X loaded into
    # R, the prefix.
    m = run(
        "        LDR  X1\n        R  PLT  Y1\n"
        "        LDR  X2\n        R  PLT  Y1\n"
        "        LDR  X2\n        R  PLT  Y2\n"
        "        LDR  X1\n        R  PLT  Y2\n"
        "        ADV\n        HTR  CC\n"
        "X1      OCT  000000000000000000\n"
        "X2      OCT  003777777777777777\n"
        "Y1      OCT  000000000000000000\n"
        "Y2      OCT  003777777777777777\n"
    )
    (frame,) = m.scope.film
    top = MAG_MASK
    assert frame == [
        Point(0, 0),
        Point(top, 0),
        Point(top, top),
        Point(0, top),
    ]


# ------------------------------------------------------------ pictures


def png_chunks(data: bytes) -> list[tuple[bytes, bytes]]:
    """Split a PNG into its chunks, checking the signature and each CRC."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    chunks = []
    at = 8
    while at < len(data):
        (length,) = struct.unpack(">I", data[at : at + 4])
        kind = data[at + 4 : at + 8]
        body = data[at + 8 : at + 8 + length]
        (crc,) = struct.unpack(">I", data[at + 8 + length : at + 12 + length])
        assert crc == zlib.crc32(kind + body), kind
        chunks.append((kind, body))
        at += 12 + length
    return chunks


def png_pixels(data: bytes) -> tuple[int, list[bytes]]:
    """Return a PNG's size and its rows of palette indices."""
    chunks = dict(png_chunks(data))
    width, height, depth, colour, _, _, _ = struct.unpack(
        ">IIBBBBB", chunks[b"IHDR"]
    )
    assert (width, depth, colour) == (height, 8, 3)
    assert chunks[b"PLTE"] == bytes([0, 0, 0, 0x33, 0xFF, 0x66])
    assert chunks[b"IEND"] == b""
    raw = zlib.decompress(chunks[b"IDAT"])
    rows = [
        raw[r * (width + 1) : (r + 1) * (width + 1)] for r in range(height)
    ]
    assert all(row[0] == 0 for row in rows)  # filter type 0
    return width, [row[1:] for row in rows]


def test_svg_draws_each_point_as_a_dot() -> None:
    picture = svg([Point(0, 0), Point(FULL_SCALE // 2, FULL_SCALE // 4)])
    assert picture.startswith('<svg xmlns="http://www.w3.org/2000/svg"')
    assert f'viewBox="0 0 {IMAGE_SIZE} {IMAGE_SIZE}"' in picture
    assert '<rect width="648" height="648" fill="black"/>' in picture
    # (0, 0) is the centre; y is up on the scope and down in SVG.
    assert '<circle cx="324.000" cy="324.000" r="1.5"/>' in picture
    assert '<circle cx="486.000" cy="243.000" r="1.5"/>' in picture
    assert picture.count("<circle") == 2


def test_png_lights_the_pixels_under_a_dot() -> None:
    size, rows = png_pixels(png([Point(0, 0)], size=64, radius=2))
    assert size == 64
    assert rows[32][32] == rows[31][31] == 1  # around (32, 32), y down
    assert rows[0][0] == rows[32][40] == 0
    assert sum(sum(row) for row in rows) == 12  # pixel centres within 2


def test_png_of_an_empty_frame_is_black() -> None:
    _, rows = png_pixels(png([], size=16))
    assert not any(any(row) for row in rows)


def test_png_dots_at_plot_s_pitch_stay_apart() -> None:
    # Dots 1/162 of the width apart (PLOT's step, call 126) leave dark
    # pixels between.
    step = 2 * FULL_SCALE // 162
    _, rows = png_pixels(png([Point(step * 10, 0), Point(step * 11, 0)]))
    middle = rows[len(rows) // 2]
    lit = [i for i, v in enumerate(middle) if v]
    assert lit
    assert lit[-1] - lit[0] + 1 > len(lit)  # a gap between the two dots


def test_write_frames_names_each_frame(tmp_path: Path) -> None:
    scope = Scope()
    scope.plot(ONE, ONE)
    scope.advance()
    scope.plot(0, 0)
    paths = write_frames(scope, tmp_path / "out", ("svg", "png"))
    assert [p.name for p in paths] == [
        "frame-0001.svg",
        "frame-0001.png",
        "frame-0002.svg",
        "frame-0002.png",
    ]
    assert all(p.stat().st_size for p in paths)
    with pytest.raises(ValueError, match="gif"):
        write_frames(scope, tmp_path, ("gif",))


SQUARE_OCT = """\
00010  04 67000 00 0000 00004  ; T4 PLT T4
00011  01 67700 00 0000 00000  ; ADV
00012  04 67000 00 0000 00004  ; T4 PLT T4
00013  01 00000 00 4000 00000  ; HTR
"""


def test_r1_run_scope_writes_frames(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    listing = tmp_path / "prog.oct"
    listing.write_text(SQUARE_OCT)
    out = tmp_path / "frames"
    argv = ["run", str(listing), "--start", "10", "--scope", str(out)]
    assert main([*argv, "--scope-format", "svg,png"]) == 0
    assert sorted(p.name for p in out.iterdir()) == [
        "frame-0001.png",
        "frame-0001.svg",
        "frame-0002.png",
        "frame-0002.svg",
    ]
    assert capsys.readouterr().err == f"{out}: 2 scope frames\n"
    assert main(["run", str(listing), "--start", "10"]) == 0
    assert capsys.readouterr().err == ""


def test_scope_format_must_be_known() -> None:
    assert parse_scope_formats("png,svg,png") == ("png", "svg")
    for bad in ("gif", "svg,", ""):
        with pytest.raises(argparse.ArgumentTypeError):
            parse_scope_formats(bad)
    with pytest.raises(SystemExit):
        main(["run", "x.oct", "--scope", "d", "--scope-format", "jpeg"])


ONE_1967 = """    DEFINE
ONE(A).=SEQ
    A = 1
END
    DEFINE
LEAVE
"""


def test_r1_genie_scope_needs_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = tmp_path / "one.genie"
    src.write_text(ONE_1967)
    with pytest.raises(SystemExit):
        main(["genie", str(src), "--scope", str(tmp_path / "d")])
    assert "--scope needs --run" in capsys.readouterr().err


def test_r1_genie_scope_with_nothing_plotted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = tmp_path / "one.genie"
    src.write_text(ONE_1967)
    out = tmp_path / "d"
    assert main(["genie", str(src), "--run", "--scope", str(out)]) == 0
    assert list(out.iterdir()) == []
    assert f"{out}: 0 scope frames\n" in capsys.readouterr().err


# ---------------------------------------------------------------- PLOT

A, ZERO, NO_GLYPH = 0o40, 0o00, 0o77


def rows_of(word: int) -> list[int]:
    return [word >> 6 * (8 - r) & 0o77 for r in range(9)]


def dots(scope: Scope) -> set[tuple[float, float]]:
    """Return the screen's points in dot steps (1/81) from the top left."""
    return {
        (round((x + 1) * 81, 6), round((1 - y) * 81, 6))
        for x, y in (p.unit() for p in scope.screen)
    }


def expected_dots(word: int, line: int, column: int) -> set[tuple[float, ...]]:
    return {
        (6 * column + c, 9 * line + r + 1)
        for r, row in enumerate(rows_of(word))
        for c in range(6)
        if row >> (5 - c) & 1
    }


def test_the_font_is_120_s_table() -> None:
    # 102726235 p.18, as printed.
    assert glyph_rows(A) == rows_of(0o102442427642420000)
    assert glyph_rows(ZERO) == rows_of(0o344242424242340000)
    assert glyph_rows(0o37) == rows_of(0o000000303010200000)  # comma
    assert glyph_rows(0o25) == [0] * 9  # space
    assert glyph_rows(NO_GLYPH) == [0] * 9


@pytest.mark.parametrize(
    ("code", "word"),
    [  # *245's copy of the table (102726235 p.7-8), in its own order
        (0o12, 0o000036424242360000),  # a
        (0o17, 0o142220207420200000),  # f
        (0o24, 0o000076242424240000),  # pi
        (0o27, 0o002476247624000000),  # #
        (0o30, 0o105234103452100000),  # *
        (0o35, 0o004224102442000000),  # x
        (0o72, 0o020410201004020000),  # <
        (0o76, 0o001004760410000000),  # ->
    ],
)
def test_the_font_agrees_with_245_s_copy(code: int, word: int) -> None:
    assert glyph_rows(code) == rows_of(word)


@pytest.mark.parametrize("code", [*range(0o77)])
def test_every_glyph_keeps_to_five_by_seven(code: int) -> None:
    # "CHARACTER ITSELF SPANS ONLY 5x7 GRID" (p.18).
    rows = glyph_rows(code)
    assert rows[7] == rows[8] == 0
    assert all(row & 1 == 0 for row in rows)


def test_plot_draws_a_glyph_in_the_top_left_cell() -> None:
    scope = Scope()
    character(scope, A, 0)
    assert dots(scope) == expected_dots(0o102442427642420000, 0, 0)
    assert len(scope.screen) == 16


def test_position_is_27_times_line_plus_column() -> None:
    scope = Scope()
    character(scope, ZERO, 27 * 3 + 5)
    assert dots(scope) == expected_dots(0o344242424242340000, 3, 5)


def test_position_215_is_the_last_cell() -> None:
    scope = Scope()
    character(scope, A, PLOT_CELLS - 1)
    assert dots(scope) == expected_dots(0o102442427642420000, 7, 26)
    # The eighth line's glyph rows stay above the middle of the screen's
    # eighteen lines: PLOT uses the top eight.
    assert all(p.unit()[1] > 0 for p in scope.screen)
    character(scope, A, PLOT_CELLS)
    character(scope, NO_GLYPH, 0)
    assert len(scope.screen) == 16


PLOT_1967 = """    DEFINE
SHOW(Z).=SEQ
        SB2     +40
        SB5     +0
        TSR     *+170
        SB2     +0
        TSR     *+170
END
    DEFINE
LEAVE
"""


def test_genie_calls_plot() -> None:
    result = run_1967(compile67(PLOT_1967).programs)
    assert result.halt is Halt.HTR, result.detail
    m = result.spirel.machine
    assert m.b[5] == 2  # (B5) incremented by 1, twice
    assert dots(m.scope) == expected_dots(
        0o102442427642420000, 0, 0
    ) | expected_dots(0o344242424242340000, 0, 1)
    assert "plot-character" in result.reconstructions
    assert "*170" in result.spirel.stand_ins_named


def test_plot_before_1963_draws_nothing() -> None:
    s = Spirel1968(Machine(era=Era.Y1962))
    m = s.machine
    m.b[2], m.b[5], m.b[7] = A, 4, 0o1234
    first, _ = s.block(0o170)
    m.native[first](m)
    assert m.scope.screen == []
    assert m.b[5] == 5
    assert m.b[0] == 0o1234  # back through PF
    assert "plot-character" not in s.reconstructions_used


def test_r1_genie_scope_writes_plot_s_frame(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = tmp_path / "show.genie"
    src.write_text(PLOT_1967)
    out = tmp_path / "d"
    assert main(["genie", str(src), "--run", "--scope", str(out)]) == 0
    assert [p.name for p in out.iterdir()] == ["frame-0001.svg"]
    assert (out / "frame-0001.svg").read_text().count("<circle") == 32
    err = capsys.readouterr().err
    assert f"{out}: 1 scope frame\n" in err
    assert "plot-character" in err


def test_points_carry_the_machines_order_count() -> None:
    m = Machine()
    m.steps = 7
    m.scope.plot(0, 0)
    m.steps = 9
    m.scope.replot([Point(1, 1)])
    assert m.scope.steps == [7, 9]
    m.scope.erase()
    assert m.scope.steps == []
    assert Scope().steps == []
    Scope().plot(0, 0)  # no clock: step 0

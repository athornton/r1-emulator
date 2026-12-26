"""The display scope: PLT and ADV (planner's calls 123-125)."""

import argparse
import struct
import zlib
from pathlib import Path

import pytest

from r1_emulator.asm import assemble
from r1_emulator.cli import main, parse_scope_formats
from r1_emulator.cpu import Halt, Machine
from r1_emulator.era import Era
from r1_emulator.scope import (
    FULL_SCALE,
    IMAGE_SIZE,
    Point,
    Scope,
    coordinate,
    png,
    svg,
    write_frames,
)
from r1_emulator.word import MAG_MASK, WORD_MASK, int_to_word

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

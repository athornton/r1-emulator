"""Tests for *225 and *226, the contour plotters (102726235 p.74-92;
planner's calls 158-163).
"""

from __future__ import annotations

from collections import Counter
from importlib.resources import files
from pathlib import Path

import pytest

from r1_emulator import octfile
from r1_emulator.asm import assemble_file, printer_char
from r1_emulator.cli import build_panel
from r1_emulator.contour import (
    DEMO_LEVELS,
    DEMO_MATRIX,
    DEMO_REFINEMENT,
    DEMO_TOLERANCE,
    PRINTER_CONTOUR,
    SCOPE_CONTOUR,
    SL12,
    contour_plot,
    load_contour,
)
from r1_emulator.cpu import SL, Halt
from r1_emulator.devices import PRINTER_COMMA
from r1_emulator.era import Era
from r1_emulator.scope import Point
from r1_emulator.spirel import B6_LIST, STORAGE_POINTER, Spirel
from r1_emulator.stereo import demo_rows
from r1_emulator.word import float_word

PROGRAMS = Path(__file__).parent.parent / "programs"
SLUGS = {
    SCOPE_CONTOUR: ("spirel-225-contour-plot", 0o306),
    PRINTER_CONTOUR: ("spirel-226-contour-plot", 0o361),
}
ONE = 2**47  # PLT's full deflection, as a float of the fraction


def loaded(number: int, rows: list[list[float]]) -> Spirel:
    s = Spirel()
    load_contour(s, number)
    s.matrix(DEMO_MATRIX, [[float_word(v) for v in row] for row in rows])
    return s


def run(
    number: int,
    rows: list[list[float]],
    refinement: int = 4,
    levels: int = 4,
    tolerance: int = 10,
    **kwargs: object,
) -> Spirel:
    s = loaded(number, rows)
    halt = contour_plot(
        s,
        number,
        DEMO_MATRIX,
        refinement=refinement,
        levels=levels,
        tolerance=tolerance,
        **kwargs,  # type: ignore[arg-type]
    )
    assert halt is Halt.HTR, s.machine.halt_detail
    return s


def dots(s: Spirel) -> list[tuple[float, float]]:
    (frame,) = s.machine.scope.frames()
    return [(round(p.x / ONE, 3), round(p.y / ONE, 3)) for p in frame]


def page(s: Spirel) -> list[str]:
    """Return the map *226 printed: 100 lines after the limits line and a
    blank line, then blank paper.
    """
    lines = s.machine.printer.lines
    assert lines[0] == ""
    assert lines[2] == ""
    assert not any(lines[103:])
    return lines[3:103]


BUMP = [[0.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 0.0]]
CUBE = [0.0, 1.0, 8.0, 27.0]  # lopsided: the flat end's band is wider


# --------------------------------------------------------- the transcription


@pytest.mark.parametrize("number", [SCOPE_CONTOUR, PRINTER_CONTOUR])
def test_octal_matches_source(number: int) -> None:
    slug, length = SLUGS[number]
    words = assemble_file(PROGRAMS / f"{slug}.ap1").block()
    listing = octfile.load(PROGRAMS / f"{slug}.oct")
    assert len(words) == max(listing) == length
    assert words == [listing[k] for k in range(1, len(words) + 1)]


@pytest.mark.parametrize("number", [SCOPE_CONTOUR, PRINTER_CONTOUR])
def test_shipped_copy_is_the_transcription(number: int) -> None:
    slug, _ = SLUGS[number]
    shipped = files("r1_emulator").joinpath(f"data/{slug}.oct")
    assert shipped.read_bytes() == (PROGRAMS / f"{slug}.oct").read_bytes()


@pytest.mark.parametrize("number", [SCOPE_CONTOUR, PRINTER_CONTOUR])
def test_comma_is_37_in_the_bcd(number: int) -> None:
    # Both assemblers coded ", UPPER LIMIT =" with the comma as 37.
    slug, _ = SLUGS[number]
    listing = octfile.load(PROGRAMS / f"{slug}.oct")
    upper = next(w for w in listing.values() if w >> 48 == PRINTER_COMMA)
    assert printer_char(upper >> 48) == ","


# ---------------------------------------------------------- what both print


@pytest.mark.parametrize("number", [SCOPE_CONTOUR, PRINTER_CONTOUR])
def test_limits_line(number: int) -> None:
    s = run(number, BUMP, levels=5)
    assert s.machine.printer.lines[1] == (
        " LOWER LIMIT =                 +0,"
        " UPPER LIMIT = +1.000000000000+00,"
        " LEVEL SPACING = +2.500000000000-01"
    )
    assert "bindc-form" in s.reconstructions_used


@pytest.mark.parametrize("number", [SCOPE_CONTOUR, PRINTER_CONTOUR])
def test_registers_and_storage_restored(number: int) -> None:
    s = loaded(number, BUMP)
    m = s.machine
    m.b[5] = 0o4321
    pointer = m.mem[STORAGE_POINTER] + 2  # the harness's TSR and HTR
    contour_plot(s, number, DEMO_MATRIX, refinement=4, levels=3, tolerance=10)
    assert (m.b[1], m.b[2], m.b[3], m.b[4], m.b[5], m.b[6]) == (
        DEMO_MATRIX,
        4,
        3,
        10,
        0o4321,
        B6_LIST,
    )
    assert m.mem[STORAGE_POINTER] == pointer


# ------------------------------------------------------------------ *225


def test_scope_ramp_plots_level_lines() -> None:
    # A ramp along the columns: each level is a line of the grid, here
    # 3 rows x 4 = 9 points long; 5 levels on 0-4 hit 5 of its 17
    # columns.
    s = run(SCOPE_CONTOUR, [[float(j) for j in range(5)]] * 3, levels=5)
    points = dots(s)
    assert len(points) == len(set(points)) == 5 * 9
    assert len({y for _, y in points}) == 5


def test_scope_orientation() -> None:
    # Columns run up the scope and rows run right to left: the flat (low)
    # end of a lopsided ramp has the wide band of dots.
    def bands(rows: list[list[float]], axis: int) -> Counter[float]:
        s = run(SCOPE_CONTOUR, rows, refinement=8, levels=3, tolerance=5)
        return Counter(p[axis] for p in dots(s))

    up = bands([CUBE] * 4, 1)
    assert sum(n for y, n in up.items() if y < 0) > sum(
        n for y, n in up.items() if y > 0
    )
    across = bands([[v] * 4 for v in CUBE], 0)
    assert sum(n for x, n in across.items() if x > 0) > sum(
        n for x, n in across.items() if x < 0
    )


def test_scope_sl12_reverses() -> None:
    plain = dots(run(SCOPE_CONTOUR, BUMP, levels=5))
    s = run(SCOPE_CONTOUR, BUMP, levels=5, reverse=True)
    assert s.machine.lights(SL) & SL12
    assert dots(s) == [(-x, y) for x, y in plain]


def test_scope_symmetric_surface_symmetric_plot() -> None:
    points = set(dots(run(SCOPE_CONTOUR, BUMP, levels=5)))
    assert points == {(-x, y) for x, y in points}
    assert points == {(x, -y) for x, y in points}


# ------------------------------------------------------------------ *226


def test_printer_map_is_100_lines() -> None:
    # "The printer plotter has a 100 x 100 resolution" (p.74): XCWD
    # prints only the rows of each band that *226 asks for
    # (reconstruction xcwd-print-rows).
    s = run(PRINTER_CONTOUR, BUMP, levels=5)
    lines = page(s)
    # Rows within a band are placed by truncation (12.5 lines a step
    # here becomes 12), so the map need not be symmetric line for line.
    assert len(lines) == 100
    assert len(s.machine.printer.lines) == 104
    assert "xcwd-print-rows" in s.reconstructions_used


def test_printer_letters_climb_from_a() -> None:
    lines = page(run(PRINTER_CONTOUR, BUMP, levels=5))
    assert set("".join(lines)) == set(" ABCDE")
    assert "E" in lines[49] + lines[50]
    assert lines[0].strip()[0] == "A"


def test_printer_prints_the_matrix_as_written() -> None:
    # Row 0 at the top, column 0 at the left.
    spike = [[0.0] * 4 for _ in range(3)]
    spike[2][0] = 1.0
    lines = page(
        run(PRINTER_CONTOUR, spike, refinement=2, levels=2, tolerance=1)
    )
    hits = [
        (n, line.index("B")) for n, line in enumerate(lines) if "B" in line
    ]
    assert hits == [(99, 2)]


def test_printer_limits_from_the_b6_list() -> None:
    # 1968: with SL12 on, *226 takes its limits from the B6 list (lines
    # 10-15), the pencilled "B6 list input option" of p.74.
    s = run(
        PRINTER_CONTOUR,
        BUMP,
        levels=3,
        limits=(float_word(0.25), float_word(0.75)),
    )
    m = s.machine
    assert m.printer.lines[1] == (
        " LOWER LIMIT = +2.500000000000-01,"
        " UPPER LIMIT = +7.500000000000-01,"
        " LEVEL SPACING = +2.500000000000-01"
    )
    assert m.b[6] == B6_LIST
    assert set("".join(page(s))) <= set(" ABC")


def test_only_226_takes_limits() -> None:
    with pytest.raises(ValueError, match="B6 list"):
        run(SCOPE_CONTOUR, BUMP, limits=(0, 0))


# ---------------------------------------------------------- the demo, slow


@pytest.mark.slow
def test_demo_scope_rings() -> None:
    s = Spirel()
    load_contour(s, SCOPE_CONTOUR)
    s.matrix(DEMO_MATRIX, demo_rows())
    contour_plot(
        s,
        SCOPE_CONTOUR,
        DEMO_MATRIX,
        refinement=DEMO_REFINEMENT,
        levels=DEMO_LEVELS,
        tolerance=DEMO_TOLERANCE,
    )
    (frame,) = s.machine.scope.frames()
    # The top of the bump, level J, at the centre (minus zero each way).
    assert Point(-1, -1) in frame
    assert s.machine.printer.lines[1].startswith(" LOWER LIMIT = +4.8279")


# ------------------------------------------------------- the panel's demo


def test_panel_contour_demo_is_ready() -> None:
    runner, server = build_panel(None, era=Era.Y1966, demo="contour")
    server.server_close()
    m = runner.machine
    assert runner.state.power
    assert (m.b[1], m.b[2], m.b[3], m.b[4]) == (
        DEMO_MATRIX,
        DEMO_REFINEMENT,
        DEMO_LEVELS,
        DEMO_TOLERANCE,
    )

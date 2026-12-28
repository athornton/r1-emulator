"""Tests for *224 STEREO PLOT (102726235 p.64-72; planner's calls 152-157)."""

from __future__ import annotations

import statistics
import struct
import zlib
from importlib.resources import files
from pathlib import Path

import pytest

from r1_emulator import octfile
from r1_emulator.asm import assemble_file
from r1_emulator.cli import build_panel, main
from r1_emulator.cpu import SL, Halt
from r1_emulator.era import Era
from r1_emulator.scope import Point
from r1_emulator.spirel import STORAGE_POINTER, Spirel
from r1_emulator.stereo import (
    DEMO_INCLINATION,
    DEMO_MATRIX,
    DEMO_REFINEMENT,
    REVERSE_LIGHT,
    anaglyph_png,
    demo_rows,
    load_stereo,
    pair_png,
    prepare_demo,
    stereo_plot,
    viewing,
)
from r1_emulator.word import SHORT_MASK, float_word

from .panel_runner_test import act, run_to_stop

PROGRAMS = Path(__file__).parent.parent / "programs"
SLUG = "spirel-224-stereo-plot"
MATRIX = 0o277


def loaded(rows: list[list[float]]) -> Spirel:
    s = Spirel()
    load_stereo(s)
    s.matrix(MATRIX, [[float_word(v) for v in row] for row in rows])
    return s


def run(
    rows: list[list[float]],
    refinement: int = 2,
    inclination: int = 30,
    *,
    reverse: bool = False,
) -> tuple[Spirel, list[list[Point]]]:
    s = loaded(rows)
    halt = stereo_plot(s, MATRIX, refinement, inclination, reverse=reverse)
    assert halt is Halt.HTR, s.machine.halt_detail
    return s, s.machine.scope.frames()


BUMP = [[0.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 0.0]]
FLAT = [[0.0] * 3 for _ in range(3)]


# --------------------------------------------------------- the transcription


def test_octal_matches_source() -> None:
    words = assemble_file(PROGRAMS / f"{SLUG}.ap1").block()
    listing = octfile.load(PROGRAMS / f"{SLUG}.oct")
    assert len(words) == max(listing) == 0o316
    assert words == [listing[k] for k in range(1, len(words) + 1)]


def test_shipped_copy_is_the_transcription() -> None:
    shipped = files("r1_emulator").joinpath(f"data/{SLUG}.oct")
    assert shipped.read_bytes() == (PROGRAMS / f"{SLUG}.oct").read_bytes()


def test_word_7_is_the_scans_330_and_runs_as_230() -> None:
    # The scan's octal calls codeword 330 where line 15 reads *230; the
    # loader runs it as *230 (reconstruction stereo-sine-call).
    listing = octfile.load(PROGRAMS / f"{SLUG}.oct")
    assert listing[7] == 0o01_40000_00_4400_00330
    s = Spirel()
    first = load_stereo(s)
    assert s.machine.mem[first + 6] == 0o01_40000_00_4400_00230
    assert 0o230 in s.stand_ins
    assert "stereo-sine-call" in s.reconstructions_used


# ------------------------------------------------------------------ the runs


def test_two_views_of_the_interpolated_grid() -> None:
    # 3 x 3 refined by 2: (2 x 2 + 1)^2 = 25 points in each view, one film
    # frame for each, the HTR between them taken as the camera change.
    _, frames = run(BUMP)
    assert [len(f) for f in frames] == [25, 25]
    assert frames[0] != frames[1]


@pytest.mark.parametrize(("b2", "points"), [(1, 25), (0, 25), (4, 81)])
def test_refinement(b2: int, points: int) -> None:
    # "If B2 is less than two, it will be set to two" (p.64).
    _, frames = run(BUMP, b2)
    assert [len(f) for f in frames] == [points, points]


def test_registers_and_storage_restored() -> None:
    # SAVE and UNSAVE keep the registers, and the working matrix "is
    # properly deactivated afterwards" (p.64).
    s = loaded(BUMP)
    m = s.machine
    m.b[4], m.b[5] = 0o1234, 0o4321
    pointer = m.mem[STORAGE_POINTER] + 2  # the harness's TSR and HTR
    assert stereo_plot(s, MATRIX, 4, 30) is Halt.HTR
    assert (m.b[1], m.b[2], m.b[3], m.b[4], m.b[5]) == (
        MATRIX,
        4,
        30,
        0o1234,
        0o4321,
    )
    assert m.mem[STORAGE_POINTER] == pointer


def test_sl13_reverses_the_plot() -> None:
    # -T7 PLT T4, or T7 PLT T4 with SL13 on (lines 244-246): X negated.
    _, plain = run(BUMP)
    s, reversed_ = run(BUMP, reverse=True)
    assert s.machine.lights(SL) & REVERSE_LIGHT
    for a, b in zip(plain, reversed_, strict=True):
        assert [(-p.x, p.y) for p in a] == [(p.x, p.y) for p in b]


def test_a_flat_surface_from_the_front_is_a_line() -> None:
    # B3 = 0: "the view is from the front" (p.64), so a flat surface has
    # one height: one X on the scope, a level line once turned.
    _, frames = run(FLAT, 4, 0)
    for frame in frames:
        assert len({p.x for p in frame}) == 1
        assert len({p.y for p in viewing(frame)}) == 1


def test_the_first_view_is_the_right_eyes() -> None:
    # Turned for viewing, far points (high on the screen) lie further
    # right in the first view than in the second (lines 222-225).
    _, (right, left) = run(FLAT, 8, 30)
    pairs = sorted(
        zip(viewing(right), viewing(left), strict=True),
        key=lambda rl: rl[0].y,
    )
    tenth = len(pairs) // 10
    near = statistics.mean(r.x - le.x for r, le in pairs[:tenth])
    far = statistics.mean(r.x - le.x for r, le in pairs[-tenth:])
    assert far > near


def test_viewed_columns_run_right_and_rows_away() -> None:
    # A spike at each corner of the matrix: once viewed, the first column
    # is at the left and the last at the right, and the first row is near
    # (low) and the last far (high).
    def spike(row: int, col: int) -> Point:
        rows = [[0.0] * 5 for _ in range(5)]
        rows[row][col] = 1.0
        _, (first, _) = run(rows)
        return max(viewing(first), key=lambda p: p.y)

    corners = {(r, c): spike(r, c) for r in (0, 4) for c in (0, 4)}
    for r in (0, 4):
        assert corners[r, 0].x < 0 < corners[r, 4].x
    for c in (0, 4):
        assert corners[0, c].y < corners[4, c].y


def test_a_bump_stands_up_once_turned() -> None:
    # The centre of the bump is the highest point of the turned view.
    _, (right, _) = run(BUMP, 4, 30)
    turned = viewing(right)
    top = max(turned, key=lambda p: p.y)
    assert abs(top.x) < max(abs(p.x) for p in turned) / 4


# ------------------------------------------------------------------ pictures


def _png(data: bytes) -> tuple[int, int, bytes]:
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    width, height = struct.unpack(">II", data[16:24])
    at = data.index(b"IDAT")
    (length,) = struct.unpack(">I", data[at - 4 : at])
    return width, height, zlib.decompress(data[at + 4 : at + 4 + length])


def test_pair_and_anaglyph() -> None:
    _, (right, left) = run(BUMP, 4, 30)
    width, height, _ = _png(pair_png(right, left, size=100, gap=10))
    assert (width, height) == (210, 100)
    width, height, raw = _png(anaglyph_png(right, left, size=120))
    assert (width, height) == (120, 120)
    pixels = {
        raw[r * (1 + 3 * width) + 1 + 3 * c : r * (1 + 3 * width) + 4 + 3 * c]
        for r in range(height)
        for c in range(width)
    }
    assert {b"\xff\x00\x00", b"\x00\xff\xff"} <= pixels  # left red, right cyan


# ---------------------------------------------------------------- the demo


def test_demo_is_set_up() -> None:
    s = Spirel()
    start = prepare_demo(s)
    m = s.machine
    assert (m.b[1], m.b[2], m.b[3]) == (
        DEMO_MATRIX,
        DEMO_REFINEMENT,
        DEMO_INCLINATION,
    )
    assert m.mem[start + 1] & SHORT_MASK == start + 1  # HTR to itself
    assert len(demo_rows()) == 9


@pytest.mark.slow
def test_demo_runs_from_its_driver() -> None:
    s = Spirel()
    start = prepare_demo(s)
    m = s.machine
    m.start(start)
    assert m.run(10_000_000) is Halt.HTR
    assert m.cc != start + 2  # *224's stop for the camera
    assert len(m.scope.screen) == 129 * 129
    m.press_continue()
    assert m.run(10_000_000) is Halt.HTR
    assert m.cc == start + 2
    assert len(m.scope.screen) == 2 * 129 * 129


# ------------------------------------------------------- the panel's demo


def test_panel_demo_is_ready_to_continue() -> None:
    runner, server = build_panel(None, era=Era.Y1966, demo="stereo")
    server.server_close()
    m = runner.machine
    assert runner.state.power
    assert (m.b[1], m.b[2], m.b[3]) == (
        DEMO_MATRIX,
        DEMO_REFINEMENT,
        DEMO_INCLINATION,
    )
    assert m.mem[m.cc + 1] & SHORT_MASK == m.cc + 1  # the driver's HTR


@pytest.mark.parametrize(
    "kwargs",
    [
        {"era": Era.Y1962},
        {"path": "x.oct"},
        {"entry": "MAIN"},
    ],
)
def test_panel_demo_refusals(kwargs: dict[str, object]) -> None:
    path = kwargs.pop("path", None)
    with pytest.raises(ValueError, match=r"scope|--demo"):
        build_panel(path, demo="stereo", **kwargs)  # type: ignore[arg-type]


def test_cli_demo_takes_no_files(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["panel", "--demo", "stereo", "x.oct"])
    assert "--demo takes no files" in capsys.readouterr().err


@pytest.mark.slow
def test_panel_demo_runs_with_two_continues() -> None:
    runner, server = build_panel(None, era=None, demo="stereo")
    server.server_close()
    m = runner.machine
    act(runner, type="continue_button")
    run_to_stop(runner, 1_000_000)
    assert m.halt is Halt.HTR
    assert runner._scope_dots  # the view from the right, kept by the 611
    act(runner, type="continue_button")
    run_to_stop(runner, 1_000_000)
    assert "stereo-sine-call" in runner.state.note

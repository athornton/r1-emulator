"""Tests for *244 and *245, the scope format programs (102726235 p.1-13;
planner's calls 164-168).
"""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path

import pytest

from r1_emulator import octfile
from r1_emulator.asm import assemble_file
from r1_emulator.cli import build_panel
from r1_emulator.cpu import IL, SL, Halt, Machine, X, light
from r1_emulator.devices import (
    FLEX_BACKSPACE,
    FLEX_CR,
    FLEX_FEED,
    FLEX_LOWER,
    FLEX_LOWER_CASE,
    FLEX_SPACE,
    FLEX_STOP,
    FLEX_TAB,
    FLEX_UPPER,
    FLEX_UPPER_CASE,
    flex_frames,
)
from r1_emulator.era import Era
from r1_emulator.scope import Point
from r1_emulator.scope_format import (
    DEMO_TEXT,
    FORMAT_PLOT,
    FORMAT_READ,
    TEXT_CODEWORD,
    format_plot,
    format_read,
    load_format,
    prepare_demo,
)
from r1_emulator.spirel import B6_LIST, Spirel
from r1_emulator.word import SHORT_MASK

PROGRAMS = Path(__file__).parent.parent / "programs"
SLUGS = {
    FORMAT_READ: ("spirel-244-scope-format-read", 0o57),
    FORMAT_PLOT: ("spirel-245-scope-format-plot", 0o336),
}
ONE = 0o3777777777777777  # both programs' ONE, nearly PLT's full deflection
TABLE = 0o137  # *245's character table, by Flexowriter code
COLUMNS, LINES = 27, 18

Dot = tuple[int, int]


def loaded(era: Era | None = None) -> Spirel:
    s = Spirel(Machine(era=era))
    load_format(s)
    return s


def block(s: Spirel, codeword: int) -> tuple[list[int], int]:
    """Return a block's hexads and its last word's tag, as p.2 has them."""
    m = s.machine
    at = m.mem[codeword] & SHORT_MASK
    hexads: list[int] = []
    while True:
        word, tag = m.mem[at], m.tags[at]
        got = [word >> shift & 0o77 for shift in range(48, -1, -6)]
        if tag:
            return hexads + got[: got[8]], tag
        hexads += got
        at += 1


def cells(frame: list[Point], *, reverse: bool = False) -> dict[Dot, set[Dot]]:
    """Return the dots of each (line, column) cell as (row, dot) pairs.

    A cell is 1/27 of the screen across and 1/18 down, and a dot 1/81 of
    the half-width (DINCR), 6 dots to a cell across and 9 down.
    """
    found: dict[Dot, set[Dot]] = {}
    for p in frame:
        x = -p.x if reverse else p.x
        across = round((x / ONE + 1) * 81)
        down = round((1 - p.y / ONE) * 81)
        cell = (down // 9, across // 6)
        found.setdefault(cell, set()).add((down % 9, across % 6))
    return found


def glyph(code: int) -> set[Dot]:
    """Return the dots of a glyph in the transcribed table (upper case
    from 100): 7 rows of 6 bits, the first at the top.
    """
    slug, _ = SLUGS[FORMAT_PLOT]
    word = octfile.load(PROGRAMS / f"{slug}.oct")[TABLE + code]
    return {
        (row, dot)
        for row in range(7)
        for dot in range(6)
        if word >> (53 - 6 * row - dot) & 1
    }


def draw(frames: list[int], **kwargs: object) -> list[list[Point]]:
    s = loaded()
    (first, *_) = format_read(s, frames)
    halt = format_plot(s, first, **kwargs)  # type: ignore[arg-type]
    assert halt is Halt.HTR, s.machine.halt_detail
    return s.machine.scope.frames()


# --------------------------------------------------------- the transcription


@pytest.mark.parametrize("number", SLUGS)
def test_octal_matches_source(number: int) -> None:
    slug, length = SLUGS[number]
    words = assemble_file(PROGRAMS / f"{slug}.ap1").block()
    listing = octfile.load(PROGRAMS / f"{slug}.oct")
    assert len(words) == max(listing) == length
    assert words == [listing[k] for k in range(1, len(words) + 1)]


@pytest.mark.parametrize("number", SLUGS)
def test_shipped_copy_is_the_transcription(number: int) -> None:
    slug, _ = SLUGS[number]
    shipped = files("r1_emulator").joinpath(f"data/{slug}.oct")
    assert shipped.read_bytes() == (PROGRAMS / f"{slug}.oct").read_bytes()


# ----------------------------------------------------------- *244, the read


def test_blocks_counts_and_tags() -> None:
    # p.2: nine hexads a word; the last word has its count of hexads in
    # its last hexad, and tag 1 at a stop code, 2 at the end of the tape.
    one, two = flex_frames("First page\nof two"), flex_frames("2nd")
    s = loaded()
    leader = [FLEX_FEED] * 5
    got = format_read(s, [*leader, *one, FLEX_STOP, *two])
    assert got == [TEXT_CODEWORD, TEXT_CODEWORD + 1]
    assert block(s, got[0]) == (one, 1)
    assert block(s, got[1]) == (two, 2)


@pytest.mark.parametrize("length", [0, 1, 8, 9, 10, 18])
@pytest.mark.parametrize("stop", [True, False])
def test_every_length_of_block(length: int, *, stop: bool) -> None:
    # A text that fills its last word has one more, with a count of 0.
    text = [k % 8 + 1 for k in range(length)]
    s = loaded()
    (first, *_) = format_read(s, text + [FLEX_STOP] * stop)
    assert block(s, first) == (text, 1 if stop else 2)


def test_callers_codeword() -> None:
    s = loaded()
    assert format_read(s, flex_frames("x"), 0o260) == [0o260]
    assert block(s, 0o260) == (flex_frames("x"), 2)
    assert s.machine.mem[TEXT_CODEWORD] == 0


@pytest.mark.parametrize(
    ("b1", "codeword"),
    [(0, TEXT_CODEWORD), (0o177, TEXT_CODEWORD), (0o200, 0o200)],
)
def test_codeword_under_200_is_246(b1: int, codeword: int) -> None:
    # The write-up says "if B1 > 200" (p.2); line 13 takes 200 too.
    s = loaded()
    m = s.machine
    m.reader.mount(flex_frames("x"))
    m.b[1] = b1
    assert s.call(FORMAT_READ) is Halt.HTR
    assert block(s, codeword) == (flex_frames("x"), 2)


@pytest.mark.parametrize(("codeword", "stops"), [(0o177, 0), (0o277, 1)])
def test_no_room_for_codewords(codeword: int, stops: int) -> None:
    with pytest.raises(ValueError, match="no room for"):
        format_read(loaded(), [FLEX_STOP] * stops, codeword)


# ----------------------------------------------------------- *245, the plot


def test_text_is_drawn_upright_left_to_right() -> None:
    (frame,) = draw(flex_frames("Ab\nc"))
    assert cells(frame) == {
        (0, 0): glyph(0o100 + FLEX_UPPER["A"]),
        (0, 1): glyph(FLEX_LOWER["b"]),
        (1, 0): glyph(FLEX_LOWER["c"]),
    }


@pytest.mark.parametrize(
    ("shift", "base", "keys"),
    [
        (FLEX_LOWER_CASE, 0, FLEX_LOWER),
        (FLEX_UPPER_CASE, 0o100, FLEX_UPPER),
    ],
)
def test_every_key_draws_its_glyph(
    shift: int, base: int, keys: dict[str, int]
) -> None:
    codes = sorted(set(keys.values()))
    tape = [shift]
    for k, code in enumerate(codes):
        if k and k % COLUMNS == 0:
            tape.append(FLEX_CR)
        tape.append(code)
    (frame,) = draw(tape)
    drawn = cells(frame)
    assert len(drawn) == len(codes)
    for k, code in enumerate(codes):
        assert drawn[divmod(k, COLUMNS)] == glyph(base + code), oct(code)


def test_lower_case_until_a_shift_in_each_block() -> None:
    # "Lower case is assumed until upper case is encountered" (p.2).
    a = FLEX_LOWER["a"]
    s = loaded()
    tape = [a, FLEX_UPPER_CASE, a, FLEX_STOP, a]
    for codeword in format_read(s, tape):
        format_plot(s, codeword)
    first, second = map(cells, s.machine.scope.frames())
    assert first == {(0, 0): glyph(a), (0, 1): glyph(0o100 + a)}
    assert second == {(0, 0): glyph(a)}


@pytest.mark.parametrize("code", [FLEX_SPACE, FLEX_TAB, FLEX_BACKSPACE])
def test_blank_codes_take_one_place(code: int) -> None:
    (frame,) = draw([FLEX_LOWER["a"], code, FLEX_LOWER["b"]])
    assert set(cells(frame)) == {(0, 0), (0, 2)}


def test_only_27_characters_of_a_line() -> None:
    (frame,) = draw(flex_frames("m" * 30 + "\nm"))
    assert set(cells(frame)) == {(0, k) for k in range(COLUMNS)} | {(1, 0)}


def test_only_18_lines_of_a_block() -> None:
    (frame,) = draw(flex_frames("\n".join("m" * 20)))
    assert set(cells(frame)) == {(k, 0) for k in range(LINES)}


def test_sl9_reverses() -> None:
    (plain,) = draw(flex_frames("Ab"))
    (reversed_,) = draw(flex_frames("Ab"), reverse=True)
    assert cells(reversed_, reverse=True) == cells(plain)
    assert [(p.x, p.y) for p in reversed_] == [(-p.x, p.y) for p in plain]


def test_sl14_repeats_x_times_more() -> None:
    (once,) = draw(flex_frames("Ab"))
    frames = draw(flex_frames("Ab"), repeat=3)
    # SL13 advances the film after each display.
    assert frames == [once] * 4


@pytest.mark.parametrize(
    ("lights", "sizes"),
    [
        (0, [14]),
        (light(12), [0, 0, 14]),
        (light(13), [14]),
        (light(12) | light(13), [0, 0, 14]),
    ],
)
def test_film_advances(lights: int, sizes: list[int]) -> None:
    # With SL12 the printed code advances twice before the picture (words
    # 12-13 and 23-24), leaving two empty frames.
    s = loaded()
    (first,) = format_read(s, [FLEX_LOWER["a"]])
    m = s.machine
    m.b[1] = first
    m.set_lights(SL, lights)
    assert s.call(FORMAT_PLOT) is Halt.HTR
    assert [len(f) for f in m.scope.frames()] == sizes


def test_sl15_repeats_until_turned_off() -> None:
    s = loaded()
    (first,) = format_read(s, [FLEX_LOWER["a"]])
    m = s.machine
    m.b[1] = first
    m.set_lights(SL, light(15))
    m.start(s.driver(FORMAT_PLOT))
    assert m.run(20_000) is Halt.STEP_LIMIT
    drawn = len(m.scope.screen)
    assert drawn > 10 * 14
    m.turn_off(SL, light(15))
    m.halt = Halt.RUNNING
    assert m.run(20_000) is Halt.HTR
    assert len(m.scope.screen) <= drawn + 14


# ------------------------------------------------- the pencilled corrections


def _call_with_marks(s: Spirel, number: int) -> dict[str, int]:
    """Run NUMBER with marks in the registers and lights; return them."""
    m = s.machine
    m.b[2], m.b[3], m.b[4], m.b[5] = 2, 3, 4, 5
    m.set_lights(SL, light(13))
    m.set_lights(X, 0o1234)
    m.set_lights(IL, 0)
    assert s.call(number) is Halt.HTR
    assert m.b[1:7] == [TEXT_CODEWORD, 2, 3, 4, 5, B6_LIST]
    return {"SL": m.lights(SL), "X": m.lights(X), "IL": m.lights(IL)}


def _read_and_plot(s: Spirel) -> tuple[dict[str, int], dict[str, int]]:
    s.machine.reader.mount(flex_frames("Ab"))
    s.machine.b[1] = TEXT_CODEWORD
    return _call_with_marks(s, FORMAT_READ), _call_with_marks(s, FORMAT_PLOT)


def test_registers_and_lights_restored() -> None:
    marks = {"SL": light(13), "X": 0o1234, "IL": 0}
    read, plot = _read_and_plot(loaded())
    assert read == marks
    assert plot == marks


def test_printed_words_do_not_restore_the_lights() -> None:
    # Why pencil changes 0100 to 4500 (p.5, p.11): as printed, the orders
    # load the lights with their own address in the B6-list.
    s = Spirel()
    for number, (slug, _) in SLUGS.items():
        s.load(number, PROGRAMS / f"{slug}.oct")
    read, plot = _read_and_plot(s)
    assert (read["X"], read["IL"]) != (0o1234, 0)
    assert all(v >= B6_LIST for v in (read["X"], read["IL"]))
    assert all(v >= B6_LIST for v in (plot["SL"], plot["X"]))


# ---------------------------------------------------------------- the demo


@pytest.mark.parametrize("era", [None, Era.Y1968])
def test_demo_on_the_storage_scope_draws_once(era: Era | None) -> None:
    s = Spirel(Machine(era=era))
    start = prepare_demo(s)
    m = s.machine
    m.start(start)
    assert m.run(200_000) is Halt.HTR
    assert m.cc == start + 4
    (frame,) = m.scope.frames()
    assert {line for line, _ in cells(frame)} == {0, 1, 2}
    assert len(cells(frame)) == len("".join(DEMO_TEXT.split()))


def test_panel_text_demo_repeats_until_sl15_is_off() -> None:
    runner, server = build_panel(None, era=Era.Y1963, demo="text")
    server.server_close()
    assert runner.state.power
    m = runner.machine
    start = m.cc
    assert m.light_on(SL, light(15))
    m.press_continue()
    assert m.run(200_000) is Halt.STEP_LIMIT
    m.turn_off(SL, light(15))
    m.halt = Halt.RUNNING
    assert m.run(200_000) is Halt.HTR
    assert m.cc == start + 4


def test_panel_text_demo_needs_a_scope() -> None:
    with pytest.raises(ValueError, match="no scope"):
        build_panel(None, era=Era.Y1961, demo="text")

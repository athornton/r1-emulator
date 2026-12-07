"""Magnetic tape files (``.r1tape``)."""

from pathlib import Path

import pytest

from r1_emulator import tapefile
from r1_emulator.devices import MagTape, Marker, TapeWord
from r1_emulator.word import from_octal

WORD = from_octal("00 60001 00 4001 00003")


def test_parse_markers_words_tags_and_comments() -> None:
    tape = tapefile.parse(
        "# r1 magnetic tape\n"
        "M 201        ; leader\n"
        "\n"
        "W 00 60001 00 4001 00003 2\n"
        "W 006000100400100003 0 ; groups may be run together\n"
        "M 377\n"
    )
    assert tape.items == [
        Marker(0o201),
        TapeWord(WORD, 2),
        TapeWord(WORD, 0),
        Marker(0o377),
    ]
    assert tape.position == 0
    assert not tape.not_write


def test_parse_repeat_count_is_octal() -> None:
    tape = tapefile.parse("W 00 00000 00 0000 00000 1 *10\nM 1\n")
    assert tape.items == [TapeWord(0, 1)] * 8 + [Marker(1)]


@pytest.mark.parametrize(
    "line",
    [
        "X 1",  # unknown kind
        "M 400",  # marker too big
        "M",  # no value
        "W 00 60001 00 4001 00003",  # no tag
        "W 00 60001 00 4001 00003 4",  # tag too big
        "W 00 60001 00 4001 00003 0 *0",  # zero repeat
        "W 00 60001 00 4001 00003 0 *8",  # repeat not octal
        "W 00 60001 00 4001 00003 0 *1 *1",  # two repeats
    ],
)
def test_parse_rejects_bad_lines(line: str) -> None:
    with pytest.raises(ValueError, match="line 2"):
        tapefile.parse(f"M 1\n{line}\n")


def test_dumps_folds_repeats_and_round_trips() -> None:
    items: list[Marker | TapeWord] = [
        Marker(0o201),
        *[TapeWord(0)] * 0o7777,
        TapeWord(WORD, 3),
        TapeWord(WORD, 3),
        TapeWord(WORD, 2),
        Marker(0o376),
    ]
    tape = MagTape(items, position=5, not_write=True)
    text = tapefile.dumps(tape)
    assert text.splitlines()[1:] == [
        "M 201",
        "W 00 00000 00 0000 00000 0 *7777",
        "W 00 60001 00 4001 00003 3 *2",
        "W 00 60001 00 4001 00003 2",
        "M 376",
    ]
    again = tapefile.parse(text)
    assert again.items == items
    assert again.position == 0


def test_dumps_blank_tape() -> None:
    assert tapefile.parse(tapefile.dumps(MagTape())).items == []


def test_save_and_load(tmp_path: Path) -> None:
    path = tmp_path / "t.r1tape"
    tapefile.save(MagTape([Marker(5), TapeWord(WORD, 1)]), path)
    assert tapefile.load(path).items == [Marker(5), TapeWord(WORD, 1)]

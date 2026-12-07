"""Tests for the magnetic tape device."""

from __future__ import annotations

from r1_emulator.devices import MagTape, Marker, TapeWord


def test_write_then_read_forward() -> None:
    t = MagTape()
    t.write_marker(0o42, backward=False)
    t.write_words([TapeWord(1, 2), TapeWord(3)], backward=False)
    t.rewind()
    assert t.search(0o42, backward=False)
    assert t.read_words(2, backward=False) == [TapeWord(1, 2), TapeWord(3)]


def test_search_backward_stops_before_marker() -> None:
    t = MagTape([Marker(0o377), TapeWord(7)], position=2)
    assert t.search(0o377, backward=True)
    assert t.position == 0
    assert t.search(0o377, backward=False)
    assert t.position == 1


def test_read_stops_at_marker_track_a() -> None:
    t = MagTape([TapeWord(1), Marker(5), TapeWord(2)])
    assert t.read_words(3, backward=False) == [TapeWord(1)]
    assert t.position == 1


def test_read_track_b_skips_markers() -> None:
    t = MagTape([TapeWord(1), Marker(5), TapeWord(2)])
    assert t.read_words(2, backward=False, through_markers=True) == [
        TapeWord(1),
        TapeWord(2),
    ]


def test_read_backward_returns_front_to_back() -> None:
    t = MagTape([TapeWord(1), TapeWord(2)], position=2)
    assert t.read_words(2, backward=True) == [TapeWord(1), TapeWord(2)]
    assert t.position == 0


def test_rewrite_in_middle_keeps_later_markers() -> None:
    t = MagTape([Marker(1), TapeWord(0), TapeWord(0), Marker(2), TapeWord(9)])
    t.search(1, backward=False)
    t.write_words([TapeWord(5), TapeWord(6)], backward=False)
    assert t.items == [
        Marker(1),
        TapeWord(5),
        TapeWord(6),
        Marker(2),
        TapeWord(9),
    ]


def test_search_not_found() -> None:
    t = MagTape([Marker(1)])
    assert not t.search(2, backward=False)
    assert t.position == 1

"""Tests for the magnetic tape device."""

from __future__ import annotations

from r1_emulator.asm import assemble
from r1_emulator.cpu import FT, IL, IL_TAPE_ERROR, TT, Halt, Machine
from r1_emulator.devices import MagTape, Marker, TapeWord
from r1_emulator.word import WORD_BITS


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


# --- the CPU orders ------------------------------------------------------


def run_asm(
    source: str, *, tapes: dict[int, MagTape] | None = None
) -> Machine:
    prog = assemble(" ORG 100\n" + source + " HTR\n END\n")
    m = Machine()
    for addr, w in prog.words.items():
        m.mem[addr] = w
    for unit, tape in (tapes if tapes is not None else {3: MagTape()}).items():
        m.mount_mag_tape(unit, tape)
    m.start(0o100)
    m.run(10000)
    return m


def reg(m: Machine, r: int) -> int:
    return m.special[r - 0o77770]


def test_bmo_example_1_and_2() -> None:
    m = Machine()
    tape = MagTape()
    m.mount_mag_tape(3, tape)
    words = [(0o1000 + k, k % 3) for k in range(0o200)]
    for k, (w, tag) in enumerate(words):
        m.mem[0o10001 + k] = w
        m.tags[0o10001 + k] = tag
    prog = assemble(
        " ORG 100\n"
        " WM3 @177\n"
        " STT @10001\n"
        " WD3 @200\n"
        " WM3 @42\n"
        " WM3 @7\n"
        " WM3 @10\n"
        " SM3,BCK @42\n"
        " SFT @15240\n"
        " RD3,BCK @200\n"
        " HTR\n END\n"
    )
    for addr, w in prog.words.items():
        m.mem[addr] = w
    m.start(0o100)
    assert m.run(10000) is Halt.HTR
    for k, (w, tag) in enumerate(words):
        assert m.mem[0o15041 + k] == w
        assert m.tags[0o15041 + k] == tag
    assert reg(m, FT) == 0o15040
    assert reg(m, TT) == 0o10201


def test_write_backward_read_forward_same_addresses() -> None:
    # A backward write needs tape in front of the head to replace.
    tape = MagTape([TapeWord(0)] * 3, position=3)
    m = Machine()
    m.mount_mag_tape(3, tape)
    for k in range(3):
        m.mem[0o2000 + k] = 0o11 + k
    prog = assemble(
        " ORG 100\n"
        " STT @2002\n"
        " WD3,BCK @3\n"
        " RW3\n"
        " SFT @3000\n"
        " RD3 @3\n"
        " HTR\n END\n"
    )
    for addr, w in prog.words.items():
        m.mem[addr] = w
    m.start(0o100)
    assert m.run(10000) is Halt.HTR
    assert [m.mem[0o3000 + k] for k in range(3)] == [0o11, 0o12, 0o13]
    assert reg(m, FT) == 0o3003


def test_no_store_read_moves_tape_only() -> None:
    tape = MagTape([TapeWord(1), TapeWord(2), TapeWord(3)])
    m = Machine()
    m.mount_mag_tape(3, tape)
    m.special[FT - 0o77770] = 0o4000
    m.mem[0o4000] = 0o77
    prog = assemble(" ORG 100\n RD3,NST @2\n HTR\n END\n")
    for addr, w in prog.words.items():
        m.mem[addr] = w
    m.start(0o100)
    assert m.run(100) is Halt.HTR
    assert m.mem[0o4000] == 0o77
    assert reg(m, FT) == 0o4000
    assert tape.position == 2


def test_rewind() -> None:
    tape = MagTape([TapeWord(1), TapeWord(2)], position=2)
    m = run_asm(" RW3 @5\n", tapes={3: tape})
    assert m.halt is Halt.HTR
    assert tape.position == 0


def test_search_not_found_hangs() -> None:
    m = run_asm(" SM3 @5\n")
    assert m.halt is Halt.HANG
    assert "marker 005" in m.halt_detail


def test_no_tape_hangs() -> None:
    m = run_asm(" RD2 @1\n", tapes={})
    assert m.halt is Halt.HANG


def test_momentary_forward_ignores_unit() -> None:
    # BMO p.47: for momentary forward (66302) "OP2 is ignored", so it works
    # even with no tape mounted.
    prog = assemble(" ORG 100\n SM3\n HTR\n END\n")
    m = Machine()
    for addr, w in prog.words.items():
        m.mem[addr] = w
    m.mem[0o100] |= 2 << (WORD_BITS - 21)  # OP4 = 2: SM3 becomes 66302
    m.start(0o100)
    m.run(100)
    assert m.halt is Halt.HTR


def test_not_write_hangs() -> None:
    m = run_asm(" WD3 @1\n", tapes={3: MagTape(not_write=True)})
    assert m.halt is Halt.HANG


def test_error_light_stays_off() -> None:
    tape = MagTape([TapeWord(1), TapeWord(2)])
    m = run_asm(" RD3 @2\n", tapes={3: tape})
    assert m.halt is Halt.HTR
    assert not reg(m, IL) & IL_TAPE_ERROR

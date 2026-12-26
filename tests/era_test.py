"""The machine as it was at a given date (``Machine(era=...)``)."""

import pytest

from r1_emulator.cpu import TT, Halt, Machine
from r1_emulator.devices import MagTape
from r1_emulator.era import Era, EraRules
from r1_emulator.word import from_octal


@pytest.mark.parametrize(
    ("era", "old_1961", "top", "tape"),
    [
        (None, False, 0o77767, True),
        (Era.Y1961, True, 0o17777, False),
        (Era.Y1962, False, 0o17777, False),
        (Era.Y1963, False, 0o17777, True),
        (Era.Y1966, False, 0o57777, True),
        (Era.Y1968, False, 0o57777, True),
    ],
)
def test_era_rules(
    *, era: Era | None, old_1961: bool, top: int, tape: bool
) -> None:
    rules = EraRules(era)
    assert rules.x_p2_swapped is old_1961
    assert rules.ft_is_memory is old_1961
    assert rules.class5_immediate_reads_memory is old_1961
    assert rules.memory_top == top
    assert rules.has_mag_tape is tape
    assert rules.has_scope is tape  # both from 1963


def test_eras_are_years() -> None:
    assert [int(e) for e in Era] == [1961, 1962, 1963, 1966, 1968]
    assert Era(1961) is Era.Y1961
    with pytest.raises(ValueError, match="1964"):
        Era(1964)


def test_machine_default_era_is_superset() -> None:
    assert Machine().rules == EraRules(None)
    assert Machine(era=Era.Y1961).rules == EraRules(Era.Y1961)


def test_machine_rejects_a_year_that_is_not_an_era() -> None:
    with pytest.raises(ValueError, match="1964"):
        Machine(era=1964)  # type: ignore[arg-type]


def test_1961_swaps_x_and_p2() -> None:
    for year, expect_x in [(None, False), (Era.Y1961, True)]:
        m = Machine(era=year)
        m.write(0o77774, 5)
        x = m.special[5]
        p2 = m.special[4]
        assert (x, p2) == ((5, 0) if expect_x else (0, 5))
        assert m.read(0o77774) == 5


def test_1961_77777_is_memory() -> None:
    word = from_octal("00 60020 00 4001 00003")
    m = Machine(era=Era.Y1961)
    m.write(0o77777, word, tag=2)
    assert m.read(0o77777) == word
    assert m.special[7] == 0
    d = Machine()
    d.write(0o77777, word)
    assert d.read(0o77777) == 3  # 15-bit FT, widened


def test_missing_memory_hangs_on_fetch() -> None:
    m = Machine(era=Era.Y1963)
    m.start(0o20000)
    assert m.run(10) is Halt.HANG
    assert "20000" in m.halt_detail


def test_missing_memory_hangs_on_operand() -> None:
    # HTR with a memory operand: SETS reads (20000) before the halt.
    order = from_octal("01 00000 00 0000 20000")
    m = Machine(era=Era.Y1963)
    m.mem[0o10] = order
    m.start(0o10)
    assert m.run(10) is Halt.HANG
    assert "20000" in m.halt_detail
    d = Machine()
    d.mem[0o10] = order
    d.start(0o10)
    assert d.run(10) is Halt.HTR


def test_tape_orders_before_1963_unimplemented() -> None:
    m = Machine(era=Era.Y1962)
    m.mem[0o10] = from_octal("00 66201 00 0000 00000")  # RW2 (rewind)
    m.start(0o10)
    assert m.run(5) is Halt.UNIMPLEMENTED
    assert m.halt_detail == "class 6 order 66201"


def test_native_stand_in_hang_stays_in_run() -> None:
    m = Machine(era=Era.Y1963)

    def poke(machine: Machine) -> None:
        machine.write(0o30000, 1)

    m.native[0o100] = poke
    m.start(0o100)
    assert m.run(5) is Halt.HANG
    assert m.halt_detail.startswith("no memory at 30000")


def test_changing_era_after_construction() -> None:
    m = Machine()
    m.era = Era.Y1961
    assert m.rules == EraRules(Era.Y1961)


def test_1961_tag_at_77777_is_fetched() -> None:
    m = Machine(era=Era.Y1961)
    m.write(0o77777, from_octal("01 00000 00 4000 00000"), tag=2)
    m.start(0o77777)
    m.step()
    assert m.ctr == 2


@pytest.mark.parametrize(("year", "counted"), [(None, 4), (Era.Y1961, 5)])
def test_indirect_through_77774(year: Era | None, counted: int) -> None:
    # HTR @*77774: S gets (300) through P2 (BMO) or X (1961).
    m = Machine(era=year)
    m.special[counted] = 0o300
    m.mem[0o300] = 0o1234
    m.mem[0o10] = from_octal("01 00000 00 0400 77774")
    m.start(0o10)
    assert m.run(5) is Halt.HTR
    assert m.s == 0o1234


@pytest.mark.parametrize(("year", "result"), [(None, 0o242), (Era.Y1961, 7)])
def test_class5_immediate(year: Era | None, result: int) -> None:
    # ORU-> @242 (adder test word 13): U |= S, then store U at 242.
    m = Machine(era=year)
    m.mem[0o242] = 7
    m.mem[0o10] = from_octal("01 50011 00 4000 00242")
    m.mem[0o11] = from_octal("01 00000 00 4000 00000")
    m.start(0o10)
    assert m.run(5) is Halt.HTR
    assert m.mem[0o242] == result


def test_tape_write_beyond_memory_hangs_before_moving() -> None:
    m = Machine(era=Era.Y1963)
    tape = MagTape()
    m.mount_mag_tape(2, tape)
    m.set_lights(TT, 0o17776)
    m.mem[0o10] = from_octal("00 64200 00 4000 00004")  # WD2 @4: 4 words
    m.start(0o10)
    assert m.run(5) is Halt.HANG
    assert m.halt_detail.startswith("no memory at 20000")
    assert tape.items == []

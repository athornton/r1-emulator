"""The machine as it was at a given date (``Machine(era=...)``)."""

import pytest

from r1_emulator.cpu import Halt, Machine
from r1_emulator.era import Era
from r1_emulator.word import from_octal


@pytest.mark.parametrize(
    ("year", "old_1961", "top", "tape"),
    [
        (None, False, 0o77767, True),
        (1961, True, 0o17777, False),
        (1962, False, 0o17777, False),
        (1963, False, 0o17777, True),
        (1965, False, 0o17777, True),
        (1966, False, 0o57777, True),
        (1968, False, 0o57777, True),
    ],
)
def test_era_rules(
    year: int | None, old_1961: bool, top: int, tape: bool  # noqa: FBT001
) -> None:
    era = Era(year)
    assert era.x_p2_swapped is old_1961
    assert era.ft_is_memory is old_1961
    assert era.class5_immediate_reads_memory is old_1961
    assert era.memory_top == top
    assert era.has_mag_tape is tape


def test_machine_default_era_is_superset() -> None:
    assert Machine().rules == Era(None)
    assert Machine(era=1961).rules == Era(1961)


def test_1961_swaps_x_and_p2() -> None:
    for year, expect_x in [(None, False), (1961, True)]:
        m = Machine(era=year)
        m.write(0o77774, 5)
        x = m.special[5]
        p2 = m.special[4]
        assert (x, p2) == ((5, 0) if expect_x else (0, 5))
        assert m.read(0o77774) == 5


def test_1961_77777_is_memory() -> None:
    word = from_octal("00 60020 00 4001 00003")
    m = Machine(era=1961)
    m.write(0o77777, word, tag=2)
    assert m.read(0o77777) == word
    assert m.special[7] == 0
    d = Machine()
    d.write(0o77777, word)
    assert d.read(0o77777) == 3  # 15-bit FT, widened


def test_missing_memory_hangs_on_fetch() -> None:
    m = Machine(era=1964)
    m.start(0o20000)
    assert m.run(10) is Halt.HANG
    assert "20000" in m.halt_detail


def test_missing_memory_hangs_on_operand() -> None:
    # HTR with a memory operand: SETS reads (20000) before the halt.
    order = from_octal("01 00000 00 0000 20000")
    m = Machine(era=1964)
    m.mem[0o10] = order
    m.start(0o10)
    assert m.run(10) is Halt.HANG
    assert "20000" in m.halt_detail
    d = Machine()
    d.mem[0o10] = order
    d.start(0o10)
    assert d.run(10) is Halt.HTR


def test_tape_orders_before_1963_unimplemented() -> None:
    m = Machine(era=1962)
    m.mem[0o10] = from_octal("00 66201 00 0000 00000")  # RW2 (rewind)
    m.start(0o10)
    assert m.run(5) is Halt.UNIMPLEMENTED
    assert m.halt_detail == "class 6 order 66201"

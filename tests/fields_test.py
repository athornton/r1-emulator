"""Field-by-field execution of the instruction cycle (BMO XII-6/7)."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from r1_emulator.cpu import (
    LOAD_ORDER,
    ML,
    ML_REPEAT,
    Field,
    Halt,
    Machine,
    Switch,
)
from r1_emulator.devices import self_loading_tape
from r1_emulator.word import from_octal
from tests.console_test import _trap_machine
from tests.programs_test import LOOPING, at, boot, read_test_tape, words

HALT = "01 00000 00 4000 00000"
CLA_200 = "01 21700 00 0000 00200"  # Z -> U, then bring (200) to U

Go = Callable[[Machine, int], Halt]


def _primed(m: Machine) -> Field:
    return m.primed  # defeats mypy's narrowing across method calls


def _halt(m: Machine) -> Halt:
    return m.halt


def by_orders(m: Machine, n: int) -> Halt:
    """Run with every field switch down: the whole-order `step()`."""
    return m.run(n)


def _order_by_fields(m: Machine) -> None:
    """Push the field button until the order in progress has ended."""
    while True:
        before = m.primed
        m.step_field()
        if (
            before is Field.AUX
            or m.primed is Field.FETCH
            or m.halt is not Halt.RUNNING
        ):
            return


def by_fields(m: Machine, n: int) -> Halt:
    """As `Machine.run`, but one field at a time."""
    k = 0
    while m.halt is Halt.RUNNING:
        if k >= n:
            m.halt = Halt.STEP_LIMIT
            break
        _order_by_fields(m)
        k += 1
    return m.halt


def _boot_and_go(name: str, n: int) -> Callable[[Go], Machine]:
    def drive(go: Go) -> Machine:
        m = boot(name)
        go(m, n)
        return m

    return drive


def _reader_test(go: Go) -> Machine:
    m = boot("reader-test-1964")
    go(m, 100_000)
    m.reader.mount(list(m.punch.frames))
    m.start(0o120)
    read_test_tape(m, lambda m: go(m, 200_000))
    return m


def _tag_test(go: Go) -> Machine:
    m = boot("tag-test-1964")
    go(m, 100)
    m.press_continue()
    go(m, 20_000)
    return m


def _float_range(go: Go) -> Machine:
    m = at("float-range-test", 0o15)
    go(m, 60_000)  # past the EOV trap (trap point 4)
    return m


def _mt_boot(go: Go) -> Machine:
    m = Machine()
    for name in ["mt-main", "mt-call", "mt-mark"]:
        origin, ws = words(name)
        m.reader.mount(self_loading_tape(origin, ws[:-1], ws[-1]))
        m.load_paper_tape()
        go(m, 10_000)
    return m


def _repeat_clear(go: Go) -> Machine:
    m = Machine()
    m.b[1], m.b[2] = 1, 0o200
    m.load_words(
        0o100,
        [
            from_octal("01 42002 00 4000 20000"),  # MLN: repeat mode
            from_octal("00 20001 62 4002 00777"),  # BMO IX-3 clear
            from_octal(HALT),
        ],
    )
    m.start(0o100)
    go(m, 10_000)
    return m


def _trap_point(point: int) -> Callable[[Go], Machine]:
    def drive(go: Go) -> Machine:
        m = _trap_machine(point, Switch.DOWN)
        go(m, 100)
        return m

    return drive


CORPUS: dict[str, Callable[[Go], Machine]] = {
    **{name: _boot_and_go(name, 2_000) for name in LOOPING},
    "tree": _boot_and_go("tree", 1_000),
    "reader-test-1964": _reader_test,
    "tag-test-1964": _tag_test,
    "float-range-test": _float_range,
    "mt-system-boot": _mt_boot,
    "repeat-clear": _repeat_clear,
    **{f"trap-point-{p}": _trap_point(p) for p in (1, 2, 3, 4)},
}


def _state(m: Machine) -> tuple[object, ...]:
    return (
        m.halt,
        m.steps,
        m.primed,
        m.a,
        m.b,
        m.special,
        m.mem,
        m.tags,
        m.i,
        m.printer.lines,
        m.punch.frames,
        m.typewriter,
    )


@pytest.mark.parametrize("name", list(CORPUS))
def test_field_stepping_matches_step(name: str) -> None:
    whole = CORPUS[name](by_orders)
    fields = CORPUS[name](by_fields)
    assert whole.steps > 0
    assert _state(fields) == _state(whole)


def _cla_machine() -> Machine:
    m = Machine()
    m.mem[0o200] = 5
    m.load_words(0o100, [from_octal(CLA_200), from_octal(HALT)])
    m.start(0o100)
    return m


def test_fields_prime_in_order() -> None:
    m = _cla_machine()
    assert _primed(m) is Field.FETCH
    for expected in [Field.SETU, Field.SETS, Field.OPN, Field.AUX]:
        m.step_field()
        assert _primed(m) is expected
        assert m.executing is None
    assert m.u == 5
    m.step_field()
    assert _primed(m) is Field.FETCH
    assert m.executing is None
    assert m.steps == 1
    assert m.cc == 0o101


def test_executing_is_the_running_field() -> None:
    seen = []
    m = Machine(native={0o100: lambda m: seen.append(m.executing)})
    m.start(0o100)
    m.step_field()
    assert seen == [Field.FETCH]
    assert m.executing is None


def test_neutral_field_switch_stops_there() -> None:
    m = _cla_machine()
    m.field_switches[Field.OPN] = Switch.NEUTRAL
    assert m.run() is Halt.FIELD_STOP
    assert _primed(m) is Field.OPN
    assert m.u == 0  # SETU ran (Z -> U); OPN has not
    m.step_field()  # the OPN push button
    assert _primed(m) is Field.AUX
    assert m.u == 5
    assert _halt(m) is Halt.FIELD_STOP
    m.press_continue()
    assert m.run() is Halt.FIELD_STOP  # stops again at the next OPN
    assert m.cc == 0o102
    m.field_switches[Field.OPN] = Switch.DOWN
    m.press_continue()
    assert m.run() is Halt.HTR


def test_up_field_switch_stops_too() -> None:
    m = _cla_machine()
    m.field_switches[Field.FETCH] = Switch.UP
    assert m.run() is Halt.FIELD_STOP
    assert _primed(m) is Field.FETCH
    assert m.steps == 0


def test_repeat_mode_skips_fetch() -> None:
    m = _repeat_clear(lambda m, n: m.halt)
    _order_by_fields(m)  # MLN
    assert _primed(m) is Field.FETCH
    _order_by_fields(m)  # the clear order, first time
    assert _primed(m) is Field.SETU
    assert m.cc == 0o102
    for expected in [Field.SETS, Field.OPN, Field.AUX, Field.SETU]:
        m.step_field()
        assert _primed(m) is expected
    assert m.cc == 0o102
    assert m.steps == 3
    assert m.run() is Halt.HTR
    assert not m.light_on(ML, ML_REPEAT)


def test_htr_primes_aux() -> None:
    m = Machine()
    m.load_words(0o100, [from_octal("01 00000 00 4000 00300")])
    m.start(0o100)
    assert m.run() is Halt.HTR
    assert _primed(m) is Field.AUX
    assert m.cc == 0o101
    m.press_continue()
    assert _primed(m) is Field.FETCH
    assert m.cc == 0o300
    assert _halt(m) is Halt.RUNNING


def test_continue_with_aux_switch_neutral_stops_before_aux() -> None:
    m = Machine()
    m.load_words(0o100, [from_octal("01 00000 00 4000 00300")])
    m.start(0o100)
    m.field_switches[Field.AUX] = Switch.NEUTRAL
    assert m.run() is Halt.HTR
    m.press_continue()
    assert _halt(m) is Halt.FIELD_STOP
    assert _primed(m) is Field.AUX
    assert m.cc == 0o300


def _tree_tape() -> list[int]:
    origin, ws = words("tree")
    return self_loading_tape(origin, ws[:-1], ws[-1])


def test_load_enters_at_opn() -> None:
    ref = boot("tree")
    assert ref.primed is Field.SETU  # the next order, from U, in repeat
    ref.run()
    m = Machine()
    m.reader.mount(_tree_tape())
    m.field_switches[Field.OPN] = Switch.NEUTRAL
    m.load_paper_tape()
    assert _halt(m) is Halt.FIELD_STOP
    assert _primed(m) is Field.OPN
    assert (m.i, m.u, m.cc) == (LOAD_ORDER, 0, 0)
    m.field_switches[Field.OPN] = Switch.DOWN
    m.press_continue()
    m.run()
    assert (m.halt, m.a, m.b, m.special, m.mem, m.printer.lines) == (
        ref.halt,
        ref.a,
        ref.b,
        ref.special,
        ref.mem,
        ref.printer.lines,
    )


def test_reader_wait_primes_opn_and_place_tape_primes_next() -> None:
    m = Machine(reader_waits=True)
    m.load_paper_tape()
    assert _halt(m) is Halt.READER_WAIT
    assert _primed(m) is Field.OPN
    m.place_tape(_tree_tape())
    assert _halt(m) is Halt.RUNNING
    assert _primed(m) is Field.SETU


def test_continue_while_reader_waits_does_nothing() -> None:
    ref = boot("tree")
    ref.run()
    m = Machine(reader_waits=True)
    m.load_paper_tape()
    m.press_continue()
    assert _halt(m) is Halt.READER_WAIT
    assert _primed(m) is Field.OPN
    m.place_tape(_tree_tape())
    m.run()
    assert (m.halt, m.a, m.b, m.mem) == (ref.halt, ref.a, ref.b, ref.mem)


def test_prime_abandons_cycle() -> None:
    m = _cla_machine()
    for _ in range(3):  # FETCH, SETU, SETS
        m.step_field()
    assert _primed(m) is Field.OPN
    assert m.s == 5
    m.prime(Field.FETCH)
    assert _primed(m) is Field.FETCH
    assert m.s == 5  # registers keep what the completed fields left
    assert m.run() is Halt.HTR  # the next order: CLA's OPN never ran
    assert m.u == 0
    assert m.steps == 2


def test_prime_mid_order_starts_an_order_there() -> None:
    m = _cla_machine()
    m.step_field()  # FETCH: CLA 200 is in I
    m.prime(Field.OPN)
    m.s = 7
    m.step()  # OPN and AUX of the order in I
    assert m.u == 7
    assert _primed(m) is Field.FETCH
    assert m.steps == 2


def test_reset_primes_fetch() -> None:
    m = Machine()
    m.load_words(0o100, [from_octal(HALT)])
    m.start(0o100)
    m.run()
    assert _primed(m) is Field.AUX
    m.reset()
    assert _primed(m) is Field.FETCH


def test_start_primes_fetch() -> None:
    m = _cla_machine()
    m.step_field()
    m.start(0o101)
    assert _primed(m) is Field.FETCH
    assert m.run() is Halt.HTR
    assert m.u == 0


def _htr_halted() -> Machine:
    m = Machine()
    m.load_words(0o100, [from_octal("01 00000 00 4000 00300")])
    m.start(0o100)
    assert m.run() is Halt.HTR
    return m


def _whole(m: Machine) -> tuple[object, ...]:
    return (*_state(m), m.executing, m.r, m.s, m.ctr, m.atr, m.repeat_active)


@pytest.mark.parametrize("push", [Machine.step, Machine.step_field])
def test_htr_halt_ignores_step_until_continue(
    push: Callable[[Machine], None],
) -> None:
    ref = _htr_halted()
    ref.press_continue()
    m = _htr_halted()
    before = _whole(m)
    push(m)
    assert _whole(m) == before
    m.press_continue()
    assert _whole(m) == _whole(ref)
    assert (m.cc, m.primed) == (0o300, Field.FETCH)

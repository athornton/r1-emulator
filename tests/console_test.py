"""Console toggles, continue and trap switches, RESET (BMO IX-6, XII)."""

import pytest

from r1_emulator.console import Line, Typewriter, clear, power_on
from r1_emulator.cpu import (
    IL,
    ML,
    ML_REPEAT,
    ML_TRAP,
    SL,
    TL,
    Field,
    Halt,
    Machine,
    Switch,
    light,
)
from r1_emulator.devices import TapeReader, self_loading_tape
from r1_emulator.word import SHORT_MASK, from_octal
from tests.programs_test import boot, read_test_tape, words

HALT = "01 00000 00 4000 00000"


def test_toggle_up_lights_and_holds() -> None:
    m = Machine()
    m.set_toggle(SL, 3, Switch.UP)
    assert m.light_on(SL, light(3))
    m.turn_off(SL, light(3))
    assert m.light_on(SL, light(3))
    m.set_lights(SL, 0)
    assert m.light_on(SL, light(3))
    assert m.toggle(SL, 3) is Switch.UP


def test_toggle_down_holds_off() -> None:
    m = Machine()
    m.set_toggle(ML, 2, Switch.DOWN)
    m.turn_on(ML, ML_REPEAT)
    assert not m.light_on(ML, ML_REPEAT)
    assert m.toggle(ML, 2) is Switch.DOWN


def test_forced_bit_survives_program_turn_on_and_store() -> None:
    m = Machine()
    m.set_toggle(ML, 1, Switch.DOWN)
    m.set_toggle(TL, 5, Switch.UP)
    # Lights 1 and 4 only: ML light 3 is the trap light and would trap.
    m.mem[0o200] = from_octal("00 00000 00 0000 44000")
    m.mem[0o201] = from_octal("00 00000 00 0000 77777")
    m.load_words(
        0o100,
        [
            from_octal("01 21700 00 0000 00200"),  # CLA 200
            from_octal("01 20001 00 4000 77772"),  # STO into ML (OR path)
            from_octal("01 42007 00 0000 00201"),  # turn off all of TL
            from_octal(HALT),
        ],
    )
    m.start(0o100)
    assert m.run() is Halt.HTR
    assert m.lights(ML) == light(4)
    assert m.lights(TL) == light(5)


def test_neutral_returns_control() -> None:
    m = Machine()
    m.set_toggle(IL, 4, Switch.UP)
    m.set_toggle(IL, 4, Switch.NEUTRAL)
    assert m.light_on(IL, light(4))
    m.turn_off(IL, light(4))
    assert not m.light_on(IL, light(4))
    assert m.toggle(IL, 4) is Switch.NEUTRAL


def test_all_neutral_is_unchanged() -> None:
    m = Machine()
    m.set_lights(IL, 0o12345)
    assert m.lights(IL) == 0o12345


def _halt(m: Machine) -> Halt:
    return m.halt  # defeats mypy's narrowing across method calls


def _field(m: Machine, name: str) -> object:
    return vars(m)[name]


def _htr_machine(continue_switch: Switch) -> Machine:
    m = Machine(continue_switch=continue_switch)
    m.load_words(0o100, [from_octal(HALT)])
    m.start(0o100)
    return m


def test_continue_up_halts_and_rings() -> None:
    up = _htr_machine(Switch.UP)
    assert up.run() is Halt.HTR
    assert up.bell == 1
    neutral = _htr_machine(Switch.NEUTRAL)
    assert neutral.run() is Halt.HTR
    assert neutral.bell == 0
    down = _htr_machine(Switch.DOWN)
    assert down.run() is not Halt.HTR
    assert down.bell == 0


def _trap_machine(point: int, trap_switch: Switch) -> Machine:
    """Build a program that traps at the given BMO XII-8 trap point.

    The trap target (11 for a control tag 1, 15 for an arithmetic tag 1,
    14 for the status trap) holds a halt.
    """
    m = Machine(trap_switch=trap_switch)
    order = from_octal("01 21700 00 0000 00200")  # CLA 200
    m.mem[0o200] = 5
    if point == 1:
        m.load_words(0o100, [order], [1])  # control tag on I
        m.set_lights(TL, light(4))
    elif point == 2:
        m.tags[0o200] = 1  # arithmetic tag on S
        m.load_words(0o100, [order])
        m.set_lights(TL, light(1))
    elif point == 3:
        m.load_words(0o100, [order], [1])
        m.set_lights(TL, light(7))
    else:
        m.load_words(0o100, [order])
        m.set_lights(TL, light(10))  # U positive
    target = {1: 0o11, 2: 0o15, 3: 0o11, 4: 0o14}[point]
    m.mem[target] = from_octal(HALT)
    m.turn_on(ML, ML_TRAP)
    m.start(0o100)
    return m


@pytest.mark.parametrize("point", [1, 2, 3, 4])
@pytest.mark.parametrize("switch", [Switch.NEUTRAL, Switch.UP])
def test_trap_switch_halts_with_trap_point(point: int, switch: Switch) -> None:
    # UP behaving like NEUTRAL is INFERRED.
    down = _trap_machine(point, Switch.DOWN)
    assert down.run() is Halt.HTR
    assert down.trap_point == 0

    m = _trap_machine(point, switch)
    assert m.run() is Halt.TRAP_HALT
    assert m.trap_point == point
    m.press_trap()
    assert _halt(m) is Halt.RUNNING
    assert m.trap_point == 0
    assert m.run() is Halt.HTR
    assert (m.cc, m.u, m.i) == (down.cc, down.u, down.i)
    assert m.mem == down.mem


def test_press_trap_when_not_trap_halted_does_nothing() -> None:
    m = _htr_machine(Switch.NEUTRAL)
    m.run()
    m.press_trap()
    assert m.halt is Halt.HTR


def test_reset_stops_and_clears_control_state() -> None:
    m = _trap_machine(1, Switch.NEUTRAL)
    m.run()
    assert m._pending_trap is not None
    m.__dict__.update(repeat_active=True, _next_from_u=True)
    m.mem[0o300] = 7
    m.a[2] = 9
    cc = m.cc
    m.reset()
    assert m.halt is Halt.HTR
    assert _field(m, "_pending_trap") is None
    assert not _field(m, "repeat_active")
    assert not _field(m, "_next_from_u")
    assert m.trap_point == 0
    assert (m.cc, m.mem[0o300], m.a[2]) == (cc, 7, 9)
    m.press_continue()
    assert _halt(m) is Halt.RUNNING


def test_reset_forgets_pending_halt_and_transfer() -> None:
    m = _htr_machine(Switch.NEUTRAL)
    m.run()
    assert m._pending_target is not None
    m.reset()
    assert _field(m, "_pending_target") is None
    m.press_continue()
    assert _halt(m) is Halt.RUNNING


@pytest.mark.parametrize("point", [3, 4])
def test_htr_order_never_reaches_a_trap_halt(point: int) -> None:
    # Regression guard: HTR is set in OPN, and an order whose OPN halts is
    # abandoned before AUX, so trap points 3 and 4 cannot overwrite the HTR
    # halt and strand _pending_target.
    m = Machine(trap_switch=Switch.NEUTRAL)
    ctr = 1 if point == 3 else 0
    m.load_words(0o100, [from_octal(HALT)], [ctr])
    m.set_lights(TL, light(7 if point == 3 else 10))
    m.turn_on(ML, ML_TRAP)
    m.start(0o100)
    assert m.run() is Halt.HTR
    assert m.trap_point == 0
    assert _field(m, "_pending_target") is not None
    m.press_continue()
    assert _field(m, "_pending_target") is None


def test_press_continue_from_trap_halt_clears_trap_point() -> None:
    m = _trap_machine(1, Switch.NEUTRAL)
    assert m.run() is Halt.TRAP_HALT
    m.press_continue()
    assert m.trap_point == 0


def _tree_tape() -> list[int]:
    origin, ws = words("tree")
    return self_loading_tape(origin, ws[:-1], ws[-1])


def _state(m: Machine) -> tuple[object, ...]:
    return (m.halt, m.a, m.b, m.special, m.mem, m.printer.lines)


def test_load_waits_then_boots_when_tape_placed() -> None:
    ref = boot("tree")
    ref.run()
    m = Machine(reader_waits=True)
    m.load_paper_tape()
    assert m.halt is Halt.READER_WAIT
    assert m.low_paper_tape
    m.place_tape(_tree_tape())
    m.run()
    assert _state(m) == _state(ref)


def test_wait_mid_tape() -> None:
    tape = _tree_tape()
    ref = Machine()
    ref.reader.mount(tape)
    ref.load_paper_tape()
    ref.run()
    for cut in (5, 8, 13, 100):
        m = Machine(reader_waits=True)
        m.reader.mount(tape[:cut])
        m.load_paper_tape()
        m.run()
        assert m.halt is Halt.READER_WAIT
        m.place_tape(tape[cut:])
        m.run()
        assert _state(m) == _state(ref)


def test_reader_test_waits_at_121() -> None:
    plain = boot("reader-test-1964")
    plain.run(100_000)
    frames = list(plain.punch.frames)
    plain.reader.mount(frames)
    plain.start(0o120)
    halts = read_test_tape(plain, lambda m: m.run(200_000))
    origin, ws = words("reader-test-1964")
    m = Machine(reader_waits=True)
    m.reader.mount(self_loading_tape(origin, ws[:-1], ws[-1]))
    m.load_paper_tape()
    m.run(100_000)
    assert m.halt is Halt.READER_WAIT
    steps = m.steps
    m.place_tape(list(m.punch.frames))
    assert read_test_tape(m, lambda m: m.run(200_000)) == halts == 3 * 65
    assert m.halt is Halt.READER_WAIT
    assert m.steps > steps  # the wait was resumed without start(0o120)
    assert m.reader.pos == len(m.reader.frames)  # all the tape was read
    assert m.printer.lines == plain.printer.lines == []


def test_reader_test_waits_then_reports_a_bad_frame() -> None:
    origin, ws = words("reader-test-1964")
    m = Machine(reader_waits=True)
    m.reader.mount(self_loading_tape(origin, ws[:-1], ws[-1]))
    m.load_paper_tape()
    m.run(100_000)
    assert m.halt is Halt.READER_WAIT
    frames = list(m.punch.frames)
    frames[frames.index(0o06, 20)] = 0o07
    m.place_tape(frames)
    assert read_test_tape(m, lambda m: m.run(200_000)) == 3 * 65
    assert m.halt is Halt.READER_WAIT
    assert len(m.printer.lines) == 1
    assert m.printer.lines[0].startswith("ERROR ERROR")


def test_run_still_reports_empty() -> None:
    m = Machine()
    m.load_paper_tape()
    m.run()
    assert m.halt is Halt.TAPE_EMPTY


def test_append_keeps_unread() -> None:
    r = TapeReader()
    r.mount([1, 2, 3])
    r.next_frame()
    r.append([9])
    assert r.frames == [2, 3, 9]
    assert r.pos == 0


# ---------------------------------------------------------------- Task 5:
# typewriter, portable keyboard, clear switches, power (BMO XII-1 to 4)


def _type(m: Machine, tw: Typewriter, text: str) -> None:
    for ch in text:
        tw.key(m, int(ch))


def test_read_in_short_register() -> None:
    m, tw = Machine(), Typewriter()
    m.b[3] = 0o77777
    tw.press_read_in()
    assert tw.read_in
    tw.select(m, "B3")
    assert m.b[3] == 0
    assert tw.paper[-1].red
    assert tw.paper[-1].text == "B3".ljust(13)  # tab across 13 positions
    assert tw.carriage == 0
    _type(m, tw, "123")
    assert m.b[3] == 0o123
    assert tw.carriage == 3
    _type(m, tw, "45")
    assert m.b[3] == 0o12345
    assert tw.carriage == -1


def test_read_in_cc_does_not_touch_p2() -> None:
    m, tw = Machine(), Typewriter()
    m.special[4] = 0o11111
    tw.press_read_in()
    tw.select(m, "CC")
    _type(m, tw, "00123")
    assert m.cc == 0o123
    assert m.special[4] == 0o11111


def test_read_in_long_register_fills_as_typed() -> None:
    m, tw = Machine(), Typewriter()
    tw.press_read_in()
    tw.select(m, "U")
    assert tw.paper[-1].text == "U"
    seen = []
    for n, ch in enumerate("123456701234567012", 1):
        tw.key(m, int(ch))
        seen.append(m.u)
        assert tw.carriage == (n if n < 18 else -1)
    assert seen[0] == 0o1
    assert seen[1] == 0o12
    assert m.u == 0o123456701234567012


def test_read_in_then_notes_do_not_change_register() -> None:
    m, tw = Machine(), Typewriter()
    tw.press_read_in()
    tw.select(m, "T4")
    _type(m, tw, "000000000000000007")
    assert m.a[4] == 7
    _type(m, tw, "654")
    assert m.a[4] == 7
    assert tw.paper[-1].text == "T4" + "000000000000000007" + " " * 5 + "654"
    assert tw.carriage == -1


def test_read_out_types_value_black() -> None:
    m, tw = Machine(), Typewriter()
    m.a[2] = 0o123
    m.b[1] = 0o777
    tw.press_read_out()
    assert not tw.read_in
    tw.select(m, "R")
    assert tw.paper[-1] == Line("R" + f"{0o123:018o}", red=False)
    tw.select(m, "B1")
    assert tw.paper[-1] == Line("B1".ljust(13) + "00777", red=False)
    assert tw.carriage == -1
    assert m.a[2] == 0o123


def test_program_output_is_black() -> None:
    tw = Typewriter()
    tw.program_output("000000000000000012")
    assert tw.paper == [Line("000000000000000012", red=False)]


def test_keyboard_selects_u() -> None:
    m, tw = Machine(), Typewriter()
    m.u = 5
    tw.keyboard(m, "U")
    assert tw.read_in
    assert tw.selected == "U"
    assert m.u == 0
    _type(m, tw, "17")
    assert m.u == 0o17
    tw.keyboard(m, "CC")
    assert tw.selected == "CC"
    tw.keyboard(m, "I")
    assert tw.selected == "I"
    with pytest.raises(ValueError, match="keyboard"):
        tw.keyboard(m, "R")


def test_clear_groups() -> None:
    m = Machine()

    def dirty() -> None:
        m.a[:] = [7] * 8
        m.b[:] = [7] * 8
        m.special[:] = [7] * 8
        m.i = m.atr = m.ctr = 7
        m.mem[5] = 9
        m.tags[5] = 3

    dirty()
    clear(m, "URS")
    assert m.a == [7, 0, 0, 0, 7, 7, 7, 7]
    assert m.b == [7] * 8
    dirty()
    clear(m, "T")
    assert m.a == [7, 7, 7, 7, 0, 0, 0, 0]
    dirty()
    clear(m, "B")
    assert m.b == [0] * 8
    assert m.a == [7] * 8
    dirty()
    clear(m, "SPECIAL")
    assert m.special == [0] * 8
    assert (m.i, m.atr, m.ctr) == (0, 0, 0)
    assert m.b == [7] * 8
    assert m.mem[5] == 9
    dirty()
    clear(m, "MEMORY")
    assert m.mem[5] == 0
    assert m.tags[5] == 0
    assert m.a == [7] * 8
    with pytest.raises(ValueError, match="group"):
        clear(m, "NOPE")


def test_clear_respects_forced_toggle() -> None:
    m = Machine()
    m.set_toggle(SL, 3, Switch.UP)
    m.set_toggle(IL, 1, Switch.DOWN)
    m.set_lights(IL, SHORT_MASK)
    clear(m, "SPECIAL")
    assert m.light_on(SL, light(3))
    assert m.lights(IL) == 0


def test_power_on_keeps_memory() -> None:
    m = Machine()
    m.mem[100] = 0o123
    m.tags[100] = 2
    m.u = 5
    m.b[2] = 4
    m.i = 6
    m.atr = 7
    m.ctr = 8
    m.halt = Halt.RUNNING
    power_on(m)
    assert m.mem[100] == 0o123
    assert m.tags[100] == 2
    assert m.u == 0
    assert m.b[2] == 0
    assert (m.i, m.atr, m.ctr) == (0, 0, 0)
    assert m.halt is Halt.HTR
    assert m.primed is Field.FETCH


def test_read_in_with_forced_toggle_does_not_shift_forced_bits() -> None:
    m, tw = Machine(), Typewriter()
    m.set_toggle(SL, 15, Switch.UP)  # bit 1 of the register forced on
    tw.press_read_in()
    tw.select(m, "SL")
    _type(m, tw, "00000")
    assert m.lights(SL) == 0o00001
    tw.select(m, "SL")
    _type(m, tw, "12340")
    assert m.lights(SL) == 0o12341

"""The front panel's state and the runner thread that owns the machine.

The runner is driven synchronously through `Runner.pump` with a fake clock
whose time moves only when the runner sleeps, so nothing here waits.
"""

from __future__ import annotations

import json
import time
from typing import Any

import pytest

from r1_emulator.cpu import SL, Field, Halt, Machine, Switch, light
from r1_emulator.devices import FLEX_FEED, MagTape, self_loading_tape
from r1_emulator.era import Era
from r1_emulator.panel.runner import FRAME_SECONDS, POWER_ON_SECONDS, Runner
from r1_emulator.panel.state import (
    LAMPS,
    Clear,
    PanelState,
    Toggle,
    parse_action,
)
from r1_emulator.timing import timing_for
from r1_emulator.word import from_octal
from tests.programs_test import boot, words

HALT = "01 00000 00 4000 00000"
SLN1 = "01 42000 00 4000 40000"  # turn on SL light 1
SLF1 = "01 42004 00 4000 40000"  # turn off SL light 1


class FakeClock:
    """Seconds that pass only when the runner sleeps."""

    def __init__(self) -> None:
        self.now = 100.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += max(0.0, seconds)


def make(era: Era | None = None) -> tuple[Runner, Machine, FakeClock]:
    clock = FakeClock()
    m = Machine(era=era)
    runner = Runner(m, PanelState(), clock=clock, sleep=clock.sleep)
    return runner, m, clock


def act(runner: Runner, **data: Any) -> None:
    runner.submit(parse_action(data))


def power_up(runner: Runner) -> None:
    act(runner, type="power")
    # Each idle pass sleeps to the next 1/30 s frame.
    runner.pump(round(POWER_ON_SECONDS * 30) + 5)
    assert runner.state.power


def run_to_stop(runner: Runner, limit: int = 100_000) -> None:
    runner.pump(1)
    for _ in range(limit):
        if runner.machine.halt is not Halt.RUNNING:
            return
        runner.pump(1)
    raise AssertionError("machine did not stop")


def halt_of(m: Machine) -> Halt:
    """Read ``m.halt`` afresh (mypy keeps an earlier narrowing)."""
    return m.halt


def start_at(runner: Runner, address: int) -> None:
    runner.machine.b[0] = address
    act(runner, type="continue_button")


def lamps(runner: Runner) -> dict[str, list[float]]:
    runner.publish()
    return runner.state.snapshot()["lamps"]


def test_power_on_then_load_runs_tree() -> None:
    ref = boot("tree")
    ref.run()
    runner, m, _ = make()
    origin, ws = words("tree")
    runner.place_tape(self_loading_tape(origin, ws[:-1], ws[-1]))
    power_up(runner)
    act(runner, type="load")
    run_to_stop(runner)
    assert m.halt is Halt.HTR
    assert m.printer.lines == ref.printer.lines
    assert (m.cc, m.u, m.mem) == (ref.cc, ref.u, ref.mem)
    assert m.reader_waits


def test_toggle_action_forces_light() -> None:
    runner, m, _ = make()
    power_up(runner)
    act(runner, type="toggle", reg="SL", light=3, pos="up")
    runner.pump(1)
    assert m.light_on(SL, light(3))
    assert m.toggle(SL, 3) is Switch.UP
    lit = lamps(runner)["SL"]
    assert lit[2] == 1.0
    assert sum(lit) == 1.0
    snap = runner.state.snapshot()
    assert snap["switches"]["toggles"]["SL"][2] == "up"


def test_brightness_is_fraction_lit() -> None:
    runner, m, _ = make()
    power_up(runner)
    program = [SLN1, SLF1] * 100 + ["01 01000 00 4000 00010"]
    m.load_words(0o10, [from_octal(w) for w in program])
    start_at(runner, 0o10)
    runner.pump(1)
    lamps(runner)  # start a fresh frame
    runner.pump(300)
    assert m.halt is Halt.RUNNING
    lit = lamps(runner)
    assert lit["SL"][0] == pytest.approx(0.5, abs=0.1)
    assert lit["SL"][1:] == [0.0] * 14
    # Whole orders at full speed: each field executes a fifth of the time.
    assert lit["executing"] == pytest.approx([0.2] * 5)
    assert lit["on"] == [1.0]
    assert lit["off"] == [0.0]


def test_buttons_ignored_when_off() -> None:
    runner, m, _ = make()
    act(runner, type="load")
    act(runner, type="reset")
    act(runner, type="keyboard", reg="U")
    runner.pump(5)
    assert m.halt is Halt.HTR
    assert not runner.state.typewriter.read_in
    assert m.steps == 0
    lit = lamps(runner)
    assert lit["off"] == [1.0]
    assert all(v == 0.0 for k, ls in lit.items() if k != "off" for v in ls)
    assert runner.state.snapshot()["power"] is False


def test_switches_kept_when_off_and_apply_at_power_on() -> None:
    runner, m, _ = make()
    act(runner, type="toggle", reg="SL", light=3, pos="up")
    act(runner, type="field_switch", field="OPN", pos="neutral")
    act(runner, type="continue_switch", pos="up")
    act(runner, type="trap_switch", pos="neutral")
    act(runner, type="many_one", pos="down")
    runner.pump(5)
    sw = runner.state.snapshot()["switches"]
    assert sw["toggles"]["SL"][2] == "up"
    assert sw["fields"]["OPN"] == "neutral"
    assert (sw["continue"], sw["trap"], sw["many_one"]) == (
        "up",
        "neutral",
        "down",
    )
    assert lamps(runner)["SL"] == [0.0] * 15  # dark while off
    power_up(runner)
    assert m.toggle(SL, 3) is Switch.UP
    assert m.light_on(SL, light(3))
    assert m.field_switches[Field.OPN] is Switch.NEUTRAL
    assert m.continue_switch is Switch.UP
    assert m.trap_switch is Switch.NEUTRAL
    assert lamps(runner)["SL"][2] == 1.0


def test_power_on_sequence_then_power_on_clears() -> None:
    runner, m, _ = make()
    m.u = 0o777
    act(runner, type="power")
    runner.pump(1)
    early = sum(sum(v) for v in lamps(runner).values())
    runner.pump(round(POWER_ON_SECONDS * 30 * 0.6))
    later = sum(sum(v) for v in lamps(runner).values())
    assert later > early
    assert m.u == 0o777  # not yet on
    runner.pump(round(POWER_ON_SECONDS * 30 * 0.5) + 2)
    assert m.u == 0
    assert m.halt is Halt.HTR
    lit = lamps(runner)
    assert lit["on"] == [1.0]
    assert lit["U"] == [0.0] * 54
    assert lit["primed"] == [1.0, 0.0, 0.0, 0.0, 0.0]


def test_tear_punch_to_reader() -> None:
    runner, m, _ = make()
    power_up(runner)
    act(runner, type="feed_tape", held_ms=100)
    runner.pump(1)
    feed = [FLEX_FEED] * 6  # 0.1 s at 60 frames a second
    assert m.punch.frames == feed
    runner.publish()
    assert runner.punched() == bytes(feed)
    assert runner.state.snapshot()["punch_frames"] == 6
    act(runner, type="tear_punch", to="reader")
    runner.pump(1)
    assert m.punch.frames == []
    assert m.reader.frames[m.reader.pos :] == feed
    runner.publish()
    assert runner.punched() == b""
    snap = runner.state.snapshot()
    assert snap["reader_frames_left"] == 6
    assert snap["punch_frames"] == 0


def test_tear_punch_discards_only_the_frames_taken() -> None:
    runner, m, _ = make()
    power_up(runner)
    act(runner, type="feed_tape", held_ms=50)
    runner.pump(1)
    runner.publish()
    taken = runner.punched()
    assert len(taken) == 3
    m.punch.punch(0o17)  # punched after the download
    act(runner, type="tear_punch", to="discard", frames=len(taken))
    runner.pump(1)
    assert m.punch.frames == [0o17]
    runner.publish()
    assert runner.punched() == bytes([0o17])
    assert runner.state.snapshot()["punch_frames"] == 1


def test_feed_tape_punches_at_least_one_frame() -> None:
    runner, m, _ = make()
    power_up(runner)
    act(runner, type="feed_tape", held_ms=0)
    runner.pump(1)
    assert m.punch.frames == [FLEX_FEED]


def test_note_for_unimplemented_order() -> None:
    runner, m, _ = make(Era.Y1962)
    power_up(runner)
    m.mem[0o10] = from_octal("00 66201 00 0000 00000")  # RW2 (rewind)
    start_at(runner, 0o10)
    run_to_stop(runner)
    assert m.halt is Halt.UNIMPLEMENTED
    runner.publish()
    note = runner.state.snapshot()["note"]
    assert "unimplemented order" in note
    assert "class 6 order 66201" in note
    act(runner, type="reset")
    runner.pump(1)
    runner.publish()
    assert runner.state.snapshot()["note"] == ""


def test_clear_clears_the_note() -> None:
    runner, m, _ = make(Era.Y1962)
    power_up(runner)
    m.mem[0o10] = from_octal("00 66201 00 0000 00000")
    start_at(runner, 0o10)
    run_to_stop(runner)
    act(runner, type="clear", group="URS", held_ms=50)
    runner.pump(2)
    runner.publish()
    assert runner.state.snapshot()["note"] == ""


def test_real_speed_paces_orders() -> None:
    runner, m, clock = make(Era.Y1962)
    power_up(runner)
    program = [
        f"01 01000 00 4000 {a + 1:05o}" for a in range(0o10, 0o10 + 999)
    ]
    m.load_words(0o10, [from_octal(w) for w in [*program, HALT]])
    act(runner, type="throttle", real=True)
    start_at(runner, 0o10)
    before, t0 = m.steps, clock.now
    run_to_stop(runner)
    assert m.steps - before == 1000
    assert m.halt is Halt.HTR
    # The orders are run; the clock still owes the real machine's time.
    assert clock.now + runner.pacing_seconds == pytest.approx(t0 + 0.025)
    for _ in range(100):
        if runner.pacing_seconds == 0:
            break
        runner.pump(1)
    assert clock.now - t0 == pytest.approx(0.025, abs=1e-9)
    assert timing_for(Era.Y1962).order_seconds == pytest.approx(25e-6)


def test_real_speed_never_sleeps_past_a_frame() -> None:
    # 30 typewriter orders (18 characters each, 1.8 s) and a jump.
    runner, m, clock = make(Era.Y1962)
    power_up(runner)
    program = ["00 60700 00 0000 00000"] * 30 + ["01 01000 00 4000 00010"]
    m.load_words(0o10, [from_octal(w) for w in program])
    act(runner, type="throttle", real=True)
    start_at(runner, 0o10)
    clock.sleeps.clear()
    runner.pump(200)
    assert m.typewriter  # it ran
    assert max(clock.sleeps) <= FRAME_SECONDS + 1e-9
    # Actions still apply while it keeps pace: RESET stops it at once.
    act(runner, type="reset")
    runner.pump(1)
    assert halt_of(m) is Halt.HTR
    # Wall time keeps pace with the typing it did.
    typed = sum(len(text) for text in m.typewriter)
    assert typed * 0.1 <= sum(clock.sleeps) + 2.0  # one order's lead


def test_stop_interrupts_a_wait() -> None:
    runner = Runner(Machine(), PanelState())
    runner.start()
    time.sleep(0.05)
    t0 = time.monotonic()
    runner.stop()
    runner.join(timeout=5)
    assert not runner.is_alive()
    assert time.monotonic() - t0 < FRAME_SECONDS / 2


def test_full_speed_does_not_sleep_while_running() -> None:
    runner, m, clock = make(Era.Y1962)
    power_up(runner)
    m.load_words(0o10, [from_octal("01 01000 00 4000 00010")])
    start_at(runner, 0o10)
    t0 = clock.now
    runner.pump(50)
    assert m.halt is Halt.RUNNING
    assert clock.now == t0


def test_field_button_steps_one_field() -> None:
    runner, m, _ = make()
    power_up(runner)
    m.load_words(0o10, [from_octal(HALT)])
    m.b[0] = 0o10
    act(runner, type="field_switch", field="FETCH", pos="neutral")
    act(runner, type="field_button", field="FETCH")
    runner.pump(1)
    assert m.primed is Field.SETU
    assert m.cc == 0o11
    # The button of a field whose switch is down does nothing.
    act(runner, type="field_button", field="SETU")
    runner.pump(1)
    assert m.primed is Field.SETU
    lit = lamps(runner)
    assert lit["primed"] == [0.0, 1.0, 0.0, 0.0, 0.0]
    assert lit["executing"] == [0.0] * 5


def test_field_switch_down_resumes_from_field_stop() -> None:
    runner, m, _ = make()
    power_up(runner)
    m.load_words(0o10, [from_octal("01 01000 00 4000 00010")])
    act(runner, type="field_switch", field="OPN", pos="neutral")
    start_at(runner, 0o10)
    run_to_stop(runner)
    assert m.halt is Halt.FIELD_STOP
    assert m.primed is Field.OPN
    before = m.steps
    act(runner, type="field_switch", field="OPN", pos="down")
    runner.pump(3)
    assert m.steps > before  # running again: new orders begun
    assert halt_of(m) is Halt.RUNNING


def test_continue_lamp_at_htr() -> None:
    runner, m, _ = make()
    power_up(runner)
    m.load_words(0o10, [from_octal("01 00000 00 4000 00020")])
    m.load_words(0o20, [from_octal(HALT)])
    start_at(runner, 0o10)
    run_to_stop(runner)
    assert lamps(runner)["continue"] == [1.0]
    act(runner, type="continue_button")
    run_to_stop(runner)
    assert m.cc == 0o21
    assert lamps(runner)["continue"] == [1.0]


def test_typewriter_actions_and_carriage() -> None:
    runner, m, _ = make()
    power_up(runner)
    act(runner, type="keyboard", reg="CC")
    act(runner, type="key", digit=1)
    act(runner, type="key", digit=7)
    runner.pump(1)
    assert m.cc == 0o17
    lit = lamps(runner)
    assert lit["read_in"] == [1.0]
    assert lit["carriage"][2] == 1.0
    assert sum(lit["carriage"]) == 1.0
    paper = runner.state.snapshot()["typewriter"]
    assert paper[-1]["red"] is True
    assert paper[-1]["text"].startswith("CC")


def test_carriage_lamp_19_once_register_complete() -> None:
    runner, m, _ = make()
    power_up(runner)
    act(runner, type="keyboard", reg="CC")
    for d in (0, 0, 0, 1, 7):
        act(runner, type="key", digit=d)
    runner.pump(1)
    assert m.cc == 0o17
    lit = lamps(runner)
    assert lit["carriage"][18] == 1.0
    assert sum(lit["carriage"]) == 1.0
    act(runner, type="key", digit=3)  # a note: the carriage stays past
    runner.pump(1)
    assert lamps(runner)["carriage"][18] == 1.0
    act(runner, type="read_out")
    runner.pump(1)
    assert sum(lamps(runner)["carriage"]) == 0.0


def test_advance_printer_marks_page_break() -> None:
    runner, m, _ = make()
    power_up(runner)
    m.printer.lines.append("FIRST")
    m.printer.current = list("HALF")
    act(runner, type="advance_printer")
    runner.pump(1)
    runner.publish()
    assert runner.state.snapshot()["printer"] == ["FIRST", "HALF", "\f"]


def test_snapshot_shape_is_json() -> None:
    runner, m, _ = make()
    m.mount_mag_tape(1, MagTape())
    power_up(runner)
    snap = runner.state.snapshot()
    json.dumps(snap)
    assert {k: len(v) for k, v in snap["lamps"].items()} == LAMPS
    assert snap["lamps"]["memory_error"] == [0.0]
    assert snap["switches"]["fields"] == dict.fromkeys(
        ["FETCH", "SETU", "SETS", "OPN", "AUX"], "down"
    )
    assert snap["switches"]["continue"] == "neutral"
    assert snap["switches"]["trap"] == "down"
    assert snap["mag_tapes"] == {"1": {"items": 0, "position": 0}}
    assert snap["real_speed"] is False
    assert snap["bell"] == 0
    assert snap["note"] == ""
    for key in ("typewriter", "printer", "reader_frames_left"):
        assert key in snap


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"type": "warp"}, "unknown action"),
        ({"type": "toggle", "reg": "SL", "light": 16, "pos": "up"}, "light"),
        ({"type": "toggle", "reg": "SL", "light": 3, "pos": "left"}, "pos"),
        ({"type": "toggle", "reg": "U", "light": 3, "pos": "up"}, "reg"),
        ({"type": "toggle", "reg": "SL", "light": True, "pos": "up"}, "light"),
        ({"type": "clear", "group": "MEMORY", "held_ms": 10}, "1000"),
        ({"type": "clear", "group": "Z", "held_ms": 10}, "group"),
        ({"type": "field_button", "field": "F9"}, "field"),
        ({"type": "keyboard", "reg": "B1"}, "reg"),
        ({"type": "key", "digit": 8}, "digit"),
        ({"type": "tear_punch", "to": "bin"}, "to"),
        ({"type": "tear_punch", "to": "discard", "frames": -1}, "frames"),
        ({"type": "tear_punch", "to": "discard", "frames": "3"}, "frames"),
        ({"type": "throttle", "real": 1}, "real"),
        ({"type": "feed_tape", "held_ms": -1}, "held_ms"),
        ({"type": "power", "extra": 1}, "extra"),
        ({"type": "toggle", "reg": "SL", "pos": "up"}, "light"),
        ({"reg": "SL"}, "type"),
        ([], "object"),
    ],
)
def test_parse_action_rejects(data: Any, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_action(data)


def test_parse_action_accepts() -> None:
    assert parse_action(
        {"type": "toggle", "reg": "IL", "light": 15, "pos": "down"}
    ) == Toggle("IL", 15, Switch.DOWN)
    assert parse_action(
        {"type": "clear", "group": "MEMORY", "held_ms": 1000}
    ) == Clear("MEMORY", 1000)
    for data in [
        {"type": "power"},
        {"type": "field_switch", "field": "AUX", "pos": "neutral"},
        {"type": "field_button", "field": "SETS"},
        {"type": "continue_switch", "pos": "up"},
        {"type": "continue_button"},
        {"type": "trap_switch", "pos": "neutral"},
        {"type": "trap_button"},
        {"type": "reset"},
        {"type": "load"},
        {"type": "feed_tape", "held_ms": 500},
        {"type": "advance_printer"},
        {"type": "many_one", "pos": "up"},
        {"type": "read_in"},
        {"type": "read_out"},
        {"type": "select", "reg": "T4"},
        {"type": "keyboard", "reg": "U"},
        {"type": "key", "digit": 0},
        {"type": "tear_punch", "to": "discard"},
        {"type": "tear_punch", "to": "discard", "frames": 0},
        {"type": "tear_punch", "to": "reader", "frames": 12},
        {"type": "throttle", "real": False},
    ]:
        parse_action(data)


def test_stop_ends_the_thread() -> None:
    runner = Runner(Machine(), PanelState())
    runner.start()
    runner.stop()
    runner.join(timeout=5)
    assert not runner.is_alive()

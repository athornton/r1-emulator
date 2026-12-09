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
from r1_emulator.devices import FLEX_FEED, MagTape, Marker, self_loading_tape
from r1_emulator.era import Era
from r1_emulator.panel import runner as runner_module
from r1_emulator.panel.runner import (
    FRAME_SECONDS,
    POWER_ON_SECONDS,
    TAPE_BACKLOG_LIMIT,
    Runner,
)
from r1_emulator.panel.state import (
    LAMPS,
    Clear,
    PanelState,
    Reset,
    Toggle,
    parse_action,
)
from r1_emulator.timing import timing_for
from r1_emulator.word import from_octal
from tests.programs_test import boot, words

HALT = "01 00000 00 4000 00000"
LOOP = "01 01000 00 4000 00010"  # at 10: jump to 10
PHX = "00 60400 00 0000 00000"  # punch S as hexads (64 frames when U = 0)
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
    act(runner, type="field_switch", field="SETU", pos="neutral")
    act(runner, type="field_button", field="FETCH")
    runner.pump(1)
    assert m.primed is Field.SETU
    assert m.cc == 0o11
    assert m.halt is Halt.FIELD_STOP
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
        ({"type": "crank", "notches": 0}, "notches"),
        ({"type": "crank", "notches": 61}, "notches"),
        ({"type": "crank", "notches": "3"}, "notches"),
        ({"type": "keyboard", "reg": "B1"}, "reg"),
        ({"type": "key", "digit": 8}, "digit"),
        ({"type": "tear_punch", "to": "bin"}, "to"),
        ({"type": "tear_punch", "to": "discard", "frames": -1}, "frames"),
        ({"type": "tear_punch", "to": "discard", "frames": "3"}, "frames"),
        ({"type": "throttle", "real": 1}, "real"),
        ({"type": "feed_tape", "held_ms": -1}, "held_ms"),
        ({"type": "feed_tape", "held_ms": 60_001}, "held_ms"),
        ({"type": "feed_tape", "held_ms": 10**400}, "held_ms"),
        ({"type": "clear", "group": "URS", "held_ms": 60_001}, "held_ms"),
        ({"type": "clear", "group": "MEMORY", "held_ms": 10**400}, "held_ms"),
        (
            {
                "type": "tear_punch",
                "to": "discard",
                "frames": 1_300_000 + 2**16 + 1,
            },
            "frames",
        ),
        ({"type": "key", "digit": 10**400}, "digit"),
        (
            {"type": "toggle", "reg": "SL", "light": 10**400, "pos": "up"},
            "light",
        ),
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
        {"type": "feed_tape", "held_ms": 60_000},
        {"type": "clear", "group": "T", "held_ms": 60_000},
        {"type": "tear_punch", "to": "reader", "frames": 1_300_000 + 2**16},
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


def test_feed_tape_held_a_minute_is_bounded() -> None:
    runner, m, _ = make()
    power_up(runner)
    act(runner, type="feed_tape", held_ms=60_000)
    runner.pump(1)
    assert len(m.punch.frames) == 3600  # a minute at 60 frames a second


def start_loop(runner: Runner, program: list[str]) -> None:
    """Load ``program`` at 10, ending in a jump back to 10, and start it."""
    m = runner.machine
    m.load_words(0o10, [from_octal(w) for w in [*program, LOOP]])
    start_at(runner, 0o10)


def test_paper_keeps_the_last_lines(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(runner_module, "PAPER_LIMIT", 5)
    runner, m, _ = make()
    power_up(runner)
    m.printer.lines.extend(f"P{k}" for k in range(8))
    m.typewriter.extend(f"T{k}" for k in range(8))
    act(runner, type="advance_printer")  # a break after P7
    runner.pump(1)
    assert m.printer.lines == [f"P{k}" for k in range(3, 8)]
    assert m.typewriter == [f"T{k}" for k in range(3, 8)]
    paper = runner.state.typewriter.paper
    assert [line.text for line in paper] == [f"T{k}" for k in range(3, 8)]
    m.printer.lines.append("P8")
    m.typewriter.append("T8")
    runner.pump(1)
    runner.publish()
    snap = runner.state.snapshot()
    assert snap["printer"] == ["P4", "P5", "P6", "P7", "\f", "P8"]
    assert [line["text"] for line in snap["typewriter"]][-1] == "T8"
    assert len(paper) == 5


def test_punch_full_stops_the_machine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(runner_module, "TAPE_BACKLOG_LIMIT", 1000)
    runner, m, _ = make()
    power_up(runner)
    start_loop(runner, [PHX])
    run_to_stop(runner)
    full = len(m.punch.frames)
    assert full >= 1000  # what the last batch punched past the limit is kept
    assert full < 1000 + runner_module.LIMIT_HEADROOM
    assert m.halt is Halt.HTR
    runner.publish()
    snap = runner.state.snapshot()
    assert snap["note"] == "the punch is full: tear off the tape"
    assert snap["punch_frames"] == full
    # Feeding a full punch adds nothing.
    act(runner, type="feed_tape", held_ms=1000)
    runner.pump(1)
    assert len(m.punch.frames) == full
    # Tearing it off clears the note, and CONTINUE carries on punching.
    act(runner, type="tear_punch", to="discard")
    act(runner, type="continue_button")
    runner.pump(1)
    assert 0 < len(m.punch.frames) < 1000
    assert runner.state.note == ""
    assert halt_of(m) is Halt.RUNNING


def test_end_of_mag_tape_stops_the_machine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(runner_module, "MAG_TAPE_LIMIT", 10)
    runner, m, _ = make()
    power_up(runner)
    tape = MagTape(items=[Marker(k) for k in range(12)], position=12)
    m.mount_mag_tape(2, tape)  # as if a write had just run past the end
    start_loop(runner, [])
    runner.pump(1)
    assert halt_of(m) is Halt.HTR
    # What was written past the end is kept, not lost.
    assert tape.items == [Marker(k) for k in range(12)]
    assert tape.position == 12
    assert runner.state.note == "end of tape on unit 2"


def test_long_mag_tape_mounted_at_start_is_kept(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(runner_module, "MAG_TAPE_LIMIT", 10)
    clock = FakeClock()
    m = Machine()
    items = [Marker(k % 256) for k in range(15)]
    tape = MagTape(items=list(items))
    m.mount_mag_tape(1, tape)  # as --mag-tape does, before the runner
    runner = Runner(m, PanelState(), clock=clock, sleep=clock.sleep)
    runner.pump(3)  # power off: nothing trims it
    power_up(runner)
    start_loop(runner, [])
    runner.pump(5)
    assert tape.items == items
    assert halt_of(m) is Halt.RUNNING
    assert runner.state.note == ""
    tape.items.append(Marker(0))  # a write past its end stops the machine
    runner.pump(1)
    assert halt_of(m) is Halt.HTR
    assert len(tape.items) == 16
    assert runner.state.note == "end of tape on unit 1"


def test_output_past_the_headroom_is_dropped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(runner_module, "MAG_TAPE_LIMIT", 10)
    monkeypatch.setattr(runner_module, "TAPE_BACKLOG_LIMIT", 10)
    monkeypatch.setattr(runner_module, "LIMIT_HEADROOM", 3)
    runner, m, _ = make()
    power_up(runner)
    tape = MagTape(items=[Marker(k) for k in range(20)], position=20)
    m.mount_mag_tape(0, tape)
    m.punch.frames.extend([1] * 20)
    runner.pump(1)
    assert len(tape.items) == 13
    assert tape.position == 13
    assert len(m.punch.frames) == 13


def test_punch_full_noted_when_stepping_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(runner_module, "TAPE_BACKLOG_LIMIT", 10)
    runner, m, _ = make()
    power_up(runner)
    m.halt = Halt.FIELD_STOP  # stopped at a field, as when stepping
    m.punch.frames.extend([1] * 12)  # the field just punched past the limit
    runner.pump(1)
    assert runner.state.note == "the punch is full: tear off the tape"
    assert halt_of(m) is Halt.FIELD_STOP
    assert len(m.punch.frames) == 12
    runner.state.note = ""
    runner.pump(2)  # no more punched: no new note
    assert runner.state.note == ""


def test_tear_into_a_full_reader_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(runner_module, "TAPE_BACKLOG_LIMIT", 10)
    runner, m, _ = make()
    power_up(runner)
    runner.place_tape([1] * 8)
    act(runner, type="feed_tape", held_ms=50)  # 3 frames: 11 in all
    act(runner, type="tear_punch", to="reader")
    runner.pump(1)
    assert m.punch.frames == [FLEX_FEED] * 3
    assert m.reader.frames[m.reader.pos :] == [1] * 8
    assert (
        runner.state.note == "the reader is full: the tape stays on the punch"
    )
    assert runner.tape_backlog() == 8


def test_punched_is_built_when_asked() -> None:
    runner, m, _ = make()
    m.punch.punch(0o17)
    assert runner.punched() == bytes([0o17])  # no publish needed
    assert TAPE_BACKLOG_LIMIT == 1_300_000


def test_emulator_failure_is_shown_and_recovered(
    capsys: pytest.CaptureFixture[str],
) -> None:
    m = Machine()
    state = PanelState()
    state.power = True
    runner = Runner(m, state)
    m.load_words(0o10, [from_octal(LOOP)])
    m.start(0o10)

    def broken() -> None:
        raise ZeroDivisionError("boom")

    m.step = broken  # type: ignore[method-assign]
    runner.start()
    try:
        deadline = time.monotonic() + 5
        while (
            state.snapshot().get("note")
            != "the emulator failed: ZeroDivisionError"
        ):
            assert time.monotonic() < deadline, state.snapshot().get("note")
            time.sleep(0.01)
        assert runner.is_alive()
        assert halt_of(m) is Halt.HANG
        runner.submit(Reset())
        while state.snapshot().get("note"):
            assert time.monotonic() < deadline
            time.sleep(0.01)
        assert halt_of(m) is Halt.HTR
    finally:
        runner.stop()
        runner.join(5)
    assert "ZeroDivisionError: boom" in capsys.readouterr().err


def test_field_switch_up_then_neutral_primes() -> None:
    runner, m, _ = make()
    power_up(runner)
    assert lamps(runner)["primed"] == [1.0, 0.0, 0.0, 0.0, 0.0]
    act(runner, type="field_switch", field="SETS", pos="up")
    act(runner, type="field_switch", field="SETS", pos="neutral")
    runner.pump(1)
    assert m.primed is Field.SETS
    assert lamps(runner)["primed"] == [0.0, 0.0, 1.0, 0.0, 0.0]
    # Down to neutral does not prime.
    act(runner, type="field_switch", field="OPN", pos="neutral")
    runner.pump(1)
    assert m.primed is Field.SETS


def test_field_switch_primes_only_with_power_on() -> None:
    runner, m, _ = make()
    act(runner, type="field_switch", field="AUX", pos="up")
    act(runner, type="field_switch", field="AUX", pos="neutral")
    runner.pump(1)
    assert m.primed is Field.FETCH


def test_field_button_needs_its_switch_neutral() -> None:
    runner, m, _ = make()
    power_up(runner)
    m.load_words(0o10, [from_octal(HALT)])
    m.b[0] = 0o10
    act(runner, type="field_switch", field="FETCH", pos="up")
    act(runner, type="field_button", field="FETCH")
    runner.pump(1)
    assert m.primed is Field.FETCH
    assert m.cc == 0o10
    # Nor with it down (RESET has stopped the machine at FETCH).
    act(runner, type="field_switch", field="FETCH", pos="down")
    act(runner, type="reset")
    act(runner, type="field_button", field="FETCH")
    runner.pump(1)
    assert m.primed is Field.FETCH
    assert m.cc == 0o10


def test_field_button_carries_on_through_fields_down() -> None:
    # Only AUX neutral: each press of AUX runs one order and stops at AUX.
    runner, m, _ = make()
    power_up(runner)
    m.load_words(0o10, [from_octal(LOOP)])
    act(runner, type="field_switch", field="AUX", pos="neutral")
    start_at(runner, 0o10)
    run_to_stop(runner)
    assert (m.halt, m.primed) == (Halt.FIELD_STOP, Field.AUX)
    steps = m.steps
    act(runner, type="field_button", field="AUX")
    run_to_stop(runner)
    assert (halt_of(m), m.primed) == (Halt.FIELD_STOP, Field.AUX)
    assert m.steps == steps + 1
    assert m.cc == 0o10


def test_field_button_carries_on_after_reset() -> None:
    # RESET primes FETCH; with FETCH neutral its button starts the order,
    # which runs on to the next field whose switch is not down.
    runner, m, _ = make()
    power_up(runner)
    m.load_words(0o10, [from_octal(LOOP)])
    m.b[0] = 0o10
    act(runner, type="field_switch", field="OPN", pos="neutral")
    act(runner, type="field_switch", field="FETCH", pos="neutral")
    act(runner, type="reset")
    act(runner, type="field_button", field="FETCH")
    run_to_stop(runner)
    assert (halt_of(m), m.primed) == (Halt.FIELD_STOP, Field.OPN)


def test_field_button_inert_with_continue_light() -> None:
    runner, m, _ = make()
    power_up(runner)
    m.load_words(0o10, [from_octal("01 00000 00 4000 00020")])
    act(runner, type="field_switch", field="AUX", pos="neutral")
    start_at(runner, 0o10)
    run_to_stop(runner)
    assert m.continue_light
    assert m.primed is Field.AUX
    act(runner, type="field_button", field="AUX")
    runner.pump(2)
    assert m.continue_light
    assert halt_of(m) is Halt.HTR


def _at_aux(runner: Runner, m: Machine) -> None:
    # Only AUX neutral: each press runs one order.
    power_up(runner)
    m.load_words(0o10, [from_octal(LOOP)])
    act(runner, type="field_switch", field="AUX", pos="neutral")
    start_at(runner, 0o10)
    run_to_stop(runner)
    assert (m.halt, m.primed) == (Halt.FIELD_STOP, Field.AUX)


def test_crank_turns_whole_orders() -> None:
    runner, m, _ = make()
    _at_aux(runner, m)
    steps = m.steps
    act(runner, type="crank", notches=7)
    runner.pump(500)
    assert m.steps == steps + 7
    assert (halt_of(m), m.primed) == (Halt.FIELD_STOP, Field.AUX)
    assert runner._crank_owed == 0


def test_crank_steps_fields_with_every_switch_neutral() -> None:
    runner, m, _ = make()
    power_up(runner)
    m.load_words(0o10, [from_octal(LOOP)])
    m.b[0] = 0o10
    for f in Field:
        act(runner, type="field_switch", field=f.name, pos="neutral")
    act(runner, type="reset")
    runner.pump(1)
    assert m.primed is Field.FETCH
    act(runner, type="crank", notches=3)
    runner.pump(50)
    # FETCH -> SETU -> SETS -> OPN
    assert (halt_of(m), m.primed) == (Halt.FIELD_STOP, Field.OPN)


def test_crank_waits_for_each_stop() -> None:
    runner, m, _ = make()
    _at_aux(runner, m)
    steps = m.steps
    act(runner, type="crank", notches=30)
    act(runner, type="crank", notches=30)
    runner.pump(2000)
    assert m.steps == steps + 60
    assert runner._crank_owed == 0


def test_crank_keeps_notches_that_arrive_while_running_on() -> None:
    # A page sends notches over time: one arriving while a crank press
    # carries on through the fields switched down must not be lost.
    runner, m, _ = make()
    _at_aux(runner, m)
    steps = m.steps
    act(runner, type="crank", notches=2)
    runner.pump(1)
    assert halt_of(m) is Halt.RUNNING
    assert runner._crank_owed == 1
    act(runner, type="crank", notches=3)
    runner.pump(1)
    assert runner._crank_owed == 4
    runner.pump(2000)
    assert m.steps == steps + 5
    assert (halt_of(m), m.primed) == (Halt.FIELD_STOP, Field.AUX)
    assert runner._crank_owed == 0


def test_crank_owed_is_capped() -> None:
    runner, m, _ = make()
    _at_aux(runner, m)
    steps = m.steps
    for _ in range(3):
        act(runner, type="crank", notches=60)
    runner.pump(5000)
    assert m.steps == steps + 60


def test_crank_stops_at_htr() -> None:
    runner, m, _ = make()
    power_up(runner)
    m.load_words(
        0o10, [from_octal("01 01000 00 4000 00011"), from_octal(HALT)]
    )
    act(runner, type="field_switch", field="AUX", pos="neutral")
    start_at(runner, 0o10)
    run_to_stop(runner)
    assert (m.halt, m.primed) == (Halt.FIELD_STOP, Field.AUX)
    act(runner, type="crank", notches=10)
    runner.pump(500)
    assert halt_of(m) is Halt.HTR
    assert runner._crank_owed == 0
    steps = m.steps
    runner.pump(100)
    assert (halt_of(m), m.steps, runner._crank_owed) == (Halt.HTR, steps, 0)


def test_crank_inert_while_running() -> None:
    runner, m, _ = make()
    power_up(runner)
    m.load_words(0o10, [from_octal(LOOP)])
    start_at(runner, 0o10)
    runner.pump(2)
    assert halt_of(m) is Halt.RUNNING
    act(runner, type="crank", notches=5)
    runner.pump(1)
    assert runner._crank_owed == 0


def test_crank_inert_with_power_off() -> None:
    runner, _, _ = make()
    act(runner, type="crank", notches=5)
    runner.pump(2)
    assert runner._crank_owed == 0
    assert not runner.state.power


def test_crank_inert_when_primed_switch_up() -> None:
    runner, m, _ = make()
    _at_aux(runner, m)
    act(runner, type="field_switch", field="AUX", pos="up")
    runner.pump(1)
    steps = m.steps
    act(runner, type="crank", notches=3)
    runner.pump(50)
    assert m.steps == steps
    assert runner._crank_owed == 0


def test_crank_drops_notches_when_every_switch_goes_down_mid_press() -> None:
    # A press running on with every field switch down never reaches a stop,
    # so notches owed (or sent meanwhile) must not wait for the next one.
    runner, m, _ = make()
    _at_aux(runner, m)
    act(runner, type="crank", notches=5)
    runner.pump(1)
    assert halt_of(m) is Halt.RUNNING
    act(runner, type="field_switch", field="AUX", pos="down")
    runner.pump(200)
    assert runner._crank_owed == 0
    assert not runner._cranking
    act(runner, type="crank", notches=60)
    runner.pump(5)
    assert runner._crank_owed == 0
    act(runner, type="field_switch", field="AUX", pos="neutral")
    runner.pump(50)
    assert halt_of(m) is Halt.FIELD_STOP
    steps = m.steps
    runner.pump(3000)
    assert m.steps == steps
    assert runner._crank_owed == 0


def _all_neutral(runner: Runner) -> None:
    for f in Field:
        act(runner, type="field_switch", field=f.name, pos="neutral")


def test_crank_cleared_by_reset() -> None:
    # With every switch neutral the machine would step FETCH after RESET,
    # so only the explicit clear stops the owed notches doing so.
    runner, m, _ = make()
    _at_aux(runner, m)
    act(runner, type="crank", notches=30)
    _all_neutral(runner)
    act(runner, type="reset")
    steps = m.steps
    runner.pump(500)
    assert runner._crank_owed == 0
    assert m.steps == steps
    assert halt_of(m) is Halt.HTR


def test_crank_cleared_by_power_off() -> None:
    # Not isolable: power off makes the crank inert and _settle_crank drops
    # the notches anyway. Check they do not come back with the power.
    runner, m, _ = make()
    _at_aux(runner, m)
    act(runner, type="crank", notches=30)
    runner.pump(2)
    _all_neutral(runner)
    act(runner, type="power")
    runner.pump(2)
    assert runner._crank_owed == 0
    assert not runner.state.power
    act(runner, type="power")
    runner.pump(500)
    assert runner._crank_owed == 0
    assert not runner._cranking


def test_state_encodes_each_change_once() -> None:
    state = PanelState()
    state.publish({"a": [1.0]})
    v1, data = state.wait_for_encoded(0, 0)
    assert json.loads(data) == {"a": [1.0]}
    assert state.wait_for_encoded(0, 0)[1] is data  # shared, not redone
    state.publish({"a": [1.0]})  # equal: no new version
    assert state.wait_for_encoded(v1, 0) == (v1, data)
    state.publish({"a": [0.5]})
    v2, new = state.wait_for_encoded(v1, 0)
    assert (v2, json.loads(new)) == (v1 + 1, {"a": [0.5]})

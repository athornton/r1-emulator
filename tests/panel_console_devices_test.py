"""The panel's display scope, typewriter keys and blue light (console
devices, planner's calls 123, 127, 130 and 131).
"""

from __future__ import annotations

import importlib.resources
import json
from collections.abc import Iterator
from typing import Any

import pytest

from r1_emulator.cpu import Halt, Machine
from r1_emulator.era import Era
from r1_emulator.panel import runner as runner_module
from r1_emulator.panel.runner import SCOPE_GLOW_SECONDS, SCOPE_GRID, Runner
from r1_emulator.panel.state import (
    EraseScope,
    PanelState,
    TypeKey,
    parse_action,
)
from r1_emulator.scope import FULL_SCALE
from r1_emulator.spirel import Spirel1968
from r1_emulator.word import MAG_MASK

from .panel_runner_test import FakeClock, act, power_up, run_to_stop
from .panel_server_test import ALICE, BOB, Clock, Site, read_event, start

HALF = SCOPE_GRID // 2
RIGHT = MAG_MASK  # +ONE: the right or top edge


def make(
    m: Machine | None = None, clock: FakeClock | None = None
) -> tuple[Runner, Machine]:
    clock = FakeClock() if clock is None else clock
    m = Machine() if m is None else m
    return Runner(m, PanelState(), clock=clock, sleep=clock.sleep), m


# ------------------------------------------------------------- actions


@pytest.mark.parametrize("key", ["A", "7", ",", "\n", "\b", "?", ";", "→"])
def test_type_key_accepts(key: str) -> None:
    assert parse_action({"type": "type_key", "key": key}) == TypeKey(key)


@pytest.mark.parametrize(
    ("key", "message"),
    [("", "no key"), ("AB", "no key"), ("%", "no key"), (5, "string")],
)
def test_type_key_rejects(key: Any, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_action({"type": "type_key", "key": key})


def test_erase_scope_parses() -> None:
    assert parse_action({"type": "erase_scope"}) == EraseScope()


# --------------------------------------------------------------- runner


def test_a_typed_line_resumes_sample() -> None:
    s = Spirel1968()
    runner, m = make(s.machine)
    power_up(runner)
    assert m.typewriter_waits  # the panel waits for keys
    assert s.call(0o171) is Halt.TYPEWRITER_WAIT
    runner.pump(1)
    runner.publish()
    assert runner.state.snapshot()["lamps"]["blue_light"] == [1.0]
    for key in "42\n":
        act(runner, type="type_key", key=key)
    run_to_stop(runner)
    assert m.halt is Halt.HTR
    assert not m.blue_light
    last = runner.state.typewriter.paper[-1]
    assert (last.text, last.red) == ("42", True)
    runner.publish()
    assert runner.state.snapshot()["lamps"]["blue_light"] == [0.0]


def test_typed_lines_go_between_program_output() -> None:
    runner, m = make()
    m.typewriter.append("BEFORE")
    m.typed.append((1, "TYPED"))
    m.typewriter.append("AFTER")
    m.typed.append((2, "LAST"))
    runner.pump(1)
    paper = [(line.text, line.red) for line in runner.state.typewriter.paper]
    assert paper == [
        ("BEFORE", False),
        ("TYPED", True),
        ("AFTER", False),
        ("LAST", True),
    ]
    assert m.typed == []


def test_new_dots_reach_the_snapshot_and_erase_clears() -> None:
    runner, m = make()
    power_up(runner)
    m.scope.plot(0, 0)
    m.scope.plot(RIGHT, RIGHT)
    runner.pump(1)
    generation, start, dots, stamps = runner.scope_dots(-1, 0)
    assert (start, dots, stamps) == (0, [HALF, HALF, SCOPE_GRID, 0], None)
    runner.publish()
    snapshot = runner.state.snapshot()
    assert snapshot["scope"] == {
        "tube": "611",
        "generation": generation,
        "dots": 2,
        "erasures": 0,
        "now": None,
    }
    m.scope.plot(0, RIGHT)
    runner.pump(1)
    assert runner.scope_dots(generation, 2) == (
        generation,
        2,
        [HALF, 0],
        None,
    )
    act(runner, type="erase_scope")
    runner.pump(1)
    assert m.scope.screen == []
    again, start, dots, _ = runner.scope_dots(generation, 3)
    assert again != generation
    assert (start, dots) == (0, [])
    assert m.scope.film == []  # the panel takes no pictures


def test_a_full_screen_loses_its_oldest_dots(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(runner_module, "SCOPE_POINT_LIMIT", 2)
    runner, m = make()
    generation, _, _, _ = runner.scope_dots(-1, 0)
    for k in range(3):
        m.scope.plot(k * (FULL_SCALE // 4), 0)
    runner.pump(1)
    trimmed, start, dots, _ = runner.scope_dots(generation, 0)
    assert trimmed != generation
    assert len(m.scope.screen) == len(m.scope.steps) == 2
    assert (start, len(dots)) == (0, 4)


def test_no_scope_before_1963() -> None:
    runner, _ = make(Machine(era=Era.Y1962))
    assert runner.state.snapshot()["scope"] is None


def test_the_lab_scope_glows_and_fades() -> None:
    # 1963 and 1966: the lab scope, whose P11 glow fades on the fade
    # clock, machine time while running and wall time while stopped
    # (planner's calls 147, 149-150).
    clock = FakeClock()
    runner, m = make(Machine(era=Era.Y1966), clock=clock)
    power_up(runner)
    m.steps = 1000
    m.scope.plot(0, 0)
    runner.pump(1)
    generation, start, dots, stamps = runner.scope_dots(-1, 0)
    order = runner.timing.order_seconds
    assert (start, dots) == (0, [HALF, HALF])
    assert stamps is not None
    assert stamps[0] == pytest.approx(1000 * order + runner._fade_stopped)
    assert m.scope.screen == []  # only a feed on the lab scope
    runner.publish()
    scope = runner.state.snapshot()["scope"]
    assert scope["tube"] == "lab"
    assert scope["now"] == pytest.approx(stamps[0], abs=1e-6)
    m.scope.erase()  # an erase does not put out the glow
    runner.pump(1)
    assert runner.scope_dots(generation, 1)[2] == []
    clock.now += SCOPE_GLOW_SECONDS + 0.01  # stopped: wall time fades it
    runner.pump(1)
    dark, start, dots, stamps = runner.scope_dots(generation, 1)
    assert dark != generation
    assert (start, dots, stamps) == (0, [], [])
    runner.publish()
    assert runner.state.snapshot()["scope"]["now"] is None


def test_running_orders_fade_the_lab_scope_in_machine_time() -> None:
    runner, m = make(Machine(era=Era.Y1963))
    power_up(runner)
    m.scope.plot(0, 0)
    runner.pump(1)
    order = runner.timing.order_seconds
    m.halt = Halt.RUNNING  # orders run: no wall time is added
    m.steps += int(SCOPE_GLOW_SECONDS / order) + 1
    runner._tick_fade()
    runner._follow_scope()
    assert runner.scope_dots(-1, 0)[2] == []


def test_only_the_storage_scope_from_1968() -> None:
    assert not Machine(era=Era.Y1966).rules.storage_scope
    assert Machine(era=Era.Y1968).rules.storage_scope
    assert Machine().rules.storage_scope


# --------------------------------------------------------------- server


@pytest.fixture
def site() -> Iterator[Site]:
    yield from start(Clock())


def test_scope_dots_served(site: Site) -> None:
    site.runner.machine.scope.plot(0, 0)
    site.runner.pump(1)
    status, body, resp = site.request("GET", "/scope?generation=-1&from=0")
    assert status == 200
    assert resp.getheader("Content-Type") == "application/json"
    got = json.loads(body)
    assert got["from"] == 0
    assert got["dots"] == [HALF, HALF]
    assert "stamps" not in got  # the 611 stores; nothing fades
    query = f"/scope?generation={got['generation']}&from=1"
    assert json.loads(site.request("GET", query)[1])["dots"] == []
    assert site.request("GET", "/scope?from=x")[0] == 400


def test_typewriter_and_scope_actions(site: Site) -> None:
    c1, r1 = site.events(ALICE)
    event = read_event(r1)
    assert event["blue_light"] is False
    assert isinstance(event["scope"], dict)
    c2, r2 = site.events(BOB)
    read_event(r2)
    for action in (
        {"type": "type_key", "key": "A"},
        {"type": "erase_scope"},
    ):
        assert site.action(ALICE, action) == 204
        assert site.action(BOB, action) == 403
    assert site.action(ALICE, {"type": "type_key", "key": "%"}) == 400
    c1.close()
    c2.close()


# ----------------------------------------------------------------- page


def test_page_has_the_scope_face_and_erase_button() -> None:
    static = importlib.resources.files("r1_emulator.panel") / "static"
    page = (static / "index.html").read_text()
    assert 'id="scope-face"' in page
    assert 'data-press="erase_scope"' in page
    assert 'data-lamps="blue_light"' in page
    assert 'data-tab="scope"' in page

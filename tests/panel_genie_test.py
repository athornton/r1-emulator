"""1967 GENIE programs on the panel (console devices, planner's call 133)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from r1_emulator import cli
from r1_emulator.cli import main
from r1_emulator.cpu import Halt
from r1_emulator.era import Era
from r1_emulator.genie.reconstruction import note
from r1_emulator.genie.run import prepare_1967, run_1967

from .panel_runner_test import act, halt_of, run_to_stop
from .support.genie import compile67

if TYPE_CHECKING:
    from pathlib import Path

    from r1_emulator.cpu import Machine
    from r1_emulator.panel.runner import Runner


def source(*body: str) -> str:
    """Return a 1967 definition set with program TP(Z) holding BODY."""
    return "\n".join(
        [
            "    DEFINE",
            "    INTEGER K",
            "TP(Z).=SEQ",
            *body,
            "END",
            "    DEFINE",
            "LEAVE",
            "",
        ]
    )


ASK = source(
    "    K=7",
    "    DISPLAY K",
    "    ACCEPT X,K",
    "    DISPLAY X,K",
    "    PRINT X,K",
)


def write(tmp_path: Path, text: str = ASK) -> Path:
    path = tmp_path / "ask.genie"
    path.write_text(text)
    return path


def built(*args: object, **kwargs: object) -> Runner:
    """`cli.build_panel` with the server closed at once."""
    runner, server = cli.build_panel(*args, **kwargs)  # type: ignore[arg-type]
    server.server_close()
    return runner


def at_reader(m: Machine) -> bool:
    return m.halt is Halt.HTR and m.b[0] == 0o21


def test_genie_source_is_compiled_and_waits_at_spirels_reader(
    tmp_path: Path,
) -> None:
    path = write(tmp_path)
    runner = built(str(path))
    m = runner.machine
    assert runner.state.power  # on: switching on would clear SPIREL's B6
    assert at_reader(m)
    assert path.with_suffix(".ap1").exists()
    assert path.with_suffix(".oct").exists()
    runner.pump(1)
    expected = prepare_1967(compile67(ASK).programs)
    assert m.reader.frames == expected.frames
    assert m.reader.frames[: len(expected.tape)] == expected.tape
    assert m.reader.pos == 0


def test_display_then_accept_from_the_panels_keys(tmp_path: Path) -> None:
    runner = built(str(write(tmp_path)))
    m = runner.machine
    act(runner, type="continue_button")
    run_to_stop(runner)
    assert m.halt is Halt.TYPEWRITER_WAIT
    assert m.blue_light
    first, start, dots, _ = runner.scope_dots(0, 0)
    assert dots  # DISPLAY K drew on the scope
    assert runner.state.note == ""  # waiting is not an end
    for key in "46.9, -3\n":
        act(runner, type="type_key", key=key)
    run_to_stop(runner)
    assert halt_of(m) is Halt.HTR
    assert not m.halt_detail
    alone = run_1967(compile67(ASK).programs, keys="46.9, -3\n")
    assert alone.halt is Halt.HTR
    assert m.printer.lines == alone.printer  # as r1 genie --run prints
    assert m.printer.lines[-1].startswith("X     +4.69")
    assert [line.text for line in runner.state.typewriter.paper] == [
        "46.9, -3"
    ]
    generation, _, again, _ = runner.scope_dots(first, start)
    assert generation != first  # the second DISPLAY erased the screen
    assert again
    assert runner.state.note.startswith("r1 genie: this run used")
    assert "display-layout" in runner.state.note


def test_typewriter_file_types_ahead(tmp_path: Path) -> None:
    typed = tmp_path / "typed.txt"
    typed.write_text("1.5, 2\n")
    runner = built(str(write(tmp_path)), typewriter=str(typed))
    act(runner, type="continue_button")
    run_to_stop(runner)
    m = runner.machine
    assert m.halt is Halt.HTR
    assert not m.halt_detail
    assert m.printer.lines[-1].startswith("X     +1.5")


def test_the_note_joins_an_emulator_stop(tmp_path: Path) -> None:
    runner = built(str(write(tmp_path, source("    ACCEPT X"))))
    act(runner, type="continue_button")
    run_to_stop(runner)
    for key in "Q\n":
        act(runner, type="type_key", key=key)
    run_to_stop(runner)
    first, second = runner.state.note.split("\n")
    assert "GENIE: ACCEPT X: cannot read" in first
    assert second.startswith("r1 genie: this run used")


def test_a_listing_has_no_stop_note() -> None:
    assert built(None).stop_note is None


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"era": Era.Y1963}, "1964 GENIE has no ACCEPT or DISPLAY"),
        ({"era": Era.Y1961}, "1961"),
        ({"entry": "NOPE"}, "no program named NOPE"),
    ],
)
def test_genie_set_up_errors(
    tmp_path: Path, kwargs: dict[str, object], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        built(str(write(tmp_path)), **kwargs)


def test_panel_exits_with_the_note(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    runners: list[Runner] = []
    real = cli.build_panel

    def spy(*a: object, **k: object) -> object:
        made = real(*a, **k)  # type: ignore[arg-type]
        runners.append(made[0])
        made[0].stop_note = lambda: note({"display-layout"})
        return made

    monkeypatch.setattr(cli, "build_panel", spy)

    class Stop:
        def wait(self) -> None:
            raise KeyboardInterrupt

    status = cli.panel(
        [str(write(tmp_path))],
        open_browser=False,
        stop=Stop(),  # type: ignore[arg-type]
    )
    assert status == 0
    assert runners
    err = capsys.readouterr().err
    assert err.splitlines()[-1] == note({"display-layout"})


def test_r1_panel_refuses_1963(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = ["panel", str(write(tmp_path)), "--era", "1963", "--no-browser"]
    assert main(argv) == 1
    assert "1964 GENIE has no ACCEPT or DISPLAY" in capsys.readouterr().err


@pytest.mark.parametrize(
    "extra",
    [
        ["x.oct"],  # mixed kinds
        ["--entry", "TP"],  # GENIE options for a listing
        ["--typewriter", "t.txt"],
    ],
)
def test_r1_panel_usage_errors(extra: list[str]) -> None:
    argv = ["panel", "a.oct", *extra, "--no-browser"]
    if extra == ["x.oct"]:
        argv = ["panel", "a.genie", "x.oct", "--no-browser"]
    with pytest.raises(SystemExit) as exc:
        main(argv)
    assert exc.value.code == 2

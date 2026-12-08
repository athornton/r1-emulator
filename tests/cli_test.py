"""The ``r1`` command line."""

import threading
from pathlib import Path
from typing import Any

import pytest

from r1_emulator import cli
from r1_emulator.cli import TapeMount, main
from r1_emulator.cpu import Halt

PROGRAMS = Path(__file__).parent.parent / "programs"


@pytest.mark.parametrize(("era", "counted"), [(None, "X"), ("1961", "P2")])
def test_run_era(
    era: str | None, counted: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Program 38 counts the register at 77775: X now, P2 in 1961."""
    argv = ["run", str(PROGRAMS / "a-gating-1961-38.oct")]
    if era:
        argv += ["--era", era]
    assert main(argv) == 0
    out = capsys.readouterr().out
    assert out.startswith("halted: halt and transfer")
    assert f"{counted}=77777" in out


@pytest.mark.parametrize("era", ["early", "1964"])
def test_run_era_must_be_an_era(era: str) -> None:
    with pytest.raises(SystemExit):
        main(["run", "x.oct", "--era", era])


WRITE_TAPE = """\
00010  00 64220 00 4000 00201  ; WM2: write marker 201 on unit 2
00011  00 64200 00 4000 00002  ; WD2 @2: write words 0-1 (TT = 0)
00012  01 00000 00 4000 00000  ; HTR
"""

SEARCH_TAPE = """\
00010  00 66200 00 4000 00201  ; SM2: search forward for marker 201
00011  00 64220 00 4000 00202  ; WM2: write marker 202 after it
00012  01 00000 00 4000 00000  ; HTR
"""


def _run(tmp_path: Path, program: str, *options: str) -> None:
    listing = tmp_path / "prog.oct"
    listing.write_text(program)
    assert main(["run", str(listing), "--start", "10", *options]) == 0


def test_mag_tape_written_back_and_reloaded(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tape = tmp_path / "t.r1tape"
    _run(tmp_path, WRITE_TAPE, "--mag-tape", f"2={tape}")
    assert "halted: halt and transfer" in capsys.readouterr().out
    assert tape.read_text().splitlines()[1:] == [
        "M 201",
        "W 00 00000 00 0000 00000 0 *2",
    ]

    _run(tmp_path, SEARCH_TAPE, "--mag-tape", f"2={tape}")
    assert "halted: halt and transfer" in capsys.readouterr().out
    assert tape.read_text().splitlines()[1:] == [
        "M 201",
        "M 202",
        "W 00 00000 00 0000 00000 0",
    ]


def test_mag_tape_read_only_is_not_write(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tape = tmp_path / "t.r1tape"
    tape.write_text("M 201\n")
    _run(tmp_path, SEARCH_TAPE, "--mag-tape", f"2={tape}:ro")
    out = capsys.readouterr().out
    assert "NOT WRITE" in out
    assert tape.read_text() == "M 201\n"


def test_mag_tape_missing_file_is_blank(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tape = tmp_path / "new.r1tape"
    _run(tmp_path, SEARCH_TAPE, "--mag-tape", f"2={tape}")
    assert "marker 201" in capsys.readouterr().out
    assert tape.exists()


@pytest.mark.parametrize(
    "spec", ["2", "4=t.r1tape", "x=t.r1tape", "2=", "2=:ro"]
)
def test_mag_tape_bad_spec(spec: str) -> None:
    with pytest.raises(SystemExit):
        main(["run", "x.oct", "--mag-tape", spec])


def test_mag_tape_unit_mounted_twice() -> None:
    with pytest.raises(SystemExit):
        main(["run", "x.oct", "--mag-tape", "1=a", "--mag-tape", "1=b"])


@pytest.mark.parametrize(
    ("spec", "listen"),
    [
        (":8080", ("127.0.0.1", 8080)),
        ("0.0.0.0:80", ("0.0.0.0", 80)),  # noqa: S104
        ("[::1]:0", ("::1", 0)),
    ],
)
def test_panel_parses_listen(
    spec: str, listen: tuple[str, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, object] = {}

    def fake(*_: Any, **k: Any) -> int:
        seen.update(k)
        return 0

    monkeypatch.setattr(cli, "panel", fake)
    assert main(["panel", "--listen", spec]) == 0
    assert seen["listen"] == listen


@pytest.mark.parametrize("spec", ["8080", "host", "h:x", "h:70000", ":-1", ""])
def test_panel_bad_listen(spec: str) -> None:
    with pytest.raises(SystemExit):
        main(["panel", "--listen", spec])


@pytest.mark.parametrize("flag", ["--tls-cert", "--tls-key"])
def test_panel_tls_needs_both(flag: str) -> None:
    with pytest.raises(SystemExit):
        main(["panel", flag, "x.pem"])


def test_panel_access_key_in_url(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(
        "r1_emulator.cli.webbrowser.open", lambda *_: pytest.fail("opened")
    )
    seen: list[str | None] = []
    real = cli.panel

    def stopped(*a: Any, **k: Any) -> int:
        seen.append(k["access_key"])
        stop = threading.Event()
        stop.set()
        return real(*a, **k, stop=stop)

    monkeypatch.setattr(cli, "panel", stopped)
    assert main(["panel", "--no-browser", "--access-key"]) == 0
    key = seen[0]
    assert key
    assert f"/?key={key}" in capsys.readouterr().out


def test_panel_saves_mag_tape_on_exit(tmp_path: Path) -> None:
    tape = tmp_path / "t.r1tape"
    ro = tmp_path / "ro.r1tape"
    stop = threading.Event()
    stop.set()
    status = cli.panel(
        None,
        mag_tapes=[TapeMount(2, tape, False), TapeMount(3, ro, True)],
        open_browser=False,
        stop=stop,
    )
    assert status == 0
    assert tape.exists()
    assert not ro.exists()


def test_panel_file_placed_not_loaded() -> None:
    runner, server = cli.build_panel(str(PROGRAMS / "tree.oct"))
    try:
        runner.pump()
        assert len(runner.machine.reader.frames) > 0
        assert runner.machine.reader.pos == 0
        assert not runner.state.power
        assert runner.machine.halt is not Halt.RUNNING
    finally:
        server.server_close()


def test_panel_port_in_use_is_an_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    _runner, server = cli.build_panel(None)
    try:
        port = server.server_address[1]
        stop = threading.Event()
        stop.set()
        assert (
            cli.panel(
                None,
                listen=("127.0.0.1", port),
                open_browser=False,
                stop=stop,
            )
            == 1
        )
        assert "r1 panel" in capsys.readouterr().err
    finally:
        server.server_close()

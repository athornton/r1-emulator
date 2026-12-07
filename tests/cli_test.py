"""The ``r1`` command line."""

from pathlib import Path

import pytest

from r1_emulator.cli import main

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

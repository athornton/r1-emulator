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

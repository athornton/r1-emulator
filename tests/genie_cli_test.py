"""``r1 genie``: compile 1964 and 1967 GENIE files, and run them."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest

from r1_emulator import cli
from r1_emulator.asm import AssemblyError, assemble
from r1_emulator.cli import main
from r1_emulator.era import Era
from r1_emulator.genie.compiler import split_ap1
from r1_emulator.genie.dialect import ERA_REFUSED
from r1_emulator.genie.objfile import loads
from r1_emulator.genie.reconstruction import note
from r1_emulator.genie.run import run

from .genie_programs_test import subr_printout
from .support.genie import assert_printout, run_pfit

PROGRAMS = Path(__file__).resolve().parents[1] / "programs" / "genie"
POLY_LINES = [
    "DATA Q",
    "P     +2.500000000000e+00",
    "DATA Q",
    "P     +1.500000000000e+01",
    "DATA Q",
    "P     +1.875000000000e+00",
    "DATA Q",
    "P     +1.875000000000e+00",
]


def copy(tmp_path: Path, *names: str) -> list[Path]:
    """Copy programs/genie files to TMP_PATH, so outputs land there."""
    return [Path(shutil.copy(PROGRAMS / name, tmp_path)) for name in names]


def test_genie_writes_ap1_and_oct(tmp_path: Path) -> None:
    (poly,) = copy(tmp_path, "1964-poly.genie")
    assert main(["genie", str(poly), "--era", "1963"]) == 0
    ap1 = poly.with_suffix(".ap1")
    oct_ = poly.with_suffix(".oct")
    assert ap1.exists()
    assert oct_.exists()
    (prog,) = loads(oct_.read_text())
    assert prog.name == "POLY"
    (source,) = split_ap1(ap1.read_text())
    assert tuple(assemble(source).block()) == prog.words


def test_genie_run_prints_the_printer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    poly, driver, data = copy(
        tmp_path, "1964-poly.genie", "1964-poly-driver.genie", "1964-poly.data"
    )
    argv = ["genie", str(poly), str(driver), "--era", "1963", "--run"]
    assert main([*argv, "--data", str(data)]) == 0
    assert capsys.readouterr().out.splitlines() == POLY_LINES


def test_genie_era_refusals(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (poly,) = copy(tmp_path, "1964-poly.genie")
    assert main(["genie", str(poly), "--era", "1961"]) == 1
    assert capsys.readouterr().err.strip() == ERA_REFUSED.format(year=1961)
    assert not poly.with_suffix(".oct").exists()


SCALARS_LINES = [
    "DATA A",
    "DATA K",
    (
        "A     +2.000000000000e+00  SQ    +1.414213562373e+00  "
        "EX    +2.718281828459e+00  FX    -3"
    ),
    (
        "KINV  +0                   ONE   +1                   "
        "MONE  -1                   P     +8.000000000000e+00"
    ),
]

SUM_1967 = """    DEFINE
SUM(A,B,C).=SEQ
    C = A + B
END
    DEFINE
LEAVE
"""


def test_genie_1967_compiles(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = tmp_path / "sum.genie"
    src.write_text(SUM_1967)
    for era in ([], ["--era", "1966"], ["--era", "1968"]):
        assert main(["genie", str(src), *era]) == 0
        (prog,) = loads(src.with_suffix(".oct").read_text())
        assert prog.name == "SUM"
        (source,) = split_ap1(src.with_suffix(".ap1").read_text())
        assert tuple(assemble(source).block()) == prog.words
        src.with_suffix(".oct").unlink()
    assert capsys.readouterr().err == ""


def test_genie_1967_runs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # No --era and --era 1968 compile 1967 GENIE and run it under the
    # 1968 SPIREL on the 24K machine.
    driver, data = copy(
        tmp_path, "1967-scalars-driver.genie", "1967-scalars.data"
    )
    for era in ([], ["--era", "1968"]):
        argv = ["genie", str(driver), *era, "--run", "--data", str(data)]
        assert main(argv) == 0
        out = capsys.readouterr()
        # The run's note on reconstructions is all (planner's call 114).
        used = [
            "data-reader",
            "fix-1967-range",
            "print-layout-1967",
            "run-tape-reader",
            "stex-1968",
        ]
        assert out.err.splitlines() == [note(used)]
        assert_printout(out.out.splitlines(), SCALARS_LINES)


def test_genie_reports_errors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bad = tmp_path / "x.genie"
    bad.write_text(
        "    DEFINE\nP(DUMMY).=SEQ\n    GO TO L\nEND\n    DEFINE\nLEAVE\n"
    )
    assert main(["genie", str(bad), "--era", "1963"]) == 1
    err = capsys.readouterr().err
    assert err.startswith(f"{bad}: line 3: GO TO is 1967 GENIE")
    assert "x.genie: line 3: GO TO is 1967 GENIE" in err


def test_genie_bad_data_character(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    poly, driver = copy(tmp_path, "1964-poly.genie", "1964-poly-driver.genie")
    data = tmp_path / "bad.data"
    data.write_text("1.5;\n")
    argv = ["genie", str(poly), str(driver), "--era", "1963", "--run"]
    assert main([*argv, "--data", str(data)]) == 1
    assert "no Flexowriter code for ';'" in capsys.readouterr().err


def test_genie_entry(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    driver, poly, data = copy(
        tmp_path, "1964-poly-driver.genie", "1964-poly.genie", "1964-poly.data"
    )
    argv = ["genie", str(driver), str(poly), "--era", "1963", "--run"]
    argv += ["--entry", "RUNPO", "--data", str(data)]
    assert main(argv) == 0
    assert capsys.readouterr().out.splitlines() == POLY_LINES


def test_genie_abnormal_halt(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    poly, driver = copy(tmp_path, "1964-poly.genie", "1964-poly-driver.genie")
    data = tmp_path / "short.data"
    data.write_text("1.5\n")
    argv = ["genie", str(poly), str(driver), "--era", "1963", "--run"]
    assert main([*argv, "--data", str(data)]) == 1
    assert capsys.readouterr().err.startswith("halted: ")


def test_genie_run_with_no_programs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empty = tmp_path / "empty.genie"
    empty.write_text("    DEFINE\n    DEFINE\nLEAVE\n")
    assert main(["genie", str(empty), "--era", "1963", "--run"]) == 1
    assert capsys.readouterr().err.strip() == "no programs to run"


def test_genie_light_bit_out_of_range(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bad = tmp_path / "x.genie"
    bad.write_text(
        "    DEFINE\nP(D).=SEQ\n    T4 = 1 if SL^20, 0\nEND\n"
        "    DEFINE\nLEAVE\n"
    )
    assert main(["genie", str(bad), "--era", "1963"]) == 1
    err = capsys.readouterr().err
    assert err.startswith(f"{bad}: line 3: SL^20: a short logical word")


def test_genie_reports_value_errors(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A ValueError from the compiler is reported, not a traceback."""
    (poly,) = copy(tmp_path, "1964-poly.genie")

    def fail(*_: object) -> None:
        raise AssemblyError(5, "ADDR", "cannot read d")

    monkeypatch.setattr(cli, "compile_file", fail)
    assert main(["genie", str(poly), "--era", "1963"]) == 1
    assert capsys.readouterr().err.strip() == (
        f"{poly}: ERROR IN ADDR AT LINE 5: cannot read d"
    )


def test_genie_too_many_external_names(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    many = tmp_path / "many.genie"
    lines = ["    DEFINE"]
    for k in range(65):
        lines += [f"P{k}(D).=SEQ", "    D = 1.0", "END"]
    many.write_text("\n".join([*lines, "    DEFINE", "LEAVE", ""]))
    assert main(["genie", str(many), "--era", "1963", "--run"]) == 1
    err = capsys.readouterr().err.strip()
    assert err.startswith("halted: ")
    assert err.endswith(
        " GENIE: loading P64: more than 64 external names (1964 p.38)"
    )


def test_genie_entry_labels(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    poly, driver = copy(tmp_path, "1964-poly.genie", "1964-poly-driver.genie")
    argv = ["genie", str(poly), str(driver), "--era", "1963", "--run"]
    assert main([*argv, "--entry", "arith"]) == 1
    assert capsys.readouterr().err.strip() == (
        "--entry arith: no program named arith (POLY, RUNPO)"
    )


def test_genie_entry_in_source_spelling(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = tmp_path / "x.genie"
    src.write_text(
        "    DEFINE\nPx(D).=SEQ\n    PRINT D\nEND\n    DEFINE\nLEAVE\n"
    )
    argv = ["genie", str(src), "--era", "1963", "--run"]
    for spelling in ("Px", "P.X"):
        assert main([*argv, "--entry", spelling]) == 0
        # PRINT's 1964 layout is a reconstruction (call 113), so the run
        # ends with its note (call 114); the user ruled this edit.
        assert capsys.readouterr().err == note(["print-layout-1964"]) + "\n"


def test_genie_default_entry_takes_one_parameter(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # POLY(P,Q) is last, but a run tape gives one dummy parameter (1964
    # p.57), so the default entry is RUNPO(DUMMY), the last that fits.
    driver, poly, data = copy(
        tmp_path, "1964-poly-driver.genie", "1964-poly.genie", "1964-poly.data"
    )
    argv = ["genie", str(driver), str(poly), "--era", "1963", "--run"]
    assert main([*argv, "--data", str(data)]) == 0
    assert capsys.readouterr().out.splitlines() == POLY_LINES


def test_genie_no_default_entry(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (poly,) = copy(tmp_path, "1964-poly.genie")
    assert main(["genie", str(poly), "--era", "1963", "--run"]) == 1
    err = capsys.readouterr().err.strip()
    assert err.startswith("no program takes one parameter")
    assert "--entry" in err


def test_genie_unread_data(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    driver, poly, data = copy(
        tmp_path, "1964-poly-driver.genie", "1964-poly.genie", "1964-poly.data"
    )
    argv = ["genie", str(driver), str(poly), "--era", "1963", "--run"]
    assert main([*argv, "--entry", "POLY", "--data", str(data)]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    # The run ends with the note on reconstructions (planner's call 114),
    # edited by the user's standing ruling on milestone-1 tests.
    assert captured.err.splitlines() == [
        f"{data}: the run ended before reading all of the data",
        note(["run-tape-stop"]),
    ]


def test_genie_1967_pfit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # No --era: 1967 GENIE.  The CLI prints what run_1967 does, and PFIT
    # carries its eight reference words before word 1 (planner's call 43).
    pfit, driver, data = copy(
        tmp_path,
        "1967-pfit.genie",
        "1967-pfit-driver.genie",
        "1967-pfit.data",
    )
    assert (
        main(["genie", str(pfit), str(driver), "--run", "--data", str(data)])
        == 0
    )
    out = capsys.readouterr()
    pfit_run = run_pfit("1967-pfit.data")
    assert out.err.splitlines() == [note(pfit_run.reconstructions)]
    assert out.out.splitlines() == pfit_run.printer
    header = pfit.with_suffix(".oct").read_text().splitlines()[0]
    assert header.split()[-1] == "prefix=10"


def test_genie_era_1966(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pfit, driver, data = copy(
        tmp_path,
        "1967-pfit.genie",
        "1967-pfit-driver.genie",
        "1967-pfit.data",
    )
    eras: list[Era | None] = []

    def spy(*args: Any, **kwargs: Any) -> Any:
        result = run(*args, **kwargs)
        eras.append(result.spirel.machine.era)
        return result

    monkeypatch.setattr(cli, "run_genie", spy)
    argv = ["genie", str(pfit), str(driver), "--era", "1966", "--run"]
    assert main([*argv, "--data", str(data)]) == 0
    assert eras == [Era.Y1966]
    assert (
        capsys.readouterr().out.splitlines()
        == run_pfit("1967-pfit.data").printer
    )


def test_genie_run_keeps_output_on_abnormal_halt(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Review Focus 4; planner's call 50.  EXAMPLE3 loops until its data
    # ends: the lines it printed are kept, and the stop says why.
    example3, data = copy(
        tmp_path, "1967-example3.genie", "1967-example3.data"
    )
    assert main(["genie", str(example3), "--run", "--data", str(data)]) == 1
    out = capsys.readouterr()
    assert out.out.splitlines() == [
        "M        H             X0               Y0               Z0",
        "6     0.0100           0.00000          0.00000          0.10000",
        "                       0.51000          0.69197          3.62888",
        "",
        "6     0.0100           0.00000          0.10000          0.00000",
        "                       0.21000          0.10000          0.00000",
        "",
    ]
    assert out.err.splitlines()[-2:] == [
        "halted: hang up (unassigned order) GENIE: DATA: the data tape ended",
        note(
            [
                "data-reader",
                "error-halts",
                "fix-1967-range",
                "format-rules",
                "format-storage",
                "run-tape-reader",
                "save-frame-1968",
                "stex-1968",
            ]
        ),
    ]


def test_genie_1964_file_without_era(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Review Focus 1.  With no --era a 1964 file is read as 1967 GENIE:
    # SUBR runs to the end (status 0) and prints its values in the 1967
    # layout, and the compiler's comment is on standard error, never in
    # the printout.  --era 1963 gives milestone 1's lines.
    subr, driver, data = copy(
        tmp_path, "1964-subr.genie", "1964-subr-driver.genie", "1964-subr.data"
    )
    argv = ["genie", str(subr), str(driver), "--run", "--data", str(data)]
    assert main(argv) == 0
    out = capsys.readouterr()
    comment = "equating unlike types: VPRIME is floating point, right side"
    assert out.err.splitlines() == [
        f"{subr}: line 29: {comment} is integer",
        note(
            [
                "data-reader",
                "fix-1967-range",
                "print-layout-1967",
                "run-tape-reader",
                "save-frame-1968",
                "stex-1968",
            ]
        ),
    ]
    assert out.out.splitlines() == [
        # SUBR's values in the 1967 layout (1967 p.38)
        "DATA SC",
        "DATA A",
        "DATA B",
        "SCLR  +2.000000000000e+00  DPROD -1.855000000000e+00",
        "V1",
        "    1 +1.000000000000e+00 +2.000000000000e+00 +4.000000000000e+00",
        "SCNT",
        "    1 +1.850815717680e+00 -2.402997961721e+00 -1.529885656466e+00",
        "VPRIM",
        "    1 +2.500000000000e-01 +2.000000000000e+00                  +0",
    ]
    assert main([*argv, "--era", "1963"]) == 0
    out = capsys.readouterr()
    assert_printout(
        out.out.splitlines(),
        subr_printout(2.0, [0.5, 1.0, 2.0], [0.25, -2.0, 0.01]),
    )


def test_genie_deferred_message(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Milestone 3's Task 19: nothing is refused as not implemented yet
    # but what waits for work outside GENIE (planner's calls 64 and 65).
    # ACCEPT compiles and halts the run, reported as any halt is.
    src = tmp_path / "x.genie"
    src.write_text(
        "    DEFINE\nP(Z).=SEQ\n    A = 1.0\n    ACCEPT A\nEND\n"
        "    DEFINE\nLEAVE\n"
    )
    assert main(["genie", str(src), "--run"]) == 1
    err = capsys.readouterr().err.splitlines()
    assert err[0].startswith("halted: ")
    assert err[0].endswith(
        " GENIE: not implemented yet: ACCEPT (needs the console typewriter"
        " model)"
    )


def test_genie_entry_help(capsys: pytest.CaptureFixture[str]) -> None:
    # The help names the default `run.default_entry` gives (final review).
    with pytest.raises(SystemExit) as exit_:
        main(["genie", "--help"])
    assert exit_.value.code == 0
    text = " ".join(capsys.readouterr().out.split())
    assert "default: the last program taking at most one parameter" in text
    assert "last one compiled" not in text

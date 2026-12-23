"""Reconstructions are marked, listed and reported (planner's calls 113
and 114).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from r1_emulator.cli import main
from r1_emulator.cpu import Halt
from r1_emulator.genie.reconstruction import markers, note
from r1_emulator.genie.run import run_1964, run_1967

from .support.genie import compile64, compile67

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "r1_emulator"
PAGE = ROOT / "docs" / "genie" / "reconstructions.md"
COUNT = 46  # Task 3's 18, the 6 ruled after it, Task 5's read-shape,
# Task 7's fast-call, rseq-io-copy and function-punch; Task 8's
# stndv-divisor, qconf-normalised, randm-generator and modul-sign;
# Task 9's crcor-lags, convl-direction, diag-order, orthog-threshold,
# standard-forms-only, printer-page and plot-layout; Task 12's
# cdiv-zero; Task 16's complex-data; Task 18's complex-inverse-branches;
# Task 19's rtran-formula, ftran-rules, fftc-arguments and
# complex-array; Task 20 unpins it

# 1967: make a vector and PRINT it (planner's call 31's layout).
PRINTS_A_VECTOR = """\
    DEFINE
    VECTOR V
TP(Z).=SEQ
    EXECUTE VSPACE(V,3)
    PRINT V
END
    DEFINE
LEAVE
"""

# 1964: print nothing, use no reconstructed routine.
QUIET = """\
    DEFINE
TP(DUMMY).=SEQ
    Q = 1.0
END
    DEFINE
LEAVE
"""


def page_ids() -> list[str]:
    text = PAGE.read_text(encoding="utf-8")
    return re.findall(r"^\| `([a-z0-9-]+)` \|", text, re.MULTILINE)


def test_reconstruction_inventory() -> None:
    found = markers(SRC)
    ids = page_ids()
    assert len(ids) == len(set(ids)), "an id has two rows"
    assert set(found) - set(ids) == set(), "marked in src/, not on the page"
    assert set(ids) - set(found) == set(), "on the page, not marked"
    assert len(found) == COUNT


def test_marker_defined_once(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("# RECONSTRUCTION same-id: one.\n")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "b.py").write_text('"""RECONSTRUCTION same-id: two."""\n')
    with pytest.raises(ValueError, match="same-id"):
        markers(tmp_path)
    (sub / "b.py").write_text('"""See (reconstruction same-id)."""\n')
    assert markers(tmp_path) == {"same-id": tmp_path / "a.py"}


def test_run_reports_reconstructions() -> None:
    result = run_1967(compile67(PRINTS_A_VECTOR).programs)
    assert result.halt is Halt.HTR, result.detail
    assert result.printer[0] == "V"
    assert "print-layout-1967" in result.reconstructions
    quiet = run_1964(compile64(QUIET).programs)
    assert quiet.halt is Halt.HTR, quiet.detail
    assert quiet.printer == []
    assert quiet.reconstructions == frozenset()


def test_cli_notes_reconstructions(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    prints = tmp_path / "prints.genie"
    prints.write_text(PRINTS_A_VECTOR)
    assert main(["genie", str(prints), "--run"]) == 0
    used = run_1967(compile67(PRINTS_A_VECTOR).programs).reconstructions
    assert "print-layout-1967" in used
    err = capsys.readouterr().err.splitlines()
    assert err[-1] == note(used)
    quiet = tmp_path / "quiet.genie"
    quiet.write_text(QUIET)
    assert main(["genie", str(quiet), "--era", "1963", "--run"]) == 0
    assert "reconstructed" not in capsys.readouterr().err


def test_note_text() -> None:
    assert note(["b-x", "a-y"]) == (
        "r1 genie: this run used reconstructed parts: a-y, b-x"
        " (see docs/genie/reconstructions.md)"
    )

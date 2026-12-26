"""Tests for 1967 GENIE's DISPLAY (1967 p.40; console devices, call 128)."""

from __future__ import annotations

from pathlib import Path

import pytest

from r1_emulator.cli import main
from r1_emulator.cpu import Halt
from r1_emulator.genie import GenieError
from r1_emulator.genie.run import run_1967
from r1_emulator.sample import key_hexad
from r1_emulator.scope import PLOT_COLUMNS, Scope, character

from .support.genie import compile67

DECLARE = ("INTEGER K", "BOOLEAN B", "COMPLEX C")
VALUES = ("    A = 46.9", "    K = -3", "    B = 1 = 1", "    C = 2.+/1.5")
LINES = [
    "A     +4.690000000000+01",
    "K     -3",
    "B     -0",
    "C     +2.000000000000+00",
    "←←←←← +1.500000000000+00",
]


def source(*body: str, define: tuple[str, ...] = DECLARE) -> str:
    """Return a 1967 definition set with program TP(Z) holding BODY."""
    head = ["    DEFINE", *(f"    {d}" for d in define)]
    return "\n".join(
        [*head, "TP(Z).=SEQ", *body, "END", "    DEFINE", "LEAVE", ""]
    )


def display(*body: str) -> tuple[list[str], Scope, frozenset[str]]:
    """Run BODY; return its text echo, its scope and the reconstructions
    it used.
    """
    echo: list[str] = []
    cs = compile67(source(*VALUES, *body))
    result = run_1967(cs.programs, on_text=echo.append)
    assert result.halt is Halt.HTR, result.detail
    return echo, result.spirel.machine.scope, result.reconstructions


def drawn(lines: list[str]) -> Scope:
    """Return a scope with LINES written by PLOT from the top."""
    scope = Scope()
    for row, text in enumerate(lines):
        for k, char in enumerate(text):
            hexad = key_hexad(char)
            assert hexad is not None, char
            character(scope, hexad, row * PLOT_COLUMNS + k)
    return scope


def test_display_writes_lines_on_the_scope() -> None:
    echo, scope, used = display("    DISPLAY A,K,B,C")
    assert echo == [f"scope: {line}" for line in LINES]
    assert scope.screen == drawn(LINES).screen
    assert {"display-layout", "plot-character"} <= used
    # The float is *120's 18-character field (102726235 p.16).
    assert len(LINES[0].removeprefix("A").lstrip()) == 18


def test_a_second_display_erases_the_first() -> None:
    echo, scope, _ = display("    DISPLAY A,K,B,C", "    DISPLAY K")
    assert echo[-1] == "scope: K     -3"
    assert scope.screen == drawn(["K     -3"]).screen
    frames = scope.frames()
    assert len(frames) == 2
    assert frames[0] == drawn(LINES).screen
    assert frames[1] == drawn(["K     -3"]).screen


def test_eight_lines_are_allowed() -> None:
    names = [f"X{k}" for k in range(6)]
    body = [f"    {n} = {k}." for k, n in enumerate(names)]
    cs = compile67(source(*body, f"    DISPLAY C,{','.join(names)}"))
    echo: list[str] = []
    result = run_1967(cs.programs, on_text=echo.append)
    assert result.halt is Halt.HTR, result.detail
    assert len(echo) == 8
    assert echo[-1] == "scope: X5    +5.000000000000+00"


def test_nine_lines_are_refused() -> None:
    names = ",".join(f"X{k}" for k in range(7))
    with pytest.raises(GenieError, match=r"DISPLAY: 9 lines.*1967 p\.40"):
        compile67(source(f"    DISPLAY C,{names}"))


def test_a_vector_is_refused() -> None:
    with pytest.raises(
        GenieError,
        match=r"DISPLAY V: not a scalar; non-scalars may not be displayed "
        r"\(1967 p\.40\)",
    ):
        compile67(source("    DISPLAY A,V", define=("VECTOR V",)))


def test_r1_genie_prints_the_scope_lines(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = tmp_path / "show.genie"
    src.write_text(source(*VALUES, "    DISPLAY A,K,B,C"))
    out = tmp_path / "frames"
    argv = ["genie", str(src), "--run", "--scope", str(out)]
    assert main(argv) == 0
    captured = capsys.readouterr()
    assert [f"scope: {line}" for line in LINES] == [
        line for line in captured.out.splitlines() if line.startswith("scope:")
    ]
    assert sorted(p.name for p in out.iterdir()) == ["frame-0001.svg"]
    assert "display-layout" in captured.err

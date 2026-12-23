"""The last refusals of milestone 3, settled by the user's rulings
(2026-12-23): a store into SL or IL sets the lights exactly.
"""

from __future__ import annotations

import pytest

from r1_emulator.cpu import IL, SL, Halt
from r1_emulator.genie.run import RunResult, run_1964, run_1967
from r1_emulator.spirel import GenieSpirel, GenieSpirel1964, Spirel1968

from .support.genie import compile64, compile67


def _set(*lines: str) -> str:
    return "\n".join([*lines, "    DEFINE", "LEAVE", ""])


def _ok[S: GenieSpirel](result: RunResult[S]) -> RunResult[S]:
    assert result.halt is Halt.HTR, result.detail
    assert result.detail == ""
    return result


def _run(
    dialect: int, *body: str
) -> RunResult[Spirel1968] | RunResult[GenieSpirel1964]:
    """Run the program TP holding BODY, with K, J and N integers."""
    head = "TP(Z).=SEQ" if dialect == 1967 else "TP(DUMMY).=SEQ"
    text = _set("    DEFINE", "    INTEGERS K,J,N", head, *body, "END")
    if dialect == 1967:
        return _ok(run_1967(compile67(text).programs, entry="TP"))
    return _ok(run_1964(compile64(text).programs, entry="TP"))


# ------------------------------------------------------- SL and IL

BOTH = pytest.mark.parametrize("dialect", [1964, 1967])


@BOTH
def test_a_light_store_sets_the_lights_exactly(dialect: int) -> None:
    # The user's ruling: SL = X leaves exactly X's low 15 bits lit, where
    # the R1's store alone would OR them in (BMO IX-6).
    result = _run(
        dialect,
        "    SL = 30",  # lights 11-14
        "    SL = 5",
        "    N = SL",
        "    PRINT N",
    )
    assert result.printer == ["N     +5"]
    assert result.spirel.machine.lights(SL) == 5


@BOTH
def test_a_light_store_of_zero_clears_them(dialect: int) -> None:
    result = _run(dialect, "    SL = 7", "    K = 0", "    SL = K")
    assert result.spirel.machine.lights(SL) == 0


def test_a_light_store_after_set_1967() -> None:
    # SET turns lights on one by one (1967 p.44); a store replaces them.
    result = _run(1967, "    SET SL^1, SL^2", "    SL = 5")
    assert result.spirel.machine.lights(SL) == 5


@BOTH
def test_a_computed_light_store_reads_the_old_lights(dialect: int) -> None:
    # The value is made before the lights are turned off.
    result = _run(dialect, "    SL = 6", "    SL = SL + 1", "    SL = SL*2")
    assert result.spirel.machine.lights(SL) == 14


def test_a_let_name_for_sl_1967() -> None:
    result = _run(
        1967, "    LET LT=SL", "    LT = 12", "    LT = 1", "    N = LT",
        "    PRINT N",
    )  # fmt: skip
    assert result.printer == ["N     +1"]
    assert result.spirel.machine.lights(SL) == 1


def test_a_conditional_light_store_1967() -> None:
    result = _run(1967, "    SL = 7", "    J = 2", "    SL = 3 if 1 < J, 4")
    assert result.spirel.machine.lights(SL) == 3


@BOTH
def test_sl_as_a_for_parameter(dialect: int) -> None:
    # The increment goes through the same store: no AUX reaches SL.
    result = _run(
        dialect,
        "    N = 0",
        "    FOR SL = 1,1,3",
        "    N = N + SL",
        "    REPEAT",
        "    PRINT N",
    )
    assert result.printer == ["N     +6"]
    assert result.spirel.machine.lights(SL) == 4


@BOTH
def test_a_light_store_in_300_passes(dialect: int) -> None:
    result = _run(
        dialect,
        "    FOR J = 1,1,300",
        "    SL = J",
        "    REPEAT",
    )
    m = result.spirel.machine
    assert m.lights(SL) == 300
    assert m.b[6] == result.spirel.b6_start


def test_a_light_store_in_an_rseq_1967() -> None:
    cs = compile67(
        _set(
            "    DEFINE",
            "    INTEGERS K,N",
            "    INTEGER FUNCTION F",
            "F(K).=RSEQ",
            "    SL = SL + K",
            "    RESULT = 1 if K <= 1, F(K-1)+1",
            "END",
            "TP(Z).=SEQ",
            "    SL = 0",
            "    N = F(4)",
            "    PRINT N",
            "END",
        )
    )
    result = _ok(run_1967(cs.programs, entry="TP"))
    assert result.printer == ["N     +4"]
    assert result.spirel.machine.lights(SL) == 10  # 4+3+2+1


def test_il_store_and_for_1964() -> None:
    result = _run(
        1964,
        "    IL = 3",
        "    K = IL",
        "    N = 0",
        "    FOR IL = 1,2,7",
        "    N = N + IL",
        "    REPEAT",
        "    PRINT K,N",
    )
    assert result.printer == ["K     +3", "N     +16"]
    assert result.spirel.machine.lights(IL) == 9


@BOTH
def test_false_into_sl_is_its_word(dialect: int) -> None:
    # FALSE is ...7776 (1964 p.20; 1967 p.98), an unlike type stored
    # unconverted (1964 p.83; 1967 p.96): lights 1-14 are left on.
    result = _run(dialect, "    SL = 7", "    SL = FALSE")
    assert result.spirel.machine.lights(SL) == 0o77776


def test_the_light_store_orders() -> None:
    cs = compile67(_set("    DEFINE", "TP(Z).=SEQ", "    SL = 5", "END"))
    assert " SLF @77777\n STO SL\n" in cs.programs[0].ap1
    cs = compile64(_set("    DEFINE", "TP(DUMMY).=SEQ", "    IL = 5", "END"))
    assert " ILF @77777\n STO IL\n" in cs.programs[0].ap1

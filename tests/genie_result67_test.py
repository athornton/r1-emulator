"""A 1967 real vector or matrix RESULT is left in U* (1967 p.87).

RESULT "is interpreted by the compiler ... as codeword address +10 for a
non-complex non-scalar": the function leaves its value in U*, with no
store, and the caller takes it from there, as 1964's does (planner's
call 74) and a complex one is left in CSTAR (call 106).
"""

from __future__ import annotations

import pytest

from r1_emulator.cpu import Halt
from r1_emulator.genie import Dialect
from r1_emulator.genie.compiler import CompiledSet, compile_source
from r1_emulator.genie.run import RunResult, run_1967
from r1_emulator.spirel import Spirel1968

from .support.genie import active_words, program

G67 = Dialect.GENIE_1967

_V = "    1 +1.000000000000e+00 +2.000000000000e+00 +3.000000000000e+00"
_2V = "    1 +2.000000000000e+00 +4.000000000000e+00 +6.000000000000e+00"
_3V = "    1 +3.000000000000e+00 +6.000000000000e+00 +9.000000000000e+00"

# V = (1, 2, 3) and M = ((1, 2), (3, 4)).
_SETUP = (
    "    EXECUTE VSPACE(V,3)",
    "    V_(1)=1.0, V_(2)=2.0, V_(3)=3.0",
    "    EXECUTE MSPACE(M,2,2)",
    "    M_(1,1)=1.0, M_(1,2)=2.0, M_(2,1)=3.0, M_(2,2)=4.0",
)

# The functions, declared in their own set.
_DECLARED = (
    "    DEFINE",
    "    VECTORS V,A,B,W,X,Y,RV,A1,A2",
    "    MATRICES M,C,P,Q",
    "    INTEGER VECTORS IA,IV",
    "    INTEGERS K,J",
    "    VECTOR FUNCTIONS F,G,R,FI",
    "    MATRIX FUNCTIONS MF,MC",
    "F(A).=SEQ",
    "    RESULT = A",
    "END",
    "G(A,B).=SEQ",
    "    RESULT = A+B",
    "END",
    "FI(IA).=SEQ",
    "    RESULT = IA",
    "END",
    "MF(C).=SEQ",
    "    RESULT = C*C",
    "END",
    "MC(C).=SEQ",
    "    RESULT = C",
    "END",
    "R(K).=RSEQ",
    "    RESULT = V if K <= 1, R(K-1)+V",
    "END",
)


def _run(text: str) -> tuple[CompiledSet, RunResult[Spirel1968]]:
    cs = compile_source(text, G67)
    result = run_1967(cs.programs, entry="TP", steps=50_000_000)
    assert result.halt is Halt.HTR, result.detail
    assert result.detail == ""
    return cs, result


def _set(*lines: str) -> str:
    return "\n".join([*lines, "    DEFINE", "LEAVE", ""])


def test_declared_results_run() -> None:
    cs, result = _run(
        _set(
            *_DECLARED,
            "TP(Z).=SEQ",
            *_SETUP,
            "    W = F(V)+V",
            "    X = G(V,W)",
            "    Y = F(V)",
            "    P = MF(M)+MC(M)",
            "    Q = MC(M)",
            "    PRINT W,X,Y,P,Q,V,M",
            "END",
        )
    )
    assert result.printer == [
        "W",
        _2V,
        "X.",
        _3V,
        "Y",
        _V,
        "P",
        "  1,1 +8.000000000000e+00 +1.200000000000e+01",
        "  2,1 +1.800000000000e+01 +2.600000000000e+01",
        "Q",
        "  1,1 +1.000000000000e+00 +2.000000000000e+00",
        "  2,1 +3.000000000000e+00 +4.000000000000e+00",
        "V",
        _V,
        "M",
        "  1,1 +1.000000000000e+00 +2.000000000000e+00",
        "  2,1 +3.000000000000e+00 +4.000000000000e+00",
    ]
    # RESULT = A copies A to U* by MCOPY and stores nothing (p.87, p.95).
    f = program(cs, "F").ap1
    assert "TSR *MCOPY,U->B1" in f
    assert "LDR->" not in f
    assert "@*135" not in f


def test_undeclared_results_run() -> None:
    # A program with no declaration of its own name, as INVERT in its
    # own set (p.77): its caller's set declares it.
    _, result = _run(
        _set(
            "    DEFINE",
            "    VECTOR A",
            "    MATRIX C",
            "U(A).=SEQ",
            "    RESULT = 2.0 A",
            "END",
            "UC(C).=SEQ",
            "    RESULT = C",
            "END",
            "SC(T).=SEQ",
            "    RESULT = 1.0 if T < 0.0, T+2.0",
            "END",
            "    DEFINE",
            "    DEFINE",
            "    VECTORS V,Y",
            "    MATRICES M,Q",
            "    VECTOR FUNCTION U",
            "    MATRIX FUNCTION UC",
            "    FUNCTION SC",
            "TP(Z).=SEQ",
            *_SETUP,
            "    Y = U(V)+V",
            "    Q = 2.0 UC(M)",
            "    S1 = SC(-1.0)",
            "    S2 = SC(3.0)",
            "    PRINT Y,Q,S1,S2",
            "END",
        )
    )
    assert result.printer == [
        "Y",
        _3V,
        "Q",
        "  1,1 +2.000000000000e+00 +4.000000000000e+00",
        "  2,1 +6.000000000000e+00 +8.000000000000e+00",
        "S1    +1.000000000000e+00  S2    +5.000000000000e+00",
    ]


@pytest.mark.parametrize("passes", [1, 300])
def test_results_in_a_loop(passes: int) -> None:
    # An RSEQ recursion with a conditional RESULT, a computed argument, a
    # function's result as an argument, and an integer vector floated
    # into a floating RESULT by MFLT (1967 p.97), 300 times without a
    # leak of STEX's domain or B6.
    def run(n: int) -> RunResult[Spirel1968]:
        return _run(
            _set(
                *_DECLARED,
                "TP(Z).=SEQ",
                *_SETUP,
                "    EXECUTE VSPACE(IV,3)",
                "    IV_(1)=1, IV_(2)=2, IV_(3)=3",
                f"    FOR J = 1,1,{n}",
                "    W = F(V)+G(V,V)",
                "    RV = R(3)-V",
                "    X = FI(IV)+V",
                "    A1 = G(F(V),V+V)",
                "    A2 = F(V+V)",
                "    REPEAT",
                "    PRINT W,RV,X,A1,A2",
                "END",
            )
        )[1]

    result = run(passes)
    assert result.printer == ["W", _3V, "RV", _2V, "X.", _2V, "A1", _3V,
                              "A2", _2V]  # fmt: skip
    assert active_words(result.spirel) == active_words(run(1).spirel)
    assert result.spirel.machine.b[6] == result.spirel.b6_start


@pytest.mark.parametrize("passes", [1, 300])
def test_explicit_execution_of_a_vector_function(passes: int) -> None:
    # EXECUTE F(V) of a vector function leaves its result in U*, as any
    # call does (1967 p.87), and nothing stores it; a conditional one
    # too, 300 times without a leak of STEX's domain or B6.
    def run(n: int) -> RunResult[Spirel1968]:
        return _run(
            _set(
                *_DECLARED,
                "TP(Z).=SEQ",
                *_SETUP,
                f"    FOR J = 1,1,{n}",
                "    EXECUTE F(V)",
                "    EXECUTE G(V,V) if J = 1, MF(M)",
                "    REPEAT",
                "    W = F(V)",
                "    PRINT W,V",
                "END",
            )
        )[1]

    result = run(passes)
    assert result.printer == ["W", _V, "V", _V]
    assert active_words(result.spirel) == active_words(run(1).spirel)
    assert result.spirel.machine.b[6] == result.spirel.b6_start

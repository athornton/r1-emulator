"""The refusals milestone 3 settled last: each construct now runs, or is
an error that cites its page.

- A fixed address, ``LET #V=+n`` (1964 p.15; 1967 p.18-19), stands for
  the reference word the loader would have linked by name.
- EXECUTE of a vector or matrix function leaves its result in U* (1964
  p.78; 1967 p.87).
- A fast parameter in B3 is lost to a three-subscript element (1967
  p.47).
- RESULT read as a non-scalar, a 1967 scalar with subscripts, CC as a
  value, a 1964 register in a list, and a 36th FOR are errors.
"""

from __future__ import annotations

import pytest

from r1_emulator.cpu import Halt
from r1_emulator.genie import GenieError
from r1_emulator.genie.library import Shape
from r1_emulator.genie.run import RunResult, run_1964, run_1967
from r1_emulator.genie.runtime64 import format_lines
from r1_emulator.spirel import GenieSpirel, GenieSpirel1964
from r1_emulator.word import float_word

from .support.genie import active_words, assert_printout, compile64, compile67


def _set(*lines: str) -> str:
    return "\n".join([*lines, "    DEFINE", "LEAVE", ""])


def _ok[S: GenieSpirel](result: RunResult[S]) -> None:
    assert result.halt is Halt.HTR, result.detail
    assert result.detail == ""


def _vector(name: str, *xs: float) -> list[str]:
    return format_lines(name, Shape.VECTOR, [[float_word(x) for x in xs]])


# ------------------------------------------------------- fixed addresses

_FIXED_64 = (
    "    DEFINE",
    "    VECTORS V,W,A,B",
    "    FUNCTIONS F,G",
    "    LET #V=+265",
    "F(A).=SEQ",
    "    RESULT = A_1",
    "END",
    "G(A,B).=SEQ",
    "    RESULT = A*B",
    "END",
    "TP(DUMMY).=SEQ",
    "    DATA V",
    "    W = V+V",
    "    AA = V_2",
    "    V_3 = AA",
    "    BB = F(V)",
    "    CC1 = G(V,W)",
    "    PRINT V,W,AA,BB,CC1",
    "END",
)


def test_fixed_codeword_vector_1964() -> None:
    # 1964 p.15: "the codeword for the function, vector, or matrix named
    # CDWD will be addressed at machine address 265 instead of in the
    # value table".
    cs = compile64(_set(*_FIXED_64))
    tp = next(p for p in cs.programs if p.name == "TP")
    assert "REF *V" not in tp.ap1
    result = run_1964(cs.programs, data="3, 1.0, 2.0, 3.0\n", entry="TP")
    _ok(result)
    assert_printout(
        result.printer,
        [
            "DATA V",
            *_vector("V", 1.0, 2.0, 2.0),
            *_vector("W", 2.0, 4.0, 6.0),
            "AA    +2.000000000000e+00",
            "BB    +1.000000000000e+00",
            "CC1   +2.200000000000e+01",  # (1, 2, 2).(2, 4, 6)
        ],
    )
    codeword = result.spirel.machine.mem[0o265]
    assert codeword != 0
    block = codeword & 0o77777
    assert result.spirel.machine.mem[block + 1] == float_word(1.0)


def test_fixed_addresses_1967() -> None:
    # 1967 p.18-19: LET #NAME=+n "must be used for every numbered scalar,
    # program, vector, or matrix".  AA's own address is 200; V's
    # codeword is at 201.  A conditional store, an RSEQ's use and a loop
    # go through the same word.
    cs = compile67(
        _set(
            "    DEFINE",
            "    REAL AA",
            "    VECTORS V,W,A",
            "    FUNCTIONS F,S",
            "    INTEGERS K,J",
            "    LET #AA=+200, #V=+201",
            "F(A).=SEQ",
            "    RESULT = A_1+AA",
            "END",
            "S(K).=RSEQ",
            "    RESULT = V_(K) if K <= 1, V_(K)+S(K-1)",
            "END",
            "TP(Z).=SEQ",
            "    AA = 2.5",
            "    EXECUTE VSPACE(V,3)",
            "    FOR J = 1,1,3",
            "    V_(J) = 1.0 J",
            "    REPEAT",
            "    W = V+V",
            "    BB = F(V)",
            "    CC1 = S(3)",
            "    AA = 0.5 if 1.0 < BB, 1.5",
            "    PRINT AA,BB,CC1,V,W",
            "    DATA V",
            "    PRINT V",
            "END",
        )
    )
    result = run_1967(cs.programs, entry="TP", data="2\n7.0\n8.0\n")
    _ok(result)
    mem = result.spirel.machine.mem
    assert result.printer == [
        (
            "AA    +5.000000000000e-01  BB    +3.500000000000e+00  "
            "CC1   +6.000000000000e+00"
        ),
        "V",
        "    1 +1.000000000000e+00 +2.000000000000e+00 +3.000000000000e+00",
        "W",
        "    1 +2.000000000000e+00 +4.000000000000e+00 +6.000000000000e+00",
        "DATA V",
        "V",
        "    1 +7.000000000000e+00 +8.000000000000e+00",
    ]
    assert mem[0o200] == float_word(0.5)
    block = mem[0o201] & 0o77777
    assert mem[block + 1] == float_word(7.0)


def test_fixed_complex_external_is_not_yet() -> None:
    with pytest.raises(
        GenieError, match="not implemented yet: LET #G of a complex variable"
    ):
        compile67(
            _set(
                "    DEFINE",
                "    COMPLEX G",
                "    LET #G=+200",
                "TP(Z).=SEQ",
                "    G = 1.0+/2.0",
                "END",
            )
        )


# ------------------------------------------------------- EXECUTE


@pytest.mark.parametrize("passes", [1, 300])
def test_explicit_execution_of_a_vector_function_1964(passes: int) -> None:
    # The result is left in U* (1964 p.78): nothing stores it, and 300
    # passes leak neither STEX's domain nor B6.
    def run(n: int) -> RunResult[GenieSpirel1964]:
        cs = compile64(
            _set(
                "    DEFINE",
                "    VECTORS V,A,W",
                "    VECTOR FUNCTION F",
                "    INTEGER J",
                "F(A).=SEQ",
                "    RESULT = A+A",
                "END",
                "TP(DUMMY).=SEQ",
                "    DATA V",
                f"    FOR J = 1,1,{n}",
                "    EXECUTE F(V)",
                "    EXECUTE F(V+V) if J = 1",
                "    REPEAT",
                "    W = F(V)",
                "    PRINT V,W",
                "END",
            )
        )
        result = run_1964(cs.programs, data="2, 1.0, 2.0\n", entry="TP")
        _ok(result)
        return result

    result = run(passes)
    assert_printout(
        result.printer,
        ["DATA V", *_vector("V", 1.0, 2.0), *_vector("W", 2.0, 4.0)],
    )
    assert active_words(result.spirel) == active_words(run(1).spirel)
    assert result.spirel.machine.b[6] == result.spirel.b6_start


# ------------------------------------------------------- fast B3


def test_fast_b3_is_disturbed_by_three_subscripts() -> None:
    # B3, B4, B5 "are disturbed by Genie-generated code only to address
    # elements of arrays of more than two dimensions" (1967 p.47): the
    # element's third subscript is left in B3.
    cs = compile67(
        _set(
            "    DEFINE",
            "    MATRIX M",
            "    FUNCTION G",
            "    INTEGER K",
            "G(B3).=SEQ",
            "    K = B3",
            "    AA = M_(1,2,3)",
            "    RESULT = AA + K + B3",
            "END",
            "TP(Z).=SEQ",
            "    EXECUTE MTAKE(M,2,3,4,3)",
            "    M_(1,2,3) = 0.5",
            "    B3 = 7",
            "    Q = G(B3)",
            "    PRINT Q",
            "END",
        )
    )
    assert "U->B3" in next(p for p in cs.programs if p.name == "G").ap1
    result = run_1967(cs.programs, entry="TP")
    _ok(result)
    assert result.printer == ["Q     +1.050000000000e+01"]  # 0.5 + 7 + 3


# ------------------------------------------------------- errors


def _error(compile_: object, *lines: str) -> str:
    with pytest.raises(GenieError) as exc:
        compile_(_set(*lines))  # type: ignore[operator]
    return exc.value.message


@pytest.mark.parametrize(
    ("compile_", "cite"), [(compile64, "1964 p.78"), (compile67, "1967 p.87")]
)
@pytest.mark.parametrize(
    "line",
    ["    AA = RESULT_1", "    W = RESULT + Q", "    PRINT RESULT",
     "    RESULT_2 = 1.0"],
)  # fmt: skip
def test_a_nonscalar_result_is_only_stored(
    compile_: object, cite: str, line: str
) -> None:
    # "'RESULT' may appear only on the left hand side of an equation".
    message = _error(
        compile_,
        "    DEFINE",
        "    MATRICES Q,W",
        "    MATRIX FUNCTION F",
        "F(Q).=SEQ",
        "    RESULT = Q + Q",
        line,
        "END",
    )
    assert message == f"RESULT may appear only on the left hand side ({cite})"


def test_a_1967_scalar_has_no_subscripts() -> None:
    for line in ("    BB = AA_1", "    AA_1 = 2.0"):
        message = _error(
            compile67, "    DEFINE", "TP(Z).=SEQ", "    AA = 1.0", line, "END"
        )
        assert message == (
            "AA is a scalar; subscripts select an element of a vector, "
            "matrix or array (1967 p.26)"
        )


def test_a_1964_scalar_with_subscripts_is_not_yet() -> None:
    # 1964 p.22 rule 9: "any operand may be subscripted ... indirectly
    # addressed"; not yet for a scalar.
    message = _error(
        compile64,
        "    DEFINE",
        "TP(DUMMY).=SEQ",
        "    AA = 1.0",
        "    BB = AA_1",
        "END",
    )
    assert message == "not implemented yet: subscripts of the scalar AA"


@pytest.mark.parametrize(
    ("compile_", "head", "cite"),
    [
        (compile64, "TP(DUMMY).=SEQ", "1964 p.27"),
        (compile67, "TP(Z).=SEQ", "1967 p.32"),
    ],
)
def test_cc_is_not_a_value(compile_: object, head: str, cite: str) -> None:
    message = _error(
        compile_, "    DEFINE", head, "    LET K = CC", "    AA = K", "END"
    )
    assert message == (
        f"K is CC, which is set by CC = #label and is not a value ({cite})"
    )


@pytest.mark.parametrize("name", ["T4", "B3", "SL"])
def test_a_1964_register_is_not_listed(name: str) -> None:
    # As a fast parameter (planner's call 78), and as 1967 p.38 says.
    message = _error(
        compile64, "    DEFINE", "TP(DUMMY).=SEQ", f"    PRINT {name}", "END"
    )
    assert (
        message
        == f"PRINT {name}: fast registers may not be listed (1964 p.76)"
    )


@pytest.mark.parametrize(
    ("compile_", "head", "cite"),
    [
        (compile64, "TP(DUMMY).=SEQ", "1964 p.29"),
        (compile67, "TP(Z).=SEQ", "1967 p.34"),
    ],
)
def test_a_36th_for_loop_is_an_error(
    compile_: object, head: str, cite: str
) -> None:
    # ←FORk, "k = 1, 2, ..., 9, a, b, ... in each program": 35 names.
    loops = ["    FOR J = 1,1,2", "    REPEAT"]
    ok = _set("    DEFINE", "    INTEGER J", head, *loops * 35, "END")
    compile_(ok)  # type: ignore[operator]
    message = _error(
        compile_, "    DEFINE", "    INTEGER J", head, *loops * 36, "END"
    )
    assert message == (
        f"a program has at most 35 FOR loops, named ←FOR1 to ←FORz ({cite})"
    )

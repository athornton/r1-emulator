"""A 1967 integer to a constant power 1-7 is multiplied out (GENIE
milestone 4, Task 5; planner's call 119, the user's ruling).

1967 p.102: "B1 is used in raising an integer or a real floating point
scalar to an integer power <= 7".  The float case's template (1964 p.84;
SP64 p.99 words 40-41 and 47-50) is used with IMP for FMP: k = 1 is the
base, k = 2 one IMP, and k = 3-7 ``SB1,ERM @d(k-1),U->T7`` then ``IMP
T7,B1-1``.  The result stays an integer (1967 p.25 item 8).  Other
integer powers still call FXEXP (planner's call 40), and 1964 still calls
*215 for every integer power (1964 p.21, p.54, p.84; its B1 list on
p.87-88 names no power).
"""

from __future__ import annotations

import pytest

from r1_emulator.cpu import Halt
from r1_emulator.genie.compiler import CompiledSet
from r1_emulator.genie.library import Shape
from r1_emulator.genie.run import RunResult, run_1967
from r1_emulator.genie.runtime67 import format_print_1967
from r1_emulator.spirel import Spirel1968
from r1_emulator.word import float_word, int_to_word

from .support.genie import compile64, compile67


def wrap(*lines: str, define: tuple[str, ...] = ()) -> str:
    """Return a definition set holding LINES."""
    head = ["    DEFINE", *(f"    {d}" for d in define)]
    return "\n".join([*head, *lines, "    DEFINE", "LEAVE", ""])


def run(
    *body: str, define: tuple[str, ...] = (), before: tuple[str, ...] = ()
) -> tuple[CompiledSet, RunResult[Spirel1968]]:
    """Compile TP(Z) with BODY (after the programs BEFORE) and run it."""
    text = wrap(*before, "TP(Z).=SEQ", *body, "END", define=define)
    cs = compile67(text)
    result = run_1967(cs.programs, entry="TP")
    assert result.halt is Halt.HTR, result.detail
    assert result.detail == ""
    assert result.spirel.machine.b[6] == result.spirel.b6_start
    return cs, result


def ints(*items: tuple[str, int]) -> list[str]:
    """Return PRINT's lines for integer scalar (name, value) ITEMS."""
    return format_print_1967(
        [(n, Shape.SCALAR, [[int_to_word(v)]]) for n, v in items]
    )


def code(cs: CompiledSet, line: int) -> list[str]:
    """Return the AP1 orders of source LINE (comments dropped)."""
    out: list[str] = []
    inside = False
    for text in cs.ap1.splitlines():
        if "; line " in text:
            inside = text.endswith(f"; line {line}")
        elif not text.startswith(" ") or text == " END":
            inside = False
        if inside:
            out.append(text.split("  ;")[0])
    return out


@pytest.mark.parametrize("base", [-3, -1, 0, 1, 2, 5])
def test_every_power_one_to_seven_runs(base: int) -> None:
    names = [f"K{k}" for k in range(1, 8)]
    load = f"M = {base}" if base >= 0 else f"M = -{-base}"
    cs, result = run(
        f"    INTEGERS M,{','.join(names)}",
        f"    {load}",
        *(f"    K{k} = M^{k}" for k in range(1, 8)),
        f"    PRINT {','.join(names)}",
    )
    assert result.printer == ints(*((f"K{k}", base**k) for k in range(1, 8)))
    assert "FXEXP" not in cs.ap1


def test_template_per_power() -> None:
    cs, _ = run(
        "    INTEGERS M,K",
        "    M = 3",
        "    K = M^1",
        "    K = M^2",
        "    K = M^3",
        "    K = M^7",
    )
    assert code(cs, 5) == [" CLA+40 M", " STO K"]
    assert code(cs, 6) == [" CLA+40 M", " IMP M", " STO K"]
    assert code(cs, 7) == [
        " CLA+40 M",
        " SB1,ERM @d2,U->T7",
        " IMP T7,B1-1",
        " STO K",
    ]
    assert code(cs, 8)[1:3] == [" SB1,ERM @d6,U->T7", " IMP T7,B1-1"]


def test_register_and_computed_bases() -> None:
    # A register base is loaded by the SETU of the first order (SP64 p.99
    # word 41); a computed one is computed first.
    cs, result = run(
        "    INTEGERS M,K,L,Q",
        "    M = 2",
        "    T4 = -2",
        "    K = T4^5",
        "    B2 = -5",
        "    L = B2^2 + B2^3",
        "    Q = (M+1)^2 + (M-3)^3",
        "    PRINT K,L,Q",
    )
    assert result.printer == ints(("K", -32), ("L", 25 - 125), ("Q", 9 - 1))
    assert code(cs, 6)[:2] == [" T4 SB1,ERM @d4,U->T7", " IMP T7,B1-1"]


def test_other_powers_still_call_fxexp() -> None:
    # 0, 8 and negative powers, and a power that is not a constant.
    cs, result = run(
        "    INTEGERS M,J,A,B,C,D",
        "    M = -2, J = 3",
        "    A = M^0",
        "    B = M^8",
        "    C = M^(-1)",
        "    D = M^J",
        "    PRINT A,B,C,D",
    )
    assert result.printer == ints(("A", 1), ("B", 256), ("C", 0), ("D", -8))
    assert cs.ap1.count("TSR *FXEXP") == 4


def test_a_product_too_large_keeps_its_low_part() -> None:
    # As any IMP does: the same as M*M*M, where FXEXP stopped the run
    # (our choice; the manuals say nothing of integer overflow).
    _, result = run(
        "    INTEGERS M,K,L",
        "    M = 1000",
        "    M = M*100",
        "    K = M^3",
        "    L = M*M*M",
        "    PRINT K,L",
    )
    low = 10**15 % 2**47
    assert result.printer == ints(("K", low), ("L", low))


def test_in_a_for_loop_with_subscripts() -> None:
    # B1 counts the multiplications (p.102) and addresses vector elements
    # (p.102): an element in the same formula is not lost.
    _, result = run(
        "    INTEGERS I,J,K,S",
        "    EXECUTE VSPACE(IV,5)",
        "    EXECUTE VSPACE(V,5)",
        "    S = 0",
        "    FOR I = 1,1,5",
        "    IV_I = I^3 + I",
        "    V_I = I^2*2.5",
        "    S = S + I^7",
        "    REPEAT",
        "    J = 2",
        "    K = IV_J*J^4 + IV_(J+1)^2 + J^3*IV_J",
        "    X = V_4 + V_(J+1)",
        "    PRINT S,K,X",
        define=("INTEGER VECTOR IV", "VECTOR V"),
    )
    s = sum(i**7 for i in range(1, 6))
    k = 10 * 16 + 30**2 + 8 * 10
    assert result.printer == format_print_1967(
        [
            ("S", Shape.SCALAR, [[int_to_word(s)]]),
            ("K", Shape.SCALAR, [[int_to_word(k)]]),
            ("X", Shape.SCALAR, [[float_word(2.5 * (16 + 9))]]),
        ]
    )


def test_in_call_arguments() -> None:
    # Arguments pushed through <-Pn use B1 too (p.102).
    _, result = run(
        "    INTEGERS K,M,I",
        "    EXECUTE VSPACE(IV,3)",
        "    IV_1 = 1, IV_2 = 2, IV_3 = 3",
        "    M = 2, I = 3",
        "    K = F2(M^3, IV_I, M^2)",
        "    PRINT K",
        "    K = F2(IV_(I-1), M^3 - 7, IV_I^2)",
        "    PRINT K",
        define=(
            "FUNCTIONS F2",
            "INTEGERS F2,A,B,C",
            "INTEGER VECTOR IV",
        ),
        before=("F2(A,B,C).=SEQ", "    RESULT = A*100 + B*10 + C", "END"),
    )
    assert result.printer == [*ints(("K", 834)), *ints(("K", 219))]


def test_in_a_function_and_an_rseq() -> None:
    # M is shared, so each level sees M = 1, left by FACT(1).
    _, result = run(
        "    INTEGERS K,L",
        "    K = CUBE(4)",
        "    L = FACT(5)",
        "    PRINT K,L",
        define=("FUNCTIONS CUBE,FACT", "INTEGERS CUBE,FACT,N,M"),
        before=(
            "CUBE(N).=SEQ",
            "    RESULT = N^3 - N^2",
            "END",
            "FACT(N).=RSEQ",
            "    M = N^2",
            "    RESULT = 1 if N <= 1, N FACT(N-1) + M^3 - N^6",
            "END",
        ),
    )
    fact = 1
    for n in range(2, 6):
        fact = n * fact + 1 - n**6
    assert result.printer == ints(("K", 48), ("L", fact))


def test_float_and_complex_bases_are_unchanged() -> None:
    cs, result = run(
        "    INTEGERS M",
        "    X = -2.0",
        "    Y = X^5",
        "    C = 1.0+/1.0",
        "    D = C^3",
        "    M = 3",
        "    W = M^2 + 0.5",
        "    PRINT Y",
        define=("COMPLEX C,D",),
    )
    assert result.printer == format_print_1967(
        [("Y", Shape.SCALAR, [[float_word(-32.0)]])]
    )
    assert code(cs, 6)[1:3] == [" SB1,ERM @d4,U->T7", " FMP T7,B1-1"]
    assert " TSR *CXEXP" in code(cs, 8)
    # An integer power in a floating formula is an integer, then floated
    # (1967 p.97).
    assert code(cs, 10)[:3] == [" CLA+40 M", " IMP M", " 53100 -U"]


def test_1964_still_calls_215() -> None:
    cs = compile64(
        wrap(
            "    INTEGERS M,K",
            "TP(DUMMY).=SEQ",
            "    M = 3",
            "    K = M^3",
            "END",
        )
    )
    assert " TSR @*215" in cs.ap1.splitlines()
    assert "IMP" not in cs.ap1

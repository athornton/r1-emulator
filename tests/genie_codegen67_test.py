"""Tests for 1967 GENIE code generation: frame, calls by name, reference
words (1967 p.83-86, p.91, p.95; PFIT's listing, p.59-64).
"""

from __future__ import annotations

import dataclasses
import re

import pytest

from r1_emulator.asm import assemble, name_word
from r1_emulator.cpu import Halt
from r1_emulator.genie import GenieError, codegen
from r1_emulator.genie.codegen67 import Generator1967
from r1_emulator.genie.compiler import CompiledSet
from r1_emulator.genie.objfile import dumps, loads
from r1_emulator.spirel import Spirel1968
from r1_emulator.word import float_value, float_word, int_to_word

from .support.genie import (
    call_targets,
    compile64,
    compile67,
    fields,
    program,
    value_of,
)

PROLOGUE_1 = 0o10_01000_02_4400_00136  # -Z TRA @*136,U->R (p.59)
EPILOGUE = [  # TRA @*137, SB6 @Z, T7 TRA @PF (p.59, END 306-310)
    0o01_01000_00_4400_00137,
    0o01_40006_00_4000_00000,
    0o07_01000_00_4200_00000,
]
_TSR, _SPF, _LDR_CLEAR, _STO, _RWT = (
    0o40000,
    0o40007,
    0o50401,
    0o20001,
    0o21641,
)


def wrap(*lines: str, define: tuple[str, ...] = ()) -> str:
    """Return a definition set holding LINES, a program or function."""
    head = ["    DEFINE", *(f"    {d}" for d in define)]
    return "\n".join([*head, *lines, "    DEFINE", "LEAVE", ""])


def cc_target(word: int, location: int) -> int:
    """Return the target of a CC-relative order at LOCATION."""
    m = word & 0o77777
    offset = m - 0o77777 if m & 0o40000 else m
    return location + 1 + offset


def order(text: str) -> int:
    """Assemble one order, as AP1 text, in a program of its own."""
    return assemble(f" ORG\n{text}\n END\n").block()[0]


def test_generator_1967_overrides_every_hook() -> None:
    for name in codegen.HOOKS:
        assert getattr(Generator1967, name) is not getattr(
            codegen.Generator, name
        ), name
    assert Generator1967.accumulator == 0o10


def test_prologue_and_epilogue_p2() -> None:
    p = program(compile67(wrap("F(A,B).=SEQ", "    RESULT = A+B", "END")), "F")
    w = p.words
    assert w[0] == PROLOGUE_1
    assert w[1] == 0o01_40007_00_4100_77763  # SPF @B6-d12 (p+10, p.83)
    assert fields(w[2]) == fields(0o47_21641_00_0001_00000)
    assert cc_target(w[2], 3) == p.end + 1
    assert list(w[p.end - 1 : p.end + 2]) == EPILOGUE
    assert p.prefix == ()


def test_single_scalar_parameter_is_stored_under_its_name() -> None:
    cs = compile67(wrap("F(P).=SEQ", "    RESULT = P+1.0", "END"))
    p = program(cs, "F")
    assert " T7 STO P" in cs.ap1
    assert "←T7ST" not in cs.ap1
    assert p.words[0] == PROLOGUE_1
    assert fields(p.words[1])[:2] == (0o07, 0o20001)  # T7 STO P
    assert cc_target(p.words[1], 2) == assemble(cs.ap1).symbols["P"].value
    # p = 1 scalar: END is TRA @*137, T7 TRA @PF (1967 p.83).
    assert list(p.words[p.end - 1 : p.end + 1]) == [EPILOGUE[0], EPILOGUE[2]]


def test_single_nonscalar_parameter() -> None:
    p = program(
        compile67(
            wrap(
                "F(V).=SEQ",
                "    RESULT = LENGTH(V)",
                "END",
                define=("VECTOR V", "INTEGER F"),
            )
        ),
        "F",
    )
    w = p.words
    assert w[0] == order(" T7 STO B6,B6+1")
    assert w[1] == PROLOGUE_1
    assert w[2] == 0o01_40007_00_4100_77764  # SPF @B6-d11 (1+10, p.83)
    assert fields(w[3]) == fields(0o47_21641_00_0001_00000)
    assert cc_target(w[3], 4) == p.end + 1
    assert list(w[p.end - 1 : p.end + 2]) == EPILOGUE


def test_fast_parameter_z() -> None:
    cs = compile67(wrap("E(Z).=SEQ", "    M = 6", "END"))
    p = program(cs, "E")
    assert fields(p.words[0]) == fields(0o47_21641_00_0001_00000)
    assert cc_target(p.words[0], 1) == p.end  # PF RWT END (p.70 word 1)
    assert p.words[p.end - 1] == 0o01_01000_00_4000_00000  # TRA Z
    assert "@*136" not in cs.ap1
    assert "@*137" not in cs.ap1


def test_reference_words_in_order_of_first_use() -> None:
    lines = ["    A = SIN(B)", "    A = COS(B)", "    A = SIN(A)"]
    p = program(compile67(wrap("F(A,B).=SEQ", *lines, "END")), "F")
    assert p.prefix == (
        name_word("COS", star=True),
        name_word("SIN", star=True),
    )
    assert call_targets(p) == ["*136", "SIN", "COS", "SIN", "*137"]
    p = program(
        compile67(
            wrap(
                "F(A,B).=SEQ",
                *lines,
                "    A = X",
                "END",
                define=("SCALAR X",),
            )
        ),
        "F",
    )
    assert p.prefix == (
        name_word("X"),
        name_word("COS", star=True),
        name_word("SIN", star=True),
    )


def test_calls_by_name_restore_pf() -> None:
    p = program(compile67(wrap("F(A,B).=SEQ", "    A = SQR(B)", "END")), "F")
    k = next(
        i
        for i, w in enumerate(p.words)
        if fields(w)[1] == _TSR and fields(w)[5] == 1
    )
    spf = p.words[k + 1]
    assert fields(spf) == fields(0o01_40007_00_4401_00000)  # SPF @*END+1
    assert cc_target(spf, k + 2) == p.end + 1


def test_several_arguments_are_pushed() -> None:
    # 1967 p.62-64: CLA+2 for a parameter word, Z BAU+2 @L for an
    # internal's address, Z BAU+2 @*X for an external scalar's.
    cs = compile67(
        wrap(
            "F(V,N).=SEQ",
            "    INTEGER K",
            "    K = 3",
            "    EXECUTE G(V, K, X, N+1)",
            "END",
            define=("VECTOR V", "SCALAR X", "FUNCTION G"),
        )
    )
    text = cs.ap1
    assert " CLA+2 PF,B6+1" in text
    assert " Z BAU+2 @K,B6+1" in text
    assert " Z BAU+2 @*X,B6+1" in text
    assert " STO ←P1,I->B1" in text
    assert " TSR *G" in text


def test_nonscalar_store_of_a_call() -> None:
    # SIGMA = TRAN(XDATA): PFIT words 113-123 (1967 p.62), call 57.
    cs = compile67(
        wrap(
            "F(A,M).=SEQ",
            "    M = TRAN(A)",
            "END",
            define=("MATRICES A,M",),
        )
    )
    p = program(cs, "F")
    assert " CLA PF,U->T7" in cs.ap1
    stex = next(
        k
        for k, w in enumerate(p.words)
        if fields(w)[1] == _TSR and w & 0o77777 == 0o135
    )
    assert p.words[stex - 1] == order(" CLA PF+d1,U->B1")
    assert fields(p.words[stex]) == fields(order(" Z TSR @*135,U->B2"))
    ops = [fields(w)[1] for w in p.words[stex + 1 : stex + 5]]
    assert ops == [_SPF, _LDR_CLEAR, _STO, _RWT]
    assert p.words[stex + 2] & 0o77777 == 0o10  # U* (ML p.106)
    assert call_targets(p) == ["*136", "TRAN", "*135", "*137"]


def test_named_copy_uses_mcopy() -> None:
    cs = compile67(
        wrap("F(V,W).=SEQ", "    W = V", "END", define=("VECTORS V,W",))
    )
    p = program(cs, "F")
    assert call_targets(p) == ["*136", "MCOPY", "*135", "*137"]
    assert " Z TSR *MCOPY,U->B1" in cs.ap1


def test_execute_vspace() -> None:
    # WATE: EXECUTE VSPACE(RESID, n), PFIT words 107-112 (1967 p.62).
    cs = compile67(
        wrap(
            "F(V,N).=SEQ",
            "    INTEGER K",
            "    K = N",
            "    EXECUTE VSPACE(V, K)",
            "END",
            define=("VECTOR V", "INTEGER N"),
        )
    )
    p = program(cs, "F")
    assert call_targets(p) == ["*136", "VSPAC", "*137"]
    assert " CLA+2 PF,B6+1" in cs.ap1
    assert " Z BAU+2 @K,B6+1" in cs.ap1


def test_row_is_length_by_name() -> None:
    # h = ROW(XDATA) calls LENGT (1967 p.61, words 14-17).
    cs = compile67(
        wrap(
            "F(A,N).=SEQ",
            "    N = ROW(A)",
            "END",
            define=("MATRIX A", "INTEGER N"),
        )
    )
    assert call_targets(program(cs, "F")) == ["*136", "LENGT", "*137"]


def test_ap2_names_a_parameter_by_its_word() -> None:
    # PFIT line 14, Z BAU XDATA,U->B1, is Z BAU PF,U->B1 (1967 p.61
    # word 30).
    cs = compile67(
        wrap(
            "F(V,W).=SEQ",
            "    Z   BAU     W, U->B1",
            "        CLA     *V",
            "END",
            define=("VECTORS V,W",),
        )
    )
    assert " Z BAU PF+d1,U->B1" in cs.ap1
    assert " CLA *PF" in cs.ap1


def test_for_and_repeat_condensed() -> None:
    # 1967 p.59: ←FOR1 20 20001 00 4001 (I STO .J), ←RPT1 20 10401 00
    # 0001 (I FAD-> .J).
    cs = compile67(
        wrap(
            "F(A,B).=SEQ",
            "    INTEGER j",
            "    FOR j = 1, 1, A",
            "    B = B + 1.0",
            "    REPEAT",
            "    B = 0.0",
            "END",
            define=("INTEGER A",),
        )
    )
    p = program(cs, "F")
    symbols = assemble(cs.ap1).symbols
    for1 = p.words[symbols["←FOR1"].value - 1]
    rpt1 = p.words[symbols["←RPT1"].value - 1]
    assert fields(for1)[:4] == (0o20, 0o20001, 0, 4)
    assert fields(for1)[5] == 1
    assert fields(rpt1)[:4] == (0o20, 0o10401, 0, 0)
    assert fields(rpt1)[5] == 1
    assert " Z STO *PF+d1" in cs.ap1  # B = 0.0 (PFIT word 245)


def test_storage_after_end() -> None:
    # Planner's call 44: declared internals in declaration order, then
    # the others and constants in order of first use (PFIT, p.59).
    cs = compile67(
        wrap(
            "F(A,B).=SEQ",
            "    INTEGER n, m",
            "    m = A",
            "    k = 2.5",
            "    n = m",
            "    B = n + k",
            "END",
            define=("INTEGER A",),
        )
    )
    p = program(cs, "F")
    symbols = assemble(cs.ap1).symbols
    after = sorted(
        (s.value, name) for name, s in symbols.items() if s.value > p.end + 2
    )
    assert [name for _, name in after] == [".N", ".M", "←NUMB", ".K", "←TW47"]
    assert p.words[symbols["←TW47"].value - 1] == float_word(2.0**47)


def test_unlike_shapes_relation_is_constant() -> None:
    # Planner's call 23: a scalar = a non-scalar is FALSE, /= TRUE.
    src = wrap(
        "F(V,J,K).=SEQ",
        "    CC = #L if J = V",
        "    K = 1",
        "L   CC = #M if J /= V",
        "    K = 2",
        "M   K = K",
        "END",
        define=("VECTOR V", "INTEGERS J,K"),
    )
    cs = compile67(src)
    assert any("comparing unlike shapes" in c for c in cs.comments)
    s = Spirel1968()
    p = program(cs, "F")
    s.load_program(p.name, list(p.words), fixed=p.fixed, prefix=p.prefix)
    cells = s.take(3)
    s.machine.mem[cells + 1] = 0
    assert s.execute("F", [cells, cells + 1, cells + 2]) is Halt.HTR
    assert s.machine.mem[cells + 2] == int_to_word(1)  # = FALSE, /= TRUE


def test_boolean_templates() -> None:
    # 1967 p.98: A/B is CLA -A; SYD B, and not A is -I ORU -A; with A
    # computed into U, the SETU -U takes the place of the load of -A.
    cs = compile67(
        wrap(
            "F(A,B,C).=SEQ",
            "    C = A/B",
            "    C = not A",
            "    C = A*B",
            "END",
            define=("BOOLEANS A,B,C",),
        )
    )
    text = cs.ap1
    assert " -U SYD *PF+d1" in text
    assert " -I ORU -*PF" in text
    assert " AND *PF+d1" in text


_TRUE = 0o007777777777777777  # 1967 p.98
_FALSE = 0o007777777777777776


@pytest.mark.parametrize("a", [True, False])
@pytest.mark.parametrize("b", [True, False])
def test_boolean_values_run(*, a: bool, b: bool) -> None:
    # 1967 p.98: every Boolean result is the exact TRUE or FALSE word.
    cs = compile67(
        wrap(
            "F(A,B,C1,C2,C3,C4,C5).=SEQ",
            "    C1 = not (A+B)",
            "    C2 = not (A*B)",
            "    C3 = not (A/B)",
            "    C4 = A/B",
            "    C5 = not A",
            "END",
            define=("BOOLEANS A,B,C1,C2,C3,C4,C5",),
        )
    )
    s = Spirel1968()
    _load68(s, cs)
    cells = s.take(7)
    mem = s.machine.mem
    mem[cells] = _TRUE if a else _FALSE
    mem[cells + 1] = _TRUE if b else _FALSE
    halt = s.execute("F", [cells + k for k in range(7)])
    assert halt is Halt.HTR, s.machine.halt_detail
    want = [not (a or b), not (a and b), a != b, a == b, not a]
    got = [mem[cells + 2 + k] for k in range(5)]
    assert got == [_TRUE if w else _FALSE for w in want]


@pytest.mark.parametrize(
    ("line", "construct"),
    [
        ("    PRINT A", "PRINT"),
        ("    B = SL^3", "SL^k"),
    ],
)
def test_not_implemented_yet(line: str, construct: str) -> None:
    src = wrap("F(A,B).=SEQ", line, "END", define=("BOOLEAN B",))
    with pytest.raises(
        GenieError, match=re.escape(f"not implemented yet: {construct}")
    ):
        compile67(src)


def test_vector_arithmetic_is_not_implemented_yet() -> None:
    src = wrap("F(V,W).=SEQ", "    W = V + V", "END", define=("VECTORS V,W",))
    with pytest.raises(GenieError, match="not implemented yet"):
        compile67(src)


def test_objfile_prefix_round_trip() -> None:
    lines = ["    A = SIN(B)", "    A = COS(B) + X"]
    cs = compile67(wrap("F(A,B).=SEQ", *lines, "END", define=("SCALAR X",)))
    text = dumps(cs.programs)
    assert "prefix=3" in text.splitlines()[0]
    plain = [dataclasses.replace(p, ap1="", params=None) for p in cs.programs]
    assert loads(text) == plain
    assert plain[0].prefix
    old = compile64(wrap("F(A,B).=SEQ", "    A = SIN(B)", "END"))
    assert "prefix=" not in dumps(old.programs)


def _load68(s: Spirel1968, cs: CompiledSet) -> None:
    for p in cs.programs:
        s.load_program(p.name, list(p.words), fixed=p.fixed, prefix=p.prefix)


def test_runs_under_spirel1968() -> None:
    cs = compile67(
        wrap(
            "H(Y).=SEQ",
            "    RESULT = Y+1.0",
            "END",
            "T(R1,R2,R3,R4,W).=SEQ",
            "    R1 = -W^2",
            "    R2 = H(W)",
            "    R3 = |2 - W|",
            "    R4 = W^2 - 2W",
            "END",
            define=("FUNCTION H",),
        )
    )
    s = Spirel1968()
    _load68(s, cs)
    cells = s.take(5)
    s.machine.mem[cells + 4] = float_word(3.0)
    halt = s.execute("T", [cells + k for k in range(5)])
    assert halt is Halt.HTR, s.machine.halt_detail
    got = [float_value(s.machine.mem[cells + k]) for k in range(4)]
    assert got == [-9.0, 4.0, 1.0, 3.0]
    assert float_value(value_of(s, cs, "H", "Y")) == 3.0

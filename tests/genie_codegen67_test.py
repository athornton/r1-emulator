"""Tests for 1967 GENIE code generation: frame, calls by name, reference
words (1967 p.83-86, p.91, p.95; PFIT's listing, p.59-64).
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from r1_emulator.asm import assemble, name_word
from r1_emulator.cpu import SL, Halt
from r1_emulator.genie import GenieError, codegen
from r1_emulator.genie.codegen67 import Generator1967
from r1_emulator.genie.compiler import CompiledSet
from r1_emulator.genie.objfile import dumps, loads
from r1_emulator.genie.run import run_1964, run_1967
from r1_emulator.genie.runtime67 import install67
from r1_emulator.spirel import Spirel1968
from r1_emulator.word import float_value, float_word, int_to_word, mant_to_int

from .support.genie import (
    call_targets,
    compile64,
    compile67,
    fields,
    program,
    value_of,
)

PROGRAMS = Path(__file__).parent.parent / "programs" / "genie"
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
    assert " Z BAU+2 @*X.,B6+1" in text  # X is X. (planner's call 42)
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


def test_rseq_private_is_listed_through_its_copy() -> None:
    # Rewritten in Task 7, which removes the milestone-2 refusal: an
    # RSEQ's private word is copied to ←IOn around the ←INOU call, and
    # the parameter word addresses ←IOn under the private's name
    # (planner's call 78; reconstruction rseq-io-copy).
    src = wrap("F(A,B).=RSEQ", "    C = A", "    PRINT C", "END")
    lines = compile67(src).ap1.splitlines()
    assert "←IO1 OCT 0" in lines
    k = lines.index(" STO ←IO1")
    assert lines[k - 1].split(";")[0].strip() == "CLA PF+d1"
    assert lines[k + 1 : k + 3] == [" SB1 @2", " TRA *←INOU"]
    assert lines[k + 3].endswith("@-←IO1,52")  # C's name, ←IO1's address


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


# ------------------------------------------------------------ Task 6

CONTROL = PROGRAMS / "demo-1967-control.genie"


def test_control_program_runs() -> None:
    cs = compile67(CONTROL.read_text())
    s = Spirel1968()
    install67(s)  # for the demo's PRINT (Task 11)
    _load68(s, cs)
    m = s.machine
    halt = s.execute("CTRL", [0])
    assert halt is Halt.HTR, m.halt_detail

    def internal(name: str) -> int:
        return value_of(s, cs, "CTRL", name)

    assert float_value(internal("y")) == 31.0
    assert float_value(internal("K")) == 2.0
    assert mant_to_int(internal("SUM")) == 9
    assert mant_to_int(internal("T")) == 10
    assert float_value(internal("N")) == 4.0
    assert internal("BIG") == _TRUE
    assert mant_to_int(internal("F5")) == 120
    assert float_value(internal("AP")) == 7.0
    assert mant_to_int(internal("S3")) == 1
    assert mant_to_int(internal("I.")) == 7
    assert m.light_on(SL, 1 << (15 - 3))
    assert not m.light_on(SL, 1 << (15 - 4))
    # PAGE 1 spaces one line (call 36); the PRINT after it is
    # tests/genie_demo67_test.py's.
    assert m.printer.lines[0] == ""
    assert len(m.printer.lines) == 1 + 4


def test_lights_use_lur_in_1967() -> None:
    # 1967 p.99 (planner's call 20); 1964 GENIE keeps the LRS of SP64
    # p.99.
    lines = ("F(A,T).=SEQ", "    T = SL^5", "END")
    cs = compile67(wrap(*lines, define=("BOOLEAN T",)))
    assert _contains(cs.ap1, ["CLA SL", "LUR @d10", "ORU @77776"])
    old = compile64(wrap(*lines, define=("BOOLEAN T",)))
    assert _contains(old.ap1, ["CLA SL", "LRS @d10", "ORU @77776"])
    cs = compile67(
        wrap(
            "F(A,T).=SEQ",
            "    INTEGER K",
            "    K = 5",
            "    T = SL^K",
            "END",
            define=("BOOLEAN T",),
        )
    )
    run = ["CLA K", "BUS @d15,U->R", "CLA SL", "LUR *R", "ORU @77776"]
    assert _contains(cs.ap1, run)


def _contains(ap1: str, run: list[str]) -> bool:
    """Say whether the orders RUN stand together in AP1, labels and
    comments dropped.
    """
    orders = []
    for line in ap1.splitlines():
        words = line.partition(";")[0].split()
        if line[:1] != " ":
            words = words[1:]
        orders.append(" ".join(words))
    return any(orders[k : k + len(run)] == run for k in range(len(orders)))


def _run_internals(
    src: str, name: str, params: list[int], wanted: list[str]
) -> list[int]:
    """Run program NAME of SRC under Spirel1968; return its internals."""
    cs = compile67(src)
    s = Spirel1968()
    _load68(s, cs)
    cells = s.take(len(params))
    for k, w in enumerate(params):
        s.machine.mem[cells + k] = w
    args = [cells + k for k in range(len(params))]
    halt = s.execute(name, args if len(args) > 1 else params)
    assert halt is Halt.HTR, s.machine.halt_detail
    return [value_of(s, cs, name, w) for w in wanted]


def test_boolean_templates_1967() -> None:
    # 1967 p.98: AND for P*Q (p.98's ORU is a misprint), CLA -A; SYD B
    # for P/Q, -I ORU -A for not P.
    src = wrap(
        "F(P,Q).=SEQ",
        "    BOOLEANS R,R2,R3",
        "    R = P*Q",
        "    R2 = P/Q",
        "    R3 = not P",
        "END",
        define=("BOOLEANS P,Q",),
    )
    text = compile67(src).ap1
    assert " AND *PF+d1" in text
    assert " -U SYD *PF+d1" in text
    assert " -I ORU -*PF" in text
    # R is spelled R. in AP1 (planner's call 42).
    got = _run_internals(src, "F", [_TRUE, _FALSE], ["R.", "R2", "R3"])
    assert got == [_FALSE, _FALSE, _FALSE]  # as for 1964


@pytest.mark.parametrize(("we", "want"), [(1.5, _TRUE), (1.0, _FALSE)])
def test_relation_as_value(we: float, want: int) -> None:
    # 1967 p.69 line 63; planner's call 38.
    src = wrap(
        "F(W,WE).=SEQ",
        "    BOOLEAN BETA",
        "    BETA = 1*-7 < |W-WE|",
        "END",
    )
    got = _run_internals(src, "F", [float_word(1.0), float_word(we)], ["BETA"])
    assert got == [want]


def test_shape_mismatch_relation_is_constant() -> None:
    # Planner's call 23: J = C, C a vector, is FALSE, and C is not
    # referred to.
    src = wrap(
        "F(J,T2).=SEQ",
        "    INTEGER T",
        "    T = 1 if J = C, 0",
        "END",
        define=("VECTOR C", "INTEGERS J,T2"),
    )
    cs = compile67(src)
    assert program(cs, "F").prefix == ()
    assert not any(
        line.split()[1:2] == ["REF"] for line in cs.ap1.splitlines()
    )
    got = _run_internals(src, "F", [int_to_word(1), 0], ["T"])
    assert got == [int_to_word(0)]


def test_ap2_spaced_octal_literal() -> None:
    # Planner's call 53; EXAMPLE3's LT7 +00000 3120 0000 00135 (1967
    # p.68, p.70).
    cs = compile67(
        wrap("F(A,B).=SEQ", "        LT7     +00000 3120 0000 00135", "END")
    )
    line = next(
        line for line in cs.ap1.splitlines() if line.split()[:1] == ["LT7"]
    )
    label = line.split()[1]
    assert label.startswith("←")
    p = program(cs, "F")
    at = assemble(cs.ap1).symbols[label].value
    assert p.words[at - 1] == 0o00000_3120_0000_00135


def test_org_program() -> None:
    # 1967 p.49: an ORG program has no prologue and a one-word END.
    cs = compile67(
        wrap(
            "G(A).=ORG",
            "    PF  RWT     END",
            "        CLA     @5, U->T7",
            "        TRA     END",
            "END",
        )
    )
    p = program(cs, "G")
    assert "@*136" not in cs.ap1
    assert "@*137" not in cs.ap1
    assert p.words[p.end - 1] == 0o01_01000_00_4000_00000  # TRA Z
    assert len(p.words) == p.end  # nothing after the one-word END
    s = Spirel1968()
    _load68(s, cs)
    assert s.execute("G", [0]) is Halt.HTR, s.machine.halt_detail
    assert s.machine.a[7] == 5


def test_deep_recursion_stops_cleanly() -> None:
    # Review Focus 3: the B6-list (*112) fills; SAVE stops the run.
    cs = compile67(CONTROL.read_text())
    s = Spirel1968()
    _load68(s, cs)
    halt = s.execute("FACTL", [int_to_word(40)])
    assert halt is Halt.HANG
    assert "SAVE: the B6-list (*112) is full" in s.machine.halt_detail


def test_recursion_runs() -> None:
    cs = compile67(CONTROL.read_text())
    s = Spirel1968()
    _load68(s, cs)
    b6 = s.machine.b[6]
    halt = s.execute("FACTL", [int_to_word(6)])
    assert halt is Halt.HTR, s.machine.halt_detail
    assert mant_to_int(s.machine.a[7]) == 720
    assert s.machine.b[6] == b6  # p + i + 1 backed up (1967 p.85)


def test_rseq_templates() -> None:
    # 1967 p.86: the single scalar entry and the END of all cases.
    cs = compile67(CONTROL.read_text())
    entry = [
        "CLA,WTG+2 END+1",
        "B6 RWT END+1,B6+1",
        "B6 ADD -@*END+3,U->B6",
        "-Z TRA @*136,U->R",
        "SPF @*END+1",
        "T7 STO PF+d1",
    ]
    text = program(cs, "FACTL").ap1
    assert _contains(text, entry)
    end = [
        "TRA @*137",
        "CLA,WTG Z",
        "STO,WTG END+1,B6-1",
        "PF AB6 @77776,U->R",  # -i, i = 1: k
        "T7 AB6 @77777,R->CC",  # -p, p = 0
    ]
    assert _contains(text, end)


def test_erase_frees() -> None:
    # 1967 p.35, p.95: CLA A,U->B1 / Z TSR @*135,U->B2 / SPF @*END+1.
    # VSPAC is the library's (LIB67 p.156), entered by install67; STEX
    # is activated as the run tape does (planner's call 21).
    src = wrap(
        "F(A,B).=SEQ",
        "    EXECUTE VSPACE(V,3)",
        "    W = V",
        "    ERASE V",
        "END",
        define=("VECTORS V,W",),
    )
    cs = compile67(src)
    s = Spirel1968()
    install67(s)
    _load68(s, cs)
    cells = s.take(2)
    s.activate_stex()
    halt = s.execute("F", [cells, cells + 1])
    assert halt is Halt.HTR, s.machine.halt_detail
    v, w = s.lookup("V"), s.lookup("W")
    assert v is not None
    assert w is not None
    assert s.machine.mem[v] == 0
    assert s.block(w)[1] == 3  # V was made, then copied to W


def test_predicates_and_executes_run() -> None:
    # and, or and NEO (1967 p.30-31), and conditional and compound
    # EXECUTE (p.37): the shared walk, already generated (PASS, not RED).
    src = wrap(
        "S(P,Q).=SEQ",
        "    Q = P+1.0",
        "END",
        "F(A,B).=SEQ",
        "    INTEGERS I1,I2",
        "    I1 = 1 if A < B and B /= 0.0 or A = 0.0, 0",
        "    I2 = 1 if NEO, 0",
        "    EXECUTE S(A,C) if A < B, S(B,C)",
        "    EXECUTE S(D,E), D = 2A",
        "END",
        define=("FUNCTION S",),
    )
    got = _run_internals(
        src,
        "F",
        [float_word(3.0), float_word(2.0)],
        ["I1", "I2", "C", "D", "E"],
    )
    assert got[:2] == [int_to_word(0), int_to_word(1)]
    assert [float_value(w) for w in got[2:]] == [3.0, 6.0, 7.0]


@pytest.mark.parametrize(("a", "want"), [(0o4, _FALSE), (0o2, _TRUE)])
def test_bit_of_a_boolean_variable(a: int, want: int) -> None:
    # A^k of any Boolean A is bit k of its 15 rightmost bits (1967 p.25
    # rule 9, p.99).
    src = wrap("F(A,T).=SEQ", "    T = A^14", "END", define=("BOOLEANS A,T",))
    assert _contains(compile67(src).ap1, ["CLA *PF", "LUR @d1", "ORU @77776"])
    s = Spirel1968()
    _load68(s, compile67(src))
    cells = s.take(2)
    s.machine.mem[cells] = a
    assert s.execute("F", [cells, cells + 1]) is Halt.HTR
    assert s.machine.mem[cells + 1] == want


def test_infer_in_a_program_compiles_no_code() -> None:
    # INFER is a declaration (1967 p.14): it types the names after it and
    # generates nothing. The types demo found it refused as not yet.
    src = wrap(
        "F(A,B).=SEQ",
        "    INFER INTEGER",
        "    K = 3",
        "    J = K + 1",
        "END",
    )
    assert _run_internals(src, "F", [0, 0], ["K", "J"]) == [
        int_to_word(3),
        int_to_word(4),
    ]


_ARRAYS = ("VECTORS V,W", "MATRIX M", "ARRAY Q")


def test_array_element_product_at_the_top_compiles() -> None:
    # Milestone 3 also compiles one nested in a larger formula (planner's
    # call 76; tests/genie_matrices_test.py).
    lines = ("F(A).=SEQ", "    S = Q_1*V", "    W = M*Q_1", "END")
    compile67(wrap(*lines, define=_ARRAYS))


def test_org_compiles() -> None:
    # AL p.10: a program to load symbolically with name S begins
    # ``S ORG``, the ADDR field blank.
    cs = compile67(
        wrap(
            "G(A).=ORG",
            "        CLA     @5, U->T7",
            "        TRA     END",
            "END",
        )
    )
    assert cs.ap1.splitlines()[0] == "G ORG"
    assert program(cs, "G").name == "G"


@pytest.mark.parametrize(
    ("declare", "routine"),
    [("REALS B, C", "FLEXP"), ("INTEGERS B, C", "FXEXP")],
)
def test_fxexp_and_flexp_keys(declare: str, routine: str) -> None:
    # The ``float^float`` key calls FLEXP (LIB67 p.89) and ``int^int``
    # FXEXP (p.92; planner's call 40), by name, for operands that are not
    # constants.
    cs = compile67(wrap("TP(Z).=SEQ", f"    {declare}", "    A = B^C", "END"))
    assert f" TSR *{routine}" in cs.ap1.splitlines()
    other = "FXEXP" if routine == "FLEXP" else "FLEXP"
    assert other not in cs.ap1


@pytest.mark.parametrize(
    ("dialect", "kind", "word"),
    [
        ("1967", "SEQ", "PF+d1"),
        ("1967", "RSEQ", "PF-d1"),
        ("1964", "SEQ", "PF+d1"),
    ],
)
def test_parameter_word_is_dialect_spelled(
    dialect: str, kind: str, word: str
) -> None:
    # A non-scalar parameter of several is passed by its word: ``PF+k-1``
    # (1964 p.77; 1967 p.88), or ``PF-(p-k+1)`` in an RSEQ (1967 p.85).
    # Its value would be ``*`` that word.
    text = wrap(
        "    VECTOR V",
        f"P(A, V).={kind}",
        "    N = LENGTH(V)",
        "END",
    )
    cs = compile64(text) if dialect == "1964" else compile67(text)
    assert f" CLA {word},U->T7  ; line 4" in cs.ap1.splitlines()


# ------------------------------------- Task 7: fast-parameter calls (call 77)


def _run67(text: str, data: str = "") -> list[str]:
    """Compile and run TEXT's TP from the run tape; return its printout."""
    result = run_1967(compile67(text).programs, data=data, entry="TP")
    assert result.halt is Halt.HTR, result.detail
    assert result.spirel.machine.b[6] == result.spirel.b6_start
    return result.printer


def test_call_of_fast_parameter_program() -> None:
    # Planner's call 77 (reconstruction fast-call): the argument is the
    # callee's own register, its value also in T7; RESULT comes back
    # from T7, which a fast END (``TRA Z``, 1967 p.83) does not fetch.
    text = wrap(
        "F(T4).=SEQ",
        "    RESULT = T4+1.0",
        "END",
        "TP(Z).=SEQ",
        "    T4 = 2.0",
        "    Y = F(T4)",
        "    PRINT Y",
        "END",
        define=("FUNCTION F",),
    )
    # X, the plan's name, is a register name and prints as X. (call 42).
    assert _run67(text) == ["Y     +3.000000000000e+00"]


def test_fast_result_comes_from_t7() -> None:
    # RESULT is T7; the fast END does not fetch it, so the caller does
    # (reconstruction fast-call): U is 0.0 when the callee ends here.
    text = wrap(
        "F(T4).=SEQ",
        "    RESULT = T4+1.0",
        "    T5 = 0.0",
        "END",
        "TP(Z).=SEQ",
        "    T4 = 2.0",
        "    Y = F(T4)",
        "    PRINT Y",
        "END",
        define=("FUNCTION F",),
    )
    assert _run67(text) == ["Y     +3.000000000000e+00"]


def test_fast_parameter_is_in_out() -> None:
    # A fast SEQ saves only PF (1967 p.83), so B3 comes back changed.
    text = wrap(
        "G(B3).=SEQ",
        "    B3 = B3+1",
        "END",
        "TP(Z).=SEQ",
        "    INTEGER K",
        "    B3 = 4",
        "    EXECUTE G(B3)",
        "    K = B3",
        "    PRINT K",
        "END",
        define=("FUNCTION G",),
    )
    assert _run67(text) == ["K     +5"]


def test_call_of_fast_program_with_other_argument_is_an_error() -> None:
    text = wrap(
        "F(T4).=SEQ",
        "    RESULT = T4+1.0",
        "END",
        "TP(Z).=SEQ",
        "    X = F(2.0)",
        "END",
        define=("FUNCTION F",),
    )
    with pytest.raises(GenieError) as err:
        compile67(text)
    assert err.value.message == (
        "F's parameter is the fast register T4; pass T4 itself (1967 p.83)"
    )


def test_fast_z_parameter_takes_any_argument() -> None:
    # A Z parameter is read by no one (planner's call 77).
    text = wrap(
        "G(Z).=SEQ",
        "    RESULT = 5.0",
        "END",
        "TP(Z).=SEQ",
        "    Y = G(1.0+2.0)",
        "    PRINT Y",
        "END",
        define=("FUNCTION G",),
    )
    assert _run67(text) == ["Y     +5.000000000000e+00"]


# F clobbers T5 and T6 with its own temporaries and B1 with a subscript,
# none of which a fast SEQ saves (1967 p.83).
_CLOBBER = (
    "F(T4).=SEQ",
    "    INTEGER II",
    "    II = 2",
    "    RESULT = (T4+1.0)*(T4+2.0) + (T4*3.0)*(T4-1.0) + V_II",
    "END",
)
_V = (
    "    EXECUTE VSPACE(V,3)",
    "    V_1 = 10.0",
    "    V_2 = 20.0",
    "    V_3 = 30.0",
)


def _f(t: float) -> float:
    return (t + 1) * (t + 2) + (3 * t) * (t - 1) + 20


@pytest.mark.parametrize(
    ("body", "want"),
    [
        (
            (
                "    A = 1.5",
                "    B = 2.5",
                "    T4 = 4.0",
                "    Y = (A+B)*(A-B) + (A*B)*F(T4) + (A+B)*(A+B)",
            ),
            (4.0 * -1.0) + 3.75 * _f(4) + 16.0,
        ),
        (
            ("    A = 1.5", "    T4 = 4.0", "    Y = A*A + F(T4)*A + A"),
            2.25 + 1.5 * _f(4) + 1.5,
        ),
        (
            (
                "    T4 = 4.0",
                "    INTEGER K",
                "    K = 3",
                "    Y = V_K*F(T4) + V_(K-1)",
            ),
            30 * _f(4) + 20,
        ),
        (
            (
                "    T4 = 4.0",
                "    INTEGER K",
                "    K = 1",
                "    W = V",
                "    W_(K+2) = F(T4)",
                "    Y = W_3",
            ),
            _f(4),
        ),
        (
            (
                "    T4 = 1.0",
                "    Y = 0.0",
                "    INTEGER J",
                "    FOR J = 1,1,300",
                "    Y = Y + F(T4)*(Y+1.0)/(Y+1.0)",
                "    REPEAT",
            ),
            300 * _f(1),
        ),
        (
            ("    T4 = 1.0", "    W = F(T4)*V + V*F(T4)", "    Y = W_2"),
            40 * _f(1),
        ),
    ],
    ids=[
        "temporaries",
        "preload",
        "subscript",
        "element-store",
        "loop",
        "vectors",
    ],
)
@pytest.mark.parametrize("dialect", ["1964", "1967"])
def test_fast_call_keeps_the_callers_registers(
    body: tuple[str, ...], want: float, dialect: str
) -> None:
    # Planner's call 77: a command that calls a fast program holds no
    # preload or temporary in T4-T6 across the call, and its subscripts
    # are loaded after it; run in both dialects (the shared walk).
    text = wrap(
        *_CLOBBER,
        "TP(W1).=SEQ",
        *_V,
        *body,
        "    PRINT Y",
        "END",
        define=("FUNCTION F", "VECTORS V,W"),
    )
    if dialect == "1964":
        result = run_1964(compile64(text).programs, entry="TP")
        assert result.halt is Halt.HTR, result.detail
        assert result.spirel.machine.b[6] == result.spirel.b6_start
        printer = result.printer
    else:
        printer = _run67(text)
    assert printer[-1] == f"Y     {want:+.12e}"


@pytest.mark.parametrize(
    ("dialect", "cite"), [("1964", "1964 p.76"), ("1967", "1967 p.38")]
)
def test_print_of_fast_parameter_is_error(dialect: str, cite: str) -> None:
    # Planner's call 78: a fast parameter is a fast register.
    text = wrap("P(T4).=SEQ", "    PRINT T4", "END")
    compile_ = compile64 if dialect == "1964" else compile67
    with pytest.raises(GenieError) as err:
        compile_(text)
    assert err.value.message == (
        f"PRINT T4: fast registers may not be listed ({cite})"
    )


def test_print_and_data_of_rseq_private() -> None:
    # Planner's call 78 (reconstruction rseq-io-copy): PRINT and DATA of
    # an RSEQ's private word go through ←IO1, and DATA's value is copied
    # back to the private word.  The plan's X prints as X. (call 42).
    text = wrap(
        "G(K).=RSEQ",
        "    A = 2.5",
        "    PRINT A",
        "    DATA A",
        "    RESULT = A",
        "END",
        "TP(Z).=SEQ",
        "    Y = G(1)",
        "    PRINT Y",
        "END",
        define=("FUNCTION G",),
    )
    assert "←IO1 OCT 0" in compile67(text).ap1.splitlines()
    assert _run67(text, data="7.0\n") == [
        "A     +2.500000000000e+00",
        "DATA A",
        "Y     +7.000000000000e+00",
    ]


def test_rseq_privates_in_recursion_and_with_a_matrix() -> None:
    # Each execution lists its own private word through the shared ←IO1;
    # a single scalar parameter is a private too (1967 p.85), and a
    # matrix in the list is a call of its own (call 30).
    text = wrap(
        "FACT(N).=RSEQ",
        "    INTEGER A",
        "    A = N",
        "    PRINT A",
        "    RESULT = 1 if N < 2, N*FACT(N-1)",
        "END",
        "G(K).=RSEQ",
        "    DATA A, M, K",
        "    RESULT = A + K + M_(2,2)",
        "END",
        "TP(Z).=SEQ",
        "    INTEGER J",
        "    J = FACT(3)",
        "    Y = G(1.0)",
        "    PRINT J, Y",
        "END",
        define=(
            "INTEGER FUNCTION FACT",
            "INTEGER N",
            "FUNCTION G",
            "MATRIX M",
        ),
    )
    data = "5.0\n2\n2\n1.0\n2.0\n3.0\n4.0\n100.0\n"
    assert _run67(text, data=data) == [
        "A     +3",
        "A     +2",
        "A     +1",
        "DATA A",
        "DATA M",
        "DATA K",
        "J     +6                   Y     +1.090000000000e+02",
    ]

"""Tests for 1964 GENIE code generation: frame, expressions, calls, files."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from r1_emulator.asm import assemble, name_word
from r1_emulator.cpu import Halt
from r1_emulator.genie import Dialect, GenieError, codegen
from r1_emulator.genie.analyse import analyse_set
from r1_emulator.genie.codegen64 import (
    Generator1964,
    generate,
    name_order_fields,
)
from r1_emulator.genie.compiler import generate_program, split_ap1
from r1_emulator.genie.objfile import CompiledProgram, dumps, loads
from r1_emulator.genie.parser import parse
from r1_emulator.genie.runtime64 import install
from r1_emulator.spirel import GenieSpirel1964
from r1_emulator.word import float_word, int_to_word

from .support.genie import compile64, fields, load_all, program, value_of

PROGRAMS = Path(__file__).resolve().parents[1] / "programs" / "genie"

PROLOGUE_1 = 0o10_01000_02_4400_00136
EPILOGUE = [
    0o01_01000_00_4400_00137,
    0o01_40006_00_4000_00000,
    0o07_01000_00_4200_00000,
]


def wrap(*lines: str, define: tuple[str, ...] = ()) -> str:
    """Return a definition set holding LINES, a program or function."""
    head = ["    DEFINE", *(f"    {d}" for d in define)]
    return "\n".join([*head, *lines, "    DEFINE", "LEAVE", ""])


def cc_target(word: int, location: int) -> int:
    """Return the target of a CC-relative order at LOCATION."""
    m = word & 0o77777
    offset = m - 0o77777 if m & 0o40000 else m
    return location + 1 + offset


def test_prologue_and_epilogue_k2() -> None:
    cs = compile64(wrap("F(A,B).=SEQ", "    RESULT = A+B", "END"))
    p = program(cs, "F")
    w = p.words
    assert w[0] == PROLOGUE_1
    assert w[1] == 0o01_40007_00_4100_77763
    assert fields(w[2]) == fields(0o47_21641_00_0001_00000)
    assert cc_target(w[2], 3) == p.end + 1
    assert list(w[p.end - 1 : p.end + 2]) == EPILOGUE


def test_prologue_k5() -> None:
    cs = compile64(wrap("G(A,B,C,D,E).=SEQ", "    RESULT = A+B+C+D+E", "END"))
    assert program(cs, "G").words[1] == 0o01_40007_00_4100_77760


def test_single_scalar_parameter_goes_to_T7ST() -> None:  # noqa: N802 (the listing's name)
    cs = compile64(wrap("H(Y).=SEQ", "    RESULT = Y+1.0", "END"))
    ap1 = program(cs, "H").ap1
    assert any(
        line.split()[:3] == ["T7", "STO", "←T7ST"] for line in ap1.splitlines()
    )
    assert not any(" SPF " in f" {line} " for line in ap1.splitlines())
    w = program(cs, "H").words
    assert w[0] == PROLOGUE_1


def test_integer_is_floated_with_TW47() -> None:  # noqa: N802 (the listing's name)
    cs = compile64(
        wrap(
            "F(W).=SEQ",
            "    INTEGER K",
            "    K = 3",
            "    A = K + 1.5",
            "    RESULT = A",
            "END",
        )
    )
    p = program(cs, "F")
    assert "53100" in p.ap1
    assert "FMP ←TW47" in p.ap1
    tw47 = assemble(p.ap1).symbols["←TW47"].value
    assert p.words[tw47 - 1] == float_word(2.0**47)


def test_constant_integer_is_floated_at_compile_time() -> None:
    cs = compile64(wrap("F(B).=SEQ", "    A = 2 + B", "    RESULT = A", "END"))
    assert "53100" not in program(cs, "F").ap1


def test_objfile_round_trip() -> None:
    cs = compile64(
        wrap(
            "F(A,B).=SEQ",
            "    RESULT = A + G(B) + H(A)",
            "END",
            define=("FUNCTIONS G,H",),
        )
    )
    plain = [dataclasses.replace(p, ap1="", params=None) for p in cs.programs]
    assert loads(dumps(cs.programs)) == plain
    extra = [
        CompiledProgram("P", (1, 2, 3), 2, (), fixed=0o247),
        CompiledProgram("Q", (4, 5, 6, 7), 1, ((3, 1), (4, 1))),
    ]
    assert loads(dumps(extra)) == extra
    assert program(cs, "F").refs == ((program(cs, "F").end + 3, 2),)


def test_inv_and_tran() -> None:
    # Rewritten from test_inv_and_tran_are_milestone_2 by the plan's
    # ruling (milestone 3, Task 5): TRAN takes A's codeword address in T7
    # and leaves the result in U* (planner's call 71), which p.83's store
    # template stores; INV may be used only implicitly (call 72).
    src = wrap("F(W).=SEQ", "    B = TRAN(A)", "END", define=("MATRICES A,B",))
    lines = [
        line.split(";")[0].strip()
        for line in compile64(src).programs[0].ap1.splitlines()
    ]
    at = lines.index("TSR @*225")
    assert lines[at - 1] == "CLA A,U->T7"
    assert lines[at + 1 : at + 6] == [
        "CLA B,U->B1",
        "Z TSR @*135,U->B2",
        "Z LDR-> 240,R->B2",
        "R STO @B1",
        "B1 RPA,WTG B2",
    ]
    src = wrap("F(W).=SEQ", "    EXECUTE INV(A)", "END", define=("MATRIX A",))
    with pytest.raises(
        GenieError, match=r"INV may be used only implicitly \(1964 p\.14\)"
    ):
        compile64(src)


def test_vector_sum_compiles_to_221() -> None:
    # Rewritten from test_not_implemented_yet_is_reported by the plan's
    # ruling (milestone 3, Task 4): the sum milestone 2 refused compiles.
    src = wrap("F(V).=SEQ", "    W = V + V", "END", define=("VECTORS V,W",))
    lines = [
        line.split(";")[0].strip()
        for line in compile64(src).programs[0].ap1.splitlines()
    ]
    at = lines.index("TSR @*221")
    assert lines[at - 2] == "CLA PF,U->B1"
    assert lines[at - 1] == "CLA PF,U->B2"
    # then p.83's store template, after the SPF of a PF program
    assert lines[at + 1 : at + 3] == ["SPF @*END+1", "CLA W,U->B1"]


def test_1967_generates() -> None:
    src = wrap("F(W).=SEQ", "    RESULT = W", "END")
    (info,) = analyse_set(
        parse(src, Dialect.GENIE_1967)[0], Dialect.GENIE_1967
    )
    ap1 = generate_program(info)
    assert ap1.startswith("F ORG\n")
    assert ap1.endswith(" END\n")


SCALAR_SET = wrap(
    "H(Y).=SEQ",
    "    RESULT = Y+1.0",
    "END",
    "T(R1,R2,R3,R4,R5,W).=SEQ",
    "    R1 = W^2 - 2W",
    "    R2 = -W^2",
    "    R3 = |2 - W|",
    "    R4 = 20/5 + 3*2",
    "    R5 = H(W)",
    "END",
    define=("FUNCTION H", "INTEGER R4"),
)


def test_ap1_reassembles() -> None:
    cs = compile64(SCALAR_SET)
    sources = split_ap1(cs.ap1)
    assert len(sources) == len(cs.programs)
    for p, src in zip(cs.programs, sources, strict=True):
        assert src == p.ap1
        assert tuple(assemble(src).block()) == p.words


def test_scalar_programs_run() -> None:
    cs = compile64(SCALAR_SET)
    assert any("R4" in c and "unlike types" in c for c in cs.comments)
    s = GenieSpirel1964()
    load_all(s, cs)
    cells = s.take(6)
    m = s.machine
    m.mem[cells + 5] = float_word(3.0)
    halt = s.execute("T", [cells + k for k in range(6)])
    assert halt is Halt.HTR, m.halt_detail
    assert m.mem[cells] == float_word(3.0)
    assert m.mem[cells + 1] == float_word(9.0)
    assert m.mem[cells + 2] == float_word(1.0)
    assert m.mem[cells + 3] == float_word(304.0)
    assert m.mem[cells + 3] != int_to_word(304)
    assert m.mem[cells + 4] == float_word(4.0)


def test_value_of_reads_an_internal_scalar() -> None:
    cs = compile64(
        wrap("F(W).=SEQ", "    A = W + 1.5", "    RESULT = A", "END")
    )
    s = GenieSpirel1964()
    load_all(s, cs)
    halt = s.execute("F", [float_word(2.0)])  # one scalar: its value (p.80)
    assert halt is Halt.HTR, s.machine.halt_detail
    assert value_of(s, cs, "F", "A") == float_word(3.5)
    assert value_of(s, cs, "F", "←T7ST") == float_word(2.0)


def test_name_order_fields_hold_the_name_word() -> None:
    setu, opn, aux, im = name_order_fields("INT")
    word = setu << 48 | opn << 33 | aux << 27 | im << 24
    assert word == name_word("INT")


def test_prologue_k1_non_scalar() -> None:
    cs = compile64(
        wrap("V(Q).=SEQ", "    RESULT = 1.0", "END", define=("VECTOR Q",))
    )
    p = program(cs, "V")
    first = assemble("A ORG\n T7 STO B6,B6+1\n END\n").block()[0]
    assert p.words[0] == first
    assert p.words[1] == PROLOGUE_1
    assert p.words[2] == 0o01_40007_00_4100_77764  # SPF @B6-11
    assert list(p.words[p.end - 1 : p.end + 2]) == EPILOGUE


def test_single_fast_parameter_frame() -> None:
    # p.77: ←BGIN PF RPA,WTG END ... END TRA Z; no SAVE, no UNSAVE.
    cs = compile64(wrap("F(T5).=SEQ", "    RESULT = T5+1.0", "END"))
    p = program(cs, "F")
    assert fields(p.words[0]) == fields(0o47_21641_00_0001_00000)
    assert cc_target(p.words[0], 1) == p.end
    assert p.words[p.end - 1] == 0o01_01000_00_4000_00000
    assert "136" not in p.ap1
    assert "137" not in p.ap1
    s = GenieSpirel1964()
    load_all(s, cs)
    vt = s.lookup("F")
    assert vt is not None
    s.machine.a[5] = float_word(2.0)
    halt = s.call(vt)
    assert halt is Halt.HTR, s.machine.halt_detail
    assert s.machine.a[7] == float_word(3.0)


def run_fast(text: str, reg: int, value: float, **cells: float) -> int:
    """Run F, whose fast parameter is T<reg>; return T7 (its result).

    CELLS set F's internal scalars first.
    """
    cs = compile64(text)
    s = GenieSpirel1964()
    load_all(s, cs)
    p = program(cs, "F")
    symbols = assemble(p.ap1).symbols
    vt = s.lookup("F")
    assert vt is not None
    first = s.block(vt)[0]
    for name, x in cells.items():
        s.machine.mem[first + symbols[name].value - 1] = float_word(x)
    s.machine.a[reg] = float_word(value)
    halt = s.call(vt)
    assert halt is Halt.HTR, s.machine.halt_detail
    return s.machine.a[7]


def test_fast_parameter_register_is_not_a_preload() -> None:
    # B is mentioned twice, so it is preloaded; not into T6 (p.77, p.87).
    text = wrap(
        "F(T6).=SEQ",
        "    A = B*B + 1.0",
        "    RESULT = A + T6",
        "END",
    )
    assert run_fast(text, 6, 10.0, B=3.0) == float_word(20.0)


def test_fast_parameter_register_is_not_a_temporary() -> None:
    text = wrap(
        "F(T5).=SEQ",
        "    A = (B*C + D*E)*(G*H + P*Q)",
        "    RESULT = A + T5",
        "END",
    )
    cells = {"B": 1.0, "C": 2.0, "D": 3.0, "E": 4.0}
    cells |= {"G": 5.0, "H": 6.0, "P": 7.0, "Q": 8.0}
    got = run_fast(text, 5, 1000.0, **cells)
    assert got == float_word((2.0 + 12.0) * (30.0 + 56.0) + 1000.0)


def test_reference_word_right_after_a_fast_end() -> None:
    cs = compile64(
        wrap("F(T5).=SEQ", "    RESULT = G(T5)", "END", define=("FUNCTION G",))
    )
    p = program(cs, "F")
    g = assemble(p.ap1).symbols["G"].value
    assert g == p.end + 1
    assert p.refs == ((g, 1),)


def test_call_of_a_fast_parameter_program() -> None:
    # Ruled rewrite (the plan's Global Constraints, Task 7): a call of a
    # fast-parameter program passes the callee's own register, whose
    # value also goes to T7 (planner's call 77; reconstruction fast-call).
    text = wrap(
        "F(T5).=SEQ",
        "    RESULT = T5 + 1.0",
        "END",
        "K(W).=SEQ",
        "    T5 = W",
        "    RESULT = F(T5)",
        "END",
        define=("FUNCTION F",),
    )
    cs = compile64(text)
    s = GenieSpirel1964()
    install(s)
    load_all(s, cs)
    halt = s.execute("K", [float_word(2.5)])
    assert halt is Halt.HTR, s.machine.halt_detail
    assert s.machine.a[7] == float_word(3.5)  # RESULT, in T7 (p.78)
    other = text.replace("RESULT = F(T5)", "RESULT = F(W)")
    with pytest.raises(GenieError) as err:
        compile64(other)
    assert err.value.message == (
        "F's parameter is the fast register T5; pass T5 itself (1964 p.76)"
    )


def _orders(ap1: str) -> list[str]:
    """Return the AP1 orders of a program, without labels or comments."""
    out = []
    for line in ap1.splitlines()[1:]:
        code = line.split(";")[0]
        if code[:1].isspace():
            out.append(" ".join(code.split()))
        else:
            out.append(" ".join(code.split()[1:]))
    return out


def _contains(orders: list[str], run: list[str]) -> bool:
    return any(orders[k : k + len(run)] == run for k in range(len(orders)))


BOOLEAN_SET = wrap(
    "F(W).=SEQ",
    "    BOOLEANS P,Q,R1,R2,R3,R4,R5",
    "    INTEGERS I1,I2,I3,I4,I5,I6,I7,I8",
    "    P = TRUE",
    "    Q = FALSE",
    "    R1 = P+Q",
    "    R2 = P*Q",
    "    R3 = P-Q",
    "    R4 = P/Q",
    "    R5 = not P",
    "    I1 = 1 if R1, 0",
    "    I2 = 1 if R2, 0",
    "    I3 = 1 if R3, 0",
    "    I4 = 1 if R4, 0",
    "    I5 = 1 if R5, 0",
    "        SLN     +00004",
    "    I6 = 1 if SL^13, 0",
    "        ILN     +40000",
    "    I7 = 1 if IL^1, 0",
    "    I8 = 1 if NEO, 0",
    "END",
)


def test_boolean_templates() -> None:
    # 1964 p.84-85.
    orders = _orders(program(compile64(BOOLEAN_SET), "F").ap1)
    assert _contains(orders, ["CLA P", "ORU Q", "STO R1"])
    assert _contains(orders, ["CLA P", "AND Q", "STO R2"])
    assert _contains(orders, ["CLA P", "SYD Q", "ORU @77776", "STO R3"])
    assert _contains(orders, ["CLA P", "SYS Q", "AND @77777", "STO R4"])
    assert _contains(orders, ["CLA P", "-U ORU @77776", "STO R5"])
    # SL^k with a constant k: SP64 p.99 words 4-6.
    assert _contains(orders, ["CLA SL", "LRS @d2", "ORU @77776"])


def test_light_with_a_variable_power() -> None:
    orders = _orders(
        program(
            compile64(
                wrap(
                    "F(W).=SEQ",
                    "    INTEGER K",
                    "    K = 13",
                    "    RESULT = 1.0 if SL^K, 0.0",
                    "END",
                )
            ),
            "F",
        ).ap1
    )
    run = ["CLA K", "BUS @d15,U->R", "CLA SL", "LRS *R", "ORU @77776"]
    assert _contains(orders, run)


def test_booleans_and_lights_run() -> None:
    cs = compile64(BOOLEAN_SET)
    s = GenieSpirel1964()
    load_all(s, cs)
    halt = s.execute("F", [0])
    assert halt is Halt.HTR, s.machine.halt_detail
    got = [value_of(s, cs, "F", f"I{k}") for k in range(1, 9)]
    want = [1, 0, 1, 0, 0, 1, 1, 1]
    assert got == [int_to_word(v) for v in want]


def test_control_program_runs() -> None:
    cs = compile64((PROGRAMS / "demo-1964-control.genie").read_text())
    s = GenieSpirel1964()
    install(s)  # the demo ends with a PRINT (*212)
    load_all(s, cs)
    halt = s.execute("CTRL", [0])
    assert halt is Halt.HTR, s.machine.halt_detail

    def get(name: str) -> int:
        return value_of(s, cs, "CTRL", name)

    # The compound command is coded b, c, a, y (p.19).
    assert get("y") == float_word(31.0)
    assert get("a") == float_word(25.0)
    assert get("b") == int_to_word(6)
    assert get("c") == int_to_word(10)
    assert get("K") == float_word(2.0)
    assert get("SUM") == int_to_word(9)  # FOR with step -2
    assert get("T") == int_to_word(10)  # FOR B3
    assert get("N") == float_word(4.0)  # the jump to NEXT skips L = 3
    assert get("P") == float_word(1.0)  # the jump to SKIP is not taken
    assert get("Q") == float_word(2.0)


def test_control_program_loop_forms() -> None:
    # p.86-87: REPEAT is CLA incr; FAD-> param; TRA ←FORk+m, FAD-> for an
    # integer too (SUBR word 175), and a B register counted by 1 steps in
    # the TRA's AUX.  The test of an explicit integer increment is CLA
    # final; IF(NEG)SKP param (POS for a positive one, SUBR words 143-145).
    cs = compile64((PROGRAMS / "demo-1964-control.genie").read_text())
    ap1 = program(cs, "CTRL").ap1
    orders = _orders(ap1)
    assert _contains(orders, ["CLA -@d2", "FAD-> J", "TRA ←FOR1+2"])
    assert _contains(
        orders, ["STO J", "CLA @d1", "IF(NEG)SKP J", "TRA ←RPT1+3"]
    )
    assert "TRA ←FOR2+1,B3+1" in orders
    labels = [line.split()[0] for line in ap1.splitlines() if line[:1] == "←"]
    assert {"←FOR1", "←RPT1", "←FOR2", "←RPT2"} <= set(labels)


def test_for_with_a_computed_increment_runs() -> None:
    # The general form: the increment's sign picks the test.
    cs = compile64(
        wrap(
            "F(W).=SEQ",
            "    INTEGERS IX,N0,U1,U2,N1,N2",
            "    N0 = 0",
            "    U1 = 2",
            "    U2 = 0-3",
            "    N1 = 0",
            "    N2 = 0",
            "    FOR IX = 1,U1,7",
            "    N1 = N1+IX",
            "    REPEAT",
            "    FOR IX = 10,U2,1",
            "    N2 = N2+IX",
            "    REPEAT",
            "    FOR IX = 3,1,2",
            "    N0 = N0+1",
            "    REPEAT",
            "END",
        )
    )
    s = GenieSpirel1964()
    load_all(s, cs)
    halt = s.execute("F", [0])
    assert halt is Halt.HTR, s.machine.halt_detail
    assert value_of(s, cs, "F", "N1") == int_to_word(1 + 3 + 5 + 7)
    assert value_of(s, cs, "F", "N2") == int_to_word(10 + 7 + 4 + 1)
    assert value_of(s, cs, "F", "N0") == int_to_word(0)  # no pass


def test_predicates_and_conditional_execute_run() -> None:
    cs = compile64(
        wrap(
            "F(W).=SEQ",
            "    INTEGERS I1,I2,I3,I4,I5,I6,K",
            "    A = 2.0",
            "    I1 = 1 if A = 2.0 and A < 3.0, 0",
            "    I2 = 1 if A /= 2.0 or A !< 3.0, 0",
            "    I3 = 1 if A <= 2.0, 0",
            "    I4 = 1 if A !<= 1.5, 0",
            "    I5 = 1 if A < 1.0 or A = 2.0 and A !< 2.0, 0",
            "    K = 3",
            "    EXECUTE G(K) if K < 2, H(K) if K = 3, G(K)",
            "    I6 = 1 if K = 3, 0",
            "END",
            "G(N).=SEQ",
            "    RESULT = 1.0",
            "END",
            "H(N).=SEQ",
            "    RESULT = 2.0",
            "END",
            define=("FUNCTIONS G,H",),
        )
    )
    s = GenieSpirel1964()
    load_all(s, cs)
    halt = s.execute("F", [0])
    assert halt is Halt.HTR, s.machine.halt_detail
    got = [value_of(s, cs, "F", f"I{k}") for k in range(1, 7)]
    assert got == [int_to_word(v) for v in (1, 0, 1, 1, 1, 1)]
    assert s.machine.a[7] == float_word(2.0)  # H's result


def test_numbers_and_bcd_words() -> None:
    cs = compile64(
        wrap(
            "F(W).=SEQ",
            "    CC = #ARND",
            "CONST NUMBERS 36.5, -2.8, 6, +774777",
            "MESS1 BCD TEMPUS FUGIT",
            "ARND RESULT = W",
            "END",
        )
    )
    p = program(cs, "F")
    symbols = assemble(p.ap1).symbols
    const = symbols["CONST"].value
    assert p.words[const - 1 : const + 3] == (
        float_word(36.5),
        float_word(-2.8),
        int_to_word(6),
        0o774777,
    )
    mess = symbols["MESS1"].value
    text = assemble("A ORG\n BCD TEMPUS FUGIT\n END\n").block()
    assert p.words[mess - 1 : mess + 1] == tuple(text)
    assert symbols["ARND"].value == mess + 2
    s = GenieSpirel1964()
    load_all(s, cs)
    halt = s.execute("F", [float_word(5.0)])
    assert halt is Halt.HTR, s.machine.halt_detail
    assert s.machine.a[7] == float_word(5.0)


def test_ap2_uses_let_opcodes() -> None:
    cs = compile64(
        wrap(
            "F(W).=SEQ",
            "    LET #LIGHT=+42004",
            "        LIGHT   +40000",
            "    RESULT = W",
            "END",
        )
    )
    p = program(cs, "F")
    assert "LIGHT EQU 42004" in p.ap1
    assert 0o01_42004_00_0000_40000 in p.words  # a code has no @ of its own


def test_unknown_statement_names_its_type() -> None:
    (info,) = analyse_set(
        parse(wrap("F(W).=SEQ", "    RESULT = W", "END"), Dialect.GENIE_1964)[
            0
        ],
        Dialect.GENIE_1964,
    )

    @dataclasses.dataclass(frozen=True)
    class Odd:
        line: int = 1
        label: str = ""

    info.body.append(Odd())  # type: ignore[arg-type]
    with pytest.raises(GenieError, match="not implemented yet: Odd"):
        generate(info, Dialect.GENIE_1964)


def test_generator_1964_overrides_every_hook() -> None:
    for name in codegen.HOOKS:
        assert getattr(Generator1964, name) is not getattr(
            codegen.Generator, name
        ), name
    assert Generator1964.accumulator == 0o240

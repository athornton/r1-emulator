"""Tests for 1964 GENIE code generation: frame, expressions, calls, files."""

from __future__ import annotations

import dataclasses

import pytest

from r1_emulator.asm import assemble, name_word
from r1_emulator.cpu import Halt
from r1_emulator.genie import Dialect, GenieError
from r1_emulator.genie.codegen64 import name_order_fields
from r1_emulator.genie.compiler import compile_source, split_ap1
from r1_emulator.genie.dialect import NOT_YET_1967
from r1_emulator.genie.objfile import CompiledProgram, dumps, loads
from r1_emulator.spirel import GenieSpirel1964
from r1_emulator.word import float_word, int_to_word

from .support.genie import compile64, fields, load_all, program, value_of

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
    plain = [dataclasses.replace(p, ap1="") for p in cs.programs]
    assert loads(dumps(cs.programs)) == plain
    extra = [
        CompiledProgram("P", (1, 2, 3), 2, (), fixed=0o247),
        CompiledProgram("Q", (4, 5, 6, 7), 1, ((3, 1), (4, 1))),
    ]
    assert loads(dumps(extra)) == extra
    assert program(cs, "F").refs == ((program(cs, "F").end + 3, 2),)


def test_inv_and_tran_are_milestone_2() -> None:
    for line in ("    EXECUTE INV(A)", "    B = TRAN(A)"):
        src = wrap("F(W).=SEQ", line, "END", define=("MATRICES A,B",))
        with pytest.raises(GenieError, match="milestone 2"):
            compile64(src)


def test_not_implemented_yet_is_reported() -> None:
    src = wrap("F(W).=SEQ", "    A = 1.0 if W < 2.0, 3.0", "END")
    with pytest.raises(GenieError, match="not implemented yet"):
        compile64(src)


def test_1967_is_not_yet() -> None:
    with pytest.raises(GenieError, match="1967"):
        compile_source(
            wrap("F(W).=SEQ", "    RESULT = W", "END"), Dialect.GENIE_1967
        )
    assert NOT_YET_1967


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


def test_call_of_a_fast_parameter_program_is_not_yet() -> None:
    text = wrap(
        "F(T5).=SEQ",
        "    RESULT = T5 + 1.0",
        "END",
        "K(W).=SEQ",
        "    RESULT = F(W)",
        "END",
        define=("FUNCTION F",),
    )
    with pytest.raises(GenieError, match=r"not implemented yet: .*fast"):
        compile64(text)

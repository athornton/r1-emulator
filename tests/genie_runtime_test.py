"""Tests for the 1964 GENIE runtime stand-ins, scalar I/O and run tapes."""

from __future__ import annotations

import math

import pytest

from r1_emulator.cpu import Halt
from r1_emulator.devices import flex_frames
from r1_emulator.genie.analyse import FALSE_WORD, TRUE_WORD
from r1_emulator.genie.compiler import CompiledSet
from r1_emulator.genie.library import Shape
from r1_emulator.genie.run import RunResult, run_1964
from r1_emulator.genie.runtime64 import (
    STAND_INS,
    format_lines,
    format_number,
    install,
)
from r1_emulator.spirel import (
    SPIREL_ENTRY,
    GenieSpirel1964,
    name_word,
    run_tape,
)
from r1_emulator.word import (
    SHORT_MASK,
    float_value,
    float_word,
    int_to_word,
    mant_to_int,
)

from .support.genie import assert_printout, compile64, value_of

CR = 0o24


def wrap(*lines: str, define: tuple[str, ...] = ()) -> str:
    """Return a definition set holding LINES."""
    head = ["    DEFINE", *(f"    {d}" for d in define)]
    return "\n".join([*head, *lines, "    DEFINE", "LEAVE", ""])


def run(
    *body: str,
    data: str = "",
    define: tuple[str, ...] = (),
    data_frames: tuple[int, ...] = (),
) -> tuple[CompiledSet, RunResult]:
    """Compile program TP(DUMMY) with BODY and run it from the run tape."""
    cs = compile64(wrap("TP(DUMMY).=SEQ", *body, "END", define=define))
    return cs, run_1964(cs.programs, data=data, data_frames=data_frames)


def ok(result: RunResult) -> None:
    assert result.halt is Halt.HTR, result.detail
    assert result.detail == ""


def test_flex_frames() -> None:
    assert flex_frames("A,1\n") == [0o76, 0o74, 0o40, 0o37, 0o76, 0o01, 0o24]
    assert flex_frames("-69.e-1\n") == [
        0o76,
        0o21,
        0o06,
        0o11,
        0o37,
        0o44,
        0o21,
        0o01,
        0o24,
    ]
    with pytest.raises(ValueError, match="no Flexowriter code for ';'"):
        flex_frames("1;")


def test_format_number() -> None:
    assert format_number(float_word(46.9)) == "+4.690000000000e+01"
    assert format_number(int_to_word(-5391)) == "-5391"
    assert format_number(TRUE_WORD) == "-0"
    assert format_number(float_word(-6.9)) == "-6.900000000000e+00"
    assert format_number(int_to_word(65)) == "+65"


def test_format_lines() -> None:
    assert format_lines("K", Shape.SCALAR, [[int_to_word(65)]]) == [
        "K     +65"
    ]
    assert format_lines("V", Shape.VECTOR, None) == ["V"]
    lines = format_lines(
        "V", Shape.VECTOR, [[int_to_word(k) for k in range(1, 7)]]
    )
    assert lines[0] == "V"
    assert lines[1].startswith("    1 ")
    assert lines[1].split() == ["1", "+1", "+2", "+3", "+4", "+5"]
    assert lines[2].split() == ["6", "+6"]
    lines = format_lines(
        "M", Shape.MATRIX, [[int_to_word(1)], [int_to_word(2)]]
    )
    assert lines == ["M", "  1,1 " + f"{'+1':>19}", "  2,1 " + f"{'+2':>19}"]


def test_data_reads_the_p31_examples() -> None:
    cs, result = run(
        "    INTEGERS M,N",
        "    DATA M,A,B,N,C",
        data="328\n46.9\n.469e2\n-5391\n-69.e-1\n",
    )
    ok(result)
    s = result.spirel
    assert value_of(s, cs, "TP", "M") == int_to_word(328)
    assert value_of(s, cs, "TP", "A") == float_word(46.9)
    assert value_of(s, cs, "TP", "B") == float_word(46.9)
    assert value_of(s, cs, "TP", "N") == int_to_word(-5391)
    assert value_of(s, cs, "TP", "C") == float_word(-6.9)
    for data in ("1,2\t3\n", "1, 2,  3\n"):
        cs, result = run("    INTEGERS K,L,M", "    DATA K,L,M", data=data)
        ok(result)
        got = [value_of(result.spirel, cs, "TP", n) for n in "KLM"]
        assert got == [int_to_word(k) for k in (1, 2, 3)]


def test_data_tape_errors_stop_the_run() -> None:
    _, result = run("    INTEGERS K,L", "    DATA K,L", data="7\n")
    assert result.halt is Halt.HANG
    assert result.detail.startswith("GENIE:")
    _, result = run("    INTEGER K", "    DATA K", data="40000\n")
    assert result.halt is Halt.HANG
    assert result.detail.startswith("GENIE:")
    _, result = run("    DATA A", data="1e400\n")  # beyond a Python float
    assert result.halt is Halt.HANG
    assert result.detail == "GENIE: DATA: 1e400 is too large"
    cs = compile64(wrap("TP(DUMMY).=SEQ", "    DATA A", "END"))
    with pytest.raises(ValueError, match="no Flexowriter code"):
        run_1964(cs.programs, data="1;\n")


def test_leftover_data_is_not_read() -> None:
    cs, result = run("    DATA A", data="1.5\n2.5\n")
    ok(result)
    assert value_of(result.spirel, cs, "TP", "A") == float_word(1.5)
    assert result.unread_data


def test_all_data_read() -> None:
    _, result = run("    DATA A", data="1.5\n")
    ok(result)
    assert not result.unread_data
    _, result = run("    A = 1.0")
    ok(result)
    assert not result.unread_data


FUNCTIONS = ("SIN", "COS", "SQR", "EXP", "LOG", "ATAN", "TAN", "COT")


def test_library_functions() -> None:
    names = [f"F{k}" for k in range(1, 9)]
    cs, result = run(
        *(f"    {n} = {f}(0.5)" for n, f in zip(names, FUNCTIONS, strict=True))
    )
    ok(result)
    want = [
        math.sin(0.5),
        math.cos(0.5),
        math.sqrt(0.5),
        math.exp(0.5),
        math.log(0.5),
        math.atan(0.5),
        math.tan(0.5),
        1 / math.tan(0.5),
    ]
    for n, w in zip(names, want, strict=True):
        got = float_value(value_of(result.spirel, cs, "TP", n))
        assert math.isclose(got, w, rel_tol=1e-12), n
    _, result = run("    A = SQR(-1.0)")
    assert result.halt is Halt.HANG
    assert result.detail == "GENIE: SQR of a negative number"


def test_powers() -> None:
    cs, result = run(
        "    INTEGERS K,L,M",
        "    K = 2^10",
        "    L = 2^(-1)",
        "    M = (-3)^(-2)",
        "    A = 2.0^0.5",
    )
    ok(result)
    s = result.spirel
    assert value_of(s, cs, "TP", "K") == int_to_word(1024)
    assert value_of(s, cs, "TP", "L") == int_to_word(0)
    assert value_of(s, cs, "TP", "M") == int_to_word(0)
    root = float_value(value_of(s, cs, "TP", "A"))
    # Near 1.4 a base-256 mantissa keeps 40 bits: 2^-40 is about 1e-12.
    assert math.isclose(root, math.sqrt(2.0), rel_tol=1e-11)
    _, result = run("    A = (-2.0)^0.5")
    assert result.halt is Halt.HANG
    assert result.detail.startswith("GENIE:")


def test_fix_and_even() -> None:
    cs, result = run(
        "    INTEGERS K,L,M",
        "    BOOLEANS P,Q",
        "    K = FIX(2.5)",
        "    L = FIX(-2.5)",
        "    M = FIX(2.4)",
        "    P = EVEN(4)",
        "    Q = EVEN(3)",
    )
    ok(result)
    s = result.spirel
    got = [mant_to_int(value_of(s, cs, "TP", n)) for n in "KLM"]
    assert got == [3, -3, 2]
    assert value_of(s, cs, "TP", "P") == TRUE_WORD
    assert value_of(s, cs, "TP", "Q") == FALSE_WORD


def test_control_prints_bcd() -> None:
    _, result = run(
        "    EXECUTE CONTROL(2,+4010,0,MESS1)",
        "    CC = #END",
        "MESS1 BCD TEMPUS FUGIT",
    )
    ok(result)
    assert result.printer == ["TEMPUS FUGIT"]


def test_print_and_sl14_monitoring() -> None:
    _, result = run(
        "    INTEGER K",
        "    K = 65",
        "    A = 4.0",
        "    PRINT K,A",
    )
    ok(result)
    assert result.printer == ["K     +65", "A     +4.000000000000e+00"]
    _, result = run(
        "        SLN     +00002",
        "    DATA A",
        "        SLF     +00002",
        data="1.0\n",
    )
    ok(result)
    assert result.printer == []
    _, result = run("    DATA A", data="1.0\n")
    ok(result)
    assert result.printer == ["DATA A"]


def test_punch_then_read_round_trip() -> None:
    _, first = run("    KEEP = 17", "    PUNCH KEEP", define=("INTEGER KEEP",))
    ok(first)
    frames = first.punch
    assert frames[0] == CR
    assert "".join(str(d) for d in frames[1:19]) == "000010040000000000"
    assert frames[19] == CR
    word = name_word("KEEP") >> 24
    assert frames[20:25] == [word >> 6 * (4 - k) & 0o77 for k in range(5)]
    assert frames[25] == CR
    value = 0
    for frame in frames[26:35]:
        value = value << 6 | frame
    assert value == int_to_word(17)
    assert frames[35] == 4  # no tag (SP64 p.31)
    checksum = 0
    for frame in frames[36:45]:
        checksum = checksum << 6 | frame
    assert checksum == (value >> 27) + (value & (1 << 27) - 1) + 4
    assert len(frames) == 45
    _, second = run(
        "    KEEP = 0",
        "    READ KEEP",
        "    PRINT KEEP",
        define=("INTEGER KEEP",),
        data_frames=tuple(frames),
    )
    ok(second)
    assert second.printer == ["KEEP  +17"]


def test_read_refuses_a_bad_checksum() -> None:
    _, first = run("    KEEP = 17", "    PUNCH KEEP", define=("INTEGER KEEP",))
    frames = list(first.punch)
    frames[-1] ^= 1
    _, second = run(
        "    READ KEEP", define=("INTEGER KEEP",), data_frames=tuple(frames)
    )
    assert second.halt is Halt.HANG
    assert "checksum" in second.detail


def test_stand_ins_are_listed() -> None:
    assert set(STAND_INS) == {
        0o172,
        0o174,
        0o200,
        0o201,
        0o202,
        0o203,
        0o204,
        0o205,
        0o206,
        0o207,
        0o210,
        0o211,
        0o212,
        0o213,
        0o214,
        0o215,
        0o216,
        0o217,
        0o220,
        0o221,
        0o222,
        0o223,
        0o224,
        0o225,
        0o226,
        0o227,
        0o230,
        0o231,
    }
    assert all(st.source for st in STAND_INS.values())
    assert all(n == st.number for n, st in STAND_INS.items())
    s = GenieSpirel1964()
    install(s)
    names = s.stand_in_names()
    assert "*172" in names
    assert "trampoline" in names
    assert {f"*{n:o}" for n in STAND_INS} <= set(names)


def test_smblz_and_cntxt_return() -> None:
    # They were stand-ins that halted until milestone 4 built them
    # (planner's call 121); tests/genie_utilities64_test.py tests them.
    for number in (0o172, 0o174):
        s = GenieSpirel1964()
        install(s)
        assert s.call(number) is Halt.HTR
        assert s.machine.halt_detail == ""


def test_io_reaches_parameters_and_constants() -> None:
    cs = compile64(
        wrap(
            "PP(A,B).=SEQ",
            "    LET HALF=0.5",
            "    DATA B",
            "    PRINT A,B,HALF",
            "END",
            "TP(DUMMY).=SEQ",
            "    AA = 2.0",
            "    EXECUTE PP(AA,BB)",
            "    PRINT DUMMY,BB",
            "END",
            define=("FUNCTION PP",),
        )
    )
    result = run_1964(cs.programs, data="3.5\n")
    ok(result)
    assert result.printer == [
        "DATA B",
        "A     +2.000000000000e+00",
        "B     +3.500000000000e+00",
        "HALF  +5.000000000000e-01",
        "DUMMY +0",
        "BB    +3.500000000000e+00",
    ]


def test_parameter_words_carry_every_inflection() -> None:
    # The last hexad's low bits are the IM field: C (42) sets |..|, G
    # (46) sets @ and |..|, a blank (25) sets @ and -.
    _, result = run(
        "    ALPHC = 1.0",
        "    ALPHG = 2.0",
        "    AL = 3.0",
        "    PRINT ALPHC,ALPHG,AL",
    )
    ok(result)
    assert [line.split()[0] for line in result.printer] == [
        "ALPHC",
        "ALPHG",
        "AL",
    ]


def test_run_tape_name_hexads_may_be_case_codes() -> None:
    # Printer codes 74 and 76 are characters in a hexad name, not
    # Flexowriter case shifts (BMO Table 1 against Table 2).
    s = GenieSpirel1964()
    install(s)
    m = s.machine
    name = "A↑"  # ↑ is printer code 74
    word = name_word(name) >> 24
    assert word >> 18 & 0o77 == 0o74
    vt = s.define(name)
    first = s.take(1)
    m.mem[first] = 0o07_01000_00_4200_00000  # T7 TRA @PF
    m.mem[vt] = first
    m.reader.mount(run_tape(name, activate_stex=False))
    m.start(SPIREL_ENTRY)
    assert m.run(1000) is Halt.HTR, m.halt_detail
    assert m.halt_detail == ""


def test_overflows_stop_the_run() -> None:
    for body in (("    A = EXP(1000.0)",), ("    INTEGER K", "    K = 2^60")):
        _, result = run(*body)
        assert result.halt is Halt.HANG
        assert result.detail.startswith("GENIE:")


# ------------------------------------------------------- non-scalars


def test_vspace_inside_stex_domain() -> None:
    _, result = run("    EXECUTE VSPACE(V,3)", define=("VECTOR V",))
    ok(result)
    s = result.spirel
    m = s.machine
    vt = s.lookup("V")
    assert vt is not None
    first, n = s.block(vt)
    assert n == 3
    assert m.mem[0o101] <= first - 1
    assert first + n <= m.mem[0o102]
    assert m.mem[first - 1] & SHORT_MASK == vt  # STEX's back-reference
    assert [m.mem[first + k] for k in range(n)] == [0, 0, 0]


def _vector(s: GenieSpirel1964, name: str) -> list[float]:
    vt = s.lookup(name)
    assert vt is not None
    first, n = s.block(vt)
    return [float_value(s.machine.mem[first + k]) for k in range(n)]


def test_vector_operations_run() -> None:
    _, result = run(
        "    INTEGERS K,N",
        "    DATA A",
        "    N = LENGTH(A)",
        "    EXECUTE VSPACE(B,N)",
        "    FOR K = 1,1,N",
        "    B_(N+1-K) = A_K + 0.5",
        "    REPEAT",
        "    D = A * B",
        "    C = B",
        "    E = 3.0 C",
        "    A = A * 2.0",
        "    PRINT N,D,C,E",
        define=("VECTORS A,B,C,E",),
        data="3, 1.0, 2.0, 4.0\n",
    )
    ok(result)
    s = result.spirel
    assert _vector(s, "B") == [4.5, 2.5, 1.5]
    assert _vector(s, "C") == [4.5, 2.5, 1.5]
    assert _vector(s, "E") == [13.5, 7.5, 4.5]
    assert _vector(s, "A") == [2.0, 4.0, 8.0]
    assert result.printer[:3] == [
        "DATA A",
        "N     +3",
        "D     +1.550000000000e+01",
    ]
    assert result.printer[3:] == format_lines(
        "C", Shape.VECTOR, [[float_word(x) for x in (4.5, 2.5, 1.5)]]
    ) + format_lines(
        "E", Shape.VECTOR, [[float_word(x) for x in (13.5, 7.5, 4.5)]]
    )
    # U* (240) is null after the stores: each moved its block to a name.
    assert s.machine.mem[0o240] == 0


def test_matrix_space_elements_and_print() -> None:
    _, result = run(
        "    INTEGERS K,L,NR,NC",
        "    EXECUTE MSPACE(M,2,3)",
        "    NR = ROW(M), NC = COL(M)",
        "    FOR K = 1,1,NR",
        "    FOR L = 1,1,NC",
        "    M_(K,L) = 10 K + L",
        "    REPEAT",
        "    REPEAT",
        "    PRINT NR,NC,M",
        define=("MATRIX M",),
    )
    ok(result)
    assert result.printer == [
        "NR    +2",
        "NC    +3",
        *format_lines(
            "M",
            Shape.MATRIX,
            [[int_to_word(10 * i + j) for j in (1, 2, 3)] for i in (1, 2)],
        ),
    ]


def test_data_of_a_matrix_that_exists() -> None:
    _, result = run(
        "    EXECUTE MSPACE(M,1,1)",
        "    DATA M",
        "    PRINT M",
        define=("MATRIX M",),
        data="2, 2, 1.0, 2.0, 3.0, 4.0\n",
    )
    ok(result)
    assert result.printer == [
        "DATA M",
        *format_lines(
            "M",
            Shape.MATRIX,
            [
                [float_word(1.0), float_word(2.0)],
                [float_word(3.0), float_word(4.0)],
            ],
        ),
    ]


def test_vector_errors_stop_the_run() -> None:
    for body, data, message in (
        (("    D = A * B",), "", "GENIE: *223: a null vector"),
        (
            ("    DATA A,B", "    D = A * B"),
            "2, 1.0, 2.0\n3, 1.0, 2.0, 3.0\n",
            "GENIE: *223: vectors of lengths 2 and 3",
        ),
        (("    DATA A",), "-1, 2.0\n", "GENIE: DATA A: the length -1"),
    ):
        _, result = run(*body, define=("VECTORS A,B",), data=data)
        assert result.halt is Halt.HANG
        assert result.detail.startswith(message), result.detail


def test_data_of_a_declared_matrix_not_yet_made() -> None:
    # Review fix 1: DATA of a MATRIX reads m, n and the rows (p.31-32)
    # though its codeword is still null.
    _, result = run(
        "    DATA P,M,Q",
        "    PRINT M",
        define=("MATRIX M",),
        data="1.5\n2, 2, 1.0, 2.0, 3.0, 4.0\n2.5\n",
    )
    ok(result)
    assert result.printer == [
        "DATA P",
        "DATA M",
        "DATA Q",
        *format_lines(
            "M",
            Shape.MATRIX,
            [
                [float_word(1.0), float_word(2.0)],
                [float_word(3.0), float_word(4.0)],
            ],
        ),
    ]


def _active_words(s: GenieSpirel1964) -> int:
    """Return the words of STEX's domain not counted free in (100)."""
    mem = s.machine.mem
    return mem[0o102] - mem[0o101] - (mem[0o100] >> 39 & SHORT_MASK)


def test_recreating_a_matrix_frees_its_rows() -> None:
    # Review fix 2: a matrix's codeword has the a-bit, so STEX frees its
    # rows with it and its reorganizations keep the rows' back-references.
    for body in (
        ("    EXECUTE MSPACE(M,10,10)",),
        ("    M = 2.0 N",),
    ):
        _, result = run(
            "    INTEGER K",
            "    EXECUTE MSPACE(N,10,10)",
            "    FOR K = 1,1,400",
            *body,
            "    REPEAT",
            "    PRINT K",
            define=("MATRICES M,N",),
        )
        ok(result)
        assert result.printer[-1] == "K     +401"


def test_data_into_an_existing_matrix_frees_its_rows() -> None:
    _, once = run(
        "    EXECUTE MSPACE(M,2,2)",
        define=("MATRIX M",),
    )
    _, again = run(
        "    EXECUTE MSPACE(M,2,2)",
        "    DATA M",
        define=("MATRIX M",),
        data="2, 2, 1.0, 2.0, 3.0, 4.0\n",
    )
    ok(once)
    ok(again)
    # The second matrix's 3 blocks are all that is active: the first's
    # row blocks were given back with its codeword block.
    assert _active_words(once.spirel) == 9
    assert _active_words(again.spirel) == 9


def test_data_keeps_the_case_across_items() -> None:
    # The comma is typed in upper case, so the shift before it holds for
    # the next item: "(" is not read as the lower-case digit of its code.
    _, result = run("    INTEGERS M,N", "    DATA M,N", data="1,(\n")
    assert result.halt is Halt.HANG
    assert result.detail.startswith("GENIE: DATA:")
    cs, result = run("    INTEGERS M,N", "    DATA M,N", data="1,2\n")
    ok(result)
    s = result.spirel
    assert value_of(s, cs, "TP", "M") == int_to_word(1)
    assert value_of(s, cs, "TP", "N") == int_to_word(2)


def test_assert_printout_tolerance() -> None:
    assert_printout(
        ["X     +8.000000000000e+00"], ["X     +7.999999999998e+00"]
    )
    with pytest.raises(AssertionError):
        assert_printout(
            ["X     +8.000000000000e+00"], ["X     +7.999999999000e+00"]
        )

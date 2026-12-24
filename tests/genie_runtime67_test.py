"""Tests for the 1967 library stand-ins, scalar I/O and `run_1967`."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from r1_emulator.asm import assemble, name_word
from r1_emulator.cpu import Halt, Machine
from r1_emulator.devices import FLEX_CR, flex_frames
from r1_emulator.genie import GenieError
from r1_emulator.genie.analyse import FALSE_WORD, TRUE_WORD
from r1_emulator.genie.compiler import CompiledSet
from r1_emulator.genie.library import Shape
from r1_emulator.genie.run import RunResult, run_1967
from r1_emulator.genie.runtime import format_number
from r1_emulator.genie.runtime67 import (
    STAND_INS_67,
    format_print_1967,
    install67,
)
from r1_emulator.spirel import Spirel1968, program_codeword
from r1_emulator.word import SHORT_MASK, float_value, float_word, int_to_word

from .support.genie import assert_printout, compile67, program

PROGRAMS = Path(__file__).parent.parent / "programs" / "genie"
_NAME_BITS = ((1 << 30) - 1) << 24


def wrap(*lines: str, define: tuple[str, ...] = ()) -> str:
    """Return a 1967 definition set holding LINES."""
    head = ["    DEFINE", *(f"    {d}" for d in define)]
    return "\n".join([*head, *lines, "    DEFINE", "LEAVE", ""])


def run(
    *body: str,
    data: str = "",
    define: tuple[str, ...] = (),
    data_frames: tuple[int, ...] = (),
) -> tuple[CompiledSet, RunResult[Spirel1968]]:
    """Compile program TP(Z) with BODY and run it from the run tape."""
    cs = compile67(wrap("TP(Z).=SEQ", *body, "END", define=define))
    return cs, run_1967(cs.programs, data=data, data_frames=data_frames)


def ok(result: RunResult[Spirel1968]) -> None:
    assert result.halt is Halt.HTR, result.detail
    assert result.detail == ""


def scalars(*items: tuple[str, int]) -> list[str]:
    """Return format_print_1967's lines for scalar (name, word) ITEMS."""
    return format_print_1967([(n, Shape.SCALAR, [[w]]) for n, w in items])


def test_scalars_driver() -> None:
    cs = compile67((PROGRAMS / "1967-scalars-driver.genie").read_text())
    data = (PROGRAMS / "1967-scalars.data").read_text()
    result = run_1967(cs.programs, data=data)
    ok(result)
    assert not result.unread_data
    want = scalars(
        ("A", float_word(2.0)),
        ("SQ", float_word(math.sqrt(2.0))),
        ("EX", float_word(math.e)),
        ("FX", int_to_word(-3)),
        ("KINV", int_to_word(0)),
        ("ONE", int_to_word(1)),
        ("MONE", int_to_word(-1)),
        ("P", float_word(8.0)),
    )
    assert len(want) == 2
    assert_printout(result.printer, ["DATA A", "DATA K", *want])


def test_print_four_scalars_per_line() -> None:
    k, a = ("K", int_to_word(65)), ("A", float_word(4.0))
    assert scalars(k, a) == [
        "K     +65" + " " * 18 + "A     +4.000000000000e+00"
    ]
    five = scalars(k, a, k, a, k)
    assert len(five) == 2
    assert five[1] == "K     +65"
    vector = ("V", Shape.VECTOR, [[int_to_word(1), int_to_word(2)]])
    lines = format_print_1967(
        [
            (*k[:1], Shape.SCALAR, [[k[1]]]),
            vector,
            (a[0], Shape.SCALAR, [[a[1]]]),
        ]
    )
    assert lines == [
        "K     +65",
        "V",
        f"{1:>5o} {'+1':>19} {'+2':>19}",
        "A     +4.000000000000e+00",
    ]


def test_register_names_print_by_their_names() -> None:
    # PRINT and DATA show a name in its AP1 spelling (planner's calls 9 and
    # 31), but a private name that is a register name, I. X. PF. in AP1
    # (call 42), as its name, I X PF (1967 p.39; call 117).
    _, result = run(
        "    INTEGERS I,K",
        "    DATA X",
        "    I = 4, PF = 1.5",
        "    PRINT I,X,PF,K",
        data="2.5\n",
    )
    ok(result)
    assert_printout(
        result.printer,
        [
            "DATA X",
            *scalars(
                ("I", int_to_word(4)),
                ("X", float_word(2.5)),
                ("PF", float_word(1.5)),
                ("K", int_to_word(0)),
            ),
        ],
    )


def test_domain_errors_print_and_continue() -> None:
    # Review Focus 5: LIB67 p.4 gives SQR of a negative number "result =
    # 0 and prints error message"; LOG of a number <= 0 gives "result =
    # argument".  The run goes on (planner's call 32).
    _, result = run(
        "    A = SQR(-4.0)",
        "    PRINT A",
        "    B = LOG(-2.0)",
        "    PRINT B",
        "    C = LOG(0.0)",
        "    PRINT C",
    )
    ok(result)
    assert result.printer == [
        "ERROR IN SQR ARGUMENT -4.000000000000e+00",
        "A     +0",
        "ERROR IN LOG ARGUMENT -2.000000000000e+00",
        "B     -2.000000000000e+00",
        "ERROR IN LOG ARGUMENT +0",
        "C     +0",
    ]


def call(
    s: Spirel1968, name: str, *, t7: int = 0, u: int = 0, r: int = 0
) -> Machine:
    """Enter stand-in NAME with T7, U and R set; check it returns via PF."""
    m = s.machine
    m.a[7], m.a[1], m.r, m.b[7] = t7, u, r, 0o1234
    STAND_INS_67[name].routine(s, m)
    assert m.halt is not Halt.HANG, m.halt_detail
    assert m.b[0] == 0o1234
    assert m.a[7] == m.a[1]
    return m


@pytest.mark.parametrize(
    ("name", "x", "want", "error"),
    [
        ("EXP", 171.0, math.exp(170.0), True),
        ("EXP", -171.0, 0.0, False),
        ("ASIN", 1.5, 0.0, True),
        ("ACOSH", 0.5, 0.0, True),
        ("ATANH", 1.0, 0.0, True),
        ("SINH", -171.0, -math.sinh(170.0), True),
        ("TANH", 171.0, 1.0, False),
        ("LOG10", -1.0, 0.0, True),
        ("GAMMA", -2.0, 0.0, True),
        ("GAMMA", 5.0, 24.0, False),
        ("LGAMM", -1.0, 0.0, True),
        ("TAN", 2.0**47, 0.0, True),
        ("COT", 0.0, 0.0, True),
        ("ATAN", 1.0, math.atan(1.0), False),
    ],
)
def test_elementary_domains(
    name: str, x: float, want: float, *, error: bool
) -> None:
    # LIB67 p.4-5 and the routine pages (p.65, p.151).
    s = Spirel1968()
    m = call(s, name, t7=float_word(x))
    assert math.isclose(float_value(m.a[1]), want, rel_tol=1e-11)
    argument = format_number(float_word(x))
    lines = [f"ERROR IN {name} ARGUMENT {argument}"] if error else []
    assert m.printer.lines == lines


def test_sin_leaves_cos_in_r() -> None:
    # LIB67 p.144: SIN's result in U and T7, COS(A) in R; COS is the
    # mirror (p.63; planner's call 24).  Called by TSR through a
    # reference word, as compiled code calls it.
    for name, value, other in [
        ("SIN", math.sin(0.5), math.cos(0.5)),
        ("COS", math.cos(0.5), math.sin(0.5)),
    ]:
        s = Spirel1968()
        install67(s)
        m = s.machine
        ap1 = (
            f" ORG\n{name} REF *{name}\n TSR *{name}\n STO CU\n"
            " R STO CR\n OCT 0\nCU OCT 0\nCR OCT 0\n END\n"
        )
        assembled = assemble(ap1)
        first = s.load_program(
            "PD", assembled.block(), prefix=[assembled.words[0]]
        )
        m.a[7] = float_word(0.5)
        m.start(first)
        assert m.run(100) is Halt.HTR, m.halt_detail
        assert m.mem[first + 4] == m.a[7] == float_word(value), name
        assert m.mem[first + 5] == float_word(other), name


def test_fix_float_even_odd() -> None:
    # LIB67 p.88, p.90, p.83, p.126; planner's call 62.
    s = Spirel1968()
    cases = [
        ("FIX", float_word(-2.5), int_to_word(-3)),
        ("FIX", float_word(2.4), int_to_word(2)),
        ("FIX", float_word(16383.5), int_to_word(0)),
        ("FLOAT", int_to_word(7), float_word(7.0)),
        ("FLOAT", float_word(1.5), float_word(1.5)),
        ("EVEN", int_to_word(4), TRUE_WORD),
        ("ODD", int_to_word(4), FALSE_WORD),
        ("ODD", int_to_word(-3), TRUE_WORD),
    ]
    for name, arg, want in cases:
        assert call(s, name, t7=arg).a[1] == want, name
    lines = s.machine.printer.lines
    assert lines == ["ERROR IN FIX ARGUMENT +1.638350000000e+04"]


def test_powers() -> None:
    # 1967 p.25 and LIB67 p.92 (FXEXP), p.89 (FLEXP); planner's call 40.
    s = Spirel1968()
    lines = s.machine.printer.lines

    def power(name: str, base: int, exponent: int) -> int:
        return call(s, name, u=base, r=exponent).a[1]

    i = int_to_word
    assert power("FXEXP", i(3), i(-1)) == i(0)
    assert power("FXEXP", i(-1), i(-3)) == i(-1)
    assert power("FXEXP", i(1), i(-3)) == i(1)
    assert power("FXEXP", i(-2), i(3)) == i(-8)
    assert power("FXEXP", float_word(2.0), i(-2)) == float_word(0.25)
    assert lines == []
    assert power("FXEXP", i(0), i(0)) == 0
    assert lines == ["ERROR IN FXEXP ARGUMENT +0"]
    got = float_value(power("FLEXP", float_word(2.0), float_word(0.5)))
    assert math.isclose(got, math.sqrt(2.0), rel_tol=1e-11)
    assert power("FLEXP", float_word(-2.0), float_word(2.0)) == 0
    assert lines[-1] == "ERROR IN FLEXP ARGUMENT -2.000000000000e+00"
    s.machine.a[1], s.machine.r = i(2), i(47)
    STAND_INS_67["FXEXP"].routine(s, s.machine)
    assert s.machine.halt_detail == "GENIE: FXEXP: the result is too large"


def test_data_1967_limits() -> None:
    # 1967 p.38: integers of 2^14 or more are meaningless, exponents are
    # written *; e is 1964's (planner's call 56).
    define = ("INTEGER K", "REAL X")
    _, result = run("    DATA K", data="16384\n", define=define)
    assert result.halt is Halt.HANG
    assert result.detail == "GENIE: DATA: the integer 16384 is 2^14 or more"
    _, result = run("    DATA K", "    PRINT K", data="16383\n", define=define)
    ok(result)
    assert result.printer == ["DATA K", "K     +16383"]
    _, result = run("    DATA X", "    PRINT X", data="-69.*-1\n")
    ok(result)
    assert_printout(result.printer, ["DATA X", "X     -6.900000000000e+00"])
    _, result = run("    DATA X", data="1.0e2\n")
    assert result.halt is Halt.HANG
    assert result.detail == (
        "GENIE: DATA: the exponent e is 1964 GENIE (1967 p.38 writes *)"
    )


def test_data_tape_end_stops_the_run() -> None:
    # Planner's call 50: the printed lines are kept.
    _, result = run("    DATA X", "    PRINT X", "    DATA X", data="1.5\n")
    assert result.halt is Halt.HANG
    assert result.detail == "GENIE: DATA: the data tape ended"
    assert result.printer == [
        "DATA X",
        "X     +1.500000000000e+00",
        "DATA X",
    ]


def test_inou_operation_numbers() -> None:
    # LIB67 p.164: 0 DPUNCH, 1 READ, 2 PRINT, 3 PUNCH, 4 DATA (EXAMPLE3's
    # DATA is SB1 @4, 1967 p.70); planner's call 30.
    for verb, op in [
        ("DATA", "4"),
        ("PRINT", "2"),
        ("PUNCH", "3"),
        ("READ", "1"),
        ("DPUNCH", "0"),
    ]:
        cs = compile67(
            wrap("TP(Z).=SEQ", f"    {verb} X", "END", define=("REAL X",))
        )
        lines = program(cs, "TP").ap1.splitlines()
        at = next(
            k for k, line in enumerate(lines) if line.startswith(" SB1 ")
        )
        assert lines[at].split()[:2] == ["SB1", f"@{op}"], verb
        assert lines[at + 1] == " TRA *←INOU", verb
        assert lines[at + 3] == " OCT 0", verb
        assert "←INOU REF *←INOU" in lines


def test_dpunch_then_data() -> None:
    # Planner's call 51: DPUNCH punches what DATA reads back.
    define = ("INTEGER KEEP", "REAL R")
    _, first = run(
        "    KEEP = 17", "    R = -2.5", "    DPUNCH KEEP,R", define=define
    )
    ok(first)
    assert first.punch == flex_frames("+17\n") + flex_frames(
        "-2.5000000000000*+00\n"
    )
    _, second = run(
        "    DATA KEEP,R",
        "    PRINT KEEP,R",
        define=define,
        data_frames=tuple(first.punch),
    )
    ok(second)
    assert second.printer == [
        "DATA KEEP",
        "DATA R",
        *scalars(("KEEP", int_to_word(17)), ("R", float_word(-2.5))),
    ]


def test_dpunch_only_externals() -> None:
    # 1967 p.41: "The DPUNCH command may be applied only to external
    # variables".
    with pytest.raises(GenieError, match=r"DPUNCH A: .*1967 p\.41"):
        compile67(wrap("TP(Z).=SEQ", "    A = 1.0", "    DPUNCH A", "END"))


def test_punch_then_read() -> None:
    # Milestone 1's round trip (planner's call 14), in 1967.
    define = ("INTEGER KEEP",)
    _, first = run("    KEEP = 17", "    PUNCH KEEP", define=define)
    ok(first)
    assert len(first.punch) == 45
    _, second = run(
        "    KEEP = 0",
        "    READ KEEP",
        "    PRINT KEEP",
        define=define,
        data_frames=tuple(first.punch),
    )
    ok(second)
    assert second.printer == ["KEEP  +17"]


def _with_input(
    cs: CompiledSet, name: str = "INPUT"
) -> tuple[Spirel1968, int]:
    """Load CS and an AP1 program NAME that stores T7; return its cell."""
    s = Spirel1968()
    install67(s)
    for p in cs.programs:
        s.load_program(p.name, list(p.words), fixed=p.fixed, prefix=p.prefix)
    words = assemble(" ORG\n T7 STO CELL\n TRA PF\nCELL OCT 0\n END\n").block()
    first = s.load_program(name, words)
    return s, first + 2


def test_input_calls_the_users_program() -> None:
    # LIB67 p.95 (54.1): INPUT is entered once per item with T7 holding
    # the name in bits 1-30, 0 for a scalar in bits 34-36 and the address
    # in bits 40-54 (planner's call 48).
    cs = compile67(wrap("TP(Z).=SEQ", "    A = 5.0", "    INPUT A", "END"))
    s, cell = _with_input(cs)
    m = s.machine
    assert s.execute("TP", [0]) is Halt.HTR, m.halt_detail
    t7 = m.mem[cell]
    assert t7 & _NAME_BITS == name_word("A") & _NAME_BITS
    assert t7 >> 18 & 0o7 == 0
    assert t7 & ~_NAME_BITS & ~SHORT_MASK == 0
    assert m.mem[t7 & SHORT_MASK] == float_word(5.0)
    relative = assemble(program(cs, "TP").ap1).symbols["A"].value
    vt = s.lookup("TP")
    assert vt is not None
    assert t7 & SHORT_MASK == s.word_one(vt) + relative - 1


def test_input_without_a_program_halts() -> None:
    _, result = run("    A = 5.0", "    OUTPUT A")
    assert result.halt is Halt.HANG
    assert result.detail == "GENIE: OUTPUT: no program named OUTPUT"


def test_accept_and_display_halt() -> None:
    # Planner's calls 52 and 65: deferred to the console device models.
    _, result = run("    A = 1.0", "    ACCEPT A")
    assert result.halt is Halt.HANG
    assert result.detail == (
        "GENIE: not implemented yet: ACCEPT (needs the console typewriter"
        " model)"
    )
    _, result = run("    A = 1.0", "    DISPLAY A")
    assert result.halt is Halt.HANG
    assert result.detail == (
        "GENIE: not implemented yet: DISPLAY (needs the storage scope model)"
    )


def test_dpunch_refuses_large_integers() -> None:
    # DATA reads integers below 2^14 (1967 p.38), so DPUNCH, which
    # punches what DATA reads (planner's call 51), stops on a larger one.
    k = ("INTEGER K",)
    _, result = run("    K = 16383", "    DPUNCH K", define=k)
    ok(result)
    _, result = run("    K = 16383", "    K = K + 1", "    DPUNCH K", define=k)
    assert result.halt is Halt.HANG
    assert result.detail == (
        "GENIE: DPUNCH: the integer 16384 is out of DATA's range (1967 p.38)"
    )
    _, result = run(
        "    K = 16383", "    K = -K - 1", "    DPUNCH K", define=k
    )
    assert result.detail == (
        "GENIE: DPUNCH: the integer -16384 is out of DATA's range (1967 p.38)"
    )


@pytest.mark.parametrize(
    ("verb", "item", "shape", "op"),
    [
        ("INPUT", "V", 2, 5),
        ("OUTPUT", "V", 2, 6),
        ("INPUT", "M", 4, 0o15),
        ("OUTPUT", "M", 4, 0o16),
    ],
)
def test_input_and_output_of_vectors_and_matrices(
    verb: str, item: str, shape: int, op: int
) -> None:
    # LIB67 p.95 (54.1): bits 34-36 of T7 are 2 for a vector and 4 for a
    # matrix, and bits 40-54 the codeword address (planner's call 48).
    # A matrix is a call of its own, (B1) = 15 or 16 (our extension, call
    # 30), as a parameter word cannot hold the shape and a null codeword
    # does not show it.  V and M are passed null: INPUT may make them.
    cs = compile67(
        wrap(
            "TP(Z).=SEQ",
            f"    {verb} {item}",
            "END",
            define=("VECTOR V", "MATRIX M"),
        )
    )
    assert f" SB1 @{op:o}  ; line 5" in cs.ap1.splitlines()
    s, cell = _with_input(cs, verb)
    m = s.machine
    assert s.execute("TP", [0]) is Halt.HTR, m.halt_detail
    t7 = m.mem[cell]
    assert t7 & _NAME_BITS == name_word(item) & _NAME_BITS
    assert t7 >> 18 & 0o7 == shape
    assert t7 & ~_NAME_BITS & ~SHORT_MASK == shape << 18
    assert t7 & SHORT_MASK == s.lookup(item)


def test_output_of_a_list_goes_on_after_each_item() -> None:
    # Once per item (LIB67 p.95), in the list's order, across the matrix
    # call: A, V, then M, then B.
    cs = compile67(
        wrap(
            "TP(Z).=SEQ",
            "    A=1.0, B=2.0",
            "    OUTPUT A,V,M,B",
            "END",
            define=("VECTOR V", "MATRIX M"),
        )
    )
    s = Spirel1968()
    install67(s)
    for p in cs.programs:
        s.load_program(p.name, list(p.words), fixed=p.fixed, prefix=p.prefix)
    words = assemble(
        " ORG\n T7 STO *CELL\n CLA CELL\n ADD @1\n STO CELL\n TRA PF\n"
        "CELL OCT 0\n END\n"
    ).block()
    first = s.load_program("OUTPUT", words)
    log = first + 5
    m = s.machine
    m.mem[log] = log + 1
    assert s.execute("TP", [0]) is Halt.HTR, m.halt_detail
    assert m.mem[log] == log + 5
    names = [_name(m.mem[log + 1 + k]) for k in range(4)]
    shapes = [m.mem[log + 1 + k] >> 18 & 0o7 for k in range(4)]
    assert names == ["A", "V", "M", "B"]
    assert shapes == [0, 2, 4, 0]


def _name(word: int) -> str:
    return next(
        n
        for n in ("A", "B", "V", "M")
        if name_word(n) & _NAME_BITS == word & _NAME_BITS
    )


def test_stand_ins_are_listed() -> None:
    assert set(STAND_INS_67) == {
        *("SIN", "COS", "SQR", "EXP", "LOG", "LOG10", "TAN", "COT"),
        *("ASIN", "ATAN", "SINH", "COSH", "TANH", "ASINH", "ACOSH"),
        *("ATANH", "GAMMA", "LGAMM"),
        *("FIX", "FLOAT", "EVEN", "ODD", "FXEXP", "FLEXP", "CONTR"),
        "←INOU",
        *("VSPAC", "MSPAC", "MCOPY", "MFLT", "LENGT", "ROW", "COL"),
        *("MADD", "MSUB", "SMMPY", "SMDIV", "MMPY", "TRAN"),
        *("INV", "DET", "SOLN", "MPOWE"),
        *("SCRIB", "PRESC"),
        *("MEAN", "STNDV", "MAX", "MIN", "CHISQ", "QCONF", "MODUL"),
        "RANDM",
        *("CONVL", "CRCOR", "ORTHO", "VREV", "DIAG", "TTAKE", "PLOT"),
        *("MINDE", "MINSE", "MPATC", "MTAKE", "ATAKE"),
        *("CADD", "CSUB", "CMPY", "CDIV", "CXEXP", "CFEXP", "CCEXP", "MOD"),
        *("CMCPY", "CMSPA", "CVSPA", "CLENG", "CROW", "CCOL", "CMADD"),
        *("CMSUB", "CMMPY", "CSMMP", "CSMDV", "MCMPL", "CMCON"),
        # milestone 3, Task 18 (planner's call 112)
        *("RE", "IM", "CONJ", "ITIME", "POLAR", "CARTN"),
        *("CSQR", "CEXP", "CLOG", "CSIN", "CCOS", "CTAN", "CCOT", "CSNH"),
        *("CCSH", "CTNH", "CASN", "CATN", "CASNH", "CACSH", "CATNH"),
        *("MRE", "MIM", "MCONJ", "MITIM", "MPOLA", "MCART"),
        *("CINV", "CTRAN", "CDET", "CSOLN"),
        # milestone 3, Task 19 (planner's call 91)
        *("FFT", "FFTC", "RTRAN", "FTRAN", "ITRAN"),
        *("CMTAK", "CATAK", "CCONT"),
    }
    assert all(st.source and st.registers for st in STAND_INS_67.values())
    assert all(n == st.name for n, st in STAND_INS_67.items())
    s = Spirel1968()
    install67(s)
    m = s.machine
    named = s.stand_in_names()
    for name in STAND_INS_67:
        assert name in named, name
        vt = s.lookup(name)
        assert vt is not None, name
        assert s.word_one(vt) in m.native, name  # a program's codeword
        # The VT entry is the codeword TSR *NAME goes through: a one-word
        # program block's (SP68 p.7-8).
        assert m.mem[vt] == program_codeword(1, s.word_one(vt)), name
    for name in ("LINCT", "PAGCT"):
        vt = s.lookup(name)
        assert vt is not None, name
        assert m.mem[vt] == 0
        assert name not in STAND_INS_67


# ------------------------------- Task 7: PUNCH and READ of a function


def _block_tape(frames: list[int]) -> tuple[int, int, list[int]]:
    """Return the control word, name and words of a function's tape
    (reconstruction function-punch; `runtime.punch_words`'s layout).
    """
    assert frames[0] == FLEX_CR
    control = int("".join(str(f) for f in frames[1:19]), 8)
    assert frames[19] == FLEX_CR
    name = 0
    for frame in frames[20:25]:
        name = name << 6 | frame
    assert frames[25] == FLEX_CR
    n = control >> 39 & SHORT_MASK
    words = []
    for k in range(n):
        at = 26 + 10 * k
        word = 0
        for frame in frames[at : at + 9]:
            word = word << 6 | frame
        words.append(word)
    return control, name << 24, words


_PUNCH_F = wrap(
    "F(X).=SEQ",
    "    RESULT = X*2.0",
    "END",
    "TP(Z).=SEQ",
    "    PUNCH F",
    "END",
    define=("FUNCTION F",),
)


def test_punch_then_read_a_function() -> None:
    # Planner's call 78: PUNCH F punches F's block; READ F, in another
    # run, replaces the compiled F and links it, so F(5.0) is 10.0.
    first = run_1967(compile67(_PUNCH_F).programs, entry="TP")
    ok(first)
    control, name, words = _block_tape(first.punch)
    f = program(compile67(_PUNCH_F), "F")
    k = len(f.prefix)
    assert control == (k + len(f.words)) << 39 | 0o0140 << 27 | k << 15
    assert name == name_word("F")
    assert words[k:] == list(f.words)
    assert "function-punch" in first.reconstructions
    second = run_1967(
        compile67(
            wrap(
                "F(X).=SEQ",
                "    RESULT = X*3.0",
                "END",
                "TP(Z).=SEQ",
                "    READ F",
                "    Y = F(5.0)",
                "    PRINT Y",
                "END",
                define=("FUNCTION F",),
            )
        ).programs,
        entry="TP",
        data_frames=tuple(first.punch),
    )
    ok(second)
    assert second.printer == ["Y     +1.000000000000e+01"]
    assert "function-punch" in second.reconstructions


def test_punch_function_reference_words_unlinked() -> None:
    # The reference words go out in the compiler's form (planner's call
    # 43): SQR's name and its * bit, not the address it was linked to.
    text = _PUNCH_F.replace("X*2.0", "SQR(X)*2.0")
    result = run_1967(compile67(text).programs, entry="TP")
    ok(result)
    control, _, words = _block_tape(result.punch)
    assert control >> 15 & 0o7777 == 1
    assert words[0] == name_word("SQR", star=True)
    s = result.spirel
    vt = s.lookup("F")
    assert vt is not None
    linked = s.machine.mem[s.block(vt)[0]]
    assert linked != words[0]
    assert linked & ~SHORT_MASK == words[0]


def test_read_function_twice_and_across_a_reorganization() -> None:
    # A block READ made is freed through STEX by the next READ, and STEX's
    # reorganization moves it with its codeword; through a parameter the
    # function passed is the one read (planner's calls 46 and 78).
    text = _PUNCH_F.replace("X*2.0", "SQR(X)*2.0")
    tape = run_1967(compile67(text).programs, entry="TP").punch
    second = run_1967(
        compile67(
            wrap(
                "F(X).=SEQ",
                "    RESULT = X*3.0",
                "END",
                "P(H,Q).=SEQ",
                "    READ H",
                "END",
                "TP(Z).=SEQ",
                "    EXECUTE VSPACE(W,4000)",
                "    EXECUTE P(F,1.0)",
                "    ERASE W",
                "    INTEGER J",
                "    FOR J = 1,1,8",
                "    EXECUTE VSPACE(V,4000)",
                "    ERASE V",
                "    REPEAT",
                "    Y = F(25.0)",
                "    READ F",
                "    Z1 = F(16.0)",
                "    PRINT Y, Z1",
                "END",
                define=("FUNCTIONS F,P,H", "VECTORS V,W"),
            )
        ).programs,
        entry="TP",
        data_frames=(*tape, *tape),
    )
    ok(second)
    assert "REORGANIZATION" in second.printer
    assert second.printer[-1] == (
        "Y     +1.000000000000e+01  Z1    +8.000000000000e+00"
    )

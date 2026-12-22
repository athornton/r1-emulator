"""1964 GENIE vector and matrix arithmetic: *221, *222, *223 and *231
(1964 p.21, p.55-56, p.82-83; planner's calls 67-70); INV and TRAN
(*224, *225), non-scalar results of programs, and PUNCH and READ of
vectors and matrices (1964 p.14, p.32-33, p.78; planner's calls 71-74).
"""

from __future__ import annotations

import pytest

from r1_emulator.asm import name_word
from r1_emulator.cpu import Halt
from r1_emulator.devices import FLEX_CR
from r1_emulator.genie.dialect import GenieError
from r1_emulator.genie.library import Shape
from r1_emulator.genie.run import RunResult, run_1964
from r1_emulator.genie.runtime64 import format_lines
from r1_emulator.word import float_word, int_to_word

from .support.genie import active_words, assert_printout, compile64

MATRICES = "2, 2, 1.0, 2.0, 3.0, 4.0\n2, 2, 0.0, 1.0, 1.0, 0.0\n"
VECTORS = "3, 1.0, 2.0, 3.0\n3, 0.5, 0.25, 4.0\n"


def wrap(*lines: str, define: tuple[str, ...] = ()) -> str:
    """Return a definition set holding LINES."""
    head = ["    DEFINE", *(f"    {d}" for d in define)]
    return "\n".join([*head, *lines, "    DEFINE", "LEAVE", ""])


def run(
    *body: str,
    data: str = "",
    define: tuple[str, ...] = (),
    data_frames: tuple[int, ...] = (),
) -> tuple[str, RunResult]:
    """Compile TP(DUMMY) with BODY, run it; return its AP1 and the run."""
    cs = compile64(wrap("TP(DUMMY).=SEQ", *body, "END", define=define))
    run_ = run_1964(cs.programs, data=data, data_frames=data_frames)
    return cs.programs[0].ap1, run_


def ok(result: RunResult) -> None:
    assert result.halt is Halt.HTR, result.detail
    assert result.detail == ""


def vector(name: str, *xs: float) -> list[str]:
    return format_lines(name, Shape.VECTOR, [[float_word(x) for x in xs]])


def matrix(name: str, rows: list[list[float]]) -> list[str]:
    words = [[float_word(x) for x in row] for row in rows]
    return format_lines(name, Shape.MATRIX, words)


def test_vector_add_and_subtract() -> None:
    ap1, result = run(
        "    DATA V,W",
        "    P = V + W",
        "    Q = V - W",
        "    PRINT P,Q",
        define=("VECTORS V,W,P,Q",),
        data=VECTORS,
    )
    ok(result)
    assert "TSR @*221" in ap1
    assert "TSR @*222" in ap1
    assert_printout(
        result.printer,
        [
            "DATA V",
            "DATA W",
            *vector("P", 1.5, 2.25, 7.0),
            *vector("Q", 0.5, 1.75, -1.0),
        ],
    )


def test_matrix_add_and_subtract() -> None:
    _, result = run(
        "    DATA A,B",
        "    C = A + B",
        "    D = A - B",
        "    PRINT C,D",
        define=("MATRICES A,B,C,D",),
        data=MATRICES,
    )
    ok(result)
    assert_printout(
        result.printer,
        [
            "DATA A",
            "DATA B",
            *matrix("C", [[1.0, 3.0], [4.0, 4.0]]),
            *matrix("D", [[1.0, 1.0], [2.0, 4.0]]),
        ],
    )


def test_matrix_products() -> None:
    _, result = run(
        "    DATA A,B",
        "    C = A * B",
        "    D = B * A",
        "    PRINT C,D",
        define=("MATRICES A,B,C,D",),
        data=MATRICES,
    )
    ok(result)
    assert_printout(
        result.printer,
        [
            "DATA A",
            "DATA B",
            *matrix("C", [[2.0, 1.0], [4.0, 3.0]]),
            *matrix("D", [[3.0, 4.0], [1.0, 2.0]]),
        ],
    )


def test_vector_times_matrix_and_matrix_times_vector() -> None:
    _, result = run(
        "    DATA A,V",
        "    W = V * A",
        "    P = A * V",
        "    PRINT W,P",
        define=("MATRIX A", "VECTORS V,W,P"),
        data="2, 2, 1.0, 2.0, 3.0, 4.0\n2, 1.0, 1.0\n",
    )
    ok(result)
    assert_printout(
        result.printer,
        [
            "DATA A",
            "DATA V",
            *vector("W", 4.0, 6.0),
            *vector("P", 3.0, 7.0),
        ],
    )


def test_integer_operand_is_not_floated_in_place() -> None:
    # Review Focus 4: *231 floats in place, so it is aimed only at U*,
    # after a *220 copy of the integer vector (planner's call 68).
    ap1, result = run(
        "    DATA K,V",
        "    W = K + V",
        "    P = V - K",
        "    PRINT K,W,P",
        define=("INTEGER VECTOR K", "VECTORS V,W,P"),
        data="3, 1, 2, 3\n3, 0.5, 0.5, 0.5\n",
    )
    ok(result)
    assert_printout(
        result.printer,
        [
            "DATA K",
            "DATA V",
            *format_lines(
                "K", Shape.VECTOR, [[int_to_word(k) for k in (1, 2, 3)]]
            ),
            *vector("W", 1.5, 2.5, 3.5),
            *vector("P", -0.5, -1.5, -2.5),
        ],
    )
    lines = [line.split(";")[0].strip() for line in ap1.splitlines()]
    floats = [k for k, line in enumerate(lines) if "@*231" in line]
    assert len(floats) == 2
    for k in floats:
        # B1 is null at the TSR (U->B1 with SETU Z): U*, never K.
        assert lines[k] == "Z TSR @*231,U->B1"
        assert lines[k - 1] == "Z TSR @*220,U->B1"
        assert lines[k - 2] == "CLA K,U->B2"


def test_nonscalar_temporaries() -> None:
    _, result = run(
        "    DATA A,B,V,W",
        "    G = (A+B)*(A-B)",
        "    C = A*B + A",
        "    H = (V+W)*V + 1.0",
        "    P = 2.0 (V+W)",
        "    PRINT G,C,H,P",
        define=("MATRICES A,B,C,G", "VECTORS V,W,P"),
        data=MATRICES + VECTORS,
    )
    ok(result)
    assert_printout(
        result.printer,
        [
            "DATA A",
            "DATA B",
            "DATA V",
            "DATA W",
            *matrix("G", [[7.0, 13.0], [12.0, 20.0]]),
            *matrix("C", [[3.0, 3.0], [7.0, 7.0]]),
            "H     +2.800000000000e+01",
            *vector("P", 3.0, 4.5, 14.0),
        ],
    )


def test_nonscalar_temporaries_do_not_leak() -> None:
    # Review Focus 3: the temporary of (A+B) is freed on every pass.
    results = []
    for passes in (1, 300):
        _, result = run(
            "    INTEGER N",  # I is 1964 vocabulary (p.7)
            "    DATA A,B",
            f"    FOR N = 1,1,{passes}",
            "    G = (A+B)*(A-B)",
            "    REPEAT",
            "    PRINT G",
            define=("MATRICES A,B,G",),
            data=MATRICES,
        )
        ok(result)
        assert result.printer[-3:] == matrix("G", [[7.0, 13.0], [12.0, 20.0]])
        results.append(result)
    once, many = results
    assert active_words(many.spirel) == active_words(once.spirel)
    for result in results:
        assert result.spirel.machine.b[6] == result.spirel.b6_start


ADDV = wrap(
    "ADDV(F,G,H).=SEQ",
    "    H = F + G",
    "END",
    "TP(DUMMY).=SEQ",
    "    EXECUTE MSPACE(A,2,2)",
    "    DATA W",
    "    EXECUTE ADDV(A,W,P)",
    "END",
    define=("VECTORS F,G,H,W,P", "MATRIX A", "FUNCTION ADDV"),
)


@pytest.mark.parametrize(
    ("body", "define", "data", "message"),
    [
        (
            ("    DATA V,W", "    P = V + W"),
            ("VECTORS V,W,P",),
            "2, 1.0, 2.0\n3, 1.0, 2.0, 3.0\n",
            "*221: vectors of lengths 2 and 3",
        ),
        (
            ("    DATA A,B", "    C = A + B"),
            ("MATRICES A,B,C",),
            "2, 2, 1.0, 2.0, 3.0, 4.0\n2, 3, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0\n",
            "*221: a 2 by 2 matrix and a 2 by 3 matrix",
        ),
        (
            ("    DATA A,B", "    C = A * B"),
            ("MATRICES A,B,C",),
            "2, 3, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0\n2, 2, 1.0, 2.0, 3.0, 4.0\n",
            "*223: a 2 by 3 matrix times a 2 by 2 matrix",
        ),
        (
            ("    DATA W", "    P = V + W"),
            ("VECTORS V,W,P",),
            "3, 1.0, 2.0, 3.0\n",
            "*221: a null vector or matrix",
        ),
        (None, (), "2, 1.0, 2.0\n", "*221: a vector and a matrix"),
    ],
)
def test_nonscalar_errors_stop_the_run(
    body: tuple[str, ...] | None,
    define: tuple[str, ...],
    data: str,
    message: str,
) -> None:
    if body is None:  # a matrix passed for a vector parameter
        cs = compile64(ADDV)
        result = run_1964(cs.programs, data=data, entry="TP")
    else:
        _, result = run(*body, define=define, data=data)
    assert result.halt is Halt.HANG
    assert result.detail == "GENIE: " + message


def test_vector_times_mismatched_matrix_stops_the_run() -> None:
    for body, message in (
        ("    P = V * A", "*223: a vector of length 3 times a 2 by 2 matrix"),
        ("    P = A * V", "*223: a 2 by 2 matrix times a vector of length 3"),
    ):
        _, result = run(
            "    DATA A,V",
            body,
            define=("MATRIX A", "VECTORS V,P"),
            data="2, 2, 1.0, 2.0, 3.0, 4.0\n3, 1.0, 2.0, 3.0\n",
        )
        assert result.halt is Halt.HANG
        assert result.detail == "GENIE: " + message


# The milestone-2 AP1 of the forms milestone 1 compiled: a named copy, a
# named vector times a scalar, and the scalar product of two named
# vectors (pasted from the Task 1 baseline's compiler).
EXISTING_FORMS_AP1 = """\
TP ORG
←BGIN -Z TRA @*136,U->R
 T7 STO ←T7ST
 CLA V,U->B2  ; line 4
 Z TSR @*220,U->B1
 CLA W,U->B1
 Z TSR @*135,U->B2
 Z LDR-> 240,R->B2
 R STO @B1
 B1 RPA,WTG B2
 CLA V,U->B2  ; line 5
 Z TSR @*220,U->B1
 LDR ←NUMB
 R TSR @*226
 CLA W,U->B1
 Z TSR @*135,U->B2
 Z LDR-> 240,R->B2
 R STO @B1
 B1 RPA,WTG B2
 CLA V,U->B1  ; line 6
 CLA W,U->B2
 TSR @*223
 STO D
END TRA @*137
 T7 TRA @PF
←T7ST OCT 0
←NUMB DEC 2.0
D OCT 0
V BCD V    A000
W BCD W    A000
 END
"""


def test_existing_forms_keep_their_code() -> None:
    cs = compile64(
        wrap(
            "TP(DUMMY).=SEQ",
            "    W = V",
            "    W = 2.0 V",
            "    D = V * W",
            "END",
            define=("VECTORS V,W",),
        )
    )
    assert cs.programs[0].ap1 == EXISTING_FORMS_AP1


# ------------------------------------------------- INV, TRAN (Task 5)

INV_TRAN_DATA = "2, 2, 2.0, 1.0, 1.0, 1.0\n2, 3, 1, 2, 3, 4, 5, 6\n"


def test_inv_and_tran() -> None:
    # 1964 p.14: INV(A) and TRAN(A), used implicitly; INV's result is
    # floating, TRAN keeps A's type (planner's call 71).
    ap1, result = run(
        "    DATA A,K",
        "    B = INV(A)",
        "    T = TRAN(K)",
        "    C = TRAN(A) * A",
        "    PRINT B,T,C",
        define=("MATRICES A,B,T,C", "INTEGER MATRIX K"),
        data=INV_TRAN_DATA,
    )
    ok(result)
    assert "TSR @*224" in ap1
    assert "TSR @*225" in ap1
    integers = [
        [int_to_word(k) for k in row] for row in ((1, 4), (2, 5), (3, 6))
    ]
    assert_printout(
        result.printer,
        [
            "DATA A",
            "DATA K",
            *matrix("B", [[1.0, -1.0], [-1.0, 2.0]]),
            *format_lines("T", Shape.MATRIX, integers),
            *matrix("C", [[5.0, 3.0], [3.0, 2.0]]),
        ],
    )


def test_inv_of_a_formula() -> None:
    # A formula argument is computed into U* and passed as @240 (call 71).
    ap1, result = run(
        "    DATA A",
        "    B = INV(A + A)",
        "    PRINT B",
        define=("MATRICES A,B",),
        data="2, 2, 2.0, 1.0, 1.0, 1.0\n",
    )
    ok(result)
    assert "CLA @240,U->T7" in ap1
    assert_printout(
        result.printer,
        ["DATA A", *matrix("B", [[0.5, -0.5], [-0.5, 1.0]])],
    )


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ("2, 2, 1.0, 2.0, 2.0, 4.0\n", "INV of a singular matrix"),
        ("2, 3, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0\n", "INV of a 2 by 3 matrix"),
    ],
)
def test_inv_errors(data: str, message: str) -> None:
    _, result = run(
        "    DATA A",
        "    B = INV(A)",
        define=("MATRICES A,B",),
        data=data,
    )
    assert result.halt is Halt.HANG
    assert result.detail == "GENIE: " + message


def test_tran_of_a_null_matrix_stops() -> None:
    _, result = run("    B = TRAN(A)", define=("MATRICES A,B",))
    assert result.halt is Halt.HANG
    assert result.detail == "GENIE: TRAN: a null matrix"


@pytest.mark.parametrize("call", ["INV(A)", "SIN(Y)"])
def test_implicit_only_names(call: str) -> None:
    # Planner's call 72: 1964 p.14 lists these as used only implicitly.
    name = call.split("(", maxsplit=1)[0]
    src = wrap(
        "TP(DUMMY).=SEQ", f"    EXECUTE {call}", "END", define=("MATRIX A",)
    )
    with pytest.raises(
        GenieError, match=rf"{name} may be used only implicitly \(1964 p\.14\)"
    ):
        compile64(src)


def test_matrix_result_of_a_user_program() -> None:
    # Planner's call 74: F leaves its result in U* (240), as RESULT of a
    # non-scalar is (1964 p.78), and the caller stores it from there.
    cs = compile64(
        wrap(
            "F(Q).=SEQ",
            "    RESULT = Q + Q",
            "END",
            "TP(DUMMY).=SEQ",
            "    DATA A",
            "    B = F(A)",
            "    PRINT B",
            "END",
            define=("MATRICES A,B,Q", "MATRIX FUNCTION F"),
        )
    )
    result = run_1964(cs.programs, data=MATRICES, entry="TP")
    ok(result)
    assert_printout(
        result.printer,
        ["DATA A", *matrix("B", [[2.0, 4.0], [6.0, 8.0]])],
    )
    f = next(p for p in cs.programs if p.name == "F")
    lines = [line.split(";")[0].strip() for line in f.ap1.splitlines()]
    at = lines.index("TSR @*221")
    # Nothing stores U* after *221: the result is left at 240.
    assert not any("@*135" in line for line in lines[at:])
    assert lines[at + 1 :][:2] == ["SPF @*END+1", "END TRA @*137"]


# --------------------------------------- computed non-scalar arguments


def _program_run(*lines: str, data: str = "3, 1.0, 2.0, 3.0\n") -> RunResult:
    """Run P of a set with F(G,H,K), G1(Q) and the program LINES."""
    cs = compile64(
        wrap(
            "F(G,H,K).=SEQ",
            "    K = G - H",
            "END",
            "G1(Q).=SEQ",
            "    H = Q + Q",
            "    K = Q",
            "END",
            "P(D).=SEQ",
            *lines,
            "END",
            define=("VECTORS A,C,G,H,K,Q", "FUNCTION F,G1"),
        )
    )
    return run_1964(cs.programs, data=data, entry="P")


def test_computed_argument_of_a_program() -> None:
    # 1964 p.80-81: an expression among a group of arguments is stored
    # at ←Pn and *←Pn, with the * bit, goes on the B6-list.  Both
    # survive the second computed argument, and are freed after the call.
    cs = compile64(
        wrap(
            "F(G,H).=SEQ",
            "    H = G",
            "END",
            "P(D).=SEQ",
            "    DATA A",
            "    EXECUTE F(A+A,C)",
            "    PRINT C",
            "END",
            define=("VECTORS A,B,C,G,H", "FUNCTION F"),
        )
    )
    result = run_1964(cs.programs, data="3, 1.0, 2.0, 3.0\n", entry="P")
    ok(result)
    assert_printout(result.printer, ["DATA A", *vector("C", 2.0, 4.0, 6.0)])
    p = next(p for p in cs.programs if p.name == "P")
    lines = [line.split(";")[0].strip() for line in p.ap1.splitlines()]
    at = lines.index("TSR @*221")
    assert lines[at + 1 : at + 13] == [
        "CLA @←P1,U->B1",
        "Z LDR-> 240,R->B2",
        "R STO @B1",
        "B1 RPA,WTG B2",
        "B1 BNA+2 ←NUMB,B6+1",
        "CLA+2 C,B6+1",
        "TSR @*F",
        "STO B6,B6+1",
        "CLA @←P1,U->B1",
        "Z TSR @*135,U->B2",
        "CLA B6-1,B6-1",
        "SB1 @2",
    ]
    # *←P1: ←NUMB holds only the * bit, bit 31 (1964 p.80-81).
    assert "←NUMB OCT 40000000" in lines

    result = _program_run(
        "    DATA A",
        "    EXECUTE F(A+A+A,A+A,C)",
        "    PRINT C",
    )
    ok(result)
    assert_printout(result.printer, ["DATA A", *vector("C", 1.0, 2.0, 3.0)])
    assert result.spirel.machine.b[6] == result.spirel.b6_start


def test_computed_arguments_carry_the_star_bit() -> None:
    # 1964 p.80-81: *←Pn, with the * bit, as a named non-scalar's
    # reference word has it.  The callee reaches an element through its
    # parameter word (*PF+k-1); a single argument comes through T7.
    cs = compile64(
        wrap(
            "F2(G,H).=SEQ",
            "    H_1 = G_2",
            "END",
            "G2(Q).=SEQ",
            "    H_2 = Q_3",
            "END",
            "P(D).=SEQ",
            "    DATA A,H",
            "    EXECUTE F2(A+A,H)",
            "    EXECUTE G2(A+A)",
            "    PRINT H",
            "END",
            define=("VECTORS A,G,H,Q", "FUNCTION F2,G2"),
        )
    )
    result = run_1964(
        cs.programs, data="3, 1.0, 2.0, 3.0\n2, 0.0, 0.0\n", entry="P"
    )
    ok(result)
    assert_printout(
        result.printer, ["DATA A", "DATA H", *vector("H", 4.0, 6.0)]
    )
    assert result.spirel.machine.b[6] == result.spirel.b6_start
    p = next(p for p in cs.programs if p.name == "P")
    lines = [line.split(";")[0].strip() for line in p.ap1.splitlines()]
    assert "B1 BNA+2 ←NUMB,B6+1" in lines
    assert "B1 BNA ←NUMB,U->T7" in lines
    assert "←NUMB OCT 40000000" in lines


def test_computed_argument_of_a_single_parameter_program() -> None:
    # G1 uses U* for Q + Q while Q is its parameter, so the argument is
    # named ←P1 and passed in T7, not left in U* as INV's is.
    result = _program_run(
        "    DATA A",
        "    EXECUTE G1(A+A)",
        "    PRINT H,K",
    )
    ok(result)
    assert_printout(
        result.printer,
        ["DATA A", *vector("H", 4.0, 8.0, 12.0), *vector("K", 2.0, 4.0, 6.0)],
    )


def test_computed_arguments_do_not_leak() -> None:
    # Review Focus 3: each ←Pn is freed when its call returns.
    results = []
    for passes in (1, 300):
        result = _program_run(
            "    INTEGER N",  # I is 1964 vocabulary (p.7)
            "    DATA A",
            f"    FOR N = 1,1,{passes}",
            "    EXECUTE F(A+A+A,A+A,C)",
            "    EXECUTE G1(A+A)",
            "    REPEAT",
            "    PRINT C,K",
        )
        ok(result)
        assert result.printer[-4:] == [
            *vector("C", 1.0, 2.0, 3.0),
            *vector("K", 2.0, 4.0, 6.0),
        ]
        results.append(result)
    once, many = results
    assert active_words(many.spirel) == active_words(once.spirel)
    for result in results:
        assert result.spirel.machine.b[6] == result.spirel.b6_start


def test_vspace_of_a_computed_vector() -> None:
    # A library function of several arguments names a computed vector
    # as a program's does; VSPACE respaces ←P1, which is then freed,
    # and A is left as it was.
    results = []
    for line in ("    EXECUTE VSPACE(A+A,4)", "    C = A+A"):
        result = _program_run("    DATA A", line, "    PRINT A")
        ok(result)
        assert_printout(
            result.printer, ["DATA A", *vector("A", 1.0, 2.0, 3.0)]
        )
        assert result.spirel.machine.b[6] == result.spirel.b6_start
        results.append(result)
    respaced, stored = results
    # C keeps its block, three words and a back-reference; the respaced
    # ←P1 keeps nothing.
    assert active_words(respaced.spirel) == active_words(stored.spirel) - 4


# ------------------------------------------- PUNCH and READ (Task 5)


def _hexads(frames: list[int]) -> int:
    value = 0
    for frame in frames:
        value = value << 6 | frame
    return value


@pytest.mark.parametrize(
    ("declare", "data", "control", "length", "printed"),
    [
        (
            "VECTOR V",
            "3, 1.5, 2.5, -4.0\n",
            "000030240000000000",
            65,
            vector("V", 1.5, 2.5, -4.0),
        ),
        (
            "MATRIX V",
            "2, 2, 1.0, 2.0, 3.0, 4.0\n",
            "000020440000200000",
            75,
            matrix("V", [[1.0, 2.0], [3.0, 4.0]]),
        ),
    ],
    ids=["vector", "matrix"],
)
def test_punch_then_read(
    declare: str, data: str, control: str, length: int, printed: list[str]
) -> None:
    # 1964 p.32-33: PUNCH in SPIREL's form, READ reads it back
    # (reconstruction punch-tape-form; planner's call 73).
    _, first = run("    DATA V", "    PUNCH V", define=(declare,), data=data)
    ok(first)
    frames = list(first.punch)
    assert frames[0] == FLEX_CR
    assert "".join(str(d) for d in frames[1:19]) == control
    assert frames[19] == FLEX_CR
    assert _hexads(frames[20:25]) == name_word("V") >> 24
    assert len(frames) == length
    _, second = run(
        "    READ V",
        "    PRINT V",
        define=(declare,),
        data_frames=tuple(frames),
    )
    ok(second)
    assert_printout(second.printer, printed)


def test_read_makes_what_the_tape_holds() -> None:
    # Planner's call 73: a vector's tape read into a name declared a
    # matrix makes it a vector (reconstruction read-shape).
    _, first = run(
        "    DATA V", "    PUNCH V", define=("VECTOR V",), data="2, 1.0, 2.0\n"
    )
    ok(first)
    _, second = run(
        "    READ V",
        "    PRINT V",
        define=("MATRIX V",),
        data_frames=tuple(first.punch),
    )
    ok(second)
    assert_printout(second.printer, vector("V", 1.0, 2.0))
    assert "read-shape" in second.reconstructions


def test_punch_of_a_null_vector_stops() -> None:
    _, result = run("    PUNCH V", define=("VECTOR V",))
    assert result.halt is Halt.HANG
    assert result.detail == "GENIE: PUNCH V: a null vector or matrix"


def test_read_scalar_tape_into_vector_stops() -> None:
    _, first = run("    V = 17", "    PUNCH V", define=("INTEGER V",))
    ok(first)
    _, second = run(
        "    READ V", define=("VECTOR V",), data_frames=tuple(first.punch)
    )
    assert second.halt is Halt.HANG
    assert second.detail == "GENIE: READ V: the tape holds a scalar"


def test_read_vector_tape_into_scalar_stops() -> None:
    _, first = run(
        "    DATA V", "    PUNCH V", define=("VECTOR V",), data="1, 1.0\n"
    )
    ok(first)
    _, second = run(
        "    READ V", define=("INTEGER V",), data_frames=tuple(first.punch)
    )
    assert second.halt is Halt.HANG
    assert second.detail == "GENIE: READ V: the tape holds a vector or matrix"


# --------------------------------------- conditional equations


def test_conditional_vector_1964() -> None:
    # Planner's call 75 (1964 p.25): each case builds its value in U*,
    # and every case jumps to the one store of p.83.  With no default
    # and the predicate false, W is untouched.
    _, result = run(
        "    DATA V,Y",
        "    A = -1.0",
        "    W = V if A < 0.0, Y",
        "    PRINT W",
        "    A = 1.0",
        "    W = V if A < 0.0, Y",
        "    PRINT W",
        "    W = V+Y if 5.0 < A",
        "    PRINT W",
        define=("VECTORS V,Y,W",),
        data=VECTORS,
    )
    ok(result)
    assert_printout(
        result.printer,
        [
            "DATA V",
            "DATA Y",
            *vector("W", 1.0, 2.0, 3.0),
            *vector("W", 0.5, 0.25, 4.0),
            *vector("W", 0.5, 0.25, 4.0),
        ],
    )


def test_conditional_computed_cases_1964_do_not_leak() -> None:
    # Review Focus 3 for the conditional template, over 300 passes.
    results = []
    for passes in (1, 300):
        _, result = run(
            "    INTEGER N",
            "    DATA A,B",
            f"    FOR N = 1,1,{passes}",
            "    G = (A+B)*(A-B) if N = 1, 2.0 A if N = 2, (A+B) + B",
            "    REPEAT",
            "    PRINT G",
            define=("MATRICES A,B,G",),
            data=MATRICES,
        )
        ok(result)
        results.append(result)
    once, many = results
    assert once.printer[-3:] == matrix("G", [[7.0, 13.0], [12.0, 20.0]])
    assert many.printer[-3:] == matrix("G", [[1.0, 4.0], [5.0, 4.0]])
    assert active_words(many.spirel) == active_words(once.spirel)
    for result in results:
        assert result.spirel.machine.b[6] == result.spirel.b6_start


def test_conditional_result_of_a_user_program() -> None:
    # A conditional RESULT is left in U* by its case, as RESULT = ... is
    # (planner's call 74).
    cs = compile64(
        wrap(
            "F(Q).=SEQ",
            "    RESULT = Q + Q if 100.0 < Q*Q, Q",
            "END",
            "TP(DUMMY).=SEQ",
            "    DATA V",
            "    W = F(V)",
            "    PRINT W",
            "END",
            define=("VECTORS V,W,Q", "VECTOR FUNCTION F"),
        )
    )
    result = run_1964(cs.programs, data="3, 1.0, 2.0, 3.0\n", entry="TP")
    ok(result)
    assert_printout(result.printer, ["DATA V", *vector("W", 1.0, 2.0, 3.0)])

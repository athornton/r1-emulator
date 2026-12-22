"""Tests for the 1967 library's naming rules, Z arguments, the
statistics routines, CONVL, CRCOR, ORTHOG, VREV, DIAG, TTAKE and PLOT,
and MINDEX, MINSERT, MPATCH, MTAKE and ATAKE (LIB67; planner's calls
79-90, 92-94).

Expected values are worked by hand from LIB67's descriptions, in the
comments beside each.
"""

from __future__ import annotations

import math
import re

import pytest

from r1_emulator.cpu import Halt
from r1_emulator.genie.compiler import CompiledSet
from r1_emulator.genie.dialect import GenieError
from r1_emulator.genie.forms import initial_index
from r1_emulator.genie.library import _COMPLEX_1967, RECOGNISED_1967, Shape
from r1_emulator.genie.plot import PAGE_LINES, PAGE_WIDTH, plot_lines
from r1_emulator.genie.run import RunResult, run_1967
from r1_emulator.genie.runtime import cells, number, rows
from r1_emulator.genie.runtime67 import format_print_1967
from r1_emulator.spirel import Spirel1968
from r1_emulator.word import float_word, int_to_word

from .support.genie import active_words, assert_printout, compile67

_SPECIAL = "is a library routine for special execution, not a function"
_CALL = (
    "CALL is the Magnetic Tape System's resident program (MT p.8), "
    "not a library function (LIB67 p.18)"
)


def wrap(*lines: str, define: tuple[str, ...] = ()) -> str:
    """Return a 1967 definition set holding LINES."""
    head = ["    DEFINE", *(f"    {d}" for d in define)]
    return "\n".join([*head, *lines, "    DEFINE", "LEAVE", ""])


def run(
    *body: str, data: str = "", define: tuple[str, ...] = ()
) -> tuple[CompiledSet, RunResult[Spirel1968]]:
    """Compile program TP(Z) with BODY and run it from the run tape."""
    cs = compile67(wrap("TP(Z).=SEQ", *body, "END", define=define))
    return cs, run_1967(cs.programs, data=data)


def ok(result: RunResult[Spirel1968]) -> None:
    assert result.halt is Halt.HTR, result.detail
    assert result.detail == ""


def vdata(values: list[float]) -> str:
    """Return a vector's DATA text: its length, then its elements."""
    return "".join(f"{x!r}\n" for x in [len(values), *values])


def scalars(*items: tuple[str, float | int]) -> list[str]:
    """Return PRINT's lines for scalar ITEMS (planner's call 31).  The
    private names X and I print as ``X.`` and ``I.`` (planner's call 42).
    """
    return format_print_1967(
        [
            (
                name,
                Shape.SCALAR,
                [[int_to_word(x) if isinstance(x, int) else float_word(x)]],
            )
            for name, x in items
        ]
    )


def error(source: str) -> str:
    with pytest.raises(GenieError) as err:
        compile67(source)
    return err.value.message


# ---------------------------------------------------------------- MEAN


def test_mean() -> None:
    # (1+2+3+4)/4 = 2.5 (LIB67 p.109).
    _, result = run(
        "    DATA V",
        "    X = MEAN(V)",
        "    PRINT X",
        define=("VECTOR V",),
        data=vdata([1.0, 2.0, 3.0, 4.0]),
    )
    ok(result)
    assert_printout(result.printer, ["DATA V", *scalars(("X.", 2.5))])


def test_mean_of_null_vector() -> None:
    # "If A does not exist, MEAN gives result = 0 and prints an error
    # message" (LIB67 p.109); the run goes on.
    _, result = run(
        "    X = 5.0",
        "    X = MEAN(V)",
        "    PRINT X",
        define=("VECTOR V",),
    )
    ok(result)
    assert_printout(
        result.printer, ["ERROR IN MEAN OPERAND", *scalars(("X.", 0.0))]
    )


def test_mean_of_integer_and_computed_vectors() -> None:
    # Call 89: an integer vector is floated first, (1+2+4)/3; a computed
    # argument, K+K, gives twice that.
    _, result = run(
        "    DATA K",
        "    X = MEAN(K)",
        "    Y = MEAN(K+K)",
        "    PRINT X,Y",
        define=("INTEGER VECTOR K",),
        data="3\n1\n2\n4\n",
    )
    ok(result)
    assert_printout(
        result.printer, ["DATA K", *scalars(("X.", 7 / 3), ("Y", 14 / 3))]
    )


# --------------------------------------------------------------- STNDV


def test_stndv() -> None:
    # Mean 5; squared deviations 9,1,1,1,0,0,4,16 sum to 32; 32/8 = 4,
    # whose root is 2 (call 81: the divisor is n).
    _, result = run(
        "    DATA V",
        "    X = STNDV(V)",
        "    PRINT X",
        define=("VECTOR V",),
        data=vdata([2.0, 4.0, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0]),
    )
    ok(result)
    assert_printout(result.printer, ["DATA V", *scalars(("X.", 2.0))])
    assert "stndv-divisor" in result.reconstructions


def test_stndv_of_null_vector_does_nothing() -> None:
    # "prints an error message and performs no operation" (LIB67 p.150).
    _, result = run(
        "    X = STNDV(V)",
        "    PRINT X",
        define=("VECTOR V",),
    )
    ok(result)
    assert result.printer[0] == "ERROR IN STNDV OPERAND"


# ------------------------------------------------------------ MAX, MIN


def test_max_min_signed() -> None:
    # Signed: the largest is 5 at index 3, the smallest -7 at index 2
    # (call 80).
    _, result = run(
        "    INTEGERS I,J",
        "    DATA V",
        "    I = MAX(V)",
        "    J = MIN(V)",
        "    PRINT I,J",
        define=("VECTOR V",),
        data=vdata([3.0, -7.0, 5.0, 1.0]),
    )
    ok(result)
    assert_printout(result.printer, ["DATA V", *scalars(("I.", 3), ("J", 2))])


def test_max_min_ties_and_null() -> None:
    # A tie gives the first index (call 80); a null vector gives 0 and
    # the error line (LIB67 p.104, p.112).
    _, result = run(
        "    INTEGERS I,J,K,L",
        "    DATA V",
        "    I = MAX(V)",
        "    J = MIN(V)",
        "    K = MAX(W)",
        "    L = MIN(W)",
        "    PRINT I,J,K,L",
        define=("VECTORS V,W",),
        data=vdata([2.0, 9.0, 1.0, 9.0, 1.0]),
    )
    ok(result)
    assert_printout(
        result.printer,
        [
            "DATA V",
            "ERROR IN MAX OPERAND",
            "ERROR IN MIN OPERAND",
            *scalars(("I.", 2), ("J", 3), ("K", 0), ("L", 0)),
        ],
    )


# -------------------------------------------------------- CHISQ, QCONF


def test_chisq() -> None:
    # ((12-10)^2 + (8-10)^2 + 0)/10 = 0.8 (LIB67 p.47).
    _, result = run(
        "    DATA A,B",
        "    X = CHISQ(A,B)",
        "    PRINT X",
        define=("VECTORS A,B",),
        data=vdata([10.0, 10.0, 10.0]) + vdata([12.0, 8.0, 10.0]),
    )
    ok(result)
    assert_printout(
        result.printer, ["DATA A", "DATA B", *scalars(("X.", 0.8))]
    )


def test_chisq_errors() -> None:
    # Unequal lengths or a null operand: the error line and 0 (p.47).
    _, result = run(
        "    DATA A,B",
        "    X = CHISQ(A,B)",
        "    Y = CHISQ(A,C)",
        "    PRINT X,Y",
        define=("VECTORS A,B,C",),
        data=vdata([10.0, 10.0, 10.0]) + vdata([12.0, 8.0]),
    )
    ok(result)
    assert_printout(
        result.printer,
        [
            "DATA A",
            "DATA B",
            "ERROR IN CHISQ DIMENSIONS",
            "ERROR IN CHISQ OPERAND",
            *scalars(("X.", 0.0), ("Y", 0.0)),
        ],
    )


def test_qconf() -> None:
    # chi^2 = 0.8 with nu = 2: Q = exp(-0.4).  chi^2 = (4+4+9+9)/10 = 2.6
    # with nu = 3: Q = erfc(sqrt 1.3) + sqrt(5.2/pi) exp(-1.3) (A&S
    # 26.4.4), 0.4574895468782.
    _, result = run(
        "    DATA A,B,C,D",
        "    X = QCONF(A,B)",
        "    Y = QCONF(C,D)",
        "    PRINT X,Y",
        define=("VECTORS A,B,C,D",),
        data=vdata([10.0, 10.0, 10.0])
        + vdata([12.0, 8.0, 10.0])
        + vdata([10.0, 10.0, 10.0, 10.0])
        + vdata([12.0, 8.0, 13.0, 7.0]),
    )
    ok(result)
    y = math.erfc(math.sqrt(1.3)) + math.sqrt(5.2 / math.pi) * math.exp(-1.3)
    assert math.isclose(y, 0.4574895468782, rel_tol=1e-12)
    assert_printout(
        result.printer,
        [
            *(f"DATA {n}" for n in "ABCD"),
            *scalars(("X.", 6.703200460356e-01), ("Y", y)),
        ],
    )
    assert "qconf-normalised" in result.reconstructions


def test_qconf_short_and_unequal() -> None:
    # Length < 2 gives 0 and unequal lengths 1.0, each with the error
    # line (LIB67 p.134).
    _, result = run(
        "    DATA A,B,C",
        "    X = QCONF(A,A)",
        "    Y = QCONF(B,C)",
        "    PRINT X,Y",
        define=("VECTORS A,B,C",),
        data=vdata([10.0]) + vdata([1.0, 2.0]) + vdata([1.0, 2.0, 3.0]),
    )
    ok(result)
    assert_printout(
        result.printer,
        [
            "DATA A",
            "DATA B",
            "DATA C",
            "ERROR IN QCONF DIMENSIONS",
            "ERROR IN QCONF DIMENSIONS",
            *scalars(("X.", 0.0), ("Y", 1.0)),
        ],
    )


# --------------------------------------------------------------- MODUL


def test_modul() -> None:
    # The remainder takes A's sign (call 84).
    _, result = run(
        "    INTEGERS I,J,K",
        "    K = -17",
        "    I = MODUL(17,5)",
        "    J = MODUL(K,5)",
        "    PRINT I,J",
        "    I = MODUL(1,0)",
    )
    assert result.halt is Halt.HANG
    assert result.detail == "GENIE: MODUL: division by zero"
    assert_printout(result.printer, scalars(("I.", 2), ("J", -2)))
    assert "modul-sign" in result.reconstructions


def test_modul_takes_integers() -> None:
    message = error(wrap("TP(Z).=SEQ", "    I = MODUL(X,5)", "END"))
    assert message == "argument 1 of MODUL must be an integer (LIB67 p.118)"


# --------------------------------------------------------------- RANDM


def _floats(line: str) -> list[float]:
    return [float(t) for t in re.findall(r"[+-]\d\.\d+e[+-]\d+", line)]


def test_randm() -> None:
    # A nonzero argument restarts from the seed; Z continues (LIB67
    # p.135).  The first number is 5^17 mod 2^47 / 2^47 (call 83).
    _, result = run(
        "    X = RANDM(1.0)",
        "    Y = RANDM(Z)",
        "    U2 = RANDM(1.0)",
        "    PRINT X,Y,U2",
    )
    ok(result)
    x, y, u2 = _floats(result.printer[0])
    assert u2 == x
    assert y != x
    assert all(0.0 <= v < 1.0 for v in (x, y, u2))
    assert math.isclose(x, 5**17 % 2**47 / 2**47, rel_tol=1e-11)
    assert math.isclose(y, 5**34 % 2**47 / 2**47, rel_tol=1e-11)
    assert "randm-generator" in result.reconstructions


def test_randm_z_first_starts_the_sequence() -> None:
    _, result = run("    X = RANDM(Z)", "    PRINT X")
    ok(result)
    (x,) = _floats(result.printer[0])
    assert math.isclose(x, 5**17 % 2**47 / 2**47, rel_tol=1e-11)


# ------------------------------------------------------- naming rules


def test_special_routine_named_is_an_error() -> None:
    message = error(
        wrap(
            "TP(Z).=SEQ",
            "    EXECUTE MADD(V,W)",
            "END",
            define=("VECTORS V,W",),
        )
    )
    assert message == f"MADD {_SPECIAL} (LIB67 p.18)"
    message = error(wrap("TP(Z).=SEQ", "    X = FXEXP(Y)", "END"))
    assert message == f"FXEXP {_SPECIAL} (LIB67 p.18)"


def test_special_routine_passed_is_an_error() -> None:
    message = error(
        wrap(
            "TP(Z).=SEQ",
            "    EXECUTE P(SMMPY)",
            "END",
            define=("FUNCTION P",),
        )
    )
    assert message == f"SMMPY {_SPECIAL} (LIB67 p.18)"


def test_call_is_not_a_function() -> None:
    assert error(wrap("TP(Z).=SEQ", "    EXECUTE CALL(X)", "END")) == _CALL


# ---------------------------------------------------------- Z argument


def test_z_argument_is_zero_on_the_b6_list() -> None:
    # Call 92: Z pushes the Z register's address, 0, not a <-Pn of 0.
    cs = compile67(
        wrap(
            "TP(Z).=SEQ",
            "    INTEGERS I,K",
            "    K = 7",
            "    I = MODUL(K,Z)",
            "END",
        )
    )
    ap1 = cs.programs[0].ap1
    assert " CLA+2 @Z,B6+1" in ap1
    assert "←P" not in ap1


def test_z_argument_reaches_callee() -> None:
    # The callee reads its parameter through the pushed address, 0.
    cs = compile67(
        wrap(
            "F(A,B)=A+B+1.0",
            "TP(Z).=SEQ",
            "    X = F(2.5,Z)",
            "    PRINT X",
            "END",
        )
    )
    result = run_1967(cs.programs, entry="TP")
    ok(result)
    assert_printout(result.printer, scalars(("X.", 3.5)))


# ------------------------------------------------------ sibling forms


def test_statistics_in_a_loop_do_not_leak() -> None:
    # Review Focus 3: a computed argument's <-Pn is freed on every pass.
    results = []
    for passes in (1, 300):
        _, result = run(
            "    INTEGER N",
            "    DATA A,B",
            f"    FOR N = 1,1,{passes}",
            "    X = MEAN(A+B) + CHISQ(A+B,B)",
            "    REPEAT",
            "    PRINT X",
            define=("VECTORS A,B",),
            data=vdata([1.0, 2.0]) + vdata([1.0, 2.0]),
        )
        ok(result)
        # MEAN = 3; CHISQ = (1-2)^2/2 + (2-4)^2/4 = 1.5.
        assert_printout(result.printer[-1:], scalars(("X.", 4.5)))
        results.append(result)
    once, many = results
    assert active_words(many.spirel) == active_words(once.spirel)
    for result in results:
        assert result.spirel.machine.b[6] == result.spirel.b6_start


def test_statistics_of_parameters_in_an_rseq() -> None:
    cs = compile67(
        wrap(
            "S(V,K).=RSEQ",
            "    RESULT = MEAN(V) + STNDV(V) + MODUL(K,3) + MAX(V)",
            "END",
            "TP(Z).=SEQ",
            "    INTEGER M",
            "    DATA W",
            "    M = 7",
            "    X = S(W,M)",
            "    PRINT X",
            "END",
            define=("VECTORS V,W", "INTEGER K", "FUNCTIONS S"),
        )
    )
    result = run_1967(cs.programs, entry="TP", data=vdata([1.0, 3.0]))
    ok(result)
    # 2 + 1 + 1 + 2 = 6.
    assert_printout(result.printer, ["DATA W", *scalars(("X.", 6.0))])


# ============================================ Task 9: matrices and PLOT


def mdata(values: list[list[float]]) -> str:
    """Return a matrix's DATA text: rows, columns, then the rows."""
    head = f"{len(values)}\n{len(values[0])}\n"
    return head + "".join(f"{x!r}\n" for row in values for x in row)


def values_of(result: RunResult[Spirel1968], name: str) -> list[list[float]]:
    """Return the elements of the external non-scalar NAME after a run,
    by row, as numbers.
    """
    s = result.spirel
    vt = s.lookup(name)
    assert vt is not None, name
    words = rows(s, vt)
    assert words is not None, name
    return [[number(w) for w in row] for row in words]


def vector_lines(name: str, values: list[float]) -> list[str]:
    return format_print_1967(
        [(name, Shape.VECTOR, [[float_word(x) for x in values]])]
    )


# --------------------------------------------------------------- CONVL


def test_convl() -> None:
    # The filter reversed (call 86): W_j = A1 B(j+1) + A2 B(j), j = 1..3,
    # so W = (1*2 + 2*1, 1*3 + 2*2, 1*4 + 2*3) = (4, 7, 10), of length
    # nB - nA + 1 = 3 (LIB67 p.62).
    _, result = run(
        "    DATA A,B",
        "    W = CONVL(A,B)",
        "    PRINT W",
        define=("VECTORS A,B,W",),
        data=vdata([1.0, 2.0]) + vdata([1.0, 2.0, 3.0, 4.0]),
    )
    ok(result)
    assert_printout(
        result.printer,
        ["DATA A", "DATA B", *vector_lines("W", [4.0, 7.0, 10.0])],
    )
    assert "convl-direction" in result.reconstructions


def test_convl_long_filter() -> None:
    # A longer than B: the error line and no operation (call 86).  The
    # store template (1967 p.95) then frees W and takes U*, which the
    # routine left null, so W is null: it does not keep its old value.
    _, result = run(
        "    DATA A,B",
        "    W = B",
        "    W = CONVL(A,B)",
        "    PRINT W",
        define=("VECTORS A,B,W",),
        data=vdata([1.0, 2.0, 3.0]) + vdata([1.0, 2.0]),
    )
    ok(result)
    assert result.printer == [
        "DATA A",
        "DATA B",
        "ERROR IN CONVL DIMENSIONS",
        "W",
    ]


def test_convl_of_null_and_integer_vectors() -> None:
    # A null operand is the OPERAND line (LIB67 p.62); an integer vector
    # is floated (call 89): (1,2) with (1,2,3) gives (1*2+2*1, 1*3+2*2).
    _, result = run(
        "    DATA K",
        "    W = CONVL(K,K+K+K)",
        "    U2 = CONVL(V,K)",
        "    PRINT W",
        define=("INTEGER VECTOR K", "VECTORS V,W,U2"),
        data="3\n1\n2\n3\n",
    )
    ok(result)
    # K = (1,2,3), 3K = (3,6,9): one dot product, 1*9 + 2*6 + 3*3 = 30.
    assert_printout(
        result.printer,
        ["DATA K", "ERROR IN CONVL OPERAND", *vector_lines("W", [30.0])],
    )


# --------------------------------------------------------------- CRCOR


def test_crcor_auto() -> None:
    # B is A: lags 0, 1, 2 of 1,2,3 are 1+4+9, 1*2+2*3, 1*3 (call 85).
    _, result = run(
        "    DATA A",
        "    W = CRCOR(A,A,Z)",
        "    PRINT W",
        define=("VECTORS A,W",),
        data=vdata([1.0, 2.0, 3.0]),
    )
    ok(result)
    assert_printout(
        result.printer, ["DATA A", *vector_lines("W", [14.0, 8.0, 3.0])]
    )
    assert "crcor-lags" in result.reconstructions


def test_crcor_cross() -> None:
    # Lags -1, 0, 1: (A1 B2, A1 B1 + A2 B2, A2 B1) = (4, 11, 6) (call 85).
    _, result = run(
        "    DATA A,B",
        "    W = CRCOR(A,B,Z)",
        "    PRINT W",
        define=("VECTORS A,B,W",),
        data=vdata([1.0, 2.0]) + vdata([3.0, 4.0]),
    )
    ok(result)
    assert_printout(
        result.printer,
        ["DATA A", "DATA B", *vector_lines("W", [4.0, 11.0, 6.0])],
    )


def test_crcor_shorter_and_too_long() -> None:
    # A shorter C keeps the lags nearest zero, centred from -(C div 2):
    # C = 1 is lag 0, 11; C = 2 is lags -1, 0.  Auto-correlation's C = 2
    # is lags 0, 1 of (1,2): 5, 2.  C above 2n-1 is the error line and
    # the longest result (LIB67 p.66).
    _, result = run(
        "    INTEGER N",
        "    DATA A,B",
        "    N = 2",
        "    W = CRCOR(A,B,1)",
        "    PRINT W",
        "    W = CRCOR(A,B,N)",
        "    PRINT W",
        "    W = CRCOR(A,A,N)",
        "    PRINT W",
        "    W = CRCOR(A,B,4)",
        "    PRINT W",
        define=("VECTORS A,B,W",),
        data=vdata([1.0, 2.0]) + vdata([3.0, 4.0]),
    )
    ok(result)
    assert_printout(
        result.printer,
        [
            "DATA A",
            "DATA B",
            *vector_lines("W", [11.0]),
            *vector_lines("W", [4.0, 11.0]),
            *vector_lines("W", [5.0, 2.0]),
            "ERROR IN CRCOR DIMENSIONS",
            *vector_lines("W", [4.0, 11.0, 6.0]),
        ],
    )


def test_crcor_errors() -> None:
    # Unequal lengths or a null vector: the error line and no operation
    # (LIB67 p.66); a floating C stops the run (p.66: an integer).
    _, result = run(
        "    DATA A,B",
        "    W = CRCOR(A,B,Z)",
        "    W = CRCOR(A,V,Z)",
        "    W = CRCOR(A,A,1.5)",
        define=("VECTORS A,B,V,W",),
        data=vdata([1.0, 2.0]) + vdata([3.0]),
    )
    assert result.halt is Halt.HANG
    assert result.detail == (
        "GENIE: CRCOR: the length 1.5 is not an integer >= 0"
    )
    assert result.printer == [
        "DATA A",
        "DATA B",
        "ERROR IN CRCOR DIMENSIONS",
        "ERROR IN CRCOR OPERAND",
    ]


# -------------------------------------------------------------- ORTHOG


def test_orthog() -> None:
    # Row 1 (3,4) / 5 = (0.6, 0.8); row 2 (1,0) less 0.6 (0.6, 0.8) is
    # (0.64, -0.48), of norm 0.8: (0.8, -0.6) (LIB67 p.127).
    _, result = run(
        "    DATA M",
        "    P = ORTHOG(M)",
        "    PRINT P",
        define=("MATRICES M,P",),
        data=mdata([[3.0, 4.0], [1.0, 0.0]]),
    )
    ok(result)
    want = format_print_1967(
        [
            (
                "P",
                Shape.MATRIX,
                [
                    [float_word(x) for x in r]
                    for r in [[0.6, 0.8], [0.8, -0.6]]
                ],
            )
        ]
    )
    assert_printout(result.printer, ["DATA M", *want])
    assert values_of(result, "M") == [[3.0, 4.0], [1.0, 0.0]]  # kept
    assert "orthog-threshold" in result.reconstructions


def test_orthog_dependent_rows() -> None:
    # (2,4) is twice (1,2): the error line and no operation (call 88),
    # and the store takes the null U* (as in test_convl_long_filter).
    _, result = run(
        "    DATA M",
        "    P = ORTHOG(M)",
        "    Q = ORTHOG(P)",
        "    PRINT P",
        define=("MATRICES M,P,Q",),
        data=mdata([[1.0, 2.0], [2.0, 4.0]]),
    )
    ok(result)
    assert result.printer == [
        "DATA M",
        "ERROR IN ORTHO DEPENDENT",
        "ERROR IN ORTHO OPERAND",
        "P",
    ]


# ---------------------------------------------------------------- VREV


def test_vrev() -> None:
    _, result = run(
        "    DATA V,K",
        "    EXECUTE VREV(V)",
        "    EXECUTE VREV(K)",
        "    EXECUTE VREV(W)",
        "    PRINT V,K",
        define=("VECTORS V,W", "INTEGER VECTOR K"),
        data=vdata([1.0, 2.0, 3.0]) + "2\n5\n6\n",
    )
    ok(result)
    k = format_print_1967(
        [("K", Shape.VECTOR, [[int_to_word(6), int_to_word(5)]])]
    )
    assert_printout(
        result.printer,
        [
            "DATA V",
            "DATA K",
            "ERROR IN VREV OPERAND",  # LIB67 p.155: "gives no result"
            *vector_lines("V", [3.0, 2.0, 1.0]),
            *k,
        ],
    )


def test_vrev_may_be_used_only_with_execute() -> None:
    assert (
        error(
            wrap(
                "TP(Z).=SEQ", "    W = VREV(V)", "END", define=("VECTORS V,W",)
            )
        )
        == "VREV may be used only with EXECUTE (1967 p.37)"
    )


# ---------------------------------------------------------------- DIAG


def _is_eigenvector(m: list[list[float]], e: list[float], lam: float) -> bool:
    me = [sum(m[i][j] * e[j] for j in range(len(e))) for i in range(len(m))]
    unit = math.isclose(sum(x * x for x in e), 1.0, rel_tol=1e-11)
    return unit and all(
        math.isclose(x, lam * y, rel_tol=1e-11, abs_tol=1e-11)
        for x, y in zip(me, e, strict=True)
    )


def test_diag_2x2() -> None:
    # One rotation of [[2,1],[1,2]]: theta = 0, t = 1, so A11 = 2 - 1 and
    # A22 = 2 + 1, the order call 87's rotations leave (LIB67 p.81).
    m = [[2.0, 1.0], [1.0, 2.0]]
    _, result = run(
        "    DATA M",
        "    EXECUTE DIAG(M,E,Z)",
        define=("MATRICES M,E",),
        data=mdata(m),
    )
    ok(result)
    got = values_of(result, "M")
    assert {got[0][0], got[1][1]} == {1.0, 3.0}
    assert got == [[1.0, 0.0], [0.0, 3.0]]
    e = values_of(result, "E")
    assert _is_eigenvector(m, [float(x) for x in e[0]], 1.0)
    assert _is_eigenvector(m, [float(x) for x in e[1]], 3.0)
    assert "diag-order" in result.reconstructions


def test_diag_3x3() -> None:
    # [[2,1,0],[1,2,1],[0,1,2]] has the eigenvalues 2 - sqrt 2, 2 and
    # 2 + sqrt 2, with the unit eigenvectors (1, -sqrt 2, 1)/2, (1, 0,
    # -1)/sqrt 2, (1, sqrt 2, 1)/2.  The default bound is 2^-48 of the
    # smallest diagonal element.
    m = [[2.0, 1.0, 0.0], [1.0, 2.0, 1.0], [0.0, 1.0, 2.0]]
    _, result = run(
        "    DATA M",
        "    EXECUTE DIAG(M,E,Z)",
        define=("MATRICES M,E",),
        data=mdata(m),
    )
    ok(result)
    got = values_of(result, "M")
    lams = [float(got[i][i]) for i in range(3)]
    want = sorted([2 - math.sqrt(2), 2.0, 2 + math.sqrt(2)])
    assert all(
        math.isclose(a, b, rel_tol=1e-11)
        for a, b in zip(sorted(lams), want, strict=True)
    )
    bound = 2.0**-48 * min(abs(x) for x in lams)
    assert all(
        abs(got[i][j]) <= bound for i in range(3) for j in range(3) if i != j
    )
    e = values_of(result, "E")
    for row, lam in zip(e, lams, strict=True):
        assert _is_eigenvector(m, [float(x) for x in row], lam)


def test_ttake() -> None:
    # An N x N upper triangular matrix of zeros: row i holds elements
    # i..N, its codeword's initial index i (LIB67 p.154, p.81).
    _, result = run(
        "    EXECUTE TTAKE(T,3)",
        "    T_(2,3) = 5.0",
        "    P = T_(2,3)",
        "    PRINT P",
        define=("MATRIX T",),
    )
    ok(result)
    assert_printout(result.printer, scalars(("P", 5.0)))
    s = result.spirel
    vt = s.lookup("T")
    assert vt is not None
    first, n = s.block(vt)
    assert n == 3
    mem = s.machine.mem
    assert initial_index(mem[vt]) == 1
    assert [initial_index(mem[first + i]) for i in range(3)] == [1, 2, 3]
    assert [len(r) for r in cells(s, vt)] == [3, 2, 1]
    assert [[number(w) for w in r] for r in rows(s, vt) or []] == [
        [0, 0, 0],
        [0, 5.0],
        [0],
    ]


def test_ttake_zero_frees_and_clears() -> None:
    # N = 0: "any storage for A is freed and A is cleared" (p.154).
    results = []
    for passes in (1, 300):
        _, result = run(
            "    INTEGER N",
            f"    FOR N = 1,1,{passes}",
            "    EXECUTE TTAKE(T,3)",
            "    REPEAT",
            "    EXECUTE TTAKE(T,0)",
            "    PRINT T",
            define=("MATRIX T",),
        )
        ok(result)
        assert result.printer == ["T"]
        results.append(result)
    once, many = results
    assert active_words(many.spirel) == active_words(once.spirel)


def test_ttake_then_diag() -> None:
    # TTAKE's form holds the upper triangle of [[2,1],[1,2]]; DIAG keeps
    # the form, with 0 off the diagonal (LIB67 p.81, p.154).
    _, result = run(
        "    EXECUTE TTAKE(T,2)",
        "    T_(1,1) = 2.0",
        "    T_(1,2) = 1.0",
        "    T_(2,2) = 2.0",
        "    EXECUTE DIAG(T,Z,Z)",
        "    P = T_(1,1)",
        "    Q = T_(2,2)",
        "    R2 = T_(1,2)",
        "    PRINT P,Q,R2",
        define=("MATRIX T",),
    )
    ok(result)
    assert_printout(
        result.printer, scalars(("P", 1.0), ("Q", 3.0), ("R2", 0.0))
    )


def test_diag_bound_and_errors() -> None:
    # A C above the off-diagonal elements leaves the matrix as it is; a
    # null A stops the run (LIB67 p.81: "Errors: none").
    _, result = run(
        "    DATA M",
        "    EXECUTE DIAG(M,Z,2.0)",
        "    PRINT M",
        "    EXECUTE DIAG(E,Z,Z)",
        define=("MATRICES M,E",),
        data=mdata([[2.0, 1.0], [1.0, 2.0]]),
    )
    assert result.halt is Halt.HANG
    assert result.detail == "GENIE: DIAG: A is not a matrix (LIB67 p.81)"
    want = format_print_1967(
        [
            (
                "M",
                Shape.MATRIX,
                [[float_word(x) for x in r] for r in [[2.0, 1.0], [1.0, 2.0]]],
            )
        ]
    )
    assert_printout(result.printer, ["DATA M", *want])


def test_triangular_operand_refused_elsewhere() -> None:
    # Call 93: only DIAG takes TTAKE's form.
    _, result = run(
        "    EXECUTE TTAKE(T,2)",
        "    W = T + T",
        define=("MATRICES T,W",),
    )
    assert result.halt is Halt.HANG
    assert result.detail == "GENIE: MADD: not a standard vector or matrix"
    assert "standard-forms-only" in result.reconstructions
    for line, name in [
        ("    PRINT T", "PRINT"),
        ("    PUNCH T", "PUNCH"),
        ("    W = T", "MCOPY"),
        ("    W = ORTHOG(T)", "ORTHO"),
        ("    I2 = COL(T)", "COL"),
        ("    EXECUTE SCRIBE(T,OUT)", "SCRIB"),
    ]:
        _, result = run(
            "    EXECUTE TTAKE(T,2)",
            line,
            "    CC=#END",
            "OUT FORMAT",
            "dd.d dd.d",
            define=("MATRICES T,W", "INTEGER I2"),
        )
        assert result.halt is Halt.HANG, line
        assert (
            result.detail == f"GENIE: {name}: not a standard vector or matrix"
        )


# ---------------------------------------------------------------- PLOT


def _stars(line: str) -> list[int]:
    """Return the positions, from 1, of the ``*``s on LINE."""
    return [k + 1 for k, ch in enumerate(line) if ch == "*"]


def page(points: dict[int, list[int]]) -> list[str]:
    """Return a page of PAGE_LINES lines, with ``*`` at the positions
    POINTS gives for each line (from 1).
    """
    out = []
    for line in range(1, PAGE_LINES + 1):
        chars = [" "] * PAGE_WIDTH
        for p in points.get(line, []):
            chars[p - 1] = "*"
        out.append("".join(chars).rstrip())
    return out


def test_plot_a_b() -> None:
    # x 0..2 across positions 1..108: x = 1 is at 1 + 53.5, a half, which
    # goes left, to 54.  y 2..0 down lines 1..60: y = 1 is at 1 + 29.5,
    # which goes up, to 30 (call 90).
    _, result = run(
        "    DATA A,B",
        "    EXECUTE PLOT(A,B)",
        define=("VECTORS A,B",),
        data=vdata([0.0, 1.0, 2.0]) + vdata([0.0, 1.0, 2.0]),
    )
    ok(result)
    lines = result.printer[2:]
    assert len(lines) == PAGE_LINES == 60
    assert _stars(lines[0]) == [108]
    assert _stars(lines[59]) == [1]
    assert _stars(lines[29]) == [54]
    assert lines == page({1: [108], 30: [54], 60: [1]})
    assert {"plot-layout", "printer-page"} <= result.reconstructions


def test_plot_page_layout() -> None:
    # The printed page: no axes, labels or scale (p.129-130's sketches
    # show directions only; call 90), blank lines kept, and several
    # points on one line.  x = (1, 4, 2, 3) over 1..4 is at 1 + 107 (x-1)
    # / 3: 1, 108, 36.67 -> 37 and 72.33 -> 72; y = (10, 10, 0, 5) over
    # 10..0 is at 1 + 59 (10-y) / 10: 1, 1, 60, and 30.5 -> 30.
    lines = plot_lines([1.0, 4.0, 2.0, 3.0], [10.0, 10.0, 0.0, 5.0])
    assert lines == page({1: [1, 108], 30: [72], 60: [37]})
    assert lines[0] == "*" + " " * 106 + "*"
    assert lines[1] == ""


def test_plot_z_b() -> None:
    # x is the index k; B constant puts both points on the middle line,
    # 30.5 -> 30 (call 90).
    _, result = run(
        "    DATA B",
        "    EXECUTE PLOT(Z,B)",
        define=("VECTORS B",),
        data=vdata([5.0, 5.0]),
    )
    ok(result)
    assert result.printer[1:] == page({30: [1, 108]})


def test_plot_a_z() -> None:
    # One line per index, from min at the top (LIB67 p.130).
    _, result = run(
        "    DATA A",
        "    EXECUTE PLOT(A,Z)",
        define=("VECTORS A",),
        data=vdata([1.0, 2.0, 3.0]),
    )
    ok(result)
    lines = result.printer[1:]
    assert [_stars(line) for line in lines] == [[1], [54], [108]]
    # More indices than a page has lines: one line each, on two pages.
    many = plot_lines([float(k % 7) for k in range(75)], None)
    assert len(many) == 75


def test_plot_null_operand() -> None:
    # A null operand, or both arguments Z (LIB67 p.130), prints the error
    # line, and the run goes on.
    _, result = run(
        "    DATA A",
        "    EXECUTE PLOT(A,B)",
        "    EXECUTE PLOT(Z,Z)",
        "    EXECUTE PLOT(B,Z)",
        "    X = 1.5",
        "    PRINT X",
        define=("VECTORS A,B",),
        data=vdata([1.0, 2.0]),
    )
    ok(result)
    assert_printout(
        result.printer,
        ["DATA A", *["ERROR IN PLOT OPERAND"] * 3, *scalars(("X.", 1.5))],
    )


def test_z_only_where_the_library_allows() -> None:
    # Z for a vector or matrix argument is LIB67's only for PLOT and for
    # DIAG's B (call 92).
    msg = error(
        wrap(
            "TP(Z).=SEQ",
            "    W = CONVL(Z,V)",
            "END",
            define=("VECTORS V,W",),
        )
    )
    assert msg == "argument 1 of CONVL must be a vector (LIB67)"


# --------------------------------------------------------- sibling forms


def test_task9_routines_in_a_loop_do_not_leak() -> None:
    # Review Focus 3: computed arguments and results, 300 passes.
    results = []
    for passes in (1, 300):
        _, result = run(
            "    INTEGER N",
            "    DATA A,B,M",
            f"    FOR N = 1,1,{passes}",
            "    W = CONVL(A+A,B) + CRCOR(A,A+A,2)",
            "    P = ORTHOG(M+M)",
            "    Q = M",
            "    EXECUTE DIAG(Q,E,Z)",
            "    EXECUTE VREV(B)",
            "    EXECUTE PLOT(A+A,Z)",
            "    REPEAT",
            "    PRINT W",
            define=("VECTORS A,B,W", "MATRICES M,P,Q,E"),
            data=vdata([1.0, 2.0])
            + vdata([3.0, 4.0, 5.0])
            + mdata([[2.0, 1.0], [1.0, 2.0]]),
        )
        ok(result)
        results.append(result)
    once, many = results
    # The last pass's B has been reversed passes - 1 times.
    # CONVL((2,4),B)_j = 2 B(j+1) + 4 B(j): (20, 26) for B = (3,4,5),
    # (28, 22) for (5,4,3); CRCOR(A,2A,2) is lags -1, 0: (A1 2A2, 2(A1^2
    # + A2^2)) = (4, 10).
    assert_printout(once.printer[-2:], vector_lines("W", [24.0, 36.0]))
    assert_printout(many.printer[-2:], vector_lines("W", [32.0, 32.0]))
    assert active_words(many.spirel) == active_words(once.spirel)
    for result in results:
        assert result.spirel.machine.b[6] == result.spirel.b6_start


def test_task9_routines_of_parameters_in_an_rseq() -> None:
    cs = compile67(
        wrap(
            "S(V,M).=RSEQ",
            "    W = CONVL(V,V) + CRCOR(V,V,1)",
            "    EXECUTE VREV(V)",
            "    EXECUTE DIAG(M,Z,Z)",
            "    EXECUTE PLOT(Z,V)",
            "    RESULT = W_1 + M_(2,2)",
            "END",
            "TP(Z).=SEQ",
            "    DATA U2,P",
            "    X = S(U2,P)",
            "    PRINT X,U2",
            "END",
            define=("VECTORS V,W,U2", "MATRICES M,P", "FUNCTIONS S"),
        )
    )
    result = run_1967(
        cs.programs,
        entry="TP",
        data=vdata([1.0, 2.0]) + mdata([[2.0, 1.0], [1.0, 2.0]]),
    )
    ok(result)
    # CONVL((1,2),(1,2)) = 1*2 + 2*1 = 4; CRCOR lag 0 = 5; M_(2,2) = 3.
    assert_printout(
        result.printer,
        [
            "DATA U2",
            "DATA P",
            *page({1: [1], 60: [108]}),
            *scalars(("X.", 12.0)),
            *vector_lines("U2", [2.0, 1.0]),
        ],
    )


# ------------------------------------------- MINDEX, MINSERT, MPATCH
#
# LIB67 p.113 (MINDEX), p.114 (MINSERT) and p.119 (MPATCH); planner's
# calls 93 and 94.  The inserted zeros are integer words, as STEX's are,
# so they read back as 0 (`values_of` gives numbers).


def codeword_of(result: RunResult[Spirel1968], name: str) -> int:
    s = result.spirel
    vt = s.lookup(name)
    assert vt is not None, name
    return s.machine.mem[vt]


def test_minsert_vector() -> None:
    # n = 2 zeros become elements 2 and 3; then n = 0 deletes element 2
    # "and all following".
    _, result = run(
        "    DATA V",
        "    EXECUTE MINSERT(2,2,V)",
        "    W = V",
        "    EXECUTE MINSERT(0,2,V)",
        define=("VECTORS V,W",),
        data=vdata([1.0, 2.0, 3.0]),
    )
    ok(result)
    assert values_of(result, "W") == [[1.0, 0, 0, 2.0, 3.0]]
    assert values_of(result, "V") == [[1.0]]


def test_minsert_deletes() -> None:
    _, result = run(
        "    DATA V",
        "    EXECUTE MINSERT(-1,2,V)",
        define=("VECTOR V",),
        data=vdata([1.0, 2.0, 3.0]),
    )
    ok(result)
    assert values_of(result, "V") == [[1.0, 3.0]]


def test_minsert_after_the_last() -> None:
    # "If argument r is null, MINSERT inserts n elements ... after the
    # last."
    _, result = run(
        "    DATA V",
        "    EXECUTE MINSERT(2,Z,V)",
        define=("VECTOR V",),
        data=vdata([1.0, 2.0, 3.0]),
    )
    ok(result)
    assert values_of(result, "V") == [[1.0, 2.0, 3.0, 0, 0]]


def test_minsert_rows_and_columns() -> None:
    # k = 1: a row of zeros becomes row 2; k = 2: column 1 deleted.
    _, result = run(
        "    DATA M",
        "    EXECUTE MINSERT(1,2,1,M)",
        "    P = M",
        "    EXECUTE MINSERT(-1,1,2,M)",
        "    K = ROW(M)",
        "    L = COL(M)",
        "    PRINT K,L",
        define=("MATRICES M,P", "INTEGERS K,L"),
        data=mdata([[1.0, 2.0], [3.0, 4.0]]),
    )
    ok(result)
    assert values_of(result, "P") == [[1.0, 2.0], [0, 0], [3.0, 4.0]]
    assert values_of(result, "M") == [[2.0], [0], [4.0]]
    assert_printout(result.printer[-1:], scalars(("K", 3), ("L", 1)))


def test_minsert_keeps_the_form() -> None:
    # After MINDEX(3,0,V) the elements are V_3, V_4, V_5; MINSERT(1,4,V)
    # puts a zero at index 4, and the form stays (initial index 3).
    _, result = run(
        "    DATA V",
        "    EXECUTE MINDEX(3,0,V)",
        "    EXECUTE MINSERT(1,4,V)",
        "    P = V_3",
        "    Q = V_4",
        "    R2 = V_5",
        "    K = LENGTH(V)",
        "    PRINT P,Q,R2,K",
        define=("VECTOR V", "INTEGER K"),
        data=vdata([1.0, 2.0, 3.0]),
    )
    ok(result)
    assert_printout(
        result.printer[-1:],
        scalars(("P", 1.0), ("Q", 0), ("R2", 2.0), ("K", 4)),
    )
    assert initial_index(codeword_of(result, "V")) == 3


def test_minsert_deleting_everything_frees() -> None:
    _, result = run(
        "    DATA V,M",
        "    EXECUTE MINSERT(0,1,V)",
        "    EXECUTE MINSERT(-2,1,2,M)",
        define=("VECTOR V", "MATRIX M"),
        data=vdata([1.0, 2.0]) + mdata([[1.0, 2.0], [3.0, 4.0]]),
    )
    ok(result)
    assert codeword_of(result, "V") == 0
    assert codeword_of(result, "M") == 0


@pytest.mark.parametrize(
    ("line", "detail"),
    [
        (
            "    EXECUTE MINSERT(-2,3,V)",
            "MINSE: element 3 is outside the vector (LIB67 p.114)",
        ),
        (
            "    EXECUTE MINSERT(1,5,V)",
            "MINSE: element 5 is outside the vector (LIB67 p.114)",
        ),
        (
            "    EXECUTE MINSERT(1,1,3,M)",
            "MINSE: k is 3, not 1 or 2 (LIB67 p.114)",
        ),
        (
            "    EXECUTE MINSERT(1,1,E)",
            "MINSE: the operand is not a vector or matrix (LIB67 p.114)",
        ),
        (
            "    EXECUTE MINSERT(1.0,1,V)",
            "MINSE: 1.0 is not an integer (LIB67 p.114)",
        ),
    ],
)
def test_minsert_errors_stop_the_run(line: str, detail: str) -> None:
    # "Errors: none": what p.114 does not cover stops the run (call 13).
    _, result = run(
        "    DATA V,M",
        line,
        define=("VECTORS V,E", "MATRIX M"),
        data=vdata([1.0, 2.0, 3.0]) + mdata([[1.0, 2.0], [3.0, 4.0]]),
    )
    assert result.halt is Halt.HANG
    assert result.detail == f"GENIE: {detail}"


def test_mpatch_vector_to_vector() -> None:
    # m = 2 elements of FV from element 2 into TV from element 1.
    _, result = run(
        "    DATA FV,TV",
        "    EXECUTE MPATCH(2,2,FV,1,TV)",
        define=("VECTORS FV,TV",),
        data=vdata([1.0, 2.0, 3.0]) + vdata([0.0, 0.0, 0.0]),
    )
    ok(result)
    assert values_of(result, "TV") == [[2.0, 3.0, 0.0]]
    assert values_of(result, "FV") == [[1.0, 2.0, 3.0]]


def test_mpatch_row_of_matrix() -> None:
    # p.119's chart, FM(i,j) to TM(k,l): "n rows x m cols, [what] as
    # n,m".  n = 1, m = 2: row 1 of M, from (1,1), into N at (2,1).
    _, result = run(
        "    DATA M,N",
        "    EXECUTE MPATCH(1,2,1,1,M,2,1,N)",
        define=("MATRICES M,N",),
        data=mdata([[1.0, 2.0], [3.0, 4.0]]) + mdata([[0.0, 0.0]] * 2),
    )
    ok(result)
    assert values_of(result, "N") == [[0.0, 0.0], [1.0, 2.0]]


def test_mpatch_six_arguments_are_not_a_form() -> None:
    # MPATCH(1,2,M,1,1,N) gives FM no i,j: no line of p.119's chart.
    message = error(
        wrap(
            "TP(Z).=SEQ",
            "    EXECUTE MPATCH(1,2,M,1,1,N)",
            "END",
            define=("MATRICES M,N",),
        )
    )
    assert message.startswith("MPATCH takes ([what],[from],[to])")
    assert message.endswith("(LIB67 p.119)")


@pytest.mark.parametrize(
    ("line", "name", "want"),
    [
        # FV to TM: "m elements into row k, [what] as 1,m".
        ("    EXECUTE MPATCH(1,2,1,FV,2,1,N)", "N", [[0, 0], [5.0, 6.0]]),
        # FV to TM: "n elements into col l, [what] as n,1".
        ("    EXECUTE MPATCH(2,1,1,FV,1,2,N)", "N", [[0, 5.0], [0, 6.0]]),
        # FM to TV: "m elements from row i, [what] as 1,m".
        ("    EXECUTE MPATCH(1,2,2,1,M,1,TV)", "TV", [[3.0, 4.0, 0]]),
        # FM to TV: "n elements from col j, [what] as n,1".
        ("    EXECUTE MPATCH(2,1,1,2,M,2,TV)", "TV", [[0, 2.0, 4.0]]),
    ],
)
def test_mpatch_between_vector_and_matrix(
    line: str, name: str, want: list[list[float]]
) -> None:
    _, result = run(
        "    DATA FV,M",
        "    EXECUTE MSPACE(N,2,2)",
        "    EXECUTE VSPACE(TV,3)",
        line,
        define=("VECTORS FV,TV", "MATRICES M,N"),
        data=vdata([5.0, 6.0]) + mdata([[1.0, 2.0], [3.0, 4.0]]),
    )
    ok(result)
    assert values_of(result, name) == want


def test_mpatch_from_a_computed_vector() -> None:
    # An input argument may be an expression (LIB67 p.18).
    _, result = run(
        "    DATA FV",
        "    EXECUTE VSPACE(TV,2)",
        "    EXECUTE MPATCH(2,1,FV+FV,1,TV)",
        define=("VECTORS FV,TV",),
        data=vdata([1.0, 2.0]),
    )
    ok(result)
    assert values_of(result, "TV") == [[2.0, 4.0]]


@pytest.mark.parametrize(
    ("line", "detail"),
    [
        (
            "    EXECUTE MPATCH(2,2,FV,2,TV)",
            "MPATC: the part is not inside both operands (LIB67 p.119)",
        ),
        (
            "    EXECUTE MPATCH(2,2,1,FV,1,1,N)",
            "MPATC: [what] is not in p.119's chart (LIB67 p.119)",
        ),
        (
            "    EXECUTE MPATCH(0,1,FV,1,TV)",
            "MPATC: [what] is not in p.119's chart (LIB67 p.119)",
        ),
        (
            "    EXECUTE MPATCH(1,1,E,1,TV)",
            "MPATC: an operand is not a vector or matrix (LIB67 p.119)",
        ),
    ],
)
def test_mpatch_errors_stop_the_run(line: str, detail: str) -> None:
    _, result = run(
        "    DATA FV,TV",
        "    EXECUTE MSPACE(N,2,2)",
        line,
        define=("VECTORS FV,TV,E", "MATRIX N"),
        data=vdata([1.0, 2.0]) + vdata([0.0, 0.0]),
    )
    assert result.halt is Halt.HANG
    assert result.detail == f"GENIE: {detail}"


def test_mindex_then_subscript() -> None:
    # MINDEX(0,0,V) makes V standard (it is already); MINDEX(3,0,V)
    # makes its first element V_3, which LENGTH still reads; PRINT takes
    # only standard forms (call 93).
    _, result = run(
        "    DATA V",
        "    EXECUTE MINDEX(0,0,V)",
        "    PRINT V",
        "    EXECUTE MINDEX(3,0,V)",
        "    P = V_3",
        "    Q = V_5",
        "    K = LENGTH(V)",
        "    PRINT P,Q,K",
        "    PRINT V",
        define=("VECTOR V", "INTEGER K"),
        data=vdata([1.0, 2.0, 3.0]),
    )
    assert result.halt is Halt.HANG
    assert result.detail == "GENIE: PRINT: not a standard vector or matrix"
    assert "standard-forms-only" in result.reconstructions
    assert_printout(
        result.printer[1:],
        [
            *vector_lines("V", [1.0, 2.0, 3.0]),
            *scalars(("P", 1.0), ("Q", 3.0), ("K", 3)),
        ],
    )


def test_mindex_matrix_and_back() -> None:
    # Rows from 2, columns from 5; ROW and COL still read it; all zeros
    # make it standard again, and PRINT takes it.
    _, result = run(
        "    DATA M",
        "    EXECUTE MINDEX(2,0,5,0,M)",
        "    P = M_(2,5)",
        "    Q = M_(3,6)",
        "    K = ROW(M)",
        "    L = COL(M)",
        "    PRINT P,Q,K,L",
        "    EXECUTE MINDEX(0,0,0,0,M)",
        "    PRINT M",
        define=("MATRIX M", "INTEGERS K,L"),
        data=mdata([[1.0, 2.0], [3.0, 4.0]]),
    )
    ok(result)
    assert_printout(
        result.printer[1:2],
        scalars(("P", 1.0), ("Q", 4.0), ("K", 2), ("L", 2)),
    )
    assert result.printer[2:] == format_print_1967(
        [
            (
                "M",
                Shape.MATRIX,
                [[float_word(x) for x in r] for r in [[1.0, 2.0], [3.0, 4.0]]],
            )
        ]
    )


def test_mindex_minus_z_is_index_zero() -> None:
    # "for i = zero, use -Z": the index field is 7777 (SP68 p.7).
    _, result = run(
        "    DATA V",
        "    EXECUTE MINDEX(-Z,0,V)",
        "    P = V_0",
        "    Q = V_1",
        "    PRINT P,Q",
        define=("VECTOR V",),
        data=vdata([1.0, 2.0]),
    )
    ok(result)
    assert_printout(result.printer[-1:], scalars(("P", 1.0), ("Q", 2.0)))
    cw = codeword_of(result, "V")
    assert cw >> 27 & 0o7777 == 0o7777
    assert initial_index(cw) == 0


def test_mindex_b_mod() -> None:
    # b = 2: V is indexed by B2, so V_(5,2) is its second element (1967
    # p.26 rule 12 loads 5 into B1 and 2 into B2); i = +0 keeps the
    # index.  Not standard: SCRIBE refuses it.
    _, result = run(
        "    DATA V",
        "    EXECUTE MINDEX(0,2,V)",
        "    P = V_(5,2)",
        "    PRINT P",
        "    EXECUTE SCRIBE(V,OUT)",
        "    CC=#END",
        "OUT FORMAT",
        "dd.d",
        define=("VECTOR V",),
        data=vdata([1.0, 2.0]),
    )
    assert result.halt is Halt.HANG
    assert result.detail == "GENIE: SCRIB: not a standard vector or matrix"
    assert_printout(result.printer[-1:], scalars(("P", 2.0)))
    cw = codeword_of(result, "V")
    assert cw >> 15 & 0o377 == 0o4
    assert initial_index(cw) == 1


def test_mindex_null_operand() -> None:
    # The line, then a stop: a null codeword does not tell the three
    # arguments of the vector form from the matrix form's five.
    _, result = run(
        "    EXECUTE MINDEX(3,0,V)",
        define=("VECTOR V",),
    )
    assert result.halt is Halt.HANG
    assert result.printer == ["ERROR IN MINDE OPERAND"]
    assert result.detail == (
        "GENIE: MINDE: the operand does not exist, so its form, and the "
        "number of arguments, is unknown (LIB67 p.113)"
    )


# -------------------------------------------------------- MTAKE, ATAKE


def test_mtake_three_dimensional() -> None:
    # A MATRIX holding a 2 x 3 x 4 array of data, its elements addressed
    # with three subscripts (1967 p.93, p.26 rule 12; call 94).
    _, result = run(
        "    EXECUTE MTAKE(C,2,3,4,3)",
        "    C_(2,3,4) = 5.0",
        "    P = C_(2,3,4)",
        "    Q = C_(1,1,1)",
        "    K = ROW(C)",
        "    L = COL(C)",
        "    PRINT P,Q,K,L",
        "    PRINT C",
        define=("MATRIX C", "INTEGERS K,L"),
    )
    assert result.halt is Halt.HANG
    assert result.detail == "GENIE: PRINT: not a standard vector or matrix"
    assert_printout(
        result.printer, scalars(("P", 5.0), ("Q", 0), ("K", 2), ("L", 3))
    )
    s = result.spirel
    vt = s.lookup("C")
    assert vt is not None
    mem = s.machine.mem
    planes = cells(s, vt)[0]  # row 1's codewords, the third level's
    assert [s.block(p)[1] for p in planes] == [4, 4, 4]
    assert mem[planes[0]] >> 15 & 0o377 == 0o10  # B3


def test_mtake_vector_and_matrix_are_standard() -> None:
    _, result = run(
        "    EXECUTE MTAKE(V,3,1)",
        "    EXECUTE MTAKE(M,2,3,2)",
        "    W = M + M",
        "    PRINT V,W",
        define=("VECTOR V", "MATRICES M,W"),
    )
    ok(result)
    assert values_of(result, "V") == [[0, 0, 0]]
    assert values_of(result, "W") == [[0, 0, 0], [0, 0, 0]]


def test_mtake_array_elements() -> None:
    # An ARRAY's lowest level holds its elements, null codewords, as
    # MSPACE's does (call 47): each may be given a vector.
    _, result = run(
        "    DATA V",
        "    EXECUTE MTAKE(C,2,2,2,3)",
        "    C_(2,1,2) = V",
        "    P = (C_(2,1,2))_2",
        "    EXECUTE MTAKE(D,3,1)",
        "    D_3 = V",
        "    Q = (D_3)_1",
        "    PRINT P,Q",
        define=("ARRAYS C,D", "VECTOR V"),
        data=vdata([7.0, 8.0]),
    )
    ok(result)
    assert_printout(result.printer[-1:], scalars(("P", 8.0), ("Q", 7.0)))


def test_mtake_dimension_below_one() -> None:
    # "If any Di < 1 ... MTAKE gives no result and prints an error
    # message": A is freed and clear, and the run goes on.
    _, result = run(
        "    INTEGER K",
        "    DATA M",
        "    K = 0",
        "    EXECUTE MTAKE(M,2,K,2)",
        "    PRINT K",
        define=("MATRIX M",),
        data=mdata([[1.0]]),
    )
    ok(result)
    assert result.printer[1] == "ERROR IN MTAKE DIMENSIONS"
    assert codeword_of(result, "M") == 0


@pytest.mark.parametrize("wrong", [1, 3, 6])
def test_mtake_computed_n(wrong: int) -> None:
    # N need not be a constant; one that is not the number of
    # dimensions given stops the run (call 94), too few or too many.
    _, result = run(
        "    INTEGER K",
        "    K = 2",
        "    EXECUTE MTAKE(M,2,3,K)",
        f"    K = {wrong}",
        "    EXECUTE MTAKE(M,2,3,K)",
        define=("MATRIX M",),
    )
    assert result.halt is Halt.HANG
    assert result.printer == ["ERROR IN MTAKE DIMENSIONS"]
    assert result.detail == (
        f"GENIE: MTAKE: N is {wrong}, not the number of its dimensions "
        "(LIB67 p.125)"
    )
    assert values_of(result, "M") == [[0, 0, 0], [0, 0, 0]]


def test_mtake_computed_arguments() -> None:
    # Computed scalars are pushed as ←Pn without the * bit (1967 p.91),
    # so N = K+K is checked against the B6-list: 2 is right for K+1 and
    # 3 (K = 1), and 4 is not (K = 2).
    body = ("    INTEGER K", "    EXECUTE MTAKE(M,K+1,3,K+K)")
    _, result = run(body[0], "    K = 1", body[1], define=("MATRIX M",))
    ok(result)
    assert values_of(result, "M") == [[0, 0, 0], [0, 0, 0]]
    _, result = run(body[0], "    K = 2", body[1], define=("MATRIX M",))
    assert result.halt is Halt.HANG
    assert result.printer == ["ERROR IN MTAKE DIMENSIONS"]
    assert result.detail == (
        "GENIE: MTAKE: N is 4, not the number of its dimensions (LIB67 p.125)"
    )


@pytest.mark.parametrize("wrong", [2, 4])
def test_atake_computed_n(wrong: int) -> None:
    _, result = run(
        "    INTEGER K",
        "    K = 3",
        "    EXECUTE ATAKE(Q,2,Z,3,K)",
        f"    K = {wrong}",
        "    EXECUTE ATAKE(Q,2,Z,3,K)",
        define=("ARRAY Q",),
    )
    assert result.halt is Halt.HANG
    assert result.printer == ["ERROR IN ATAKE DIMENSIONS"]
    assert result.detail == (
        f"GENIE: ATAKE: N is {wrong}, not the number of its dimensions "
        "(LIB67 p.26)"
    )


def test_atake_fills_elements() -> None:
    # Q_1 and Q_2 are vectors of three zeros (LIB67 p.26).  An ARRAY's
    # element's element is not a left side (1967 p.28: a subscripted
    # non-scalar denotes "a scalar element of a vector or matrix"), so
    # (Q_2)_3 is set through a copy.
    _, result = run(
        "    INTEGER K",
        "    EXECUTE ATAKE(Q,2,Z,3,3)",
        "    P = (Q_2)_3",
        "    V = Q_2",
        "    K = LENGTH(V)",
        "    V_3 = 1.0",
        "    Q_2 = V",
        "    R2 = (Q_2)_3",
        "    PRINT P,K,R2",
        define=("ARRAY Q", "VECTOR V"),
    )
    ok(result)
    assert_printout(result.printer, scalars(("P", 0), ("K", 3), ("R2", 1.0)))
    s = result.spirel
    vt = s.lookup("Q")
    assert vt is not None
    first, n = s.block(vt)
    assert n == 2
    assert [s.block(first + k)[1] for k in range(2)] == [3, 3]


def test_atake_matrix_elements() -> None:
    # A 2 x 2 ARRAY of 2 x 3 matrices: N = m + n + 1 = 5.
    _, result = run(
        "    EXECUTE ATAKE(Q,2,2,Z,2,3,5)",
        "    INFER MATRIX",
        "    W = Q_(2,1)",
        "    K = ROW(W)",
        "    L = COL(W)",
        "    P = (Q_(1,2))_(2,3)",
        "    PRINT K,L,P",
        define=("ARRAY Q", "MATRIX W", "INTEGERS K,L"),
    )
    ok(result)
    assert_printout(result.printer, scalars(("K", 2), ("L", 3), ("P", 0)))


def test_atake_dimension_below_one() -> None:
    _, result = run(
        "    EXECUTE ATAKE(Q,2,Z,0,3)",
        define=("ARRAY Q",),
    )
    ok(result)
    assert result.printer == ["ERROR IN ATAKE DIMENSIONS"]
    assert codeword_of(result, "Q") == 0


@pytest.mark.parametrize(
    ("line", "message"),
    [
        (
            "    EXECUTE MTAKE(C,2,3,3)",
            "MTAKE: 2 dimensions given, N is 3 (LIB67 p.125)",
        ),
        (
            "    EXECUTE MTAKE(V,2,3,2)",
            "MTAKE: a vector has one dimension (LIB67 p.125)",
        ),
        (
            "    EXECUTE MTAKE(C,2,1)",
            "MTAKE: a matrix has two or more dimensions (LIB67 p.125)",
        ),
        (
            "    EXECUTE MTAKE(Q,1,1,1,1,1,1,6)",
            (
                "MTAKE takes A, a vector, matrix or ARRAY, then 1 to 5 "
                "scalars and N (LIB67 p.125)"
            ),
        ),
        (
            "    EXECUTE ATAKE(Q,2,3,2)",
            "ATAKE takes A, an ARRAY, then 3 to 6 scalars and N (LIB67 p.26)",
        ),
        (
            "    EXECUTE ATAKE(Q,2,3,Z,3)",
            (
                "ATAKE: one Z, with dimensions before and after it, separates "
                "D1 ... Dm from D1 ... Dn (LIB67 p.26)"
            ),
        ),
        (
            "    EXECUTE ATAKE(Q,2,Z,3,4)",
            "ATAKE: 3 arguments between A and N, N is 4 (LIB67 p.26)",
        ),
        (
            "    EXECUTE ATAKE(C,2,Z,3,3)",
            "ATAKE takes A, an ARRAY, then 3 to 6 scalars and N (LIB67 p.26)",
        ),
        (
            "    EXECUTE MINDEX(1,V)",
            (
                "MINDEX takes (i,b,V) for a vector or (ir,br,ic,bc,M) for a "
                "matrix (LIB67 p.113)"
            ),
        ),
        (
            "    EXECUTE MINDEX(1,0,C)",
            (
                "MINDEX takes (i,b,V) for a vector or (ir,br,ic,bc,M) for a "
                "matrix (LIB67 p.113)"
            ),
        ),
        (
            "    EXECUTE MINSERT(1,1,V+V)",
            (
                "MINSERT's last argument is output, and must be given as a "
                "simple name (LIB67 p.18)"
            ),
        ),
        (
            "    P = MINDEX(1,0,V)",
            "MINDEX may be used only with EXECUTE (1967 p.37)",
        ),
    ],
)
def test_variable_args_errors(line: str, message: str) -> None:
    got = error(
        wrap(
            "TP(Z).=SEQ",
            line,
            "END",
            define=("VECTOR V", "MATRIX C", "ARRAY Q"),
        )
    )
    assert got == message


def test_only_complex_names_are_left_unimplemented() -> None:
    # After Task 10 the routines of p.8 refused as not implemented yet
    # are the complex ones and the transforms of Task 19.
    left = set(RECOGNISED_1967) - set(_COMPLEX_1967)
    assert left == {"FFT", "FTRAN", "RTRAN"}


def test_task10_routines_in_a_loop_do_not_leak() -> None:
    # Review Focus 3: 300 passes of each, with computed arguments.
    results = []
    for passes in (1, 300):
        _, result = run(
            "    INTEGER N",
            "    DATA V,M",
            "    EXECUTE VSPACE(TV,1)",
            f"    FOR N = 1,1,{passes}",
            "    EXECUTE MINSERT(N-N+2,Z,V)",
            "    EXECUTE MINSERT(-2,4,V)",
            "    EXECUTE MINDEX(N+2,0,V)",
            "    EXECUTE MINDEX(0,0,V)",
            "    EXECUTE MINSERT(1,1,2,M)",
            "    EXECUTE MINSERT(-1,1,2,M)",
            "    EXECUTE MPATCH(1,2,V+V,1,TV)",
            "    EXECUTE MTAKE(C,2,N-N+3,4,3)",
            "    EXECUTE MTAKE(D,2,3,2)",
            "    D_(1,2) = V",
            "    EXECUTE ATAKE(Q,2,Z,3,2,4)",
            "    REPEAT",
            "    PRINT V,TV",
            define=("VECTORS V,TV", "MATRICES M,C", "ARRAYS D,Q"),
            data=vdata([1.0, 2.0, 3.0]) + mdata([[1.0, 2.0], [3.0, 4.0]]),
        )
        ok(result)
        results.append(result)
    once, many = results
    for result in results:
        # STEX's REORGANIZATION lines (call 21) come between.
        lines = [x for x in result.printer if x != "REORGANIZATION"]
        assert_printout(lines[2:4], vector_lines("V", [1.0, 2.0, 3.0]))
        assert values_of(result, "TV") == [[4.0]]
        assert values_of(result, "M") == [[1.0, 2.0], [3.0, 4.0]]
        assert result.spirel.machine.b[6] == result.spirel.b6_start
    assert active_words(many.spirel) == active_words(once.spirel)


def test_task10_routines_of_parameters_in_an_rseq() -> None:
    cs = compile67(
        wrap(
            "S(V,M,TV).=RSEQ",
            "    EXECUTE MINSERT(1,Z,V)",
            "    EXECUTE MPATCH(1,2,2,1,M,1,TV)",
            "    EXECUTE MINDEX(2,0,V)",
            "    RESULT = V_5",
            "    EXECUTE MINDEX(0,0,V)",
            "    EXECUTE MTAKE(M,2,3,2)",
            "END",
            "TP(Z).=SEQ",
            "    DATA U2,P",
            "    EXECUTE VSPACE(W,3)",
            "    Y = S(U2,P,W)",
            "    PRINT Y,U2,W",
            "END",
            define=("VECTORS V,TV,U2,W", "MATRICES M,P", "FUNCTIONS S"),
        )
    )
    result = run_1967(
        cs.programs,
        entry="TP",
        data=vdata([1.0, 2.0, 3.0]) + mdata([[1.0, 2.0], [3.0, 4.0]]),
    )
    ok(result)
    # V = 1,2,3,0 from index 2: V_5 is the inserted 0.
    assert values_of(result, "U2") == [[1.0, 2.0, 3.0, 0]]
    assert values_of(result, "W") == [[3.0, 4.0, 0]]
    assert values_of(result, "P") == [[0, 0, 0], [0, 0, 0]]
    assert_printout(result.printer[2:3], scalars(("Y", 0)))

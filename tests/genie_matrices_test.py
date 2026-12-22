"""Tests for the 1967 vector and matrix stand-ins and their code."""

from __future__ import annotations

from fractions import Fraction
from typing import TYPE_CHECKING

import pytest

from r1_emulator.cpu import Halt
from r1_emulator.genie.compiler import CompiledSet
from r1_emulator.genie.library import Shape
from r1_emulator.genie.run import RunResult, run_1967
from r1_emulator.genie.runtime import STAR, rows
from r1_emulator.genie.runtime67 import STAND_INS_67, format_print_1967
from r1_emulator.spirel import Spirel1968
from r1_emulator.word import float_word, int_to_word

from .support import linalg
from .support.genie import assert_printout, compile67

if TYPE_CHECKING:
    from collections.abc import Sequence

_STORAG = 0o100  # STEX's count of inactive words, bits 1-15 (SP68 p.73)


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


def vdata(values: list[float]) -> str:
    """Return a vector's DATA text: its length, then its elements (1967
    p.38).
    """
    return "".join(f"{x!r}\n" for x in [len(values), *values])


def mdata(values: Sequence[Sequence[float]]) -> str:
    """Return a matrix's DATA text: its rows and columns, then its rows
    (1967 p.38).  An int is written as an integer.
    """
    head = f"{len(values)}\n{len(values[0])}\n"
    return head + "".join(f"{x!r}\n" for row in values for x in row)


def vector(values: list[Fraction] | list[float]) -> list[list[int]]:
    return [[float_word(float(x)) for x in values]]


def matrix(
    values: list[list[Fraction]] | list[list[float]],
) -> list[list[int]]:
    return [[float_word(float(x)) for x in row] for row in values]


def value(result: RunResult[Spirel1968], name: str) -> list[list[int]] | None:
    """Return the words of the external non-scalar NAME after a run."""
    s = result.spirel
    vt = s.lookup(name)
    assert vt is not None, name
    return rows(s, vt)


def free_words(result: RunResult[Spirel1968]) -> int:
    """Return the number of inactive words in the STEX domain."""
    return result.spirel.machine.mem[_STORAG] >> 39 & 0o77777


def test_vector_arithmetic() -> None:
    a, b = [1.0, 2.0, 3.0], [0.5, 0.25, 2.0]
    _, result = run(
        "    DATA A,B",
        "    C = A + B",
        "    D = A - B",
        "    S = A*B",
        "    E = 2.0 A",
        "    F = A/4.0",
        "    PRINT C,D,S,E,F",
        define=("VECTORS A,B,C,D,E,F",),
        data=vdata(a) + vdata(b),
    )
    ok(result)
    v = Shape.VECTOR
    want = format_print_1967(
        [
            ("C", v, vector([x + y for x, y in zip(a, b, strict=True)])),
            ("D", v, vector([x - y for x, y in zip(a, b, strict=True)])),
            (
                "S.",
                Shape.SCALAR,
                [[float_word(sum(x * y for x, y in zip(a, b, strict=True)))]],
            ),
            ("E", v, vector([2.0 * x for x in a])),
            ("F", v, vector([x / 4.0 for x in a])),
        ]
    )
    assert_printout(result.printer, ["DATA A", "DATA B", *want])


def _product(
    x: list[list[Fraction]], y: list[list[Fraction]]
) -> list[list[Fraction]]:
    return [
        [
            sum((r[t] * y[t][j] for t in range(len(y))), Fraction(0))
            for j in range(len(y[0]))
        ]
        for r in x
    ]


def test_matrix_products() -> None:
    m = [[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]]
    n = [[0.5, 1.0], [2.0, -1.0], [0.0, 3.0]]
    v = [1.0, 0.5, -2.0]
    _, result = run(
        "    INTEGERS H,K,L",
        "    DATA M,N,V",
        "    P = M*N",
        "    W = M*V",
        "    X = V*N",
        "    T = TRAN(M)",
        "    H = ROW(M), K = COL(M), L = LENGTH(V)",
        "    PRINT P,W,X,T,H,K,L",
        define=("MATRICES M,N,P,T", "VECTORS V,W,X"),
        data=mdata(m) + mdata(n) + vdata(v),
    )
    ok(result)
    fm = [[Fraction(x) for x in r] for r in m]
    fn = [[Fraction(x) for x in r] for r in n]
    fv = [Fraction(x) for x in v]
    column = [[x] for x in fv]  # M*V takes V as a column (LIB67 p.116)
    want = format_print_1967(
        [
            ("P", Shape.MATRIX, matrix(_product(fm, fn))),
            ("W", Shape.VECTOR, vector([r[0] for r in _product(fm, column)])),
            ("X.", Shape.VECTOR, matrix(_product([fv], fn))),
            (
                "T",
                Shape.MATRIX,
                matrix([list(c) for c in zip(*fm, strict=True)]),
            ),
            ("H", Shape.SCALAR, [[int_to_word(2)]]),
            ("K", Shape.SCALAR, [[int_to_word(3)]]),
            ("L", Shape.SCALAR, [[int_to_word(3)]]),
        ]
    )
    assert_printout(result.printer, ["DATA M", "DATA N", "DATA V", *want])


def test_integer_matrix_is_floated() -> None:
    # p.97: an integer non-scalar is floated by MFLT before it is mixed.
    im = [[1, 2], [3, 4]]
    m2 = [[0.5, 0.25], [-1.0, 2.0]]
    cs, result = run(
        "    DATA KM,M2",
        "    Q = KM + M2",
        "    PRINT Q",
        define=("INTEGER MATRIX KM", "MATRICES M2,Q"),
        data=mdata(im) + mdata(m2),
    )
    ok(result)
    assert "MFLT" in cs.programs[0].ap1
    want = format_print_1967(
        [
            (
                "Q",
                Shape.MATRIX,
                matrix(
                    [
                        [x + y for x, y in zip(a, b, strict=True)]
                        for a, b in zip(im, m2, strict=True)
                    ]
                ),
            )
        ]
    )
    assert_printout(result.printer, ["DATA KM", "DATA M2", *want])
    q = value(result, "Q")
    assert q is not None
    assert all(w >> 48 != 0 for r in q for w in r)  # floating point


def test_operands_survive() -> None:
    # LIB67 p.103-124: an operand which is not U* is not destroyed, and
    # a new U* frees the old (planner's call 10).  The program is run
    # with N = 0 and N = 2: its storage is the same, so a word not freed
    # would show in STEX's count of inactive words.
    a, b = [1.0, 2.0, 3.0], [0.5, 0.25, 2.0]
    body = (
        "    INTEGER N",
        "    DATA A,B,N",
        "    FOR J = 1, 1, N",
        "    C = A + B",
        "    C = (A + B) - A",
        "    ERASE C",
        "    REPEAT",
    )
    define = ("VECTORS A,B,C",)
    _, before = run(*body, define=define, data=vdata(a) + vdata(b) + "0\n")
    ok(before)
    _, result = run(*body, define=define, data=vdata(a) + vdata(b) + "2\n")
    ok(result)
    assert value(result, "A") == vector(a)
    assert value(result, "B") == vector(b)
    assert value(result, "C") is None
    assert result.spirel.machine.mem[result.spirel.accumulator] == 0
    assert free_words(result) == free_words(before)


def test_madd_dimensions_differ() -> None:
    # LIB67 p.103: the subset of the larger, and an error message.
    _, result = run(
        "    DATA A,B",
        "    C = A + B",
        "    PRINT C",
        define=("VECTORS A,B,C",),
        data=vdata([1.0, 2.0, 3.0]) + vdata([0.5, 0.25]),
    )
    ok(result)
    want = format_print_1967([("C", Shape.VECTOR, vector([1.5, 2.25]))])
    assert_printout(
        result.printer, ["DATA A", "DATA B", "ERROR IN MADD DIMENSIONS", *want]
    )


def test_array_elements() -> None:
    # Planner's call 47: VSPACE of an ARRAY makes null elements; an
    # element is stored as a non-scalar and read at two levels (p.26).
    # ERASE frees the elements' blocks with the ARRAY's (its a-bit):
    # run with N = 0 and N = 1, STEX's count of inactive words is the
    # same.
    v = [1.0, 2.0, 3.0]
    body = (
        "    INTEGER N",
        "    DATA V,N",
        "    FOR J = 1, 1, N",
        "    EXECUTE VSPACE(Q,2)",
        "    Q_1 = V",
        "    Q_2 = 2.0 V",
        "    A = (Q_2)_3",
        "    PRINT A",
        "    ERASE Q",
        "    REPEAT",
    )
    define = ("ARRAY Q", "VECTOR V")
    _, before = run(*body, define=define, data=vdata(v) + "0\n")
    ok(before)
    _, result = run(*body, define=define, data=vdata(v) + "1\n")
    ok(result)
    want = format_print_1967([("A", Shape.SCALAR, [[float_word(2.0 * v[2])]])])
    assert_printout(result.printer, ["DATA V", "DATA N", *want])
    assert value(result, "Q") is None
    assert free_words(result) == free_words(before)


def test_array_element_stores() -> None:
    v = [1.0, 2.0, 3.0]
    _, result = run(
        "    DATA V",
        "    EXECUTE VSPACE(Q,2)",
        "    Q_1 = V",
        "    Q_2 = 2.0 V",
        "    W = Q_2 - V",
        "    PRINT W",
        define=("ARRAY Q", "VECTORS V,W"),
        data=vdata(v),
    )
    ok(result)
    s = result.spirel
    mem = s.machine.mem
    q = s.lookup("Q")
    assert q is not None
    assert mem[q] & 1 << 26  # the a-bit: its elements are codewords
    first, n = s.block(q)
    assert n == 2
    assert rows(s, first) == vector(v)
    assert rows(s, first + 1) == vector([2.0 * x for x in v])
    want = format_print_1967([("W", Shape.VECTOR, vector(v))])
    assert_printout(result.printer, ["DATA V", *want])


def test_print_and_data_of_matrices() -> None:
    first = [[1.0, 2.0], [3.0, 4.0]]
    second = [[5.0], [6.0], [7.0]]
    _, result = run(
        "    DATA M",
        "    PRINT M",
        "    DATA M",
        "    PRINT M",
        define=("MATRIX M",),
        data=mdata(first) + mdata(second),
    )
    ok(result)
    want = [
        "DATA M",
        "M",
        "  1,1 +1.000000000000e+00 +2.000000000000e+00",
        "  2,1 +3.000000000000e+00 +4.000000000000e+00",
        "DATA M",
        "M",
        "  1,1 +5.000000000000e+00",
        "  2,1 +6.000000000000e+00",
        "  3,1 +7.000000000000e+00",
    ]
    assert result.printer == want
    assert value(result, "M") == matrix(second)
    m = result.spirel.lookup("M")
    assert m is not None
    assert result.spirel.machine.mem[m] & STAR


def test_punch_read_vector_round_trip() -> None:
    v = [1.5, -2.0, 0.125]
    define = ("VECTOR V", "MATRIX M")
    mat = [[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]]
    _, punched = run(
        "    DATA V,M",
        "    PUNCH V,M",
        define=define,
        data=vdata(v) + mdata(mat),
    )
    ok(punched)
    _, result = run(
        "    READ V,M",
        "    PRINT V,M",
        define=define,
        data_frames=tuple(punched.punch),
    )
    ok(result)
    assert value(result, "V") == vector(v)
    assert value(result, "M") == matrix(mat)
    want = format_print_1967(
        [("V", Shape.VECTOR, vector(v)), ("M", Shape.MATRIX, matrix(mat))]
    )
    assert result.printer == want


def test_dpunch_then_data_of_a_vector() -> None:
    # Planner's call 51: DPUNCH punches what DATA reads back.
    v = [1.5, -2.0]
    define = ("VECTOR V", "INTEGER MATRIX K")
    _, punched = run(
        "    DATA V,K",
        "    DPUNCH V,K",
        define=define,
        data=vdata(v) + "1\n2\n7\n-8\n",
    )
    ok(punched)
    _, result = run(
        "    DATA V,K",
        define=define,
        data_frames=tuple(punched.punch),
    )
    ok(result)
    assert value(result, "V") == vector(v)
    assert value(result, "K") == [[int_to_word(7), int_to_word(-8)]]


def test_stand_ins_are_listed() -> None:
    # Ruling F3: the names this task registers, LIB67's.
    assert {
        "VSPAC",
        "MSPAC",
        "MCOPY",
        "MFLT",
        "LENGT",
        "ROW",
        "COL",
        "MADD",
        "MSUB",
        "SMMPY",
        "SMDIV",
        "MMPY",
        "TRAN",
        "INV",
        "DET",
        "SOLN",
        "MPOWE",
    } <= set(STAND_INS_67)


# ------------------------------------------- formulas of two formulas
#
# 1967 p.29: "Temporary storage for non-scalars is always on the
# B6-list"; p.94-95: U* is saved by taking a B6-list word as its
# codeword, without STEX's free of the target.


def _f(values: list[float]) -> list[Fraction]:
    return [Fraction(x) for x in values]


def _fm(values: list[list[float]]) -> list[list[Fraction]]:
    return [_f(r) for r in values]


def _add(
    x: list[Fraction], y: list[Fraction], sign: int = 1
) -> list[Fraction]:
    return [a + sign * b for a, b in zip(x, y, strict=True)]


def _madd(
    x: list[list[Fraction]], y: list[list[Fraction]]
) -> list[list[Fraction]]:
    return [_add(a, b) for a, b in zip(x, y, strict=True)]


def test_vector_formula_of_two_formulas() -> None:
    v, u = [1.5, -2.0, 4.0], [0.25, 3.0, -1.0]
    _, result = run(
        "    DATA V,U",
        "    W = (V+V) - (V+V)",
        "    X = (V+U) - (V-U)",
        "    H = (V+U)*(V-U)",
        "    PRINT W,X,H",
        define=("VECTORS V,U,W,X",),
        data=vdata(v) + vdata(u),
    )
    ok(result)
    fv, fu = _f(v), _f(u)
    plus, minus = _add(fv, fu), _add(fv, fu, -1)
    dot = sum((a * b for a, b in zip(plus, minus, strict=True)), Fraction(0))
    assert value(result, "W") == vector(_add(_add(fv, fv), _add(fv, fv), -1))
    assert value(result, "X") == vector(_add(plus, minus, -1))
    want = format_print_1967(
        [
            ("W", Shape.VECTOR, vector([Fraction(0)] * 3)),
            ("X.", Shape.VECTOR, vector(_add(plus, minus, -1))),
            ("H", Shape.SCALAR, [[float_word(float(dot))]]),
        ]
    )
    assert_printout(result.printer, ["DATA V", "DATA U.", *want])


def test_matrix_product_of_two_formulas() -> None:
    a = [[1.0, 2.0], [3.0, 4.0]]
    b = [[0.5, -1.0], [2.0, 0.0]]
    c = [[1.0, 0.0, 2.0], [-1.0, 3.0, 1.0]]
    d = [[0.0, 1.0, 1.0], [2.0, 0.5, -2.0]]
    _, result = run(
        "    DATA A,B,C,D",
        "    P = (A+B)*(C+D)",
        define=("MATRICES A,B,C,D,P",),
        data=mdata(a) + mdata(b) + mdata(c) + mdata(d),
    )
    ok(result)
    want = _product(_madd(_fm(a), _fm(b)), _madd(_fm(c), _fm(d)))
    assert value(result, "P") == matrix(want)


def test_formula_nested_three_deep() -> None:
    v, u = [1.0, 2.0, -3.0], [0.5, -0.25, 8.0]
    _, result = run(
        "    DATA V,U",
        "    W = (((V+U) - (V-U)) + ((V+V) - (U+U))) - ((U+V) + (U-V))",
        define=("VECTORS V,U,W",),
        data=vdata(v) + vdata(u),
    )
    ok(result)
    fv, fu = _f(v), _f(u)
    inner = _add(
        _add(_add(fv, fu), _add(fv, fu, -1), -1),
        _add(_add(fv, fv), _add(fu, fu), -1),
    )
    want = _add(inner, _add(_add(fu, fv), _add(fu, fv, -1)), -1)
    assert value(result, "W") == vector(want)
    s = result.spirel
    assert s.machine.b[6] == s.b6_start  # the temporaries were popped


def test_formula_temporaries_do_not_leak() -> None:
    # The same program run with N = 0 and N = 3: each temporary's block
    # is freed when the formula is done, so STEX's count of inactive
    # words is the same.
    v, u = [1.0, 2.0, 3.0], [4.0, 5.0, 6.0]
    body = (
        "    INTEGER N",
        "    DATA V,U,N",
        "    FOR J = 1, 1, N",
        "    W = ((V+U) - (V-U)) + ((V+V) - (U+U))",
        "    ERASE W",
        "    REPEAT",
    )
    define = ("VECTORS V,U,W",)
    _, before = run(*body, define=define, data=vdata(v) + vdata(u) + "0\n")
    ok(before)
    _, result = run(*body, define=define, data=vdata(v) + vdata(u) + "3\n")
    ok(result)
    assert free_words(result) == free_words(before)
    assert result.spirel.machine.b[6] == result.spirel.b6_start


# ------------------------------------------- INV, DET, SOLN, MPOWE
#
# LIB67 p.96 (INV), p.80 (DET), p.148 (SOLN), p.121 (MPOWE).  The oracle
# is exact (`tests.support.linalg`); the stand-ins eliminate in floats,
# so results are compared within `assert_printout`'s tolerance.

_M = [[4.0, 1.0, 2.0], [1.0, 3.0, 0.0], [2.0, 0.0, 5.0]]  # det 43 (F7)
_V = [1.0, 2.0, 3.0]


def test_inv_det_soln() -> None:
    # INV of a 3 x 4 matrix: the inverse of its left square, and in
    # column 4 the solution of the system whose constants are column 4
    # (LIB67 p.96).
    aug = [[*row, x] for row, x in zip(_M, _V, strict=True)]
    _, result = run(
        "    DATA M,V,A",
        "    N = INV(M)",
        "    D = DET(M)",
        "    X = SOLN(M,V)",
        "    Q = INV(A)",
        "    PRINT N,D,X,Q",
        define=("MATRICES M,N,A,Q", "VECTORS V,X"),
        data=mdata(_M) + vdata(_V) + mdata(aug),
    )
    ok(result)
    fm, fv = linalg.fractions(_M), linalg.fractions([_V])[0]
    inverse = linalg.inverse(fm)
    solution = linalg.solve(fm, fv)
    assert linalg.determinant(fm) == 43
    want = format_print_1967(
        [
            ("N", Shape.MATRIX, matrix(inverse)),
            ("D", Shape.SCALAR, [[float_word(43.0)]]),
            ("X.", Shape.VECTOR, vector(solution)),
            (
                "Q",
                Shape.MATRIX,
                matrix(
                    [[*r, x] for r, x in zip(inverse, solution, strict=True)]
                ),
            ),
        ]
    )
    assert_printout(result.printer, ["DATA M", "DATA V", "DATA A", *want])
    assert "D     +4.300000000000e+01" in result.printer  # exactly
    assert value(result, "M") == matrix(_M)  # not destroyed (p.96)
    assert value(result, "V") == vector(_V)


def test_inv_leaves_the_determinant_in_t7() -> None:
    # LIB67 p.96: "The determinant of A is given in T7 on exit".  The
    # store template's STEX call uses T7, so it is read by AP2 right
    # after INV's return, from INV's own call.
    _, result = run(
        "    DATA M",
        "    N = INV(M)",
        "          T7  STO     DI",
        "    PRINT DI",
        define=("MATRICES M,N",),
        data=mdata(_M),
    )
    ok(result)
    assert result.printer[-1].split() == ["DI", "+4.300000000000e+01"]


def test_det_of_a_matrix_not_square() -> None:
    # LIB67 p.80: "If A is not square, DET gives result = 0 and prints
    # an error message".
    _, result = run(
        "    DATA A",
        "    D = DET(A)",
        "    PRINT D",
        define=("MATRIX A",),
        data=mdata([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]]),
    )
    ok(result)
    want = format_print_1967([("D", Shape.SCALAR, [[float_word(0.0)]])])
    assert result.printer == ["DATA A", "ERROR IN DET DIMENSIONS", *want]


def test_mpowe() -> None:
    # MPOWE: -1 the inverse, 0 the unit matrix, k > 0 products (LIB67
    # p.121); a computed matrix (U null on entry: U*) and a computed
    # power (in R) too.
    _, result = run(
        "    INTEGER K",
        "    DATA M,K",
        "    P = M^(-1)",
        "    Q = M^0",
        "    W = M^3",
        "    Y = (M+M)^K",
        "    E = M^(K-4)",
        "    PRINT P,Q,W,Y,E",
        define=("MATRICES M,P,Q,W,Y,E",),
        data=mdata(_M) + "2\n",
    )
    ok(result)
    fm = linalg.fractions(_M)
    doubled = [[2 * x for x in r] for r in fm]
    want = format_print_1967(
        [
            ("P", Shape.MATRIX, matrix(linalg.power(fm, -1))),
            ("Q", Shape.MATRIX, matrix(linalg.identity(3))),
            ("W", Shape.MATRIX, matrix(linalg.power(fm, 3))),
            ("Y", Shape.MATRIX, matrix(linalg.power(doubled, 2))),
            ("E", Shape.MATRIX, matrix(linalg.power(fm, -2))),
        ]
    )
    assert_printout(result.printer, ["DATA M", "DATA K", *want])


def test_matrix_power_code() -> None:
    # PFIT words 271-273 (1967 p.64): LDR the power, CLA the codeword
    # address, TSR *MPOWE.  A computed matrix is in U* and U is null at
    # the call (LIB67 p.121); a computed power goes from U to R.
    cs = compile67(
        wrap(
            "TP(Z).=SEQ",
            "    INTEGER K",
            "    P = M^(-1)",
            "    Q = (M+M)^K",
            "    W = M^(K+1)",
            "END",
            define=("MATRICES M,P,Q,W",),
        )
    )
    code = [
        " ".join(x.split(";")[0].split())
        for x in cs.programs[0].ap1.splitlines()
    ]
    k = code.index("LDR -@d1")
    assert code[k : k + 3] == ["LDR -@d1", "CLA M", "TSR *MPOWE"]
    k = code.index("TSR *MADD")
    assert code[k + 1 : k + 3] == ["LDR K", "Z TSR *MPOWE"]
    k = code.index("LDR U")
    assert code[k + 1 : k + 3] == ["CLA M", "TSR *MPOWE"]


def test_singular_matrix() -> None:
    # Planner's call 60, LIB67's words: INV of a singular matrix: "no
    # result is given, and INV prints an error message" (p.96); MPOWE to
    # a negative power the same (p.121); SOLN "prints an error message
    # and performs no operation" (p.148); DET gives the determinant, 0,
    # with no error (p.80 lists none for a singular matrix).
    _, result = run(
        "    DATA A,V",
        "    B = INV(A)",
        "    C = A^(-1)",
        "    X = SOLN(A,V)",
        "    D = DET(A)",
        "    PRINT B,C,X,D",
        define=("MATRICES A,B,C", "VECTORS V,X"),
        data=mdata([[1.0, 2.0], [2.0, 4.0]]) + vdata([1.0, 1.0]),
    )
    ok(result)
    assert value(result, "B") is None
    assert value(result, "C") is None
    assert value(result, "X") is None
    want = format_print_1967(
        [
            ("B", Shape.MATRIX, None),
            ("C", Shape.MATRIX, None),
            ("X.", Shape.VECTOR, None),
            ("D", Shape.SCALAR, [[float_word(0.0)]]),
        ]
    )
    assert result.printer == [
        "DATA A",
        "DATA V",
        "ERROR IN INV SINGULAR",
        "ERROR IN MPOWE SINGULAR",
        "ERROR IN SOLN SINGULAR",
        *want,
    ]


def test_a_result_too_large_for_a_word_stops() -> None:
    # 1e40 * 1e40 is beyond 256^31: no R1 word holds it, and the run stops
    # naming the routine, as the scalar library does (planner's call 13).
    _, result = run(
        "    DATA V",
        "    W = V*1.0*40",
        "    PRINT W",
        define=("VECTORS V,W",),
        data="2\n1.0*40\n1.0*-40\n",
    )
    assert result.halt is Halt.HANG
    assert result.detail == "GENIE: SMMPY: the result is too large"
    assert result.printer == ["DATA V"]


def test_a_result_too_small_for_a_word_stops() -> None:
    # 1e-50 * 1e-40 is below 256^-31: it stops as a result too large does
    # (the scalar library's rule), naming the other bound.
    _, result = run(
        "    DATA V",
        "    W = V*1.0*-40",
        "    PRINT W",
        define=("VECTORS V,W",),
        data="2\n1.0*-50\n1.0\n",
    )
    assert result.halt is Halt.HANG
    assert result.detail == "GENIE: SMMPY: the result is too small"
    assert result.printer == ["DATA V"]


def test_tran_of_ragged_rows_stops() -> None:
    # A matrix whose rows differ in length is not a standard matrix
    # (1967 p.94): TRAN stops the run.
    _, result = run(
        "    DATA A", define=("MATRIX A",), data=mdata([[1.0, 2.0]] * 2)
    )
    ok(result)
    s = result.spirel
    m = s.machine
    vt = s.lookup("A")
    assert vt is not None
    first, _ = s.block(vt)
    m.mem[first + 1] -= 1 << 39  # the second row one element shorter
    m.a[7] = vt
    STAND_INS_67["TRAN"].routine(s, m)
    assert m.halt is Halt.HANG
    assert m.halt_detail == (
        f"GENIE: the matrix at {vt:o} has rows of different lengths"
    )


def test_det_of_null_operand() -> None:
    # LIB67 p.80: "If A does not exist, DET prints an error message and
    # performs no operation": U and T7 are left as they were, and the
    # run goes on.
    _, result = run(
        "    E = 2.5",
        "    D = DET(A)",
        "    PRINT E",
        define=("MATRIX A",),
    )
    ok(result)
    want = format_print_1967([("E", Shape.SCALAR, [[float_word(2.5)]])])
    assert result.printer == ["ERROR IN DET OPERAND", *want]
    s = Spirel1968()
    s.machine.mem[0o500] = 0  # a null codeword
    s.machine.a[7] = 0o500
    s.machine.a[1] = float_word(7.0)
    s.machine.b[7] = 0o4321
    STAND_INS_67["DET"].routine(s, s.machine)
    assert s.machine.halt is not Halt.HANG
    assert (s.machine.a[1], s.machine.a[7]) == (float_word(7.0), 0o500)
    assert s.machine.printer.lines == ["ERROR IN DET OPERAND"]


# ------------------------------------------- computed non-scalar arguments
#
# 1967 p.91: an expression among a group of arguments is stored at ←Pn,
# *←Pn goes on the B6-list, and a non-scalar at ←Pn is freed upon return.
# A single computed argument is named the same way and passed in T7.

_PROGRAMS = (
    "F(G,H,K).=SEQ",
    "    K = G - H",
    "END",
    "G1(Q).=SEQ",
    "    H = Q + Q",
    "    K = Q",
    "END",
)


def _run_programs(*body: str, data: str) -> RunResult[Spirel1968]:
    """Run TP(Z) with BODY after F(G,H,K) and G1(Q)."""
    cs = compile67(
        wrap(
            *_PROGRAMS,
            "TP(Z).=SEQ",
            *body,
            "END",
            define=(
                "VECTORS A,C,G,H,K,Q,V,W",
                "MATRICES M,T",
                "FUNCTION F,G1",
            ),
        )
    )
    return run_1967(cs.programs, data=data, entry="TP")


def test_computed_arguments() -> None:
    result = _run_programs(
        "    DATA A,M,V",
        "    EXECUTE F(A+A+A,A+A,C)",
        "    EXECUTE G1(A+A)",
        "    D = DET(M+M)",
        "    T = TRAN(M+M)",
        "    W = SOLN(M+M,V+V)",
        "    PRINT D",
        data=vdata([1.0, 2.0, 3.0])
        + mdata([[1.0, 2.0], [3.0, 4.0]])
        + vdata([1.0, 1.0]),
    )
    ok(result)
    assert value(result, "C") == vector([1.0, 2.0, 3.0])
    assert value(result, "H") == vector([4.0, 8.0, 12.0])
    assert value(result, "K") == vector([2.0, 4.0, 6.0])
    assert value(result, "T") == matrix([[2.0, 6.0], [4.0, 8.0]])
    assert value(result, "W") == vector([-1.0, 1.0])
    assert result.printer[-1] == "D     -8.000000000000e+00"
    assert result.spirel.machine.b[6] == result.spirel.b6_start


def test_computed_arguments_do_not_leak() -> None:
    # Review Focus 3: each ←Pn is freed when its call returns.
    results = []
    for passes in (1, 300):
        result = _run_programs(
            "    INTEGER N",
            "    DATA A,M,V",
            f"    FOR N = 1,1,{passes}",
            "    EXECUTE F(A+A+A,A+A,C)",
            "    EXECUTE G1(A+A)",
            "    D = DET(M+M)",
            "    REPEAT",
            data=vdata([1.0, 2.0, 3.0])
            + mdata([[1.0, 2.0], [3.0, 4.0]])
            + vdata([1.0, 1.0]),
        )
        ok(result)
        assert value(result, "C") == vector([1.0, 2.0, 3.0])
        assert result.spirel.machine.b[6] == result.spirel.b6_start
        results.append(result)
    once, many = results
    assert free_words(many) == free_words(once)


_SUBSCRIPTING = (
    "F2(G,H).=SEQ",
    "    H_1 = G_2",
    "END",
    "G2(Q).=SEQ",
    "    H_2 = Q_3",
    "END",
    "R2(G,H).=RSEQ",
    "    EXECUTE F2(G+G,H)",
    "END",
)


@pytest.mark.parametrize("entry", ["TP", "TR"])
def test_computed_arguments_carry_the_star_bit(entry: str) -> None:
    # 1967 p.91: "←Pn for a scalar or *←Pn for a non-scalar is stored on
    # the B6-list".  The * bit lets the callee reach an element through
    # its parameter word (*PF+k-1), for a single argument in T7 too; an
    # RSEQ caller's ←Pn is a private word.
    cs = compile67(
        wrap(
            *_SUBSCRIPTING,
            "TP(Z).=SEQ",
            "    DATA A,H",
            "    EXECUTE F2(A+A,H)",
            "    EXECUTE G2(A+A)",
            "END",
            "TR(Z).=SEQ",
            "    DATA A,H",
            "    EXECUTE R2(A,H)",
            "    EXECUTE G2(A+A)",
            "END",
            define=("VECTORS A,G,H,Q", "FUNCTION F2,G2,R2"),
        )
    )
    result = run_1967(
        cs.programs,
        data=vdata([1.0, 2.0, 3.0]) + vdata([0.0, 0.0]),
        entry=entry,
    )
    ok(result)
    assert value(result, "H") == vector([4.0, 6.0])
    assert result.spirel.machine.b[6] == result.spirel.b6_start
    tp = next(p for p in cs.programs if p.name == "TP")
    lines = [line.split(";")[0].strip() for line in tp.ap1.splitlines()]
    assert "B1 BNA+2 ←NUMB,B6+1" in lines
    assert "B1 BNA ←NUMB,U->T7" in lines
    assert "←NUMB OCT 40000000" in lines
    assert STAR == 1 << 23


# ------------------------------------------- conditional equations
#
# Planner's call 75 (1967 p.30): each case builds its value in U*, and
# every case jumps to one shared store, the p.95 template.


def test_conditional_vector_equation() -> None:
    v, u = [1.0, 2.0, 3.0], [4.0, 5.0, 6.0]
    _, result = run(
        "    DATA V,U",
        "    A = -1.0",
        "    W = V if A < 0.0, U",
        "    PRINT W",
        "    A = 1.0",
        "    W = V if A < 0.0, U",
        "    PRINT W",
        "    W = V+U if 5.0 < A",
        "    PRINT W",
        define=("VECTORS V,U,W",),
        data=vdata(v) + vdata(u),
    )
    ok(result)
    want = [
        *format_print_1967([("W", Shape.VECTOR, vector(v))]),
        *format_print_1967([("W", Shape.VECTOR, vector(u))]),
        *format_print_1967([("W", Shape.VECTOR, vector(u))]),
    ]
    assert_printout(result.printer, ["DATA V", "DATA U.", *want])


def test_conditional_matrix_equation_frees_old() -> None:
    # The store frees P's old block (STEX), so a second run of the
    # command leaves STEX's count of inactive words as it was.
    m = [[1.0, 2.0], [3.0, 4.0]]
    results = []
    for passes in (1, 2):
        _, result = run(
            "    INTEGER K,N",
            "    DATA M",
            "    K = 0",
            f"    FOR N = 1,1,{passes}",
            "    P = M*M if K = 1, TRAN(M)",
            "    REPEAT",
            define=("MATRICES M,P",),
            data=mdata(m),
        )
        ok(result)
        assert value(result, "P") == matrix([[1.0, 3.0], [2.0, 4.0]])
        results.append(result)
    once, twice = results
    assert free_words(twice) == free_words(once)


def test_conditional_array_element() -> None:
    v, u = [1.0, 2.0, 3.0], [4.0, 5.0, 6.0]
    _, result = run(
        "    DATA V,U",
        "    A = -1.0",
        "    EXECUTE VSPACE(Q,1)",
        "    Q_1 = V if A < 0.0, U",
        "    B = (Q_1)_2",
        "    PRINT B",
        define=("VECTORS V,U", "ARRAY Q"),
        data=vdata(v) + vdata(u),
    )
    ok(result)
    want = format_print_1967([("B", Shape.SCALAR, [[float_word(2.0)]])])
    assert_printout(result.printer, ["DATA V", "DATA U.", *want])


def test_conditional_computed_cases_do_not_leak() -> None:
    # Review Focus 3 for the conditional template: every case's
    # temporaries are freed, whichever case is taken, over 300 passes.
    v, u = [1.0, 2.0, 3.0], [4.0, 5.0, 6.0]
    results = []
    for passes in (1, 300):
        _, result = run(
            "    INTEGER N",
            "    DATA V,U",
            f"    FOR N = 1,1,{passes}",
            "    A = N - 2",
            "    W = (V+U) - (V-U) if A < 0.0, 2.0 V if A = 0.0, (U+V) + U",
            "    REPEAT",
            "    PRINT W",
            define=("VECTORS V,U,W",),
            data=vdata(v) + vdata(u),
        )
        ok(result)
        assert result.spirel.machine.b[6] == result.spirel.b6_start
        results.append(result)
    once, many = results
    assert value(once, "W") == vector([2.0 * x for x in u])
    want = [2.0 * x + y for x, y in zip(u, v, strict=True)]
    assert value(many, "W") == vector(want)
    assert free_words(many) == free_words(once)


def test_conditional_equation_in_an_rseq() -> None:
    # An RSEQ addresses its parameters through its own words (1967
    # p.86); the conditional's cases and store use them as an equation's.
    cs = compile67(
        wrap(
            "F(X,Y,R).=RSEQ",
            "    A = X*Y",
            "    R = X+Y if 100.0 < A, Y-X",
            "END",
            "TP(Z).=SEQ",
            "    DATA V,U",
            "    EXECUTE F(V,U,W)",
            "END",
            define=("VECTORS V,U,W,X,Y,R", "FUNCTION F"),
        )
    )
    result = run_1967(
        cs.programs,
        data=vdata([1.0, 2.0, 3.0]) + vdata([4.0, 5.0, 6.0]),
        entry="TP",
    )
    ok(result)
    assert value(result, "W") == vector([3.0, 3.0, 3.0])


# ------------------------------------------- ARRAY elements in formulas
#
# Planner's call 76: analysis records the shape it gave each element,
# the INFER shape at that point, and code generation reads it.


def test_array_element_product_in_formula() -> None:
    _, result = run(
        "    DATA M,V",
        "    EXECUTE VSPACE(Q,1)",
        "    Q_1 = V",
        "    W = M*Q_1 + V",
        "    PRINT W",
        define=("MATRIX M", "VECTORS V,W", "ARRAY Q"),
        data=mdata([[1.0, 2.0], [3.0, 4.0]]) + vdata([1.0, 1.0]),
    )
    ok(result)
    want = format_print_1967([("W", Shape.VECTOR, vector([4.0, 8.0]))])
    assert_printout(result.printer, ["DATA M", "DATA V", *want])


def test_array_element_dot_product_in_formula() -> None:
    _, result = run(
        "    DATA V",
        "    EXECUTE VSPACE(Q,1)",
        "    Q_1 = V",
        "    S = Q_1*V + 1.0",
        "    PRINT S",
        define=("VECTOR V", "ARRAY Q"),
        data=vdata([1.0, 1.0]),
    )
    ok(result)
    assert result.printer[-1] == "S.    +3.000000000000e+00"


def test_array_element_matrix_under_infer_matrix() -> None:
    _, result = run(
        "    INFER MATRIX",
        "    DATA M",
        "    EXECUTE VSPACE(Q,1)",
        "    Q_1 = M",
        "    P = Q_1*M + M",
        define=("MATRICES M,P", "ARRAY Q"),
        data=mdata([[1.0, 2.0], [3.0, 4.0]]),
    )
    ok(result)
    assert value(result, "P") == matrix([[8.0, 12.0], [18.0, 26.0]])


def test_array_element_with_a_computed_index_in_formula() -> None:
    # The index K+1 is rearranged with the formula; the element keeps
    # the shape analysis gave it.
    _, result = run(
        "    INTEGER K",
        "    DATA M,V",
        "    K = 1",
        "    EXECUTE VSPACE(Q,2)",
        "    Q_2 = V",
        "    W = M*Q_(K+1) + V",
        "    PRINT W",
        define=("MATRIX M", "VECTORS V,W", "ARRAY Q"),
        data=mdata([[1.0, 2.0], [3.0, 4.0]]) + vdata([1.0, 1.0]),
    )
    ok(result)
    want = format_print_1967([("W", Shape.VECTOR, vector([4.0, 8.0]))])
    assert_printout(result.printer, ["DATA M", "DATA V", *want])


def test_scalar_product_of_two_array_elements() -> None:
    # Both operands are computed, so the left waits in a temporary; the
    # product, a scalar in U, must survive STEX's free of it.  Before
    # call 76 the elements' shapes were unknown and U was lost.
    _, result = run(
        "    DATA V,U",
        "    EXECUTE VSPACE(Q,2)",
        "    Q_1 = V",
        "    Q_2 = U",
        "    S = Q_1*Q_2",
        "    PRINT S",
        define=("VECTORS V,U", "ARRAY Q"),
        data=vdata([1.0, 2.0, 3.0]) + vdata([4.0, 5.0, 6.0]),
    )
    ok(result)
    assert result.printer[-1] == "S.    +3.200000000000e+01"


def test_conditional_array_element_in_a_loop() -> None:
    # The element's computed index is loaded once, at the shared store.
    v, u = [1.0, 2.0, 3.0], [4.0, 5.0, 6.0]
    _, result = run(
        "    INTEGER J",
        "    DATA V,U",
        "    EXECUTE VSPACE(Q,3)",
        "    FOR J = 1,1,3",
        "    Q_J = V if J < 2, U+V if J = 2, U",
        "    REPEAT",
        "    W = Q_1 + Q_2 + Q_3",
        define=("VECTORS V,U,W", "ARRAY Q"),
        data=vdata(v) + vdata(u),
    )
    ok(result)
    want = [a + (b + a) + b for a, b in zip(v, u, strict=True)]
    assert value(result, "W") == vector(want)

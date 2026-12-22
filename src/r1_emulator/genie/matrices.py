"""Python stand-ins for the 1967 library's vector and matrix routines.

The routines are documented in the library manual (LIB67), whose pages
give each one's registers, result and errors, but no listing survives.
They are written here in Python and registered by name in
`runtime67.STAND_INS_67`.  None of this is the original code.

Conventions (LIB67 p.17-19 and each routine's page):

- Vectors and matrices are in the standard forms of 1967 p.94, in the
  STEX domain, made through the transcribed STEX (`runtime.create`).
- The special routines (MCOPY, MFLT, MADD, MSUB, SMMPY, SMDIV, MMPY)
  take codeword addresses in B1 and B2; a null B1 or B2 means the
  non-scalar accumulator U* (*10).  SMMPY and SMDIV take the scalar in
  U.  Their result goes to U*, except MMPY's of two vectors, a scalar
  in U and T7.  They return through PF.
- The functions LENGT, ROW, COL and TRAN take the ``*`` codeword address
  in T7 (LIB67 p.17); VSPAC and MSPAC take theirs and the dimensions'
  addresses on the B6-list, and drop them.
- An operand other than U* is never changed.  The old U* is freed when
  a new one is made (LIB67 p.17-19; planner's call 10), so an operand in
  U* is used up.  An operand is read before the result is made.
- Operands must agree in type (LIB67 p.103): an integer result is kept
  integer, and a floating one floating.  An element is taken at its
  value (`runtime.number`).  Integer division truncates toward zero, as
  the R1's IDV does.
- Errors follow LIB67: an operand that does not exist (a null codeword)
  prints an error line and the routine "performs no operation", or gives
  0 for LENGT, ROW and COL; operands of differing dimensions are used as
  far as they correspond, and an error line is printed.  The lines are
  ours (``ERROR IN NAME OPERAND``, ``ERROR IN NAME DIMENSIONS``, and
  ``ERROR IN SMDIV ARGUMENT x`` for a zero divisor), in the form of
  planner's call 32.  What LIB67 does not cover (a vector and a matrix
  added, COL or TRAN of a vector, a result too large or too small for
  a word) stops the run (planner's call 13).
- INV, DET, SOLN and MPOWE (LIB67 p.96, p.80, p.148, p.121) eliminate
  by Gauss-Jordan with partial pivoting in Python floats, and round to
  R1 words at the end.  A pivot no larger than 2^-44 of the matrix's
  largest element, times its order, is taken as zero: the matrix is
  singular (our test; LIB67 gives none).  A singular matrix is what
  each page says (planner's call 60): INV and MPOWE to a negative power
  print ``ERROR IN NAME SINGULAR`` and give "no result", a null U*;
  SOLN prints it and "performs no operation"; DET gives 0, which is the
  determinant.
- "SPIREL monitoring" of the creation of a result with SL14 off (LIB67
  p.103 and others) is not done: the transcribed STEX does not monitor,
  and SP68 does not say what the monitoring prints.  VSPACE's and
  MSPACE's "fast space" with SL14 on is the same space here.
- An ARRAY (1967 p.13; planner's call 47) is a block of codewords: its
  codeword has the a-bit, and so have a matrix ARRAY's row codewords.
  VSPACE and MSPACE cannot tell from their arguments that A is an ARRAY,
  so the compiler marks A's codeword with the a-bit before the call
  (`Generator1967.call`): a null codeword so marked is the word
  ``ARRAY_MARK``, which VSPACE and MSPACE clear before they free it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..cpu import Halt, Machine
from ..word import SHORT_MASK, float_word, int_to_word, mant_to_int
from .library import ARRAY_MARK, Shape
from .reconstruction import used, used_by
from .runtime import (
    STAR,
    accumulator_or,
    call_stex,
    create,
    dimensions,
    fail,
    fill,
    format_number,
    number,
    result,
    result_word,
    return_via_pf,
    rows,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from ..spirel import GenieSpirel

__all__ = [
    "col",
    "det",
    "error_line",
    "inv",
    "length",
    "madd",
    "mcopy",
    "mflt",
    "mmpy",
    "mpowe",
    "mspace",
    "msub",
    "read_array",
    "smdiv",
    "smmpy",
    "soln",
    "tran",
    "vspace",
    "write_new_accumulator",
]

type _Number = int | float
type _Value = tuple[Shape, list[list[_Number]]]
type _StandIn = Callable[[GenieSpirel, Machine], None]


# ------------------------------------------------------------- helpers


def read_array(s: GenieSpirel, address: int) -> list[list[int]] | None:
    """Return the words of the vector or matrix whose codeword is at
    ADDRESS, by row (a vector is one row), or None if it is null.
    """
    return rows(s, address)


def write_new_accumulator(
    s: GenieSpirel,
    m: Machine,
    values: Sequence[Sequence[int]],
    *,
    shape: Shape,
    then: Callable[[Machine], None],
) -> None:
    """Make U* anew through STEX, freeing the old U*, holding VALUES.

    VALUES are words by row: one row for a vector.  THEN is called when
    U* is made; the stand-in returns through PF after it.
    """
    if shape is Shape.VECTOR:
        dims: tuple[int, int | None] = (len(values[0]), None)
    else:
        dims = (len(values), len(values[0]) if values else 0)

    def made(m: Machine) -> None:
        if m.mem[s.accumulator]:
            fill(s, s.accumulator, values)
        then(m)

    create(s, m, s.accumulator, dims, made)


def error_line(m: Machine, name: str, what: str) -> None:
    """Print the library's error line ``ERROR IN NAME WHAT`` and go on
    (LIB67 p.4-5; planner's call 32).  WHAT is ``OPERAND``,
    ``DIMENSIONS``, ``SINGULAR`` or ``ARGUMENT x``.

    RECONSTRUCTION library-error-line: what the 1967 library prints for
    an error. Evidence: LIB67 p.4-5 and the routines' pages (p.88 FIX,
    p.96 INV, p.103 MADD and others) say that a routine "prints error
    message" and give the result; the message's text, ←ERPR's, is lost
    (planner's call 32). Ours: the printer line ``ERROR IN NAME WHAT``,
    WHAT being ``ARGUMENT x`` with x as PRINT prints it, ``OPERAND``,
    ``DIMENSIONS`` or ``SINGULAR``, and the run goes on.
    """
    used_by(m, "library-error-line")
    m.printer.lines.append(f"ERROR IN {name} {what}")


def _value(s: GenieSpirel, at: int) -> _Value | None:
    """Return the shape and values of the non-scalar at AT, or None.

    A matrix whose rows differ in length is not a standard matrix (1967
    p.94): it stops the run, and None is returned.
    """
    words = read_array(s, at)
    if words is None:
        return None
    if len({len(row) for row in words}) > 1:
        fail(s.machine, f"the matrix at {at:o} has rows of different lengths")
        return None
    shape = Shape.MATRIX if s.machine.mem[at] & STAR else Shape.VECTOR
    return shape, [[number(w) for w in row] for row in words]


def _words(
    m: Machine, name: str, values: list[list[_Number]]
) -> list[list[int]] | None:
    """Return VALUES as words, or stop the run if one is out of range
    (`runtime.result_word`).
    """
    out = []
    for row in values:
        words = []
        for x in row:
            word = result_word(m, name, x)
            if word is None:
                return None
            words.append(word)
        out.append(words)
    return out


def _accumulate(
    s: GenieSpirel,
    m: Machine,
    name: str,
    shape: Shape,
    values: list[list[_Number]],
) -> None:
    """Put VALUES in a new U* of SHAPE and return through PF."""
    words = _words(m, name, values)
    if words is not None:
        write_new_accumulator(s, m, words, shape=shape, then=lambda m: None)


def _no_operation(m: Machine, name: str) -> None:
    """Print the error line of a null operand, and return; nothing if
    the run has stopped (`_value`).
    """
    if m.halt is Halt.HANG:
        return
    error_line(m, name, "OPERAND")
    return_via_pf(m)


def _divide(x: _Number, y: _Number) -> _Number:
    """X / Y: integers truncated toward zero, as IDV does."""
    if isinstance(x, int) and isinstance(y, int):
        q = abs(x) // abs(y)
        return -q if (x < 0) != (y < 0) else q
    return x / y


def _is_array(s: GenieSpirel, at: int) -> bool:
    """Say whether the codeword at AT is an ARRAY's, or its mark."""
    mem = s.machine.mem
    cw = mem[at]
    if not cw & ARRAY_MARK:
        return False
    if cw == ARRAY_MARK or not cw & STAR:
        return True
    first, n = s.block(at)
    return n > 0 and bool(mem[first] & ARRAY_MARK)


# ------------------------------------------------------ VSPACE, MSPACE


def _dimension(m: Machine, at: int, name: str) -> int | None:
    """Return the integer at the address in the B6-list word AT."""
    word = m.mem[m.mem[at] & SHORT_MASK]
    if word >> 48 != 0:
        fail(m, f"{name}: the dimension {number(word)} is not an integer")
        return None
    return mant_to_int(word)


def _space(name: str, count: int) -> _StandIn:
    """VSPACE(A,B) and MSPACE(A,B,C) (LIB67 p.156, p.123).

    The storage of A is freed; then, if every dimension is above 0, A is
    made anew, of zeros: an ARRAY's elements are null codewords
    (planner's call 47).  The arguments are dropped from the B6-list.
    """

    def routine(s: GenieSpirel, m: Machine) -> None:
        b6 = m.b[6]
        at = m.mem[b6 - count] & SHORT_MASK
        dims = []
        for k in range(count - 1, 0, -1):
            n = _dimension(m, b6 - k, name)
            if n is None:
                return
            dims.append(n)
        m.b[6] = b6 - count
        array = _is_array(s, at)
        if m.mem[at] == ARRAY_MARK:
            m.mem[at] = 0
        shape = (dims[0], dims[1] if count == 3 else None)
        if min(dims) <= 0:
            shape = (0, None)  # only freed (LIB67 p.156: "if B > 0")
        create(s, m, at, shape, lambda m: None, array=array)

    return routine


vspace = _space("VSPAC", 2)
mspace = _space("MSPAC", 3)


# ---------------------------------------------------------------- MCOPY


def mcopy(s: GenieSpirel, m: Machine) -> None:
    """MCOPY: copy the non-scalar at (B2) to (B1), U* if B1 is null
    (LIB67 p.108).

    (B1) = (B2) would be a duplicate codeword (SP68's storage control),
    which is not modelled: it does nothing.  A null (B2) is the error
    line and no operation.  An ARRAY, whose elements are codewords, is
    not copied: the manual does not say how, and it stops the run.
    """
    dest = accumulator_or(s, m, 1)
    src = m.b[2]
    if dest == src:
        return_via_pf(m)
        return
    values = read_array(s, src)
    if values is None:
        _no_operation(m, "MCOPY")
        return
    if _is_array(s, src):
        fail(m, "MCOPY of an ARRAY")
        return

    def copied(m: Machine) -> None:
        fill(s, dest, values)

    create(s, m, dest, dimensions(s, src), copied)


# ------------------------------------------------------------------ MFLT


def mflt(s: GenieSpirel, m: Machine) -> None:
    """MFLT: the floating point equivalent of the non-scalar at (B1), U*
    if null, into U* (LIB67 p.110).  A floating element is kept.
    """
    value = _value(s, accumulator_or(s, m, 1))
    if value is None:
        _no_operation(m, "MFLT")
        return
    shape, values = value
    _accumulate(s, m, "MFLT", shape, [[float(x) for x in r] for r in values])


# ------------------------------------------------- LENGTH, ROW, COL


def length(name: str) -> _StandIn:
    """LENGT and ROW: the length of the vector, or the number of rows of
    the matrix, whose codeword address is in T7, an integer in U and T7
    (LIB67 p.99, p.137).  It is the codeword's n: ROW is LENGT's routine
    (p.137 "Support: program LENGTH"; 1967 p.61 words 14-15).  A null
    codeword gives 0 and the error line.
    """

    def routine(s: GenieSpirel, m: Machine) -> None:
        cw = m.mem[m.a[7] & SHORT_MASK]
        if cw == 0:
            error_line(m, name, "OPERAND")
        result(m, int_to_word(cw >> 39 & SHORT_MASK))

    return routine


def col(s: GenieSpirel, m: Machine) -> None:
    """COL: the number of columns of the matrix whose codeword address is
    in T7, an integer in U and T7 (LIB67 p.59).  A null codeword gives 0
    and the error line; a vector stops the run (p.59: "A is a matrix").
    """
    at = m.a[7] & SHORT_MASK
    if m.mem[at] == 0:
        error_line(m, "COL", "OPERAND")
        result(m, int_to_word(0))
        return
    if not m.mem[at] & STAR:
        fail(m, "COL of a vector (LIB67 p.59: A is a matrix)")
        return
    result(m, int_to_word(dimensions(s, at)[1] or 0))


# -------------------------------------------------------- MADD, MSUB


def _sum(name: str, op: Callable[[_Number, _Number], _Number]) -> _StandIn:
    """MADD and MSUB: (B1) op (B2) into U* (LIB67 p.103, p.124).

    Operands of differing dimensions are used as far as they correspond
    (the first rows and columns of both), with the error line.
    """

    def routine(s: GenieSpirel, m: Machine) -> None:
        a = _value(s, accumulator_or(s, m, 1))
        b = _value(s, accumulator_or(s, m, 2))
        if a is None or b is None:
            _no_operation(m, name)
            return
        (shape, x), (other, y) = a, b
        if shape is not other:
            fail(m, f"{name}: a vector and a matrix")
            return
        n_rows, cols = min(len(x), len(y)), min(len(x[0]), len(y[0]))
        if (len(x), len(x[0])) != (len(y), len(y[0])):
            error_line(m, name, "DIMENSIONS")
        values = [
            [op(x[i][j], y[i][j]) for j in range(cols)] for i in range(n_rows)
        ]
        _accumulate(s, m, name, shape, values)

    return routine


madd = _sum("MADD", lambda x, y: x + y)
msub = _sum("MSUB", lambda x, y: x - y)


# ------------------------------------------------------ SMMPY, SMDIV


def _scaled(name: str, op: Callable[[_Number, _Number], _Number]) -> _StandIn:
    """SMMPY and SMDIV: each element of (B1), U* if null, op the scalar
    in U, into U* (LIB67 p.147, p.146).  SMDIV by 0 is the error line
    and no operation (p.146).
    """

    def routine(s: GenieSpirel, m: Machine) -> None:
        scalar = m.a[1]
        value = _value(s, accumulator_or(s, m, 1))
        if value is None:
            _no_operation(m, name)
            return
        y = number(scalar)
        if name == "SMDIV" and y == 0:
            error_line(m, name, f"ARGUMENT {format_number(scalar)}")
            return_via_pf(m)
            return
        shape, values = value
        _accumulate(s, m, name, shape, [[op(x, y) for x in r] for r in values])

    return routine


smmpy = _scaled("SMMPY", lambda x, y: x * y)
smdiv = _scaled("SMDIV", _divide)


# ----------------------------------------------------------------- MMPY


def _product(
    x: list[list[_Number]], y: list[list[_Number]], k: int
) -> list[list[_Number]]:
    """Return X times Y, over the first K columns of X and rows of Y."""
    return [
        [
            sum((xr[t] * y[t][j] for t in range(k)), start=0)
            for j in range(len(y[0]))
        ]
        for xr in x
    ]


def mmpy(s: GenieSpirel, m: Machine) -> None:
    """MMPY: (B1) times (B2) (LIB67 p.116).

    Two vectors give their scalar product in U and T7; a vector and a
    matrix give a vector, the vector taken as a row on the left and a
    column on the right; two matrices give a matrix, in U*.  Dimensions
    that do not fit are used as far as they correspond, with the error
    line.  An operand in U* is freed by a scalar result too (planner's
    call 10).
    """
    ats = (accumulator_or(s, m, 1), accumulator_or(s, m, 2))
    a, b = _value(s, ats[0]), _value(s, ats[1])
    if a is None or b is None:
        _no_operation(m, "MMPY")
        return
    (left, x), (right, y) = a, b
    if left is Shape.VECTOR and right is Shape.VECTOR:
        _dot(s, m, x[0], y[0], freed=s.accumulator in ats)
        return
    if right is Shape.VECTOR:
        y = [[e] for e in y[0]]  # a column
    k = min(len(x[0]), len(y))
    if len(x[0]) != len(y):
        error_line(m, "MMPY", "DIMENSIONS")
    values = _product(x, y, k)
    if right is Shape.VECTOR:
        _accumulate(s, m, "MMPY", Shape.VECTOR, [[r[0] for r in values]])
    elif left is Shape.VECTOR:
        _accumulate(s, m, "MMPY", Shape.VECTOR, values)
    else:
        _accumulate(s, m, "MMPY", Shape.MATRIX, values)


def _dot(
    s: GenieSpirel,
    m: Machine,
    x: list[_Number],
    y: list[_Number],
    *,
    freed: bool,
) -> None:
    """Return the scalar product of X and Y in U and T7."""
    k = min(len(x), len(y))
    if len(x) != len(y):
        error_line(m, "MMPY", "DIMENSIONS")
    words = _words(
        m, "MMPY", [[sum((x[t] * y[t] for t in range(k)), start=0)]]
    )
    if words is None:
        return
    word = words[0][0]
    if freed:
        call_stex(s, m, s.accumulator, 0, lambda m, _: result(m, word))
        return
    result(m, word)


# ----------------------------------------------------------------- TRAN


def tran(s: GenieSpirel, m: Machine) -> None:
    """TRAN: the transpose of the matrix whose codeword address is in T7,
    into U* (LIB67 p.153).  A null codeword is the error line and no
    operation; a vector stops the run (p.153: a standard matrix).
    """
    value = _value(s, m.a[7] & SHORT_MASK)
    if value is None:
        _no_operation(m, "TRAN")
        return
    shape, x = value
    if shape is Shape.VECTOR:
        fail(m, "TRAN of a vector (LIB67 p.153: A is a matrix)")
        return
    _accumulate(
        s, m, "TRAN", Shape.MATRIX, [list(c) for c in zip(*x, strict=True)]
    )


# ------------------------------------------- INV, DET, SOLN, MPOWE

_SINGULAR = 2.0**-44  # a pivot this small, relative to the matrix, is 0


def _eliminate(
    s: GenieSpirel,
    a: list[list[float]],
) -> tuple[list[list[float]], float] | None:
    """Gauss-Jordan elimination with partial pivoting of the n x m
    matrix A, m >= n (LIB67 p.96), for the run on S.

    Return the n x m matrix whose left square is the inverse of A's
    left square and whose column n+p is the solution of the p-th system
    ``A_i,1 X_1 + ... + A_i,n X_n = A_i,n+p``, with the determinant of
    A's left square; None if that square is singular.

    RECONSTRUCTION singular-stops: when INV, DET, SOLN and MPOWE find a
    matrix singular, and what they then give. Evidence: LIB67 p.96
    (INV), p.80 (DET), p.148 (SOLN) and p.121 (MPOWE) each say what a
    singular matrix gives (planner's call 60), but none gives a test
    for one, or the method. Ours: Gauss-Jordan elimination with partial
    pivoting in Python floats, rounded to R1 words at the end; a pivot
    no larger than 2^-44 of the matrix's largest element, times its
    order, makes the matrix singular; INV and MPOWE to a negative power
    then print the error line with ``SINGULAR`` and leave U* null, INV
    with 0.0 in T7; SOLN prints it and does nothing; DET gives 0 with
    no error line. 1964's INV (*224; 1964 p.14, "if A non-singular")
    makes the same test and stops the run (planner's call 71).
    """
    used(s, "singular-stops")
    n = len(a)
    work = [
        [float(x) for x in row[:n]]
        + [1.0 if j == i else 0.0 for j in range(n)]
        + [float(x) for x in row[n:]]
        for i, row in enumerate(a)
    ]
    scale = max((abs(x) for row in a for x in row[:n]), default=0.0)
    det = 1.0
    for k in range(n):
        pivot = max(range(k, n), key=lambda i: abs(work[i][k]))
        if abs(work[pivot][k]) <= _SINGULAR * scale * n:
            return None
        if pivot != k:
            work[k], work[pivot] = work[pivot], work[k]
            det = -det
        p = work[k][k]
        det *= p
        work[k] = [x / p for x in work[k]]
        for i in range(n):
            if i != k and work[i][k] != 0.0:
                f = work[i][k]
                work[i] = [
                    x - f * y for x, y in zip(work[i], work[k], strict=True)
                ]
    return [row[n:] for row in work], det


def _float_words(
    m: Machine, name: str, values: list[list[float]]
) -> list[list[int]] | None:
    """Return float VALUES as words, or stop the run if one is out of
    range.
    """
    return _words(m, name, [[float(x) for x in row] for row in values])


def _no_result(
    s: GenieSpirel,
    m: Machine,
    name: str,
    then: Callable[[Machine], None] = lambda m: None,
) -> None:
    """Give "no result" for a singular matrix: the error line and a
    null U* (LIB67 p.96, p.121; planner's call 60); then THEN.
    """
    error_line(m, name, "SINGULAR")
    create(s, m, s.accumulator, (0, None), then)


def _matrix(s: GenieSpirel, m: Machine, name: str, at: int) -> _Value | None:
    """Return the matrix at AT, or None after the error line and no
    operation if it is null.  A vector stops the run: these routines
    take a standard matrix (LIB67 p.96, p.80, p.121).
    """
    value = _value(s, at)
    if value is None:
        _no_operation(m, name)
        return None
    if value[0] is Shape.VECTOR:
        fail(m, f"{name} of a vector (LIB67: A is a matrix)")
        return None
    return value


def inv(s: GenieSpirel, m: Machine) -> None:
    """INV: the inverse of the matrix whose codeword address is in T7,
    into U*, its determinant in T7 (LIB67 p.96).

    A matrix of n rows and m > n columns gives the inverse of its left
    square in the first n columns and, in column n+p, the solution of
    the p-th system of p.96.  A null matrix, or one with more rows than
    columns, is the error line and no operation.  A singular one is the
    error line and no result (a null U*), with 0.0 in T7.
    """
    value = _matrix(s, m, "INV", m.a[7] & SHORT_MASK)
    if value is None:
        return
    a = value[1]
    if len(a) > len(a[0]):
        error_line(m, "INV", "DIMENSIONS")
        return_via_pf(m)
        return
    solved = _eliminate(s, [[float(x) for x in row] for row in a])
    if solved is None:

        def zero(m: Machine) -> None:
            m.a[7] = float_word(0.0)

        _no_result(s, m, "INV", zero)
        return
    inverse, determinant = solved
    words = _float_words(m, "INV", inverse)
    det = _float_words(m, "INV", [[determinant]])
    if words is None or det is None:
        return
    word = det[0][0]

    def made(m: Machine) -> None:
        m.a[7] = word

    write_new_accumulator(s, m, words, shape=Shape.MATRIX, then=made)


def det(s: GenieSpirel, m: Machine) -> None:
    """DET: the determinant of the square matrix whose codeword address
    is in T7, a float in U and T7 (LIB67 p.80).

    U* is freed in any case (p.80), so an argument in U* is used up.  A
    null matrix is the error line and no operation: "If A does not
    exist, DET prints an error message and performs no operation"
    (p.80), so U, T7 and U* are left as they were.  One that is not
    square gives 0 and the error line.  A singular one gives 0.
    """
    value = _matrix(s, m, "DET", m.a[7] & SHORT_MASK)
    if value is None:
        return
    a = value[1]
    determinant = 0.0
    if len(a) != len(a[0]):
        error_line(m, "DET", "DIMENSIONS")
    elif (
        solved := _eliminate(s, [[float(x) for x in r] for r in a])
    ) is not None:
        determinant = solved[1]
    words = _float_words(m, "DET", [[determinant]])
    if words is None:
        return
    word = words[0][0]
    if m.mem[s.accumulator]:
        call_stex(s, m, s.accumulator, 0, lambda m, _: result(m, word))
        return
    result(m, word)


def soln(s: GenieSpirel, m: Machine) -> None:
    """SOLN(A, B): the solution of the n equations whose coefficients
    are the square matrix A and constants the vector B, a vector in U*
    (LIB67 p.148).  A's and B's codeword addresses are at B6-2 and B6-1
    (``CLA+2 PF+7,B6+1``, ``CLA+2 PF+3,B6+1``, 1967 p.63 words 205-207),
    and are dropped.

    A null operand, dimensions that are not proper (A not square, B not
    a vector of A's order) or a singular A is the error line and no
    operation (p.148).
    """
    b6 = m.b[6]
    m.b[6] = b6 - 2
    a_value = _value(s, m.mem[b6 - 2] & SHORT_MASK or s.accumulator)
    b_value = _value(s, m.mem[b6 - 1] & SHORT_MASK or s.accumulator)
    if a_value is None or b_value is None:
        _no_operation(m, "SOLN")
        return
    (a_shape, a), (b_shape, b) = a_value, b_value
    n = len(a)
    if (
        a_shape is not Shape.MATRIX
        or b_shape is not Shape.VECTOR
        or len(a[0]) != n
        or len(b[0]) != n
    ):
        error_line(m, "SOLN", "DIMENSIONS")
        return_via_pf(m)
        return
    solved = _eliminate(
        s,
        [
            [float(x) for x in row] + [float(b[0][i])]
            for i, row in enumerate(a)
        ],
    )
    if solved is None:
        error_line(m, "SOLN", "SINGULAR")
        return_via_pf(m)
        return
    words = _float_words(m, "SOLN", [[row[n] for row in solved[0]]])
    if words is not None:
        write_new_accumulator(s, m, words, shape=Shape.VECTOR, then=_done)


def _done(m: Machine) -> None:
    """Nothing more to do when U* is made."""


def _matrix_product(
    x: list[list[float]], y: list[list[float]]
) -> list[list[float]]:
    """Return X times Y, square matrices of one order, in floats."""
    return [
        [sum(xr[t] * y[t][j] for t in range(len(y))) for j in range(len(y))]
        for xr in x
    ]


def mpowe(s: GenieSpirel, m: Machine) -> None:
    """MPOWE: the matrix whose codeword address is in U (null: U*) to the
    integer power in R, into U* (LIB67 p.121): the unit matrix for 0,
    the inverse's power for a negative power, products for a positive
    one.

    A null matrix is the error line and no operation.  One that is not
    square: for a power >= 0 its left square is used, with the error
    line; for a negative power, the error line and no operation.  A
    negative power of a singular matrix is the error line and no result
    (a null U*).  A floating power stops the run (p.121: an integer).
    """
    if m.a[2] >> 48 != 0:
        fail(m, f"MPOWE: the power {number(m.a[2])} is not an integer")
        return
    power = mant_to_int(m.a[2])
    value = _matrix(s, m, "MPOWE", m.a[1] & SHORT_MASK or s.accumulator)
    if value is None:
        return
    a = value[1]
    order = min(len(a), len(a[0]))
    if len(a) != len(a[0]):
        error_line(m, "MPOWE", "DIMENSIONS")
        if power < 0:
            return_via_pf(m)
            return
    square = [[float(x) for x in row[:order]] for row in a[:order]]
    if power < 0:
        solved = _eliminate(s, square)
        if solved is None:
            _no_result(s, m, "MPOWE")
            return
        square = solved[0]
    values = [
        [1.0 if j == i else 0.0 for j in range(order)] for i in range(order)
    ]
    for _ in range(abs(power)):
        values = _matrix_product(values, square)
    words = _float_words(m, "MPOWE", values)
    if words is not None:
        write_new_accumulator(s, m, words, shape=Shape.MATRIX, then=_done)

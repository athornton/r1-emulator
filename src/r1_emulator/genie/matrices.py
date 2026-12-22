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
from .forms import initial_index, standard
from .library import ARRAY_MARK, Shape
from .reconstruction import used, used_by
from .runtime import (
    STAR,
    accumulator_or,
    call_stex,
    cells,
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
    "convl",
    "crcor",
    "det",
    "diag",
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
    "ortho",
    "read_array",
    "smdiv",
    "smmpy",
    "soln",
    "tran",
    "vrev",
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


def _value(s: GenieSpirel, at: int, name: str | None = None) -> _Value | None:
    """Return the shape and values of the non-scalar at AT, or None.

    A matrix whose rows differ in length is not a standard matrix (1967
    p.94): it stops the run, and None is returned.  For the 1967 routine
    NAME, so does a form that is not standard (`forms.standard`); 1964's
    (`runtime64`) give no NAME, as 1964 makes only the standard forms.
    """
    if name is not None and not standard(s, s.machine, name, at):
        return None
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
    if not standard(s, m, "MCOPY", src):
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
    value = _value(s, accumulator_or(s, m, 1), "MFLT")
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
        if not standard(s, m, name, m.a[7] & SHORT_MASK):
            return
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
    if not standard(s, m, "COL", at):
        return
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
        a = _value(s, accumulator_or(s, m, 1), name)
        b = _value(s, accumulator_or(s, m, 2), name)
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
        value = _value(s, accumulator_or(s, m, 1), name)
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
    a, b = _value(s, ats[0], "MMPY"), _value(s, ats[1], "MMPY")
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
    value = _value(s, m.a[7] & SHORT_MASK, "TRAN")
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
    value = _value(s, at, name)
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
    a_value = _value(s, m.mem[b6 - 2] & SHORT_MASK or s.accumulator, "SOLN")
    b_value = _value(s, m.mem[b6 - 1] & SHORT_MASK or s.accumulator, "SOLN")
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


# ------------------------------------------------- CONVL, CRCOR, VREV


def _floats(
    s: GenieSpirel, m: Machine, name: str, at: int, shape: Shape
) -> list[list[float]] | None:
    """Return the vector (one row) or matrix of SHAPE at AT, floated
    (planner's call 89); None if it does not exist or the run has
    stopped.  The other shape stops the run.
    """
    value = _value(s, at, name)
    if value is None:
        return None
    if value[0] is not shape:
        fail(m, f"{name} of a {value[0].value} (LIB67: A is a {shape.value})")
        return None
    return [[float(x) for x in row] for row in value[1]]


def _two_vectors(
    s: GenieSpirel, m: Machine, name: str, count: int
) -> tuple[list[float], list[float], int] | None:
    """Return the vectors A and B whose codeword addresses are the first
    two of COUNT words on the B6-list, which are dropped, with the
    address of the B6-list word after them; None after the error line
    and no operation if either does not exist, or if the run has
    stopped.  A null word is U* (as SOLN's).
    """
    b6 = m.b[6] - count
    m.b[6] = b6
    ats = [m.mem[b6 + k] & SHORT_MASK or s.accumulator for k in range(2)]
    a = _floats(s, m, name, ats[0], Shape.VECTOR)
    b = _floats(s, m, name, ats[1], Shape.VECTOR)
    if a is None or b is None:
        _no_operation(m, name)
        return None
    return a[0], b[0], b6 + 2


def convl(s: GenieSpirel, m: Machine) -> None:
    """CONVL(A,B): the convolution of the filter A with the data B, a
    floating vector of length (length of B) - (length of A) + 1 in U*
    (LIB67 p.62).  A's and B's codeword addresses are on the B6-list,
    and are dropped.

    "In computing dot products, CONVL does not extend the filter beyond
    the ends of the data."  "If A or B does not exist, CONVL prints an
    error message and performs no operation"; so it does, with the line
    ``DIMENSIONS``, if A is longer than B, which p.62 rules out ("A is
    the shorter (filter) input vector").

    RECONSTRUCTION convl-direction: which way CONVL runs the filter
    along the data. Evidence: LIB67 p.62 calls the result a convolution,
    of the shorter filter A over the longer data B, and names VREV, the
    vector reversal (p.155), as its support; no formula. Ours: a true
    convolution, the filter reversed: W_j = A_1 B_(j+nA-1) + A_2
    B_(j+nA-2) + ... + A_nA B_j, j = 1 ... nB - nA + 1 (planner's call
    86).
    """
    got = _two_vectors(s, m, "CONVL", 2)
    if got is None:
        return
    a, b, _ = got
    if len(a) > len(b):
        error_line(m, "CONVL", "DIMENSIONS")
        return_via_pf(m)
        return
    n = len(a)
    values = [
        sum(a[i] * b[j + n - 1 - i] for i in range(n))
        for j in range(len(b) - n + 1)
    ]
    _accumulate(s, m, "CONVL", Shape.VECTOR, [values])


def _crcor_length(m: Machine, at: int) -> int | None:
    """Return CRCOR's C, the integer at the address in the B6-list word
    AT (0, Z, reads 0); None after stopping the run if it is floating
    or negative (LIB67 p.66: "integer specifying length of result").
    """
    word = m.read(m.mem[at] & SHORT_MASK)
    if word >> 48 != 0 or mant_to_int(word) < 0:
        fail(m, f"CRCOR: the length {number(word)} is not an integer >= 0")
        return None
    return mant_to_int(word)


def crcor(s: GenieSpirel, m: Machine) -> None:
    """CRCOR(A,B,C): the cross-correlation of two vectors of equal
    length, or the auto-correlation of one (B the same as A), a floating
    vector of C elements in U* (LIB67 p.66).  A's, B's and C's addresses
    are on the B6-list, and are dropped.

    "C = Z for maximum length result", 2n - 1 for cross-correlation and
    n for auto-correlation.  "If C > 2(input length)-1 for
    cross-correlation or C > input length for auto-correlation, CRCOR
    prints an error message and gives maximum length result.  If A and
    B are not equal in length or either does not exist, CRCOR prints an
    error message and performs no operation."  The lines are
    ``DIMENSIONS`` and, for a missing vector, ``OPERAND``.  A negative
    or floating C stops the run (p.66 does not cover it).

    RECONSTRUCTION crcor-lags: which lags CRCOR's elements are, and how
    they are scaled. Evidence: LIB67 p.66 gives the lengths above and
    nothing else: no formula, no normalisation, no order of the lags.
    Ours: unnormalised sums R(L) = sum over k of A_(k+L) B_k;
    cross-correlation's elements are the lags -(n-1) ... n-1 in order,
    and a shorter C keeps the C lags nearest zero, centred, from
    -(C div 2) on (so an even C has one more negative lag than
    positive); auto-correlation's are the lags 0 ... C-1 (planner's
    call 85).
    """
    got = _two_vectors(s, m, "CRCOR", 3)
    if got is None:
        return
    a, b, c_at = got
    b6 = m.b[6]
    auto = (m.mem[b6] & SHORT_MASK or s.accumulator) == (
        m.mem[b6 + 1] & SHORT_MASK or s.accumulator
    )
    c = _crcor_length(m, c_at)
    if c is None:
        return
    if len(a) != len(b):
        error_line(m, "CRCOR", "DIMENSIONS")
        return_via_pf(m)
        return
    n = len(a)
    longest = n if auto else 2 * n - 1
    if c > longest:
        error_line(m, "CRCOR", "DIMENSIONS")
    if c == 0 or c > longest:
        c = longest
    first = 0 if auto else -(c // 2)

    def lag(shift: int) -> float:
        return sum(a[k + shift] * b[k] for k in range(n) if 0 <= k + shift < n)

    values = [lag(first + j) for j in range(c)]
    _accumulate(s, m, "CRCOR", Shape.VECTOR, [values])


def vrev(s: GenieSpirel, m: Machine) -> None:
    """VREV(A): reverse the order of the elements of the vector whose
    codeword address is in T7, in place: "result replaces vector A"
    (LIB67 p.155).  "If A does not exist, VREV prints an error message
    and gives no result."  The words are moved as they are, so an
    integer vector stays integer.  A matrix stops the run (p.155: A is
    a vector).
    """
    at = m.a[7] & SHORT_MASK
    if not standard(s, m, "VREV", at):
        return
    if m.mem[at] == 0:
        _no_operation(m, "VREV")
        return
    if m.mem[at] & STAR:
        fail(m, "VREV of a matrix (LIB67 p.155: A is a vector)")
        return
    (row,) = cells(s, at)
    words = [m.mem[cell] for cell in row]
    for cell, word in zip(row, reversed(words), strict=True):
        m.mem[cell] = word
    return_via_pf(m)


# --------------------------------------------------------------- ORTHOG

_DEPENDENT = 2.0**-44  # a residual this small, relative to its row, is 0


def ortho(s: GenieSpirel, m: Machine) -> None:
    """ORTHOG(A): the rows of the matrix whose codeword address is in T7
    orthonormalized by the Gram-Schmidt method, a floating matrix in U*
    (LIB67 p.127).  An input matrix which is not U* is not destroyed.

    "If A does not exist or if the rows are not linearly independent,
    ORTHOG prints an error message and performs no operation": the lines
    are ``ERROR IN ORTHO OPERAND`` and ``ERROR IN ORTHO DEPENDENT``.  A
    vector stops the run (p.127: a standard matrix).

    RECONSTRUCTION orthog-threshold: when ORTHOG finds the rows
    dependent. Evidence: LIB67 p.127 names the error but gives no test,
    and its support is MCOPY and SQR. Ours: row i less its projections
    on the rows before it, as each was made (the modified Gram-Schmidt
    order), is dependent when the residual's norm is at most 2^-44
    times the row's own norm, the test of planner's call 60 for a
    singular pivot (planner's call 88); a row of zeros is dependent.
    """
    a = _floats(s, m, "ORTHO", m.a[7] & SHORT_MASK, Shape.MATRIX)
    if a is None:
        if m.halt is not Halt.HANG:
            _no_operation(m, "ORTHO")
        return
    rows_out: list[list[float]] = []
    for row in a:
        residual = list(row)
        for q in rows_out:
            dot = sum(x * y for x, y in zip(residual, q, strict=True))
            residual = [x - dot * y for x, y in zip(residual, q, strict=True)]
        norm = sum(x * x for x in residual) ** 0.5
        if norm <= _DEPENDENT * sum(x * x for x in row) ** 0.5:
            error_line(m, "ORTHO", "DEPENDENT")
            return_via_pf(m)
            return
        rows_out.append([x / norm for x in residual])
    _accumulate(s, m, "ORTHO", Shape.MATRIX, [list(r) for r in rows_out])


# ----------------------------------------------------------------- DIAG

_DIAG_BOUND = 2.0**-48  # LIB67 p.81: the bound for a null C
_DIAG_SWEEPS = 50  # our limit on Jacobi sweeps


def _diag_form(
    s: GenieSpirel, m: Machine, at: int
) -> tuple[list[list[int]], bool] | None:
    """Return the cells of DIAG's matrix A by row, and whether it is in
    the upper triangular form; None after stopping the run if A does not
    exist or is in neither form (LIB67 p.81).
    """
    cw = m.mem[at]
    if cw == 0 or not cw & STAR:
        fail(m, "DIAG: A is not a matrix (LIB67 p.81)")
        return None
    by_row = cells(s, at)
    n = len(by_row)
    first, _ = s.block(at)
    indices = [initial_index(m.mem[first + i]) for i in range(n)]
    lengths = [len(r) for r in by_row]
    if initial_index(cw) == 1 and indices == [1] * n and lengths == [n] * n:
        return by_row, False
    if indices == list(range(1, n + 1)) and lengths == list(range(n, 0, -1)):
        return by_row, True
    fail(
        m,
        "DIAG: not a standard or upper triangular n x n matrix (LIB67 p.81)",
    )
    return None


def _jacobi(
    a: list[list[float]], bound: float | None
) -> tuple[list[list[float]], list[list[float]]]:
    """Diagonalize the symmetric matrix A by cyclic Jacobi rotations of
    the off-diagonal elements above BOUND, or above 2^-48 times the
    smallest diagonal element's magnitude when it is None; return it and
    the matrix whose columns are the eigenvectors.
    """
    n = len(a)
    v = [[1.0 if j == i else 0.0 for j in range(n)] for i in range(n)]

    def limit() -> float:
        if bound is not None:
            return bound
        return _DIAG_BOUND * min(abs(a[i][i]) for i in range(n))

    for _ in range(_DIAG_SWEEPS):
        if all(
            abs(a[p][q]) <= limit() for p in range(n) for q in range(p + 1, n)
        ):
            break
        for p in range(n):
            for q in range(p + 1, n):
                if abs(a[p][q]) > limit():
                    _rotate(a, v, p, q)
    return a, v


def _rotate(
    a: list[list[float]], v: list[list[float]], p: int, q: int
) -> None:
    """Make A[p][q] zero by one Jacobi rotation of A, and accumulate it
    in V's columns.
    """
    n = len(a)
    apq = a[p][q]
    theta = (a[q][q] - a[p][p]) / (2.0 * apq)
    t = (1.0 if theta >= 0 else -1.0) / (
        abs(theta) + (theta * theta + 1) ** 0.5
    )
    c = 1.0 / (t * t + 1) ** 0.5
    sn = t * c
    a[p][p] -= t * apq
    a[q][q] += t * apq
    a[p][q] = a[q][p] = 0.0
    for r in range(n):
        if r not in (p, q):
            arp, arq = a[r][p], a[r][q]
            a[r][p] = a[p][r] = c * arp - sn * arq
            a[r][q] = a[q][r] = sn * arp + c * arq
        vrp, vrq = v[r][p], v[r][q]
        v[r][p] = c * vrp - sn * vrq
        v[r][q] = sn * vrp + c * vrq


def _symmetric(
    m: Machine, by_row: list[list[int]], *, triangular: bool
) -> list[list[float]] | None:
    """Return DIAG's symmetric matrix from the upper triangle of the
    cells BY_ROW; None after stopping the run if an element is an
    integer other than 0 (LIB67 p.81: "of floating point type").
    """
    n = len(by_row)
    a = [[0.0] * n for _ in range(n)]
    for i, row in enumerate(by_row):
        for j, cell in enumerate(row, i if triangular else 0):
            word = m.mem[cell]
            if word and word >> 48 == 0:
                fail(m, "DIAG: A is not floating point (LIB67 p.81)")
                return None
            if j >= i:
                a[i][j] = a[j][i] = float(number(word))
    return a


def _off_diagonal(x: float) -> float:
    """Return the off-diagonal element X, or 0.0 if it is too small for
    an R1 word, as FMP gives 0 on underflow: the bound only limits it.
    """
    try:
        float_word(x)
    except OverflowError:
        if abs(x) < 1:
            return 0.0
    return x


def diag(s: GenieSpirel, m: Machine) -> None:
    """DIAG(A,B,C): diagonalize the symmetric floating matrix A in place,
    and make B the matrix of its eigenvectors as rows (LIB67 p.81).

    The addresses of A's and B's codewords and of C are on the B6-list,
    and are dropped.  B "null if no eigenvectors desired" is Z, 0 on the
    B6-list (planner's call 92); otherwise B is freed and made anew, n x
    n, row i the eigenvector of the eigenvalue A_i,i.  C is "upper bound
    on off-diagonal elements of diagonalized matrix, null for upper
    bound as 2^-48 times smallest diagonal element in result"; we take
    the smallest magnitude, and a C of 0 or less as null.  "The input
    matrix may be stored in upper triangular form, initial row indices
    1,2,...,n" (TTAKE's, p.154): A keeps its form, and only the upper
    triangle of a standard A is read, the matrix being symmetric.

    "Errors: none."  What p.81 does not cover stops the run (planner's
    call 13): A null, not a matrix, not square or in neither form; an
    element of A an integer other than 0 (p.81: "of floating point
    type"; TTAKE's zeros are integer words); B the same matrix as A.
    The off-diagonal elements are stored as the rotations leave them
    (one rotated is 0.0), but 0.0 for one too small for an R1 word; at
    most 50 sweeps are made (our choices).

    RECONSTRUCTION diag-order: how DIAG diagonalizes, and so the order
    of the eigenvalues and the eigenvectors' signs. Evidence: LIB67 p.81
    gives the arguments, the bound, the triangular form and SQR as
    support; no method. Ours: cyclic Jacobi rotations (p < q, row by
    row) of each off-diagonal element above the bound, until none is;
    the eigenvalues stay on the diagonal where the rotations leave them,
    and the eigenvectors' signs are as computed (planner's call 87).
    """
    b6 = m.b[6] - 3
    m.b[6] = b6
    at = m.mem[b6] & SHORT_MASK
    b_at = m.mem[b6 + 1] & SHORT_MASK
    c = number(m.read(m.mem[b6 + 2] & SHORT_MASK))
    if b_at == at:
        fail(m, "DIAG: B is the matrix A")
        return
    form = _diag_form(s, m, at)
    if form is None:
        return
    by_row, triangular = form
    n = len(by_row)
    a = _symmetric(m, by_row, triangular=triangular)
    if a is None:
        return
    a, v = _jacobi(a, float(c) if c > 0 else None)
    result_rows = [
        [
            a[i][j] if i == j else _off_diagonal(a[i][j])
            for j in range(i if triangular else 0, n)
        ]
        for i in range(n)
    ]
    words = _float_words(m, "DIAG", result_rows)
    vectors = _float_words(
        m, "DIAG", [[v[r][i] for r in range(n)] for i in range(n)]
    )
    if words is None or vectors is None:
        return
    for row, row_words in zip(by_row, words, strict=True):
        for cell, word in zip(row, row_words, strict=True):
            m.mem[cell] = word
    if b_at == 0:
        return_via_pf(m)
        return

    def made(m: Machine) -> None:
        fill(s, b_at, vectors)

    create(s, m, b_at, (n, n), made)

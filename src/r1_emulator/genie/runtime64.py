"""Python stand-ins for the 1964 Genie SPIREL routines behind *172-*230.

The 1964 notes list the "Genie SPIREL" programs at fixed codewords (1964
p.54-56), but their code does not survive.  The ones scalar programs
need are written here in Python from what the notes and the compile
listings say of them, and registered in `STAND_INS`; `install` puts them
in a `GenieSpirel1964` and names each in ``stand_ins_named``.  What the
1964 and 1967 runtimes share (printing, parameter words, DATA's reader,
PUNCH and READ, the standard vectors and matrices) is in `runtime`, and
CONTROL in `control`.  None of this is the original code.

Conventions (1964 p.14, p.54-56, p.80; REMND and SUBR listings p.62-65):

- A library function (*200-*207, FIX, EVEN) is called by TSR with its
  argument in T7 and returns through PF with the result in U and T7.
- The powers (*215, *216) take the base in U and the exponent in R.
- The I/O program (*212) is reached by TRA, so it returns through P2:
  ``SB1 @op`` selects the operation, the parameter words follow the TRA
  and end with a null word, and control returns after the null.
- CONTROL (*230), VSPACE (*213) and MSPACE (*214) take their
  parameters on the B6-list, drop them and return through PF.
- The non-scalar programs (*210, *211, *220-*225, *226, *231; 1964 p.55,
  p.56, p.82-83) take codeword addresses in T7 or B1 and B2, a null B1
  or B2 meaning U* (240); INV and TRAN (*224, *225) leave their result
  in U* (p.78; planner's call 71).  Vectors and matrices have the
  standard forms of p.82, made through the transcribed STEX (*135) by
  `call_stex`.
  An operand is freed only when it is U* (planner's call 10).
- An error stops the run: `Halt.HANG` and ``"GENIE: <message>"``
  (planner's call 13).  The messages are ours, except where a page is
  cited.
"""

from __future__ import annotations

import functools
import math
from typing import TYPE_CHECKING

from ..cpu import SL, Halt, Machine
from ..spirel import GENIE_ACCUMULATOR
from ..word import SHORT_MASK, float_value, int_to_word, mant_to_int
from .analyse import FALSE_WORD, TRUE_WORD
from .control import control64
from .library import Shape
from .matrices import (
    _product,
    _value,
    _words,
    eliminate,
    write_new_accumulator,
)
from .reconstruction import used
from .runtime import (
    INTEGER_RANGE,
    NAME_BITS,
    SL14,
    STAR,
    Operand,
    StandIn,
    accumulator_or,
    call_stex,
    create,
    data_array,
    decode_parameter,
    dimensions,
    fail,
    fill,
    float_result,
    format_lines,
    format_number,
    number,
    print_lines,
    punch_array,
    punch_scalar,
    read_array,
    read_decimal,
    read_scalar,
    result,
    result_word,
    return_via_pf,
    rows,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from ..spirel import GenieSpirel, GenieSpirel1964

__all__ = [
    "STAND_INS",
    "Operand",
    "StandIn",
    "call_stex",
    "decode_parameter",
    "fail",
    "format_lines",
    "format_number",
    "install",
    "print_lines",
]

_INTEGER_LIMIT = 1 << 15  # DATA integers, 1964 p.31
_EXPONENTS = "e*"  # DATA exponent letters, SP64 p.32 (planner's call 56)
_DATA, _PRINT, _PUNCH, _READ = 1, 2, 3, 4  # (B1) for *212, 1964 p.54
# (B1) = 5 is DATA of matrices: our choice, since a parameter word has no
# room for a shape (planner's call 8); code generation knows the shape.
_DATA_MATRICES = 5


# ------------------------------------------------------- library functions


def _argument(m: Machine) -> float:
    return float_value(m.a[7])


def _sin(s: GenieSpirel, m: Machine) -> None:
    float_result(m, "SIN", math.sin(_argument(m)))


def _cos(s: GenieSpirel, m: Machine) -> None:
    float_result(m, "COS", math.cos(_argument(m)))


def _sqr(s: GenieSpirel, m: Machine) -> None:
    x = _argument(m)
    if x < 0:
        fail(m, "SQR of a negative number")
        return
    float_result(m, "SQR", math.sqrt(x))


def _exp(s: GenieSpirel, m: Machine) -> None:
    try:
        y = math.exp(_argument(m))
    except OverflowError:
        y = math.inf
    float_result(m, "EXP", y)


def _log(s: GenieSpirel, m: Machine) -> None:
    x = _argument(m)
    if x <= 0:
        fail(m, "LOG of a number not positive")
        return
    float_result(m, "LOG", math.log(x))


def _atan(s: GenieSpirel, m: Machine) -> None:
    float_result(m, "ATAN", math.atan(_argument(m)))


def _tan(s: GenieSpirel, m: Machine) -> None:
    float_result(m, "TAN", math.tan(_argument(m)))


def _cot(s: GenieSpirel, m: Machine) -> None:
    x = _argument(m)
    if math.sin(x) == 0:
        fail(m, "COT of a multiple of pi")
        return
    float_result(m, "COT", math.cos(x) / math.sin(x))


def _int_power(s: GenieSpirel, m: Machine) -> None:
    """*215: integer (U) to the integer power (R).

    A negative power gives 0 for every base (1964 p.21, planner's call
    11).
    """
    base, power = mant_to_int(m.a[1]), mant_to_int(m.a[2])
    if abs(base) > 1 and power >= 47:
        fail(m, "integer power too large")
        return
    value = 0 if power < 0 else base**power
    if abs(value) >= INTEGER_RANGE:
        fail(m, "integer power too large")
        return
    result(m, int_to_word(value))


def _float_power(s: GenieSpirel, m: Machine) -> None:
    """*216: float (U) to the float power (R), by LOG and EXP (p.55).

    A negative base fails, as LOG would; a zero base gives 0 for a
    positive power (our choice) and fails otherwise.
    """
    base, power = float_value(m.a[1]), float_value(m.a[2])
    if base < 0 or (base == 0 and power <= 0):
        fail(m, "a power of a number not positive (by LOG, 1964 p.55)")
        return
    try:
        value = 0.0 if base == 0 else math.exp(power * math.log(base))
    except OverflowError:
        value = math.inf
    float_result(m, "power", value)


def _fix(s: GenieSpirel, m: Machine) -> None:
    """*217 FIX: the nearest integer, halves away from zero.

    RECONSTRUCTION fix-1964-rounding: how 1964's FIX rounds. Evidence:
    1964 p.14 and p.54 give FIX of a scalar as an integer, and say no
    more; LIB67 p.88 has 1967's FIX give the "integer closest to A,
    rounded up in absolute value". Ours: the nearest integer, halves
    away from zero, as 1967's (reconstruction fix-1967-range); a result
    of 2^47 or more in size stops the run.
    """
    used(s, "fix-1964-rounding")
    x = _argument(m)
    n = math.floor(abs(x) + 0.5)
    if n >= INTEGER_RANGE:
        fail(m, "FIX of a number too large")
        return
    result(m, int_to_word(-n if x < 0 else n))


def _even(s: GenieSpirel, m: Machine) -> None:
    """*227 EVEN: TRUE if the integer in T7 is even (1964 p.14)."""
    word = m.a[7]
    if word >> 48 != 0:
        fail(m, "EVEN of a number that is not an integer")
        return
    result(m, TRUE_WORD if mant_to_int(word) % 2 == 0 else FALSE_WORD)


def _not_implemented(name: str) -> Callable[[GenieSpirel, Machine], None]:
    def routine(s: GenieSpirel, m: Machine) -> None:
        fail(m, f"{name} not implemented")

    return routine


# --------------------------------------------------------- the I/O program


def _read_decimal(s: GenieSpirel, m: Machine) -> int | str:
    """Read one DATA number as 1964 GENIE does: below 2^15, with an
    exponent ``e`` or ``*`` (1964 p.31; SP64 p.32).
    """
    return read_decimal(
        s, m, integer_limit=_INTEGER_LIMIT, exponents=_EXPONENTS
    )


def _io(s: GenieSpirel, m: Machine) -> None:
    """*212, the I/O program: (B1) is 1 DATA, 2 PRINT, 3 PUNCH, 4 READ
    (1964 p.54), or 5 DATA of matrices (our choice, see `_data_array`).

    Each takes scalars, vectors and matrices.  With SL14 off, DATA prints
    ``DATA NAME`` before each item (1964 p.32).  PUNCH and READ of a
    vector or matrix use `runtime.punch_array` and `runtime.read_array`,
    as 1967's ←INOU does; READ makes what the tape holds (planner's call
    73).
    """
    _io_from(s, m, m.b[1], m.special[4])  # P2: the word after the TRA


def _io_from(s: GenieSpirel, m: Machine, op: int, at: int) -> None:
    """Do the I/O of the parameter words from AT on, then return.

    DATA and READ of a vector or matrix make it through STEX, and go on
    with the next word when STEX has returned.
    """
    while (word := m.mem[at]) != 0:
        operand = decode_parameter(m, at)
        at += 1
        data = op in (_DATA, _DATA_MATRICES)
        if data and not m.light_on(SL, SL14):
            m.printer.lines.append(f"DATA {operand.name}")
        resume = functools.partial(_resume_io, s, op=op, at=at)
        if data and operand.kind == "array":
            _data_array(s, m, operand, resume, matrix=op == _DATA_MATRICES)
            return
        if op == _READ and operand.kind == "array":
            read_array(s, m, operand, word & NAME_BITS, resume)
            return
        if op == _DATA_MATRICES:
            fail(m, f"DATA {operand.name}: a scalar in a list of matrices")
            return
        error = _io_one(s, m, op, operand, word & NAME_BITS)
        if error is not None:
            fail(m, error)
            return
    m.b[0] = at + 1


def _resume_io(s: GenieSpirel, m: Machine, *, op: int, at: int) -> None:
    _io_from(s, m, op, at)


def _io_one(
    s: GenieSpirel, m: Machine, op: int, operand: Operand, name_bits: int
) -> str | None:
    """Do one operation other than DATA of an array; return an error."""
    if op == _PRINT:
        m.printer.lines.extend(print_lines(s, operand))
        return None
    if op not in (_DATA, _PUNCH, _READ):
        return f"I/O operation {op} unknown"
    if operand.kind == "array":  # PUNCH: DATA and READ are `_io_from`'s
        words = rows(s, operand.address)
        if words is None:
            return f"PUNCH {operand.name}: a null vector or matrix"
        matrix = m.mem[operand.address] & STAR
        shape = Shape.MATRIX if matrix else Shape.VECTOR
        punch_array(s, m, name_bits, words, shape)
        return None
    if op == _PUNCH:
        punch_scalar(m, operand, name_bits)
        return None
    if op == _READ:
        return read_scalar(m, operand, name_bits)
    value = _read_decimal(s, m)
    if isinstance(value, str):
        return value
    m.mem[operand.address] = value
    return None


def _data_array(
    s: GenieSpirel,
    m: Machine,
    operand: Operand,
    then: Callable[[Machine], None],
    *,
    matrix: bool,
) -> None:
    """Read a vector or a MATRIX by `runtime.data_array` (1964 p.31-32).

    The parameter word has no room for a shape (planner's call 8), so the
    compiler says which: ``(B1) = 5`` is DATA of matrices (our choice).
    """
    data_array(
        s, m, operand, then, matrix=matrix, read=lambda: _read_decimal(s, m)
    )


# ---------------------------------------------------------- non-scalars


def _length(s: GenieSpirel, m: Machine) -> None:
    """*210 LENGTH and ROW: T7 holds the ``*`` codeword address; the
    integer length, or number of rows, goes to U and T7 (1964 p.14).
    A null codeword gives 0.
    """
    cw = m.mem[m.a[7] & SHORT_MASK]
    result(m, int_to_word(cw >> 39 & SHORT_MASK))


def _col(s: GenieSpirel, m: Machine) -> None:
    """*211 COL: the number of columns of a matrix (1964 p.14).

    It is the length of the first row; a null matrix gives 0.
    """
    at = m.a[7] & SHORT_MASK
    if m.mem[at] == 0:
        result(m, int_to_word(0))
        return
    if not m.mem[at] & STAR:
        fail(m, "COL of a vector (1964 p.14: 'A' matrix)")
        return
    cols = dimensions(s, at)[1] or 0
    result(m, int_to_word(cols))


def _space_parameter(m: Machine, at: int, who: str) -> int | None:
    """Return the integer at the address in the B6-list word AT."""
    word = m.mem[m.mem[at] & SHORT_MASK]
    n = mant_to_int(word)
    if word >> 48 != 0 or n < 0:
        fail(m, f"{who}: {number(word)} is not an integer 0 or more")
        return None
    return n


def _vspace(s: GenieSpirel, m: Machine) -> None:
    """*213 VSPACE(A,B): make vector A of length B, of zeros (1964 p.14).

    STEX frees A's old block.  The parameters are dropped from the
    B6-list.
    """
    b6 = m.b[6]
    at = m.mem[b6 - 2] & SHORT_MASK
    n = _space_parameter(m, b6 - 1, "VSPACE")
    m.b[6] = b6 - 2
    if n is not None:
        create(s, m, at, (n, None), lambda m: None)


def _mspace(s: GenieSpirel, m: Machine) -> None:
    """*214 MSPACE(A,B,C): make matrix A, B rows by C columns, of zeros
    (1964 p.14).  STEX frees A's old blocks.
    """
    b6 = m.b[6]
    at = m.mem[b6 - 3] & SHORT_MASK
    n_rows = _space_parameter(m, b6 - 2, "MSPACE")
    cols = (
        _space_parameter(m, b6 - 1, "MSPACE") if n_rows is not None else None
    )
    m.b[6] = b6 - 3
    if n_rows is not None and cols is not None:
        create(s, m, at, (n_rows, cols), lambda m: None)


def _copy(s: GenieSpirel, m: Machine) -> None:
    """*220: copy the non-scalar at (B2) to (B1); a null B1 is set to 240
    first (1964 p.55).
    """
    dest = m.b[1] = accumulator_or(s, m, 1)
    src = m.b[2]
    if dest == src:
        return_via_pf(m)
        return
    if m.mem[src] == 0:
        call_stex(s, m, dest, 0, lambda m, _: None)
        return

    def copied(m: Machine) -> None:
        fill(s, dest, rows(s, src) or [])

    create(s, m, dest, dimensions(s, src), copied)


def _scale(s: GenieSpirel, m: Machine) -> None:
    """*226: the floating scalar in U times the non-scalar at (B1), into
    U* (1964 p.55).  U* itself is scaled in place: an operand in U* is
    consumed (planner's call 10).
    """
    x = number(m.a[1])
    src = accumulator_or(s, m, 1)
    if m.mem[src] == 0:
        fail(m, "*226: a null vector or matrix")
        return

    def scaled(m: Machine) -> None:
        out = []
        for row in rows(s, src) or []:
            words = []
            for p in (x * number(word) for word in row):
                if (w := result_word(m, "*226", float(p))) is None:
                    return
                words.append(w)
            out.append(words)
        fill(s, GENIE_ACCUMULATOR, out)

    if src == GENIE_ACCUMULATOR:
        scaled(m)
        if m.halt is not Halt.HANG:
            return_via_pf(m)
        return
    create(s, m, GENIE_ACCUMULATOR, dimensions(s, src), scaled)


def _described(shape: Shape, values: list[list[int | float]]) -> str:
    """Return ``a vector of length n`` or ``a r by c matrix``."""
    if shape is Shape.VECTOR:
        return f"a vector of length {len(values[0])}"
    return f"a {len(values)} by {len(values[0])} matrix"


def _sum(
    number_: int, op: Callable[[int | float, int | float], int | float]
) -> Callable[[GenieSpirel, Machine], None]:
    """*221 and *222: the non-scalar at (B1) plus or minus the one at
    (B2), element by element, into U* (1964 p.55); a null B1 or B2 is
    U*, which is consumed (planner's call 10).  Integer and integer stay
    integer.  Operands of different shapes or sizes, or a null one, stop
    the run (planner's call 67).
    """
    name = f"*{number_:o}"

    def routine(s: GenieSpirel, m: Machine) -> None:
        operands = []
        for register in (1, 2):
            at = accumulator_or(s, m, register)
            if m.mem[at] == 0:
                fail(m, f"{name}: a null vector or matrix")
                return
            value = _value(s, at)
            if value is None:  # rows of different lengths: stopped
                return
            operands.append(value)
        (shape, x), (other, y) = operands
        if shape is not other:
            fail(m, f"{name}: a vector and a matrix")
            return
        if (len(x), len(x[0])) != (len(y), len(y[0])):
            if shape is Shape.VECTOR:
                lengths = f"{len(x[0])} and {len(y[0])}"
                fail(m, f"{name}: vectors of lengths {lengths}")
            else:
                pair = f"{_described(shape, x)} and {_described(other, y)}"
                fail(m, f"{name}: {pair}")
            return
        values = [
            [op(a, b) for a, b in zip(xr, yr, strict=True)]
            for xr, yr in zip(x, y, strict=True)
        ]
        words = _words(m, name, values)
        if words is not None:
            write_new_accumulator(
                s, m, words, shape=shape, then=lambda m: None
            )

    return routine


_add = _sum(0o221, lambda a, b: a + b)
_subtract = _sum(0o222, lambda a, b: a - b)


def _multiply(s: GenieSpirel, m: Machine) -> None:
    """*223: the product of the non-scalars at (B1) and (B2) (1964
    p.55).  Two vectors give their scalar product, to U and T7; a vector
    and a matrix give a vector, the vector taken as a row on the left
    and a column on the right; two matrices give a matrix; those go to
    U*.  An operand in U* is consumed (planner's call 10).  Sizes that
    do not fit, or a null operand, stop the run (planner's call 67).
    """
    ats = (accumulator_or(s, m, 1), accumulator_or(s, m, 2))
    operands = []
    for at in ats:
        if m.mem[at] == 0:
            fail(m, "*223: a null vector or matrix")
            return
        value = _value(s, at)
        if value is None:  # rows of different lengths: stopped
            return
        operands.append(value)
    (left, x), (right, y) = operands
    if left is Shape.VECTOR and right is Shape.VECTOR:
        _dot(s, m, x[0], y[0], freed=GENIE_ACCUMULATOR in ats)
        return
    column = [[e] for e in y[0]] if right is Shape.VECTOR else y
    if len(x[0]) != len(column):
        what = f"{_described(left, x)} times {_described(right, y)}"
        fail(m, f"*223: {what}")
        return
    values = _product(x, column, len(column))
    if right is Shape.VECTOR:
        values = [[r[0] for r in values]]
    words = _words(m, "*223", values)
    if words is not None:
        matrix = left is right is Shape.MATRIX
        shape = Shape.MATRIX if matrix else Shape.VECTOR
        write_new_accumulator(s, m, words, shape=shape, then=lambda m: None)


def _dot(
    s: GenieSpirel,
    m: Machine,
    a: list[int | float],
    b: list[int | float],
    *,
    freed: bool,
) -> None:
    """Leave the scalar product of A and B in U and T7; free U* if FREED."""
    if len(a) != len(b):
        fail(m, f"*223: vectors of lengths {len(a)} and {len(b)}")
        return
    total = sum((x * y for x, y in zip(a, b, strict=True)), start=0)
    word = result_word(m, "*223", total)
    if word is None:
        return
    if freed:
        call_stex(s, m, GENIE_ACCUMULATOR, 0, lambda m, _: result(m, word))
        return
    result(m, word)


def _float(s: GenieSpirel, m: Machine) -> None:
    """*231: float the non-scalar at (B1) in place, a null B1 meaning U*
    (1964 p.56, p.82; planner's call 68).  Floating elements are left as
    they are.  A null vector or matrix stops the run.
    """
    at = accumulator_or(s, m, 1)
    words = rows(s, at)
    if words is None:
        fail(m, "*231: a null vector or matrix")
        return
    out = []
    for row in words:
        floated = []
        for word in row:
            if word >> 48 != 0:  # floating already
                floated.append(word)
                continue
            w = result_word(m, "*231", float(mant_to_int(word)))
            if w is None:
                return
            floated.append(w)
        out.append(floated)
    fill(s, at, out)
    return_via_pf(m)


def _inv(s: GenieSpirel, m: Machine) -> None:
    """*224 INV: the inverse of the matrix whose ``*`` codeword address
    is in T7, a floating matrix in U* (1964 p.14, p.78, p.80; planner's
    call 71).  T7 is left as it was.

    1964 p.14 gives INV(A) "if A non-singular" and no error: a singular,
    null or non-square matrix, or a vector, stops the run (call 67).  The
    singularity test is `matrices.eliminate`'s, as 1967's INV has it
    (reconstruction singular-stops).
    """
    value = _value(s, m.a[7] & SHORT_MASK)
    if value is None:
        if m.halt is not Halt.HANG:
            fail(m, "INV of a null matrix")
        return
    shape, a = value
    if shape is Shape.VECTOR:
        fail(m, "INV of a vector")
        return
    if len(a) != len(a[0]):
        fail(m, f"INV of a {len(a)} by {len(a[0])} matrix")
        return
    solved = eliminate(s, [[float(x) for x in row] for row in a])
    if solved is None:
        fail(m, "INV of a singular matrix")
        return
    words = _words(m, "INV", [[float(x) for x in row] for row in solved[0]])
    if words is not None:
        write_new_accumulator(
            s, m, words, shape=Shape.MATRIX, then=lambda m: None
        )


def _tran(s: GenieSpirel, m: Machine) -> None:
    """*225 TRAN: the transpose of the matrix whose ``*`` codeword address
    is in T7, of its type, in U* (1964 p.14, p.78, p.80; planner's call
    71).  A null matrix or a vector stops the run (call 67).
    """
    at = m.a[7] & SHORT_MASK
    value = _value(s, at)
    if value is None:
        if m.halt is not Halt.HANG:
            fail(m, "TRAN: a null matrix")
        return
    if value[0] is Shape.VECTOR:
        fail(m, "TRAN: a vector")
        return
    words = rows(s, at) or []
    transposed = [list(column) for column in zip(*words, strict=True)]
    write_new_accumulator(
        s, m, transposed, shape=Shape.MATRIX, then=lambda m: None
    )


# ------------------------------------------------------------ registry


def _registry() -> dict[int, StandIn]:
    p14 = "1964 p.14, p.54"
    entries = [
        StandIn(0o172, "SMBLZ", _not_implemented("SMBLZ"), "1964 p.54"),
        StandIn(0o174, "CNTXT", _not_implemented("CNTXT"), "1964 p.54"),
        StandIn(0o200, "SIN", _sin, p14),
        StandIn(0o201, "COS", _cos, p14),
        StandIn(0o202, "SQR", _sqr, p14),
        StandIn(0o203, "EXP", _exp, p14),
        StandIn(0o204, "LOG", _log, p14),
        StandIn(0o205, "ATAN", _atan, p14),
        StandIn(0o206, "TAN", _tan, p14),
        StandIn(0o207, "COT", _cot, p14),
        StandIn(0o210, "LENGTH, ROW", _length, p14),
        StandIn(0o211, "COL", _col, p14),
        StandIn(0o212, "I/O", _io, "1964 p.31-33, p.54, p.65"),
        StandIn(0o213, "VSPACE", _vspace, p14),
        StandIn(0o214, "MSPACE", _mspace, p14),
        StandIn(0o215, "int^int", _int_power, "1964 p.21, p.55"),
        StandIn(0o216, "float^float", _float_power, "1964 p.21, p.55"),
        StandIn(0o217, "FIX", _fix, p14),
        StandIn(0o220, "copy", _copy, "1964 p.55, p.83"),
        StandIn(0o221, "add", _add, "1964 p.55-56"),
        StandIn(0o222, "subtract", _subtract, "1964 p.55-56"),
        StandIn(0o223, "multiply", _multiply, "1964 p.55-56"),
        StandIn(0o224, "INV", _inv, "1964 p.14, p.54, p.78, p.80"),
        StandIn(0o225, "TRAN", _tran, "1964 p.14, p.54, p.78, p.80"),
        StandIn(0o226, "scalar times non-scalar", _scale, "1964 p.55, p.82"),
        StandIn(0o227, "EVEN", _even, "1964 p.14, p.55"),
        StandIn(0o230, "CONTROL", control64, "1964 p.14, p.36, p.80"),
        StandIn(0o231, "float a non-scalar", _float, "1964 p.56, p.82"),
    ]
    return {e.number: e for e in entries}


STAND_INS: dict[int, StandIn] = _registry()
"""Every 1964 Genie SPIREL routine run as Python, by codeword address."""


def install(s: GenieSpirel1964) -> None:
    """Register every stand-in in S as a native program, and name it.

    It also takes the one-word trampoline of `call_stex`, which must be
    done before STEX is activated.
    """
    for address, stand_in in STAND_INS.items():
        s.native(address, functools.partial(stand_in.run, s))
        s.stand_ins_named[f"*{address:o}"] = (
            f"{stand_in.name} ({stand_in.source})"
        )
    s.make_trampoline()

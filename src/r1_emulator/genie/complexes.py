"""Complex words and pairs, and the 1967 library's complex stand-ins.

A complex scalar is a pair of words in consecutive locations, the real
part followed by the imaginary part, both floating point (LIB67 p.30;
1967 p.80).  A complex external is two Symbol and Value Table entries,
its name, then ``ditto`` (SP68 p.48; `spirel.Spirel1968.define_pair`).
The complex scalar accumulator CMPLX is such a pair, and so is the
complex non-scalar accumulator CSTAR, whose entries are two codewords
(LIB67 p.16; 1967 p.87).

The scalar routines here are LIB67's "special" ones, called ``TSR
*NAME`` with their operands' real-part addresses in index registers or
U and R (LIB67 p.30, p.37, p.44, p.46, p.55, p.74, p.79), and MOD,
whose complex argument is two words on the B6-list (LIB67 p.17-19,
p.117).
Each returns through PF; a complex result is in U (real part), R
(imaginary part) and CMPLX (`scalar_result`).  None of this is the
original code.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from ..cpu import Halt
from ..word import SHORT_MASK, int_to_word, mant_to_int
from .forms import is_array, standard
from .library import ARRAY_MARK, Shape
from .matrices import read_array
from .reconstruction import used
from .runtime import (
    STAR,
    accumulator_or,
    call_stex,
    create,
    dimensions,
    error_line,
    fail,
    fill,
    float_result,
    format_number,
    number,
    result,
    result_word,
    return_via_pf,
    rows,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from ..cpu import Machine
    from ..spirel import Spirel1968

    type _StandIn = Callable[[Spirel1968, Machine], None]

__all__ = [
    "cadd",
    "ccexp",
    "ccol",
    "cdiv",
    "cfexp",
    "cleng",
    "cmadd",
    "cmcon",
    "cmcpy",
    "cmmpy",
    "cmpy",
    "cmspa",
    "cmsub",
    "complex_operand",
    "complex_rows",
    "crow",
    "csmdv",
    "csmmp",
    "csub",
    "cvspa",
    "cxexp",
    "mcmpl",
    "mod",
    "no_operation",
    "read_pair",
    "scalar_result",
    "write_cstar",
    "write_pair",
    "write_pair_of",
]


def read_pair(m: Machine, addr: int) -> complex:
    """Return the complex scalar whose real part is at ADDR and whose
    imaginary part is at ADDR + 1; an integer word is taken at its value.
    """
    re = float(number(m.read(addr)))
    im = float(number(m.read(addr + 1)))
    return complex(re, im)


def _pair_words(m: Machine, z: complex, name: str) -> tuple[int, int] | None:
    """Return Z's two floating words, or None after stopping the run if
    either part has no word (`result_word`, planner's call 13).
    """
    re = result_word(m, name, z.real)
    if re is None:
        return None
    im = result_word(m, name, z.imag)
    if im is None:
        return None
    return re, im


def write_pair(m: Machine, addr: int, z: complex, name: str) -> bool:
    """Store Z at ADDR (real part) and ADDR + 1 (imaginary part).

    Returns False, storing nothing, after `fail` if a part is out of
    range: NAME is the routine the message names.
    """
    words = _pair_words(m, z, name)
    if words is None:
        return False
    m.write(addr, words[0])
    m.write(addr + 1, words[1])
    return True


def scalar_result(s: Spirel1968, m: Machine, z: complex, name: str) -> None:
    """Leave the complex result Z in U (real part), R (imaginary part)
    and CMPLX, and return through PF (LIB67 p.30: "result in U, R and in
    complex scalar accumulator, CMPLX").  A part out of range stops the
    run naming NAME.
    """
    words = _pair_words(m, z, name)
    if words is None:
        return
    cmplx = s.define_pair("CMPLX")
    m.mem[cmplx], m.mem[cmplx + 1] = words
    m.u, m.r = words
    return_via_pf(m)


def _power(base: complex, power: complex) -> complex:
    """Return BASE ** POWER on cmath's principal branch; a result too
    large for Python is infinite, which `scalar_result` stops on.
    """
    try:
        return base**power
    except OverflowError:
        return complex(math.inf, math.inf)


def _zero_base(
    s: Spirel1968, m: Machine, name: str, base_at: int, *, error: bool
) -> None:
    """Give a zero base's result, 0, with the error line if ERROR (LIB67
    p.37, p.46, p.79).  The line's argument is the base's real part (our
    choice: the page says only "prints error message").
    """
    if error:
        error_line(m, name, f"ARGUMENT {format_number(m.read(base_at))}")
    scalar_result(s, m, 0j, name)


# ------------------------------------------------- B1 and B2 operands


def _binary(
    name: str, op: Callable[[complex, complex], complex]
) -> Callable[[Spirel1968, Machine], None]:
    """Return the stand-in of CADD, CSUB or CMPY: OP of the pairs whose
    real parts are at (B1) and (B2) (LIB67 p.30, p.74, p.55).
    """

    def routine(s: Spirel1968, m: Machine) -> None:
        a = read_pair(m, m.b[1])
        b = read_pair(m, m.b[2])
        scalar_result(s, m, op(a, b), name)

    return routine


cadd = _binary("CADD", lambda a, b: a + b)
csub = _binary("CSUB", lambda a, b: a - b)
cmpy = _binary("CMPY", lambda a, b: a * b)


def cdiv(s: Spirel1968, m: Machine) -> None:
    """CDIV: the pair at (B1) divided by the pair at (B2) (LIB67 p.44).

    RECONSTRUCTION cdiv-zero: what CDIV does with a zero denominator.
    Evidence: LIB67 p.44 gives CDIV's registers and "Errors: none"; no
    page says what a zero divisor gives. Ours: the run stops with
    ``GENIE: CDIV: division by zero``, as error-halts stops for what the
    manual does not cover (planner's calls 13 and 103).
    """
    a = read_pair(m, m.b[1])
    b = read_pair(m, m.b[2])
    if b == 0:
        used(s, "cdiv-zero")
        fail(m, "CDIV: division by zero")
        return
    scalar_result(s, m, a / b, "CDIV")


# ------------------------------------------------------------- powers


def cxexp(s: Spirel1968, m: Machine) -> None:
    """CXEXP: the pair at U's address part to the integer power (R)
    (LIB67 p.79).  A zero base gives 0, with the error line when (R) <= 0
    ("zero if base = 0 and input (R) > 0").  A floating (R) is taken at
    its mantissa, as FXEXP takes it (our choice).
    """
    base_at = m.u & SHORT_MASK
    base, power = read_pair(m, base_at), mant_to_int(m.r)
    if base == 0:
        _zero_base(s, m, "CXEXP", base_at, error=power <= 0)
        return
    scalar_result(s, m, _power(base, power), "CXEXP")


def cfexp(s: Spirel1968, m: Machine) -> None:
    """CFEXP: the pair at U's address part to the floating power (R)
    (LIB67 p.46); a zero base gives 0 and the error line.
    """
    base_at = m.u & SHORT_MASK
    base, power = read_pair(m, base_at), float(number(m.r))
    if base == 0:
        _zero_base(s, m, "CFEXP", base_at, error=True)
        return
    scalar_result(s, m, _power(base, power), "CFEXP")


def ccexp(s: Spirel1968, m: Machine) -> None:
    """CCEXP: the pair at U's address part to the power of the pair at
    R's address part (LIB67 p.37); a zero base gives 0 and the error
    line.
    """
    base_at = m.u & SHORT_MASK
    base, power = read_pair(m, base_at), read_pair(m, m.r & SHORT_MASK)
    if base == 0:
        _zero_base(s, m, "CCEXP", base_at, error=True)
        return
    scalar_result(s, m, _power(base, power), "CCEXP")


# ---------------------------------------------------------------- MOD


def mod(s: Spirel1968, m: Machine) -> None:
    """MOD(A): the modulus of the complex scalar A, real, in U and T7
    (LIB67 p.117).  A is two arguments, the addresses of its real and
    imaginary parts at B6-2 and B6-1, which are dropped (LIB67 p.17-19:
    "Each complex argument is actually two arguments ... Two words are
    used on the B6-list for each complex argument").
    """
    del s
    b6 = m.b[6]
    m.b[6] = b6 - 2
    re = float(number(m.read(m.mem[b6 - 2] & SHORT_MASK)))
    im = float(number(m.read(m.mem[b6 - 1] & SHORT_MASK)))
    float_result(m, "MOD", math.hypot(re, im))


# ------------------------------------------- complex vectors and matrices
#
# A complex vector or matrix is a pair of standard ones whose codewords
# are adjacent, real then imaginary (1967 p.94); the name adheres to the
# real part's, and a routine takes the address of the real part's
# codeword.  CSTAR, the complex non-scalar accumulator, is such a pair;
# a null B1 or B2 means CSTAR, and a routine's non-scalar result goes to
# CSTAR, whose old storage is freed (1967 p.94; LIB67 p.51).  An operand
# that is not CSTAR is kept.  As for the real routines (`matrices`),
# SPIREL monitoring with SL14 off is not done, operands are read before
# the result is made, and the error lines are ``ERROR IN NAME OPERAND``,
# ``ERROR IN NAME DIMENSIONS`` and ``ERROR IN NAME ARGUMENT x``.

type _Rows = list[list[complex]]


def _halves_agree(s: Spirel1968, at: int) -> bool:
    """Say whether the two halves at AT and AT + 1 have one shape; if
    not, stop the run.
    """
    m = s.machine
    re_cw, im_cw = m.mem[at], m.mem[at + 1]
    if (re_cw & STAR) == (im_cw & STAR) and dimensions(s, at) == (
        dimensions(s, at + 1)
    ):
        return True
    fail(m, f"the complex non-scalar at {at:o} has halves of two shapes")
    return False


def complex_rows(s: Spirel1968, at: int) -> _Rows | None:
    """Return the complex vector or matrix whose codewords are at AT (the
    real part's) and AT + 1 (the imaginary part's), by row (a vector is
    one row), or None if either codeword is null.
    """
    re, im = rows(s, at), rows(s, at + 1)
    if re is None or im is None:
        return None
    return [
        [complex(number(x), number(y)) for x, y in zip(a, b, strict=True)]
        for a, b in zip(re, im, strict=True)
    ]


def complex_operand(
    s: Spirel1968, at: int, name: str
) -> tuple[Shape, _Rows] | None:
    """Return the shape and elements of the complex operand at AT for the
    routine NAME, or None: the operand is missing (a null codeword), or
    the run has stopped, as for a form that is not standard
    (`forms.standard`; reconstruction standard-forms-only), or halves
    that differ.
    """
    m = s.machine
    if not standard(s, m, name, at) or not standard(s, m, name, at + 1):
        return None
    if m.mem[at] == 0 or m.mem[at + 1] == 0:
        return None
    if not _halves_agree(s, at):
        return None
    got = complex_rows(s, at)
    if got is None:  # pragma: no cover - both codewords are set
        return None
    if len({len(r) for r in got}) > 1:
        fail(m, f"the matrix at {at:o} has rows of different lengths")
        return None
    return (Shape.MATRIX if m.mem[at] & STAR else Shape.VECTOR), got


def no_operation(m: Machine, name: str) -> None:
    """Print the error line of a missing operand and return, unless the
    run has stopped.
    """
    if m.halt is Halt.HANG:
        return
    error_line(m, name, "OPERAND")
    return_via_pf(m)


def _shape_dims(shape: Shape, values: _Rows) -> tuple[int, int | None]:
    """Return `runtime.create`'s dimensions of VALUES, of SHAPE."""
    if shape is Shape.VECTOR:
        return len(values[0]), None
    return len(values), len(values[0]) if values else 0


def _part_words(
    m: Machine, name: str, values: _Rows
) -> tuple[list[list[int]], list[list[int]]] | None:
    """Return the real and imaginary words of VALUES, or None after
    stopping the run if one is out of range (`runtime.result_word`).
    """
    halves: tuple[list[list[int]], list[list[int]]] = ([], [])
    for row in values:
        re_row, im_row = [], []
        for z in row:
            words = _pair_words(m, z, name)
            if words is None:
                return None
            re_row.append(words[0])
            im_row.append(words[1])
        halves[0].append(re_row)
        halves[1].append(im_row)
    return halves


def write_pair_of(
    s: Spirel1968,
    m: Machine,
    at: int,
    values: _Rows,
    shape: Shape,
    *,
    then: Callable[[Machine], None],
    name: str,
) -> None:
    """Make the complex non-scalar whose codewords are at AT and AT + 1
    anew through STEX, freeing what they labelled, holding VALUES of
    SHAPE; then THEN.  A part out of range stops the run naming NAME.
    """
    words = _part_words(m, name, values)
    if words is None:
        return
    dims = _shape_dims(shape, values)

    def real_made(m: Machine) -> None:
        if m.mem[at]:
            fill(s, at, words[0])
        create(s, m, at + 1, dims, imaginary_made)

    def imaginary_made(m: Machine) -> None:
        if m.mem[at + 1]:
            fill(s, at + 1, words[1])
        then(m)

    create(s, m, at, dims, real_made)


def write_cstar(
    s: Spirel1968,
    m: Machine,
    rows_: _Rows,
    shape: Shape,
    *,
    name: str = "CSTAR",
    then: Callable[[Machine], None] | None = None,
) -> None:
    """Make CSTAR's two blocks through STEX, freeing the old CSTAR, and
    put ROWS_ in them, real parts then imaginary (LIB67 p.51: "result in
    complex non-scalar accumulator, CSTAR"); then THEN, if given.  The
    stand-in returns through PF after it.
    """
    write_pair_of(
        s,
        m,
        s.define_pair("CSTAR"),
        rows_,
        shape,
        then=then or (lambda m: None),
        name=name,
    )


def _free(s: Spirel1968, at: int, then: Callable[[Machine], None]) -> None:
    """Free the storage of the codeword at AT through STEX, then THEN."""
    m = s.machine
    if m.mem[at] == 0:
        then(m)
        return
    call_stex(s, m, at, 0, lambda m, _: then(m))


def _operand_at(s: Spirel1968, m: Machine, register: int) -> int:
    """Return the real part's codeword address in B1 or B2; null means
    CSTAR (LIB67 p.51).
    """
    return m.b[register] or s.define_pair("CSTAR")


def cmcpy(s: Spirel1968, m: Machine) -> None:
    """CMCPY: copy the complex non-scalar at (B2) to (B1), CSTAR if B1 is
    null (LIB67 p.53).  (B1) = (B2), a duplicate codeword in SP68's
    storage control, which is not modelled, does nothing, as MCOPY's
    does (`matrices.mcopy`).
    """
    dest, src = _operand_at(s, m, 1), m.b[2]
    if dest == src:
        return_via_pf(m)
        return
    got = complex_operand(s, src, "CMCPY")
    if got is None:
        no_operation(m, "CMCPY")
        return
    shape, values = got
    write_pair_of(s, m, dest, values, shape, then=lambda m: None, name="CMCPY")


def _complex_space(name: str, count: int) -> _StandIn:
    """CVSPACE(A,B) and CMSPACE(A,B,C) (LIB67 p.78, p.56): the storage of
    both halves of A is freed; then, if every dimension is above 0, A is
    made anew, two blocks of zeros with adjacent codewords: a complex
    ARRAY's two blocks of null codewords, when the compiler has marked
    its codewords (`complexns67`; reconstruction array-a-bit).  A is two
    words on the B6-list, the real part's codeword address, then the
    imaginary part's (LIB67 p.17: "Each complex argument is actually two
    arguments"); COUNT words in all are dropped.
    """

    def routine(s: Spirel1968, m: Machine) -> None:
        b6 = m.b[6]
        at = m.mem[b6 - count] & SHORT_MASK
        dims = []
        for k in range(count - 2, 0, -1):
            word = m.mem[m.mem[b6 - k] & SHORT_MASK]
            if word >> 48 != 0:
                fail(
                    m,
                    f"{name}: the dimension {number(word)} is not an integer",
                )
                return
            dims.append(mant_to_int(word))
        m.b[6] = b6 - count
        array = is_array(s, at)
        for half in (at, at + 1):
            if m.mem[half] == ARRAY_MARK:
                m.mem[half] = 0
        shape = (dims[0], dims[1] if count == 4 else None)
        if min(dims) <= 0:
            shape = (0, None)  # only freed ("if B > 0", p.78)
        create(
            s,
            m,
            at,
            shape,
            lambda m: create(s, m, at + 1, shape, lambda m: None, array=array),
            array=array,
        )

    return routine


cvspa = _complex_space("CVSPA", 3)
cmspa = _complex_space("CMSPA", 4)


def _complex_dimension(name: str, *, column: bool) -> _StandIn:
    """CLENG and CROW, and CCOL when COLUMN: the length of a complex
    vector, or the number of rows or columns of a complex matrix, an
    integer in U and T7 (LIB67 p.49, p.67, p.38).  The argument is two
    words on the B6-list (LIB67 p.17), dropped; its real part's codeword
    gives the number, as LENGT's does (`matrices.length`).  A missing A
    gives 0 and the error line; CCOL of a vector stops the run, as COL's
    does (p.38: "A is complex matrix").
    """

    def routine(s: Spirel1968, m: Machine) -> None:
        b6 = m.b[6]
        m.b[6] = b6 - 2
        at = m.mem[b6 - 2] & SHORT_MASK
        cw = m.mem[at]
        if cw == 0:
            error_line(m, name, "OPERAND")
            result(m, int_to_word(0))
            return
        if not column:
            result(m, int_to_word(cw >> 39 & SHORT_MASK))
            return
        if not cw & STAR:
            fail(m, f"{name} of a vector (LIB67 p.38: A is a complex matrix)")
            return
        result(m, int_to_word(dimensions(s, at)[1] or 0))

    return routine


cleng = _complex_dimension("CLENG", column=False)
crow = _complex_dimension("CROW", column=False)
ccol = _complex_dimension("CCOL", column=True)


def _complex_sum(
    name: str, op: Callable[[complex, complex], complex]
) -> _StandIn:
    """CMADD and CMSUB: (B1) op (B2) into CSTAR (LIB67 p.51, p.57).
    Operands of differing dimensions are used as far as they correspond,
    with the error line.
    """

    def routine(s: Spirel1968, m: Machine) -> None:
        a = complex_operand(s, _operand_at(s, m, 1), name)
        b = (
            complex_operand(s, _operand_at(s, m, 2), name)
            if a is not None
            else None
        )
        if a is None or b is None:
            no_operation(m, name)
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
        write_cstar(s, m, values, shape, name=name)

    return routine


cmadd = _complex_sum("CMADD", lambda x, y: x + y)
cmsub = _complex_sum("CMSUB", lambda x, y: x - y)


def cmmpy(s: Spirel1968, m: Machine) -> None:
    """CMMPY: (B1) times (B2) (LIB67 p.54).

    Two vectors give the scalar Σ A_i·conj(B_i) in CMPLX (and U and R,
    as the scalar routines leave it); a matrix and a vector give a
    vector, the vector a row on the left and a column on the right; two
    matrices give a matrix, in CSTAR.  Dimensions that do not fit are
    used as far as they correspond, with the error line.  An operand in
    CSTAR is used up by a scalar result too, as MMPY's in U* is
    (planner's call 10).
    """
    ats = (_operand_at(s, m, 1), _operand_at(s, m, 2))
    a = complex_operand(s, ats[0], "CMMPY")
    b = complex_operand(s, ats[1], "CMMPY") if a is not None else None
    if a is None or b is None:
        no_operation(m, "CMMPY")
        return
    (left, x), (right, y) = a, b
    if left is Shape.VECTOR and right is Shape.VECTOR:
        _complex_dot(s, m, x[0], y[0], freed=s.define_pair("CSTAR") in ats)
        return
    if right is Shape.VECTOR:
        y = [[e] for e in y[0]]  # a column
    k = min(len(x[0]), len(y))
    if len(x[0]) != len(y):
        error_line(m, "CMMPY", "DIMENSIONS")
    values = [
        [
            sum((xr[t] * y[t][j] for t in range(k)), start=0j)
            for j in range(len(y[0]))
        ]
        for xr in x
    ]
    if right is Shape.VECTOR:
        write_cstar(s, m, [[r[0] for r in values]], Shape.VECTOR, name="CMMPY")
    elif left is Shape.VECTOR:
        write_cstar(s, m, values, Shape.VECTOR, name="CMMPY")
    else:
        write_cstar(s, m, values, Shape.MATRIX, name="CMMPY")


def _complex_dot(
    s: Spirel1968,
    m: Machine,
    x: list[complex],
    y: list[complex],
    *,
    freed: bool,
) -> None:
    """Leave Σ x_i·conj(y_i) in CMPLX, U and R (LIB67 p.54), freeing
    CSTAR's two blocks first if FREED.
    """
    k = min(len(x), len(y))
    if len(x) != len(y):
        error_line(m, "CMMPY", "DIMENSIONS")
    z = sum((x[t] * y[t].conjugate() for t in range(k)), start=0j)
    if not freed:
        scalar_result(s, m, z, "CMMPY")
        return
    cstar = s.define_pair("CSTAR")
    _free(
        s,
        cstar,
        lambda m: _free(
            s, cstar + 1, lambda m: scalar_result(s, m, z, "CMMPY")
        ),
    )


def _complex_scaled(name: str) -> _StandIn:
    """CSMMP and CSMDV: each element of (B1), CSTAR if null, times or
    over the complex scalar whose real part's address is in U, into CSTAR
    (LIB67 p.71, p.70).  CSMDV by 0 is the error line, its argument the
    scalar's real part, and no operation (p.70).
    """

    def routine(s: Spirel1968, m: Machine) -> None:
        scalar_at = m.a[1] & SHORT_MASK
        y = read_pair(m, scalar_at)
        got = complex_operand(s, _operand_at(s, m, 1), name)
        if got is None:
            no_operation(m, name)
            return
        if name == "CSMDV" and y == 0:
            error_line(m, name, f"ARGUMENT {format_number(m.read(scalar_at))}")
            return_via_pf(m)
            return
        shape, values = got
        if name == "CSMDV":
            scaled = [[x / y for x in r] for r in values]
        else:
            scaled = [[x * y for x in r] for r in values]
        write_cstar(s, m, scaled, shape, name=name)

    return routine


csmmp = _complex_scaled("CSMMP")
csmdv = _complex_scaled("CSMDV")


def _real_operand(
    s: Spirel1968, at: int, name: str
) -> tuple[Shape, list[list[float]]] | None:
    """Return the shape and elements, floated, of the real non-scalar at
    AT, or None if it is missing or the run has stopped.
    """
    m = s.machine
    if not standard(s, m, name, at):
        return None
    words = read_array(s, at)
    if words is None:
        return None
    if len({len(r) for r in words}) > 1:
        fail(m, f"the matrix at {at:o} has rows of different lengths")
        return None
    shape = Shape.MATRIX if m.mem[at] & STAR else Shape.VECTOR
    return shape, [[float(number(w)) for w in r] for r in words]


def _then_free_accumulator(
    s: Spirel1968, *, used: bool
) -> Callable[[Machine], None]:
    """Return what frees U* after a result in CSTAR, if an operand was in
    U*: "an operand in U* is used up" (`matrices`; planner's call 10).
    LIB67 p.106 and p.52 say only that an operand which is not *10 is
    kept, and a result in CSTAR makes no new U* to free it (our choice).
    """
    if not used:
        return lambda m: None
    return lambda m: _free(s, s.accumulator, lambda m: None)


def mcmpl(s: Spirel1968, m: Machine) -> None:
    """MCMPL: the complex equivalent of the real non-scalar at (B1), U* if
    null, with zero imaginary parts, into CSTAR (LIB67 p.106).  An
    integer element is taken at its value.
    """
    at = accumulator_or(s, m, 1)
    got = _real_operand(s, at, "MCMPL")
    if got is None:
        no_operation(m, "MCMPL")
        return
    shape, values = got
    write_cstar(
        s,
        m,
        [[complex(x) for x in r] for r in values],
        shape,
        name="MCMPL",
        then=_then_free_accumulator(s, used=at == s.accumulator),
    )


def cmcon(s: Spirel1968, m: Machine) -> None:
    """CMCON: the complex non-scalar whose real part is the non-scalar at
    (B1) and imaginary part the one at (B2), a null B1 or B2 meaning U*,
    into CSTAR (LIB67 p.52).  Operands of differing dimensions are the
    error line and no operation (p.52).
    """
    ats = (accumulator_or(s, m, 1), accumulator_or(s, m, 2))
    a = _real_operand(s, ats[0], "CMCON")
    b = _real_operand(s, ats[1], "CMCON") if a is not None else None
    if a is None or b is None:
        no_operation(m, "CMCON")
        return
    (shape, x), (other, y) = a, b
    if shape is not other or [len(r) for r in x] != [len(r) for r in y]:
        error_line(m, "CMCON", "DIMENSIONS")
        return_via_pf(m)
        return
    values = [
        [complex(p, q) for p, q in zip(xr, yr, strict=True)]
        for xr, yr in zip(x, y, strict=True)
    ]
    write_cstar(
        s,
        m,
        values,
        shape,
        name="CMCON",
        then=_then_free_accumulator(s, used=s.accumulator in ats),
    )

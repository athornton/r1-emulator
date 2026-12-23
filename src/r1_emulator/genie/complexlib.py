"""The 1967 library's complex functions: Python stand-ins.

They are registered by name in `runtime67.STAND_INS_67`, as the real
routines are; none of this is the original code.  Each is a function of
LIB67's rules (LIB67 p.17): its arguments are on the B6-list, at
B6-N ... B6-1, and dropped; "each complex argument is actually two
arguments: the real part, then the imaginary part", so a complex scalar
is the addresses of its two parts and a complex vector or matrix the
``*`` codeword addresses of its two halves.  The result is in CMPLX (and
U and R, as the special routines leave it: `complexes.scalar_result`)
for a complex scalar, in CSTAR for a complex vector or matrix, and in U
and T7, or U* for a vector or matrix, for a real one.

- The maps (LIB67 p.3, p.7): RE and IM (p.136, p.94; GENIE code takes
  the part itself), CONJ (p.60), ITIMES (p.97), POLAR (p.131) and CARTN
  (p.31), and the matrix forms MRE (p.122), MIM (p.111), MCONJ (p.107),
  MITIMES (p.115), MPOLAR (p.120) and MCARTN (p.105).  POLAR's angle is
  in [0, 2π), and POLAR of 0 is r = θ = 0 (p.131, p.120).
- The elementary functions (LIB67 p.3-3.1 and each page; planner's call
  112): CSQR, CEXP, CLOG, CSIN, CCOS, CTAN, CCOT, CSNH, CCSH, CTNH,
  CASN, CATN, CASNH, CACSH and CATNH, by `cmath`, with the pages' limits
  and branches (`_RULES`).
- The linear algebra: CINV (p.48), CTRAN (p.77), CDET (p.43) and CSOLN
  (p.72), by `matrices.eliminate` in complex numbers.

A missing operand, a null codeword, is ``ERROR IN NAME OPERAND`` and no
operation, "a complex matrix routine prints an error message if a
non-scalar operand does not exist and then performs no operation"
(LIB67 p.6).  What the pages do not cover stops the run (planner's call
13): a vector where a routine takes a matrix, and a result no word
holds.  SPIREL monitoring with SL14 off is not done, as for the real
routines (`matrices`).

Choices where the manuals are silent (each is also noted where it is
made):

- The error line of an elementary function is ``ERROR IN NAME ARGUMENT
  x``, x the part of the argument that the page's limit or condition is
  on: the real part for CEXP, CSNH, CCSH, CTNH, CLOG and CATNH, and for
  CTAN's and CCOT's singularities, the imaginary part for CSIN, CCOS,
  CTAN, CCOT and CATN.
- "Near singularity" (CTAN p.75, CTNH p.76) is where the cosine or
  hyperbolic cosine of the argument is 0, as the real TAN tests (p.151;
  `runtime67`): never, for a floating argument, but tested anyway.
- CCOT at a pole, an argument whose sine is 0 (only 0 for a floating
  one), gives 0 and the error line, as COT does (p.65); its page names
  no such error.
"""

from __future__ import annotations

import cmath
import math
from typing import TYPE_CHECKING

from ..word import SHORT_MASK
from .complexes import (
    complex_operand,
    no_operation,
    scalar_result,
    write_cstar,
)
from .forms import standard
from .library import Shape
from .matrices import eliminate, write_new_accumulator
from .runtime import (
    STAR,
    create,
    error_line,
    fail,
    float_result,
    format_number,
    number,
    return_via_pf,
    rows,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from ..cpu import Machine
    from ..spirel import Spirel1968

    type _StandIn = Callable[[Spirel1968, Machine], None]
    type _Rows = list[list[complex]]

__all__ = [
    "INVERSE_BRANCHES",
    "RULES",
    "angle",
    "cartesian",
    "cdet",
    "cinv",
    "csoln",
    "ctran",
    "elementary",
    "map_matrix",
    "map_scalar",
    "part_matrix",
    "polar",
    "real_part",
]

_TWO_PI = 2 * math.pi
_LIMIT_170 = 170.0
_LIMIT_85 = 85.0
_RE, _IM = 0, 1  # which part an error line shows


def _pop(m: Machine, count: int) -> list[int]:
    """Return the addresses in the last COUNT words of the B6-list, and
    drop them (LIB67 p.17: "B6 decremented by N on exit").
    """
    b6 = m.b[6]
    m.b[6] = b6 - count
    return [m.mem[b6 - count + k] & SHORT_MASK for k in range(count)]


def _scalar(m: Machine) -> tuple[complex, tuple[int, int]]:
    """Pop a complex scalar argument: its value, and its parts' words."""
    re_at, im_at = _pop(m, 2)
    words = m.read(re_at), m.read(im_at)
    return complex(float(number(words[0])), float(number(words[1]))), words


def _pair(m: Machine, words: list[int], name: str) -> int | None:
    """Return the real half's codeword address of a complex vector or
    matrix argument, WORDS its two popped words, or None after stopping
    the run if they are not a pair's (GENIE pushes a pair's:
    `complexes`).
    """
    re_at, im_at = words
    if im_at != re_at + 1:
        fail(m, f"{name}: the halves of a complex argument are not a pair")
        return None
    return re_at


def _operand(
    s: Spirel1968, m: Machine, name: str, words: list[int] | None = None
) -> tuple[Shape, _Rows] | None:
    """Return the shape and elements of a complex vector or matrix
    argument, its two words WORDS or else popped, or None after the
    error line and no operation if it is missing, or after stopping the
    run (`complexes.complex_operand`).
    """
    at = _pair(m, words or _pop(m, 2), name)
    if at is None:
        return None
    got = complex_operand(s, at, name)
    if got is None:
        no_operation(m, name)
    return got


def _matrix(
    s: Spirel1968, m: Machine, name: str
) -> list[list[complex]] | None:
    """Pop a complex matrix argument, as `_operand`; a vector stops the
    run ("A is ... complex matrix", LIB67 p.48, p.77, p.43, p.72).
    """
    got = _operand(s, m, name)
    if got is None:
        return None
    shape, a = got
    if shape is Shape.VECTOR:
        fail(m, f"{name} of a vector (LIB67: A is a complex matrix)")
        return None
    return a


# ------------------------------------------------------------- the maps


def angle(z: complex) -> float:
    """Return z's angle θ, 0 <= θ < 2π, 0 for z = 0 (LIB67 p.131)."""
    theta = math.atan2(z.imag, z.real) % _TWO_PI
    return 0.0 if theta >= _TWO_PI else theta


def polar(z: complex) -> complex:
    """POLAR (LIB67 p.131): z as r+/θ, z = r·e^iθ, 0 <= θ < 2π; r = θ =
    0 for z = 0.
    """
    return complex(abs(z), angle(z))


def cartesian(z: complex) -> complex:
    """CARTN (LIB67 p.31): the polar r+/θ as x+/y, x + iy = r·e^iθ."""
    r, theta = z.real, z.imag
    return complex(r * math.cos(theta), r * math.sin(theta))


def map_scalar(name: str, f: Callable[[complex], complex]) -> _StandIn:
    """Return CONJ's, ITIMES's, POLAR's or CARTN's stand-in, NAME: F of
    the complex scalar argument, into CMPLX (LIB67 p.60, p.97, p.131,
    p.31).
    """

    def routine(s: Spirel1968, m: Machine) -> None:
        z, _ = _scalar(m)
        scalar_result(s, m, f(z), name)

    return routine


def map_matrix(name: str, f: Callable[[complex], complex]) -> _StandIn:
    """Return MCONJ's, MITIMES's, MPOLAR's or MCARTN's stand-in, NAME: F
    of each element of the complex vector or matrix argument, into CSTAR
    (LIB67 p.107, p.115, p.120, p.105).
    """

    def routine(s: Spirel1968, m: Machine) -> None:
        got = _operand(s, m, name)
        if got is None:
            return
        shape, values = got
        mapped = [[f(z) for z in row] for row in values]
        write_cstar(s, m, mapped, shape, name=name)

    return routine


def real_part(name: str, part: int) -> _StandIn:
    """Return RE's or IM's stand-in, NAME: the real or imaginary PART of
    the complex scalar argument, real, in U and T7 (LIB67 p.136, p.94,
    p.17).  GENIE code takes the part itself (`complex67`); "the routine
    may be used in assembly language coding" (p.136).
    """

    def routine(s: Spirel1968, m: Machine) -> None:
        del s
        _, words = _scalar(m)
        float_result(m, name, float(number(words[part])))

    return routine


def part_matrix(name: str, part: int) -> _StandIn:
    """Return MRE's or MIM's stand-in, NAME: the real or imaginary PART
    of the complex vector or matrix argument, the half's words as they
    are, into U* (LIB67 p.122, p.111: "may be used on any double word
    non-scalar argument to provide the first [second] part as a single
    word non-scalar").
    """

    def routine(s: Spirel1968, m: Machine) -> None:
        at = _pair(m, _pop(m, 2), name)
        if at is None:
            return
        half = at + part
        if not standard(s, m, name, half):
            return
        words = rows(s, half)
        if words is None:
            no_operation(m, name)
            return
        shape = Shape.MATRIX if m.mem[half] & STAR else Shape.VECTOR
        write_new_accumulator(s, m, words, shape=shape, then=lambda m: None)

    return routine


# ----------------------------------------------- elementary functions

# Each rule returns the result LIB67 gives for z, and the part (_RE or
# _IM) its error line shows, or None for no error line.
type _Rule = Callable[[complex], tuple[complex, int | None]]


def _clamp(x: float, limit: float) -> tuple[float, bool]:
    """Return X, or ±LIMIT if X is beyond it, and whether it was."""
    if abs(x) > limit:
        return math.copysign(limit, x), True
    return x, False


def _csqr(z: complex) -> tuple[complex, int | None]:
    # LIB67 p.73: "imaginary part >= 0", by CARTN, POLAR and SQR: the
    # root at half POLAR's angle, 0 <= θ < 2π.
    w = cmath.sqrt(z)
    return (-w if w.imag < 0 else w), None


def _cexp(z: complex) -> tuple[complex, int | None]:
    # LIB67 p.45: below -170.0 the result is 0, with no error line; above
    # 170.0 the result for 170.0 and the line, as EXP's (p.4).
    if z.real < -_LIMIT_170:
        return 0j, None
    re, bad = _clamp(z.real, _LIMIT_170)
    return cmath.exp(complex(re, z.imag)), _RE if bad else None


def _clog(z: complex) -> tuple[complex, int | None]:
    # LIB67 p.50: "imaginary part >= 0", by LOG and POLAR; log 0 is 0 and
    # the error line.
    if z == 0:
        return 0j, _RE
    return complex(math.log(abs(z)), angle(z)), None


def _imaginary_limited(f: Callable[[complex], complex], limit: float) -> _Rule:
    """CSIN and CCOS (170.0, LIB67 p.68, p.40): beyond the limit, the
    result for |IM(A)| at it, and the error line.
    """

    def rule(z: complex) -> tuple[complex, int | None]:
        im, bad = _clamp(z.imag, limit)
        return f(complex(z.real, im)), _IM if bad else None

    return rule


def _real_limited(f: Callable[[complex], complex], limit: float) -> _Rule:
    """CSNH and CCSH (170.0, LIB67 p.69, p.42): beyond the limit, the
    result for |RE(A)| at it, and the error line.
    """

    def rule(z: complex) -> tuple[complex, int | None]:
        re, bad = _clamp(z.real, limit)
        return f(complex(re, z.imag)), _RE if bad else None

    return rule


def _ctan(z: complex) -> tuple[complex, int | None]:
    # LIB67 p.75: |IM(A)| beyond 85.0 is taken at 85.0, with the line;
    # near a singularity, the tangent of the real part and the line (our
    # test of "near": a cosine of 0, as TAN's, p.151).
    im, bad = _clamp(z.imag, _LIMIT_85)
    w = complex(z.real, im)
    if cmath.cos(w) == 0:
        return complex(math.tan(z.real)), _RE
    return cmath.tan(w), _IM if bad else None


def _ccot(z: complex) -> tuple[complex, int | None]:
    # LIB67 p.41: |IM(A)| beyond 85.0 as CTAN's; at a pole, a sine of 0,
    # 0 and the error line, as COT's (p.65; our choice).
    im, bad = _clamp(z.imag, _LIMIT_85)
    w = complex(z.real, im)
    sine = cmath.sin(w)
    if sine == 0:
        return 0j, _RE
    return cmath.cos(w) / sine, _IM if bad else None


def _ctnh(z: complex) -> tuple[complex, int | None]:
    # LIB67 p.76: |RE(A)| beyond 85.0 is taken at 85.0, with the line;
    # near a singularity, "the tangent of real part of A" and the line,
    # as printed (our test of "near" as CTAN's).
    re, bad = _clamp(z.real, _LIMIT_85)
    w = complex(re, z.imag)
    if cmath.cosh(w) == 0:
        return complex(math.tan(z.real)), _RE
    return cmath.tanh(w), _RE if bad else None


def _catn(z: complex) -> tuple[complex, int | None]:
    # LIB67 p.35: "If A = 0+/1.0 [or 0-/1.0], CATN gives result = 0 and
    # prints error message."
    if z in (1j, -1j):
        return 0j, _IM
    return cmath.atan(z), None


def _catnh(z: complex) -> tuple[complex, int | None]:
    # LIB67 p.36: "If A = ±1.0, CATNH gives result = 0 and prints error
    # message."
    if z in (1, -1):
        return 0j, _RE
    return cmath.atanh(z), None


def _plain(f: Callable[[complex], complex]) -> _Rule:
    """Return the rule of a function whose page gives no error (LIB67
    p.32, p.33, p.29).
    """
    return lambda z: (f(z), None)


RULES: dict[str, _Rule] = {
    "CSQR": _csqr,
    "CEXP": _cexp,
    "CLOG": _clog,
    "CSIN": _imaginary_limited(cmath.sin, _LIMIT_170),
    "CCOS": _imaginary_limited(cmath.cos, _LIMIT_170),
    "CTAN": _ctan,
    "CCOT": _ccot,
    "CSNH": _real_limited(cmath.sinh, _LIMIT_170),
    "CCSH": _real_limited(cmath.cosh, _LIMIT_170),
    "CTNH": _ctnh,
    "CASN": _plain(cmath.asin),
    "CATN": _catn,
    "CASNH": _plain(cmath.asinh),
    "CACSH": _plain(cmath.acosh),
    "CATNH": _catnh,
}
"""The elementary complex functions by AP1 name, each giving LIB67's
result and error (LIB67 p.3-3.1, p.29-76; planner's call 112)."""

INVERSE_BRANCHES = frozenset({"CASN", "CATN", "CASNH", "CACSH", "CATNH"})
"""The inverse functions whose branch is ours (reconstruction
complex-inverse-branches)."""


def elementary(name: str) -> _StandIn:
    """Return the stand-in of the elementary complex function NAME, by
    its rule in `RULES`: the complex scalar argument on the B6-list, the
    result in CMPLX, and the error line where the page gives one.

    RECONSTRUCTION complex-inverse-branches: which values CASN, CATN,
    CASNH, CACSH and CATNH give. Evidence: LIB67 p.32, p.35, p.33, p.29
    and p.36 name each function and its one error, but no branch or
    range; p.4 gives ASIN's and ATAN's real ranges, |result| < π/2;
    p.50 and p.73 give CLOG's and CSQR's, an imaginary part >= 0, and
    the support lists (CASNH's CLOG and CSQR, p.33) suggest the original
    was built on them, which would put some results 2πi or π from the
    principal values. Ours: `cmath`'s principal values (planner's call
    112), which agree with ASIN, ATAN, ASINH, ACOSH and ATANH on their
    real domains.
    """
    rule = RULES[name]

    def routine(s: Spirel1968, m: Machine) -> None:
        z, words = _scalar(m)
        value, bad = rule(z)
        if bad is not None:
            error_line(m, name, f"ARGUMENT {format_number(words[bad])}")
        scalar_result(s, m, value, name)

    return routine


# ------------------------------------------------- linear algebra


def cinv(s: Spirel1968, m: Machine) -> None:
    """CINV(A): the inverse of the complex matrix A into CSTAR (LIB67
    p.48).  A matrix of n rows and m > n columns gives the inverse of
    its left square in the first n columns and, in column n+p, the
    solution of the p-th system of p.48, as INV's (p.96).  More rows
    than columns is the error line and no operation; a singular A is
    the error line and "no result", a null CSTAR (reconstruction
    singular-stops).
    """
    a = _matrix(s, m, "CINV")
    if a is None:
        return
    if len(a) > len(a[0]):
        error_line(m, "CINV", "DIMENSIONS")
        return_via_pf(m)
        return
    solved = eliminate(s, [list(row) for row in a])
    if solved is None:
        error_line(m, "CINV", "SINGULAR")
        cstar = s.define_pair("CSTAR")
        create(
            s,
            m,
            cstar,
            (0, None),
            lambda m: create(s, m, cstar + 1, (0, None), lambda m: None),
        )
        return
    write_cstar(s, m, solved[0], Shape.MATRIX, name="CINV")


def ctran(s: Spirel1968, m: Machine) -> None:
    """CTRAN(A): the transpose of the complex matrix A into CSTAR, B_i,j =
    A_j,i, not conjugated (LIB67 p.77).
    """
    a = _matrix(s, m, "CTRAN")
    if a is None:
        return
    transposed = [list(column) for column in zip(*a, strict=True)]
    write_cstar(s, m, transposed, Shape.MATRIX, name="CTRAN")


def cdet(s: Spirel1968, m: Machine) -> None:
    """CDET(A): the determinant of the square complex matrix A, into
    CMPLX (LIB67 p.43).  A matrix that is not square gives 0 and the
    error line; a singular one gives 0, its determinant.
    """
    a = _matrix(s, m, "CDET")
    if a is None:
        return
    determinant = 0j
    if len(a) != len(a[0]):
        error_line(m, "CDET", "DIMENSIONS")
    elif (solved := eliminate(s, [list(row) for row in a])) is not None:
        determinant = solved[1]
    scalar_result(s, m, determinant, "CDET")


def csoln(s: Spirel1968, m: Machine) -> None:
    """CSOLN(A, B): the solution of the n equations whose coefficients
    are the square complex matrix A and constants the complex vector B,
    a vector into CSTAR (LIB67 p.72).  B may be a matrix of n rows,
    "in assembly language coding", whose columns are systems: then the
    result is a matrix, the jth system's solution its jth column.

    A missing operand, dimensions that are not proper, or a singular A
    is the error line and no operation (p.72).
    """
    words = _pop(m, 4)
    a = _operand(s, m, "CSOLN", words[:2])
    b = _operand(s, m, "CSOLN", words[2:]) if a is not None else None
    if a is None or b is None:
        return
    (a_shape, x), (b_shape, y) = a, b
    n = len(x)
    if b_shape is Shape.VECTOR:
        y = [[v] for v in y[0]]  # a column
    if a_shape is not Shape.MATRIX or len(x[0]) != n or len(y) != n:
        error_line(m, "CSOLN", "DIMENSIONS")
        return_via_pf(m)
        return
    solved = eliminate(s, [xr + yr for xr, yr in zip(x, y, strict=True)])
    if solved is None:
        error_line(m, "CSOLN", "SINGULAR")
        return_via_pf(m)
        return
    columns = [row[n:] for row in solved[0]]
    if b_shape is Shape.VECTOR:
        write_cstar(
            s, m, [[r[0] for r in columns]], Shape.VECTOR, name="CSOLN"
        )
    else:
        write_cstar(s, m, columns, Shape.MATRIX, name="CSOLN")

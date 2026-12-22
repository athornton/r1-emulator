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

from ..word import SHORT_MASK, mant_to_int
from .reconstruction import used
from .runtime import (
    error_line,
    fail,
    float_result,
    format_number,
    number,
    result_word,
    return_via_pf,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from ..cpu import Machine
    from ..spirel import Spirel1968

__all__ = [
    "cadd",
    "ccexp",
    "cdiv",
    "cfexp",
    "cmpy",
    "csub",
    "cxexp",
    "mod",
    "read_pair",
    "scalar_result",
    "write_pair",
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

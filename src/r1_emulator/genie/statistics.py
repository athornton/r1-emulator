"""Python stand-ins for the 1967 library's statistics routines.

MEAN, STNDV, MAX, MIN, CHISQ, QCONF, MODUL and RANDM (LIB67 p.109,
p.150, p.104, p.112, p.47, p.134, p.118, p.135).  LIB67 gives each one's
arguments, result and errors; no listing survives.  They are registered
by name in `runtime67.STAND_INS_67`.  None of this is the original code.

Conventions (LIB67 p.17-19; `matrices`):

- A routine of one vector, MEAN, STNDV, MAX and MIN, takes the ``*``
  codeword address in T7, as LENGT does.  CHISQ and QCONF take A's and
  B's codeword addresses on the B6-list, as SOLN does, and MODUL the
  addresses of A and B; each drops them.  RANDM takes its argument's
  value in T7, as a function of one scalar does.  The result is in U and
  T7, and the routine returns through PF.
- An integer vector is floated first, as INV floats an integer matrix
  (1967 p.97; planner's call 89).
- The error lines are `matrices.error_line`'s: ``OPERAND`` for a vector
  that does not exist, ``DIMENSIONS`` for unequal or too short ones.
  What LIB67 does not cover, such as a theoretical value of 0 in CHISQ
  or QCONF, a matrix where a vector is wanted, or a result too large,
  stops the run (planner's call 13).
"""

from __future__ import annotations

import math
import weakref
from typing import TYPE_CHECKING

from ..cpu import Halt
from ..word import SHORT_MASK, int_to_word, mant_to_int
from .forms import standard
from .matrices import error_line
from .runtime import (
    STAR,
    fail,
    number,
    result,
    result_word,
    return_via_pf,
    rows,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from ..cpu import Machine
    from ..spirel import GenieSpirel

__all__ = ["chisq", "max_", "mean", "min_", "modul", "qconf", "randm", "stndv"]

type _StandIn = Callable[[GenieSpirel, Machine], None]


def _stopped(m: Machine) -> bool:
    """Say whether a stand-in has stopped the run (`runtime.fail`)."""
    return m.halt is Halt.HANG


def _vector(
    s: GenieSpirel, m: Machine, name: str, at: int
) -> list[float] | None:
    """Return the vector whose codeword is at AT, floated, or None if it
    does not exist.  A matrix stops the run, and None is returned.
    """
    if not standard(s, m, name, at):
        return None
    words = rows(s, at)
    if words is None or not words[0]:
        return None
    if m.mem[at] & STAR:
        fail(m, f"{name} of a matrix (LIB67: A is a vector)")
        return None
    return [float(number(w)) for w in words[0]]


def _float_result(m: Machine, name: str, x: float) -> None:
    """Leave the float X in U and T7 and return, or stop the run if no
    word holds it.
    """
    word = result_word(m, name, float(x))
    if word is not None:
        result(m, word)


def _one(s: GenieSpirel, m: Machine, name: str) -> list[float] | None:
    """Return the vector whose codeword address is in T7; None after the
    error line if it does not exist, or if the run has stopped.
    """
    values = _vector(s, m, name, m.a[7] & SHORT_MASK)
    if values is None and not _stopped(m):
        error_line(m, name, "OPERAND")
    return values


# ----------------------------------------------------------- MEAN, STNDV


def mean(s: GenieSpirel, m: Machine) -> None:
    """MEAN(A): the mean of a standard vector (LIB67 p.109).

    "If A does not exist, MEAN gives result = 0 and prints an error
    message."
    """
    values = _one(s, m, "MEAN")
    if values is None:
        if not _stopped(m):
            _float_result(m, "MEAN", 0.0)
        return
    _float_result(m, "MEAN", sum(values) / len(values))


def stndv(s: GenieSpirel, m: Machine) -> None:
    """STNDV(A): the standard deviation of a vector (LIB67 p.150).

    "If A does not exist, STNDV prints an error message and performs no
    operation": U and T7 are left as they were, as DET leaves them
    (`matrices.det`).

    RECONSTRUCTION stndv-divisor: which standard deviation STNDV gives.
    Evidence: LIB67 p.150 (read at 3x) says only "computes the standard
    deviation of any vector of floating point numbers", with no formula,
    and names SQR as its support; MEAN (p.109) divides by n. Ours: the
    population form, the square root of the sum of squared deviations
    from the mean divided by n (planner's call 81).
    """
    values = _one(s, m, "STNDV")
    if values is None:
        if not _stopped(m):
            return_via_pf(m)
        return
    n = len(values)
    centre = sum(values) / n
    _float_result(
        m, "STNDV", math.sqrt(sum((x - centre) ** 2 for x in values) / n)
    )


# -------------------------------------------------------------- MAX, MIN


def _extreme(name: str, *, largest: bool) -> _StandIn:
    """MAX(A) and MIN(A): the index of the element with the largest or
    smallest value, an integer (LIB67 p.104, p.112).

    The values compare signed, and a tie gives the first index, counted
    from the standard vector's initial index 1 (planner's call 80).  "If
    A does not exist, MAX prints an error message and gives result = 0."
    """

    def routine(s: GenieSpirel, m: Machine) -> None:
        values = _one(s, m, name)
        if values is None:
            if not _stopped(m):
                result(m, int_to_word(0))
            return
        best = max(values) if largest else min(values)
        result(m, int_to_word(values.index(best) + 1))

    return routine


max_ = _extreme("MAX", largest=True)
min_ = _extreme("MIN", largest=False)


# --------------------------------------------------------- CHISQ, QCONF


def _pair(
    s: GenieSpirel, m: Machine, name: str
) -> tuple[list[float], list[float]] | str | None:
    """Return CHISQ's or QCONF's vectors A and B, from the B6-list, which
    is dropped; or the error line's word if either does not exist or
    they differ in length; or None if the run has stopped.
    """
    b6 = m.b[6]
    m.b[6] = b6 - 2
    a = _vector(s, m, name, m.mem[b6 - 2] & SHORT_MASK or s.accumulator)
    b = _vector(s, m, name, m.mem[b6 - 1] & SHORT_MASK or s.accumulator)
    if _stopped(m):
        return None
    if a is None or b is None:
        return "OPERAND"
    if len(a) != len(b):
        return "DIMENSIONS"
    return a, b


def _chi_squared(
    m: Machine, name: str, a: list[float], b: list[float]
) -> float | None:
    """Return the sum of (B_i - A_i)^2 / A_i (LIB67 p.47), or None after
    stopping the run if a theoretical value A_i is 0, which LIB67 does
    not cover.
    """
    if 0.0 in a:
        fail(m, f"{name}: a theoretical value of 0")
        return None
    return sum((y - x) ** 2 / x for x, y in zip(a, b, strict=True))


def chisq(s: GenieSpirel, m: Machine) -> None:
    """CHISQ(A,B): chi-squared, the measure of fit of the observed
    distribution B to the theoretical A (LIB67 p.47).

    "If A and B are not equal in length or if either does not exist,
    CHISQ prints an error message and gives result = 0."
    """
    pair = _pair(s, m, "CHISQ")
    if pair is None:
        return
    if isinstance(pair, str):
        error_line(m, "CHISQ", pair)
        _float_result(m, "CHISQ", 0.0)
        return
    x2 = _chi_squared(m, "CHISQ", *pair)
    if x2 is not None:
        _float_result(m, "CHISQ", x2)


def _q(x2: float, nu: int) -> float:
    """Return Q(chi^2 | nu), the probability that chi-squared of NU
    degrees of freedom exceeds X2 (Abramowitz and Stegun 26.4.4-5).
    """
    x = x2 / 2.0
    if nu % 2 == 0:  # 26.4.5: e^-x times the first nu/2 terms of e^x
        term, total = 1.0, 1.0
        for k in range(1, nu // 2):
            term *= x / k
            total += term
        return math.exp(-x) * total
    # 26.4.4: erfc(sqrt x) plus terms in x^(k-1/2) / Gamma(k+1/2)
    total, term = math.erfc(math.sqrt(x)), 0.0
    for k in range(1, (nu + 1) // 2):
        term = (
            math.sqrt(x) / math.gamma(1.5) if k == 1 else term * x / (k - 0.5)
        )
        total += math.exp(-x) * term
    return total


def qconf(s: GenieSpirel, m: Machine) -> None:
    """QCONF(A,B): the chi-squared confidence level of B against A
    (LIB67 p.134), with nu = the vector length - 1 degrees of freedom.

    "If A and B are not equal in length or if either does not exist,
    QCONF prints an error message and gives result = 1.0.  If vector
    length < 2, QCONF prints an error message and gives result = 0." The
    first is tested first; both lines are ``DIMENSIONS`` but a missing
    vector's, ``OPERAND`` (our choice).

    RECONSTRUCTION qconf-normalised: what QCONF's integral is scaled by.
    Evidence: LIB67 p.134 prints Q(chi^2|nu) as the integral from chi^2
    to infinity of e^(-t/2) t^(nu/2-1) dt, without the normalising
    constant 1/(2^(nu/2) Gamma(nu/2)), yet calls it a "confidence
    level", whose error value 1.0 is the top of its range; its support
    is CHISQ, EXP and SQR. Ours: the normalised Q(chi^2|nu) of
    Abramowitz and Stegun 26.4.2, in [0, 1], computed by the closed
    forms 26.4.4-5 (erfc, EXP and SQR) (planner's call 82).
    """
    pair = _pair(s, m, "QCONF")
    if pair is None:
        return
    if isinstance(pair, str):
        error_line(m, "QCONF", pair)
        _float_result(m, "QCONF", 1.0)
        return
    a, b = pair
    if len(a) < 2:
        error_line(m, "QCONF", "DIMENSIONS")
        _float_result(m, "QCONF", 0.0)
        return
    x2 = _chi_squared(m, "QCONF", a, b)
    if x2 is not None:
        _float_result(m, "QCONF", _q(x2, len(a) - 1))


# ----------------------------------------------------------------- MODUL


def _integer_at(m: Machine, name: str, at: int) -> int | None:
    """Return the integer at the address in the B6-list word AT (0, the
    Z register, reads 0: planner's call 92), or None after stopping the
    run if it is floating.
    """
    word = m.read(m.mem[at] & SHORT_MASK)
    if word >> 48 != 0:
        fail(m, f"{name}: {number(word)} is not an integer (LIB67 p.118)")
        return None
    return mant_to_int(word)


def modul(s: GenieSpirel, m: Machine) -> None:
    """MODUL(A,B): A modulo B, integers (LIB67 p.118).  The addresses of
    A and B are on the B6-list, and are dropped.  "Errors: none": B = 0
    stops the run (planner's call 13).

    RECONSTRUCTION modul-sign: the sign of MODUL's remainder. Evidence:
    LIB67 p.118 says only "computes A modulo B" of two integers and
    lists no errors; the R1's divide leaves its remainder with the
    dividend's sign (`cpu.Machine._divide`). Ours: the remainder of A
    divided by B truncated toward zero, so it takes A's sign:
    MODUL(-17,5) = -2 (planner's call 84).
    """
    del s
    b6 = m.b[6]
    m.b[6] = b6 - 2
    a = _integer_at(m, "MODUL", b6 - 2)
    b = _integer_at(m, "MODUL", b6 - 1)
    if a is None or b is None:
        return
    if b == 0:
        fail(m, "MODUL: division by zero")
        return
    r = abs(a) % abs(b)
    result(m, int_to_word(-r if a < 0 else r))


# ----------------------------------------------------------------- RANDM

_MULTIPLIER = 5**17
_MODULUS = 1 << 47
_SEED = 1
_STATE: weakref.WeakKeyDictionary[GenieSpirel, int] = (
    weakref.WeakKeyDictionary()
)


def randm(s: GenieSpirel, m: Machine) -> None:
    """RANDM(A): the first or the next of a sequence of pseudo-random
    floating point numbers evenly distributed between 0.0 and 1.0 (LIB67
    p.135).  "A ≠ 0 causes generation of the first random number, i.e.,
    restarts the generation procedure"; "A = Z causes generation of the
    next random number (starts the generation procedure on first
    execution)".

    RECONSTRUCTION randm-generator: RANDM's generator. Evidence: LIB67
    p.135 gives only the interface above, an even distribution between
    0.0 and 1.0, and no method; the generator is lost. Ours: the
    multiplicative congruential x <- x * 5^17 mod 2^47, seed 1, the
    value x / 2^47, in [0, 1); any nonzero argument restarts from the
    seed, whatever its value; the numbers are not 1967's (planner's call
    83).
    """
    x = _SEED if number(m.a[7]) != 0 else _STATE.get(s, _SEED)
    x = x * _MULTIPLIER % _MODULUS
    _STATE[s] = x
    _float_result(m, "RANDM", x / _MODULUS)

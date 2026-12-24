"""The 1967 library's Fourier transforms: Python stand-ins.

FFT (LIB67 p.85), FFTC (p.86-87), RTRAN (p.138), FTRAN (p.91) and ITRAN
(p.98), per planner's call 91.  They are registered by name in
`runtime67.STAND_INS_67`; none of this is the original code.  Each takes
its arguments from the B6-list and drops them (LIB67 p.17): a complex
vector is two words, the ``*`` codeword addresses of its two halves, and
a scalar or a real vector one.

- **FFT(A,B,C)** does what its page gives, in place:
  A'ⱼ = (1/B) Σₖ₌₀ᴺ⁻¹ Aₖ e^(∓i2πjk/N), element 1 being k = 0, the sign
  negative when C is TRUE.  It is done by a mixed-radix fast transform
  (`fft`), as the page's running times say: the smallest prime factor
  first.
- **RTRAN(A,B,C)** is the split step of a real transform (`rtran`;
  reconstruction rtran-formula).
- **FFTC(A,B,C,D,E)** does a transform or an inverse of a real or a
  complex vector as p.86-87 direct: D TRUE for a transform (a negative
  exponent), E TRUE for a conjugate symmetric vector, and C a scale by
  which the result is multiplied (p.87: "usually 1.0; for an inverse
  1.0/length N"; planner's call 91), which FFT takes as B = 1/C.  Its
  real cases pack, FFT and RTRAN as p.86-87 say.
- **FTRAN** and **ITRAN** are the trapezoidal Fourier integrals of p.91
  and p.98 (reconstruction ftran-rules).

Choices where the manuals are silent (each is also noted where it is
made):

- A null A is ``ERROR IN NAME OPERAND`` and no operation, as for the
  other routines (LIB67 p.6); FFTC's forbidden combinations (p.87) are
  ``ERROR IN FFTC PARAMETERS``, and FTRAN's and ITRAN's limits (p.91,
  p.98) ``ERROR IN NAME LIMITS``, each with no operation.
- A matrix where a vector is wanted, a zero scale, RTRAN of a vector of
  one element, and FTRAN or ITRAN of fewer than two samples, or with a
  step that is not positive between two different limits, stop the run
  (planner's call 13).
- A complex symmetric input to FFTC with D TRUE is an error, as the
  forbidden combinations are: p.87 says "parameter D must be false".
- The last frequency or time, "up to and including" D (call 91), is
  E + jF for the largest j with E + jF ≤ D(1 + 10⁻⁹): a step that
  divides the range is not lost to rounding.
- The transforms' exact values: e^(i2πk/N) is exact where 4k/N is a
  whole number, so a transform of exact data has exact zeros there.
"""

from __future__ import annotations

import cmath
import math
from typing import TYPE_CHECKING

from ..cpu import Halt
from ..word import SHORT_MASK
from .complexes import complex_operand, write_cstar, write_pair_of
from .forms import standard
from .library import Shape
from .matrices import write_new_accumulator
from .reconstruction import used
from .runtime import (
    DITTO_BITS,
    NAME_BITS,
    STAR,
    create,
    error_line,
    fail,
    fill,
    number,
    result_word,
    return_via_pf,
    rows,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from ..cpu import Machine
    from ..spirel import Spirel1968

__all__ = [
    "dft_root",
    "fft",
    "fft_routine",
    "fftc",
    "ftran",
    "itran",
    "rtran",
    "rtran_routine",
]

_DITTO = DITTO_BITS & NAME_BITS
_TRUE_BIT = 1  # TRUE is ...7777, FALSE ...7776 (1964 p.20; 1967 p.98)
_PAIR = 2  # a complex vector's words on the B6-list (LIB67 p.17)
_SLACK = 1e-9  # the last frequency or time: "up to and including" D


def dft_root(n: int, k: int, *, negative: bool) -> complex:
    """Return e^(±i2πk/N), negative if NEGATIVE, exact at the quarter
    turns.
    """
    k %= n
    if 4 * k % n == 0:
        return (1, -1j if negative else 1j, -1, 1j if negative else -1j)[
            4 * k // n
        ]
    sign = -1 if negative else 1
    return cmath.exp(sign * 2j * math.pi * k / n)


def _smallest_factor(n: int) -> int:
    for p in range(2, math.isqrt(n) + 1):
        if n % p == 0:
            return p
    return n


def fft(z: Sequence[complex], *, negative: bool) -> list[complex]:
    """Return Σₖ zₖ e^(∓i2πjk/N) for j = 0 ... N-1, unscaled, by the
    mixed-radix fast transform: N = p·q, p the smallest prime factor, as
    p transforms of length q joined by twiddles (LIB67 p.85: "on the
    order of N(Σnᵢ)"; a prime N is done directly, "on the order of N²").
    """
    n = len(z)
    p = _smallest_factor(n) if n > 1 else 1
    if p == n:
        return [
            sum(
                (
                    z[k] * dft_root(n, j * k, negative=negative)
                    for k in range(n)
                ),
                0j,
            )
            for j in range(n)
        ]
    q = n // p
    parts = [fft(z[r::p], negative=negative) for r in range(p)]
    out = [0j] * n
    for j in range(n):
        out[j] = sum(
            (
                parts[r][j % q] * dft_root(n, r * j, negative=negative)
                for r in range(p)
            ),
            0j,
        )
    return out


def rtran(
    z: Sequence[complex], *, negative: bool, transform: bool
) -> list[complex]:
    """RTRAN's step on the complex vector Z of M+1 elements (LIB67 p.138),
    which FFTC uses between the packing and FFT (p.86-87).

    RECONSTRUCTION rtran-formula: what RTRAN computes. Evidence: LIB67
    p.138 gives its arguments (the complex vector in place, B TRUE for a
    negative exponent, C TRUE for a transform) and its role, with FFT,
    for a real input of even length or a conjugate symmetric input with a
    real output; p.86-87 have FFTC pack N real values as N/2 complex
    ones plus a zero "to provide necessary working space for RTRAN", do
    FFT on N/2 and RTRAN on N/2+1, or the reverse, and scale an inverse
    by "the length of the one which is real"; no formula. Ours: the
    standard split step of a real FFT, with M = N/2 and w = e^(∓i2π/N)
    (- when B is TRUE).  The transform takes Zₖ, k < M, the half-length
    transform of the packed values (Z_M is read as Z₀, the zero word
    being work space), to the half spectrum
    Xₖ = ½(Zₖ + conj Z₍M-k₎) - ½i(Zₖ - conj Z₍M-k₎)wᵏ, k = 0 ... M.
    The inverse takes a half spectrum Xₖ, k = 0 ... M, to
    Z'ₖ = (Xₖ + conj X₍M-k₎) + i(Xₖ - conj X₍M-k₎)wᵏ, k < M, and
    clears the last element, so that FFT on M with the same sign gives
    the real values packed, unscaled as the full inverse would be: the
    scale is FFT's, 1/N for the real length N (p.87).  The inverse with
    one sign undoes the transform with the other, times 2.
    """
    m = len(z) - 1
    n = 2 * m
    if transform:
        out = []
        for k in range(m + 1):
            a, b = z[k % m], z[(m - k) % m].conjugate()
            w = dft_root(n, k, negative=negative)
            out.append(0.5 * (a + b) - 0.5j * (a - b) * w)
        return out
    out = []
    for k in range(m):
        a, b = z[k], z[m - k].conjugate()
        w = dft_root(n, k, negative=negative)
        out.append((a + b) + 1j * (a - b) * w)
    return [*out, 0j]


# ------------------------------------------------------------ arguments


def _words(m: Machine, count: int) -> list[int]:
    """Return the last COUNT words of the B6-list, and drop them (LIB67
    p.17: "B6 decremented by N on exit").
    """
    b6 = m.b[6]
    m.b[6] = b6 - count
    return [m.mem[b6 - count + k] for k in range(count)]


def _value(m: Machine, word: int) -> float:
    """Return the scalar a B6-list WORD addresses, floated."""
    return float(number(m.read(word & SHORT_MASK)))


def _true(m: Machine, word: int) -> bool:
    """Say whether the Boolean a B6-list WORD addresses is TRUE."""
    return bool(m.read(word & SHORT_MASK) & _TRUE_BIT)


def _stopped(m: Machine) -> bool:
    """Say whether a stand-in has stopped the run (`runtime.fail`)."""
    return m.halt is Halt.HANG


def _no_operation(m: Machine) -> None:
    """Return through PF after an error line, unless the run stopped."""
    if not _stopped(m):
        return_via_pf(m)


def _vector(
    s: Spirel1968, m: Machine, name: str, word: int
) -> list[float] | None:
    """Return the real vector whose codeword a B6-list WORD addresses,
    floated (planner's call 89), or None: after the error line if it does
    not exist, or after stopping the run (a matrix, or a form that is not
    standard).
    """
    at = word & SHORT_MASK
    if not standard(s, m, name, at):
        return None
    if m.mem[at] & STAR:
        fail(m, f"{name} of a matrix (LIB67: a vector)")
        return None
    words = rows(s, at)
    if not words or not words[0]:
        error_line(m, name, "OPERAND")
        return None
    return [float(number(w)) for w in words[0]]


def _complex_vector(
    s: Spirel1968, m: Machine, name: str, words: Sequence[int]
) -> list[complex] | None:
    """Return the complex vector of a pair's two B6-list WORDS, or None:
    after the error line if it does not exist, or after stopping the run
    (a matrix, a form that is not standard, halves that differ).
    """
    re_at, im_at = (w & SHORT_MASK for w in words)
    if im_at != re_at + 1:
        fail(m, f"{name}: the halves of a complex argument are not a pair")
        return None
    got = complex_operand(s, re_at, name)
    if got is None:
        if not _stopped(m):
            error_line(m, name, "OPERAND")
        return None
    shape, values = got
    if shape is Shape.MATRIX:
        fail(m, f"{name} of a matrix (LIB67: a vector)")
        return None
    return values[0]


def _scaled_words(
    m: Machine, name: str, values: Sequence[complex]
) -> tuple[list[int], list[int]] | None:
    """Return VALUES' real and imaginary words, or None after stopping
    the run if one is out of range (`runtime.result_word`).
    """
    re, im = [], []
    for z in values:
        a = result_word(m, name, z.real)
        b = None if a is None else result_word(m, name, z.imag)
        if a is None or b is None:
            return None
        re.append(a)
        im.append(b)
    return re, im


# ------------------------------------------------------------------ FFT


def fft_routine(s: Spirel1968, m: Machine) -> None:
    """FFT(A,B,C) (LIB67 p.85): A'ⱼ = (1/B) Σ Aₖ e^(∓i2πjk/N), in place,
    the sign negative when C is TRUE.  A null A is the error line and no
    operation; a zero B stops the run.
    """
    a_re, a_im, b, c = _words(m, 4)
    values = _complex_vector(s, m, "FFT", (a_re, a_im))
    if values is None:
        _no_operation(m)
        return
    scale = _value(m, b)
    if scale == 0:
        fail(m, "FFT: the scale B is 0")
        return
    out = [x / scale for x in fft(values, negative=_true(m, c))]
    words = _scaled_words(m, "FFT", out)
    if words is None:
        return
    at = a_re & SHORT_MASK
    fill(s, at, [words[0]])
    fill(s, at + 1, [words[1]])
    return_via_pf(m)


def rtran_routine(s: Spirel1968, m: Machine) -> None:
    """RTRAN(A,B,C) (LIB67 p.138): `rtran` on the complex vector A, in
    place, B TRUE for a negative exponent, C TRUE for a transform.  "If A
    doesn't exist, an error message is printed"; a vector of one element
    has no half-length transform, and stops the run.
    """
    a_re, a_im, b, c = _words(m, 4)
    values = _complex_vector(s, m, "RTRAN", (a_re, a_im))
    if values is None:
        _no_operation(m)
        return
    if len(values) < 2:
        fail(
            m, "RTRAN: A has one element; RTRAN takes N/2+1 >= 2 (LIB67 p.138)"
        )
        return
    used(s, "rtran-formula")
    out = rtran(values, negative=_true(m, b), transform=_true(m, c))
    words = _scaled_words(m, "RTRAN", out)
    if words is None:
        return
    at = a_re & SHORT_MASK
    fill(s, at, [words[0]])
    fill(s, at + 1, [words[1]])
    return_via_pf(m)


# ----------------------------------------------------------------- FFTC


def _imaginary_half(previous: int, word: int) -> bool:
    """Say whether the B6-list WORD is the imaginary half of a complex
    pair whose real half's word is PREVIOUS (reconstruction
    fftc-arguments): named ditto, or, unnamed, addressing the word after
    PREVIOUS's, as the two words of a pair ←Qn do.
    """
    if word & NAME_BITS == _DITTO:
        return True
    return (
        word & NAME_BITS == 0
        and previous & NAME_BITS == 0
        and word & SHORT_MASK == (previous & SHORT_MASK) + 1
    )


def _fftc_arguments(
    m: Machine,
) -> tuple[list[int], list[int], int, int, int]:
    """Read FFTC's arguments from the B6-list, and drop them: A's and B's
    words, one for a real vector and two for a complex one, then C's, D's
    and E's.

    RECONSTRUCTION fftc-arguments: how FFTC tells a real A or B from a
    complex one. Evidence: LIB67 p.86-87 take A and B "real" or
    "complex", in any combination, and p.17 makes a complex argument two
    words on the B6-list, with no count of the words; 1967 p.80 names
    the second word of a complex external ditto. Ours: reading back from
    C's word, a word is the imaginary half of a complex vector when it is
    named ditto (an external's ditto reference word, or a parameter
    passed one), or when it and the word before it are unnamed and
    address adjacent words (a computed complex vector's pair ←Qn).
    """
    b6 = m.b[6]
    c, d, e = (m.mem[b6 - k] for k in (3, 2, 1))
    at = b6 - 4
    out: list[list[int]] = []
    for _ in range(2):
        word = m.mem[at]
        if _imaginary_half(m.mem[at - 1], word):
            out.append([m.mem[at - 1], word])
            at -= 2
        else:
            out.append([word])
            at -= 1
    m.b[6] = at + 1
    b_words, a_words = out
    return a_words, b_words, c, d, e


def fftc(s: Spirel1968, m: Machine) -> None:
    """FFTC(A,B,C,D,E) (LIB67 p.86-87; planner's call 91): A the input
    vector, B the output vector, C the scale, D TRUE for a transform, E
    TRUE for a conjugate symmetric vector.  The result, multiplied by C,
    is made anew in B.

    - A real, B complex: if E is FALSE or A's length N is odd, A is made
      complex with zero imaginary parts and transformed, B N long; if E
      is TRUE and N even, A is packed as N/2 complex values, "the real
      part is the odd elements of A and the imaginary part is the even
      elements" (counted from 1), FFT is done on N/2 and RTRAN on
      N/2+1, B N/2+1 long.
    - A complex, B complex, E FALSE: the transform or inverse, B N long.
    - A complex, B real, E TRUE, D FALSE: A is the half N = M+1 of a
      conjugate symmetric vector; RTRAN, FFT on M, and the values
      unpacked, B 2(N-1) long.
    - A real and B real; A and B complex with E TRUE; A complex and B
      real with E FALSE (p.87), or with D TRUE ("D must be false"): the
      error line ``ERROR IN FFTC PARAMETERS`` and no operation.
    """
    used(s, "fftc-arguments")
    a_words, b_words, c, d, e = _fftc_arguments(m)
    forward, symmetric = _true(m, d), _true(m, e)
    a_complex, b_complex = len(a_words) == _PAIR, len(b_words) == _PAIR
    if (not b_complex and (not a_complex or not symmetric or forward)) or (
        a_complex and b_complex and symmetric
    ):
        error_line(m, "FFTC", "PARAMETERS")
        return_via_pf(m)
        return
    values = _fftc_input(s, m, a_words)
    if values is None:
        _no_operation(m)
        return
    scale = _value(m, c)
    if scale == 0:
        fail(m, "FFTC: the scale C is 0")
        return
    out = _fftc_values(
        s,
        m,
        values,
        a_complex=a_complex,
        b_complex=b_complex,
        forward=forward,
        symmetric=symmetric,
    )
    if out is None:
        return
    _fftc_output(s, m, b_words, [scale * x for x in out])


def _fftc_input(
    s: Spirel1968, m: Machine, words: Sequence[int]
) -> list[complex] | None:
    """Return FFTC's A, of its B6-list WORDS, as complex values; None as
    `_vector` or `_complex_vector`.
    """
    if len(words) == _PAIR:
        return _complex_vector(s, m, "FFTC", words)
    real = _vector(s, m, "FFTC", words[0])
    return None if real is None else [complex(x) for x in real]


def _fftc_output(
    s: Spirel1968, m: Machine, words: Sequence[int], scaled: list[complex]
) -> None:
    """Make FFTC's B, of its B6-list WORDS, anew: SCALED, complex for two
    words, else their real parts.
    """
    b_at = words[0] & SHORT_MASK
    if len(words) == _PAIR:
        write_pair_of(
            s,
            m,
            b_at,
            [scaled],
            Shape.VECTOR,
            then=lambda m: None,
            name="FFTC",
        )
        return
    reals = []
    for z in scaled:
        word = result_word(m, "FFTC", z.real)
        if word is None:
            return
        reals.append(word)

    def made(m: Machine) -> None:
        fill(s, b_at, [reals])

    create(s, m, b_at, (len(reals), None), made)


def _fftc_values(
    s: Spirel1968,
    m: Machine,
    values: list[complex],
    *,
    a_complex: bool,
    b_complex: bool,
    forward: bool,
    symmetric: bool,
) -> list[complex] | None:
    """Return FFTC's unscaled output for VALUES (see `fftc`): complex
    values for a complex B, real ones (as complex) for a real B.
    """
    n = len(values)
    if b_complex and (a_complex or not symmetric or n % 2):
        return fft(values, negative=forward)
    if b_complex:  # a real A of even length, a symmetric B
        used(s, "rtran-formula")
        half = n // 2
        packed = [
            complex(values[2 * k].real, values[2 * k + 1].real)
            for k in range(half)
        ]
        z = fft(packed, negative=forward)
        return rtran([*z, 0j], negative=forward, transform=True)
    if n < 2:
        fail(m, "FFTC: a symmetric A has one element (LIB67 p.87: N/2+1)")
        return None
    used(s, "rtran-formula")
    half = n - 1
    z = rtran(values, negative=forward, transform=False)[:half]
    y = fft(z, negative=forward)
    return [complex(part) for v in y for part in (v.real, v.imag)]


# -------------------------------------------------------- FTRAN, ITRAN


def _grid(low: float, high: float, step: float) -> list[float]:
    """Return low, low + step, ... up to and including HIGH (planner's
    call 91), allowing for rounding (`_SLACK`); [LOW] if they are equal.
    """
    if high == low:
        return [low]
    count = math.floor((high - low) / step * (1 + _SLACK)) + 1
    return [low + j * step for j in range(count)]


def _weights(n: int) -> list[float]:
    """Return the trapezoidal rule's weights for N samples."""
    return [0.5 if k in (0, n - 1) else 1.0 for k in range(n)]


def _limits(
    m: Machine, name: str, words: Sequence[int], count: int
) -> tuple[float, float, float, float, float] | None:
    """Return the five scalars B ... F, or None after the error line if
    B - C <= 0 or D - E < 0 (LIB67 p.91, p.98: "performs no operation"),
    or after stopping the run for COUNT < 2 samples or a step F that is
    not positive between two different limits (planner's call 13).
    """
    b, c, d, e, f = (_value(m, w) for w in words)
    if b - c <= 0 or d - e < 0:
        error_line(m, name, "LIMITS")
        return_via_pf(m)
        return None
    if count < 2:
        fail(m, f"{name}: A has {count} element; the rule needs two")
        return None
    if f <= 0 and d != e:
        fail(m, f"{name}: the increment F is {f}, not positive")
        return None
    return b, c, d, e, f


def ftran(s: Spirel1968, m: Machine) -> None:
    """FTRAN(A,B,C,D,E,F) (LIB67 p.91): the complex spectrum of the real
    time series A on [C, B], at the frequencies E, E+F, ... up to D, into
    CSTAR.

    RECONSTRUCTION ftran-rules: how FTRAN and ITRAN sample and integrate.
    Evidence: LIB67 p.91 and p.98 give the arguments (the series or
    spectrum, its upper and lower limits, the other domain's upper and
    lower limits and increment), "equally spaced" values, "the
    trapezoidal quadrature formula", F(Hz) = conj F(-Hz) with only the
    positive frequencies stored, and the errors; no formula, sign or
    spacing. Ours: n samples spaced h = (B-C)/(n-1) from C; FTRAN gives
    X(f) = h Σ wₖ xₖ e^(-i2πftₖ) at f = E, E+F, ... while f ≤ D, the
    weights wₖ ½ at the ends and 1 between; ITRAN gives
    x(t) = 2 Re(h Σ wₖ Xₖ e^(+i2πfₖt)) at t = E, E+F, ... while t ≤ D,
    the integral over the negative frequencies being the conjugate of
    that over the positive ones.
    """
    words = _words(m, 6)
    series = _vector(s, m, "FTRAN", words[0])
    if series is None:
        _no_operation(m)
        return
    limits = _limits(m, "FTRAN", words[1:], len(series))
    if limits is None:
        return
    used(s, "ftran-rules")
    b, c, d, e, f = limits
    n = len(series)
    h = (b - c) / (n - 1)
    w = _weights(n)
    spectrum = [
        h
        * sum(
            (
                w[k] * x * cmath.exp(-2j * math.pi * freq * (c + k * h))
                for k, x in enumerate(series)
            ),
            0j,
        )
        for freq in _grid(e, d, f)
    ]
    write_cstar(s, m, [spectrum], Shape.VECTOR, name="FTRAN")


def itran(s: Spirel1968, m: Machine) -> None:
    """ITRAN(A,B,C,D,E,F) (LIB67 p.98): the real time series of the
    complex spectrum A on [C, B], at the times E, E+F, ... up to D, into
    U* (reconstruction ftran-rules).
    """
    words = _words(m, 7)
    spectrum = _complex_vector(s, m, "ITRAN", words[:2])
    if spectrum is None:
        _no_operation(m)
        return
    limits = _limits(m, "ITRAN", words[2:], len(spectrum))
    if limits is None:
        return
    used(s, "ftran-rules")
    b, c, d, e, f = limits
    n = len(spectrum)
    h = (b - c) / (n - 1)
    w = _weights(n)
    series = []
    for t in _grid(e, d, f):
        total = h * sum(
            (
                w[k] * x * cmath.exp(2j * math.pi * (c + k * h) * t)
                for k, x in enumerate(spectrum)
            ),
            0j,
        )
        word = result_word(m, "ITRAN", 2 * total.real)
        if word is None:
            return
        series.append(word)
    write_new_accumulator(
        s, m, [series], shape=Shape.VECTOR, then=lambda m: None
    )

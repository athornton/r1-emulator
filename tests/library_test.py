"""Run SPIREL library programs transcribed from the scans.

Each program is loaded into a `r1_emulator.spirel.Spirel` machine, called
with ``TSR *P`` and its result compared with a value computed here.
See programs/spirel-*.md for the source pages of each program.
"""

from __future__ import annotations

import math
import random
from collections import Counter
from pathlib import Path

import pytest

from r1_emulator import isa
from r1_emulator.asm import assemble_file
from r1_emulator.cpu import SL, Halt, Machine
from r1_emulator.spirel import B6_LIST, Spirel, codeword
from r1_emulator.word import (
    float_value,
    float_word,
    int_to_word,
    mant_to_int,
    short_to_word,
)

PROGRAMS = Path(__file__).parent.parent / "programs"


def spirel_with(number: int, slug: str) -> Spirel:
    s = Spirel()
    s.load(number, PROGRAMS / f"spirel-{number:o}-{slug}.oct")
    return s


# --- the SPIREL stand-ins ---------------------------------------------------


def tra_indirect(number: int) -> int:
    """``TRA *number``: transfer through the codeword at ``number``."""
    return isa.encode(setu=0, op=0o01000, aux=0, im=0, ia=1, bm=0, m=number)


def test_save_unsave_round_trip() -> None:
    s = Spirel()
    m = s.machine
    m.a[4:8] = [11, 22, 33, 44]
    m.b[1:6] = [1, 2, 3, 4, 5]
    m.b[7] = 0o1234
    m.r = (1 << 54) - 1  # -Z: save all nine registers (SPIREL VII-6)
    m.load_words(0o1000, [tra_indirect(0o136), 0, tra_indirect(0o137), 0])
    seen = {}

    def clobber(mm: Machine) -> None:
        seen["b6"] = mm.b[6]
        seen["first"] = mm.read(B6_LIST)
        mm.a[4:7] = [0, 0, 0]
        mm.b[1:6] = [0] * 5
        mm.b[7] = 0
        mm.b[0] = 0o1002

    m.native[0o1001] = clobber
    m.start(0o1000)
    m.run(10)
    assert m.halt is Halt.HTR
    assert m.cc == 0o1004  # the HTR after UNSAVE
    assert seen == {"b6": B6_LIST + 10, "first": short_to_word(0o1234)}
    assert m.a[4:7] == [11, 22, 33]
    assert m.b[1:6] == [1, 2, 3, 4, 5]
    assert m.b[7] == 0o1234
    assert m.b[6] == B6_LIST


def test_take_allocates_linearly() -> None:
    s = Spirel()
    first = s.take(0)
    assert s.take(10) == first
    assert s.take(5) == first + 10


# --- *236 2 TO THE X --------------------------------------------------------

POW2_ARGS = [0.0, 0.25, 0.5, 0.75, 1.0, 1.25, -0.25, -1.0, 2.5, -3.7, 0.1]


@pytest.mark.parametrize(
    "x",
    POW2_ARGS + [random.Random(236).uniform(-60, 60) for _ in range(40)],
)
def test_two_to_the_x(x: float) -> None:
    s = spirel_with(0o236, "two-to-x")
    s.machine.a[6] = float_word(x)
    assert s.call(0o236) is Halt.HTR
    assert float_value(s.machine.a[6]) == pytest.approx(2**x, rel=1e-11)


# --- *237 LOG BASE 2 (assembled from its source) ----------------------------

LOG2_ARGS = [1.0, 2.0, 0.5, 3.0, 10.0, 0.1, 1.4142, 0.70710678, 255.9]


@pytest.mark.parametrize(
    "x",
    LOG2_ARGS + [10 ** random.Random(237).uniform(-35, 35) for _ in range(40)],
)
def test_log2(x: float) -> None:
    """*237 survives only as source; ``r1 asm`` assembles it."""
    s = Spirel()
    s.load_words(
        0o237, assemble_file(PROGRAMS / "spirel-237-log2.ap1").block()
    )
    s.machine.a[6] = float_word(x)
    assert s.call(0o237) is Halt.HTR
    assert float_value(s.machine.a[6]) == pytest.approx(
        math.log2(x), abs=5e-12
    )


@pytest.mark.parametrize("x", [0.0, -1.0, -1e10])
def test_log2_of_nonpositive_returns_x(x: float) -> None:
    s = Spirel()
    s.load_words(
        0o237, assemble_file(PROGRAMS / "spirel-237-log2.ap1").block()
    )
    s.machine.a[6] = float_word(x)
    assert s.call(0o237) is Halt.HTR
    assert s.machine.a[6] == float_word(x)


# --- *213 ROOT FINDER and *214 SIMULTANEOUS ROOT FINDER ----------------------

FAD, FSB, FMP, STO = 0o10400, 0o10500, 0o10600, 0o20001


def order(setu: int, op: int, m: int, aux: int = 0, im: int = 0) -> int:
    return isa.encode(setu=setu, op=op, aux=aux, im=im, ia=0, bm=0, m=m)


def call_with_function(
    s: Spirel, number: int, body: list[int], steps: int = 200_000
) -> None:
    """Run ``TSR *number``, inline function code, ``TSR @PF``, HTR.

    The root finders call the code that follows their ``TSR``; it returns
    with ``TSR @PF`` and the finder exits to the word after that.
    """
    m = s.machine
    tsr = isa.encode(setu=0, op=0o40000, aux=0, im=0, ia=1, bm=0, m=number)
    back = isa.encode(setu=0, op=0o40000, aux=0, im=4, ia=0, bm=0o200, m=0)
    code = [tsr, *body, back, 0]
    start = s.take(len(code))
    m.load_words(start, code)
    m.start(start)
    assert m.run(steps) is Halt.HTR
    assert m.cc == start + len(code)


def constants(s: Spirel, values: list[float]) -> int:
    first = s.take(len(values))
    s.machine.load_words(first, [float_word(v) for v in values])
    return first


@pytest.mark.parametrize(
    ("c", "x0"),
    [(2, 1.0), (2, 3.0), (2, -1.0), (10, 1.0), (1e6, 5.0), (0.25, 1.0)],
)
def test_root_finder_square_root(c: float, x0: float) -> None:
    s = spirel_with(0o213, "root-finder")
    k = constants(s, [c])
    s.machine.a[7] = float_word(x0)
    # f(x) = x*x - c: T7 FMP T7; FSB c,U->T6
    call_with_function(s, 0o213, [order(7, FMP, 7), order(1, FSB, k, aux=6)])
    want = math.copysign(math.sqrt(c), x0)
    assert float_value(s.machine.a[7]) == pytest.approx(want, rel=1e-12)


def test_root_finder_cubic() -> None:
    s = spirel_with(0o213, "root-finder")
    k = constants(s, [1.0])
    s.machine.a[7] = float_word(1.0)
    # f(x) = x^3 - x - 1
    body = [
        order(7, FMP, 7),
        order(1, FMP, 7),
        order(1, FSB, 7),
        order(1, FSB, k, aux=6),
    ]
    call_with_function(s, 0o213, body)
    assert float_value(s.machine.a[7]) == pytest.approx(
        1.324717957244746, rel=1e-12
    )


@pytest.mark.parametrize(("x0", "y0"), [(1, 1), (3, 2), (-1, -2), (0.5, 0.7)])
def test_simultaneous_root_finder_circle_line(x0: float, y0: float) -> None:
    s = spirel_with(0o214, "simul-root-finder")
    k = constants(s, [4.0])
    m = s.machine
    m.a[6], m.a[7] = float_word(x0), float_word(y0)
    # f = x^2 + y^2 - 4 -> T6, g = x - y -> T7
    body = [
        order(6, FMP, 6, aux=4),
        order(7, FMP, 7),
        order(1, FAD, 4),
        order(1, FSB, k, aux=4),
        order(6, FSB, 7, aux=7),
        order(4, STO, 6, im=4),
    ]
    call_with_function(s, 0o214, body)
    want = math.copysign(math.sqrt(2), x0)
    assert float_value(m.a[6]) == pytest.approx(want, rel=1e-10)
    assert float_value(m.a[7]) == pytest.approx(want, rel=1e-10)


@pytest.mark.parametrize(
    ("x0", "y0", "want"),
    [(0.5, 2.5, (1, 2)), (2.5, 0.5, (2, 1)), (1.2, 1.9, (1, 2))],
)
def test_simultaneous_root_finder_hyperbola(
    x0: float, y0: float, want: tuple[float, float]
) -> None:
    s = spirel_with(0o214, "simul-root-finder")
    k = constants(s, [2.0, 3.0])
    m = s.machine
    m.a[6], m.a[7] = float_word(x0), float_word(y0)
    # f = x*y - 2 -> T6, g = x + y - 3 -> T7
    body = [
        order(6, FMP, 7),
        order(1, FSB, k, aux=4),
        order(6, FAD, 7),
        order(1, FSB, k + 1, aux=7),
        order(4, STO, 6, im=4),
    ]
    call_with_function(s, 0o214, body)
    assert float_value(m.a[6]) == pytest.approx(want[0], rel=1e-9)
    assert float_value(m.a[7]) == pytest.approx(want[1], rel=1e-9)


# --- *226 SORT, *227 MERGE, *225 HISTO (CHM 102726235) ----------------------


def random_words(rng: random.Random, n: int, *, floating: bool) -> list[int]:
    if floating:
        return [
            float_word(rng.uniform(-1000, 1000) * 10 ** rng.randint(-5, 5))
            for _ in range(n)
        ]
    return [int_to_word(rng.randint(-1000, 1000)) for _ in range(n)]


@pytest.mark.parametrize("seed", range(20))
def test_sort(seed: int) -> None:
    rng = random.Random(seed)
    floating = seed % 2 == 1
    key = float_value if floating else mant_to_int
    words = random_words(rng, rng.randint(1, 40), floating=floating)
    words += [*rng.sample(words, min(3, len(words))), 0]  # duplicates, zero
    s = spirel_with(0o226, "sort")
    first = s.vector(0o240, words)
    m = s.machine
    m.b[1:6] = [0o240, 2, 3, 4, 5]
    m.a[4:7] = [11, 22, 33]
    assert s.call(0o226, 10_000_000) is Halt.HTR
    out = m.mem[first : first + len(words)]
    assert Counter(out) == Counter(words)
    assert [key(w) for w in out] == sorted(key(w) for w in words)
    assert not any(m.tags[first : first + len(words)])  # CLRTAG
    assert m.b[1:7] == [0o240, 2, 3, 4, 5, B6_LIST]
    assert m.a[4:7] == [11, 22, 33]


@pytest.mark.parametrize("seed", range(20))
def test_merge(seed: int) -> None:
    rng = random.Random(seed)
    floating = seed % 2 == 1
    key = float_value if floating else mant_to_int
    a = sorted(
        random_words(rng, rng.randint(1, 30), floating=floating), key=key
    )
    b = sorted(
        random_words(rng, rng.randint(1, 30), floating=floating) + a[:2],
        key=key,
    )
    s = spirel_with(0o227, "merge")
    s.vector(0o240, a)
    s.vector(0o241, b)
    m = s.machine
    m.b[1:6] = [0o240, 0o241, 0o242, 4, 5]
    m.a[4:7] = [11, 22, 33]
    assert s.call(0o227) is Halt.HTR
    first, n = s.block(0o242)
    out = m.mem[first : first + n]
    assert Counter(out) == Counter(a + b)
    assert [key(w) for w in out] == sorted(key(w) for w in a + b)
    assert m.b[1:7] == [0o240, 0o241, 0o242, 4, 5, B6_LIST]
    assert m.a[4:7] == [11, 22, 33]


def histogram(xs: list[float], bins: int) -> list[float]:
    """Count as *225 does: bins closed on the right, the first also left.

    The 1.9999999999 factor puts values on a boundary in the lower bin.
    """
    lo, hi = min(xs), max(xs)
    width = (hi - lo) / bins
    counts = [0.0] * bins
    for x in xs:
        counts[min(max(math.ceil((x - lo) / width) - 1, 0), bins - 1)] += 1
    return counts


HISTO_CASES = [
    (list(range(11)), 5, [3.0, 2.0, 2.0, 2.0, 2.0]),
    ([1.5, 2.5, 2.5, 3.0, 7.25], 3, [4.0, 0.0, 1.0]),
    (list(range(-10, 11)), 4, None),
    (list(range(100)), 10, None),
] + [
    ([rng.gauss(0, 100) for _ in range(5 + 3 * k)], 1 + k % 12, None)
    for rng in [random.Random(225)]
    for k in range(20)
]


@pytest.mark.parametrize(("xs", "bins", "known"), HISTO_CASES)
def test_histogram(
    xs: list[float], bins: int, known: list[float] | None
) -> None:
    s = spirel_with(0o225, "histogram")
    s.vector(0o240, [float_word(x) for x in xs])
    m = s.machine
    m.b[1:6] = [0o240, bins, 0o242, 4, 5]
    m.a[4:7] = [11, 22, 33]
    assert s.call(0o225) is Halt.HTR
    first, n = s.block(0o242)
    got = [float_value(w) for w in m.mem[first : first + n]]
    exact = [float_value(float_word(x)) for x in xs]
    assert got == histogram(exact, bins)
    if known is not None:
        assert got == known
    assert m.b[1:7] == [0o240, bins, 0o242, 4, 5, B6_LIST]
    assert m.a[4:7] == [11, 22, 33]


# --- *225 PEVAL -------------------------------------------------------------


def polynomial(s: Spirel, number: int, coeffs: list[float]) -> int:
    """Store C0..Cn as a polynomial (base index 77777, B1), pages 126-128."""
    first = s.take(len(coeffs))
    s.machine.load_words(first, [float_word(c) for c in coeffs])
    s.machine.mem[number] = codeword(
        len(coeffs), first, index=0o7777, modifiers=("B1",)
    )
    return first


def _peval_cases() -> list[tuple[list[float], float]]:
    rng = random.Random(0o225)
    cases = []
    for degree in range(9):
        coeffs = [rng.uniform(-5, 5) for _ in range(degree + 1)]
        cases += [(coeffs, x) for x in (0.0, 1.0, -1.0, rng.uniform(-3, 3))]
    return cases


@pytest.mark.parametrize(("coeffs", "x"), _peval_cases())
def test_peval(coeffs: list[float], x: float) -> None:
    s = spirel_with(0o225, "peval")
    polynomial(s, 0o1000, coeffs)
    m = s.machine
    m.b[1] = 0o1000
    m.a[7] = float_word(x)
    m.a[4] = float_word(12.5)
    b6 = m.b[6]
    assert s.call(0o225) is Halt.HTR
    terms = [c * x**k for k, c in enumerate(coeffs)]
    scale = sum(abs(t) for t in terms) or 1.0
    assert abs(float_value(m.a[7]) - sum(terms)) <= 1e-11 * scale
    assert m.b[1] == 0o1000  # B1, T4 and the B6-list are left as found
    assert m.a[4] == float_word(12.5)
    assert m.b[6] == b6


# --- *270 PRF ---------------------------------------------------------------


def _poly_from_roots(
    roots: list[float], *quadratics: list[float]
) -> list[float]:
    """Coefficients, highest power first, of prod(x - r) * prod(quadratics)."""
    coeffs = [1.0]
    for factor in [[1.0, -r] for r in roots] + list(quadratics):
        out = [0.0] * (len(coeffs) + len(factor) - 1)
        for i, a in enumerate(coeffs):
            for j, b in enumerate(factor):
                out[i + j] += a * b
        coeffs = out
    return coeffs


PRF_CASES = [
    (_poly_from_roots([1, 2, -3]), 0.8, 1.0),
    (_poly_from_roots([1, 2, -3]), 2.3, 2.0),
    (_poly_from_roots([1, 2, -3]), -2.6, -3.0),
    (_poly_from_roots([1, 2]), 0.0, 1.0),
    (_poly_from_roots([1, 2]), 3.0, 2.0),
    (_poly_from_roots([1, 2, 3, 4]), 0.7, 1.0),
    (_poly_from_roots([1, 2, 3, 4]), 2.6, 3.0),
    (_poly_from_roots([1, 2, 3, 4]), 4.3, 4.0),
    (_poly_from_roots([1, -1, 2.5, 4, -3]), 2.2, 2.5),
    (_poly_from_roots([1.5, -0.25, 7, 3, -2, 10]), 6.5, 7.0),
    (_poly_from_roots([1.5], [1, 0, 1]), 1.0, 1.5),
    (_poly_from_roots([-2, 3], [1, 2, 5]), -1.5, -2.0),
    (_poly_from_roots([-2, 3], [1, 2, 5]), 2.5, 3.0),
]


@pytest.mark.parametrize(("coeffs", "guess", "root"), PRF_CASES)
def test_prf_real_root(coeffs: list[float], guess: float, root: float) -> None:
    s = spirel_with(0o270, "prf-real-root")
    s.vector(0o1000, [float_word(c) for c in coeffs])
    m = s.machine
    m.b[1] = 0o1000
    m.a[6] = float_word(guess)
    m.a[7] = 0  # maximum error 0: the program uses 1e-12
    m.a[4], m.a[5] = float_word(4.5), float_word(5.5)
    m.b[2:6] = [2, 3, 4, 5]
    before = (m.b[1:7], m.a[4:7])
    assert s.call(0o270, 1_000_000) is Halt.HTR
    assert float_value(m.a[7]) == pytest.approx(root, rel=1e-10, abs=1e-10)
    assert (m.b[1:7], m.a[4:7]) == before  # SAVE/UNSAVE restored them
    assert {0o136, 0o137} <= s.stand_ins


def test_prf_uses_the_given_tolerance() -> None:
    s = spirel_with(0o270, "prf-real-root")
    s.vector(0o1000, [float_word(c) for c in _poly_from_roots([1, 2, -3])])
    m = s.machine
    m.b[1] = 0o1000
    m.a[6] = float_word(0.8)
    m.a[7] = float_word(1e-4)
    assert s.call(0o270) is Halt.HTR
    x = float_value(m.a[7])
    assert x != pytest.approx(1.0, abs=1e-12)  # stopped early ...
    assert abs((x - 1) * (x - 2) * (x + 3)) <= 1e-4  # ... once |p(x)| <= T7


# --- Bessel functions *240 J0, *242 J1, *241 J0,Y0, *243 J1,Y1 ----------
# They call *202 SQRT, *204 LN and *230 SIN, COS, which run as stand-ins.


def bessel_with(number: int, slug: str) -> Spirel:
    s = spirel_with(number, slug)
    s.use_math_stand_ins()
    return s


def bessel_j(n: int, x: float, points: int = 400) -> float:
    """J_n(x) = (1/pi) int_0^pi cos(n t - x sin t) dt by the trapezoid rule.

    The integrand is smooth and periodic, so the rule converges
    geometrically; 400 points give full double precision for |x| < 150.
    """
    h = math.pi / points
    total = 0.5 * (1 + math.cos(n * math.pi))
    total += sum(
        math.cos(n * k * h - x * math.sin(k * h)) for k in range(1, points)
    )
    return total * h / math.pi


BESSEL_ARGS = [
    *(0.0, 0.5, 1.0, 2.0, 2.4048, 3.0, 3.99, 4.0, 4.01, 5.0, 7.0156),
    *(10.0, 25.0, 100.0, -1.0, -3.5),
]


@pytest.mark.parametrize(
    "x",
    BESSEL_ARGS + [random.Random(240).uniform(-4, 120) for _ in range(40)],
)
@pytest.mark.parametrize(
    ("number", "slug", "order"), [(0o240, "j0", 0), (0o242, "j1", 1)]
)
def test_bessel_j(number: int, slug: str, order: int, x: float) -> None:
    s = bessel_with(number, slug)
    s.machine.a[6] = float_word(x)
    assert s.call(number) is Halt.HTR
    got = float_value(s.machine.a[6])
    assert got == pytest.approx(bessel_j(order, x), abs=1e-11)


# (x, J(x), Y(x)) from mpmath.
BESSEL0 = [
    (0.001, 0.99999975000001562, -4.4714166113759233),
    (0.1, 0.99750156206604003, -1.5342386513503668),
    (0.5, 0.9384698072408129, -0.44451873350670656),
    (1, 0.76519768655796655, 0.088256964215676958),
    (2, 0.22389077914123567, 0.51037567264974512),
    (3, -0.26005195490193344, 0.37685001001279038),
    (3.9, -0.40182601488763991, 0.023375908198718928),
    (4, -0.39714980986384737, -0.016940739325064992),
    (4.5, -0.32054250898512142, -0.19470500862950453),
    (5, -0.1775967713143383, -0.30851762524903378),
    (7.5, 0.2663396578803784, 0.11731328614820863),
    (10, -0.24593576445134834, 0.055671167283599391),
    (25, 0.096266783275958116, -0.12724943226800614),
    (60, -0.09147180408906187, 0.047358952209449399),
]
BESSEL1 = [
    (0.001, 0.0004999999375000026, -636.62216723113943),
    (0.1, 0.049937526036241998, -6.458951094702027),
    (0.5, 0.24226845767487389, -1.4714723926702431),
    (1, 0.44005058574493352, -0.78121282130028872),
    (2, 0.57672480775687339, -0.10703243154093755),
    (3, 0.33905895852593646, 0.32467442479179998),
    (3.9, -0.027244039620779926, 0.4078200195265379),
    (4, -0.066043328023549136, 0.39792571055710001),
    (4.5, -0.23106043192337063, 0.30099732306965462),
    (5, -0.32757913759146522, 0.14786314339122684),
    (7.5, 0.13524842757970551, -0.25912851048611625),
    (10, 0.043472746168861437, 0.24901542420695388),
    (25, -0.1253502495802899, -0.09882996478323741),
    (60, 0.046598383758166318, 0.091869609369866895),
]


@pytest.mark.parametrize(("x", "j0", "y0"), BESSEL0)
def test_j0_y0(x: float, j0: float, y0: float) -> None:
    s = bessel_with(0o241, "j0-y0")
    s.machine.a[6] = float_word(x)
    assert s.call(0o241) is Halt.HTR
    assert float_value(s.machine.a[4]) == pytest.approx(j0, abs=1e-11)
    # Y0 for x <= 4 is off by up to 8.5e-11 near x = 4: two constants of
    # the program (words 35, 36) differ from the formula sheet (p. 14).
    assert float_value(s.machine.a[6]) == pytest.approx(y0, abs=2e-10)


@pytest.mark.parametrize(("x", "j1", "y1"), BESSEL1)
def test_j1_y1(x: float, j1: float, y1: float) -> None:
    s = bessel_with(0o243, "j1-y1")
    s.machine.a[6] = float_word(x)
    assert s.call(0o243) is Halt.HTR
    assert float_value(s.machine.a[4]) == pytest.approx(j1, abs=1e-11)
    got = float_value(s.machine.a[6])
    assert got == pytest.approx(y1, rel=1e-11, abs=1e-11)


# --- *154 STEX ---------------------------------------------------------------

STORAG, FIRSTEX, LASTEX, BASE_VECTOR = 0o100, 0o101, 0o102, 0o125


class Stex(Spirel):
    """A `Spirel` with its own calling sequence for ``TSR *154``."""

    stub = 0


def stex(first: int, last: int = B6_LIST) -> Stex:
    """Load STEX at *154 and make one inactive block [first, last).

    (100) holds the inactive word count and the address of the first
    inactive block; each inactive block begins with its length and the
    address of the next one.  FIRSTEX (101) and LASTEX (102) bound the
    domain, LASTEX being the address after its last word.  *125, the base
    address vector, is empty: its first word, which points after the last
    entry, points at the second.  Sense light 2 keeps the REORGANIZATION
    note from being printed through XCWD.  `Spirel.call` would take its
    calling sequence from (100), so `call_stex` uses one made here.
    """
    s = Stex()
    m = s.machine
    s.load_words(
        0o154, assemble_file(PROGRAMS / "spirel-154-stex.ap1").block()
    )
    stub = s.take(2)
    tsr = isa.encode(setu=0, op=0o40000, aux=0, im=0, ia=1, bm=0, m=0o154)
    htr = isa.encode(setu=0, op=0, aux=0, im=0, ia=0, bm=0, m=stub + 1)
    m.load_words(stub, [tsr, htr])
    s.stub = stub
    vector = s.take(6)
    m.mem[BASE_VECTOR] = codeword(6, vector)
    m.mem[vector] = vector + 1
    assert first >= m.mem[STORAG]
    n = last - first
    m.mem[STORAG] = n << 39 | first
    m.mem[first] = n << 39
    m.mem[FIRSTEX] = first
    m.mem[LASTEX] = last
    m.turn_on(SL, 0o2)
    return s


def call_stex(s: Stex, cw: int, length: int) -> int:
    """``TSR *154`` with B1 = codeword address and B2 = length; return B1."""
    m = s.machine
    m.b[1], m.b[2] = cw, length
    m.start(s.stub)
    assert m.run(100_000) is Halt.HTR
    assert m.cc == s.stub + 2
    return m.b[1]


def inactive(s: Spirel) -> tuple[int, int]:
    """Return the inactive word count and first inactive block from (100)."""
    word = s.machine.mem[STORAG]
    return word >> 39, word & 0o77777


def test_stex_allocates_from_the_first_inactive_block() -> None:
    s = stex(0o1000)
    m = s.machine
    n = B6_LIST - 0o1000
    m.a[4:8] = [11, 22, 33, 44]
    m.b[3:6] = [3, 4, 5]
    assert call_stex(s, 0o210, 10) == 0o1001
    assert m.mem[0o1000] == 0o210  # back-reference to the codeword
    assert m.mem[0o210] == 0  # the codeword is left for the caller
    assert inactive(s) == (n - 11, 0o1013)
    assert m.mem[0o1013] == (n - 11) << 39
    assert m.a[4:8] == [11, 22, 33, 44]
    assert m.b[3:6] == [3, 4, 5]
    assert m.b[6] == B6_LIST
    assert call_stex(s, 0o211, 5) == 0o1014
    assert inactive(s) == (n - 17, 0o1021)


def test_stex_frees_the_block_of_a_codeword() -> None:
    s = stex(0o1000)
    m = s.machine
    n = B6_LIST - 0o1000
    first = call_stex(s, 0o210, 10)
    m.mem[0o210] = codeword(10, first)
    call_stex(s, 0o210, 0)
    assert m.mem[0o210] == 0
    assert m.mem[0o1000] == 11 << 39  # inactive, not chained
    assert inactive(s) == (n, 0o1013)
    # The freed block is reused only after a reorganization.
    assert call_stex(s, 0o210, 4) == 0o1014


def test_stex_returns_zero_when_there_is_no_room() -> None:
    s = stex(0o17000)
    assert call_stex(s, 0o210, 0o600) == 0
    assert inactive(s) == (0o600, 0o17000)


def test_stex_reorganizes() -> None:
    """Free the lower of two blocks and ask for more than the tail holds."""
    s = stex(0o17500)
    m = s.machine
    a = call_stex(s, 0o210, 20)
    m.mem[0o210] = codeword(20, a)
    b = call_stex(s, 0o211, 40)
    m.mem[0o211] = codeword(40, b)
    data = list(range(1000, 1040))
    m.load_words(b, data)
    assert inactive(s) == (2, 0o17576)
    call_stex(s, 0o210, 0)
    assert inactive(s) == (23, 0o17576)
    c = call_stex(s, 0o212, 15)
    # B moved down to the start of the domain, its codeword with it.
    assert m.mem[0o211] == codeword(40, 0o17501)
    assert m.mem[0o17500] == 0o211
    assert [m.mem[0o17501 + i] for i in range(40)] == data
    assert c == 0o17552
    assert m.mem[0o17551] == 0o212
    assert inactive(s) == (7, 0o17571)
    assert m.b[6] == B6_LIST


def test_stex_reorganizes_on_request() -> None:
    """B1 = 0 on entry reorganizes without taking space."""
    s = stex(0o17500)
    m = s.machine
    a = call_stex(s, 0o210, 20)
    m.mem[0o210] = codeword(20, a)
    b = call_stex(s, 0o211, 40)
    m.mem[0o211] = codeword(40, b)
    call_stex(s, 0o210, 0)
    call_stex(s, 0, 0)
    assert m.mem[0o211] == codeword(40, 0o17501)
    assert inactive(s) == (23, 0o17551)
    assert m.mem[0o17551] == 23 << 39

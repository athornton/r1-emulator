"""Run the 1967 GENIE demo programs of ``programs/genie`` (demos-1967.md).

Each demo's ``.expected.txt`` holds its exact printer lines; floats are
compared within `assert_printout`'s tolerance.  The expected lines are
computed here in Python, independently of the emulator (planner's call
22), and `test_expected_files` checks that each file holds them.
"""

from __future__ import annotations

import math
from fractions import Fraction
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from r1_emulator.cpu import Halt
from r1_emulator.genie import Dialect
from r1_emulator.genie.analyse import TRUE_WORD
from r1_emulator.genie.compiler import compile_file
from r1_emulator.genie.library import Shape
from r1_emulator.genie.run import RunResult, run_1967
from r1_emulator.genie.runtime import rows
from r1_emulator.genie.runtime67 import format_print_1967
from r1_emulator.genie.scribe import scribe_lines
from r1_emulator.spirel import Spirel1968
from r1_emulator.word import float_word, int_to_word

from .support import linalg
from .support.genie import assert_printout

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

PROGRAMS = Path(__file__).resolve().parents[1] / "programs" / "genie"

type Item = tuple[str, Shape, Sequence[Sequence[int]] | None]


def run_demo(
    name: str,
    data_frames: tuple[int, ...] = (),
    on_text: Callable[[str], None] | None = None,
) -> RunResult[Spirel1968]:
    """Compile and run ``demo-1967-NAME.genie``, with its data if any,
    and the lines of its ``.typed`` file typed at the typewriter, as
    ``--typewriter`` types them.
    """
    path = PROGRAMS / f"demo-1967-{name}.genie"
    data = path.with_suffix(".data")
    typed = path.with_suffix(".typed")
    programs = compile_file(path, Dialect.GENIE_1967).programs
    keys = typed.read_text().splitlines() if typed.exists() else []
    return run_1967(
        programs,
        data=data.read_text() if data.exists() else "",
        data_frames=data_frames,
        keys="".join(f"{line}\n" for line in keys),
        on_text=on_text,
    )


def expected(name: str) -> list[str]:
    """Return the printer lines ``demo-1967-NAME.expected.txt`` holds."""
    path = PROGRAMS / f"demo-1967-{name}.expected.txt"
    return path.read_text().splitlines()


def i(n: int) -> list[list[int]]:
    return [[int_to_word(n)]]


def f(x: float | Fraction) -> list[list[int]]:
    return [[float_word(float(x))]]


def scalar(name: str, words: list[list[int]]) -> Item:
    return (name, Shape.SCALAR, words)


def int_power(base: int, power: int) -> int:
    """Return BASE to the integer POWER as 1967 GENIE does (p.25): a
    negative power gives 0, unless the base is 1 or -1.
    """
    if power >= 0:
        return base**power
    if abs(base) == 1:
        return base ** abs(power)
    return 0


# ---------------------------------------------------------- the demos


def arith() -> list[str]:
    m, j = 8, 2
    return format_print_1967(
        [
            scalar("K", i(int_power(m, j) + m // j - 3)),
            scalar("N", i(int_power(2, -1) + 2 * 3)),
            scalar("P", i(int_power(1, -2))),
            scalar("Q", i(int_power(-1, -3))),
            scalar("A", f(-(2.0**2))),  # -(A^B) in 1967 (p.27 rule 14)
            scalar("B", f((-2.0) ** 2)),
            scalar("C", f(3 * 10.0**2 + 1)),  # 3*2: the power point
            scalar("D", f(math.sqrt(2.0))),
            scalar("E", i(abs(3 - 10))),
        ]
    )


def types() -> list[str]:
    k = 3
    true = [[TRUE_WORD]]  # T = 1 < 2 and U = T*t are TRUE, printed -0
    return format_print_1967(
        [
            scalar("I", i(k + 1)),  # u is TRUE: I = 0 is skipped
            scalar("X", f(2.5)),
            scalar("R", f(2.5)),
            scalar("T", true),
            scalar("U", true),
            scalar("S", i(1)),  # SL2 on, SL3 off
        ]
    )


def control() -> list[str]:
    d = 2.0
    b = 6  # first stored as an integer: b is INTEGER (p.96 rule 2)
    c = b + 4
    a = 5 * c / d
    y = a + b
    k = 1.0 if y <= d else 2.0 if y < 100.0 else 3.0
    n = float(sum(1 for _ in range(1, 3) for lv in range(1, 4) if lv != 3))
    return [
        "",  # PAGE 1
        *format_print_1967(
            [
                scalar(".Y", f(y)),
                scalar(".A", f(a)),
                scalar(".B", i(b)),
                scalar(".C", i(c)),
                scalar("K", f(k)),
                scalar("SUM", i(sum(range(5, 0, -2)))),
                scalar("T", i(sum(range(1, 5)))),
                scalar("N", f(n)),
                scalar("BIG", [[TRUE_WORD]]),
                scalar("F5", i(math.factorial(5))),
                scalar("AP", f(2 * 3.0 + 1.0)),
                scalar("S3", i(1)),
                scalar("I", i(7)),
            ]
        ),
    ]


def io() -> list[str]:
    values = [
        ("M", i(328)),
        ("A", f(46.9)),
        ("B", f(0.469e2)),
        ("N", i(-5391)),
        ("C", f(-69.0e-1)),
    ]
    return [
        "RESULTS",
        *(f"DATA {name}" for name, _ in values),
        *format_print_1967([scalar(n, w) for n, w in values]),
        "",  # PAGE 1
    ]


def io_read() -> list[str]:
    return format_print_1967([scalar("KEEP", i(17))])


SCRIBE_LINE = "ITER ddd  X=-dd.ddd  V=+d.dde-d"
SCRIBE_SQ = "J=dd  JJ=ddd"


def scribe() -> list[str]:
    v = [1.5, 40.0, -2.0]
    values = [(int_to_word(12), True), (float_word(-3.25 + 1.0), False)]
    values += [(float_word(x), False) for x in v]
    lines = scribe_lines(SCRIBE_LINE, values)
    # PRESCRIBE (LIB67 p.132-133): a heading when LINCT is 0 or over
    # LIMIT, after which LINCT is 5 plus the title's line.
    linct, pagct, limit = len(lines), 0, 3
    for j in range(1, 5):
        if linct == 0 or linct > limit:
            pagct += 1
            lines += ["", "", "", f"PAGE {pagct}".rjust(108), "SQUARES", ""]
            linct = 5 + 1
        row = scribe_lines(
            SCRIBE_SQ, [(int_to_word(j), True), (int_to_word(j * j), True)]
        )
        lines += row
        linct += len(row)
    return lines


M = linalg.fractions([[2.0, 1.0, 0.0], [0.0, 1.0, 0.0], [1.0, 0.0, 4.0]])
V = [Fraction(x) for x in (1.0, 2.0, 3.0)]


def words(m: linalg.Matrix | Sequence[Sequence[float]]) -> list[list[int]]:
    return [[float_word(float(x)) for x in row] for row in m]


def matrix() -> list[str]:
    p = linalg.product(M, linalg.inverse(M))
    e = linalg.product(linalg.transpose(M), [[x] for x in V])[0][0]
    return [
        "DATA M",
        "DATA V",
        *format_print_1967(
            [
                ("P", Shape.MATRIX, words(p)),
                scalar("D", f(linalg.determinant(M))),
                ("S", Shape.VECTOR, words([linalg.solve(M, V)])),
                scalar("E", f(e)),
            ]
        ),
    ]


DITTO = "←←←←←"  # ditto as the printer spells it (1967 p.39)


def pair(name: str, z: complex) -> list[Item]:
    """Return a complex scalar's two PRINT items (call 100)."""
    return [
        scalar(name, f(z.real)),
        scalar(DITTO, [[float_word(z.imag)]]),
    ]


def complex_vector(name: str, zs: Sequence[complex]) -> list[Item]:
    """Return a complex vector's two blocks, real then ditto (call 100)."""
    return [
        (name, Shape.VECTOR, [[float_word(z.real) for z in zs]]),
        (DITTO, Shape.VECTOR, [[float_word(z.imag) for z in zs]]),
    ]


def complex_() -> list[str]:
    a, b = 3 + 4j, 1 - 2j
    g = a + b
    r, theta = abs(a), math.atan2(a.imag, a.real) % (2 * math.pi)
    values = [
        ("A", a),
        ("B", b),
        ("G", g),
        ("H", a - b),
        ("P", a * b),
        ("Q", a / b),
        ("N", -a),
        ("C2", b**3),  # CXEXP (LIB67 p.79)
        ("CH", a**0.5),  # CFEXP (p.46)
        ("CZ", a**1j),  # CCEXP (p.37)
        ("C1", a.conjugate()),  # CONJ (p.60)
        ("P1", complex(r, theta)),  # POLAR: r+/theta, 0 <= theta < 2 pi
        ("E1", r * complex(math.cos(theta), math.sin(theta))),  # CARTN
        ("I1", 1j * a),  # ITIMES (p.97)
    ]
    items = [item for name, z in values for item in pair(name, z)]
    items += [
        scalar("X1", f(a.real)),  # RE
        scalar("Y1", f(b.imag)),  # IM
        scalar("R1", f(abs(a))),  # MOD
        *pair("S1", b * b + 1),  # SQ(B), a complex function
        *pair("W1", (g - 1j) ** 2 + 1 + 2),  # a computed argument
    ]
    v, w = [1.0, 2.0, 3.0], [0.5, -1.0, 0.0]
    vc = [complex(x, y) for x, y in zip(v, w, strict=True)]
    vd = [z.conjugate() * 2j for z in vc]
    return [
        *format_print_1967(items),
        "DATA V",
        "DATA W",
        *format_print_1967(
            [*complex_vector("VC", vc), *complex_vector("VD", vd)]
        ),
    ]


def plot_page(xs: Sequence[float], ys: Sequence[float]) -> list[str]:
    """PLOT(A,B)'s one page by call 90's rules: 108 positions, min at the
    left; 60 lines, max at the top; a half toward the left and the top.
    """

    def place(t: float, low: float, high: float, n: int) -> int:
        return math.ceil(1 + (n - 1) * (t - low) / (high - low) - 0.5)

    page = [[" "] * 108 for _ in range(60)]
    for x, y in zip(xs, ys, strict=True):
        line = place(-y, -max(ys), -min(ys), 60)
        page[line - 1][place(x, min(xs), max(xs), 108) - 1] = "*"
    return ["".join(chars).rstrip() for chars in page]


def library() -> list[str]:
    a = [2.0, 4.0, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0]
    ex, ob = [10.0] * 5, [12.0, 8.0, 10.0, 13.0, 7.0]
    filt = [1.0, 0.5]
    n = len(a)
    mean = sum(a) / n
    variance = sum((x - mean) ** 2 for x in a) / n  # STNDV divides by n
    chisq = sum((o - e) ** 2 / e for e, o in zip(ex, ob, strict=True))
    # Q(chi^2 | nu) for nu = 4 even: e^(-x/2) (1 + x/2) (A&S 26.4.4).
    qconf = math.exp(-chisq / 2) * (1 + chisq / 2)
    # CONVL: the filter reversed (call 86), length nA - nF + 1.
    convl = [
        sum(filt[k] * a[j + len(filt) - 1 - k] for k in range(len(filt)))
        for j in range(n - len(filt) + 1)
    ]
    q = [1.0, 2.0, 3.0, 4.0]
    # FFT(H,4.0,TRUE): (1/4) sum q_k e^(-i2pi jk/4), e^(-i pi/2) = -i
    # exactly (LIB67 p.85; call 91).
    fft = [
        sum(x * (-1j) ** (j * k % 4) for k, x in enumerate(q)) / 4.0
        for j in range(4)
    ]
    return [
        *(f"DATA {name}" for name in ("A", "EX", "OB", "F", "M", "Q")),
        *format_print_1967(
            [
                scalar("MN", f(mean)),
                scalar("SD", f(math.sqrt(variance))),
                scalar("KX", i(a.index(max(a)) + 1)),
                scalar("KN", i(a.index(min(a)) + 1)),
                scalar("CS", f(chisq)),
                scalar("QC", f(qconf)),
            ]
        ),
        *format_print_1967(
            [
                ("C", Shape.VECTOR, words([convl])),
                ("P", Shape.MATRIX, words([[0.6, 0.8], [0.8, -0.6]])),
                ("D", Shape.VECTOR, words([a[::-1]])),
                ("E", Shape.VECTOR, words([[1.0, 0.0, 0.0, 0.5]])),
                *complex_vector("H", fft),
            ]
        ),
        *plot_page([float(k) for k in range(1, n + 1)], a),
    ]


def console() -> list[str]:
    a, n = 2.5, 12  # demo-1967-console.typed: "2.5, 12"
    return [
        "ACCEPT A",  # SL14 off: each item is monitored (1967 p.43)
        "ACCEPT N",
        *format_print_1967(
            [scalar("A", f(a)), scalar("N", i(n)), scalar("B", f(a * n))]
        ),
    ]


def scope() -> list[str]:
    return ["DATA XS"]  # it draws, and prints nothing (demos-1967.md)


DEMOS: dict[str, Callable[[], list[str]]] = {
    "arith": arith,
    "types": types,
    "control": control,
    "io": io,
    "scribe": scribe,
    "matrix": matrix,
    "complex": complex_,
    "library": library,
    "console": console,
    "scope": scope,
}


@pytest.mark.parametrize("name", [*DEMOS, "io-read"])
def test_expected_files(name: str) -> None:
    want = io_read() if name == "io-read" else DEMOS[name]()
    assert expected(name) == want


@pytest.mark.parametrize("name", DEMOS)
def test_demo(name: str) -> None:
    result = run_demo(name)
    assert result.halt is Halt.HTR, result.detail
    assert result.detail == ""
    assert not result.unread_data
    assert_printout(result.printer, expected(name))


def test_demo_io_read() -> None:
    # io punches KEEP (PUNCH's form, 1967 p.39); io-read READs that tape.
    punched = run_demo("io").punch
    assert punched
    result = run_demo("io-read", tuple(punched))
    assert result.halt is Halt.HTR, result.detail
    assert result.detail == ""
    assert_printout(result.printer, expected("io-read"))


def test_demo_matrix_erases() -> None:
    # ERASE Q,MI gives their storage back and leaves null codewords.
    s = run_demo("matrix").spirel
    for name in ("Q", "MI"):
        vt = s.lookup(name)
        assert vt is not None
        assert rows(s, vt) is None, name


def test_demo_console_shows_and_takes_lines() -> None:
    # DISPLAY's lines, before and after ACCEPT takes the typed line.
    shown: list[str] = []
    result = run_demo("console", on_text=shown.append)
    assert result.halt is Halt.HTR, result.detail
    assert shown == [
        "scope: A     +1.500000000000+00",
        "scope: N     +2",
        "typed: 2.5, 12",
        "scope: A     +2.500000000000+00",
        "scope: N     +12",
    ]
    assert result.spirel.machine.scope.erasures == 2  # one per DISPLAY


def test_demo_scope_draws_one_frame() -> None:
    # Sine against XS and cosine against its index, on one picture:
    # 65 + 65 data points, an 11 x 11 grid, two axes of 128 dots and 454
    # dots of label (demos-1967.md).
    frames = run_demo("scope").spirel.machine.scope.frames()
    assert [len(f) for f in frames] == [65 + 65 + 121 + 2 * 128 + 454]

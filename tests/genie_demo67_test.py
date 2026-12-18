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
    name: str, data_frames: tuple[int, ...] = ()
) -> RunResult[Spirel1968]:
    """Compile and run ``demo-1967-NAME.genie``, with its data if any."""
    path = PROGRAMS / f"demo-1967-{name}.genie"
    data = path.with_suffix(".data")
    programs = compile_file(path, Dialect.GENIE_1967).programs
    return run_1967(
        programs,
        data=data.read_text() if data.exists() else "",
        data_frames=data_frames,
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
            scalar("I.", i(k + 1)),  # u is TRUE: I = 0 is skipped
            scalar("X.", f(2.5)),
            scalar("R.", f(2.5)),
            scalar("T", true),
            scalar("U.", true),
            scalar("S.", i(1)),  # SL2 on, SL3 off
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
                scalar("I.", i(7)),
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


def words(m: linalg.Matrix) -> list[list[int]]:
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
                ("S.", Shape.VECTOR, words([linalg.solve(M, V)])),
                scalar("E", f(e)),
            ]
        ),
    ]


DEMOS: dict[str, Callable[[], list[str]]] = {
    "arith": arith,
    "types": types,
    "control": control,
    "io": io,
    "scribe": scribe,
    "matrix": matrix,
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

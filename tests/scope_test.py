"""The display scope: PLT and ADV (planner's calls 123-125)."""

import pytest

from r1_emulator.asm import assemble
from r1_emulator.cpu import Halt, Machine
from r1_emulator.era import Era
from r1_emulator.scope import FULL_SCALE, Point, Scope, coordinate
from r1_emulator.word import MAG_MASK, WORD_MASK, int_to_word

ONE = 0o003777777777777777  # *120's ONE (102726235 p.22)


def fraction(numerator: int, denominator: int) -> int:
    """Return a fixed-point fraction word, as *120's constants are."""
    return int_to_word(numerator * ONE // denominator)


def negative(word: int) -> int:
    """Return a word's ones'-complement negative, mantissa only."""
    return word ^ (1 << 48) - 1


def run(source: str, *, era: Era | None = None, **regs: int) -> Machine:
    """Assemble SOURCE at 1000, set T4-T7 from REGS, and run it."""
    m = Machine(era=era)
    for addr, word in assemble(f" ORG 1000\n{source} END\n").words.items():
        m.mem[addr] = word
    for name, value in regs.items():
        m.a[int(name[1])] = value
    m.start(0o1000)
    assert m.run(1000) is Halt.HTR
    return m


def test_coordinate_is_the_magnitude_bits() -> None:
    assert coordinate(ONE) == MAG_MASK
    assert coordinate(fraction(1, 2)) == ONE // 2
    # The exponent field and the sign bit are not used.
    assert coordinate(ONE | 0o77 << 48) == MAG_MASK
    assert coordinate(1 << 47) == 0


def test_a_negative_coordinate_is_one_minus_its_magnitude() -> None:
    # *120 puts line l at Y = -l/YLIM and *224 reverses a picture by
    # negating X: in ones' complement -f lands at 1 - f.
    third = fraction(1, 3)
    assert coordinate(negative(third)) == MAG_MASK - coordinate(third)
    assert coordinate(negative(ONE)) == 0  # *120's -ONE: the left edge
    assert coordinate(negative(0)) == MAG_MASK  # minus zero: the top


def test_plt_takes_x_from_the_prefix_and_y_from_the_operand() -> None:
    x, y = fraction(1, 4), fraction(3, 4)
    m = run("        T4  PLT  T5\n        HTR  CC\n", t4=x, t5=y)
    assert m.scope.screen == [Point(coordinate(x), coordinate(y))]
    assert m.scope.film == []
    assert m.scope.frames() == [m.scope.screen]


def test_a_negated_prefix_mirrors_the_point() -> None:
    x, y = fraction(1, 4), fraction(1, 2)
    m = run(
        "        T4  PLT  T5\n        -T4  PLT  T5\n        HTR  CC\n",
        t4=x,
        t5=y,
    )
    (left, right) = m.scope.screen
    assert left.y == right.y
    assert left.x + right.x == MAG_MASK


def test_adv_closes_a_frame_of_film() -> None:
    m = run(
        "        T4  PLT  T5\n        ADV\n        ADV\n"
        "        T5  PLT  T4\n        HTR  CC\n",
        t4=fraction(1, 9),
        t5=fraction(5, 6),
    )
    first, blank = m.scope.film
    assert len(first) == 1
    assert blank == []  # an empty frame is still a frame of film
    assert len(m.scope.screen) == 2  # the storage tube keeps both
    assert len(m.scope.frames()) == 3


def test_erase_clears_the_screen_and_closes_a_frame() -> None:
    scope = Scope()
    scope.erase()
    assert scope.film == []  # nothing on the film: no frame
    assert scope.erasures == 1
    scope.plot(ONE, ONE)
    scope.erase()
    assert scope.screen == []
    assert scope.film == [[Point(MAG_MASK, MAG_MASK)]]
    assert scope.erasures == 2
    assert scope.frames() == scope.film


def test_point_unit_is_a_fraction_of_the_screen() -> None:
    assert Point(0, FULL_SCALE // 2).unit() == (0.0, 0.5)


def test_text_goes_to_on_text() -> None:
    lines: list[str] = []
    scope = Scope()
    scope.text("ignored")
    scope.on_text = lines.append
    scope.text("X     +1")
    assert lines == ["X     +1"]


@pytest.mark.parametrize("era", [Era.Y1961, Era.Y1962])
def test_before_1963_the_orders_do_nothing(era: Era) -> None:
    m = run(
        "        T4  PLT  T5\n        ADV\n        HTR  CC\n",
        era=era,
        t4=ONE,
        t5=ONE,
    )
    assert m.scope.screen == []
    assert m.scope.film == []


@pytest.mark.parametrize("era", [Era.Y1963, Era.Y1968, None])
def test_from_1963_the_orders_plot(era: Era | None) -> None:
    m = run("        T4  PLT  T5\n        HTR  CC\n", era=era, t4=ONE, t5=0)
    assert m.scope.screen == [Point(MAG_MASK, 0)]


def test_another_scope_code_hangs() -> None:
    m = Machine()
    m.mem[0o1000] = 0o16710000000000000 & WORD_MASK  # OP1 = 7, OP2 = 1
    m.start(0o1000)
    assert m.run(10) is Halt.HANG
    assert m.halt_detail == "class 6 OP1=7 OP2=1"


def test_a_square_from_memory() -> None:
    # A unit square's corners, then ADV: X loaded into R, the prefix.
    m = run(
        "        LDR  X1\n        R  PLT  Y1\n"
        "        LDR  X2\n        R  PLT  Y1\n"
        "        LDR  X2\n        R  PLT  Y2\n"
        "        LDR  X1\n        R  PLT  Y2\n"
        "        ADV\n        HTR  CC\n"
        "X1      OCT  000000000000000000\n"
        "X2      OCT  003777777777777777\n"
        "Y1      OCT  000000000000000000\n"
        "Y2      OCT  003777777777777777\n"
    )
    (frame,) = m.scope.film
    top = MAG_MASK
    assert frame == [
        Point(0, 0),
        Point(top, 0),
        Point(top, top),
        Point(0, top),
    ]

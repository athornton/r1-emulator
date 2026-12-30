"""Unit tests drawn from the worked examples in the manuals."""

import pytest

from r1_emulator.cpu import IL, IL_MOV, ML, ML_REPEAT, P2, Halt, Machine
from r1_emulator.devices import self_loading_tape
from r1_emulator.word import (
    float_value,
    float_word,
    from_octal,
    int_to_word,
    mant_to_int,
    short_to_word,
)


def run_program(
    origin: int, words: list[str], max_steps: int = 10_000, **setup: int
) -> Machine:
    m = Machine()
    m.load_words(origin, [from_octal(w) for w in words])
    for k, v in setup.items():
        setattr(m, k, v)
    m.start(origin)
    m.run(max_steps)
    return m


HALT = "01 00000 00 4000 00000"


def test_integer_modulo_example() -> None:
    # BMO VIII-3: "B1 IDV @B2, R->B3" leaves (B1) modulo (B2) in B3.
    m = Machine()
    m.b[1], m.b[2] = 47, 10
    m.load_words(
        0o100, [from_octal("41 13300 53 4004 00000"), from_octal(HALT)]
    )
    m.start(0o100)
    assert m.run() is Halt.HTR
    assert m.b[3] == 7
    assert mant_to_int(m.u) == 4


def test_repeat_mode_clear_example() -> None:
    # BMO IX-3: with (B1)=1, (B2)=200, I = 00 20001 62 4002 00777 in repeat
    # mode clears locations 1000..1177.
    m = Machine()
    for a in range(0o770, 0o1210):
        m.mem[a] = 0o123
    m.b[1], m.b[2] = 1, 0o200
    m.load_words(
        0o100,
        [
            from_octal("01 42002 00 4000 20000"),  # MLN: turn on mode light 2
            from_octal("00 20001 62 4002 00777"),
            from_octal(HALT),
        ],
    )
    m.start(0o100)
    assert m.run() is Halt.HTR
    assert all(m.mem[a] == 0 for a in range(0o1000, 0o1200))
    assert m.mem[0o777] == 0o123
    assert m.mem[0o1200] == 0o123
    assert not m.light_on(ML, ML_REPEAT)
    assert m.b[2] in (0, 0o77777)  # counted to (plus or minus) zero


def test_fixed_add_overflow_light() -> None:
    big = int_to_word((1 << 46) + 5)
    m = Machine()
    m.mem[0o200] = big
    m.load_words(
        0o100, [from_octal("01 10000 00 0000 00200"), from_octal(HALT)]
    )
    m.u = big
    m.start(0o100)
    m.run()
    assert m.light_on(IL, IL_MOV)


def test_integer_multiply() -> None:
    # "B1 IMP @3, U->B3" from the TREE listing: 3 * B1 -> B3.
    m = Machine()
    m.b[1] = 5
    m.load_words(
        0o100, [from_octal("41 10220 43 4000 00003"), from_octal(HALT)]
    )
    m.start(0o100)
    m.run()
    assert m.b[3] == 15


def test_floating_add_and_multiply() -> None:
    m = Machine()
    m.mem[0o200] = float_word(1.5)
    m.mem[0o201] = float_word(-0.25)
    m.load_words(
        0o100,
        [
            from_octal("01 21700 00 0000 00200"),  # CLA 200
            from_octal("01 10400 04 0000 00201"),  # FAD 201, U->T4
            from_octal("01 10600 05 0000 00200"),  # FMP 200, U->T5
            from_octal(HALT),
        ],
    )
    m.start(0o100)
    m.run()
    assert float_value(m.a[4]) == 1.25
    assert float_value(m.a[5]) == 1.875


def test_floating_subtract_equal_gives_approximate_zero() -> None:
    # BMO XI-5: difference of equal numbers has a -0 mantissa and an
    # exponent five less than the operands'.
    m = Machine()
    m.mem[0o200] = float_word(3.0)
    m.load_words(
        0o100,
        [
            from_octal("01 21700 00 0000 00200"),
            from_octal("01 10500 00 0000 00200"),
            from_octal(HALT),
        ],
    )
    m.start(0o100)
    m.run()
    assert m.u & ((1 << 48) - 1) == (1 << 48) - 1
    assert m.u >> 48 == 0o77 ^ 0o04  # exponent 1 - 5 = -4, ones' complement


def test_floating_multiply_zero_takes_twelve_shifts() -> None:
    # BMO XI-4: twelve normalisation shifts after a multiply (INFERRED for
    # a zero product, docs/isa.md).  GENIE floats integer 0 this way.
    m = Machine()
    m.mem[0o200] = from_octal("06 20000 00 0000 00000")  # 2^47 (<-TW47)
    m.mem[0o201] = float_word(2.5)
    m.load_words(
        0o100,
        [
            from_octal("01 53100 00 0000 00000"),  # 53100 -A with A = 0
            from_octal("01 10600 00 0000 00200"),  # FMP <-TW47
            from_octal("01 10400 04 0000 00201"),  # FAD 2.5, U->T4
            from_octal(HALT),
        ],
    )
    m.start(0o100)
    m.run()
    assert float_value(m.a[4]) == 2.5


def test_circular_left_shift_example() -> None:
    # BMO VIII-5: "T4 CRL @5, R->B1" with R zero sends the first five bits
    # of (T4) to B1.
    m = Machine()
    m.a[4] = 0b10110 << 49
    m.load_words(
        0o100, [from_octal("04 45066 51 4000 00005"), from_octal(HALT)]
    )
    m.start(0o100)
    m.run()
    assert m.b[1] == 0b10110


def test_double_mantissa_right_halves() -> None:
    # BMO VIII-5: "T7 DMR @1, U->T7" divides (T7) by two.
    m = Machine()
    m.a[7] = int_to_word(-200)
    m.load_words(
        0o100, [from_octal("07 44000 07 4000 00001"), from_octal(HALT)]
    )
    m.start(0o100)
    m.run()
    assert mant_to_int(m.a[7]) == -100


def test_symmetric_difference() -> None:
    m = Machine()
    m.mem[0o200] = 0o525252
    m.u = 0o777000
    m.load_words(
        0o100, [from_octal("01 53220 00 0000 00200"), from_octal(HALT)]
    )
    m.start(0o100)
    m.run()
    assert m.u == 0o777000 ^ 0o525252


def test_and() -> None:
    m = Machine()
    m.mem[0o200] = 0o525252
    m.u = 0o777000
    m.load_words(
        0o100, [from_octal("01 50314 00 0000 00200"), from_octal(HALT)]
    )
    m.start(0o100)
    m.run()
    assert m.u == 0o777000 & 0o525252


def test_self_loading_tape_boot() -> None:
    words = [int_to_word(k) for k in range(1, 6)]
    start = from_octal("00 01000 04 4000 00100")  # Z TRA START, U->T4
    m = Machine()
    m.reader.mount(self_loading_tape(0o100, [*words, start], start))
    m.load_paper_tape()
    assert m.run(1000) is Halt.HTR  # runs into the zero word after the program
    assert [m.mem[0o100 + k] for k in range(5)] == words
    assert m.cc == 0o101  # word 1 at START is an unconditional HTR


@pytest.mark.parametrize("read", ["60101", "60001"])  # RHX, RTR
def test_stop_code_ends_a_read_outside_repeat_mode(read: str) -> None:
    # docs/isa.md question 25: feeds and deletes are skipped, and a stop
    # code ends the order with U and R as they were.  INFERRED.
    m = Machine()
    m.load_words(
        0o100, [from_octal(f"01 {read} 00 4000 00200"), from_octal(HALT)]
    )
    m.reader.mount([0o100, 0o177, 0o127, 0o5])
    m.u, m.r = from_octal("77 00000 00 0000 00000"), 0o1234
    before = m.u, m.r
    m.start(0o100)
    assert m.run() is Halt.HTR
    assert m.reader.pos == 3
    assert (m.u, m.r) == before


def test_indirect_through_special_register_uses_15_bits() -> None:
    # CALL's and MAIN's returns are "TRA @*P2" (MT System, 1968).  Read as
    # a full word, a special register is sign-extended (BMO IX-6), which
    # for P2 >= 40000 would set IA and every BM bit in the indirect word.
    # As an indirect address it must give its plain 15 bits.  INFERRED.
    m = Machine()
    m.set_lights(P2, 0o57712)
    m.load_words(0o100, [from_octal("01 01000 00 4400 77774")])  # TRA @*P2
    m.load_words(0o57712, [from_octal(HALT)])
    m.start(0o100)
    assert m.run(100) is Halt.HTR
    assert m.cc == 0o57713


def test_fetch_from_special_register_is_still_sign_extended() -> None:
    m = Machine()
    m.set_lights(P2, 0o57712)
    m.load_words(
        0o100,
        [from_octal("01 21700 00 0000 77774"), from_octal(HALT)],  # CLA P2
    )
    m.start(0o100)
    m.run(100)
    assert m.u == short_to_word(0o57712)


def test_replace_address_keeps_rest_of_word() -> None:
    # AL68 p.8: RPA -- "Address portion of (U) replaces address portion
    # of word at location M".  This test uses the MT System's immediate form.
    # CALL's WRITE entry (MT System, 1968, 57703) puts its return address
    # into SAP2 with "21600-> -@SAP2".
    m = Machine()
    m.mem[0o57] = from_octal("00 00000 00 0000 00023")
    m.u = from_octal("00 00000 00 0000 01001")
    m.load_words(
        0o100,
        [from_octal("01 21601 00 5000 00057"), from_octal(HALT)],  # RPA -@57
    )
    m.start(0o100)
    m.run(100)
    assert m.mem[0o57] == from_octal("00 00000 00 0000 01001")


def test_replace_address_into_a_full_word() -> None:
    m = Machine()
    m.mem[0o200] = from_octal("12 34567 12 3456 71234")
    m.u = from_octal("77 77777 77 7777 54321")
    m.load_words(
        0o100,
        [from_octal("01 21601 00 4000 00200"), from_octal(HALT)],  # RPA @200
    )
    m.start(0o100)
    m.run(100)
    assert m.mem[0o200] == from_octal("12 34567 12 3456 54321")

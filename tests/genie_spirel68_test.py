"""Tests for the 1968 SPIREL layout (`Spirel1968`)."""

from __future__ import annotations

import pytest

from r1_emulator import isa
from r1_emulator.asm import assemble
from r1_emulator.cpu import Halt, Machine
from r1_emulator.era import Era
from r1_emulator.genie.blocks import unlink
from r1_emulator.genie.runtime67 import install67
from r1_emulator.spirel import (
    ACCUMULATOR_1968,
    ACTIVATE_STEX,
    B6_LIST,
    CHECK,
    DITTO,
    DITTO_BITS,
    LISTB6,
    LISTB6_LENGTH,
    READER_1968,
    SAVE_FRAME_1968,
    ST_SIZE_1968,
    STOP_1968,
    SYMBOL_TABLE,
    VALUE_TABLE,
    Spirel,
    Spirel1968,
    name_word,
    run_tape,
)
from r1_emulator.word import SHORT_MASK

_A_BIT = 1 << 26  # the a-bit of a codeword (SP68 p.7)
_CODE = 0o40000  # well above the blocks the layout takes


def program(source: str) -> list[int]:
    """Assemble a relocatable program; return its words from word 1."""
    return assemble(" ORG\n" + source + " END\n").block()


def tra_indirect(number: int) -> int:
    """``TRA *number``: transfer through the codeword at ``number``."""
    return isa.encode(setu=0, op=0o01000, aux=0, im=0, ia=1, bm=0, m=number)


def xcwd(s: Spirel1968, control: int) -> None:
    """Give XCWD (*126) a control word in T7, as a program does."""
    s.machine.a[7] = control
    assert s.call(0o126) is Halt.HTR


def test_layout() -> None:
    s = Spirel1968()
    m = s.machine
    assert m.era == Era.Y1968
    assert s.block(0o113)[1] == s.block(0o122)[1] == ST_SIZE_1968 == 0o400
    assert m.mem[0o117] == 0
    first, length = s.block(LISTB6)
    assert m.b[6] == first
    assert length == LISTB6_LENGTH == 0o200
    assert s.accumulator == ACCUMULATOR_1968 == 0o10
    # The base layout is untouched.
    base = Spirel()
    assert base.machine.b[6] == B6_LIST == 0o17600
    assert base.take(10) == 0o300 + 4  # after *126, *135, *136, *137


def test_load_program_with_prefix() -> None:
    s = Spirel1968()
    m = s.machine
    code = program(" CLA @7,U->T5\n TRA @PF\n")
    first = s.load_program(
        "PA",
        code,
        prefix=[name_word("LENGT", star=True), name_word("X")],
    )
    vt = s.lookup("PA")
    assert vt is not None
    cw = m.mem[vt]
    assert cw & SHORT_MASK == first  # SP68 p.8: f = F + 2
    assert cw >> 27 & 0o7777 == 0o7777 - 1  # -(k-1), k = 2
    assert cw >> 39 == 4
    assert s.block(vt) == (first - 2, 4)
    assert s.word_one(vt) == first
    lengt, x = s.lookup("LENGT"), s.lookup("X")
    assert lengt is not None
    assert x is not None
    assert m.mem[first - 2] == name_word("LENGT", star=True) | lengt
    assert m.mem[first - 1] == name_word("X") | x
    assert m.mem[first : first + 2] == code
    assert s.execute("PA", [0]) is Halt.HTR
    assert m.a[5] == 7


def test_load_program_without_prefix() -> None:
    """SP68 p.8: no cross references, initial index 0001, f = F."""
    s = Spirel1968()
    first = s.load_program("PB", [0, 0, 0])
    vt = s.lookup("PB")
    assert vt is not None
    cw = s.machine.mem[vt]
    assert cw >> 27 & 0o7777 == 1
    assert cw & SHORT_MASK == first
    assert s.block(vt) == (first, 3)


def test_load_program_refuses_1964_refs() -> None:
    s = Spirel1968()
    with pytest.raises(ValueError, match=r"SP68 p\.8"):
        s.load_program("PC", [0, name_word("XS")], refs=[(2, 1)])


def test_cc_relative_reference_word() -> None:
    """SP68 p.7-8, AL p.38: code reaches its reference word CC-relative."""
    s = Spirel1968()
    m = s.machine
    assembled = assemble(" ORG\nLENGT REF *LENGT\n TSR *LENGT\n OCT 0\n END\n")
    seen: list[int] = []

    def lengt(mm: Machine) -> None:
        seen.append(mm.b[7])
        mm.b[0] = mm.b[7]

    s.native(s.define("LENGT"), lengt)
    first = s.load_program(
        "PD", assembled.block(), prefix=[assembled.words[0]]
    )
    assert m.mem[first - 1] & SHORT_MASK == s.lookup("LENGT")
    m.start(first)
    assert m.run(100) is Halt.HTR  # the OCT 0 after the call
    assert seen == [first + 1]


def _frame_machine(s: Spirel1968) -> tuple[Machine, dict[str, int]]:
    """Set up SAVE, a clobber, UNSAVE and HTR at ``_CODE``."""
    m = s.machine
    m.load_words(_CODE, [tra_indirect(0o136), 0, tra_indirect(0o137), 0])
    seen: dict[str, int] = {}

    def clobber(mm: Machine) -> None:
        seen["b6"] = mm.b[6]
        mm.a[4:7] = [0, 0, 0]
        mm.b[1:6] = [0] * 5
        mm.b[7] = 0
        mm.tflags = 0b1010
        mm.b[0] = _CODE + 2

    m.native[_CODE + 1] = clobber
    return m, seen


def test_save_unsave_fixed_frame() -> None:
    s = Spirel1968()
    m, seen = _frame_machine(s)
    b = m.b[6]
    m.a[4:8] = [11, 22, 33, 44]
    m.b[1:6] = [1, 2, 3, 4, 5]
    m.b[7] = 0o1234
    m.r = (1 << 54) - 1  # -Z: all nine (SP68 p.89)
    m.start(_CODE)
    m.run(10)
    assert m.halt is Halt.HTR
    assert m.cc == _CODE + 4  # the HTR after UNSAVE: UNSAVE returns via P2
    assert seen["b6"] == b + SAVE_FRAME_1968 == b + 0o12
    assert m.mem[b + 9] == (1 << 54) - 1
    assert m.a[4:7] == [11, 22, 33]
    assert m.b[1:6] == [1, 2, 3, 4, 5]
    assert m.b[7] == 0o1234
    assert m.b[6] == b
    assert m.tflags == 0


def test_save_frame_is_fixed_for_one_register() -> None:
    s = Spirel1968()
    m, seen = _frame_machine(s)
    b = m.b[6]
    m.a[4] = 11
    m.r = 0o400  # T4 only
    m.start(_CODE)
    m.run(10)
    assert m.halt is Halt.HTR
    assert seen["b6"] == b + 0o12
    assert m.mem[b + 8] == 11  # T4's slot
    assert m.mem[b + 9] == 0o400
    assert m.a[4] == 11
    assert m.b[6] == b


def test_b6_list_overflow_stops_the_run() -> None:
    s = Spirel1968()
    m, _ = _frame_machine(s)
    first, length = s.block(LISTB6)
    m.b[6] = first + length - 1 - 5
    m.r = (1 << 54) - 1
    m.start(_CODE)
    assert m.run(10) is Halt.HANG
    assert m.halt_detail == "GENIE: SAVE: the B6-list (*112) is full"


def test_run_tape_executes_by_name_and_stops() -> None:
    s = Spirel1968()
    m = s.machine
    s.load_program("PA", program(" CLA @7,U->T5\n TRA @PF\n"))
    m.reader.mount(run_tape("PA"))
    m.start(READER_1968)
    assert m.run(100_000) is Halt.HTR
    assert m.a[5] == 7
    assert m.mem[0o135] == m.mem[0o154]
    assert m.b[7] == READER_1968  # the program returned to 21
    assert m.cc == STOP_1968 + 1  # and the reader stopped at 22
    assert m.halt_detail == ""


def test_xcwd_activates_stex_by_tsr() -> None:
    s = Spirel1968()
    m = s.machine
    assert m.mem[0o135] != m.mem[0o154]
    xcwd(s, ACTIVATE_STEX)
    assert m.mem[0o135] == m.mem[0o154]
    assert m.mem[0o102] == 0o57400  # LASTEX on 24K, SP68 p.102
    before = list(m.mem[0o100:0o160])
    xcwd(s, ACTIVATE_STEX)
    assert list(m.mem[0o100:0o160]) == before


def test_xcwd_0120_equals_0220() -> None:
    s = Spirel1968()
    m = s.machine
    xcwd(s, ACTIVATE_STEX)
    xcwd(s, 0o00005_0120_0002_00241)
    xcwd(s, 0o00005_0220_0000_00242)
    low, high = m.mem[0o101], m.mem[0o102]
    for at in (0o241, 0o242):
        cw = m.mem[at]
        assert cw >> 39 == 5
        assert cw >> 27 & 0o7777 == 1
        assert cw >> 15 & 0o7777 == 0o0002  # B1, no a-bit, no *
        first, length = s.block(at)
        assert (first, length) == ((cw & SHORT_MASK) + 1, 5)
        assert low <= first
        assert first + length <= high
        assert m.mem[first - 1] == at  # STEX's back-reference
        assert m.mem[first : first + 5] == [0] * 5
    assert m.mem[0o241] & ~SHORT_MASK == m.mem[0o242] & ~SHORT_MASK


def test_xcwd_1150_appends_row_codewords() -> None:
    s = Spirel1968()
    m = s.machine
    xcwd(s, ACTIVATE_STEX)
    m.mem[0o241] = 0
    xcwd(s, 0o00002_0120_4402_00241)  # primary block: a-bit, *, B1
    old_primary = s.block(0o241)[0]
    for i in range(2):
        xcwd(s, 0o00003_0120_0004_00000 | old_primary + i)  # rows, B2
    rows = [m.mem[old_primary + i] for i in range(2)]
    row_blocks = [s.block(old_primary + i) for i in range(2)]
    m.mem[row_blocks[1][0] + 2] = 0o1234  # element (2, 3)
    inactive = m.mem[0o100] >> 39
    xcwd(s, 0o00001_1150_0000_00241)
    cw = m.mem[0o241]
    primary, length = s.block(0o241)
    assert length == 3
    assert cw & _A_BIT
    assert cw >> 15 & 0o777 == 0o402  # * and B1 kept
    assert m.mem[primary - 1] == 0o241
    assert m.mem[primary : primary + 2] == rows
    assert m.mem[primary + 2] == 0
    for i, (first, n) in enumerate(row_blocks):
        assert s.block(primary + i) == (first, n)
        assert m.mem[first - 1] == primary + i  # back-reference moved
    assert m.mem[row_blocks[1][0] + 2] == 0o1234
    # The new primary block (4 words with its header) was taken and the
    # old one (3) freed (SP68 p.33).
    assert m.mem[0o100] >> 39 == inactive - 4 + 3


def test_xcwd_other_control_words_halt() -> None:
    # Milestone 3, Task 2: a GENIE: halt, not a Python exception.
    s = Spirel1968()
    s.machine.a[7] = 0o00001_7777_0000_00000
    assert s.call(0o126) is Halt.HANG
    assert s.machine.halt_detail.startswith("GENIE: XCWD:")


def test_check_halts() -> None:
    s = Spirel1968()
    assert s.call(CHECK) is Halt.HANG
    assert s.machine.halt_detail == "GENIE: CHECK not implemented"


def test_stand_in_names() -> None:
    s = Spirel1968()
    names = s.stand_in_names()
    assert set(names) == {
        "20",
        "21",
        "*126",
        "*135",
        "*136",
        "*137",
        "*170",
        "*171",
        "*174",
        "loader",
        "trampoline",
    }
    assert all(names.values())


# ------------------------------------- milestone 3, Task 12: dittos


def _ditto_program(*names: str) -> tuple[list[int], list[int]]:
    """Assemble a program whose prefix is a REF for each of NAMES (``"``
    for ditto, labelled ``Dk``) and whose code loads T6 through the
    ditto word at D3, then halts; return (prefix, code).
    """
    refs = "".join(
        f"D{k} REF {DITTO}\n" if n == '"' else f" REF {n}\n"
        for k, n in enumerate(names)
    )
    assembled = assemble(f" ORG\n{refs} CLA *D3,U->T6\n OCT 0\n END\n")
    k = len(names)
    return [assembled.words[j] for j in range(1 - k, 1)], assembled.block()


def test_two_complex_externals_link_their_own_dittos() -> None:
    # Review Focus 2; planner's call 95: a ditto word links to the entry
    # after the one the word before it links to (1967 p.80; SP68 p.48).
    s = Spirel1968()
    m = s.machine
    a = s.define_pair("A")
    s.define("X")  # A and B are not neighbours in ST
    prefix, code = _ditto_program("A", '"', "B", '"')
    first = s.load_program("PE", code, prefix=prefix)
    b = s.lookup("B")
    assert b is not None
    assert b != a
    linked = [w & SHORT_MASK for w in m.mem[first - 4 : first]]
    assert linked == [a, a + 1, b, b + 1]
    assert linked[3] != linked[1]  # B's ditto is not A's
    # Each name has its ditto after it in ST (SP68 p.48).
    st, vt = s.block(SYMBOL_TABLE)[0], s.block(VALUE_TABLE)[0]
    assert m.mem[st + b + 1 - vt] == DITTO_BITS
    assert m.mem[st + a + 1 - vt] == DITTO_BITS
    # The names stay in the words: the ditto words are both ditto's.
    assert [w & ~SHORT_MASK for w in m.mem[first - 4 : first]] == [
        name_word("A"),
        DITTO_BITS,
        name_word("B"),
        DITTO_BITS,
    ]
    # The code reads B's imaginary part through its ditto word.
    m.mem[a + 1], m.mem[b + 1] = 0o111, 0o222
    m.start(first)
    assert m.run(100) is Halt.HTR
    assert m.a[6] == 0o222
    # PUNCH of a block gives the ditto words back as ditto (call 95).
    assert unlink(s, m.mem[first - 1]) == DITTO_BITS


def test_define_pair_keeps_its_pair() -> None:
    s = Spirel1968()
    a = s.define_pair("A")
    assert s.define_pair("A") == a
    assert s.lookup("A") == a
    s.define("Y")
    with pytest.raises(ValueError, match=r"Y is in the Symbol Table without"):
        s.define_pair("Y")
    prefix, code = _ditto_program("Y", '"', "B", '"')
    with pytest.raises(ValueError, match=r"Y is in the Symbol Table without"):
        s.load_program("PF", code, prefix=prefix)


@pytest.mark.parametrize(
    "names",
    [('"', "A", "B", '"'), ("A", "B", '"', '"')],
    ids=["first", "after-a-ditto"],
)
def test_ditto_without_name_is_a_load_error(names: tuple[str, ...]) -> None:
    s = Spirel1968()
    prefix, code = _ditto_program(*names)
    with pytest.raises(
        ValueError, match="a ditto reference word with no name before it"
    ):
        s.load_program("PG", code, prefix=prefix)


def test_cmplx_and_cstar_are_pairs() -> None:
    # LIB67 p.16; 1967 p.80, p.87; planner's call 95.
    s = Spirel1968()
    install67(s)
    m = s.machine
    st, vt = s.block(SYMBOL_TABLE)[0], s.block(VALUE_TABLE)[0]
    for name in ("CMPLX", "CSTAR"):
        at = s.lookup(name)
        assert at is not None, name
        assert m.mem[st + at - vt] == name_word(name)
        assert m.mem[st + at + 1 - vt] == DITTO_BITS, name
        assert m.mem[at] == m.mem[at + 1] == 0
        assert s.define_pair(name) == at

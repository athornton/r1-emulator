"""Run the Rice Magnetic Tape System (1966-68) end to end.

MARK writes a system tape on unit 2, CALL and MAIN write and read blocks
of it, and BOOT reads CALL back from it, following the 1967 *Magnetic
Tape* manual.  See programs/mt-*.md for what each program does and for
the tape layout checked here.
"""

from __future__ import annotations

import copy
import functools
from pathlib import Path

import pytest

from r1_emulator import octfile
from r1_emulator.cpu import IL, SL, Halt, Machine, X
from r1_emulator.devices import MagTape, Marker, TapeWord, self_loading_tape
from r1_emulator.word import WORD_MASK, from_octal, int_to_word, mant_to_int

PROGRAMS = Path(__file__).parent.parent / "programs"

UNIT = 2  # the transcribed programs are the unit 2 copies (MTU EQU 200)
ARROW = 0o57402  # MAIN's arrow display word
BLKNO = 0o57673  # MAIN's block number word
NEXBLK, NEXEND = 0o57403, 0o57674  # MAIN's current sub-block bounds
CHECK = 0o57507  # CKSUM's order whose address CKSUM sets (RWT CHECK)
READ_HALT = 0o57576  # MAIN's read halt, HTR GO
BLOCK_COUNT = 0o57351  # MARK: B1 IF(POS)SKP @HIBLK,B1+1
SPIREL_ENTRY = 0o23  # SAP2 at MARK time: where a read of a MARK block goes
HTR = from_octal("01 00000 00 4000 00000")
SAVE_AREA = range(0o40, 0o66)  # CALL's register save area
SUB_BLOCKS = [
    (0o376, 0o10, 0o7777),
    (0o375, 0o10000, 0o17777),
    (0o374, 0o20000, 0o27777),
    (0o373, 0o30000, 0o37777),
    (0o372, 0o40000, 0o47777),
    (0o371, 0o50000, 0o57377),
]
SYSTEM_ITEMS = 1 + 0o300 + 1 + 0o70 + 1  # 201, MAIN, 377, CALL, block no.
BLOCK_ITEMS = 24599  # items per block on tape (mt-mark.md)
STEPS = 5_000_000


def self_load(m: Machine, name: str) -> Halt:
    """Self-load programs/{name}.oct; its last word is the start order."""
    origin, ws = octfile.contiguous(octfile.load(PROGRAMS / f"{name}.oct"))
    m.reader.mount(self_loading_tape(origin, ws[:-1], ws[-1]))
    m.load_paper_tape()
    return m.run(10_000)


def pattern(a: int) -> int:
    """Return a recognisable word for address a."""
    return (a * 0o1234567 ^ a << 36 ^ a << 21) & WORD_MASK


def expected_memory(a: int) -> tuple[int, int]:
    if a == SPIREL_ENTRY:
        return HTR | SPIREL_ENTRY, 0
    return pattern(a), a % 4


def fill_memory(m: Machine) -> None:
    """Memory 10-57277 as a system to be written.  At 23, SPIREL's entry,
    an HTR stands in for SPIREL.
    """
    for a in range(0o10, 0o57300):
        m.mem[a], m.tags[a] = expected_memory(a)


B_REGISTERS = [0o11, 0o22, 0o33, 0o44, 0o55, 0o66]


def set_registers(m: Machine) -> None:
    """Set registers as SPIREL might leave them, for MARK's SAVE to keep."""
    m.r = int_to_word(0o1111)
    for k, v in enumerate(B_REGISTERS, start=1):
        m.b[k] = v
    m.a[4], m.a[5], m.a[6] = (int_to_word(n) for n in (4, 5, 6))
    m.set_lights(X, 0o7)


def at_halt(m: Machine, address: int) -> bool:
    """Tell whether the machine stopped at the HTR at ``address``."""
    return m.halt is Halt.HTR and m.cc == address + 1


def tape_word(item: Marker | TapeWord) -> TapeWord:
    assert isinstance(item, TapeWord)
    return item


@functools.cache
def _marked(blocks: int) -> tuple[Machine, MagTape, dict[int, TapeWord]]:
    m = Machine()
    fill_memory(m)
    tape = MagTape()
    m.mount_mag_tape(UNIT, tape)
    # The 1967 manual self-loads CALL, MAIN, MARK.  With self_loading_tape
    # MAIN's start word (HTR Z, listed at 57700) is stored at 57700 and
    # 57701, over CALL's two entries, so MAIN is loaded first here.
    assert self_load(m, "mt-main") is Halt.HTR
    assert self_load(m, "mt-call") is Halt.HTR
    assert self_load(m, "mt-mark") is Halt.HTR
    assert m.u == HTR | 0o57300  # the manual: it stops with (I) = HTR 57300
    m.mem[BLOCK_COUNT] = m.mem[BLOCK_COUNT] & ~0o77777 | blocks
    set_registers(m)
    system = {
        a: TapeWord(m.mem[a], m.tags[a]) for a in range(0o57300, 0o60000)
    }
    m.press_continue()
    m.run(STEPS)
    return m, tape, system


def marked_tape(blocks: int) -> tuple[Machine, MagTape]:
    """Return a machine that has run MARK for ``blocks`` blocks on unit 2.

    MARK is run once per block count; each call gets its own copy.
    """
    m, tape, _ = copy.deepcopy(_marked(blocks))
    m.mount_mag_tape(UNIT, tape)
    return m, tape


def at_read_arrow(m: Machine, block: int) -> bool:
    """MAIN's manual-READ halt: arrow in U, the block number in IL."""
    return (
        at_halt(m, READ_HALT) and m.u == m.mem[ARROW] and m.lights(IL) == block
    )


def memory(m: Machine, lo: int = 0o10, hi: int = 0o57377) -> list:
    return [(m.mem[a], m.tags[a]) for a in range(lo, hi + 1)]


def clear_memory(m: Machine, lo: int = 0o10, hi: int = 0o57377) -> None:
    for a in range(lo, hi + 1):
        m.mem[a] = m.tags[a] = 0


CALLER = 0o1000
RETURN_READ = CALLER + 2
RETURN_WRITE = CALLER + 3


def programmed_write(m: Machine, block: int) -> Halt:
    """Do the manual's programmed WRITE: set (T7), TRA 57701, then the
    return after read and the return after write.
    """
    m.load_words(
        CALLER,
        [
            from_octal("01 50470 00 4000 00000") | block,  # LT7 @block
            from_octal("01 01000 00 4000 57701"),  # TRA 57701
            HTR | 1,  # return after read
            HTR | 2,  # return after write
        ],
    )
    m.start(CALLER)
    return m.run(STEPS)


def t7(m: Machine) -> int:
    return mant_to_int(m.a[7])


def in_spirel(blocks: int = 2) -> tuple[Machine, MagTape]:
    """MARK, then CONTINUE with SL = 0, as the operator would: MAIN reads
    the block shown in IL, whose save area (written by MARK) returns to 23,
    where SPIREL would be running.
    """
    m, tape = marked_tape(blocks)
    m.press_continue()
    m.run(STEPS)
    assert at_halt(m, SPIREL_ENTRY)
    return m, tape


# --- MARK -------------------------------------------------------------------


def test_mark_halts_as_for_manual_read() -> None:
    m, _tape = marked_tape(2)
    # CALL read block 2's copy of MAIN, which knows it is block 2.
    assert at_read_arrow(m, 2)
    assert m.b[1] == 3  # one past the last block written


def test_mark_layout() -> None:
    """The layout recorded in mt-mark.md: for each block n, 201, MAIN with
    BLKNO = n, 377, CALL (70 words from 57700), marker n, then six
    sub-blocks under 376-371, each its words, a checksum and four 330s.
    No 370 and no leader.
    """
    _, tape, system = _marked(2)
    assert len(tape.items) == 2 * BLOCK_ITEMS
    for n in (1, 2):
        block = tape.items[(n - 1) * BLOCK_ITEMS : n * BLOCK_ITEMS]
        main = [system[a] for a in range(0o57400, 0o57700)]
        main[BLKNO - 0o57400] = TapeWord(n)
        for a in (NEXBLK, CHECK, NEXEND):  # MAIN's working words
            main[a - 0o57400] = tape_word(block[1 + a - 0o57400])
        call = [system[a] for a in range(0o57700, 0o57770)]
        assert block[:SYSTEM_ITEMS] == [
            Marker(0o201),
            *main,
            Marker(0o377),
            *call,
            Marker(n),
        ]
        k = SYSTEM_ITEMS
        for marker, lo, hi in SUB_BLOCKS:
            assert block[k] == Marker(marker)
            data = block[k + 1 : k + 1 + hi - lo + 1]
            want = [TapeWord(*expected_memory(a)) for a in range(lo, hi + 1)]
            if lo == 0o10:  # the save area holds MARK's registers
                for a in SAVE_AREA:
                    want[a - lo] = tape_word(data[a - lo])
            if hi == 0o57377:  # MARK itself, and the words above it
                for a in range(0o57300, 0o57400):
                    want[a - lo] = system[a]
            assert data == want, (n, oct(marker))
            k += 1 + hi - lo + 1
            assert isinstance(block[k], TapeWord)  # the checksum
            assert block[k + 1 : k + 5] == [Marker(0o330)] * 4
            k += 5
        assert k == BLOCK_ITEMS
    # The save area on tape: the registers at MARK time, SAP2 = 23, SU = 0.
    save = tape.items[SYSTEM_ITEMS + 1 - 0o10 :]
    assert tape_word(save[0o40]).word == int_to_word(0o1111)  # R
    assert [tape_word(save[a]).word for a in range(0o41, 0o47)] == B_REGISTERS
    assert [tape_word(save[a]).word for a in (0o60, 0o61, 0o62)] == [
        int_to_word(n) for n in (4, 5, 6)
    ]
    assert tape_word(save[0o57]).word == SPIREL_ENTRY
    assert tape_word(save[0o65]).word == 0


# --- CALL and MAIN ----------------------------------------------------------


def test_manual_read_after_mark_goes_to_spirel() -> None:
    """CONTINUE with SL = 0 reads the block shown in IL.  The block's save
    area, written by MARK, returns to 23 (SPIREL's entry).
    """
    m, _tape = marked_tape(2)
    clear_memory(m)
    m.press_continue()
    m.run(STEPS)
    assert at_halt(m, SPIREL_ENTRY)
    assert all(
        memory(m, a, a)[0] == expected_memory(a)
        for a in range(0o10, 0o57300)
        if a not in SAVE_AREA
    )
    assert m.b[1:7] == B_REGISTERS  # restored from block 2


def test_programmed_write_and_read() -> None:
    m, _tape = in_spirel()
    assert programmed_write(m, 2) is Halt.HTR
    assert at_halt(m, RETURN_WRITE)
    assert t7(m) == 0
    assert m.b[1:7] == B_REGISTERS  # all registers but T7 restored
    written = memory(m)

    clear_memory(m)
    m.a[7] = int_to_word(2)
    m.start(0o57700)  # programmed READ of block 2
    m.run(STEPS)
    # The manual: control goes to the first order beyond the TRA to 57701.
    assert at_halt(m, RETURN_READ)
    assert t7(m) == 0
    assert memory(m) == written
    assert m.b[1:7] == B_REGISTERS


def test_programmed_write_bad_block() -> None:
    m, tape = in_spirel()
    before = list(tape.items)
    assert programmed_write(m, 0o77) is Halt.HTR
    assert at_halt(m, RETURN_WRITE)
    assert m.a[7] == int_to_word(-1)
    assert tape.items == before


def test_manual_read_arrow_halt() -> None:
    m, tape = marked_tape(2)
    m.a[7] = int_to_word(0)
    m.load_words(CALLER, [from_octal("01 01000 00 4000 57700")])  # TRA 57700
    m.start(CALLER)
    m.run(STEPS)
    assert at_read_arrow(m, 2)
    # Read block 1 instead of the block shown.
    clear_memory(m, 0o10, 0o57277)
    m.set_lights(SL, 1)
    m.press_continue()
    m.run(STEPS)
    assert at_halt(m, SPIREL_ENTRY)
    assert m.mem[BLKNO] == 1
    assert all(
        memory(m, a, a)[0] == expected_memory(a)
        for a in range(0o10, 0o57300)
        if a not in SAVE_AREA
    )
    # The tape is left just after block 1's last sub-block.
    assert tape.position == BLOCK_ITEMS - 4


@pytest.mark.xfail(
    strict=True,
    reason="CALL's SAVE stores B4 widened (bits 7-39 = bit 40, BMO VII-5) "
    "and MAIN's RESTOR loads it with SB4 @*SAB4; for B4 >= 40000 the "
    "stored word has IA and every BM bit set, so the indirect goes astray. "
    "Open question 20 in docs/isa.md: no source says how the hardware "
    "avoided this.",
)
def test_programmed_write_keeps_b_register_above_40000() -> None:
    m, _tape = in_spirel()
    m.b[4] = 0o57400
    programmed_write(m, 2)
    assert at_halt(m, RETURN_WRITE)
    assert m.b[4] == 0o57400


# --- BOOT -------------------------------------------------------------------


def test_boot_finds_call() -> None:
    m, tape = in_spirel()
    assert programmed_write(m, 2) is Halt.HTR
    assert t7(m) == 0
    clear_memory(m, 0o57400, 0o57777)
    # LOAD the BOOT paper tape: it searches back to 377, reads CALL into
    # 57700, and CALL reads MAIN and halts as for a manual READ.
    origin, ws = octfile.contiguous(octfile.load(PROGRAMS / "mt-boot.oct"))
    m.reader.mount(self_loading_tape(origin, ws[:-1], ws[-1]))
    m.load_paper_tape()
    m.run(STEPS)
    assert at_read_arrow(m, 2)
    call = [
        tape_word(item).word
        for item in tape.items[BLOCK_ITEMS + 0o302 :][:0o70]
    ]
    assert [m.mem[a] for a in range(0o57700, 0o57770)] == call


@pytest.mark.slow
def test_mark_full_tape() -> None:
    m, tape = marked_tape(0o40)
    assert at_read_arrow(m, 0o40)
    assert len(tape.items) == 0o40 * BLOCK_ITEMS
    numbers = [v for _, v in tape.markers() if 1 <= v <= 0o40]
    assert numbers == list(range(1, 0o41))

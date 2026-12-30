"""Run the hardware test programs transcribed from the Operating notes.

Each test checks the behaviour the notes describe for a correct machine
(see programs/<name>.md).  Runs over a few seconds are marked ``slow``;
``uv run pytest -m slow`` runs them.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from r1_emulator import octfile
from r1_emulator.cpu import (
    P2,
    SL,
    SPECIAL_BASE,
    Halt,
    Machine,
    Switch,
    X,
    light,
)
from r1_emulator.devices import self_loading_tape
from r1_emulator.era import Era
from r1_emulator.word import bits, from_octal

PROGRAMS = Path(__file__).parent.parent / "programs"


def words(name: str) -> tuple[int, list[int]]:
    return octfile.contiguous(octfile.load(PROGRAMS / f"{name}.oct"))


def boot(name: str, era: Era | None = None) -> Machine:
    """Load a program from a self-loading tape built from its words."""
    origin, ws = words(name)
    m = Machine(era=era)
    m.reader.mount(self_loading_tape(origin, ws[:-1], ws[-1]))
    m.load_paper_tape()
    return m


def read_test_tape(m: Machine, run: Callable[[Machine], object]) -> int:
    """Run the READER TEST's read loop to the end of the tape.

    Each stop code halts it at 122 (see programs/reader-test-1964.md), and
    CONTINUE reads on.  Returns the number of those halts.
    """
    run(m)
    halts = 0
    while m.halt is Halt.HTR:
        halts += 1
        m.press_continue()
        run(m)
    return halts


def at(name: str, start: int) -> Machine:
    """Put a program straight into memory and start it at ``start``."""
    origin, ws = words(name)
    m = Machine()
    m.load_words(origin, ws)
    m.start(start)
    return m


def run_boot(name: str, steps: int, era: Era | None = None) -> Machine:
    m = boot(name, era)
    m.run(steps)
    return m


# --- programs that loop for ever on a correct machine -----------------------

LOOPING = [
    f"a-gating-1961-{n:02d}" for n in [*range(1, 15), 16, 17, 18, 19]
] + [f"a-gating-1968-{n:02d}" for n in range(1, 18)]


@pytest.mark.parametrize("name", LOOPING)
def test_a_gating_loops(name: str) -> None:
    m = run_boot(name, 30_000)
    assert m.halt is Halt.STEP_LIMIT
    assert not m.typewriter
    assert not m.printer.lines


# Programs 22-43 count a register through 77777 (one pass), 44-57 through
# two passes, then stop at the comparison HTR (CC = 10).
@pytest.mark.parametrize("n", range(22, 58))
def test_a_gating_counts(n: int) -> None:
    m = run_boot(f"a-gating-1961-{n:02d}", 200_000)
    assert m.halt is Halt.HTR
    assert m.cc == 0o10


def test_a_gating_20_needs_1961_machine() -> None:
    """Program 20 obeys a full order stored at 77777 (era 1961).

    On the BMO machine 77777 is the 15-bit FT, so it halts at once. On the
    1961 machine it counts once, returns through 77777 to 4, then stores
    the count (77777) there and stops at it on the next arrival.
    """
    m = run_boot("a-gating-1961-20", 200_000)
    assert m.halt is Halt.HTR
    assert m.steps < 70_000
    old = run_boot("a-gating-1961-20", 200_000, era=Era.Y1961)
    assert old.halt is Halt.HTR
    assert old.steps > 2 * 0o77770
    assert old.mem[0o77777] == 0o77777
    assert not old.typewriter


# Programs 36-39 count "X" (36, 37) and "P2" (38, 39) at 77774 and 77775.
@pytest.mark.parametrize(
    ("n", "era", "counted"),
    [
        (36, Era.Y1961, X),
        (37, Era.Y1961, X),
        (38, Era.Y1961, P2),
        (39, Era.Y1961, P2),
        (36, None, P2),
        (37, None, P2),
        (38, None, X),
        (39, None, X),
    ],
)
def test_a_gating_counts_x_and_p2(
    n: int, era: Era | None, counted: int
) -> None:
    m = run_boot(f"a-gating-1961-{n:02d}", 200_000, era=era)
    assert m.halt is Halt.HTR
    assert m.special[counted - SPECIAL_BASE] == m.b[1] == 0o77777


def test_class0_test_types_nothing() -> None:
    m = run_boot("class0-test", 200_000)
    assert m.halt is Halt.STEP_LIMIT
    assert not m.typewriter


def test_tag_test_types_nothing() -> None:
    m = run_boot("tag-test-1964", 100)
    assert m.halt is Halt.HTR  # start word HTR 20
    assert m.cc == 2  # obeyed from U (address 1)
    m.press_continue()
    assert m.run(200_000) is Halt.STEP_LIMIT
    assert not m.typewriter


def test_float_range_test_passes() -> None:
    """Every test passes until the EOV trap at the top of the range.

    B1 counts tests and B3 passed tests; a failure repeats the test with
    only B1 counting.  The trap (to 14, then back to 15) comes in the first
    cycle with T4's exponent at 31, where the two low parts' sum overflows:
    cycle 3366, before the 3476 that the exponent range alone allows.
    """
    m = at("float-range-test", 0o15)
    m.step()
    while m.cc != 0o15 and m.steps < 50_000:
        m.step()
    assert m.cc == 0o15
    assert m.b[3] == 3366
    assert m.b[1] == m.b[3] + 1


def test_integer_divide_test_passes() -> None:
    m = at("integer-divide-test", 0o30)
    m.run(200_000)
    assert m.halt is Halt.STEP_LIMIT
    assert m.b[2] == 0
    assert m.b[1] > 0


def test_addressing_test_halts_at_start() -> None:
    m = run_boot("addressing-test-1962", 200_000)
    assert m.halt is Halt.HTR
    assert m.cc == 0o33
    assert not m.typewriter


def test_count_m_field4() -> None:
    for name in ["count-m-field4-1961", "count-m-field4-b6-1961"]:
        m = run_boot(name, 100_000)
        assert m.halt is Halt.HTR
        assert m.cc == 0o10
        assert m.u == (1 << 48) - 1  # mantissa all ones


def test_ampex_worst_pattern_halts_for_setup() -> None:
    m = boot("ampex-worst-pattern")
    m.run(1000)
    assert m.halt is Halt.HTR
    assert m.cc == 0o50001


def test_tree() -> None:
    m = boot("tree")
    m.run(1000)
    assert m.halt is Halt.HTR
    assert m.cc == 0o101


# --- programs checked against recorded output -------------------------------

SHIFT_SPILL = {
    0o45011: (0o000000000111111111, 0o000000000777777777),
    0o45012: (0o000000000111111111, 0o777777777000000000),
    0o45015: (0o000000000111111111, 0o111111111777777777),
    0o45016: (0o000000000111111111, 0o777777777444444444),
    0o45021: (0o111111111000000000, 0o000000000777777777),
    0o45022: (0o111111111000000000, 0o777777777000000000),
    0o45025: (0o111111111000000000, 0o444444444777777777),
    0o45026: (0o111111111000000000, 0o777777777111111111),
    0o45051: (0o777777777111111111, 0o000000000777777777),
    0o45052: (0o777777777111111111, 0o777777777000000000),
    0o45055: (0o777777777111111111, 0o111111111777777777),
    0o45056: (0o777777777111111111, 0o777777777444444444),
    0o45061: (0o111111111777777777, 0o000000000777777777),
    0o45062: (0o111111111777777777, 0o777777777000000000),
    0o45065: (0o111111111777777777, 0o444444444777777777),
    0o45066: (0o111111111777777777, 0o777777777111111111),
}


def test_shift_spill_matches_trace() -> None:
    """Page 61 trace: (U, R) after each logical shift."""
    m = at("shift-spill-test", 0o2276)
    seen = {}
    while m.halt is Halt.RUNNING and m.steps < 1000:
        op = bits(m.read(m.cc), 7, 21)  # the OP field
        m.step()
        if op in SHIFT_SPILL:
            seen[op] = (m.u, m.r)
    assert seen == SHIFT_SPILL


def test_class5_printer_first_line() -> None:
    m = boot("class5-printer-1961")
    m.run(20_000)
    assert m.printer.lines
    line = m.printer.lines[0]
    assert line[:44].strip() == ""
    assert line[44:54] == "0123456789"
    assert len(line) == 108


# Versions 2-5 of the class 5 test, options (A) SL4 and SL5 off, (B) SL4 on,
# (C) SL5 on.  The extract tests (page 35) leave the same row word in U and
# R, so "left and right sides of the page are identical"; the others print
# the version 1 diagonal.
CLASS5_EXTRACT = {(3, "A"), (3, "C")} | {(v, o) for v in (4, 5) for o in "ABC"}
CLASS5_OPTIONS = {"A": 0, "B": light(4), "C": light(5)}


@pytest.mark.parametrize("option", "ABC")
@pytest.mark.parametrize("version", [2, 3, 4, 5])
def test_class5_printer_versions(version: int, option: str) -> None:
    m = boot(f"class5-printer-1961-v{version}")
    m.set_lights(SL, CLASS5_OPTIONS[option] | 1)  # SL15: shift left by 1
    m.run(60_000)
    assert m.halt is Halt.STEP_LIMIT
    first, *rest = m.printer.lines[:4]
    assert first[:44].strip() == ""
    assert first[44:54] == "0123456789"
    assert len(rest) == 3
    for line in rest:
        if (version, option) in CLASS5_EXTRACT:
            assert len(line) == 108
            assert line[:54] == line[54:]
    if (version, option) not in CLASS5_EXTRACT:
        for k, line in enumerate(rest, start=1):
            assert line.rstrip() == first[k:].rstrip()


def test_reader_test_reads_its_own_tape() -> None:
    m = boot("reader-test-1964")
    m.run(100_000)
    assert m.halt is Halt.TAPE_EMPTY  # punched the test tape, waits at 121
    frames = list(m.punch.frames)
    m.reader.mount(frames)
    m.start(0o120)
    # Each block has 64 frames of leader and one more after the codes.
    assert read_test_tape(m, lambda m: m.run(200_000)) == 3 * 65
    assert m.halt is Halt.TAPE_EMPTY
    assert m.reader.pos == len(frames)
    assert not m.printer.lines


def test_reader_test_reports_a_bad_frame() -> None:
    m = boot("reader-test-1964")
    m.run(100_000)
    frames = list(m.punch.frames)
    k = frames.index(0o06, 20)
    frames[k] = 0o07
    m.reader.mount(frames)
    m.start(0o120)
    assert read_test_tape(m, lambda m: m.run(200_000)) == 3 * 65
    assert m.halt is Halt.TAPE_EMPTY
    assert len(m.printer.lines) == 1
    assert m.printer.lines[0].startswith("ERROR ERROR")


def discriminator_lines(n: int) -> list[str]:
    m = boot("discriminator-test-1964")
    while len(m.printer.lines) < n and m.halt in (
        Halt.RUNNING,
        Halt.STEP_LIMIT,
    ):
        m.halt = Halt.RUNNING
        m.run(10_000)
    return m.printer.lines[:n]


def test_discriminator_matches_printout() -> None:
    """Columns 55-108 of the 2/15/64 printout (pages 48-49).

    Columns 1-54 of the scan show marks from a faulty machine, and lines
    86-123 a pass count set from the sense lights; neither is compared.
    """
    expected = (
        (PROGRAMS / "discriminator-test-1964.expected.txt")
        .read_text()
        .splitlines()
    )
    got = discriminator_lines(30)
    assert got[0] == expected[0]  # header: every column prints its code
    assert got[1] == ""
    for g, e in zip(got[2:], expected[2:30], strict=True):
        assert g[:54].strip() == ""
        assert g[54:].rstrip() == e[54:].rstrip()


@pytest.mark.slow
def test_discriminator_full_printout() -> None:
    expected = (
        (PROGRAMS / "discriminator-test-1964.expected.txt")
        .read_text()
        .splitlines()
    )
    got = discriminator_lines(len(expected))
    for k, (g, e) in enumerate(zip(got, expected, strict=True)):
        if k > 1:
            assert g[:54].strip() == ""
        if not 86 <= k <= 123:
            assert g[54:].rstrip() == e[54:].rstrip(), k


@pytest.mark.slow
def test_write_read_around() -> None:
    m = boot("write-read-around-1962")
    m.run(3_000_000)
    assert m.halt is Halt.HTR
    assert m.cc == 0o177
    heads = [k for k, line in enumerate(m.printer.lines) if line.strip()]
    assert [m.printer.lines[k].split()[0] for k in heads] == [
        "1111",
        "2222",
        "3333",
        "4444",
    ]
    # 7, 7, 5 and 5 blank pass lines, plus one line for each SP4/SP6 order
    # before headings 2-4 (spacing is modelled as a single line).
    assert heads == [0, 9, 18, 25]
    assert len(m.printer.lines) == 31


# --- the 1961 adder test -----------------------------------------------------

# Word 30 of the second tape as typed, and with the U->R store that word 17
# (its twin in the +1 half) has.  See programs/adder-test-1961.md.
ADDER_WORD_30 = 0o060120000400000010
ADDER_WORD_30_FIXED = 0o060120002400000010


def adder_chain(
    word_30: int = ADDER_WORD_30, era: Era | None = None
) -> Machine:
    """Both adder test tapes on one reader tape, booted."""
    frames = []
    for name in ["adder-test-1961-matrix", "adder-test-1961"]:
        origin, ws = words(name)
        if name == "adder-test-1961":
            assert ws[0o30 - origin] == ADDER_WORD_30
            ws[0o30 - origin] = word_30
        frames += self_loading_tape(origin, ws[:-1], ws[-1])
    m = Machine(era=era)
    m.reader.mount(frames)
    m.load_paper_tape()
    return m


def test_adder_chain_as_typed() -> None:
    """As typed, the -1 half fails at its last doubling, as BMO predicts.

    SYD copies U to R (BMO VII-16, OP1 = 3), and DML shifts R's top bit
    into U.  Word 17 resets R after each SYD in the +1 half; word 30 does
    not, so the last DML of the -1 half takes in a 0 where ADD's end-around
    carry gives a 1.
    """
    m = adder_chain()
    m.run(200_000)
    assert m.halt is Halt.HTR
    assert m.u == 1  # the SYD difference: one bit
    assert len(m.printer.lines) == 1
    assert m.printer.lines[0].startswith("E  OR")


def test_adder_chain_prints_error_on_1961_machine() -> None:
    """``ORU-> @242`` ORs (242), not 242, on the 1961 machine."""
    m = adder_chain(era=Era.Y1961)
    m.run(200_000)
    assert m.halt is Halt.HTR
    assert [line.rstrip() for line in m.printer.lines] == ["ERROR"]


def test_adder_chain_word_30_fixed() -> None:
    """With word 30 storing U->R like word 17, the test loops cleanly."""
    m = adder_chain(ADDER_WORD_30_FIXED)
    m.run(200_000)
    assert m.halt is Halt.STEP_LIMIT
    assert not m.printer.lines


# --- the dynamic memory test (3/12/65), assembled from its source ------------

# INST1-INST3 of the listing, which the test loop runs from T4-T6.
DYNAMIC_INST = [
    "02 50401 00 0030 00000",
    "02 20001 64 4022 00000",
    "44 01010 00 4010 00001",
]


def test_dynamic_memory_fills_and_tests() -> None:
    """Fill to 57777 with pseudo-random words, then loop for ever silently."""
    m = run_boot("dynamic-memory", 300_000)
    assert m.halt is Halt.STEP_LIMIT
    assert m.b[1] == 0o57777  # RANLP stopped at the inked limit
    assert [m.a[k] for k in (4, 5, 6)] == [from_octal(w) for w in DYNAMIC_INST]
    assert m.mem[0o57777] != 0  # the last word filled
    for _ in range(3):
        m.halt = Halt.RUNNING
        m.run(100_000)
        assert m.halt is Halt.STEP_LIMIT
        assert 0o30 <= m.cc <= 0o44  # in the test loop
    assert not m.printer.lines
    assert not m.typewriter


@pytest.mark.xfail(
    strict=True,
    reason="Open question 22 in docs/isa.md: with SL1 on, line 46 "
    "IF(NEG)SKP @57777 compares with an immediate that BMO VII-5 widens "
    "to a negative number, so the first move wraps below 0 and overwrites "
    "the T registers it runs from.",
)
def test_dynamic_memory_migrates() -> None:
    m = boot("dynamic-memory")
    m.set_toggle(SL, 1, Switch.UP)
    m.run(400_000)
    assert m.halt is Halt.STEP_LIMIT
    assert [m.a[k] for k in (4, 5, 6)] == [from_octal(w) for w in DYNAMIC_INST]
    assert m.cc > 0o7  # running from memory, not stuck in the T registers

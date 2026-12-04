"""End to end: the 1966 TREE hardware test program (check bits and parity).

The program is loaded from a self-loading paper tape built from the listing
octal, booted with the LOAD switch, and driven as its operating notes say:
at each HTR type a word into U (and set IL1-3 for a tag), press CONTINUE,
and read P C1..C6 from the last seven triads of U at the next HTR.

The expected answer comes from an independent Python model of what the
source listing computes.
"""

import random
from pathlib import Path

import pytest

from r1_emulator import octfile
from r1_emulator.cpu import IL, IL_TAG, Halt, Machine
from r1_emulator.devices import self_loading_tape

PROGRAM = Path(__file__).parent.parent / "programs" / "tree.oct"
WORDS = octfile.load(PROGRAM)
WMASK = [WORDS[0o126 + j] for j in range(6)]
TMASK = [WORDS[0o134 + j] for j in range(6)]


def reference(word: int, tag: int) -> int:
    check = 0
    for j in range(5, -1, -1):
        parity = ((word & WMASK[j]) ^ (tag & TMASK[j])).bit_count()
        if parity % 2 == 0:
            check |= 1 << (3 * j)
    if (check ^ word ^ tag).bit_count() % 2:
        check |= 1 << 18
    return check


def boot() -> Machine:
    origin, words = octfile.contiguous(WORDS)
    m = Machine()
    m.reader.mount(self_loading_tape(origin, words, words[-1]))
    m.load_paper_tape()
    assert m.run(10_000) is Halt.HTR
    assert m.cc == 0o101  # stopped at START
    return m


def compute(m: Machine, word: int, tag: int) -> int:
    m.u = word
    if tag:
        m.turn_on(IL, IL_TAG[tag])
    m.press_continue()
    assert m.run(100_000) is Halt.HTR
    return m.u & 0o7777777


def test_loads_exactly_the_listing() -> None:
    m = boot()
    for addr, word in WORDS.items():
        assert m.mem[addr] == word, f"{addr:o}"


@pytest.mark.parametrize("tag", [0, 1, 2, 3])
def test_check_bits_match_reference(tag: int) -> None:
    rng = random.Random(1966 + tag)
    m = boot()
    for word in [0, (1 << 54) - 1, 1, 1 << 53] + [
        rng.getrandbits(54) for _ in range(40)
    ]:
        assert compute(m, word, tag) == reference(word, tag), (
            f"{word:018o} tag {tag}"
        )

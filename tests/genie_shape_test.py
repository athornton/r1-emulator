"""Our compiled code against the surviving 1964 compile listings.

Word-for-word identity is not a goal (the design's goal 4): the orders and
layout must be the same, and addresses may differ only where they are
CC-relative.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from r1_emulator import octfile
from r1_emulator.asm import name_word
from r1_emulator.cpu import SL, Halt, light
from r1_emulator.spirel import GenieSpirel1964
from r1_emulator.word import float_word

from .support.genie import compile64, fields, load_all, program

LISTINGS = Path(__file__).resolve().parents[1] / "programs" / "genie"

REMND_SET = """    DEFINE
    FUNCTIONS REMND,INT
    REMND(A,B) = A/B - INT(A/B)
    DEFINE
LEAVE
"""


def test_remnd_matches_its_listing() -> None:
    listing = octfile.load(LISTINGS / "1964-remnd-listing.oct")
    p = program(compile64(REMND_SET), "REMND")
    assert p.end == 0o13
    assert len(p.words) == 0o16
    for k in range(1, 0o16):
        ours, theirs = p.words[k - 1], listing[k]
        assert fields(ours) == fields(theirs), f"word {k:o}"
        if not fields(ours)[5] & 1:  # not BM CC
            assert ours & 0o77777 == theirs & 0o77777, f"word {k:o}"
    assert p.refs == ((0o16, 1),)
    assert p.words[0o15] == name_word("INT", star=True)


def test_poly_matches_its_listing() -> None:
    listing = octfile.load(LISTINGS / "1964-poly-listing.oct")
    cs = compile64((LISTINGS / "1964-poly.genie").read_text())
    p = program(cs, "POLY")
    assert p.end == 0o57
    for k in range(1, 0o62):
        ours, theirs = p.words[k - 1], listing[k]
        assert fields(ours) == fields(theirs), f"word {k:o}"
        if k == 2:
            # Planner's call 2: SPF @B6-(k+10), as REMND and SUBR (1964
            # p.62-63); POLY's March 1964 listing has B6-k-9.
            assert ours & 0o77777 == 0o77763
            assert theirs & 0o77777 == 0o77764
        elif not fields(ours)[5] & 1:  # not BM CC
            assert ours & 0o77777 == theirs & 0o77777, f"word {k:o}"
    assert p.words[0o61] == float_word(1.0)  # ←ONEF, word 62
    assert p.refs == ()


@pytest.mark.parametrize(
    ("lights", "result", "after"),
    [
        ((1,), 2.5, ()),
        ((2,), 8.125, ()),
        ((3,), 8.125, ()),
        ((), None, ()),
        ((1, 2), 2.5, (2,)),
    ],
)
def test_poly_runs(
    lights: tuple[int, ...], result: float | None, after: tuple[int, ...]
) -> None:
    cs = compile64((LISTINGS / "1964-poly.genie").read_text())
    s = GenieSpirel1964()
    load_all(s, cs)
    m = s.machine
    cells = s.take(2)
    m.mem[cells] = float_word(-7.0)
    m.mem[cells + 1] = float_word(1.5)
    for k in lights:
        m.turn_on(SL, light(k))
    halt = s.execute("POLY", [cells, cells + 1])
    assert halt is Halt.HTR, m.halt_detail
    want = float_word(-7.0 if result is None else result)
    assert m.mem[cells] == want
    assert [k for k in (1, 2, 3) if m.light_on(SL, light(k))] == list(after)

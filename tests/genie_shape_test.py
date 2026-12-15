"""Our compiled code against the surviving 1964 compile listings.

Word-for-word identity is not a goal (the design's goal 4): the orders and
layout must be the same, and addresses may differ only where they are
CC-relative.
"""

from __future__ import annotations

from pathlib import Path

from r1_emulator import octfile
from r1_emulator.asm import name_word

from .support.genie import compile64, fields, program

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

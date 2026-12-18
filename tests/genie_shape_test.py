"""Our compiled code against the surviving 1964 compile listings.

Word-for-word identity is not a goal (the design's goal 4): the orders and
layout must be the same, and addresses may differ only where they are
CC-relative.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from r1_emulator import octfile
from r1_emulator.asm import assemble, name_word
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


_TSR, _TRA = 0o40000, 0o01000
_CC = 1  # BM field of a CC-relative address


def _call_targets(
    words: list[int], end: int, refs: dict[int, str]
) -> list[str]:
    """Return the targets of the TSR and TRA orders from word 4 to END.

    A target through a codeword below 300 is written ``*nnn``; one
    through a reference word (CC-relative) is the name REFS gives it.
    """
    targets = []
    for k in range(4, end):
        w = words[k - 1]
        _, op, _, _, ia, bm = fields(w)
        m = w & 0o77777
        if op not in (_TSR, _TRA) or not ia:
            continue
        if bm == 0 and m < 0o300:
            targets.append(f"*{m:o}")
        elif bm == _CC:
            offset = m - 0o77777 if m >> 14 else m
            targets.append(refs[k + 1 + offset])
    return targets


def test_subr_shape() -> None:
    listing = octfile.load(LISTINGS / "1964-subr-listing.oct")
    theirs = [listing[k] for k in range(1, 0o213)]
    cs = compile64((LISTINGS / "1964-subr.genie").read_text())
    p = program(cs, "SUBR")
    ours = list(p.words)
    assert ours[:2] == theirs[:2]
    assert fields(ours[2]) == fields(theirs[2])
    assert ours[p.end - 1 : p.end + 2] == theirs[0o207:0o212]
    # The reference words: REMND only (1964 p.65-66: REMND at 221).
    ((first, count),) = p.refs
    assert count == 1
    assert ours[first - 1] == name_word("REMND", star=True)
    assert _call_targets(ours, p.end, {first: "REMND"}) == [
        "*210",
        "*210",
        "*223",
        "*220",
        "*226",
        "*135",
        "*213",
        "REMND",
        "*201",
        "*213",
        "*212",
    ]
    assert _call_targets(theirs, 0o210, {0o221: "REMND"}) == _call_targets(
        ours, p.end, {first: "REMND"}
    )
    # PRINT SCLR,DPROD,V1,SCNT,VPRIME: five parameter words and a null.
    io = next(
        k
        for k in range(p.end)
        if fields(ours[k])[1] == _TRA and ours[k] & 0o77777 == 0o212
    )
    for k in range(5):
        a, b = ours[io + 1 + k], theirs[0o201 + k]
        assert a >> 24 == b >> 24, f"parameter word {k}"
        assert fields(a)[4:] == fields(b)[4:], f"parameter word {k}"
    assert ours[io + 6] == 0 == theirs[0o206]
    # The loop: ←FOR1 is words 141-146, ←RPT1 words 174-176.
    symbols = assemble(p.ap1).symbols
    for label, at, n in (("←FOR1", 0o141, 6), ("←RPT1", 0o174, 3)):
        start = symbols[label].value
        for k in range(n):
            assert fields(ours[start - 1 + k]) == fields(theirs[at - 1 + k]), (
                f"{label}+{k:o}"
            )

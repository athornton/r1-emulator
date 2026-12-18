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
from r1_emulator.genie.objfile import CompiledProgram
from r1_emulator.spirel import GenieSpirel1964
from r1_emulator.word import float_word

from .support.genie import (
    call_targets,
    compile64,
    compile67,
    fields,
    load_all,
    prefix_name,
    program,
)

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


# ------------------------------------------------------------ 1967 GENIE

_SPF_END = fields(0o01_40007_00_4401_00000)  # SPF @*END+1 (1967 p.61)
_STORE_OPS = [0o40007, 0o50401, 0o20001, 0o21641]  # SPF LDR-> STO RWT
_PFIT_REFS = [
    "SMMPY",
    "MPOWE",
    "MSUB",
    "SOLN",
    "MMPY",
    "TRAN",
    "VSPAC",
    "LENGT",
]
_PFIT_CALLS = [
    "*136",
    "LENGT",
    "LENGT",
    "LENGT",
    "*126",
    "*126",
    "VSPAC",
    "TRAN",
    "*135",
    "MMPY",
    "*135",
    "MMPY",
    "*135",
    "SOLN",
    "*135",
    "TRAN",
    "MMPY",
    "*135",
    "MSUB",
    "*135",
    "MPOWE",
    "SMMPY",
    "*135",
    "*137",
]


def _backtranslation() -> CompiledProgram:
    """PFIT's back-translation (1967 p.61-64), assembled."""
    prog = assemble((LISTINGS / "1967-pfit-backtranslation.ap1").read_text())
    prefix = tuple(prog.words[k] for k in range(-7, 1))
    return CompiledProgram(
        "PFIT", tuple(prog.block()), 0o306, (), prefix=prefix
    )


def _cc_target(p: CompiledProgram, k: int) -> int:
    m = p.words[k - 1] & 0o77777
    return k + 1 + (m - 0o77777 if m >> 14 else m)


def _check_tsr_restores_pf(p: CompiledProgram) -> None:
    """Every TSR through a reference word is followed by SPF @*END+1.

    The SPF's AUX may save the result in a temporary.
    """
    for k in range(1, p.end):
        w = p.words[k - 1]
        if fields(w)[1] == _TSR and fields(w)[5] == _CC and fields(w)[4]:
            spf = fields(p.words[k])
            assert spf[:2] + spf[3:] == _SPF_END[:2] + _SPF_END[3:], (
                f"word {k:o}"
            )
            assert _cc_target(p, k + 1) == p.end + 1, f"word {k + 1:o}"


def _check_store_templates(p: CompiledProgram) -> None:
    """After each TSR @*135, the store template (1967 p.95; ML p.106)."""
    for k in range(1, p.end):
        w = p.words[k - 1]
        if fields(w)[1] == _TSR and w & 0o77777 == 0o135 and not fields(w)[5]:
            ops = [fields(x)[1] for x in p.words[k : k + 4]]
            assert ops == _STORE_OPS, f"word {k:o}"
            assert p.words[k + 1] & 0o77777 == 0o10, f"word {k + 2:o}"


def test_pfit_backtranslation_call_targets() -> None:
    theirs = _backtranslation()
    assert [prefix_name(w) for w in theirs.prefix] == _PFIT_REFS
    assert call_targets(theirs) == _PFIT_CALLS
    _check_tsr_restores_pf(theirs)
    _check_store_templates(theirs)


# PFIT's sequence table and reference words as page 59 prints them
# (1967 p.59): (label, word, octal, the internal a CC-relative word
# addresses).  ←BGIN, LOOP, WATE, WORK, SUMM and the END sequence are
# compared whole; the CC-relative words by their fields and the name
# they address, as our code is longer than the listing's.
_P59_SEQUENCE = [
    ("←BGIN", 0o1, 0o10_01000_02_4400_00136, None),
    ("LOOP", 0o51, 0o43_21601_62_0000_00006, None),
    ("←FOR1", 0o55, 0o20_20001_00_4001_00236, ".J"),
    ("←FOR2", 0o61, 0o20_10000_00_0001_00231, ".H"),
    ("←RPT2", 0o103, 0o20_10401_00_0001_00211, ".I"),
    ("←RPT1", 0o105, 0o20_10401_00_0001_00206, ".J"),
    ("WATE", 0o107, 0o01_21702_26_0200_00005, None),
    ("←FOR3", 0o124, 0o20_20001_00_4001_00170, ".I"),
    ("←FOR4", 0o137, 0o20_20001_00_4001_00154, ".J"),
    ("←RPT4", 0o155, 0o20_10401_00_0001_00136, ".J"),
    ("←RPT3", 0o157, 0o20_10401_00_0001_00135, ".I"),
    ("WORK", 0o161, 0o01_21700_41_0200_00000, None),
    ("SUMM", 0o245, 0o00_20001_00_4600_00006, None),
    ("←FOR5", 0o246, 0o20_20001_00_4001_00046, ".I"),
    ("←RPT5", 0o262, 0o20_10401_00_0001_00032, ".I"),
]
_P59_END = [  # END, END+1, END+2 (306-310)
    0o01_01000_00_4400_00137,
    0o01_40006_00_4000_00000,
    0o07_01000_00_4200_00000,
]
_P59_REFS = [  # 77770 ... 77777
    0o625454577040000000,  # SMMPY
    0o545756664440000000,  # MPOWE
    0o546264412540000000,  # MSUB
    0o625653552540000000,  # SOLN
    0o545457702540000000,  # MMPY
    0o636140552540000000,  # TRAN
    0o656257404240000000,  # VSPAC
    0o534455466340000000,  # LENGT
]
_P59_INTERNALS = {0o311: ".N", 0o312: ".M", 0o313: ".H", 0o314: ".J"}
_P59_INTERNALS |= {0o315: ".I", 0o316: "←TW47"}


def test_pfit_backtranslation_is_page_59() -> None:
    # The transcription gives page 59's words at the sequence starts.
    theirs = _backtranslation()
    assert list(theirs.prefix) == _P59_REFS
    for label, at, word, name in _P59_SEQUENCE:
        assert theirs.words[at - 1] == word, label
        if name is not None:
            assert _P59_INTERNALS[_cc_target(theirs, at)] == name, label
    assert list(theirs.words[0o305:0o310]) == _P59_END


def test_pfit_shape() -> None:
    theirs = _backtranslation()
    cs = compile67((LISTINGS / "1967-pfit.genie").read_text())
    p = program(cs, "PFIT")
    ours = list(p.words)
    assert ours[:2] == list(theirs.words[:2])
    assert fields(ours[2]) == fields(theirs.words[2])
    assert _cc_target(p, 3) == p.end + 1
    assert ours[p.end - 1 : p.end + 2] == _P59_END
    assert list(p.prefix) == _P59_REFS
    assert [prefix_name(w) for w in p.prefix] == _PFIT_REFS
    assert call_targets(p) == call_targets(theirs) == _PFIT_CALLS
    _check_tsr_restores_pf(p)
    _check_store_templates(p)
    symbols = assemble(p.ap1).symbols
    names = {s.value: name for name, s in symbols.items()}
    for label, _, word, name in _P59_SEQUENCE:
        k = symbols[label].value
        if name is None:
            assert ours[k - 1] == word, label
        else:
            assert fields(ours[k - 1]) == fields(word), label
            assert names[_cc_target(p, k)] == name, label
    after = sorted(
        (s.value, name) for name, s in symbols.items() if s.value > p.end + 2
    )
    assert [name for _, name in after] == list(_P59_INTERNALS.values())
    assert ours[-1] == float_word(2.0**47)
    # The AP2 block (lines 14-40), word by word against the
    # back-translation's 30-54: the fields, and the address unless it
    # is CC-relative (SPF *END+1, IF(NZE)TRA LOOP).  Two words are known
    # differences (1967-pfit.md):
    # - line 26, the source's `#34+B3+1` (1967 p.57) where the
    #   back-translation's word 42 reads `@33+B4+1` (p.61 line 55);
    # - line 27's BNA, which the back-translator printed `00204` (p.61).
    first = symbols["LOOP"].value - (0o51 - 0o30)
    assert symbols["←FOR1"].value - first == 0o54 - 0o30 + 1
    for at in range(0o30, 0o55):
        if at in (0o42, 0o43):
            continue
        o, t = ours[first - 1 + at - 0o30], theirs.words[at - 1]
        assert fields(o) == fields(t), f"word {at:o}"
        if not fields(o)[5] & _CC:
            assert o & 0o77777 == t & 0o77777, f"word {at:o}"
    # Line 26: -B2 ADD, immediate, U->B3 in both; the source's 34 and B3
    # (BM 10) against the back-translation's 33 and B4 (BM 20).
    o, t = ours[first - 1 + 0o42 - 0o30], theirs.words[0o42 - 1]
    assert fields(o)[:5] == fields(t)[:5]
    assert (fields(o)[5], o & 0o77777) == (0o10, 34 + 1)
    assert (fields(t)[5], t & 0o77777) == (0o20, 0o33 + 1)
    # Line 27: B3 BNA B4+1,U->R; the back-translator printed 00204.
    o, t = ours[first - 1 + 0o43 - 0o30], theirs.words[0o43 - 1]
    assert fields(o)[1] == 0o21600
    assert fields(t)[1] == 0o00204
    assert o & ~(0o77777 << 33) == t & ~(0o77777 << 33)


# GFIT's compile listing of 1/11/66 (ML p.117-119; source ML p.120):
# the prologue's first words, the END sequence and the reference words,
# as printed.  Word 5 is LENGT's call, through the reference word at
# 77777, which the listing does not print (ML p.119 ends at VSPAC).
_GFIT_WORDS = {
    1: 0o10_01000_02_4400_00136,
    2: 0o01_40007_00_4100_77755,
    3: 0o47_21641_00_0001_00221,
    5: 0o01_40000_00_4401_77771,
}
_GFIT_END = 0o224
_GFIT_REFS = [  # 77770 ... 77776 (ML p.119)
    ("SMMPY", 0o625454577040000000),
    ("MCOPY", 0o544256577040000000),
    ("MSUB", 0o546264412540000000),
    ("INV", 0o505565252540000000),
    ("MMPY", 0o545457702540000000),
    ("TRAN", 0o636140552540000000),
    ("VSPAC", 0o656257404240000000),
]


def test_gfit_template() -> None:
    # Ruling F23: our templates against a second listing, shape only:
    # the prologue, the END sequence and the reference words' form.
    p = program(compile67((LISTINGS / "1967-gfit.genie").read_text()), "GFIT")
    assert p.words[0] == _GFIT_WORDS[1]
    assert p.words[1] == _GFIT_WORDS[2]  # SPF @B6-(8+10)
    assert fields(p.words[2]) == fields(_GFIT_WORDS[3])  # PF RWT END+1
    assert _cc_target(p, 3) == p.end + 1
    assert _GFIT_WORDS[3] & 0o77777 == _GFIT_END + 1 - 4
    assert list(p.words[p.end - 1 : p.end + 2]) == _P59_END
    # LENGTH's call is through the reference word used first, at 0.
    assert fields(p.words[4]) == fields(_GFIT_WORDS[5])
    assert p.words[4] & 0o77777 == _GFIT_WORDS[5] & 0o77777
    for name, word in _GFIT_REFS:
        assert name_word(name, star=True) == word, name
    # Ours are in the listing's order (first use last), less MCOPY: the
    # 1/11/66 compiler copied SIGMA before SMMPY (ML p.119 word 211),
    # where PFIT's of 4/20/66 has the matrix in U* (1967 p.64).
    want = [w for n, w in _GFIT_REFS if n != "MCOPY"]
    assert list(p.prefix) == [*want, name_word("LENGT", star=True)]


SCALAR_1967 = """    DEFINE
    SCALAR X
    FUNCTION G
SHAPE(A,B,C).=SEQ
    INTEGER n, j
    n = A
    FOR j = 1, 1, n
    B = B + SIN(X) + G(B, C, X)
    REPEAT
    C = SQR(B)
END
    DEFINE
LEAVE
"""


def test_scalar_program_shape_1967() -> None:
    # The frame, reference words, calls by name and loops of 1967 p.83-86
    # and p.100-101, in PFIT's forms (p.59, p.61-64), on a scalar program.
    cs = compile67(SCALAR_1967)
    p = program(cs, "SHAPE")
    pfit = _backtranslation()
    assert p.words[0] == pfit.words[0]
    assert p.words[1] == 0o01_40007_00_4100_77762  # SPF @B6-d13, p = 3
    assert fields(p.words[2]) == fields(pfit.words[2])
    assert _cc_target(p, 3) == p.end + 1
    assert p.words[p.end - 1 : p.end + 2] == pfit.words[0o305:0o310]
    # X is loaded first, into T5, as it is named twice (p.87; 1964 p.87).
    assert [prefix_name(w) for w in p.prefix] == ["SQR", "G", "SIN", "X"]
    assert p.prefix[3] == name_word("X")  # a scalar: no * bit
    assert call_targets(p) == ["*136", "SIN", "G", "SQR", "*137"]
    _check_tsr_restores_pf(p)
    symbols = assemble(p.ap1).symbols
    for1 = p.words[symbols["←FOR1"].value - 1]
    rpt1 = p.words[symbols["←RPT1"].value - 1]
    assert fields(for1)[:5] == fields(pfit.words[0o55 - 1])[:5]
    assert fields(rpt1)[:5] == fields(pfit.words[0o105 - 1])[:5]
    assert " Z BAU+2 @*X.,B6+1" in p.ap1  # X is X. (planner's call 42)

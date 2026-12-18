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


@pytest.mark.xfail(strict=True, reason="needs Task 8-9 matrix routines")
def test_pfit_shape() -> None:
    theirs = _backtranslation()
    cs = compile67((LISTINGS / "1967-pfit.genie").read_text())
    p = program(cs, "PFIT")
    ours = list(p.words)
    assert ours[:2] == list(theirs.words[:2])
    assert fields(ours[2]) == fields(theirs.words[2])
    assert _cc_target(p, 3) == p.end + 1
    assert ours[p.end - 1 : p.end + 2] == list(theirs.words[0o305:0o310])
    assert p.prefix == theirs.prefix
    assert [prefix_name(w) for w in p.prefix] == _PFIT_REFS
    assert call_targets(p) == call_targets(theirs) == _PFIT_CALLS
    _check_tsr_restores_pf(p)
    _check_store_templates(p)
    symbols = assemble(p.ap1).symbols
    for label in ("←FOR1", "←FOR3", "←FOR4", "←FOR5"):  # I STO (p.59)
        word = ours[symbols[label].value - 1]
        assert fields(word)[:5] == (0o20, 0o20001, 0, 4, 0), label
        assert fields(word)[5] == _CC, label
    for k in range(1, 6):  # I FAD-> (p.59)
        word = ours[symbols[f"←RPT{k}"].value - 1]
        assert fields(word)[:5] == (0o20, 0o10401, 0, 0, 0), f"←RPT{k}"
        assert fields(word)[5] == _CC, f"←RPT{k}"
    after = sorted(
        (s.value, name) for name, s in symbols.items() if s.value > p.end + 2
    )
    assert [name for _, name in after] == [
        ".N",
        ".M",
        ".H",
        ".J",
        ".I",
        "←TW47",
    ]
    assert ours[-1] == float_word(2.0**47)
    # The AP2 block (lines 14-40) is not compared field by field, but it
    # is as many words as the back-translation's 30-54, and starts and
    # loops as they do (words 30 and 51).
    first = symbols["LOOP"].value - (0o51 - 0o30)
    assert symbols["←FOR1"].value - first == 0o54 - 0o30 + 1
    assert ours[first - 1] == theirs.words[0o30 - 1]
    assert ours[symbols["LOOP"].value - 1] == theirs.words[0o51 - 1]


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

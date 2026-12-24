"""SMBLZ (*172) and CNTXT (*174), 1964 Genie SPIREL's utility programs
(planner's call 121; 1964 p.52-54).

SMBLZ reads ``cr sssss tab x tab nnn`` lines and punches each item with
its name, until the tape ends; CNTXT punches the context (117, ST, VT)
and, with SL13 off, every quantity named in ST.  Both are reached from
an AP2 line, ``TSR *+172``; their tapes are read back by GENIE's READ
and by the run-tape reader (SP64 p.16-19).
"""

from __future__ import annotations

import pytest

from r1_emulator.asm import assemble, name_word
from r1_emulator.cpu import Halt
from r1_emulator.devices import FLEX_CR, FLEX_FEED, FLEX_TAB, octal_word_frames
from r1_emulator.genie.run import RunResult, run_1964
from r1_emulator.genie.runtime64 import install
from r1_emulator.spirel import (
    ACTIVATE_STEX,
    SPIREL_ENTRY,
    SYMBOL_TABLE,
    TABLE_LENGTH,
    VALUE_TABLE,
    GenieSpirel1964,
    run_tape,
)
from r1_emulator.word import float_word, int_to_word

from .support.genie import compile64

type Run = RunResult[GenieSpirel1964]

SLN13 = "        SLN     +00004"  # sense light 13 on (light(13) = 4)


def hexads(value: int, count: int) -> list[int]:
    return [value >> 6 * (count - 1 - k) & 0o77 for k in range(count)]


def name_frames(name: str) -> list[int]:
    return hexads(name_word(name) >> 24, 5)


def line(name: str, x: int, at: int) -> list[int]:
    """SMBLZ's input line ``cr sssss tab x tab nnn`` (1964 p.53)."""
    digits = [int(d) for d in f"{at:03o}"]
    return [FLEX_CR, *name_frames(name), FLEX_TAB, x, FLEX_TAB, *digits]


def tagged(words: list[int]) -> list[int]:
    """Words with no tag (triad 4) and their checksum (SP64 p.31-32)."""
    total = 0
    for word in words:
        total += (word >> 27) + (word & (1 << 27) - 1) + 4
    return [f for w in words for f in [*hexads(w, 9), 4]] + hexads(total, 9)


def item(control: int, name: str, words: list[int]) -> list[int]:
    """Return an item as PUNCH punches it (punch-tape-form)."""
    return [
        *octal_word_frames(control),
        FLEX_CR,
        *name_frames(name),
        FLEX_CR,
        *tagged(words),
    ]


def wrap(*body: str, define: tuple[str, ...] = (), more: str = "") -> str:
    head = ["    DEFINE", *(f"    {d}" for d in define)]
    lines = [*head, more, "TP(DUMMY).=SEQ", *body, "END", "    DEFINE"]
    return "\n".join([*(x for x in lines if x), "LEAVE", ""])


DECLARED = (
    "INTEGER K",
    "VECTOR V",
    "MATRIX M",
    "LET #V=+250",
    "LET #M=+251",
)
MADE = (
    "    K = 5",
    "    EXECUTE VSPACE(V,3)",
    "    V_2 = 2.5",
    "    EXECUTE MSPACE(M,2,2)",
    "    M_(2,1) = 7.0",
    "        CLA     *K",
    "        STO     +261",
)
V_WORDS = [0, float_word(2.5), 0]
M_WORDS = [0, 0, float_word(7.0), 0]
ITEMS = {
    "KK": item(0o00001_0040_0000_00000, "KK", [int_to_word(5)]),
    "VV": item(3 << 39 | 0o0240 << 27, "VV", V_WORDS),
    "MM": item(2 << 39 | 0o0440 << 27 | 2 << 15, "MM", M_WORDS),
}
LINES = [*line("KK", 0, 0o261), *line("VV", 1, 0o250), *line("MM", 1, 0o251)]


def run_smblz(*, sl13: bool, frames: list[int] = LINES) -> Run:
    body = [*MADE, *([SLN13] if sl13 else []), "        TSR     *+172"]
    cs = compile64(wrap(*body, "    PRINT K", define=DECLARED))
    return run_1964(cs.programs, data_frames=frames)


def ok(result: Run) -> None:
    assert result.halt is Halt.HTR, result.detail
    assert result.detail == ""


def test_smblz_punches_a_scalar_a_vector_and_a_matrix() -> None:
    result = run_smblz(sl13=False)
    ok(result)
    assert result.printer == ["K     +5"]  # SMBLZ returned through PF
    assert result.punch == ITEMS["KK"] + ITEMS["VV"] + ITEMS["MM"]
    assert FLEX_FEED not in result.punch
    assert {"smblz-tape", "punch-tape-form"} <= result.reconstructions


def test_smblz_tape_is_read_back_by_read() -> None:
    tape = run_smblz(sl13=False).punch
    cs = compile64(
        wrap(
            "    READ KK,VV,MM",
            "    PRINT KK,VV,MM",
            define=("INTEGER KK", "VECTOR VV", "MATRIX MM"),
        )
    )
    result = run_1964(cs.programs, data_frames=tape)
    ok(result)
    zero, x25, x7 = (
        f"{'+0':>20}",
        " +2.500000000000e+00",
        " +7.000000000000e+00",
    )
    assert result.printer == [
        "KK    +5",
        "VV",
        f"    1{zero}{x25}{zero}",
        "MM",
        f"  1,1{zero}{zero}",
        f"  2,1{x7}{zero}",
    ]


def test_smblz_feeds_between_items_with_sense_light_13_on() -> None:
    result = run_smblz(sl13=True)
    ok(result)
    feed = [FLEX_FEED] * 10
    assert result.punch == [
        *ITEMS["KK"],
        *feed,
        *ITEMS["VV"],
        *feed,
        *ITEMS["MM"],
    ]


def test_smblz_exits_at_the_end_of_the_tape() -> None:
    for sl13 in (False, True):
        result = run_smblz(sl13=sl13, frames=[])
        ok(result)
        assert result.punch == []
        assert result.printer == ["K     +5"]
    # Feeds and case shifts before the end are not a line.
    result = run_smblz(sl13=False, frames=[FLEX_FEED, 0o74, 0o76])
    ok(result)
    assert result.punch == []


def _program_layout() -> GenieSpirel1964:
    """Return a layout with a program PA at the fixed codeword 262."""
    s = GenieSpirel1964()
    install(s)
    words = assemble(" ORG\n CLA @7,U->T5\n TRA @PF\n END\n").block()
    s.load_program("PA", words, fixed=0o262)
    return s


def test_smblz_punches_a_program_that_loads_by_name() -> None:
    s = _program_layout()
    m = s.machine
    m.reader.mount(line("PX", 1, 0o262))
    assert s.call(0o172) is Halt.HTR
    first, n = s.block(0o262)
    words = [m.mem[first + k] for k in range(n)]
    assert m.punch.frames == item(n << 39 | 0o0140 << 27, "PX", words)
    # The run-tape reader loads it as PX (SP64 p.18), and runs it.
    b = GenieSpirel1964()
    install(b)
    b.machine.reader.mount(
        [
            *octal_word_frames(ACTIVATE_STEX),
            *m.punch.frames,
            *run_tape("PX", activate_stex=False),
        ]
    )
    b.machine.start(SPIREL_ENTRY)
    assert b.machine.run(100_000) is Halt.HTR, b.machine.halt_detail
    vt = b.lookup("PX")
    assert vt is not None
    at, length = b.block(vt)
    assert [b.machine.mem[at + k] for k in range(length)] == words
    assert b.machine.a[5] == 7


@pytest.mark.parametrize(
    ("frames", "detail"),
    [
        ([0o12], "frame 012 where a line's CR should be"),
        (line("KK", 0, 0o261)[:-2], "the tape ended inside a line"),
        (line("KK", 2, 0o261), "x is frame 002, not the digit 0 or 1"),
        (
            [*line("KK", 0, 0o261)[:6], 0o14, *line("KK", 0, 0o261)[7:]],
            "frame 014 where a tab should be",
        ),
        ([*line("KK", 0, 0o261)[:-1], 8], "frame 010 is not an octal digit"),
        (line("NN", 1, 0o252), "the codeword at 252 is null"),
        (line("NN", 1, 0o261), "the codeword at 261 is not a block SMBLZ"),
    ],
)
def test_smblz_stops_on_what_it_cannot_read(
    frames: list[int], detail: str
) -> None:
    result = run_smblz(sl13=False, frames=frames)
    assert result.halt is Halt.HANG
    assert result.detail.startswith(f"GENIE: SMBLZ: {detail}")


# ------------------------------------------------------------- CNTXT

CONTEXT_SET = wrap(
    "    K = 5",
    "    XF = 1.5",
    "    EXECUTE VSPACE(V,3)",
    "    V_2 = 2.5",
    "    EXECUTE MSPACE(M,2,2)",
    "    M_(2,1) = 7.0",
    "    EXECUTE PR(DUMMY)",
    "        TSR     *+174",
    define=(
        "INTEGER K,N",
        "SCALAR XF",
        "VECTOR V",
        "MATRIX M",
        "FUNCTION PR",
    ),
    more="PR(DUMMY).=SEQ\n    PRINT K,XF,V,M,N\nEND",
)


def run_cntxt(*, sl13: bool) -> Run:
    text = CONTEXT_SET
    if sl13:
        text = text.replace(
            "        TSR     *+174", SLN13 + "\n        TSR     *+174"
        )
    result = run_1964(compile64(text).programs)
    ok(result)
    return result


def _table(s: GenieSpirel1964, number: int) -> list[int]:
    first = s.block(number)[0]
    return [s.machine.mem[first + k] for k in range(s.machine.mem[0o117])]


def test_cntxt_with_sense_light_13_on_punches_the_context() -> None:
    a = run_cntxt(sl13=True)
    n = a.spirel.machine.mem[TABLE_LENGTH]
    names = _table(a.spirel, SYMBOL_TABLE)
    assert n == len(names) > 0
    assert a.punch == [
        *octal_word_frames(0o00001_0040_0000_00117),
        FLEX_CR,
        *tagged([n]),
        *octal_word_frames(n << 39 | 0o1140 << 27 | 0o113),
        FLEX_CR,
        *tagged(names),
        *octal_word_frames(n << 39 | 0o1120 << 27 | 0o122),
    ]
    assert "cntxt-tape" in a.reconstructions
    assert "cntxt-kind" not in a.reconstructions
    # Read back, the tape makes ST and 117 as they were and clears VT
    # (1964 p.52), whatever was there.
    b = GenieSpirel1964()
    install(b)
    for name in ("ZZ", "YY", "XX"):
        b.machine.mem[b.define(name)] = 0o777
    b.machine.reader.mount(a.punch)
    b.machine.start(SPIREL_ENTRY)
    assert b.machine.run(100_000) is Halt.HTR, b.machine.halt_detail
    assert b.machine.mem[TABLE_LENGTH] == n
    assert _table(b, SYMBOL_TABLE) == names
    assert _table(b, VALUE_TABLE) == [0] * n


def test_cntxt_round_trip_runs_the_programs_again() -> None:
    a = run_cntxt(sl13=False)
    zero = f"{'+0':>20}"
    assert a.printer == [
        "K     +5",
        "XF    +1.500000000000e+00",
        "V",
        f"    1{zero} +2.500000000000e+00{zero}",
        "M",
        f"  1,1{zero}{zero}",
        f"  2,1 +7.000000000000e+00{zero}",
        "N     +0",
    ]
    assert {"cntxt-tape", "cntxt-kind"} <= a.reconstructions
    sa = a.spirel
    # A fresh 1964 SPIREL reads the context and every quantity back, and
    # PR, its reference words as they were linked, prints the same.
    b = GenieSpirel1964()
    install(b)
    b.machine.reader.mount(
        [
            *octal_word_frames(ACTIVATE_STEX),
            *a.punch,
            *run_tape("PR", activate_stex=False),
        ]
    )
    b.machine.start(SPIREL_ENTRY)
    assert b.machine.run(1_000_000) is Halt.HTR, b.machine.halt_detail
    assert b.machine.printer.lines == a.printer
    assert _table(b, SYMBOL_TABLE) == _table(sa, SYMBOL_TABLE)
    for name in ("K", "XF", "N"):
        assert (
            b.machine.mem[b.lookup(name) or 0]
            == sa.machine.mem[sa.lookup(name) or 0]
        )
    for name in ("TP", "PR"):
        at, bt = sa.lookup(name) or 0, b.lookup(name) or 0
        (fa, na), (fb, nb) = sa.block(at), b.block(bt)
        assert na == nb
        assert b.machine.mem[fb : fb + nb] == sa.machine.mem[fa : fa + na]


def _items(tape: list[int]) -> list[tuple[str, int]]:
    """Return the name and read control word of each named item on TAPE."""
    out = []
    at = 0
    while at < len(tape):
        control = int("".join(str(d) for d in tape[at + 1 : at + 19]), 8)
        at += 19
        n, form, f = control >> 39, control >> 27 & 0o7777, control & 0o77777
        if form == 0o1120:  # VT's zeros: no words
            continue
        count = n * (control >> 15 & 0o7777 or 1) if form == 0o0440 else n
        if not f:
            name = name_word_of(tape[at + 1 : at + 6])
            out.append((name, control))
            at += 6
        at += 1 + 10 * count + 9
    return out


def name_word_of(frames: list[int]) -> str:
    for name in ("K", "XF", "V", "M", "N", "TP", "PR"):
        if name_frames(name) == frames:
            return name
    raise AssertionError(frames)


def test_cntxt_items_are_punched_by_their_kind() -> None:
    a = run_cntxt(sl13=False)
    s = a.spirel
    names = _table(s, SYMBOL_TABLE)
    items = dict(_items(a.punch))
    assert len(items) == len(names)
    scalar = 0o00001_0040_0000_00000
    assert items["K"] == items["XF"] == items["N"] == scalar
    assert items["V"] == 3 << 39 | 0o0240 << 27
    assert items["M"] == 2 << 39 | 0o0440 << 27 | 2 << 15
    for program in ("TP", "PR"):
        n = s.block(s.lookup(program) or 0)[1]
        assert items[program] == n << 39 | 0o0140 << 27

"""Tests for the milestone-2 deferred minors fixed in milestone 3."""

from __future__ import annotations

import subprocess
import sys

import pytest

from r1_emulator.asm import assemble
from r1_emulator.cpu import Halt
from r1_emulator.devices import FLEX_CR, FLEX_UPPER_CASE, flex_frames
from r1_emulator.genie import Dialect, GenieError, parse
from r1_emulator.genie.analyse import analyse_set
from r1_emulator.genie.dialect import not_yet
from r1_emulator.genie.run import run_1964
from r1_emulator.spirel import LISTB6, SAVE_FRAME_1968, Spirel1968, run_tape
from r1_emulator.word import int_to_word

from .support.genie import compile64, compile67, value_of

G64 = Dialect.GENIE_1964
G67 = Dialect.GENIE_1967


def wrap(*lines: str, define: tuple[str, ...] = ()) -> str:
    """Return a definition set holding LINES."""
    head = ["    DEFINE", *(f"    {d}" for d in define)]
    return "\n".join([*head, *lines, "    DEFINE", "LEAVE", ""])


def analyse(text: str, dialect: Dialect = G67) -> None:
    for dset in parse(text, dialect):
        analyse_set(dset, dialect)


# ------------------------------------------------------------ refusals


def test_refusal_messages() -> None:
    # Planner's call 64.
    error = not_yet(3, "ACCEPT", needs="the console typewriter model")
    assert error.message == (
        "not implemented yet: ACCEPT (needs the console typewriter model)"
    )
    assert error.line == 3
    with pytest.raises(ValueError, match="exclusive"):
        not_yet(3, "X", milestone=4, needs="y")


# ----------------------------------------------------------------- DATA


def test_data_case_resets_per_tape() -> None:
    # The first tape's item ends with a comma, typed in upper case, so
    # the reader is left in upper case.  The second tape, typed with no
    # shift, is read from lower case, as every tape begins (SP64 p.32):
    # its 2 is a digit, not the upper-case character of its code.
    cs = compile64(
        wrap("TP(DUMMY).=SEQ", "    INTEGER M", "    DATA M", "END")
    )
    first = run_1964(cs.programs, data="1,")
    assert flex_frames("1,")[-2] == FLEX_UPPER_CASE
    assert first.halt is Halt.HTR, first.detail
    s = first.spirel
    assert value_of(s, cs, "TP", "M") == int_to_word(1)
    m = s.machine
    m.reader.mount([*run_tape("TP"), 2, FLEX_CR])
    m.start(s.reader)
    assert m.run(1_000_000) is Halt.HTR, m.halt_detail
    assert not m.halt_detail
    assert value_of(s, cs, "TP", "M") == int_to_word(2)


def test_data_case_holds_across_added_tape() -> None:
    # Tape added behind the unread frames (`place_tape`) is more of the
    # same tape, so the upper case left by the first item's comma holds:
    # an unshifted 2 is read as its upper-case character, not a digit.
    cs = compile64(
        wrap("TP(DUMMY).=SEQ", "    INTEGER M", "    DATA M", "END")
    )
    first = run_1964(cs.programs, data="1,")
    assert first.halt is Halt.HTR, first.detail
    s = first.spirel
    m = s.machine
    m.place_tape([*run_tape("TP"), 2, FLEX_CR])
    m.start(s.reader)
    m.run(1_000_000)
    assert m.halt_detail == "GENIE: DATA: cannot read 'e'"
    assert value_of(s, cs, "TP", "M") == int_to_word(1)


# ----------------------------------------------------- constant folding

_FOLD_CHILD = """
import time
from r1_emulator.genie import Dialect
from r1_emulator.genie.compiler import compile_source

def wrap(dummy, decl, line):
    return "\\n".join([
        "    DEFINE", f"    {decl}", f"TP({dummy}).=SEQ", f"    {line}",
        "END", "    DEFINE", "LEAVE", "",
    ])

start = time.perf_counter()
cs = compile_source(
    wrap("Z", "INTEGER X", "X = 9^(9^(9^9))"), Dialect.GENIE_1967
)
compile_source(
    wrap("DUMMY", "BOOLEAN T", "T = SL^(9^(9^9))"), Dialect.GENIE_1964
)
print(time.perf_counter() - start)
print(cs.ap1.count("TSR *FXEXP"))
"""


def test_power_fold_is_bounded() -> None:
    # A nested integer power is not folded: no Python big-integer power
    # can stall the compiler.  A child process, since a stalled power
    # cannot be interrupted.
    done = subprocess.run(
        [sys.executable, "-c", _FOLD_CHILD],
        capture_output=True,
        text=True,
        timeout=20,
        check=True,
    )
    seconds, calls = done.stdout.split()
    assert float(seconds) < 1.0
    assert int(calls) == 3  # each power is a call of FXEXP


def test_light_fold_checks_il_and_value() -> None:
    body = "TP(DUMMY).=SEQ", "    BOOLEAN T"
    with pytest.raises(GenieError) as err:
        compile64(wrap(*body, "    T = IL^(10+6)", "END"))
    assert "bits 1-15" in err.value.message
    assert "IL^16" in err.value.message
    with pytest.raises(GenieError, match="SL\\^16"):
        compile64(wrap(*body, "    T = SL^(10+6)", "END"))


# ------------------------------------------------------- 1968 SPIREL


def _ap2_run(control: int, *, stex: bool) -> Spirel1968:
    """Run an AP2 program giving XCWD CONTROL in T7; return the layout."""
    s = Spirel1968()
    words = assemble(
        f" ORG\n CLA CW,U->T7\n TSR *+126\n TRA PF\nCW OCT {control:o}\n END\n"
    ).block()
    s.load_program("PA", words)
    if stex:
        s.activate_stex()
    assert s.execute("PA", [0]) is Halt.HANG
    return s


@pytest.mark.parametrize(
    ("control", "stex"),
    [
        (0o00001_7777_0000_00000, True),  # no such control word
        (0o00001_1150_0000_00241, False),  # 1150 before STEX is active
        (0o00005_0123_0002_00241, True),  # 01yz with z = 3
        (0o00005_0221_0000_00241, True),  # 02yz with z = 1
    ],
)
def test_xcwd_errors_halt(control: int, *, stex: bool) -> None:
    s = _ap2_run(control, stex=stex)
    assert s.machine.halt_detail.startswith("GENIE: XCWD:")


def test_unsave_underflow_halts() -> None:
    s = Spirel1968()
    m = s.machine
    assert m.b[6] == s.block(LISTB6)[0]
    words = assemble(" ORG\n TRA *+137\n END\n").block()
    s.load_program("PA", words)
    assert s.execute("PA", [0]) is Halt.HANG
    assert m.halt_detail == "GENIE: UNSAVE: the B6-list (*112) is empty"


def _save_with_room(room: int) -> Spirel1968:
    """Run SAVE with ROOM words of the B6-list left above B6."""
    s = Spirel1968()
    m = s.machine
    words = assemble(" ORG\n TRA *+136\n NOP\n HTR\n END\n").block()
    s.load_program("PA", words)
    first, length = s.block(LISTB6)
    m.b[6] = first + length - room
    m.r = (1 << 54) - 1
    m.start(s.word_one(s.lookup("PA") or 0))
    m.run(100)
    return s


def test_b6_frame_fitting_exactly_saves() -> None:
    s = _save_with_room(SAVE_FRAME_1968)
    assert s.machine.halt is Halt.HTR, s.machine.halt_detail
    first, length = s.block(LISTB6)
    assert s.machine.b[6] == first + length
    s = _save_with_room(SAVE_FRAME_1968 - 1)
    assert s.machine.halt is Halt.HANG
    assert s.machine.halt_detail == "GENIE: SAVE: the B6-list (*112) is full"


# --------------------------------------------------- function arguments


def test_bare_function_name_only_in_argument_lists() -> None:
    define = ("FUNCTIONS F, P",)
    for body in ("X = F + 1.0", "X = F, Y = 2.0", "X = (F)"):
        with pytest.raises(GenieError, match="argument list"):
            compile67(wrap("TP(Z).=SEQ", f"    {body}", "END", define=define))
    # Planner's call 46: a FUNCTION name stands alone as an argument.
    compile67(
        wrap(
            "F(A)=A+1.0",
            "P(G).=SEQ",
            "    RESULT = G(2.0)",
            "END",
            "TP(Z).=SEQ",
            "    X = P(F)",
            "END",
            define=define,
        )
    )


def test_library_name_alone_as_argument_1967() -> None:
    # 1967 p.16: "A function name, without arguments, may be supplied as
    # an argument to a function which will do the execution", and p.16
    # counts the library's among the functions; LIB67 p.17 gives a
    # library function of one scalar its argument in T7, as a GENIE
    # program takes its single parameter.  So P(SIN) is passed.
    cs = compile67(
        wrap(
            "    FUNCTION P",
            "P(G).=SEQ",
            "    RESULT = G(2.0)",
            "END",
            "TP(Z).=SEQ",
            "    X = P(SIN)",
            "END",
        )
    )
    assert "SIN REF *SIN" in cs.ap1


def test_array_article() -> None:
    with pytest.raises(GenieError, match="right side is an array"):
        analyse(
            wrap(
                "TP(Z).=SEQ",
                "    A = Q",
                "END",
                define=("ARRAY Q", "SCALAR A"),
            )
        )


def test_z_is_typeless() -> None:
    # Final review Minor 3: Z reads 0 (call 42) and has no type.
    cs = compile67(
        wrap(
            "TP(Z).=SEQ",
            "    INTEGER K",
            "    B4 = Z",
            "    K = Z",
            "    A = Z",
            "END",
        )
    )
    assert not [c for c in cs.comments if "unlike types" in c]


# ---------------------------------------------------------------- TITLE


def test_title_labels_count_titles() -> None:
    cs = compile67(
        wrap(
            "TP(Z).=SEQ",
            "    TITLE A LONG FIRST TITLE OF SEVERAL WORDS",
            "    TITLE SHORT",
            "    TITLE X",
            "END",
        )
    )
    labels = [
        line.split()[0]
        for line in cs.ap1.splitlines()
        if line.startswith("←TL")
    ]
    assert labels == ["←TL01", "←TL02", "←TL03"]

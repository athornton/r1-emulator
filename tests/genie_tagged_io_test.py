"""READ takes tagged words and PUNCH writes each word's own tag (GENIE
milestone 4, Task 2; planner's call 116).

SP64 p.31: in the hexad with tag and checksum form, each word is 9
hexads and one tag triad, "1 for tag 1, 2 for tag 2, 3 for tag 3, 4 for
no tag"; "Tags on words are represented on paper tape and reproduced
when the tape is read"; the checksum sums each word's half-words and
its tag triad (p.32).  1967 p.40: READ reads "any tape produced by
PUNCH" and what SPIREL punches with name.  The tape form is SPIREL's in
both eras, so each test runs in 1964 and in 1967.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from r1_emulator.asm import name_word
from r1_emulator.cpu import Halt
from r1_emulator.devices import FLEX_CR, octal_word_frames
from r1_emulator.genie.run import RunResult, run_1964, run_1967
from r1_emulator.genie.runtime import array_control, cells, tagged_frames
from r1_emulator.word import int_to_word

from .support.genie import compile64, compile67

if TYPE_CHECKING:
    from r1_emulator.spirel import GenieSpirel1964, Spirel1968

    type Result = RunResult[GenieSpirel1964] | RunResult[Spirel1968]

_SCALAR = 0o00001_0040_0000_00000  # PUNCH's scalar control word (call 14)
DIALECTS = ("1964", "1967")


def run(
    dialect: str, *body: str, define: tuple[str, ...], tape: list[int]
) -> Result:
    """Run program TP with BODY in DIALECT, TAPE behind the run tape."""
    head = ["    DEFINE", *(f"    {d}" for d in define)]
    entry = "TP(DUMMY).=SEQ" if dialect == "1964" else "TP(Z).=SEQ"
    text = "\n".join([*head, entry, *body, "END", "    DEFINE", "LEAVE", ""])
    if dialect == "1964":
        return run_1964(compile64(text).programs, data_frames=tape)
    return run_1967(compile67(text).programs, data_frames=tape)


def tape(name: str, control: int, words: list[tuple[int, int]]) -> list[int]:
    """Return the frames PUNCH writes of NAME: CONTROL, the name, and
    WORDS, (word, tag) pairs, in the tagged form.
    """
    bits = name_word(name) >> 24
    hexads = [bits >> 6 * (4 - k) & 0o77 for k in range(5)]
    return [
        *octal_word_frames(control),
        FLEX_CR,
        *hexads,
        FLEX_CR,
        *tagged_frames(words),
    ]


def ok(result: Result) -> None:
    assert result.halt is Halt.HTR, result.detail
    assert result.detail == ""


def stored(
    result: Result, name: str, *, scalar: bool = False
) -> list[tuple[int, int]]:
    """Return the (word, tag) pairs of the external NAME, by row."""
    s = result.spirel
    m = s.machine
    at = s.lookup(name)
    assert at is not None
    addresses = [at] if scalar else [a for row in cells(s, at) for a in row]
    return [(m.mem[a], m.tags[a]) for a in addresses]


VECTOR = [(int_to_word(5), 1), (int_to_word(-6), 0), (int_to_word(7), 3)]
MATRIX = [
    (int_to_word(1), 2),
    (int_to_word(2), 0),
    (int_to_word(3), 3),
    (int_to_word(4), 1),
]


@pytest.mark.parametrize("dialect", DIALECTS)
def test_a_tagged_scalar_is_read_and_punched_with_its_tag(
    dialect: str,
) -> None:
    given = tape("K", _SCALAR, [(int_to_word(17), 2)])
    result = run(
        dialect,
        "    READ K",
        "    PUNCH K",
        "    PRINT K",
        define=("INTEGER K",),
        tape=given,
    )
    ok(result)
    assert stored(result, "K", scalar=True) == [(int_to_word(17), 2)]
    assert result.punch == given
    assert [line.split() for line in result.printer] == [["K", "+17"]]


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize(
    ("declare", "control", "words"),
    [
        ("VECTOR V", array_control((3, None)), VECTOR),
        ("MATRIX V", array_control((2, 2)), MATRIX),
    ],
    ids=["vector", "matrix"],
)
def test_tagged_vector_and_matrix_round_trip(
    dialect: str, declare: str, control: int, words: list[tuple[int, int]]
) -> None:
    given = tape("V", control, words)
    result = run(
        dialect, "    READ V", "    PUNCH V", define=(declare,), tape=given
    )
    ok(result)
    assert stored(result, "V") == words
    assert result.punch == given


@pytest.mark.parametrize("dialect", DIALECTS)
def test_untagged_words_clear_the_tags_they_replace(dialect: str) -> None:
    # Triad 4 is "no tag" (SP64 p.31): a word read without one does not
    # keep the tag of the word it replaces.
    first = tape("K", _SCALAR, [(int_to_word(1), 3)])
    second = tape("K", _SCALAR, [(int_to_word(2), 0)])
    result = run(
        dialect,
        "    READ K",
        "    READ K",
        define=("INTEGER K",),
        tape=first + second,
    )
    ok(result)
    assert stored(result, "K", scalar=True) == [(int_to_word(2), 0)]


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("passes", [3, 300])
def test_read_and_punch_tagged_words_in_a_for_loop(
    dialect: str, passes: int
) -> None:
    tapes = []
    for k in range(passes):
        words = [(int_to_word(k), k % 4), (int_to_word(-k), (k + 1) % 4)]
        tapes += tape("V", array_control((2, None)), words)
    result = run(
        dialect,
        "    INTEGER J",
        f"    FOR J = 1, 1, {passes}",
        "    READ V",
        "    PUNCH V",
        "    REPEAT",
        define=("VECTOR V",),
        tape=tapes,
    )
    ok(result)
    assert result.punch == tapes


@pytest.mark.parametrize("dialect", DIALECTS)
def test_a_bad_checksum_still_fails(dialect: str) -> None:
    given = tape("V", array_control((3, None)), VECTOR)
    given[-1] ^= 1
    result = run(dialect, "    READ V", define=("VECTOR V",), tape=given)
    assert result.halt is Halt.HANG
    assert result.detail == "GENIE: READ V: bad checksum"


@pytest.mark.parametrize("dialect", DIALECTS)
def test_the_checksum_covers_the_tag(dialect: str) -> None:
    # SP64 p.32: the checksum adds each word's tag representation, so a
    # tag changed on the tape alone is caught.
    given = tape("K", _SCALAR, [(int_to_word(17), 2)])
    triad = len(given) - 10
    assert given[triad] == 2
    given[triad] = 3
    result = run(dialect, "    READ K", define=("INTEGER K",), tape=given)
    assert result.halt is Halt.HANG
    assert result.detail == "GENIE: READ K: bad checksum"


@pytest.mark.parametrize("dialect", DIALECTS)
@pytest.mark.parametrize("triad", [0, 5, 0o77])
def test_a_tag_triad_outside_1_to_4_is_an_error(
    dialect: str, triad: int
) -> None:
    given = tape("K", _SCALAR, [(int_to_word(17), 0)])
    given[len(given) - 10] = triad
    result = run(dialect, "    READ K", define=("INTEGER K",), tape=given)
    assert result.halt is Halt.HANG
    assert result.detail == (
        f"GENIE: READ K: tag triad {triad:o} is not 1-4 (SP64 p.31)"
    )


_FUNCTION = """    DEFINE
    FUNCTION F
F(X).=SEQ
    RESULT = SQR(X)*2.0
END
TP(Z).=SEQ
    {body}
END
    DEFINE
LEAVE
"""


def test_a_function_block_keeps_its_tags() -> None:
    # 1967's PUNCH and READ of a function (reconstruction function-punch)
    # use the same tagged form: a tag on a word of the block goes out
    # and comes back, beside the unlinked reference word.
    punched = run_1967(
        compile67(_FUNCTION.format(body="PUNCH F")).programs, entry="TP"
    )
    ok(punched)
    frames = punched.punch
    head = 26  # CR, the control word, CR, the name, CR
    n = int("".join(map(str, frames[1:19])), 8) >> 39
    words = []
    for k in range(n):
        word = 0
        for frame in frames[head + 10 * k : head + 10 * k + 9]:
            word = word << 6 | frame
        words.append((word, 0))
    words[0] = (words[0][0], 3)  # the reference word to SQR
    words[-1] = (words[-1][0], 1)
    given = [*frames[:head], *tagged_frames(words)]
    result = run_1967(
        compile67(_FUNCTION.format(body="READ F\n    PUNCH F")).programs,
        entry="TP",
        data_frames=given,
    )
    ok(result)
    assert result.punch == given
    s = result.spirel
    at = s.lookup("F")
    assert at is not None
    first, length = s.block(at)
    refs = n - length
    tags = s.machine.tags[first - refs : first + length]
    assert tags[0] == 3
    assert tags[-1] == 1
    assert set(tags[1:-1]) == {0}

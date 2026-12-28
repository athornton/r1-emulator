"""Peripheral devices: paper tape reader and punch, line printer.

Paper tape frames are 7-bit integers, channel 1 in bit 0.  Flexowriter
codes are from BMO Table 1; the octal digits 0-7 are frames 000-007, so a
tape of typed octal numbers can be read directly with RTR.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, ClassVar

if TYPE_CHECKING:
    from .cpu import Machine

FLEX_CR = 0o024
FLEX_TAB = 0o025
FLEX_SPACE = 0o014
FLEX_BACKSPACE = 0o026
FLEX_UPPER_CASE = 0o074
FLEX_LOWER_CASE = 0o076
FLEX_FEED = 0o130
FLEX_STOP = 0o127
FLEX_DELETE = 0o177


def _flex_table(digit_keys: str, pairs: dict[str, int]) -> dict[str, int]:
    table = {chr(ord(digit_keys[0]) + k): 0o40 + k for k in range(26)}
    table.update(pairs)
    return table


# BMO Table 1, "Flexowriter codes" (VII-22/23, PDF p.48-49): the code of
# each key in lower and in upper case.  The upper-case Greek letters and
# the pi key are left out: nothing here types them.
FLEX_LOWER: dict[str, int] = _flex_table(
    "a",
    {str(d): d for d in range(10)}
    | {"+": 0o20, "-": 0o21, "<": 0o72, ".": 0o37, "=": 0o36, "×": 0o35},
)
"""Lower-case characters and their Flexowriter codes (BMO Table 1)."""

FLEX_UPPER: dict[str, int] = _flex_table(
    "A",
    {"(": 0o00, ")": 0o01, "*": 0o02, "#": 0o03, "/": 0o20, "→": 0o21}
    | {"≤": 0o72, ",": 0o37, "|": 0o36},
)
"""Upper-case characters and their Flexowriter codes (BMO Table 1)."""

_FLEX_CASE_FREE = {" ": FLEX_SPACE, "\n": FLEX_CR, "\t": FLEX_TAB}

# BMO Table 2 (printer codes).  Symbols that cannot be read reliably from
# the scan are given as "?".  75 is the left arrow (BMO p.51, Table 2
# cont'd, VII-25); so EXAMPLE3's reference word for ←INOU is
# 755055566440000000 (1967 p.70), and "ditto" prints as ←←←←← (1967 p.39).
#
# The comma is 37 as well as 32: *120's scope font draws 37 as a comma
# (102726235 p.18), and the assemblers of 1964 and 1968 coded the comma in
# BCD text as 37 (*225 words 273 and 275, p.92; *226 words 342 and 344,
# p.83; the user's ruling, 2026-12-28).  Text is turned into hexads with
# 37 (`PRINTER_COMMA`); 32, Table 2's reading, still prints as a comma.
PRINTER_CHARS = (
    "0123456789abcdef"  # 00-17
    "+-/.?×?*Δ*,()×=,"  # 20-37 (several uncertain)
    "ABCDEFGHIJKLMNOP"  # 40-57
    "QRSTUVWXYZ<>↑←+'"  # 60-77 (several uncertain)
)

PRINTER_COMMA = 0o37
"""The comma's printer code when text is turned into hexads (see above)."""


@dataclass
class TapeReader:
    """Paper tape reader: a list of frames and the reading position."""

    frames: list[int] = field(default_factory=list)
    pos: int = 0
    # Counts the tapes mounted: `append` adds to the tape in the reader,
    # so a reader of the tape's state can tell a new tape from more of
    # the same one.
    mounts: int = 0

    def mount(self, frames: list[int]) -> None:
        self.frames = list(frames)
        self.pos = 0
        self.mounts += 1

    def append(self, frames: list[int]) -> None:
        """Add frames behind those not yet read, discarding those read."""
        self.frames = self.frames[self.pos :] + list(frames)
        self.pos = 0

    def next_frame(self) -> int | None:
        if self.pos >= len(self.frames):
            return None
        frame = self.frames[self.pos]
        self.pos += 1
        return frame


@dataclass
class TapePunch:
    """Paper tape punch: the frames punched so far."""

    frames: list[int] = field(default_factory=list)

    def punch(self, frame: int) -> None:
        self.frames.append(frame & 0o177)


class TapeError(Exception):
    """Raised when a tape operation runs off the load point."""


@dataclass(frozen=True)
class Marker:
    """A marker on the tape, written by WMK and found by SMK (0-377 octal)."""

    value: int


@dataclass(frozen=True)
class TapeWord:
    """A 54-bit word with its tag bits, as written on tape."""

    word: int
    tag: int = 0


@dataclass
class MagTape:
    """In-memory magnetic tape: markers and words, and the head position.

    ``position`` is the gap between items, so 0 is the load point and
    ``len(items)`` is the end of the written tape.
    """

    items: list[Marker | TapeWord] = field(default_factory=list)
    position: int = 0
    not_write: bool = False

    def rewind(self) -> None:
        self.position = 0

    def _write(self, new: list[Marker | TapeWord], *, backward: bool) -> None:
        n = len(new)
        if backward:
            if self.position - n < 0:
                raise TapeError("write backward past the load point")
            self.items[self.position - n : self.position] = new
            self.position -= n
        else:
            self.items[self.position : self.position + n] = new
            self.position += n

    def write_words(self, words: list[TapeWord], *, backward: bool) -> None:
        self._write(list(words), backward=backward)

    def write_marker(self, value: int, *, backward: bool) -> None:
        self._write([Marker(value & 0o377)], backward=backward)

    def read_words(
        self, n: int, *, backward: bool, through_markers: bool = False
    ) -> list[TapeWord]:
        """Read up to n words, returned front to back."""
        out: list[TapeWord] = []
        step = -1 if backward else 1
        while len(out) < n:
            index = self.position - 1 if backward else self.position
            if not 0 <= index < len(self.items):
                break
            item = self.items[index]
            if isinstance(item, Marker):
                if not through_markers:
                    break
            else:
                out.append(item)
            self.position += step
        if backward:
            out.reverse()
        return out

    def search(self, value: int, *, backward: bool) -> bool:
        """Move past the next marker with this value; False if none."""
        target = Marker(value & 0o377)
        if backward:
            while self.position > 0:
                self.position -= 1
                if self.items[self.position] == target:
                    return True
            return False
        while self.position < len(self.items):
            self.position += 1
            if self.items[self.position - 1] == target:
                return True
        return False

    def markers(self) -> list[tuple[int, int]]:
        return [
            (i, item.value)
            for i, item in enumerate(self.items)
            if isinstance(item, Marker)
        ]


@dataclass
class Printer:
    """Line printer (BMO VII-21, AL68 p.14-15).

    Print orders overprint the current line; a spacing order (OP3 != 0)
    advances the paper, emitting the current line (blank if nothing was
    printed).  A skip to the page mark (OP3 = 7) emits the current line
    if anything was printed on it and otherwise just starts a new page,
    which is not recorded.
    """

    lines: list[str] = field(default_factory=list)
    current: list[str] | None = None

    # OP2: 1 prints codes 00-37 and 2 codes 00-77 (BMO).  3 (PRO) prints the
    # ten digit codes 0-9.  INFERRED from the 2/15/64 discriminator test: its
    # printout shows the digits 8 and 9, and the program clears only the
    # matrix words for codes 0-11 before each PRO, with test patterns in
    # the words for codes 12 up.  (The AL68 scan reads "0-7".)
    CODES: ClassVar[dict[int, int]] = {0: 0, 1: 0o40, 2: 0o100, 3: 10}

    def order(self, machine: Machine, op2: int, op3: int) -> None:
        ncodes = self.CODES[op2 & 3]
        if ncodes:
            if self.current is None:
                self.current = [" "] * 108
            matrix_chars(machine, machine.m, ncodes, self.current)
        if op3 == 7 and self.current is None:
            return
        if op3:
            self.lines.append("".join(self.current or []).rstrip())
            self.current = None


def matrix_chars(
    machine: Machine, base: int, ncodes: int, line: list[str]
) -> None:
    """Overprint ``line`` with the print matrix at ``base``.

    The matrix holds two words per printer code, 108 bits for the 108
    positions: a 1 prints the code at that position (BMO VII-21).  Codes
    from 0 to ``ncodes - 1`` are printed, in order.
    """
    for code in range(ncodes):
        pattern = (machine.read(base + 2 * code) << 54) | machine.read(
            base + 2 * code + 1
        )
        if not pattern:
            continue
        for col in range(108):
            if pattern >> (107 - col) & 1:
                line[col] = PRINTER_CHARS[code]


def flex_frames(text: str) -> list[int]:
    """Return the frames that type ``text`` on the Flexowriter.

    The frames start with a lower-case shift and shift case only when a
    character needs it; a newline is a carriage return (BMO Table 1).

    Raises
    ------
    ValueError
        If a character has no Flexowriter code.
    """
    frames = [FLEX_LOWER_CASE]
    upper = False
    for ch in text:
        if ch in _FLEX_CASE_FREE:
            frames.append(_FLEX_CASE_FREE[ch])
            continue
        if ch in FLEX_LOWER:
            want, code = False, FLEX_LOWER[ch]
        elif ch in FLEX_UPPER:
            want, code = True, FLEX_UPPER[ch]
        else:
            msg = f"no Flexowriter code for {ch!r}"
            raise ValueError(msg)
        if want != upper:
            frames.append(FLEX_UPPER_CASE if want else FLEX_LOWER_CASE)
            upper = want
        frames.append(code)
    return frames


def octal_word_frames(word: int) -> list[int]:
    """CR followed by the 18 octal digits of ``word``."""
    digits = f"{word:018o}"
    return [FLEX_CR] + [int(d) for d in digits]


def self_loading_tape(
    origin: int, words: list[int], start_order: int
) -> list[int]:
    """Build a tape that loads with the console LOAD switch.

    The loader order ``00 60001 00 4001 <origin-1>`` (RTR with store, M
    modified by CC=1 each repetition) is obeyed in repeat mode until a stop
    code.  The word after the stop code is left in U, stored once more and
    then fetched from address 1 (U) as the next instruction, so it should be
    a transfer to the program.  INFERRED from BMO XII-5 and the
    12/09/66 TREE listing, whose last word is ``00 01000 04 4000 00100``.
    """
    loader = 0o00_60001_00_4001_00000 | ((origin - 1) & 0o77777)
    frames = [FLEX_FEED] * 10
    frames += octal_word_frames(loader)
    for w in words:
        frames += octal_word_frames(w)
    frames.append(FLEX_STOP)
    frames += octal_word_frames(start_order)
    frames += [FLEX_FEED] * 10
    return frames

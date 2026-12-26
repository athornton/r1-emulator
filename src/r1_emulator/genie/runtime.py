"""What the Python stand-ins of both GENIE runtimes share.

The 1964 Genie SPIREL routines (`runtime64`) and the 1967 library
(`runtime67`) are lost; their stand-ins are written in Python.  This
module holds what they have in common, typed against `GenieSpirel`:

- how a stand-in stops the run (`fail`, planner's call 13) and returns
  a function's result in U and T7 (`result`, `float_result`), and
  makes a result's word, or stops if none holds it (`result_word`);
- SPIREL's decimal print form and PRINT's lines (`format_number`,
  `format_lines`, `print_lines`; planner's call 9);
- the I/O parameter words (`decode_parameter`; planner's call 8);
- DATA's reader of decimal numbers (`read_decimal`), with the integer
  limit and exponent letters of each dialect (1964 p.31: 2^15, ``e`` or
  ``*``; 1967 p.38: 2^14, ``*``, planner's call 56);
- PUNCH and READ in SPIREL's tagged hexad form, of a scalar
  (`punch_scalar`, `read_scalar`; planner's call 14) and of a vector or
  matrix (`punch_array`, `read_array`; planner's call 73);
- vectors and matrices in their standard forms, made through the
  transcribed STEX (`call_stex`, `create`, `cells`, `rows`).

None of this is the original code.
"""

from __future__ import annotations

import math
import weakref
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from ..asm import AP2_SPECIAL_AP1, printer_char
from ..cpu import Halt, Machine, light
from ..devices import (
    FLEX_CR,
    FLEX_FEED,
    FLEX_LOWER,
    FLEX_LOWER_CASE,
    FLEX_SPACE,
    FLEX_TAB,
    FLEX_UPPER,
    FLEX_UPPER_CASE,
    octal_word_frames,
)
from ..spirel import DITTO, DITTO_BITS, codeword
from ..word import (
    SHORT_MASK,
    WORD_MASK,
    float_value,
    float_word,
    int_to_word,
    mant_to_int,
    oc_add,
)
from .library import Shape
from .reconstruction import used, used_by

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from ..spirel import GenieSpirel

__all__ = [
    "DITTO",
    "DITTO_BITS",
    "INTEGER_RANGE",
    "NAME_BITS",
    "PROGRAM_FORM",
    "SCALAR_CONTROL",
    "SL14",
    "STAR",
    "Operand",
    "StandIn",
    "Tape",
    "accumulator_or",
    "array_control",
    "array_dimensions",
    "call_stex",
    "cells",
    "create",
    "data_array",
    "decimal_word",
    "decode_parameter",
    "dimensions",
    "error_line",
    "fail",
    "fill",
    "float_result",
    "format_lines",
    "format_number",
    "number",
    "print_lines",
    "punch_array",
    "punch_scalar",
    "punch_words",
    "read_array",
    "read_decimal",
    "read_scalar",
    "read_tagged",
    "read_words",
    "result",
    "result_word",
    "return_via_pf",
    "rows",
    "tagged_frames",
]

NAME_BITS = ((1 << 30) - 1) << 24  # bits 1-30: the name in hexads
STAR = 1 << 23  # bit 31, the * bit of a reference word or codeword
_PF_BIT = 1 << 7  # PF in an order's BM field (B-series register 7)
INTEGER_RANGE = 1 << 47  # an integer is the 48-bit mantissa
SL14 = light(14)  # off: DATA monitors each item (1964 p.32; 1967 p.38)
_HALF = (1 << 27) - 1
_NO_TAG = 4  # the tag triad of a word with no tag (SP64 p.31)
SCALAR_CONTROL = 0o00001_0040_0000_00000  # planner's call 14
# Read forms (wxyz) of the control words PUNCH writes, mode y = 4
# (SP68 p.20-21): a scalar's, a standard vector's, a standard matrix's.
_SCALAR_FORM, _VECTOR_FORM, _MATRIX_FORM = 0o0040, 0o0240, 0o0440
_READ_FORMS = (_SCALAR_FORM, _VECTOR_FORM, _MATRIX_FORM)
PROGRAM_FORM = 0o0140  # a program block's (reconstruction function-punch)


@dataclass(frozen=True)
class StandIn:
    """A runtime routine of 1964 Genie SPIREL provided in Python."""

    number: int  # codeword address
    name: str  # e.g. "SIN"
    routine: Callable[[GenieSpirel, Machine], None]
    source: str  # e.g. "1964 p.14, p.54"
    reconstruction: str | None = None
    """The id of the reconstruction the routine is as a whole, if it is
    one (planner's call 114); running it records the id.
    """

    def run(self, s: GenieSpirel, m: Machine) -> None:
        """Run the routine on S, recording its reconstruction if any."""
        if self.reconstruction is not None:
            used(s, self.reconstruction)
        self.routine(s, m)


@dataclass(frozen=True)
class Operand:
    """One I/O parameter word, decoded (planner's call 8).

    ``address`` is the value's location for a scalar, or the codeword's
    address for a vector or matrix.
    """

    name: str
    kind: Literal["scalar", "array"]
    address: int


def fail(m: Machine, message: str) -> None:
    """Stop the run with ``"GENIE: <message>"`` (planner's call 13).

    RECONSTRUCTION error-halts: what a runtime routine does with an
    error that no page covers. Evidence: the 1964 notes name the Genie
    SPIREL routines and what they compute (1964 p.14, p.54-55) but not
    what they did on an error; LIB67 p.4-5 and the routines' pages give
    the 1967 library's listed errors, which print a line and go on
    (reconstruction library-error-line), and say nothing of others,
    such as a result too large for a word. Ours: the run stops,
    `Halt.HANG` with the detail ``GENIE: <message>``, the message our
    own unless it cites a page; the printed lines are kept.
    """
    used_by(m, "error-halts")
    m.halt = Halt.HANG
    m.halt_detail = f"GENIE: {message}"


def error_line(m: Machine, name: str, what: str) -> None:
    """Print the library's error line ``ERROR IN NAME WHAT`` and go on
    (LIB67 p.4-5; planner's call 32).  WHAT is ``OPERAND``,
    ``DIMENSIONS``, ``SINGULAR``, ``DEPENDENT``, ``PARAMETERS``,
    ``LIMITS`` or ``ARGUMENT x``.  `matrices` exports
    it as `matrices.error_line`; `forms` takes it from here.

    RECONSTRUCTION library-error-line: what the 1967 library prints for
    an error. Evidence: LIB67 p.4-5 and the routines' pages (p.88 FIX,
    p.96 INV, p.103 MADD and others) say that a routine "prints error
    message" and give the result; the message's text, ←ERPR's, is lost
    (planner's call 32). Ours: the printer line ``ERROR IN NAME WHAT``,
    WHAT being ``ARGUMENT x`` with x as PRINT prints it, ``OPERAND``,
    ``DIMENSIONS``, ``SINGULAR``, ``DEPENDENT`` (ORTHOG), ``PARAMETERS``
    (FFTC's forbidden combinations, LIB67 p.87) or ``LIMITS`` (FTRAN's
    and ITRAN's, p.91, p.98), and the run goes on.
    """
    used_by(m, "library-error-line")
    m.printer.lines.append(f"ERROR IN {name} {what}")


def return_via_pf(m: Machine) -> None:
    """Return from a stand-in entered by TSR."""
    m.b[0] = m.b[7]


def result(m: Machine, word: int) -> None:
    """Leave a function's result in U and T7, and return through PF."""
    m.a[1] = m.a[7] = word & WORD_MASK
    return_via_pf(m)


def result_word(m: Machine, name: str, x: float) -> int | None:
    """Return X as an R1 word, or stop the run and return None if no word
    holds it: every stand-in's result goes through here.

    An int is an integer word, which holds magnitudes below 2^47.  A
    float is a floating word, whose exponent is within 256^+-31
    (`word.float_word`).  Out of range either way, the run stops naming
    NAME, "the result is too large" or, for a nonzero float below the
    range, "too small" (planner's call 13).  The hardware's FMP gives 0
    on underflow, but the library manuals say nothing of a result too
    small, so a stand-in stops, as it does for one too large.
    """
    if isinstance(x, int):
        if abs(x) < INTEGER_RANGE:
            return int_to_word(x)
        fail(m, f"{name}: the result is too large")
        return None
    try:
        if not math.isfinite(x):
            raise OverflowError(x)
        return float_word(x)
    except OverflowError:
        size = "small" if math.isfinite(x) and abs(x) < 1 else "large"
        fail(m, f"{name}: the result is too {size}")
        return None


def float_result(m: Machine, name: str, x: float) -> None:
    """Return X as a function's result, or stop if no R1 word holds it."""
    word = result_word(m, name, x)
    if word is not None:
        result(m, word)


def number(word: int) -> int | float:
    """Return a word's value: an integer if its exponent field is +0."""
    return mant_to_int(word) if word >> 48 == 0 else float_value(word)


# ------------------------------------------------------------ printing


def format_number(word: int) -> str:
    """Return a word in SPIREL's decimal print form (planner's call 9).

    A word whose exponent field is +0 is an integer (BMO XI-5), printed
    ``±d...``; ones'-complement minus zero prints as ``-0``.  Any other
    word is a float, printed as ``f"{x:+.12e}"``.
    """
    word &= WORD_MASK
    if word >> 48 == 0:
        negative = bool(word >> 47 & 1)
        return f"{'-' if negative else '+'}{abs(mant_to_int(word))}"
    return f"{float_value(word):+.12e}"


def format_lines(
    name: str, shape: Shape, rows: Sequence[Sequence[int]] | None
) -> list[str]:
    """Return the printer lines of PRINT NAME (planner's call 9).

    ROWS are the words: one row of one word for a scalar, one row for a
    vector, a row per matrix row.  None is a null codeword, which prints
    the name line only.  NAME is as the parameter word holds it, in its
    AP1 spelling: ``h`` prints as ``.H`` (call 8); a 1967 register name
    as itself, ``X``, not its label ``X.`` (call 117).

    RECONSTRUCTION print-layout-1964: the lines PRINT makes in 1964
    GENIE. Evidence: 1964 p.32 has PRINT put named scalars and
    non-scalars on the line printer, labelled by their names, but gives
    no layout; SP64 p.21 gives SPIREL's decimal print forms, and BMO
    XI-5 makes a word with exponent field +0 an integer; the parameter
    word has no room for a type (planner's call 8). Ours: the name in
    six columns, then ``+4.690000000000e+01`` for a float and ``+d...``
    for an integer (``-0`` for minus zero); a vector or matrix is a line
    with its name, then lines of up to five numbers, each right-aligned
    in 19 columns, led by the octal index of the first (``i,j`` for a
    matrix); a null codeword prints the name line only; Booleans print
    as integers (TRUE ``-0``, FALSE ``-1``); names in their AP1 spelling.
    """
    if shape is Shape.SCALAR:
        if rows is None:
            msg = "a scalar has a value"
            raise ValueError(msg)
        return [f"{name:<6}{format_number(rows[0][0])}"]
    lines = [name]
    for i, row in enumerate(rows or (), 1):
        for j in range(0, len(row), 5):
            if shape is Shape.VECTOR:
                prefix = f"{j + 1:>5o} "
            else:
                prefix = f"{i:o},{j + 1:o}".rjust(5) + " "
            nums = row[j : j + 5]
            lines.append(
                prefix + " ".join(f"{format_number(w):>19}" for w in nums)
            )
    return lines


def print_lines(s: GenieSpirel, operand: Operand) -> list[str]:
    """Return the printer lines of PRINT for OPERAND, read from memory.

    A vector or matrix is read through its codeword; its ``*`` bit tells
    a matrix (1964 p.82).  A null codeword prints the name only.
    """
    used(s, "print-layout-1964")
    mem = s.machine.mem
    if operand.kind == "scalar":
        return format_lines(
            operand.name, Shape.SCALAR, [[mem[operand.address]]]
        )
    shape = Shape.MATRIX if mem[operand.address] & STAR else Shape.VECTOR
    return format_lines(operand.name, shape, rows(s, operand.address))


# --------------------------------------------------------- parameter words


def _name(word: int) -> str:
    bits = word >> 24
    return "".join(
        printer_char(bits >> 6 * (4 - k) & 0o77) for k in range(5)
    ).rstrip()


def decode_parameter(m: Machine, at: int) -> Operand:
    """Decode the I/O parameter word at AT (planner's call 8).

    Bits 1-30 hold the name; bits 31-54 an order's IA, BM and M:

    - ``*PF+(k-1)``, IA set: a scalar parameter;
    - ``PF+(k-1)``: a non-scalar parameter;
    - a CC-relative address: an external's reference word, known by
      having the parameter word's name in its bits 1-30 (scalar unless
      its ``*`` bit is set), or else an internal scalar's label.

    A 1967 register name is ``R`` in both, not its AP1 label ``R.``
    (planner's calls 42 and 117).  A 1967 parameter word holds ``TT``
    for TT, whose reference word holds the Symbol Table name ``TT.``
    (call 15), and is matched to it by that name plus ``.``.
    """
    word = m.mem[at]
    bm = word >> 15 & 0o377
    address = word & SHORT_MASK
    for reg in range(8):
        if bm >> reg & 1:
            base = at + 1 if reg == 0 else m.b[reg]  # CC as the order sees it
            address = oc_add(address, base, 15)
    name = _name(word)
    if word & STAR:
        return Operand(name, "scalar", m.mem[address] & SHORT_MASK)
    if bm & _PF_BIT:
        return Operand(name, "array", m.mem[address] & SHORT_MASK)
    target = m.mem[address]
    if target & NAME_BITS == word & NAME_BITS or (
        name in AP2_SPECIAL_AP1 and _name(target) == name + "."
    ):
        kind: Literal["scalar", "array"] = (
            "array" if target & STAR else "scalar"
        )
        return Operand(name, kind, target & SHORT_MASK)
    return Operand(name, "scalar", address)


# ---------------------------------------------------------------- DATA


class Tape:
    """The reader, as the I/O program reads it."""

    def __init__(self, m: Machine) -> None:
        self.reader = m.reader

    def frame(self, *, skip_case: bool = False) -> int | None:
        """Return the next frame that is not a feed (or a case shift)."""
        while (frame := self.reader.next_frame()) is not None:
            if frame == FLEX_FEED:
                continue
            if skip_case and frame in (FLEX_LOWER_CASE, FLEX_UPPER_CASE):
                continue
            return frame
        return None

    def hexads(self, count: int) -> int | None:
        """Return COUNT hexad frames as one number, or None at the end."""
        value = 0
        for _ in range(count):
            frame = self.frame()
            if frame is None:
                return None
            value = value << 6 | frame & 0o77
        return value


_LOWER_CODES = {code: ch for ch, code in FLEX_LOWER.items()}
_UPPER_CODES = {code: ch for ch, code in FLEX_UPPER.items()}
_NUMBER_CHARS = set("0123456789.+-e*")
_ENDS = {FLEX_CR, FLEX_TAB}


# The case DATA's reader is in, kept from item to item: a tape is typed
# with a shift only where the case changes.  Lower case at first on each
# tape: the state is kept with the count of the tape it was read from,
# and a tape mounted since starts again in lower case.  Tape added behind
# the unread frames (`place_tape`) is more of the same tape.
_DATA_UPPER: weakref.WeakKeyDictionary[GenieSpirel, tuple[int, bool]] = (
    weakref.WeakKeyDictionary()
)


def read_decimal(
    s: GenieSpirel, m: Machine, *, integer_limit: int, exponents: str
) -> int | str:
    """Read one DATA number; return its word, or an error message.

    The reader is in lower case at the start of each tape, as SPIREL's
    decimal tapes begin (SP64 p.32); case shifts change the case, which
    holds from one item to the next, and are not part of a number.
    Spaces are skipped, and CR, tab or comma ends a number (1964 p.31,
    1967 p.38, planner's call 17).  Ends before the first character are
    skipped (our choice).  A ``.`` or an exponent makes it floating;
    otherwise it is an integer, below INTEGER_LIMIT in size.  EXPONENTS
    are the letters that may start an exponent: ``"e*"`` in 1964 (SP64
    p.32), ``"*"`` in 1967 (p.38), where an ``e`` is planner's call 56's
    error.

    RECONSTRUCTION data-reader: how DATA's reader takes the frames
    around and between numbers. Evidence: 1964 p.31 names CR, tab and
    comma as the ends of a number, and 1967 p.38 the same; SP64 p.32
    has SPIREL's decimal tapes begin in lower case; no page says what
    the reader does with spaces, with ends before a number, with a case
    shift from one item to the next, or with ``-0``. Ours: spaces are
    skipped; ends before a number's first character are skipped; the
    reader starts each tape in lower case and a case shift holds from
    one item to the next of the same tape; the integer ``-0`` is stored
    as +0 (planner's call 17).
    """
    used(s, "data-reader")
    tape = Tape(m)
    mounts = m.reader.mounts
    kept, upper = _DATA_UPPER.get(s, (mounts, False))
    if kept != mounts:
        upper = False  # a tape mounted since
    text = ""
    while True:
        frame = tape.frame()
        if frame is None:
            return "DATA: the data tape ended"
        if frame in (FLEX_LOWER_CASE, FLEX_UPPER_CASE):
            upper = frame == FLEX_UPPER_CASE
            _DATA_UPPER[s] = mounts, upper
            continue
        if frame == FLEX_SPACE:
            continue
        ch = (_UPPER_CODES if upper else _LOWER_CODES).get(frame & 0o77)
        if frame in _ENDS or ch == ",":
            if text:
                break
            continue
        if ch is None or ch not in _NUMBER_CHARS:
            return f"DATA: frame {frame:03o} is not part of a number"
        text += ch
    return decimal_word(text, integer_limit=integer_limit, exponents=exponents)


def decimal_word(
    text: str, *, integer_limit: int, exponents: str
) -> int | str:
    """Return the word of DATA's number TEXT, read by `read_decimal`'s
    rules, or an error message.  1967 GENIE's ACCEPT reads typed numbers
    with it too.
    """
    if "e" in text and "e" not in exponents:
        return "DATA: the exponent e is 1964 GENIE (1967 p.38 writes *)"
    text = text.replace("*", "e")
    try:
        if "." in text or "e" in text:
            x = float(text)
            if not math.isfinite(x):  # which float_word refuses
                raise OverflowError(text)
            return float_word(x)
        value = int(text)
    except ValueError:
        return f"DATA: cannot read {text!r}"
    except OverflowError:
        return f"DATA: {text} is too large"
    if abs(value) >= integer_limit:
        power = integer_limit.bit_length() - 1
        return f"DATA: the integer {value} is 2^{power} or more"
    return int_to_word(value)


# ---------------------------------------------------------- PUNCH, READ


def _checksum(word: int, tag: int) -> int:
    """SP64 p.32: left half-word plus right half-word plus tag triad."""
    total = oc_add(word >> 27, word & _HALF, 54)
    return oc_add(total, tag, 54)


def _hexad_frames(value: int, count: int) -> list[int]:
    return [value >> 6 * (count - 1 - k) & 0o77 for k in range(count)]


def punch_words(
    m: Machine, control: int, name_bits: int, words: Sequence[tuple[int, int]]
) -> None:
    """PUNCH a named block in SPIREL's tagged hexad form (y = 4).

    A CR and CONTROL as 18 octal digits, a CR and the name as 5 hexads,
    a CR and each of WORDS, a (word, tag) pair, as 9 hexads and its tag
    triad (`tagged_frames`), the words adjacent, then the checksum of
    them all as 9 hexads (SP68 p.60-62; planner's calls 14 and 116).

    RECONSTRUCTION punch-tape-form: the frames PUNCH punches, for a
    scalar, vector or matrix, in 1964 and 1967. Evidence:
    1964 p.32 has PUNCH punch "in SPIREL's form" for READ to read back,
    and SP64 p.31-32 gives the tagged hexad form, its tag triads and
    checksum; SP68 p.20-21 gives the read control words, mode y = 4,
    without explaining R's first triad, and SP68 p.61 has a spill of 25
    before the data; no page gives the control word GENIE's PUNCH
    writes. Ours: the control word ``00001 0040 0000 00000`` for a
    scalar, ``nnnnn 0240 0000 00000`` for a standard vector and
    ``nnnnn 0440 cccc 00000`` for a standard matrix, the columns in the
    12-bit R field, each after a CR; a CR and the name as 5 hexads; one
    CR as the spill before the words; the words with their own tags
    (SP64 p.31: "Tags on words are represented on paper tape", tag
    triad 4 for none; planner's call 116); the checksum. READ takes only
    this form (`read_words`).
    """
    used_by(m, "punch-tape-form")
    frames = octal_word_frames(control)
    frames += [FLEX_CR, *_hexad_frames(name_bits >> 24, 5), FLEX_CR]
    frames += tagged_frames(words)
    for frame in frames:
        m.punch.punch(frame)


def tagged_frames(words: Sequence[tuple[int, int]]) -> list[int]:
    """Return the frames of WORDS, each a (word, tag) pair, in SPIREL's
    hexad with tags and checksum form: each word as 9 hexads and its tag
    triad (1-3, or 4 for no tag), the words adjacent, then the checksum
    of them all as 9 hexads (SP64 p.31-32).
    """
    frames: list[int] = []
    total = 0
    for word, tag in words:
        triad = tag or _NO_TAG
        frames += [*_hexad_frames(word, 9), triad]
        total = oc_add(total, _checksum(word, triad), 54)
    return [*frames, *_hexad_frames(total, 9)]


def punch_scalar(m: Machine, operand: Operand, name_bits: int) -> None:
    """PUNCH one scalar in SPIREL's tagged hexad form, with its tag
    (planner's calls 14 and 116).
    """
    at = operand.address
    punch_words(m, SCALAR_CONTROL, name_bits, [(m.mem[at], m.tags[at])])


def read_words(
    m: Machine, name: str, name_bits: int, *, program: bool = False
) -> tuple[int, list[tuple[int, int]]] | str:
    """READ a named block as `punch_words` writes it (1964 p.33).

    Return the control word and the words, each a (word, tag) pair, or
    an error.  A tag triad 1-3 is that tag, 4 no tag (0); any other
    frame is an error (SP64 p.31; planner's call 116).  The control
    word must be one PUNCH writes: ``00001 0040``, ``nnnnn 0240`` or
    ``nnnnn 0440 cccc``, with F null (reconstruction punch-tape-form);
    for a PROGRAM, ``nnnnn 0140 kkkk`` (reconstruction function-punch).
    """
    used_by(m, "punch-tape-form")
    tape = Tape(m)
    control = _read_control(tape, name, program=program)
    if isinstance(control, str):
        return control
    dims = array_dimensions(control)
    count = (
        control >> 39 & SHORT_MASK
        if program
        else 1
        if dims is None
        else dims[0] * (1 if dims[1] is None else dims[1])
    )
    if tape.frame() != FLEX_CR or tape.hexads(5) != name_bits >> 24:
        return f"READ {name}: the tape holds another name"
    if tape.frame() != FLEX_CR:
        return f"READ {name}: no value"
    words = read_tagged(tape, count, f"READ {name}")
    if isinstance(words, str):
        return words
    return control, words


def read_tagged(
    tape: Tape, count: int, who: str
) -> list[tuple[int, int]] | str:
    """Read COUNT words as `tagged_frames` writes them, and the checksum.

    Return the words, each a (word, tag) pair, or an error starting
    with WHO.  A tag triad 1-3 is that tag, 4 no tag (0); any other
    frame is an error (SP64 p.31; planner's call 116).
    """
    words = []
    total = 0
    for _ in range(count):
        word, tag = tape.hexads(9), tape.frame()
        if word is None or tag is None:
            return f"{who}: the tape ended"
        if not 1 <= tag <= _NO_TAG:
            return f"{who}: tag triad {tag:o} is not 1-4 (SP64 p.31)"
        words.append((word, tag % _NO_TAG))
        total = oc_add(total, _checksum(word, tag), 54)
    checksum = tape.hexads(9)
    if checksum is None:
        return f"{who}: the tape ended"
    if checksum != total:
        return f"{who}: bad checksum"
    return words


def _read_control(tape: Tape, name: str, *, program: bool) -> int | str:
    """Read a control word PUNCH writes; return it, or an error.  A
    PROGRAM's is ``nnnnn 0140 kkkk 00000``, with k at most n.
    """
    if tape.frame(skip_case=True) != FLEX_CR:
        return f"READ {name}: no control word"
    control = 0
    for _ in range(18):
        digit = tape.frame()
        if digit is None or digit > 7:
            return f"READ {name}: bad control word"
        control = control << 3 | digit
    n = control >> 39 & SHORT_MASK
    wxyz = control >> 27 & 0o7777
    if program:
        if wxyz != PROGRAM_FORM or control & SHORT_MASK or not n:
            return f"READ {name}: the tape holds no program"
        if control >> 15 & 0o7777 > n:
            return f"READ {name}: control word {control:018o} not read"
        return control
    if (
        control & SHORT_MASK
        or wxyz not in _READ_FORMS
        or not n
        or (wxyz == _SCALAR_FORM and control != SCALAR_CONTROL)
        or (wxyz == _MATRIX_FORM and not control >> 15 & 0o7777)
    ):
        return f"READ {name}: control word {control:018o} not read"
    return control


def read_scalar(m: Machine, operand: Operand, name_bits: int) -> str | None:
    """READ one scalar as PUNCH writes it (1964 p.33); return an error."""
    got = read_words(m, operand.name, name_bits)
    if isinstance(got, str):
        return got
    control, words = got
    if array_dimensions(control) is not None:
        used_by(m, "read-shape")
        return f"READ {operand.name}: the tape holds a vector or matrix"
    if control != SCALAR_CONTROL:
        return f"READ {operand.name}: control word {control:018o} not read"
    m.mem[operand.address], m.tags[operand.address] = words[0]
    return None


def array_control(dims: tuple[int, int | None]) -> int:
    """Return the punch control word of a vector or matrix of DIMS.

    ``nnnnn 0240 0000 00000`` for a standard vector of n words, and
    ``nnnnn 0440 cccc 00000`` for a standard matrix of n rows and c
    columns, read in mode 4 with F null, so the name follows (SP68
    p.20-21, p.46-47).
    """
    n_rows, cols = dims
    if cols is None:
        return n_rows << 39 | _VECTOR_FORM << 27
    return n_rows << 39 | _MATRIX_FORM << 27 | cols << 15


def array_dimensions(control: int) -> tuple[int, int | None] | None:
    """Return the dimensions `array_control` gave CONTROL, None if it is
    a scalar's.
    """
    n = control >> 39 & SHORT_MASK
    form = control >> 27 & 0o7777
    if form == _VECTOR_FORM:
        return n, None
    if form == _MATRIX_FORM:
        return n, control >> 15 & 0o7777
    return None


def punch_array(s: GenieSpirel, m: Machine, name_bits: int, at: int) -> None:
    """PUNCH the vector or matrix whose codeword is at AT, not null, by
    row, each word with its tag, in SPIREL's tagged form with
    `array_control`'s control word (1964 p.32; 1967 p.39-40;
    reconstruction punch-tape-form; planner's call 116).
    """
    by_row = cells(s, at)
    if not m.mem[at] & STAR:
        dims: tuple[int, int | None] = (len(by_row[0]), None)
    else:
        dims = (len(by_row), len(by_row[0]) if by_row else 0)
    flat = [(m.mem[a], m.tags[a]) for row in by_row for a in row]
    punch_words(m, array_control(dims), name_bits, flat)


def read_array(
    s: GenieSpirel,
    m: Machine,
    operand: Operand,
    name_bits: int,
    then: Callable[[Machine], None],
) -> None:
    """READ a vector or matrix as `punch_array` punches it, made anew
    through STEX (1964 p.33; 1967 p.39-40; SP68 p.20-21); then THEN.  An
    error stops the run, and THEN is not called.

    RECONSTRUCTION read-shape: what READ makes of a name. Evidence: 1964
    p.33 and 1967 p.39-40 have READ read back what PUNCH punched, by
    name; the parameter word has no room for a shape (planner's call 8),
    and no page says what READ does when the tape's shape is not the
    name's. Ours: a vector or matrix tape replaces the variable with
    what the tape holds, whatever was declared; a scalar's tape read
    into a vector or matrix stops the run with ``READ V: the tape holds
    a scalar``, and a vector's or matrix's read into a scalar with
    ``READ V: the tape holds a vector or matrix`` (planner's call 73).
    """
    used(s, "read-shape")
    got = read_words(m, operand.name, name_bits)
    if isinstance(got, str):
        fail(m, got)
        return
    control, words = got
    dims = array_dimensions(control)
    if dims is None:
        fail(m, f"READ {operand.name}: the tape holds a scalar")
        return
    cols = dims[1] or len(words)
    values = [words[k : k + cols] for k in range(0, len(words), cols)]

    def made(m: Machine) -> None:
        by_row = cells(s, operand.address)
        for row, pairs in zip(by_row, values, strict=True):
            for cell, (word, tag) in zip(row, pairs, strict=True):
                m.mem[cell], m.tags[cell] = word, tag
        then(m)

    create(s, m, operand.address, dims, made)


# ---------------------------------------------------------- non-scalars


def call_stex(
    s: GenieSpirel,
    m: Machine,
    codeword_address: int,
    length: int,
    then: Callable[[Machine, int], None],
) -> None:
    """Run the transcribed STEX (*135) from a stand-in, then THEN.

    `GenieSpirel.call_stex` does it; M is S's machine.  The trampoline it
    returns through is made by the runtime's install.
    """
    del m
    s.call_stex(codeword_address, length, then)


def create(
    s: GenieSpirel,
    m: Machine,
    at: int,
    dims: tuple[int, int | None],
    then: Callable[[Machine], None],
    *,
    array: bool = False,
) -> None:
    """Make the codeword at AT label a new vector or matrix of zeros.

    DIMS is (rows, None) for a vector of that length and (rows, columns)
    for a matrix, in the standard forms of 1964 p.82, made through STEX;
    then THEN.  A length of 0 only frees the old block.  STEX may move
    blocks, so addresses are read again after each call.  A matrix's
    codeword has the a-bit as well as the ``*`` bit (SPIREL manual,
    "Codewords" p.3), so STEX frees an old matrix's rows with it and
    keeps the rows' back-references right when it reorganizes.

    An ARRAY (1967 p.13) is made with ARRAY: its elements, zeros, are
    null codewords, so the vector's codeword, or a matrix's row
    codewords, have the a-bit too (planner's call 47).
    """
    n_rows, cols = dims

    def made(m: Machine, first: int) -> None:
        if n_rows == 0:
            then(m)
            return
        if first == 0:
            s.no_room("READ")
            return
        m.load_words(first, [0] * n_rows)
        m.mem[at] = codeword(
            n_rows,
            first - 1,
            index=1,
            modifiers=("B1",),
            indirect=cols is not None,
            codewords=cols is not None or array,
        )
        row(m, 1)

    def row(m: Machine, i: int) -> None:
        if cols is None or i > n_rows:
            then(m)
            return
        call_stex(
            s, m, s.block(at)[0] + i - 1, cols, lambda m, f: row_made(m, f, i)
        )

    def row_made(m: Machine, first: int, i: int) -> None:
        if first == 0 or cols is None:
            s.no_room("READ")
            return
        m.load_words(first, [0] * cols)
        m.mem[s.block(at)[0] + i - 1] = codeword(
            cols, first - 1, index=1, modifiers=("B2",), codewords=array
        )
        row(m, i + 1)

    call_stex(s, m, at, n_rows, made)


def cells(s: GenieSpirel, at: int) -> list[list[int]]:
    """Return the addresses of the elements of the codeword at AT, by row.

    A vector is one row; a matrix (``*`` bit) has a row per codeword of
    its block.  A null codeword has no rows.
    """
    mem = s.machine.mem
    if mem[at] == 0:
        return []
    first, n = s.block(at)
    if not mem[at] & STAR:
        return [[first + k for k in range(n)]]
    out = []
    for i in range(n):
        row_first, row_n = s.block(first + i)
        out.append([row_first + k for k in range(row_n)])
    return out


def rows(s: GenieSpirel, at: int) -> list[list[int]] | None:
    """Return the words of the non-scalar at AT by row, None if null."""
    mem = s.machine.mem
    if mem[at] == 0:
        return None
    return [[mem[cell] for cell in row] for row in cells(s, at)]


def dimensions(s: GenieSpirel, at: int) -> tuple[int, int | None]:
    """Return (rows, columns) of a matrix, (length, None) of a vector."""
    by_row = cells(s, at)
    if not s.machine.mem[at] & STAR:
        return len(by_row[0]), None
    return len(by_row), len(by_row[0]) if by_row else 0


def fill(s: GenieSpirel, at: int, values: Sequence[Sequence[int]]) -> None:
    """Store VALUES, by row, in the non-scalar at AT, which has their
    dimensions.
    """
    mem = s.machine.mem
    for row, words in zip(cells(s, at), values, strict=True):
        for cell, word in zip(row, words, strict=True):
            mem[cell] = word


def accumulator_or(s: GenieSpirel, m: Machine, register: int) -> int:
    """Return the codeword address in B1 or B2; null means U* (1964
    p.82; LIB67 p.103).
    """
    return m.b[register] or s.accumulator


def data_array(
    s: GenieSpirel,
    m: Machine,
    operand: Operand,
    then: Callable[[Machine], None],
    *,
    matrix: bool,
    read: Callable[[], int | str],
) -> None:
    """Read a vector, ``n, e1..en``, or a MATRIX, ``m, n`` and then the
    rows (1964 p.31-32; 1967 p.38), made anew through STEX; then THEN.

    READ gives the next DATA number's word, or an error message.
    """
    at = operand.address
    who = f"DATA {operand.name}"
    dims = []
    for _ in range(2 if matrix else 1):
        word = read()
        if isinstance(word, str):
            fail(m, word)
            return
        n = mant_to_int(word)
        if word >> 48 != 0 or n <= 0:
            fail(m, f"{who}: the length {number(word)} is not positive")
            return
        dims.append(n)

    def filled(m: Machine) -> None:
        for row in cells(s, at):
            for cell in row:
                value = read()
                if isinstance(value, str):
                    fail(m, value)
                    return
                m.mem[cell] = value
        then(m)

    create(s, m, at, (dims[0], dims[1] if len(dims) == 2 else None), filled)

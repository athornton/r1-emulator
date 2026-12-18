"""Python stand-ins for the 1964 Genie SPIREL routines behind *172-*230.

The 1964 notes list the "Genie SPIREL" programs at fixed codewords (1964
p.54-56), but their code does not survive.  The ones scalar programs
need are written here in Python from what the notes and the compile
listings say of them, and registered in `STAND_INS`; `install` puts them
in a `GenieSpirel1964` and names each in ``stand_ins_named``.  None of
this is the original code.

Conventions (1964 p.14, p.54-56, p.80; REMND and SUBR listings p.62-65):

- A library function (*200-*207, FIX, EVEN) is called by TSR with its
  argument in T7 and returns through PF with the result in U and T7.
- The powers (*215, *216) take the base in U and the exponent in R.
- The I/O program (*212) is reached by TRA, so it returns through P2:
  ``SB1 @op`` selects the operation, the parameter words follow the TRA
  and end with a null word, and control returns after the null.
- CONTROL (*230), VSPACE (*213) and MSPACE (*214) take their
  parameters on the B6-list, drop them and return through PF.
- The non-scalar programs (*210, *211, *220, *223, *226; 1964 p.55,
  p.82-83) take codeword addresses in T7 or B1 and B2, where a null B1
  or B2 means U* (240).  Vectors and matrices have the standard forms
  of p.82, made through the transcribed STEX (*135) by `call_stex`.
  An operand is freed only when it is U* (planner's call 10).
- An error stops the run: `Halt.HANG` and ``"GENIE: <message>"``
  (planner's call 13).  The messages are ours, except where a page is
  cited.
"""

from __future__ import annotations

import functools
import math
import weakref
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

from ..asm import printer_char
from ..cpu import SL, Halt, Machine, light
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
from ..spirel import GENIE_ACCUMULATOR, STEX_PROGRAM, codeword
from ..word import (
    SHORT_MASK,
    WORD_MASK,
    float_value,
    float_word,
    int_to_word,
    mant_to_int,
    oc_add,
)
from .analyse import FALSE_WORD, TRUE_WORD
from .library import Shape

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from ..spirel import GenieSpirel1964

__all__ = [
    "STAND_INS",
    "Operand",
    "StandIn",
    "call_stex",
    "decode_parameter",
    "fail",
    "format_lines",
    "format_number",
    "install",
    "print_lines",
]

_NAME_BITS = ((1 << 30) - 1) << 24  # bits 1-30: the name in hexads
_STAR = 1 << 23  # bit 31, the * bit of a reference word
_PF_BIT = 1 << 7  # PF in an order's BM field (B-series register 7)
_INTEGER_LIMIT = 1 << 15  # DATA integers, 1964 p.31
_INTEGER_RANGE = 1 << 47  # an integer is the 48-bit mantissa
_HALF = (1 << 27) - 1
_NO_TAG = 4  # the tag triad of a word with no tag (SP64 p.31)
_PUNCH_CONTROL = 0o00001_0040_0000_00000  # planner's call 14
_SL14 = light(14)
_STEX = 0o135  # STEX's codeword once activated (SP64 p.40)
_DATA, _PRINT, _PUNCH, _READ = 1, 2, 3, 4  # (B1) for *212, 1964 p.54
# (B1) = 5 is DATA of matrices: our choice, since a parameter word has no
# room for a shape (planner's call 8); code generation knows the shape.
_DATA_MATRICES = 5


@dataclass(frozen=True)
class StandIn:
    """A runtime routine of 1964 Genie SPIREL provided in Python."""

    number: int  # codeword address
    name: str  # e.g. "SIN"
    routine: Callable[[GenieSpirel1964, Machine], None]
    source: str  # e.g. "1964 p.14, p.54"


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
    """Stop the run with ``"GENIE: <message>"`` (planner's call 13)."""
    m.halt = Halt.HANG
    m.halt_detail = f"GENIE: {message}"


def _return_via_pf(m: Machine) -> None:
    m.b[0] = m.b[7]


def _result(m: Machine, word: int) -> None:
    """Leave a function's result in U and T7, and return through PF."""
    m.a[1] = m.a[7] = word & WORD_MASK
    _return_via_pf(m)


def _float_result(m: Machine, name: str, x: float) -> None:
    try:
        if not math.isfinite(x):
            raise OverflowError(x)
        word = float_word(x)
    except OverflowError:
        fail(m, f"{name}: the result is too large")
        return
    _result(m, word)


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
    AP1 spelling: ``h`` prints as ``.H`` (call 8).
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


def print_lines(s: GenieSpirel1964, operand: Operand) -> list[str]:
    """Return the printer lines of PRINT for OPERAND, read from memory.

    A vector or matrix is read through its codeword; its ``*`` bit tells
    a matrix (1964 p.82).  A null codeword prints the name only.
    """
    mem = s.machine.mem
    if operand.kind == "scalar":
        return format_lines(
            operand.name, Shape.SCALAR, [[mem[operand.address]]]
        )
    shape = Shape.MATRIX if mem[operand.address] & _STAR else Shape.VECTOR
    return format_lines(operand.name, shape, _rows(s, operand.address))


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
    """
    word = m.mem[at]
    bm = word >> 15 & 0o377
    address = word & SHORT_MASK
    for reg in range(8):
        if bm >> reg & 1:
            base = at + 1 if reg == 0 else m.b[reg]  # CC as the order sees it
            address = oc_add(address, base, 15)
    name = _name(word)
    if word & _STAR:
        return Operand(name, "scalar", m.mem[address] & SHORT_MASK)
    if bm & _PF_BIT:
        return Operand(name, "array", m.mem[address] & SHORT_MASK)
    target = m.mem[address]
    if target & _NAME_BITS == word & _NAME_BITS:
        kind: Literal["scalar", "array"] = (
            "array" if target & _STAR else "scalar"
        )
        return Operand(name, kind, target & SHORT_MASK)
    return Operand(name, "scalar", address)


# ------------------------------------------------------- library functions


def _argument(m: Machine) -> float:
    return float_value(m.a[7])


def _sin(s: GenieSpirel1964, m: Machine) -> None:
    _float_result(m, "SIN", math.sin(_argument(m)))


def _cos(s: GenieSpirel1964, m: Machine) -> None:
    _float_result(m, "COS", math.cos(_argument(m)))


def _sqr(s: GenieSpirel1964, m: Machine) -> None:
    x = _argument(m)
    if x < 0:
        fail(m, "SQR of a negative number")
        return
    _float_result(m, "SQR", math.sqrt(x))


def _exp(s: GenieSpirel1964, m: Machine) -> None:
    try:
        y = math.exp(_argument(m))
    except OverflowError:
        y = math.inf
    _float_result(m, "EXP", y)


def _log(s: GenieSpirel1964, m: Machine) -> None:
    x = _argument(m)
    if x <= 0:
        fail(m, "LOG of a number not positive")
        return
    _float_result(m, "LOG", math.log(x))


def _atan(s: GenieSpirel1964, m: Machine) -> None:
    _float_result(m, "ATAN", math.atan(_argument(m)))


def _tan(s: GenieSpirel1964, m: Machine) -> None:
    _float_result(m, "TAN", math.tan(_argument(m)))


def _cot(s: GenieSpirel1964, m: Machine) -> None:
    x = _argument(m)
    if math.sin(x) == 0:
        fail(m, "COT of a multiple of pi")
        return
    _float_result(m, "COT", math.cos(x) / math.sin(x))


def _int_power(s: GenieSpirel1964, m: Machine) -> None:
    """*215: integer (U) to the integer power (R).

    A negative power gives 0 for every base (1964 p.21, planner's call
    11).
    """
    base, power = mant_to_int(m.a[1]), mant_to_int(m.a[2])
    if abs(base) > 1 and power >= 47:
        fail(m, "integer power too large")
        return
    value = 0 if power < 0 else base**power
    if abs(value) >= _INTEGER_RANGE:
        fail(m, "integer power too large")
        return
    _result(m, int_to_word(value))


def _float_power(s: GenieSpirel1964, m: Machine) -> None:
    """*216: float (U) to the float power (R), by LOG and EXP (p.55).

    A negative base fails, as LOG would; a zero base gives 0 for a
    positive power (our choice) and fails otherwise.
    """
    base, power = float_value(m.a[1]), float_value(m.a[2])
    if base < 0 or (base == 0 and power <= 0):
        fail(m, "a power of a number not positive (by LOG, 1964 p.55)")
        return
    try:
        value = 0.0 if base == 0 else math.exp(power * math.log(base))
    except OverflowError:
        value = math.inf
    _float_result(m, "power", value)


def _fix(s: GenieSpirel1964, m: Machine) -> None:
    """*217 FIX: the nearest integer, halves away from zero (our choice)."""
    x = _argument(m)
    n = math.floor(abs(x) + 0.5)
    if n >= _INTEGER_RANGE:
        fail(m, "FIX of a number too large")
        return
    _result(m, int_to_word(-n if x < 0 else n))


def _even(s: GenieSpirel1964, m: Machine) -> None:
    """*227 EVEN: TRUE if the integer in T7 is even (1964 p.14)."""
    word = m.a[7]
    if word >> 48 != 0:
        fail(m, "EVEN of a number that is not an integer")
        return
    _result(m, TRUE_WORD if mant_to_int(word) % 2 == 0 else FALSE_WORD)


def _control(s: GenieSpirel1964, m: Machine) -> None:
    """*230 CONTROL(n,+WXYZ,r,f): build a control word (1964 p.80).

    Each parameter on the B6-list is an address: n, WXYZ and r are read
    through theirs, and f is the address itself.  Only the hexad print
    form 4010 is done, as *126 would (SP64 p.20-21).
    """
    b6 = m.b[6]
    n_at, wxyz_at, r_at, f = (m.mem[b6 - k] & SHORT_MASK for k in (4, 3, 2, 1))
    n = mant_to_int(m.mem[n_at]) & SHORT_MASK
    wxyz = m.mem[wxyz_at] & 0o7777
    r = mant_to_int(m.mem[r_at]) & SHORT_MASK
    if wxyz != 0o4010 or r:
        fail(m, "CONTROL form not implemented")
        return
    s.print_hexads(n, f)
    m.b[6] = b6 - 4
    _return_via_pf(m)


def _not_implemented(name: str) -> Callable[[GenieSpirel1964, Machine], None]:
    def routine(s: GenieSpirel1964, m: Machine) -> None:
        fail(m, f"{name} not implemented")

    return routine


# --------------------------------------------------------- the I/O program


class _Tape:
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
# with a shift only where the case changes.  Lower case at first.
_DATA_UPPER: weakref.WeakKeyDictionary[GenieSpirel1964, bool] = (
    weakref.WeakKeyDictionary()
)


def _read_decimal(s: GenieSpirel1964, m: Machine) -> int | str:
    """Read one DATA number; return its word, or an error message.

    The reader is in lower case at first, as SPIREL's decimal tapes
    begin (SP64 p.32); case shifts change the case, which holds from one
    item to the next, and are not part of a number.  Spaces are skipped,
    and CR, tab or comma ends a number (1964 p.31, planner's call 17).
    Ends before the first character are skipped (our choice).  A ``.``
    or an exponent, ``e`` or ``*`` (SP64 p.32), makes it floating;
    otherwise it is an integer, below 2^15 in size.
    """
    tape = _Tape(m)
    upper = _DATA_UPPER.get(s, False)
    text = ""
    while True:
        frame = tape.frame()
        if frame is None:
            return "DATA: the data tape ended"
        if frame in (FLEX_LOWER_CASE, FLEX_UPPER_CASE):
            upper = _DATA_UPPER[s] = frame == FLEX_UPPER_CASE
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
    return _decimal_word(text)


def _decimal_word(text: str) -> int | str:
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
    if abs(value) >= _INTEGER_LIMIT:
        return f"DATA: the integer {value} is 2^15 or more"
    return int_to_word(value)


def _checksum(word: int, tag: int) -> int:
    """SP64 p.32: left half-word plus right half-word plus tag triad."""
    total = oc_add(word >> 27, word & _HALF, 54)
    return oc_add(total, tag, 54)


def _hexad_frames(value: int, count: int) -> list[int]:
    return [value >> 6 * (count - 1 - k) & 0o77 for k in range(count)]


def _punch(m: Machine, operand: Operand, name_bits: int) -> None:
    """PUNCH one scalar in SPIREL's tagged hexad form (planner's call 14)."""
    word = m.mem[operand.address]
    frames = octal_word_frames(_PUNCH_CONTROL)
    frames += [FLEX_CR, *_hexad_frames(name_bits >> 24, 5)]
    frames += [FLEX_CR, *_hexad_frames(word, 9), _NO_TAG]
    frames += _hexad_frames(_checksum(word, _NO_TAG), 9)
    for frame in frames:
        m.punch.punch(frame)


def _read(m: Machine, operand: Operand, name_bits: int) -> str | None:
    """READ one scalar as PUNCH writes it (1964 p.33); return an error."""
    tape = _Tape(m)
    if tape.frame(skip_case=True) != FLEX_CR:
        return f"READ {operand.name}: no control word"
    control = 0
    for _ in range(18):
        digit = tape.frame()
        if digit is None or digit > 7:
            return f"READ {operand.name}: bad control word"
        control = control << 3 | digit
    if control != _PUNCH_CONTROL:
        return f"READ {operand.name}: control word {control:018o} not read"
    if tape.frame() != FLEX_CR or tape.hexads(5) != name_bits >> 24:
        return f"READ {operand.name}: the tape holds another name"
    if tape.frame() != FLEX_CR:
        return f"READ {operand.name}: no value"
    word, tag, checksum = tape.hexads(9), tape.frame(), tape.hexads(9)
    if word is None or tag is None or checksum is None:
        return f"READ {operand.name}: the tape ended"
    if tag != _NO_TAG:
        return f"READ {operand.name}: tagged words not implemented"
    if checksum != _checksum(word, tag):
        return f"READ {operand.name}: bad checksum"
    m.mem[operand.address] = word
    return None


def _io(s: GenieSpirel1964, m: Machine) -> None:
    """*212, the I/O program: (B1) is 1 DATA, 2 PRINT, 3 PUNCH, 4 READ
    (1964 p.54), or 5 DATA of matrices (our choice, see `_data_array`).

    DATA and PRINT take scalars, vectors and matrices; PUNCH and READ
    take scalars only, in this milestone.  With SL14 off, DATA prints
    ``DATA NAME`` before each item (1964 p.32).
    """
    _io_from(s, m, m.b[1], m.special[4])  # P2: the word after the TRA


def _io_from(s: GenieSpirel1964, m: Machine, op: int, at: int) -> None:
    """Do the I/O of the parameter words from AT on, then return.

    DATA of a vector or matrix makes it through STEX, and goes on with
    the next word when STEX has returned.
    """
    while (word := m.mem[at]) != 0:
        operand = decode_parameter(m, at)
        at += 1
        data = op in (_DATA, _DATA_MATRICES)
        if data and not m.light_on(SL, _SL14):
            m.printer.lines.append(f"DATA {operand.name}")
        if data and operand.kind == "array":
            _data_array(
                s,
                m,
                operand,
                functools.partial(_resume_io, s, op=op, at=at),
                matrix=op == _DATA_MATRICES,
            )
            return
        if op == _DATA_MATRICES:
            fail(m, f"DATA {operand.name}: a scalar in a list of matrices")
            return
        error = _io_one(s, m, op, operand, word & _NAME_BITS)
        if error is not None:
            fail(m, error)
            return
    m.b[0] = at + 1


def _resume_io(s: GenieSpirel1964, m: Machine, *, op: int, at: int) -> None:
    _io_from(s, m, op, at)


def _io_one(
    s: GenieSpirel1964, m: Machine, op: int, operand: Operand, name_bits: int
) -> str | None:
    """Do one operation other than DATA of an array; return an error."""
    if op == _PRINT:
        m.printer.lines.extend(print_lines(s, operand))
        return None
    if op not in (_DATA, _PUNCH, _READ):
        return f"I/O operation {op} unknown"
    if operand.kind == "array":
        verb = "PUNCH" if op == _PUNCH else "READ"
        return f"not implemented yet: {verb} of vectors and matrices"
    if op == _PUNCH:
        _punch(m, operand, name_bits)
        return None
    if op == _READ:
        return _read(m, operand, name_bits)
    value = _read_decimal(s, m)
    if isinstance(value, str):
        return value
    m.mem[operand.address] = value
    return None


def _data_array(
    s: GenieSpirel1964,
    m: Machine,
    operand: Operand,
    then: Callable[[Machine], None],
    *,
    matrix: bool,
) -> None:
    """Read a vector, ``n, e1..en``, or a MATRIX, ``m, n`` and then the
    rows (1964 p.31-32), made anew through STEX; then THEN.

    The parameter word has no room for a shape (planner's call 8), so the
    compiler says which: ``(B1) = 5`` is DATA of matrices (our choice).
    """
    at = operand.address
    who = f"DATA {operand.name}"
    dims = []
    for _ in range(2 if matrix else 1):
        word = _read_decimal(s, m)
        if isinstance(word, str):
            fail(m, word)
            return
        n = mant_to_int(word)
        if word >> 48 != 0 or n <= 0:
            fail(m, f"{who}: the length {_number(word)} is not positive")
            return
        dims.append(n)

    def filled(m: Machine) -> None:
        for row in _cells(s, at):
            for cell in row:
                value = _read_decimal(s, m)
                if isinstance(value, str):
                    fail(m, value)
                    return
                m.mem[cell] = value
        then(m)

    _create(s, m, at, (dims[0], dims[1] if len(dims) == 2 else None), filled)


# ---------------------------------------------------------- non-scalars


@dataclass
class _Return:
    """What `call_stex` keeps of a stand-in while STEX runs."""

    pf: int
    b1: int
    b2: int
    u: int
    r: int
    t7: int
    then: Callable[[Machine, int], None]


@dataclass
class _Trampoline:
    """The word STEX returns to, and the stand-ins waiting for it."""

    address: int
    pending: list[_Return] = field(default_factory=list)


_TRAMPOLINES: weakref.WeakKeyDictionary[GenieSpirel1964, _Trampoline] = (
    weakref.WeakKeyDictionary()
)


def call_stex(
    s: GenieSpirel1964,
    m: Machine,
    codeword_address: int,
    length: int,
    then: Callable[[Machine, int], None],
) -> None:
    """Run the transcribed STEX (*135) from a stand-in, then THEN.

    STEX frees the block of the codeword at CODEWORD_ADDRESS if it is not
    null, and takes a block of LENGTH words and a header unless LENGTH
    is 0 (``programs/spirel-154-stex.md``).  The stand-in's PF, B1, B2,
    U, R and T7 are kept here; B1 and B2 are set for STEX and PF to the
    trampoline, which `install` made.  When STEX returns there, they are
    restored, CC is set to return through PF, and ``then(m, b1)`` is
    called with STEX's B1: the first word of the new block, or 0 if
    there was no room.  THEN sets the codeword, and finishes the
    stand-in or calls `call_stex` again.
    """
    trampoline = _TRAMPOLINES[s]
    stex = s.block(STEX_PROGRAM)[0]
    if s.block(_STEX)[0] != stex:
        fail(m, "vectors and matrices need STEX activated (1964 p.57, p.82)")
        return
    trampoline.pending.append(
        _Return(m.b[7], m.b[1], m.b[2], m.a[1], m.r, m.a[7], then)
    )
    m.b[1] = codeword_address & SHORT_MASK
    m.b[2] = length & SHORT_MASK
    m.b[7] = trampoline.address
    m.b[0] = stex


def _trampoline(s: GenieSpirel1964, m: Machine) -> None:
    """Where STEX returns to a stand-in: see `call_stex`."""
    pending = _TRAMPOLINES[s].pending
    if not pending:
        fail(m, "STEX returned to the trampoline with no stand-in waiting")
        return
    back = pending.pop()
    first = m.b[1]
    m.b[7], m.b[1], m.b[2] = back.pf, back.b1, back.b2
    m.a[1], m.r, m.a[7] = back.u, back.r, back.t7
    m.b[0] = back.pf
    back.then(m, first)


def _create(
    s: GenieSpirel1964,
    m: Machine,
    at: int,
    dims: tuple[int, int | None],
    then: Callable[[Machine], None],
) -> None:
    """Make the codeword at AT label a new vector or matrix of zeros.

    DIMS is (rows, None) for a vector of that length and (rows, columns)
    for a matrix, in the standard forms of 1964 p.82, made through STEX;
    then THEN.  A length of 0 only frees the old block.  STEX may move
    blocks, so addresses are read again after each call.  A matrix's
    codeword has the a-bit as well as the ``*`` bit (SPIREL manual,
    "Codewords" p.3), so STEX frees an old matrix's rows with it and
    keeps the rows' back-references right when it reorganizes.
    """
    rows, cols = dims

    def made(m: Machine, first: int) -> None:
        if rows == 0:
            then(m)
            return
        if first == 0:
            fail(m, "no room for a vector or matrix (STEX)")
            return
        m.load_words(first, [0] * rows)
        m.mem[at] = codeword(
            rows,
            first - 1,
            index=1,
            modifiers=("B1",),
            indirect=cols is not None,
            codewords=cols is not None,
        )
        row(m, 1)

    def row(m: Machine, i: int) -> None:
        if cols is None or i > rows:
            then(m)
            return
        call_stex(
            s, m, s.block(at)[0] + i - 1, cols, lambda m, f: row_made(m, f, i)
        )

    def row_made(m: Machine, first: int, i: int) -> None:
        if first == 0 or cols is None:
            fail(m, "no room for a matrix row (STEX)")
            return
        m.load_words(first, [0] * cols)
        m.mem[s.block(at)[0] + i - 1] = codeword(
            cols, first - 1, index=1, modifiers=("B2",)
        )
        row(m, i + 1)

    call_stex(s, m, at, rows, made)


def _cells(s: GenieSpirel1964, at: int) -> list[list[int]]:
    """Return the addresses of the elements of the codeword at AT, by row.

    A vector is one row; a matrix (``*`` bit) has a row per codeword of
    its block.  A null codeword has no rows.
    """
    mem = s.machine.mem
    if mem[at] == 0:
        return []
    first, n = s.block(at)
    if not mem[at] & _STAR:
        return [[first + k for k in range(n)]]
    rows = []
    for i in range(n):
        row_first, row_n = s.block(first + i)
        rows.append([row_first + k for k in range(row_n)])
    return rows


def _rows(s: GenieSpirel1964, at: int) -> list[list[int]] | None:
    """Return the words of the non-scalar at AT by row, None if null."""
    mem = s.machine.mem
    if mem[at] == 0:
        return None
    return [[mem[cell] for cell in row] for row in _cells(s, at)]


def _number(word: int) -> int | float:
    """Return a word's value: an integer if its exponent field is +0."""
    return mant_to_int(word) if word >> 48 == 0 else float_value(word)


def _dimensions(s: GenieSpirel1964, at: int) -> tuple[int, int | None]:
    """Return (rows, columns) of a matrix, (length, None) of a vector."""
    cells = _cells(s, at)
    if not s.machine.mem[at] & _STAR:
        return len(cells[0]), None
    return len(cells), len(cells[0]) if cells else 0


def _operand(m: Machine, register: int) -> int:
    """Return the codeword address in B1 or B2; null means U* (p.82)."""
    return m.b[register] or GENIE_ACCUMULATOR


def _length(s: GenieSpirel1964, m: Machine) -> None:
    """*210 LENGTH and ROW: T7 holds the ``*`` codeword address; the
    integer length, or number of rows, goes to U and T7 (1964 p.14).
    A null codeword gives 0.
    """
    cw = m.mem[m.a[7] & SHORT_MASK]
    _result(m, int_to_word(cw >> 39 & SHORT_MASK))


def _col(s: GenieSpirel1964, m: Machine) -> None:
    """*211 COL: the number of columns of a matrix (1964 p.14).

    It is the length of the first row; a null matrix gives 0.
    """
    at = m.a[7] & SHORT_MASK
    if m.mem[at] == 0:
        _result(m, int_to_word(0))
        return
    if not m.mem[at] & _STAR:
        fail(m, "COL of a vector (1964 p.14: 'A' matrix)")
        return
    cols = _dimensions(s, at)[1] or 0
    _result(m, int_to_word(cols))


def _space_parameter(m: Machine, at: int, who: str) -> int | None:
    """Return the integer at the address in the B6-list word AT."""
    word = m.mem[m.mem[at] & SHORT_MASK]
    n = mant_to_int(word)
    if word >> 48 != 0 or n < 0:
        fail(m, f"{who}: {_number(word)} is not an integer 0 or more")
        return None
    return n


def _vspace(s: GenieSpirel1964, m: Machine) -> None:
    """*213 VSPACE(A,B): make vector A of length B, of zeros (1964 p.14).

    STEX frees A's old block.  The parameters are dropped from the
    B6-list.
    """
    b6 = m.b[6]
    at = m.mem[b6 - 2] & SHORT_MASK
    n = _space_parameter(m, b6 - 1, "VSPACE")
    m.b[6] = b6 - 2
    if n is not None:
        _create(s, m, at, (n, None), lambda m: None)


def _mspace(s: GenieSpirel1964, m: Machine) -> None:
    """*214 MSPACE(A,B,C): make matrix A, B rows by C columns, of zeros
    (1964 p.14).  STEX frees A's old blocks.
    """
    b6 = m.b[6]
    at = m.mem[b6 - 3] & SHORT_MASK
    rows = _space_parameter(m, b6 - 2, "MSPACE")
    cols = _space_parameter(m, b6 - 1, "MSPACE") if rows is not None else None
    m.b[6] = b6 - 3
    if rows is not None and cols is not None:
        _create(s, m, at, (rows, cols), lambda m: None)


def _fill(s: GenieSpirel1964, at: int, rows: list[list[int]]) -> None:
    mem = s.machine.mem
    for cells, words in zip(_cells(s, at), rows, strict=True):
        for cell, word in zip(cells, words, strict=True):
            mem[cell] = word


def _copy(s: GenieSpirel1964, m: Machine) -> None:
    """*220: copy the non-scalar at (B2) to (B1); a null B1 is set to 240
    first (1964 p.55).
    """
    dest = m.b[1] = _operand(m, 1)
    src = m.b[2]
    if dest == src:
        _return_via_pf(m)
        return
    if m.mem[src] == 0:
        call_stex(s, m, dest, 0, lambda m, _: None)
        return

    def copied(m: Machine) -> None:
        _fill(s, dest, _rows(s, src) or [])

    _create(s, m, dest, _dimensions(s, src), copied)


def _scale(s: GenieSpirel1964, m: Machine) -> None:
    """*226: the floating scalar in U times the non-scalar at (B1), into
    U* (1964 p.55).  U* itself is scaled in place: an operand in U* is
    consumed (planner's call 10).
    """
    x = _number(m.a[1])
    src = _operand(m, 1)
    if m.mem[src] == 0:
        fail(m, "*226: a null vector or matrix")
        return

    def scaled(m: Machine) -> None:
        rows = []
        for row in _rows(s, src) or []:
            products = [x * _number(word) for word in row]
            if not all(math.isfinite(p) for p in products):
                fail(m, "*226: the result is too large")
                return
            rows.append([float_word(p) for p in products])
        _fill(s, GENIE_ACCUMULATOR, rows)

    if src == GENIE_ACCUMULATOR:
        scaled(m)
        if m.halt is not Halt.HANG:
            _return_via_pf(m)
        return
    _create(s, m, GENIE_ACCUMULATOR, _dimensions(s, src), scaled)


def _multiply(s: GenieSpirel1964, m: Machine) -> None:
    """*223: the scalar product of the vectors at (B1) and (B2), to U and
    T7 (1964 p.55).  An operand in U* is freed (planner's call 10).
    Matrix products are milestone 2.
    """
    ats = (_operand(m, 1), _operand(m, 2))
    vectors = []
    for at in ats:
        if m.mem[at] == 0:
            fail(m, "*223: a null vector or matrix")
            return
        if m.mem[at] & _STAR:
            fail(m, "not implemented yet: *223 of matrices (milestone 2)")
            return
        vectors.append([_number(w) for w in (_rows(s, at) or [[]])[0]])
    a, b = vectors
    if len(a) != len(b):
        fail(m, f"*223: vectors of lengths {len(a)} and {len(b)}")
        return
    total = sum(x * y for x, y in zip(a, b, strict=True))
    if isinstance(total, int):
        if abs(total) >= _INTEGER_RANGE:
            fail(m, "*223: the result is too large")
            return
        word = int_to_word(total)
    elif not math.isfinite(total):
        fail(m, "*223: the result is too large")
        return
    else:
        word = float_word(total)
    if GENIE_ACCUMULATOR in ats:
        call_stex(s, m, GENIE_ACCUMULATOR, 0, lambda m, _: _result(m, word))
        return
    _result(m, word)


# ------------------------------------------------------------ registry


def _registry() -> dict[int, StandIn]:
    p14 = "1964 p.14, p.54"
    entries = [
        StandIn(0o172, "SMBLZ", _not_implemented("SMBLZ"), "1964 p.54"),
        StandIn(0o174, "CNTXT", _not_implemented("CNTXT"), "1964 p.54"),
        StandIn(0o200, "SIN", _sin, p14),
        StandIn(0o201, "COS", _cos, p14),
        StandIn(0o202, "SQR", _sqr, p14),
        StandIn(0o203, "EXP", _exp, p14),
        StandIn(0o204, "LOG", _log, p14),
        StandIn(0o205, "ATAN", _atan, p14),
        StandIn(0o206, "TAN", _tan, p14),
        StandIn(0o207, "COT", _cot, p14),
        StandIn(0o210, "LENGTH, ROW", _length, p14),
        StandIn(0o211, "COL", _col, p14),
        StandIn(0o212, "I/O", _io, "1964 p.31-33, p.54, p.65"),
        StandIn(0o213, "VSPACE", _vspace, p14),
        StandIn(0o214, "MSPACE", _mspace, p14),
        StandIn(0o215, "int^int", _int_power, "1964 p.21, p.55"),
        StandIn(0o216, "float^float", _float_power, "1964 p.21, p.55"),
        StandIn(0o217, "FIX", _fix, p14),
        StandIn(0o220, "copy", _copy, "1964 p.55, p.83"),
        StandIn(0o223, "multiply, vectors", _multiply, "1964 p.55"),
        StandIn(0o226, "scalar times non-scalar", _scale, "1964 p.55, p.82"),
        StandIn(0o227, "EVEN", _even, "1964 p.14, p.55"),
        StandIn(0o230, "CONTROL", _control, "1964 p.14, p.36, p.80"),
    ]
    return {e.number: e for e in entries}


STAND_INS: dict[int, StandIn] = _registry()
"""Every 1964 Genie SPIREL routine run as Python, by codeword address."""


def install(s: GenieSpirel1964) -> None:
    """Register every stand-in in S as a native program, and name it.

    It also takes the one-word trampoline of `call_stex`, which must be
    done before STEX is activated.
    """
    for number, stand_in in STAND_INS.items():
        s.native(number, functools.partial(stand_in.routine, s))
        s.stand_ins_named[f"*{number:o}"] = (
            f"{stand_in.name} ({stand_in.source})"
        )
    address = s.take(1)
    s.machine.native[address] = functools.partial(_trampoline, s)
    _TRAMPOLINES[s] = _Trampoline(address)
    s.stand_ins_named["trampoline"] = (
        "where STEX returns to a stand-in that called it (runtime64)"
    )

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
- CONTROL (*230) takes four parameters on the B6-list, drops them and
  returns through PF.
- An error stops the run: `Halt.HANG` and ``"GENIE: <message>"``
  (planner's call 13).  The messages are ours, except where a page is
  cited.
"""

from __future__ import annotations

import functools
import math
from dataclasses import dataclass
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
_DATA, _PRINT, _PUNCH, _READ = 1, 2, 3, 4  # (B1) for *212, 1964 p.54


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
    the name line only.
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

    Raises
    ------
    NotImplementedError
        For a vector or matrix that is not null: not in this milestone yet.
    """
    mem = s.machine.mem
    if operand.kind == "scalar":
        return format_lines(
            operand.name, Shape.SCALAR, [[mem[operand.address]]]
        )
    if mem[operand.address] == 0:
        return format_lines(operand.name, Shape.VECTOR, None)
    msg = "PRINT of vectors and matrices"
    raise NotImplementedError(msg)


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


def _read_decimal(m: Machine) -> int | str:
    """Read one DATA number; return its word, or an error message.

    The number is read in lower case first, as SPIREL's decimal tapes
    begin (SP64 p.32); case shifts change the case and are not part of
    it, spaces are skipped, and CR, tab or comma ends it (1964 p.31,
    planner's call 17).  Ends before the first character are skipped
    (our choice).  A ``.`` or an exponent, ``e`` or ``*`` (SP64 p.32),
    makes it floating; otherwise it is an integer, below 2^15 in size.
    """
    tape = _Tape(m)
    upper = False
    text = ""
    while True:
        frame = tape.frame()
        if frame is None:
            return "DATA: the data tape ended"
        if frame in (FLEX_LOWER_CASE, FLEX_UPPER_CASE):
            upper = frame == FLEX_UPPER_CASE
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
            if not math.isfinite(x):  # float_word(inf) would never end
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
    """*212, the I/O program: (B1) is 1 DATA, 2 PRINT, 3 PUNCH, 4 READ.

    Scalars only, in this milestone.  With SL14 off, DATA prints ``DATA
    NAME`` before each item (1964 p.32).
    """
    op = m.b[1]
    at = m.special[4]  # P2: the word after the TRA
    while (word := m.mem[at]) != 0:
        operand = decode_parameter(m, at)
        at += 1
        if operand.kind != "scalar":
            fail(m, "I/O of vectors and matrices not implemented")
            return
        error = None
        if op == _DATA:
            if not m.light_on(SL, _SL14):
                m.printer.lines.append(f"DATA {operand.name}")
            value = _read_decimal(m)
            if isinstance(value, str):
                error = value
            else:
                m.mem[operand.address] = value
        elif op == _PRINT:
            m.printer.lines.extend(print_lines(s, operand))
        elif op == _PUNCH:
            _punch(m, operand, word & _NAME_BITS)
        elif op == _READ:
            error = _read(m, operand, word & _NAME_BITS)
        else:
            error = f"I/O operation {op} unknown"
        if error is not None:
            fail(m, error)
            return
    m.b[0] = at + 1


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
        StandIn(0o212, "I/O", _io, "1964 p.31-33, p.54, p.65"),
        StandIn(0o215, "int^int", _int_power, "1964 p.21, p.55"),
        StandIn(0o216, "float^float", _float_power, "1964 p.21, p.55"),
        StandIn(0o217, "FIX", _fix, p14),
        StandIn(0o227, "EVEN", _even, "1964 p.14, p.55"),
        StandIn(0o230, "CONTROL", _control, "1964 p.14, p.36, p.80"),
    ]
    return {e.number: e for e in entries}


STAND_INS: dict[int, StandIn] = _registry()
"""Every 1964 Genie SPIREL routine run as Python, by codeword address."""


def install(s: GenieSpirel1964) -> None:
    """Register every stand-in in S as a native program, and name it."""
    for number, stand_in in STAND_INS.items():
        s.native(number, functools.partial(stand_in.routine, s))
        s.stand_ins_named[f"*{number:o}"] = (
            f"{stand_in.name} ({stand_in.source})"
        )

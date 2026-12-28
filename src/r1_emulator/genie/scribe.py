"""FORMAT, SCRIBE and PRESCRIBE: 1967 GENIE's formatted printing.

A FORMAT is a line skeleton (1967 p.41, p.46; LIB67 p.139-143): text,
and dummy variables made of the special characters, lower-case ``a`` to
``f``, ``+ - .`` with ``d`` and ``e``, and the digits with ``f``.
SCRIBE prints its arguments' values in a format's dummies; PRESCRIBE
does so with page headings (LIB67 p.132-133).  Neither routine's code
survives: the stand-ins here are written from LIB67 and registered by
name in `runtime67.STAND_INS_67`.  None of this is the original code.

A FORMAT is stored as a header word, whose OPN field is ``0o100 x`` the
number of dummies that take an argument and whose address is the number
of text words, then the text in printer hexads, nine to a word and
blank-filled (planner's call 33; EXAMPLE3's three headers, 1967 p.70).
Lower-case ``a``-``f`` are printer codes 12-17.

Choices where LIB67 is silent (each is also noted where it is made):

- A run of special characters with no ``a``, ``b`` or ``d`` in it is
  text: ``X0`` in EXAMPLE3's HEADER, a ``-`` or ``.`` between words.  The
  comma is not special (p.139's list ``'+,-,.'`` is read as three
  characters, as p.141's ``'+,-,.,e'`` is four).
- A decimal dummy without a sign position drops a negative number's
  sign, as p.143's ``d.d`` of -3.52 gives ``3.5``; so does an exponent
  without one.  A value is rounded half away from zero in its last
  digit (p.141; ``d`` of 3.5 is ``4``).  Zero in ``e`` form is 0 with
  exponent 0.  An overflowed exponent is printed with p.142's ``X`` rule.
- An integer part of 0 prints its ``0`` (``-0.5``, p.143) when the
  dummy has a digit before the point.
- Octal digits are blanked to the left of the first non-zero one, the
  last digit always printed (p.142's ``bb`` of 0...01 is `` 1``).
- A hexad dummy of more than nine ``a``'s takes as many words as it
  needs (p.141); a hexad code with no printer character prints ``?``,
  and code 25 is the blank.
- A line is 108 positions (p.142); what falls beyond is dropped, and a
  line is right-stripped as the printer's are.
- A format with no dummy that takes an argument prints once, however
  many arguments there are (p.140's restart would never end).
- PRESCRIBE's heading is planner's call 49; a heading is printed when
  LINCT is 0 (p.133: "Setting LINCTR = 0 forces a new page") or exceeds
  LIMIT (p.132).  Its title from a vector is the elements' hexads, 108 a
  line.
- The count PRESCRIBE finds after its arguments is minus the number of
  all of them, F included, as SCRIBE's is (p.139): p.132's list
  ``A1,...,AK,N,TITLE,LIMIT`` leaves F out, read as a slip, since F is
  "exactly as for SCRIBE".
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import TYPE_CHECKING, Literal

from ..devices import PRINTER_CHARS, PRINTER_COMMA
from ..word import SHORT_MASK, float_value, int_to_word, mant_to_int
from .forms import standard
from .reconstruction import used
from .runtime import STAR, return_via_pf, rows

if TYPE_CHECKING:
    from collections.abc import Sequence

    from ..cpu import Machine
    from ..spirel import GenieSpirel

__all__ = [
    "Dummy",
    "convert",
    "format_text",
    "format_words",
    "parse_format",
    "prescribe",
    "scribe",
    "scribe_lines",
]

LINE = 108  # print positions (LIB67 p.142)
_BLANK = 0o25  # the printer's blank hexad
_HEXADS = 9  # a word's hexads
_WORD_MASK = (1 << 54) - 1
_OPN_SHIFT = 33  # the OPN field: octal digits 3-7 of a word
_RUN = re.compile(r"[a-f0-9+\-.]+")
_POSITION = re.compile(r"(f\d+f)")
_CODES = {
    ch: code
    for code, ch in reversed(list(enumerate(PRINTER_CHARS)))
    if ch != "?"
}
_CODES[" "] = _BLANK
_CODES[","] = PRINTER_COMMA
_CHARS = dict(enumerate(PRINTER_CHARS)) | {_BLANK: " "}


@dataclass(frozen=True)
class Dummy:
    """A dummy variable of a FORMAT (LIB67 p.139-142)."""

    kind: Literal["hexad", "octal", "decimal", "position"]
    text: str  # the dummy as written, e.g. "-dd.ddde+dd"
    column: int  # print position, 1-based

    @property
    def words(self) -> int:
        """Return how many argument words the dummy takes (p.141)."""
        if self.kind == "position":
            return 0
        if self.kind == "hexad":
            return max(1, -(-self.text.count("a") // _HEXADS))
        return 1


def parse_format(text: str) -> list[str | Dummy]:
    """Return TEXT as text and dummies, in order (LIB67 p.139-142).

    A dummy is a run of special characters with an ``a`` (hexad), a
    ``b`` (octal) or a ``d`` (decimal) in it; ``f`` and a number and
    ``f`` is a position.  Other runs are text.
    """
    out: list[str | Dummy] = []

    def text_piece(piece: str) -> None:
        if out and isinstance(out[-1], str):
            out[-1] += piece
        elif piece:
            out.append(piece)

    at = 0
    for run in _RUN.finditer(text):
        text_piece(text[at : run.start()])
        column = run.start() + 1
        for part in _POSITION.split(run[0]):
            if _POSITION.fullmatch(part):
                out.append(Dummy("position", part, column))
            elif "a" in part:
                out.append(Dummy("hexad", part, column))
            elif "b" in part:
                out.append(Dummy("octal", part, column))
            elif "d" in part:
                out.append(Dummy("decimal", part, column))
            else:
                text_piece(part)
            column += len(part)
        at = run.end()
    text_piece(text[at:])
    return out


def _hexad_words(text: str) -> list[int]:
    """Return TEXT in printer hexads, nine to a word, blank-filled."""
    codes = []
    for ch in text:
        if ch not in _CODES:
            msg = f"{ch!r} has no printer code (1967 p.80)"
            raise ValueError(msg)
        codes.append(_CODES[ch])
    words = []
    for k in range(0, len(codes), _HEXADS):
        chunk = codes[k : k + _HEXADS]
        chunk += [_BLANK] * (_HEXADS - len(chunk))
        word = 0
        for code in chunk:
            word = word << 6 | code
        words.append(word)
    return words


def format_words(text: str) -> list[int]:
    """Return a FORMAT's words: its header and text (planner's call 33).

    The header's OPN field is ``0o100 x`` the number of dummies that take
    an argument, and its address the number of text words.

    RECONSTRUCTION format-storage: how a FORMAT is stored. Evidence:
    EXAMPLE3's back-translation (1967 p.70) shows its formats HEADER, IN
    and OUT in place as the words ``00 00000 00 0000 00007``, ``00 00500
    00 0000 00010`` and ``00 00300 00 0000 00010`` followed by text, and
    INVERT's MESS stands in place too (1967 p.80); LIB67 p.139 uses the
    lower-case letters as dummy characters; no page explains the header
    word. Ours: the header's OPN field is 0o100 times the number of
    dummies that take an argument and its address the number of text
    words; the text follows in printer hexads, nine to a word, the last
    word blank-filled; ``a``-``f`` are printer codes 12-17. SCRIBE reads
    a format's text by the header's address field.

    Raises
    ------
    ValueError
        If a character of TEXT has no printer code.
    """
    words = _hexad_words(text)
    dummies = sum(
        1 for d in parse_format(text) if isinstance(d, Dummy) and d.words
    )
    return [(0o100 * dummies) << _OPN_SHIFT | len(words), *words]


def _hexads(words: Sequence[int]) -> str:
    """Return the characters of WORDS' hexads, from the left."""
    return "".join(
        _CHARS.get(w >> (6 * (_HEXADS - 1 - k)) & 0o77, "?")
        for w in words
        for k in range(_HEXADS)
    )


def format_text(s: GenieSpirel, at: int) -> str:
    """Return the text of the FORMAT stored at AT in the run on S
    (planner's call 33; reconstruction format-storage).
    """
    used(s, "format-storage")
    m = s.machine
    n = m.mem[at] & SHORT_MASK
    return _hexads([m.mem[at + 1 + k] for k in range(n)]).rstrip()


# ------------------------------------------------------------ conversion


def convert(dummy: Dummy, word: int, *, integer: bool) -> str:
    """Return one argument WORD in DUMMY's field (LIB67 p.141-142).

    INTEGER says WORD is an integer, else it is floating (for a decimal
    dummy only).
    """
    return _convert(dummy, [word], integer=integer)


def _convert(dummy: Dummy, words: Sequence[int], *, integer: bool) -> str:
    match dummy.kind:
        case "hexad":
            chars = iter(_hexads(words).ljust(dummy.words * _HEXADS))
            return "".join(
                " " if c == "c" else next(chars) for c in dummy.text
            )
        case "octal":
            return _octal(dummy.text, words[0])
        case "decimal":
            word = words[0]
            value: int | float = (
                mant_to_int(word) if integer else float_value(word)
            )
            return _decimal(dummy.text, value)
        case _:
            return ""


def _octal(text: str, word: int) -> str:
    """Octal digits from the right of WORD into the ``b``'s (p.141)."""
    n = text.count("b")
    digits = f"{word & _WORD_MASK:018o}"[-n:] if n else ""
    nonzero = len(digits) - len(digits.lstrip("0"))
    shown = " " * min(nonzero, n - 1) + digits[min(nonzero, n - 1) :]
    out, k = [], 0
    for c in text:
        if c == "b":
            out.append(shown[k])
            k += 1
        else:
            out.append(" ")
    return "".join(out)


def _decimal(text: str, value: float) -> str:
    """Decimal conversion of VALUE in the dummy TEXT (p.141-143)."""
    mantissa, e, exponent = text.partition("e")
    if not e:
        return _fixed(mantissa, Decimal(value))
    places = mantissa.split(".")[0].count("d")
    exact = Decimal(value)
    if exact == 0:
        return _fixed(mantissa, exact) + "e" + _fixed(exponent, Decimal(0))
    power = exact.adjusted() - (places - 1)
    rounded = _rounded(exact.scaleb(-power), mantissa)
    if abs(rounded) >= Decimal(10) ** max(places, 1):
        power += 1
        rounded = _rounded(exact.scaleb(-power), mantissa)
    return _fixed(mantissa, rounded) + "e" + _fixed(exponent, Decimal(power))


def _rounded(value: Decimal, text: str) -> Decimal:
    """VALUE rounded half away from zero in TEXT's last digit (p.141)."""
    _, point, fraction = text.partition(".")
    places = fraction.count("d") if point else 0
    return value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def _fixed(text: str, value: Decimal) -> str:
    """VALUE in the fixed field TEXT (``+ - d . c``), with p.142's X."""
    value = _rounded(value, text)
    before, point, after = text.partition(".")
    sign = ""
    if "+" in before:
        sign = "-" if value < 0 else "+"
    elif "-" in before and value < 0:
        sign = "-"
    whole, _, fraction = f"{abs(value):f}".partition(".")
    digits_before = before.count("d")
    if whole == "0" and digits_before == 0:
        whole = ""
    slots = sum(1 for c in before if c in "d+-")
    number = sign + whole
    if len(number) > slots:
        number = "X" + number[len(number) - slots + 1 :] if slots else ""
    number = number.rjust(slots)
    out: list[str] = []
    k = 0
    for c in before:
        if c in "d+-":
            out.append(number[k])
            k += 1
        else:
            out.append(" ")
    if point:
        out.append(".")
        digits = iter(fraction)
        out.extend(next(digits, "0") if c == "d" else " " for c in after)
    return "".join(out)


# ------------------------------------------------------------ lines


class _Line:
    """The line SCRIBE is forming, and the lines it has printed."""

    def __init__(self) -> None:
        self.lines: list[str] = []
        self.chars = [" "] * LINE
        self.position = 1

    def put(self, text: str) -> None:
        """Write TEXT from the current position; beyond 108 is dropped."""
        for ch in text:
            if 1 <= self.position <= LINE:
                self.chars[self.position - 1] = ch
            self.position += 1

    def emit(self) -> None:
        """Print the line and start the next at position 1."""
        self.lines.append("".join(self.chars).rstrip())
        self.chars = [" "] * LINE
        self.position = 1

    def move(self, position: int) -> None:
        """``fnf``: go to position N; ``f0f`` starts a new line (p.142)."""
        if position == 0:
            self.emit()
        else:
            self.position = position


def scribe_lines(text: str, values: Sequence[tuple[int, bool]]) -> list[str]:
    """Return the lines SCRIBE prints for VALUES in the format TEXT.

    VALUES are (word, integer) in order, a non-scalar's elements by rows
    already (LIB67 p.140).  The dummies are filled in order; more values
    than dummies restart the format on a new line, and fewer stop at the
    first dummy left unfilled; ``fnf`` moves to position n and ``f0f``
    starts a new line (p.140, p.142).

    RECONSTRUCTION format-rules: how SCRIBE reads a format and prints
    values in it where LIB67's rules and examples stop. Evidence: LIB67
    p.139-143 give the dummy characters, the conversions with examples,
    the 108-position line and the restart of the format for more
    values; 1967 p.41 and p.46 give FORMAT and SCRIBE; the design spec
    records that the rules beyond the manual's examples are lost. Ours:
    the choices listed in this module's docstring: which runs of
    special characters are dummies (the comma is not special), the sign
    of a dummy with no sign position, rounding half away from zero,
    zero in ``e`` form, an overflowed exponent, an integer part of 0,
    leading octal zeros, long hexad dummies, codes with no character,
    the end of the line, where a format restarts and stops, and a
    format with no argument dummy printing once.  The callers record
    the id, so that this stays a pure function.
    """
    items = parse_format(text)
    takes = any(isinstance(d, Dummy) and d.words for d in items)
    line = _Line()
    used = 0
    while True:
        for item in items:
            if isinstance(item, str):
                line.put(item)
            elif item.kind == "position":
                line.move(int(item.text[1:-1]))
            elif used >= len(values):
                line.emit()
                return line.lines
            else:
                taken = values[used : used + item.words]
                used += item.words
                words = [w for w, _ in taken]
                line.put(_convert(item, words, integer=taken[0][1]))
        line.emit()
        if used >= len(values) or not takes:
            return line.lines


# ------------------------------------------------------------ stand-ins


def _counter(s: GenieSpirel, name: str) -> int:
    """Return the VT address of the library constant NAME (LIB67 p.16)."""
    vt = s.lookup(name)
    if vt is None:  # pragma: no cover - install67 defines both
        raise LookupError(name)
    return vt


def _add(s: GenieSpirel, name: str, n: int) -> int:
    """Add N to the library constant NAME; return its new value."""
    vt = _counter(s, name)
    value = mant_to_int(s.machine.mem[vt]) + n
    s.machine.mem[vt] = int_to_word(value)
    return value


def _arguments(m: Machine) -> list[int]:
    """Return the words on the B6-list before the count, and drop them
    and the count (LIB67 p.139: minus their number, after them).
    """
    b6 = m.b[6]
    n = -mant_to_int(m.mem[b6 - 1])
    m.b[6] = b6 - 1 - n
    return [m.mem[b6 - 1 - n + k] for k in range(n)]


def _values(
    s: GenieSpirel, items: Sequence[str | Dummy], words: Sequence[int]
) -> list[tuple[int, bool]]:
    """Return the values of the argument WORDS for the dummies ITEMS.

    A word with the ``*`` bit is a non-scalar's codeword address: its
    elements by rows (LIB67 p.140); otherwise a scalar's address.  A
    scalar in a hexad dummy of more than nine ``a``'s gives the words
    after it too (p.141).  An element is an integer if its exponent field
    is +0, as PRINT reads it.
    """
    mem = s.machine.mem
    dummies = [d for d in items if isinstance(d, Dummy) and d.words]
    k = 0
    out: list[int] = []
    for word in words:
        address = word & SHORT_MASK
        if word & STAR:
            by_row = rows(s, address) or []
            elements = [w for row in by_row for w in row]
            while elements:
                n = dummies[k % len(dummies)].words if dummies else 1
                out += elements[:n]
                elements = elements[n:]
                k += 1
            continue
        n = dummies[k % len(dummies)].words if dummies else 1
        out += [mem[address + j] for j in range(n)]
        k += 1
    return [(w, w >> 48 == 0) for w in out]


def _print(s: GenieSpirel, m: Machine, at: int, words: Sequence[int]) -> int:
    """Print WORDS' values in the FORMAT at AT; count the lines in LINCT;
    return how many were printed.
    """
    text = format_text(s, at)
    used(s, "format-rules")
    lines = scribe_lines(text, _values(s, parse_format(text), words))
    m.printer.lines.extend(lines)
    _add(s, "LINCT", len(lines))
    return len(lines)


def scribe(s: GenieSpirel, m: Machine) -> None:
    """SCRIBE(A1,...,AK,F): print A1 ... AK in the format F (LIB67
    p.139-143).

    The arguments are on the B6-list, F's address last, then minus their
    number; values are read by address, a non-scalar's by its ``*``
    codeword address.  LINCT counts the lines.  The arguments are
    dropped, and it returns through PF.
    """
    words = _arguments(m)
    if not _standard(s, m, "SCRIB", words[:-1]):
        return
    _print(s, m, words[-1] & SHORT_MASK, words[:-1])
    return_via_pf(m)


def _standard(s: GenieSpirel, m: Machine, name: str, words: list[int]) -> bool:
    """Say whether every vector or matrix among the argument WORDS is in
    a standard form; if not, the run has stopped (`forms.standard`).
    """
    return all(standard(s, m, name, w & SHORT_MASK) for w in words if w & STAR)


def _title(s: GenieSpirel, m: Machine, word: int) -> list[str]:
    """PRESCRIBE's title: a FORMAT's text, or a vector's hexads 108 to a
    line (LIB67 p.132).
    """
    if word & STAR:
        by_row = rows(s, word & SHORT_MASK) or []
        text = _hexads([w for row in by_row for w in row]).rstrip()
        return [text[k : k + LINE].rstrip() for k in range(0, len(text), LINE)]
    used(s, "format-rules")
    return scribe_lines(format_text(s, word & SHORT_MASK), [])


def prescribe(s: GenieSpirel, m: Machine) -> None:
    """PRESCRIBE(A1,...,AK,F,N,TITLE,LIMIT): SCRIBE with page control
    (LIB67 p.132-133).

    When LINCT is 0 or exceeds LIMIT on entry, PAGCT is incremented and
    a heading printed (planner's call 49): three blank lines, ``PAGE n``
    right-aligned to position 108, the title lines and a blank line; then
    LINCT is 5 plus the title's lines.  Then SCRIBE(A1,...,AK,F), then N
    blank lines; LINCT counts them all.

    RECONSTRUCTION prescribe-heading: the heading PRESCRIBE prints.
    Evidence: LIB67 p.132: a heading, after PAGCT is incremented, is a
    1/2 inch margin (3 blank lines), a line with "date and time" at the
    left and "page no" at the right, the title, and a blank line, and
    LINCT is then 5 plus the title's lines; p.133: "Setting LINCTR = 0
    forces a new page on the next entry to PRESCRIBE". The words of the
    page-number line are not shown. Ours: the line is ``PAGE n``
    right-aligned to position 108, with no date and time, since the
    emulator has no calendar clock (SP68's DATIME *131 is not
    modelled); a heading is printed when LINCT is 0 or exceeds LIMIT;
    the page break itself is not recorded.
    """
    words = _arguments(m)
    if not _standard(s, m, "PRESC", [*words[:-4], words[-2]]):
        return
    mem = m.mem
    n = mant_to_int(mem[words[-3] & SHORT_MASK])
    limit = mant_to_int(mem[words[-1] & SHORT_MASK])
    linct = mant_to_int(mem[_counter(s, "LINCT")])
    if linct == 0 or linct > limit:
        used(s, "prescribe-heading")
        page = _add(s, "PAGCT", 1)
        title = _title(s, m, words[-2])
        m.printer.lines.extend(
            ["", "", "", f"PAGE {page}".rjust(LINE), *title, ""]
        )
        mem[_counter(s, "LINCT")] = int_to_word(5 + len(title))
    _print(s, m, words[-4] & SHORT_MASK, words[:-4])
    m.printer.lines.extend([""] * max(n, 0))
    _add(s, "LINCT", max(n, 0))
    return_via_pf(m)

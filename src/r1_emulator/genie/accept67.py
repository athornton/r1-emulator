"""1967 GENIE's ACCEPT: a typed line read into the list (1967 p.43).

ACCEPT is ←INOU's operation 10 (LIB67 p.164; planner's call 129). It
takes one line through SAMPLE's Python core (`Spirel1968.take_line`),
reads it into the list's items and returns after the null word.

The line is read by the rules of 1967 p.43:

- values are separated by commas, blanks around them ignored;
- a decimal number is read as DATA reads one (1967 p.38), by
  `runtime.decimal_word`;
- ``+`` and octal digits only is an octal word, right-justified;
- a value starting with ``T`` or ``F`` is TRUE (-Z) or FALSE (-1);
- ``→`` leaves a whole item as it is;
- ``(n)`` or ``(n,m)`` before a vector's or matrix's values makes it
  anew, of that size, through STEX, as DATA does; otherwise it takes as
  many values as it has elements, a matrix by rows;
- a complex scalar is two items, the second named ditto, each taking a
  value;
- with SL14 off, ``ACCEPT NAME`` is printed for each item, as DATA's
  ``DATA NAME`` is (1967 p.38).

The line's text is read whether SAMPLE would return to PF or PF+1: a
line ``F`` is FALSE to ACCEPT, though SAMPLE takes it as a command.

RECONSTRUCTION accept-errors: what ACCEPT does with a line it cannot
read. Evidence: 1967 p.43 gives the forms above and three example lines,
"n or nxm values must be typed", and nothing on a line that breaks the
rules; DATA's errors stop the run (planner's call 13). Ours: a value
that cannot be read, a size before a scalar's value or not positive, a
null vector or matrix with no size typed, too few values or too many
stop the run with ``GENIE: ACCEPT NAME: ...`` naming the item, then the
line; nothing is stored or printed for a line with an error, since the
whole line is read before any item is stored.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..cpu import SL, Halt, Machine
from .analyse import FALSE_WORD, TRUE_WORD
from .reconstruction import used
from .runtime import SL14, Operand, cells, create, decode_parameter, fail

if TYPE_CHECKING:
    from ..spirel import Spirel1968

__all__ = ["LEAVE", "accept"]

LEAVE = "→"
"""Typed for an item that is to stay as it is (1967 p.43)."""

_OCTAL_DIGITS = 18


@dataclass(frozen=True)
class _Size:
    """A typed ``(n)`` or ``(n,m)``."""

    dims: tuple[int, int | None]


@dataclass(frozen=True)
class _Item:
    """What a line does to one item of the list."""

    name: str
    address: int
    kind: str
    words: list[int] | None  # None: leave it as it is
    size: tuple[int, int | None] | None = None  # make it anew first


class _LineError(Exception):
    """A line ACCEPT cannot read (reconstruction accept-errors)."""


def _tokens(line: str) -> list[str | _Size]:
    """Split LINE at the commas outside parentheses into values and
    sizes, each stripped of blanks.
    """
    pieces, depth, piece = [], 0, ""
    for c in line:
        depth += {"(": 1, ")": -1}.get(c, 0)
        if c == "," and depth == 0:
            pieces.append(piece)
            piece = ""
        else:
            piece += c
    pieces.append(piece)
    out: list[str | _Size] = []
    for text in (p.strip() for p in pieces):
        if text.startswith("(") and text.endswith(")"):
            out.append(_size(text[1:-1]))
        else:
            out.append(text)
    return out


def _size(text: str) -> _Size:
    parts = [p.strip() for p in text.split(",")]
    if len(parts) > 2 or not all(p.isdigit() and int(p) > 0 for p in parts):
        msg = f"the size ({text}) is not (n) or (n,m), n and m positive"
        raise _LineError(msg)
    n = int(parts[0])
    return _Size((n, int(parts[1]) if len(parts) == 2 else None))


def _value(text: str, number: Callable[[str], int | str]) -> int:
    """Return the word of a typed value other than ``→``."""
    if text[:1] in ("T", "F"):
        return TRUE_WORD if text[0] == "T" else FALSE_WORD
    digits = text[1:]
    if text[:1] == "+" and digits.isdigit() and "8" not in digits:
        if "9" not in digits and len(digits) <= _OCTAL_DIGITS:
            return int(digits, 8)
    word = number(text)
    if isinstance(word, str):
        raise _LineError(word.removeprefix("DATA: "))
    return word


def _plan(
    s: Spirel1968,
    m: Machine,
    at: int,
    line: str,
    number: Callable[[str], int | str],
) -> list[_Item]:
    """Read LINE into what it does to each item of the list at AT."""
    tokens = _tokens(line)
    items: list[_Item] = []
    name = ""
    while m.mem[at] != 0:
        operand = decode_parameter(m, at)
        at += 1
        name = operand.name
        try:
            items.append(_item(s, m, operand, tokens, number))
        except _LineError as e:
            msg = f"ACCEPT {name}: {e}, in the line {line!r}"
            raise _LineError(msg) from None
    if tokens:
        msg = f"ACCEPT {name}: more values than the list takes, in the line"
        raise _LineError(f"{msg} {line!r}")
    return items


def _item(
    s: Spirel1968,
    m: Machine,
    operand: Operand,
    tokens: list[str | _Size],
    number: Callable[[str], int | str],
) -> _Item:
    """Take OPERAND's values from the front of TOKENS."""
    if not tokens:
        raise _LineError("no value typed")
    first = tokens.pop(0)
    if first == LEAVE:
        return _Item(operand.name, operand.address, operand.kind, None)
    if operand.kind == "scalar":
        if isinstance(first, _Size):
            raise _LineError("a size typed for a scalar")
        word = _value(first, number)
        return _Item(operand.name, operand.address, "scalar", [word])
    size = None
    if isinstance(first, _Size):
        size = first.dims
    else:
        tokens.insert(0, first)
    count = _count(s, m, operand.address, size)
    values = tokens[:count]
    del tokens[:count]
    if len(values) < count or any(
        isinstance(v, _Size) or v == LEAVE for v in values
    ):
        raise _LineError(f"{count} values wanted")
    words = [_value(str(v), number) for v in values]
    return _Item(operand.name, operand.address, "array", words, size)


def _count(
    s: Spirel1968, m: Machine, at: int, size: tuple[int, int | None] | None
) -> int:
    """Return how many values the vector or matrix at AT takes."""
    if size is not None:
        return size[0] * (size[1] or 1)
    if m.mem[at] == 0:
        raise _LineError("a null vector or matrix; type its size first")
    return sum(len(row) for row in cells(s, at))


def accept(
    s: Spirel1968,
    m: Machine,
    at: int,
    *,
    number: Callable[[str], int | str],
) -> None:
    """ACCEPT the list whose parameter words are at AT, then return
    after the null word; NUMBER reads a decimal number as DATA does.

    With no line typed yet, the run waits with CC at ←INOU, to run it
    again when keys are typed (planner's call 130), or stops.
    """
    first = decode_parameter(m, at).name if m.mem[at] else ""
    s.sample_for = f"ACCEPT {first}".rstrip()
    try:
        typed = s.take_line(m)
    finally:
        s.sample_for = "SAMPLE"
    if typed is None:
        return
    end = at
    while m.mem[end] != 0:
        end += 1
    try:
        items = _plan(s, m, at, typed.text, number)
    except _LineError as e:
        used(s, "accept-errors")
        fail(m, str(e))
        return
    _store(s, m, items, end + 1)


def _store(s: Spirel1968, m: Machine, items: list[_Item], back: int) -> None:
    """Store ITEMS in turn, then return to BACK."""
    for k, item in enumerate(items):
        if item.size is not None:
            rest = items[k:]
            then = _remade(s, rest, back)
            create(s, m, item.address, item.size, then)
            return
        _put(s, m, item)
        if m.halt is Halt.HANG:
            return
    m.b[0] = back


def _remade(
    s: Spirel1968, items: list[_Item], back: int
) -> Callable[[Machine], None]:
    def then(m: Machine) -> None:
        first = items[0]
        _put(s, m, first)
        _store(s, m, items[1:], back)

    return then


def _put(s: Spirel1968, m: Machine, item: _Item) -> None:
    """Store ITEM's words, by row for a matrix, and echo it."""
    if item.words is not None:
        if item.kind == "scalar":
            m.mem[item.address] = item.words[0]
        else:
            addresses = [a for row in cells(s, item.address) for a in row]
            for address, word in zip(addresses, item.words, strict=True):
                m.mem[address] = word
    if not m.light_on(SL, SL14):
        m.printer.lines.append(f"ACCEPT {item.name}")

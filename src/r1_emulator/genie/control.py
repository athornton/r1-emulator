"""CONTROL and CCONTROL: a SPIREL control word composed and applied.

1964 p.14 has CONTROL(n,+WXYZ,r,f) compose a control word and execute
*126 in SPIREL with it; LIB67 p.61 (CONTROL) and p.39 (CCONTROL) say
the same of 1967's, CCONTROL applying it to the real part, then the
imaginary part, of a complex name (planner's call 115).  The fields are
N (five triads), WXYZ and R (four each), and F is the name's address
(SPIREL's ``nnnnn wxyz rrrr fffff``, SP64 p.17; SP68 p.2).

The stand-in does the print (w = 4) and punch (w = 5) operations of
SP64 p.20-21 and SP68 p.13-16, as `apply` lists, with the recursion
through an array of SP68 p.32.

In 1967 LIB67 p.61's rule for the name is checked as far as a run can:
x must be 0 (a scalar) with N at least 1, or 4 (a vector, matrix, array
or program).  A word breaking that prints ``ERROR IN CONTROL
PARAMETERS`` and goes on (LIB67 p.4-5, call 32), doing nothing.  1964
has no such rule (1964 p.14 only composes the word and executes *126),
so a 1964 word goes to the stand-in as it is (user's ruling,
2026-12-23).  A word the stand-in does not do stops the run in both
dialects, as XCWD's stand-in does (`Spirel1968._xcwd`).

LIB67 p.61's N = 1 for a scalar is the programmer's to keep: F is only
an address, so a run cannot tell a scalar from a label (1964 p.36 gives
a label N = 2), and ``CONTROL(2,+4030,0,K)`` prints K and the word
after it, as SPIREL would (user's ruling, 2026-12-23).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..cpu import SL
from ..devices import FLEX_CR, octal_word_frames
from ..spirel import codeword
from ..word import SHORT_MASK, WORD_MASK, mant_to_int
from .library import ARRAY_MARK
from .reconstruction import used_by
from .runtime import (
    SL14,
    error_line,
    fail,
    format_number,
    return_via_pf,
    tagged_frames,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from ..cpu import Machine
    from ..spirel import GenieSpirel

__all__ = [
    "apply",
    "ccontrol",
    "compose",
    "control64",
    "control67",
    "standard_shape",
]

_ZERO_INDEX = 0o7777  # R for the 0th word of a block (SP68 p.3)
# Words a line of each print format y holds (SP64 p.20; SP68 p.13).
_OCTAL, _HEXAD, _DECIMAL = 0, 1, 3
_PER_LINE = {_OCTAL: 4, _HEXAD: 12, _DECIMAL: 5}
_TAGGED = 4  # punch mode y = 4: hexad with tags and checksum
# A codeword's fields other than its length and address, for a standard
# vector, a standard matrix and a standard matrix's row (`runtime.create`).
_SHAPE_BITS = WORD_MASK & ~(SHORT_MASK << 39 | SHORT_MASK)
_VECTOR = codeword(0, 0, index=1, modifiers=("B1",))
_MATRIX = codeword(
    0, 0, index=1, modifiers=("B1",), indirect=True, codewords=True
)
_ROW = codeword(0, 0, index=1, modifiers=("B2",))


def compose(n: int, wxyz: int, r: int, f: int) -> int:
    """Return the control word ``nnnnn wxyz rrrr fffff`` (SP68 p.2)."""
    return (
        (n & SHORT_MASK) << 39
        | (wxyz & 0o7777) << 27
        | (r & 0o7777) << 15
        | f & SHORT_MASK
    )


def control64(s: GenieSpirel, m: Machine) -> None:
    """CONTROL (*230) in 1964 (1964 p.14, p.36, p.80)."""
    _control(s, m, "CONTROL", 1, is_1967=False)


def control67(s: GenieSpirel, m: Machine) -> None:
    """CONTROL in 1967 (LIB67 p.61)."""
    _control(s, m, "CONTROL", 1, is_1967=True)


def ccontrol(s: GenieSpirel, m: Machine) -> None:
    """CCONTROL(N,WXYZ,R,CNAME): CONTROL applied "to the real then the
    imaginary part of a named complex quantity" (LIB67 p.39).  CNAME is
    two words on the B6-list (LIB67 p.17), the real part's address and
    the imaginary part's, each taken as CONTROL takes f.
    """
    _control(s, m, "CCONTROL", 2, is_1967=True)


def _control(
    s: GenieSpirel, m: Machine, name: str, parts: int, *, is_1967: bool
) -> None:
    """Compose the control word of each of PARTS names on the B6-list,
    after the addresses of N, WXYZ and R, and apply them in turn; drop
    the parameters and return through PF.
    """
    b6 = m.b[6]
    count = 3 + parts
    at = [m.mem[b6 - k] & SHORT_MASK for k in range(count, 0, -1)]
    n, wxyz, r = (mant_to_int(m.mem[a]) for a in at[:3])
    words = [compose(n, wxyz, r, f) for f in at[3:]]
    if is_1967 and not all(_allowed(cw) for cw in words):
        error_line(m, name, "PARAMETERS")
    else:
        for cw in words:
            if not apply(s, m, cw, is_1967=is_1967):
                return
    m.b[6] = b6 - count
    return_via_pf(m)


def _allowed(cw: int) -> bool:
    """Whether CW keeps LIB67 p.61's rule for the name as far as a run
    can tell: x = 0 with N at least 1, or x = 4.
    """
    n, x = cw >> 39 & SHORT_MASK, cw >> 33 & 7
    return x == 4 or (x == 0 and n > 0)


def apply(s: GenieSpirel, m: Machine, cw: int, *, is_1967: bool) -> bool:
    """Do the control word CW as *126 would; return False after stopping
    the run.

    Done: print (w = 4) in octal, hexad or decimal (y = 0, 1, 3), and
    punch (w = 5) in hexad with tags and checksum (y = 4), with x = 0 (N
    words from F) or x = 4 (through the array labelled at F).  The
    location format z is 0 in 1964 (SP64 p.21's ``40y0``) and 0, 2 or 3
    in 1967 (SP68 p.13); a punch's z is 0 or 1 (SP68 p.15; 1964's
    ``50y0``, SP64 p.21, uses SL14 instead).  Anything else stops the
    run.  With x = 0 and N = 0 (reachable only in 1964) there are no
    words, and nothing is printed or punched: a choice, as SP64 p.17
    gives N = 0 a meaning only for a block.
    """
    n, wxyz, r, f = (
        cw >> 39 & SHORT_MASK,
        cw >> 27 & 0o7777,
        cw >> 15 & 0o7777,
        cw & SHORT_MASK,
    )
    w, x, y, z = (wxyz >> k & 7 for k in (9, 6, 3, 0))
    if x not in (0, 4):
        return _not_done(m, cw)
    if x == 0 and n == 0:
        return True
    if x == 0 and f + n > len(m.mem):
        return _past_memory(m, cw)
    if w == 4 and y in _PER_LINE and z in ((0, 2, 3) if is_1967 else (0,)):
        if y == _HEXAD and z:
            return _not_done(m, cw)
        if x == 0:
            _print(s, m, list(range(f, f + n)), (y, z), f)
            return True
        try:
            blocks = _blocks(s, n, r, f)
        except _UnreachableError:
            return _past_memory(m, cw)
        for addresses, first in blocks:
            _print(s, m, addresses, (y, z), first)
        return True
    if w == 5 and y == _TAGGED and z in ((0, 1) if is_1967 else (0,)):
        monitor = not z if is_1967 else not m.light_on(SL, SL14)
        return _punch(s, m, cw, monitor=monitor)
    return _not_done(m, cw)


def _past_memory(m: Machine, cw: int) -> bool:
    fail(m, f"CONTROL: control word {cw:018o} reaches past memory")
    return False


def _not_done(m: Machine, cw: int) -> bool:
    fail(m, f"XCWD: the stand-in does not do control word {cw:018o}")
    return False


class _UnreachableError(Exception):
    """A codeword x = 4 follows leads outside memory, or too deep."""


_DEPTH = 8  # levels of codewords x = 4 follows before giving up


def _blocks(
    s: GenieSpirel, n: int, r: int, f: int, depth: int = 0
) -> list[tuple[list[int], int]]:
    """Return the words x = 4 reaches from the codeword at F, a list of
    lowest-level blocks, each its addresses and the relative location of
    its first word (SP68 p.3-4, p.32).

    A block of codewords (a-bit) is gone through for its first N blocks
    (N = 0: all of them), each with N' = R and R' = 0; a block of words
    is taken as x = 1 takes it: R = 0 from its first word, R = 7777 from
    its 0th, else from its Rth, and N words, N = 0 meaning the rest of
    the block.  A null codeword has no words.

    Raises
    ------
    _UnreachableError
        If a block lies outside memory, or codewords nest past `_DEPTH`.
    """
    size = len(s.machine.mem)
    word = s.machine.mem[f]
    if word == 0:
        return []
    first, length = s.block(f)
    if depth > _DEPTH or first + length > size:
        raise _UnreachableError
    if word & ARRAY_MARK:
        count = length if n == 0 else min(n, length)
        return [
            block
            for k in range(count)
            for block in _blocks(s, r, 0, first + k, depth + 1)
        ]
    origin = first - (word >> 27 & 0o7777)  # element k is at origin + k
    if r == 0:
        start = first
    elif r == _ZERO_INDEX:
        start = origin
    else:
        start = origin + r
    count = first + length - start if n == 0 else n
    if start < 0 or start + count > size:
        raise _UnreachableError
    return [(list(range(start, start + max(count, 0))), start - origin)]


def _print(
    s: GenieSpirel,
    m: Machine,
    addresses: Sequence[int],
    form: tuple[int, int],
    location: int,
) -> None:
    """Print the words at ADDRESSES in FORM (y, z): format y, with a
    line's first word's LOCATION at its left in octal (z = 0) or decimal
    (z = 3), or not (z = 2); hexads (y = 1) as `print_hexads` prints
    them.

    RECONSTRUCTION control-print-layout: the lines CONTROL's octal and
    decimal print forms make. Evidence: SP64 p.20-21 and SP68 p.13-14
    give the words per line (4 octal, 5 decimal), the location at the
    left and the decimal number forms, but no column layout. Ours: the
    location right-aligned in 5 columns and a space; octal words as 18
    digits, a space between; decimal words as PRINT prints them
    (`format_number`, reconstruction print-layout-1964), each
    right-aligned in 19 columns with a space between; each block printed
    starts a line, and no block identifier is printed under SL14.
    """
    y, z = form
    if y == _HEXAD:
        if addresses:
            s.print_hexads(len(addresses), addresses[0])
        return
    used_by(m, "control-print-layout")
    mem = m.mem
    per = _PER_LINE[y]
    for k in range(0, len(addresses), per):
        line = [mem[a] for a in addresses[k : k + per]]
        at = location + k
        where = "" if z == 2 else f"{at:>5}" if z == 3 else f"{at:>5o}"
        text = (
            " ".join(f"{w:018o}" for w in line)
            if y == _OCTAL
            else " ".join(f"{format_number(w):>19}" for w in line)
        )
        m.printer.lines.append(f"{where} {text}" if where else text)


def _punch(s: GenieSpirel, m: Machine, cw: int, *, monitor: bool) -> bool:
    """Punch in hexad with tags and checksum (SP64 p.31-32): x = 0, N
    words from F; x = 4 with N and R zero, all of a standard vector or
    matrix labelled at F.

    RECONSTRUCTION control-punch-form: the tape CONTROL's punch makes.
    Evidence: SP64 p.21 and SP68 p.15 have monitoring (SL14 off in 1964,
    z even in 1967) precede what is punched by control words that read
    it back into the same place, and SP64 p.31-32 give the tagged words
    and their checksum, but no page shows those control words. Ours:
    with monitoring, a CR and the read control word as 18 octal digits,
    ``nnnnn 0040 0000 fffff`` for x = 0, ``nnnnn 0240 0000 fffff`` for a
    standard vector and ``nnnnn 0440 cccc fffff`` for a standard matrix
    of n rows and c columns (SP68 p.6-7), F being the punch word's; then
    a CR, the words with their own tags, and the checksum, as PUNCH
    (reconstruction punch-tape-form).  Part of an array, or an array of
    another shape, stops the run as not done.
    """
    used_by(m, "control-punch-form")
    n, r, f = cw >> 39 & SHORT_MASK, cw >> 15 & 0o7777, cw & SHORT_MASK
    x = cw >> 33 & 7
    if x == 0:
        read = n << 39 | 0o0040 << 27 | f
        addresses = list(range(f, f + n))
    else:
        try:
            blocks = _blocks(s, 0, 0, f)
        except _UnreachableError:
            return _past_memory(m, cw)
        shape = standard_shape(s, f)
        if n or r or shape is None:
            return _not_done(m, cw)
        rows, cols = shape
        form = 0o0240 if cols is None else 0o0440
        read = rows << 39 | form << 27 | (cols or 0) << 15 | f
        addresses = [a for block, _ in blocks for a in block]
    frames = octal_word_frames(read) if monitor else []
    frames.append(FLEX_CR)
    frames += tagged_frames([(m.mem[a], m.tags[a]) for a in addresses])
    for frame in frames:
        m.punch.punch(frame)
    return True


def standard_shape(s: GenieSpirel, f: int) -> tuple[int, int | None] | None:
    """Return (rows, columns) of a standard matrix labelled at F, (length,
    None) of a standard vector, None for anything else.

    The codewords' fields other than length and address must be those
    `runtime.create` gives: a vector's index 1 and B1, a matrix's the
    a-bit and ``*`` bit too, its rows' index 1 and B2 (1964 p.82; SP68
    p.6-7); and every block must lie in memory.
    """
    mem = s.machine.mem
    shape = mem[f] & _SHAPE_BITS
    length = _length_in_memory(s, f)
    if length is None or shape not in {_VECTOR, _MATRIX}:
        return None
    if shape == _VECTOR:
        return length, None
    first = s.block(f)[0]
    widths = set()
    for k in range(length):
        row = first + k
        width = _length_in_memory(s, row)
        if mem[row] & _SHAPE_BITS != _ROW or width is None:
            return None
        widths.add(width)
    if len(widths) != 1:
        return None
    return length, widths.pop()


def _length_in_memory(s: GenieSpirel, at: int) -> int | None:
    """Return the length of the block labelled at AT, None if it is 0 or
    the block runs past the top of memory.
    """
    first, length = s.block(at)
    if not length or first + length > s.machine.rules.memory_top + 1:
        return None
    return length

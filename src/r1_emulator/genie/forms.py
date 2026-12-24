"""Python stand-ins for the 1967 library's routines of non-standard forms.

TTAKE (LIB67 p.154) makes an upper triangular matrix, whose rows do not
start at index 1; MINDEX (p.113) changes a vector's or matrix's initial
indices and B-mods; MINSERT (p.114) inserts or deletes elements, rows or
columns; MPATCH (p.119) moves part of one vector or matrix into another;
MTAKE (p.125) makes an array of up to five dimensions, and ATAKE (p.26)
an ARRAY of such arrays.  `standard` is the test by which the other
stand-ins, PRINT and PUNCH refuse a form that is not standard (planner's
call 93).  The routines are registered by name in
`runtime67.STAND_INS_67`.  None of this is the original code.

A vector's or a matrix's codeword gives its block's initial index i in
bits 16-27, and F = f + i is the block's first word (SP68 p.7-8;
`Spirel1968.block`); bits 32-39 are its B-mods.  The standard forms have
i = 1 and B1 in the codeword, and i = 1 and B2 in a matrix's row
codewords (1967 p.94).  GENIE subscripting loads the subscripts into B1
... B5 and addresses through the codewords (1967 p.93, p.26 rule 12), so
it reaches the elements of any form.

MINDEX, MINSERT, MPATCH, MTAKE and ATAKE take a variable number of
arguments, whose addresses are on the B6-list with no count (LIB67
p.17).  Each reads them backward from the last: the operand's codeword
tells MINDEX, MINSERT and MPATCH which form they were given, and N tells
MTAKE and ATAKE how many dimensions (planner's call 94).  The output
argument is a name (LIB67 p.18), whose B6-list word has the ``*`` bit
(1967 p.91), and the scalar arguments' words have not: MTAKE and ATAKE
check that, so an N that is not the number of their arguments stops the
run rather than misreading the B6-list.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ..spirel import codeword
from ..word import MANT_MASK, SHORT_MASK, mant_to_int
from .library import ARRAY_MARK
from .reconstruction import used
from .runtime import STAR, call_stex, error_line, fail, number, return_via_pf

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from ..cpu import Machine
    from ..spirel import GenieSpirel

__all__ = [
    "atake",
    "catake",
    "cmtake",
    "index_field",
    "initial_index",
    "is_array",
    "mindex",
    "minsert",
    "mpatch",
    "mtake",
    "standard",
    "ttake",
]

_MODS = 0o377 << 15  # bits 32-39, the B-mods
_INDEX = 0o7777 << 27  # bits 16-27, the initial index
_LARGEST_INDEX = 0o3777  # 12-bit ones' complement


def initial_index(cw: int) -> int:
    """Return a codeword's initial index i (bits 16-27, 12-bit ones'
    complement, SP68 p.7).
    """
    index = cw >> 27 & 0o7777
    return index if index < 0o4000 else index - 0o7777


def index_field(i: int) -> int:
    """Return the initial index I as the codeword's 12-bit ones'
    complement field, zero as 7777 (SP68 p.7: "zero i is denoted by
    i=7777").
    """
    return i if i > 0 else 0o7777 + i


def _modifiers(cw: int) -> int:
    """Return a codeword's B-mod bits: Bk is bit k, CC bit 0."""
    return cw >> 15 & 0o377


def _plain(cw: int, k: int) -> bool:
    """Say whether CW has initial index 1 and is modified by Bk alone."""
    return initial_index(cw) == 1 and _modifiers(cw) == 1 << k


def is_array(s: GenieSpirel, at: int) -> bool:
    """Say whether the codeword at AT is an ARRAY's, or its mark: whether
    its lowest level, reached through the ``*`` codewords of a matrix or
    of MTAKE's array, holds codewords (the a-bit; planner's calls 47 and
    94).
    """
    mem = s.machine.mem
    cw = mem[at]
    while cw & ARRAY_MARK and cw != ARRAY_MARK and cw & STAR:
        first, n = s.block(at)
        if n == 0:
            return False
        at = first
        cw = mem[at]
    return bool(cw & ARRAY_MARK)


def standard(s: GenieSpirel, m: Machine, name: str, at: int) -> bool:
    """Say whether the codeword at AT labels a vector or matrix in a
    standard form, or nothing; if not, stop the run naming NAME.

    RECONSTRUCTION standard-forms-only: what the library does with a
    vector or matrix that is not in a standard form. Evidence: 1967 p.94
    gives the standard forms, initial index 1, indexed by B1 (a matrix's
    columns by B2); LIB67's pages take a
    "standard vector" or "standard matrix", and only DIAG (p.81) says it
    takes another, TTAKE's upper triangular one (p.154); MINDEX and
    TTAKE make such forms, and GENIE subscripting copes (1967 p.93); no
    page says what any other routine, PRINT or PUNCH does with one.
    Ours: they accept only the standard forms (the initial index 1
    and B1 in the codeword, and in a matrix's row codewords 1 and B2,
    with no level below them), and otherwise stop the run with
    ``GENIE: NAME: not a standard vector or matrix`` (planner's call
    93).  A matrix whose rows differ in length is refused as before
    (`matrices._value`).  LENGTH, ROW and COL, which read only the
    dimensions of "a vector" or "a matrix" (p.99, p.137, p.59), and
    MINDEX, MINSERT and MPATCH, which take one "in the STEX domain"
    (p.113, p.114, p.119), do not ask.
    """
    mem = m.mem
    cw = mem[at]
    if cw in (0, ARRAY_MARK):
        return True
    ok = _plain(cw, 1)
    if ok and cw & STAR:
        first, n = s.block(at)
        ok = all(
            mem[first + i] == 0
            or (_plain(mem[first + i], 2) and not mem[first + i] & STAR)
            for i in range(n)
        )
    if not ok:
        used(s, "standard-forms-only")
        fail(m, f"{name}: not a standard vector or matrix")
    return ok


def ttake(s: GenieSpirel, m: Machine) -> None:
    """TTAKE(A,N): make A an N x N upper triangular matrix of zeros
    (LIB67 p.154).

    The addresses of A's codeword and of N are on the B6-list, and are
    dropped.  "Storage formerly addressed as A is freed; then, if N > 0,
    a triangular matrix is created.  If N = 0, any storage for A is
    freed and A is cleared."  Row i holds the elements i ... N, its
    codeword's initial index i, the form DIAG takes: "initial row
    indices 1,2,...,n for an n X n matrix" (p.81).  A negative N is
    taken as 0, as VSPACE takes a length below 1 (our choice; p.154 says
    nothing of it); a floating N stops the run (p.154: "the size").
    """
    b6 = m.b[6]
    at = m.mem[b6 - 2] & SHORT_MASK
    word = m.read(m.mem[b6 - 1] & SHORT_MASK)
    if word >> 48 != 0:
        fail(m, f"TTAKE: the size {number(word)} is not an integer")
        return
    m.b[6] = b6 - 2
    n = max(mant_to_int(word), 0)

    def freed(m: Machine, first: int) -> None:
        if n == 0:
            return  # STEX returns through PF
        if first == 0:
            s.no_room("READ", "no room for a vector or matrix (STEX)")
            return
        m.load_words(first, [0] * n)
        m.mem[at] = codeword(
            n,
            first - 1,
            index=1,
            modifiers=("B1",),
            indirect=True,
            codewords=True,
        )
        row(m, 1)

    def row(m: Machine, i: int) -> None:
        if i > n:
            return  # STEX returns through PF
        call_stex(
            s,
            m,
            s.block(at)[0] + i - 1,
            n - i + 1,
            lambda m, f: row_made(m, f, i),
        )

    def row_made(m: Machine, first: int, i: int) -> None:
        if first == 0:
            s.no_room("READ", "no room for a matrix row (STEX)")
            return
        m.load_words(first, [0] * (n - i + 1))
        m.mem[s.block(at)[0] + i - 1] = codeword(
            n - i + 1, first - i, index=i, modifiers=("B2",)
        )
        row(m, i + 1)

    # STEX with a length of 0 frees A (SP68 p.36), and N words make the
    # block of row codewords.
    call_stex(s, m, at, n, freed)


# ------------------------------------------------------------ the B6-list


def _operand(s: GenieSpirel, m: Machine, at: int) -> int:
    """Return the codeword address in the B6-list word AT; null is U*."""
    return m.mem[at] & SHORT_MASK or s.accumulator


def _integers(
    m: Machine, name: str, page: str, ats: Sequence[int]
) -> list[int] | None:
    """Return the integers at the addresses in the B6-list words ATS (0,
    the Z register, reads 0), or None after stopping the run if one is
    floating.
    """
    out = []
    for at in ats:
        word = m.read(m.mem[at] & SHORT_MASK)
        if word >> 48 != 0:
            fail(m, f"{name}: {number(word)} is not an integer ({page})")
            return None
        out.append(mant_to_int(word))
    return out


def _matches(m: Machine, b6: int, count: int) -> bool:
    """Say whether the COUNT words below B6 are a name's, with the ``*``
    bit, then scalars' without it (1967 p.91), as MTAKE's and ATAKE's
    arguments are.
    """
    words = [m.mem[b6 - count + k] for k in range(count)]
    return bool(words[0] & STAR) and not any(w & STAR for w in words[1:])


# ------------------------------------------------------- making blocks


@dataclass
class _Block:
    """A block to make through STEX, and the codeword that labels it."""

    length: int
    modifiers: int = 1 << 1  # B1
    index: int = 1
    indirect: bool = False  # the * bit: addressed through its codewords
    codewords: bool = False  # the a-bit: the block holds codewords
    children: list[_Block] = field(default_factory=list)
    """The blocks labelled by the codewords this block holds, in order."""
    words: list[int] | None = None  # what it holds; zeros if None


def _grid(
    dims: Sequence[int],
    *,
    level: int = 1,
    element: Callable[[], _Block] | None = None,
    elements_are_codewords: bool = False,
) -> _Block:
    """Return an array of DIMS whose levels are modified by B1, B2, ...
    (LIB67 p.125: "indexed by registers B1, ..., BN").  The lowest level
    holds zeros; or null codewords, the elements of an ARRAY, if
    ELEMENTS_ARE_CODEWORDS; or the codewords of the blocks ELEMENT makes,
    ATAKE's n-dimensional arrays (p.26).
    """
    n = dims[0]
    mods = 1 << level
    if len(dims) > 1:
        return _Block(
            n,
            mods,
            indirect=True,
            codewords=True,
            children=[
                _grid(
                    dims[1:],
                    level=level + 1,
                    element=element,
                    elements_are_codewords=elements_are_codewords,
                )
                for _ in range(n)
            ],
        )
    if element is not None:
        return _Block(
            n, mods, codewords=True, children=[element() for _ in range(n)]
        )
    return _Block(n, mods, codewords=elements_are_codewords)


def _walk(s: GenieSpirel, at: int, path: Sequence[int]) -> int:
    """Return the address of the codeword reached from AT by PATH, the
    position in each block in turn.
    """
    for k in path:
        at = s.block(at)[0] + k
    return at


def _make(
    s: GenieSpirel,
    m: Machine,
    name: str,
    at: int,
    top: _Block,
    *,
    then: Callable[[Machine], None],
) -> None:
    """Make TOP, labelled by the codeword at AT, and the blocks below it
    through STEX, which frees what AT labelled first (SP68 p.36); then
    THEN.  STEX may move blocks, so each codeword's address is found
    again from AT.
    """
    order: list[tuple[tuple[int, ...], _Block]] = []

    def visit(path: tuple[int, ...], block: _Block) -> None:
        order.append((path, block))
        for k, child in enumerate(block.children):
            visit((*path, k), child)

    visit((), top)

    def step(m: Machine, k: int) -> None:
        if k == len(order):
            then(m)
            return
        path, block = order[k]
        call_stex(
            s,
            m,
            _walk(s, at, path),
            block.length,
            lambda m, first: made(m, first, k),
        )

    def made(m: Machine, first: int, k: int) -> None:
        path, block = order[k]
        if first == 0:
            s.no_room("READ", "no room for a vector or matrix (STEX)")
            return
        f = first - block.index
        if not 0 <= f <= SHORT_MASK:
            fail(m, f"{name}: the initial index {block.index} is out of range")
            return
        m.load_words(first, block.words or [0] * block.length)
        m.mem[_walk(s, at, path)] = (
            codeword(
                block.length,
                f,
                indirect=block.indirect,
                codewords=block.codewords,
            )
            | index_field(block.index) << 27
            | block.modifiers << 15
        )
        step(m, k + 1)

    step(m, 0)


def _free(
    s: GenieSpirel, m: Machine, at: int, then: Callable[[Machine], None]
) -> None:
    """Free what the codeword at AT labels and clear it (STEX with a
    length of 0, SP68 p.36); then THEN.
    """
    if m.mem[at] == ARRAY_MARK:
        m.mem[at] = 0
    call_stex(s, m, at, 0, lambda m, first: then(m))


# ---------------------------------------------------------------- MINDEX


def _relabel(
    s: GenieSpirel, at: int, index: int | None, b: int | None
) -> int | None:
    """Return the codeword at AT with initial index INDEX and B-mod Bb,
    each kept if None, labelling the same block; None if the block's
    address f = F - i would be out of range.
    """
    cw = s.machine.mem[at]
    first, _ = s.block(at)
    i = initial_index(cw) if index is None else index
    mods = _modifiers(cw) if b is None else 1 << b
    f = first - i
    if not 0 <= f <= SHORT_MASK:
        return None
    return (
        cw & ~(_INDEX | _MODS | SHORT_MASK)
        | index_field(i) << 27
        | mods << 15
        | f
    )


def mindex(s: GenieSpirel, m: Machine) -> None:
    """MINDEX(i,b,V) or MINDEX(ir,br,ic,bc,M): change the initial index
    and B-mod of a vector, or of a matrix's rows (ir, br) and columns
    (ic, bc), "in the STEX domain" (LIB67 p.113).

    b is a register 1 ... 7, or 0 "to not change B-mod".  i is the
    initial index, "for i = zero, use -Z": +0 leaves the index as it is,
    as b = 0 leaves the B-mod (our reading of p.113, which says only
    that), and -0 makes it zero, 7777 in the codeword (SP68 p.7).  When
    all the arguments are +0, V or M "is changed to standard form".  The
    arguments are dropped, and the codewords changed in place: the block
    does not move.

    "If operand does not exist, MINDEX prints error message and performs
    no operation": the line is ``ERROR IN MINDE OPERAND``.  A null
    codeword does not tell the vector form's three arguments from the
    matrix form's five, so the B6-list cannot be put right, and the run
    stops after the line (our choice; LIB67 p.17 passes no count).  An
    index outside -2047 ... 2047 (12 bits, SP68 p.7), a b outside 0
    ... 7, or a floating argument stops the run too.
    """
    page = "LIB67 p.113"
    b6 = m.b[6]
    at = _operand(s, m, b6 - 1)
    cw = m.mem[at]
    if cw in (0, ARRAY_MARK):
        error_line(m, "MINDE", "OPERAND")
        fail(
            m,
            "MINDE: the operand does not exist, so its form, and the "
            f"number of arguments, is unknown ({page})",
        )
        return
    count = 5 if cw & STAR else 3
    ats = [b6 - count + k for k in range(count - 1)]
    values = _integers(m, "MINDE", page, ats)
    if values is None:
        return
    m.b[6] = b6 - count
    raw = [m.read(m.mem[a] & SHORT_MASK) for a in ats]
    settings: list[tuple[int | None, int | None]] = []
    if not any(raw):  # every argument +0: the standard form
        settings = [(1, 1), (1, 2)]
    else:
        for k in range(0, count - 1, 2):
            i_word, b = raw[k], values[k + 1]
            index = (
                None
                if i_word == 0
                else 0
                if i_word == MANT_MASK
                else values[k]
            )
            if index is not None and abs(index) > _LARGEST_INDEX:
                fail(m, f"MINDE: the initial index {index} is out of range")
                return
            if not 0 <= b <= 7:  # B1 ... B7 (p.113)
                fail(m, f"MINDE: {b} is not a B-mod 0 ... 7 ({page})")
                return
            settings.append((index, b or None))
    changes = [(at, *settings[0])]
    if cw & STAR:
        first, n = s.block(at)
        changes += [
            (first + r, *settings[1])
            for r in range(n)
            if m.mem[first + r] != 0
        ]
    new = [(a, _relabel(s, a, index, b)) for a, index, b in changes]
    if any(word is None for _, word in new):
        fail(m, "MINDE: the initial index is out of range for the block")
        return
    for a, word in new:
        m.mem[a] = word or 0
    return_via_pf(m)


# --------------------------------------------------------------- MINSERT


def _spliced(
    items: list[list[int]], start: int, n: int, r: int | None, zero: list[int]
) -> list[list[int]] | None:
    """Return ITEMS, indexed from START, with N copies of ZERO inserted
    to be items r ... r+n-1 (n > 0), -N items deleted from r (n < 0), or
    item r and all following deleted (n = 0) (LIB67 p.114).  A null R is
    after the last.  None if r, or an item to delete, is outside ITEMS.
    """
    at = len(items) if r is None else r - start
    if not 0 <= at <= len(items):
        return None
    if n > 0:
        return [*items[:at], *([list(zero)] * n), *items[at:]]
    if n < 0:
        if at - n > len(items):
            return None
        return items[:at] + items[at - n :]
    return items[:at]


def minsert(s: GenieSpirel, m: Machine) -> None:
    """MINSERT(n,r,V) or MINSERT(n,r,k,M): insert n zeros at element r of
    a vector, or n rows (k = 1) or columns (k = 2) of zeros at row or
    column r of a matrix, "in the STEX domain"; n < 0 deletes -n of
    them, n = 0 "deletes element, row, or column r and all following",
    and a null r (Z) inserts "after the last" (LIB67 p.114).

    r counts from the initial index, as GENIE subscripts do (1967 p.93):
    the elements keep their indices, and the codewords their initial
    indices and B-mods, while the block is made anew through STEX.  The
    zeros are integer words, as STEX's are.  A vector or matrix left
    with no elements is freed and its codeword cleared, as VSPACE does
    with a length below 1 (p.156).

    "Errors: none": what p.114 does not cover stops the run (planner's
    call 13): an operand that does not exist (whose form, and so the
    number of arguments, is unknown), an r or a deletion outside the
    elements, a k other than 1 or 2, a matrix whose rows differ in
    length, initial index or B-mods, or a floating argument.
    """
    page = "LIB67 p.114"
    b6 = m.b[6]
    at = _operand(s, m, b6 - 1)
    cw = m.mem[at]
    if cw in (0, ARRAY_MARK) or is_array(s, at):
        fail(m, f"MINSE: the operand is not a vector or matrix ({page})")
        return
    matrix = bool(cw & STAR)
    count = 4 if matrix else 3
    base = b6 - count
    null_r = m.mem[base + 1] & SHORT_MASK == 0
    values = _integers(m, "MINSE", page, range(base, b6 - 1))
    if values is None:
        return
    m.b[6] = base
    n, r = values[0], None if null_r else values[1]
    first, length = s.block(at)
    top = _Block(
        length,
        _modifiers(cw),
        initial_index(cw),
        indirect=matrix,
        codewords=bool(cw & ARRAY_MARK),
    )
    if not matrix:
        items = _spliced(
            [[m.mem[first + j]] for j in range(length)], top.index, n, r, [0]
        )
        if items is None:
            fail(m, f"MINSE: element {r} is outside the vector ({page})")
            return
        top.length = len(items)
        top.words = [w for (w,) in items]
        _remake(s, m, at, top)
        return
    k = values[2]
    labels = {m.mem[first + j] & ~SHORT_MASK for j in range(length)}
    if len(labels) != 1 or next(iter(labels)) & STAR:
        fail(m, f"MINSE: the matrix's rows differ in form ({page})")
        return
    row_cw = next(iter(labels))
    row = _Block(
        row_cw >> 39 & SHORT_MASK, _modifiers(row_cw), initial_index(row_cw)
    )
    rows = []
    for j in range(length):
        start, size = s.block(first + j)
        rows.append([m.mem[start + c] for c in range(size)])
    if k == 1:
        got = _spliced(rows, top.index, n, r, [0] * row.length)
    elif k == 2:  # columns (p.114)
        spliced = [
            _spliced([[w] for w in x], row.index, n, r, [0]) for x in rows
        ]
        got = (
            None
            if any(x is None for x in spliced)
            else [[w for (w,) in x or []] for x in spliced]
        )
    else:
        fail(m, f"MINSE: k is {k}, not 1 or 2 ({page})")
        return
    if got is None:
        fail(m, f"MINSE: row or column {r} is outside the matrix ({page})")
        return
    top.length = len(got) if got and got[0] else 0
    top.children = [
        _Block(len(x), row.modifiers, row.index, words=x) for x in got
    ]
    _remake(s, m, at, top)


def _remake(s: GenieSpirel, m: Machine, at: int, top: _Block) -> None:
    """Make TOP anew at AT, or free AT if it has no elements."""
    if top.length == 0:
        _free(s, m, at, lambda m: None)
        return
    _make(s, m, "MINSE", at, top, then=lambda m: None)


# ---------------------------------------------------------------- MPATCH


def _cell(s: GenieSpirel, at: int, i: int, j: int | None) -> int | None:
    """Return the address of element I, or I, J, of the vector or matrix
    whose codeword is at AT, counted from its initial indices (1967
    p.93); None if there is none.
    """
    mem = s.machine.mem
    first, n = s.block(at)
    k = i - initial_index(mem[at])
    if not 0 <= k < n:
        return None
    if j is None:
        return first + k
    row = first + k
    if mem[row] == 0:
        return None
    return _cell(s, row, j, None)


def mpatch(s: GenieSpirel, m: Machine) -> None:
    """MPATCH([what],[from],[to]): move part of one vector or matrix "in
    the STEX domain" into another (LIB67 p.119).

    [from] is i,FV or i,j,FM and [to] k,TV or k,l,TM, each "starting at
    element" i, or i,j, and so on; [what] is p.119's chart: m elements,
    vector to vector; 1,m (a row) or n,1 (a column) between a vector
    and a matrix; n,m, n rows by m columns, matrix to matrix.  The
    words are copied as they are, the source left as it was (our
    reading of "moves"); indices count from each block's initial index,
    as GENIE subscripts do (1967 p.93).  The arguments are dropped.

    "Errors: none": what the chart does not cover stops the run
    (planner's call 13): an operand that does not exist (whose form,
    and so the number of arguments, is unknown), a part that is not
    wholly inside both, a count below 1, a [what] with neither count 1
    between a vector and a matrix, or a floating argument.
    """
    page = "LIB67 p.119"
    mem = m.mem
    b6 = m.b[6]
    to = _operand(s, m, b6 - 1)
    to_matrix = bool(mem[to] & STAR)
    at_from = b6 - (4 if to_matrix else 3)
    source = _operand(s, m, at_from)
    if 0 in (mem[to], mem[source]) or is_array(s, to) or is_array(s, source):
        fail(m, f"MPATC: an operand is not a vector or matrix ({page})")
        return
    from_matrix = bool(mem[source] & STAR)
    what = 1 if not (to_matrix or from_matrix) else 2
    ats = range(at_from - (2 if from_matrix else 1) - what, b6 - 1)
    values = _integers(m, "MPATC", page, [a for a in ats if a != at_from])
    if values is None:
        return
    m.b[6] = ats[0]
    size, values = values[:what], values[what:]
    begin, values = values[: 1 + from_matrix], values[1 + from_matrix :]
    rows, cols = (1, size[0]) if what == 1 else (size[0], size[1])
    if min(rows, cols) < 1 or (
        to_matrix != from_matrix and 1 not in (rows, cols)
    ):
        fail(m, f"MPATC: [what] is not in p.119's chart ({page})")
        return

    def cells(at: int, start: list[int], *, matrix: bool) -> list[int | None]:
        if matrix:
            return [
                _cell(s, at, start[0] + a, start[1] + b)
                for a in range(rows)
                for b in range(cols)
            ]
        return [_cell(s, at, start[0] + a, None) for a in range(rows * cols)]

    src = cells(source, begin, matrix=from_matrix)
    dst = cells(to, values, matrix=to_matrix)
    if None in src or None in dst:
        fail(m, f"MPATC: the part is not inside both operands ({page})")
        return
    words = [mem[a] for a in src if a is not None]
    for a, w in zip(dst, words, strict=True):
        if a is not None:
            mem[a] = w
    return_via_pf(m)


# ---------------------------------------------------------- MTAKE, ATAKE


def _take(
    s: GenieSpirel,
    m: Machine,
    name: str,
    page: str,
    most: int,
    *,
    width: int = 1,
) -> tuple[list[int], list[int]] | None:
    """Read MTAKE's or ATAKE's N: return A's codeword addresses, WIDTH of
    them (two for CMTAKE's and CATAKE's complex A, LIB67 p.17), and the
    B6-list addresses of the D's (and ATAKE's Z), and drop them all;
    None after stopping the run.

    N is the last; N words before it are the D's (and ATAKE's Z), and A
    is before them.  An N the B6-list does not bear out, which only a
    computed N can give (analysis checks a constant one), prints the
    DIMENSIONS line and stops the run, as the arguments cannot be found.
    """
    b6 = m.b[6]
    got = _integers(m, name, page, [b6 - 1])
    if got is None:
        return None
    n = got[0]
    if (
        not 1 <= n <= most
        or not _matches(m, b6 - 1, n + 1)
        or not all(m.mem[b6 - 2 - n - k] & STAR for k in range(width))
    ):
        error_line(m, name, "DIMENSIONS")
        fail(m, f"{name}: N is {n}, not the number of its dimensions ({page})")
        return None
    first = b6 - 1 - n - width
    m.b[6] = first
    a = [_operand(s, m, first + k) for k in range(width)]
    return a, list(range(b6 - 1 - n, b6 - 1))


def _make_each(
    s: GenieSpirel,
    m: Machine,
    name: str,
    ats: Sequence[int],
    top: Callable[[], _Block],
) -> None:
    """Make TOP's array at each codeword address of ATS in turn: one for
    MTAKE and ATAKE, the real half's and ditto's for CMTAKE and CATAKE.
    """
    if not ats:
        return
    _make(
        s,
        m,
        name,
        ats[0],
        top(),
        then=lambda m: _make_each(s, m, name, ats[1:], top),
    )


def _no_result_each(
    s: GenieSpirel, m: Machine, name: str, ats: Sequence[int]
) -> None:
    """Print the DIMENSIONS line, and free each of ATS, so that there is
    "no result" (LIB67 p.125).
    """
    error_line(m, name, "DIMENSIONS")

    def free(m: Machine, k: int) -> None:
        if k < len(ats):
            _free(s, m, ats[k], lambda m: free(m, k + 1))

    free(m, 0)


def mtake(s: GenieSpirel, m: Machine) -> None:
    """MTAKE(A,D1,...,DN,N): make A an N-dimensional array of zeros,
    "indexed by registers B1, ..., BN" (LIB67 p.125).

    "Space addressed formerly as A is freed; then an array of size D1 x
    ... x DN is created."  N = 1 is a standard vector and N = 2 a
    standard matrix; above them each level's codewords have the ``*``
    bit and the a-bit, as a matrix's primary codeword does, and the
    lowest level holds the data.  An ARRAY's codeword comes marked
    (`codegen67.Generator1967.call`), and its lowest level holds null
    codewords, its elements, as MSPACE's does (planner's calls 47 and
    94).  "If any Di < 1, N < 1, or N > 5, MTAKE gives no result and
    prints an error message": the DIMENSIONS line, and A freed and
    clear (our reading of "no result", as INV's); an N the arguments do
    not bear out stops the run after the line (`_take`).  A floating D
    stops the run.  "SPIREL monitoring" and the "fast" space of SL14 are
    not modelled (`matrices`).
    """
    _mtake(s, m, "MTAKE", "LIB67 p.125", 1)


def cmtake(s: GenieSpirel, m: Machine) -> None:
    """CMTAKE(A,D1,...,DN,N): MTAKE on both halves of the complex A, its
    real half, then ditto's (LIB67 p.58: "creates an n-dimensional
    complex array of zeroes"; "Support: program MTAKE").  A is two words
    on the B6-list (LIB67 p.17); a complex ARRAY's two codewords come
    marked (`complexns67`).
    """
    _mtake(s, m, "CMTAK", "LIB67 p.58", 2)


def _mtake(
    s: GenieSpirel, m: Machine, name: str, page: str, width: int
) -> None:
    """MTAKE or CMTAKE, NAME, A being WIDTH words (`mtake`)."""
    got = _take(s, m, name, page, 5, width=width)
    if got is None:
        return
    at, ats = got
    dims = _integers(m, name, page, ats)
    if dims is None:
        return
    array = is_array(s, at[0])
    for a in at:
        if m.mem[a] == ARRAY_MARK:
            m.mem[a] = 0
    if min(dims) < 1:
        _no_result_each(s, m, name, at)
        return
    _make_each(
        s, m, name, at, lambda: _grid(dims, elements_are_codewords=array)
    )


def atake(s: GenieSpirel, m: Machine) -> None:
    """ATAKE(A,D1,...,Dm,Z,D1,...,Dn,N): make the ARRAY A, D1 x ... x Dm
    "indexed by registers B1 ... Bm", whose elements are D1 x ... x Dn
    arrays of zeros "indexed by registers B1 ... Bn", with their primary
    codewords at its lowest level (LIB67 p.26).  N = m + n + 1 <= 6.

    The ARRAY's levels are as MTAKE's (`mtake`): the lowest has the
    a-bit and no ``*`` bit, for its words are the elements' own
    codewords (planner's calls 47 and 94).  "If N > 6, or if any Di < 1,
    or if the Z parameter is missing or improperly located, an error
    message is printed": the DIMENSIONS line, and A freed and clear, as
    MTAKE's "no result"; an N the arguments do not bear out, or a Z out
    of place, which only a computed N can give, stops the run after the
    line (`_take`).
    """
    _atake(s, m, "ATAKE", "LIB67 p.26", 1)


def catake(s: GenieSpirel, m: Machine) -> None:
    """CATAKE(A,D1,...,Dm,Z,D1,...,Dn,N): ATAKE on both halves of the
    complex ARRAY A, its real half, then ditto's: "an m dimensional
    complex array; the lowest level of which contains codewords
    addressing n-dimensional arrays of zeroes" (LIB67 p.34; "Support:
    ATAKE, MTAKE").  A is two words on the B6-list (LIB67 p.17).  "If n
    > 6" is read as N > 6, ATAKE's limit.
    """
    _atake(s, m, "CATAK", "LIB67 p.34", 2)


def _atake(
    s: GenieSpirel, m: Machine, name: str, page: str, width: int
) -> None:
    """ATAKE or CATAKE, NAME, A being WIDTH words (`atake`)."""
    got = _take(s, m, name, page, 6, width=width)
    if got is None:
        return
    at, ats = got
    zs = [k for k, a in enumerate(ats) if m.mem[a] & SHORT_MASK == 0]
    if len(zs) != 1 or zs[0] in (0, len(ats) - 1):
        error_line(m, name, "DIMENSIONS")
        fail(m, f"{name}: Z is missing or out of place ({page})")
        return
    dims = _integers(m, name, page, [a for a in ats if a != ats[zs[0]]])
    if dims is None:
        return
    outer, inner = dims[: zs[0]], dims[zs[0] :]
    for a in at:
        if m.mem[a] == ARRAY_MARK:
            m.mem[a] = 0
    if min(dims) < 1:
        _no_result_each(s, m, name, at)
        return
    _make_each(
        s, m, name, at, lambda: _grid(outer, element=lambda: _grid(inner))
    )

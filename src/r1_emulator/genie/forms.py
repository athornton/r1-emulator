"""Python stand-ins for the 1967 library's routines of non-standard forms.

TTAKE (LIB67 p.154) makes an upper triangular matrix, whose rows do not
start at index 1; and `standard` is the test by which the other
stand-ins, PRINT and PUNCH refuse such a form (planner's call 93).  The
routines are registered by name in `runtime67.STAND_INS_67`.  None of
this is the original code.

A vector's or a matrix's codeword gives its block's initial index i in
bits 16-27, and F = f + i is the block's first word (SP68 p.7-8;
`Spirel1968.block`).  The standard forms have i = 1 in the codeword and
in a matrix's row codewords (1967 p.94).  GENIE subscripting goes
through the codewords, so it reaches the elements of any form (1967
p.93).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..spirel import codeword
from ..word import SHORT_MASK, mant_to_int
from .library import ARRAY_MARK
from .reconstruction import used
from .runtime import STAR, call_stex, fail, number

if TYPE_CHECKING:
    from ..cpu import Machine
    from ..spirel import GenieSpirel

__all__ = ["initial_index", "standard", "ttake"]


def initial_index(cw: int) -> int:
    """Return a codeword's initial index i (bits 16-27, 12-bit ones'
    complement, SP68 p.7).
    """
    index = cw >> 27 & 0o7777
    return index if index < 0o4000 else index - 0o7777


def standard(s: GenieSpirel, m: Machine, name: str, at: int) -> bool:
    """Say whether the codeword at AT labels a vector or matrix in a
    standard form, or nothing; if not, stop the run naming NAME.

    RECONSTRUCTION standard-forms-only: what the library does with a
    vector or matrix that is not in a standard form. Evidence: 1967 p.94
    gives the standard forms, initial index 1; LIB67's pages take a
    "standard vector" or "standard matrix", and only DIAG (p.81) says it
    takes another, TTAKE's upper triangular one (p.154); MINDEX and
    TTAKE make such forms, and GENIE subscripting copes (1967 p.93); no
    page says what any other routine, PRINT or PUNCH does with one.
    Ours: they accept only the standard forms (the initial index 1 in
    the codeword and in a matrix's row codewords), and otherwise stop
    the run with ``GENIE: NAME: not a standard vector or matrix``
    (planner's call 93).  A matrix whose rows differ in length is
    refused as before (`matrices._value`).
    """
    mem = m.mem
    cw = mem[at]
    if cw in (0, ARRAY_MARK):
        return True
    ok = initial_index(cw) == 1
    if ok and cw & STAR:
        first, n = s.block(at)
        ok = all(
            mem[first + i] == 0 or initial_index(mem[first + i]) == 1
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
            fail(m, "no room for a vector or matrix (STEX)")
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
            fail(m, "no room for a matrix row (STEX)")
            return
        m.load_words(first, [0] * (n - i + 1))
        m.mem[s.block(at)[0] + i - 1] = codeword(
            n - i + 1, first - i, index=i, modifiers=("B2",)
        )
        row(m, i + 1)

    # STEX with a length of 0 frees A (SP68 p.36), and N words make the
    # block of row codewords.
    call_stex(s, m, at, n, freed)

"""PUNCH and READ of a function's program block (1967 GENIE).

1967 p.38 lets an input-output list name "a function", and p.40 has
PUNCH provide "as many control words as are necessary to recreate the
form of the variable", the content "in hexad with checksum format", and
READ "read any tape produced by PUNCH".  A FUNCTION's name refers to its
program block, so PUNCH and READ of one punch and read the block
(planner's call 78; user's ruling 2026-12-20).  ←INOU (`runtime67`)
calls `punch_program` and `read_program` for the operations 17 and 20
octal, our extension in call 30's manner.

A function's parameter word addresses a word whose address field is the
function's codeword address: an external's reference word, a function
parameter's word (planner's call 46), an RSEQ's ``←IOn`` copy of one, or
a constant holding a fixed codeword's address (`text67`).

RECONSTRUCTION function-punch: the tape PUNCH makes of a function's
program block, and what READ does with it. Evidence: 1967 p.38 and p.40
(above); SP68 p.7-8 give a program's codeword, with the cross-reference
words before word 1 when the initial index is below 1; SP68 p.20-21 give
the read control words, whose ``nnnnn 01yz rrrr fffff`` creates a block
of N words with initial index 1 and has no field for cross-reference
words; SP68 p.34 has CHINDX link a block's reference words by name. Ours:
the control word ``nnnnn 0140 kkkk 00000`` (n the block's length, k its
reference words before word 1), a CR and the program's Symbol Table name
as 5 hexads, then the block's words in the tagged hexad form of
reconstruction punch-tape-form, the reference words unlinked into the
form the compiler writes them in (planner's call 43): the Symbol Table
name of the Value Table entry each addresses, and its ``*`` bit.  READ
takes only that form, for the name the tape holds; it frees the old
block through STEX (one loaded before STEX's domain began is abandoned,
as TAKE's storage cannot be given back), makes the new one, sets the
name's codeword and links the reference words as the loader does, so
programs that call the name reach the new block through their own
reference words.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..asm import name_word
from ..spirel import SYMBOL_TABLE, TABLE_LENGTH, VALUE_TABLE, program_codeword
from ..word import SHORT_MASK
from .reconstruction import used
from .runtime import (
    NAME_BITS,
    PROGRAM_FORM,
    STAR,
    Operand,
    fail,
    punch_words,
    read_words,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from ..cpu import Machine
    from ..spirel import Spirel1968

__all__ = ["program_control", "punch_program", "read_program", "unlink"]

_FIRSTEX = 0o101  # the first word of STEX's domain (SP68 p.76)
_NO_REFERENCES = 1  # the initial index of a program with none (SP68 p.8)


def program_control(length: int, refs: int) -> int:
    """Return the control word PUNCH writes for a program block of LENGTH
    words, REFS of them reference words before word 1
    (reconstruction function-punch).
    """
    return length << 39 | PROGRAM_FORM << 27 | refs << 15


def _st_name(s: Spirel1968, vt: int) -> int | None:
    """Return the Symbol Table name of the Value Table entry VT, or None
    if VT is not an entry.
    """
    mem = s.machine.mem
    index = vt - s.block(VALUE_TABLE)[0]
    if 0 <= index < mem[TABLE_LENGTH]:
        return mem[s.block(SYMBOL_TABLE)[0] + index]
    return None


def unlink(s: Spirel1968, word: int) -> int:
    """Give a linked reference word WORD back its name form (planner's
    call 43): the Symbol Table name of the Value Table entry its address
    field names, and its ``*`` bit.  A word whose address is no entry is
    given back as it is.
    """
    name = _st_name(s, word & SHORT_MASK)
    if name is None:
        return word
    return name & NAME_BITS | word & STAR


def _codeword_address(s: Spirel1968, operand: Operand) -> int:
    """Return the address of the function's codeword: the address field
    of the word the parameter word addresses (`decode_parameter` gives a
    reference word's or a parameter's already).
    """
    if operand.kind == "array":
        return operand.address
    return s.machine.mem[operand.address] & SHORT_MASK


def _name_bits(s: Spirel1968, vt: int, operand: Operand) -> int:
    """Return the program's name: its Symbol Table name, or the list's
    name for a codeword that has no entry (``LET #F=+n``).
    """
    name = _st_name(s, vt)
    return name_word(operand.name) if name is None else name & NAME_BITS


def _references(codeword: int) -> int:
    """Return the reference words before word 1 of a program's codeword
    (`spirel.program_codeword`; SP68 p.7-8).
    """
    index = codeword >> 27 & 0o7777
    return 0 if index == _NO_REFERENCES else 0o7777 - index + 1


def punch_program(s: Spirel1968, m: Machine, operand: Operand) -> None:
    """PUNCH a function's program block (reconstruction function-punch).

    A function with no block loaded, or whose codeword is not a
    program's (it has B-mods), stops the run.
    """
    used(s, "function-punch")
    vt = _codeword_address(s, operand)
    codeword = m.mem[vt]
    if codeword == 0:
        fail(m, f"PUNCH {operand.name}: no program is loaded")
        return
    if codeword >> 15 & 0o377:
        fail(m, f"PUNCH {operand.name}: not a program block")
        return
    first, length = s.block(vt)
    refs = _references(codeword)
    words = [(m.mem[first + k], m.tags[first + k]) for k in range(length)]
    words[:refs] = [(unlink(s, w), tag) for w, tag in words[:refs]]
    punch_words(
        m, program_control(length, refs), _name_bits(s, vt, operand), words
    )


def read_program(
    s: Spirel1968,
    m: Machine,
    operand: Operand,
    resume: Callable[[], None],
) -> None:
    """READ a function's program block as `punch_program` punches it,
    made anew through STEX; then RESUME (reconstruction function-punch).
    An error stops the run, and RESUME is not called.
    """
    used(s, "function-punch")
    vt = _codeword_address(s, operand)
    got = read_words(m, operand.name, _name_bits(s, vt, operand), program=True)
    if isinstance(got, str):
        fail(m, got)
        return
    control, words = got
    refs = control >> 15 & 0o7777
    old = m.mem[vt]
    if old:
        first, length = s.block(vt)
        if first < m.mem[_FIRSTEX]:
            m.mem[vt] = 0  # loaded by TAKE, before STEX: abandoned
        else:
            # STEX frees a block by its codeword: give it the form of
            # one with no reference words, whose header is at F-1.
            m.mem[vt] = program_codeword(length, first)

    def made(m: Machine, first: int) -> None:
        if first == 0:
            s.no_room(
                "READ", f"READ {operand.name}: no room for the program (STEX)"
            )
            return
        m.load_words(first, [w for w, _ in words], [t for _, t in words])
        m.mem[vt] = program_codeword(len(words), first + refs, refs)
        try:
            s.link_block(first, refs)
        except ValueError as exc:  # a full ST, or a ditto with no name
            fail(m, f"READ {operand.name}: {exc}")
            return
        resume()

    s.call_stex(vt, len(words), made)

"""A small stand-in for the SPIREL system, enough to run library programs.

The SPIREL library programs (CHM 102726230 and 102726235) are subroutines
for the SPIREL operating system ("The SPIREL System", April 1964, CHM
102726214).  This module sets up the parts of SPIREL that they rely on:

* memory layout (SPIREL III.1): primary codewords at 200-277, blocks from
  300, the B6 push-down list ("B6-list") from 17600;
* codewords (SPIREL II), through which programs are called (``TSR *P``)
  and vectors addressed (``SB1 p``, ``CLA *V``);
* the system programs *135 TAKE, *136 SAVE and *137 UNSAVE, written here
  in Python from their descriptions (SPIREL VII, pages 5-6), and the one
  form of *126 XCWD that creates a vector (SPIREL IV.4), since their
  code does not survive in the scans;
* other library programs that are not transcribed, as Python stand-ins
  (``native``), so that a program that calls, say, the square root can
  still be run.  A stand-in is not the original code; tests say which
  programs ran as stand-ins.

Library programs are relocatable (CC-relative), and their listings number
words from 1; `load` places word 1 at the first word of the block.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from . import isa, octfile
from .cpu import Halt, Machine
from .word import (
    SHORT_MASK,
    float_value,
    float_word,
    short_to_word,
    word_to_short,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

__all__ = [
    "B6_LIST",
    "FIRST_BLOCK",
    "STORAGE_POINTER",
    "Spirel",
    "codeword",
]

STORAGE_POINTER = 0o100
"""TAKE keeps the address of the first inactive word here (SPIREL VII-5)."""

FIRST_BLOCK = 0o300
"""First address for blocks labelled by codewords (SPIREL III.1)."""

B6_LIST = 0o17600
"""Initial setting of B6, the push-down list pointer (SPIREL III.2)."""

_B_MODS = {"CC": 1, "B1": 2, "B2": 4, "B3": 0o10, "B4": 0o20, "B5": 0o40}

# SAVE/UNSAVE register selection: (R) bits 46-54 are T4 T5 T6 B1 B2 B3 B4
# B5 PF, so PF is the lowest bit (SPIREL VII-6).
_SAVE_ORDER = [  # right to left, the order SAVE stores them
    ("b", 7),
    ("b", 5),
    ("b", 4),
    ("b", 3),
    ("b", 2),
    ("b", 1),
    ("a", 6),
    ("a", 5),
    ("a", 4),
]


def codeword(
    length: int,
    address: int,
    *,
    index: int = 0,
    modifiers: tuple[str, ...] = (),
    indirect: bool = False,
) -> int:
    """Build a codeword (SPIREL II).

    Parameters
    ----------
    length
        Length of the block, n (bits 1-15).
    address
        The indirect-addressing address f = F - i, where F is the first
        word of the block (bits 40-54).
    index
        Initial index i (bits 16-27); 0 for a program, 1 for a vector.
    modifiers
        B-modifiers applied when addressing through the codeword, e.g.
        ``("B1",)`` for a vector.
    indirect
        The ``*`` bit (bit 31), set when the block holds codewords.

    Returns
    -------
    int
        The 54-bit codeword.
    """
    bm = sum(_B_MODS[name] for name in modifiers)
    return (
        (length & SHORT_MASK) << 39
        | (index & 0o7777) << 27
        | int(indirect) << 23
        | bm << 15
        | (address & SHORT_MASK)
    )


class Spirel:
    """A machine set up with the SPIREL conventions library programs use.

    Parameters
    ----------
    machine
        Machine to set up; a new one if `None`.
    """

    def __init__(self, machine: Machine | None = None) -> None:
        self.machine = machine if machine is not None else Machine()
        m = self.machine
        m.b[6] = B6_LIST
        m.mem[STORAGE_POINTER] = FIRST_BLOCK
        self.stand_ins: set[int] = set()
        """Program numbers provided as Python stand-ins."""
        self.native(0o126, self._xcwd)
        self.native(0o135, _take)
        self.native(0o136, _save)
        self.native(0o137, _unsave)

    # ------------------------------------------------------------ storage

    def take(self, length: int) -> int:
        """Allocate ``length`` words as TAKE does; return the first address."""
        m = self.machine
        first = m.mem[STORAGE_POINTER] & SHORT_MASK
        if first + length > B6_LIST:
            msg = f"no room for a block of {length} words"
            raise MemoryError(msg)
        m.mem[STORAGE_POINTER] = first + length
        return first

    def load_words(self, number: int, words: list[int]) -> int:
        """Store a program block and make its codeword at ``number``.

        Returns
        -------
        int
            The address of the first word of the block.
        """
        first = self.take(len(words))
        self.machine.load_words(first, words)
        self.machine.mem[number] = codeword(len(words), first)
        return first

    def load(self, number: int, path: str | Path) -> int:
        """Load a transcribed library program (relative addresses from 1).

        Returns
        -------
        int
            The address of word 1.
        """
        listing = octfile.load(path)
        length = max(listing)
        words = [listing.get(k, 0) for k in range(1, length + 1)]
        return self.load_words(number, words)

    def native(self, number: int, routine: Callable[[Machine], None]) -> int:
        """Provide program ``number`` as a Python stand-in.

        Returns
        -------
        int
            The address the stand-in answers at.
        """
        first = self.load_words(number, [0])
        self.machine.native[first] = routine
        self.stand_ins.add(number)
        return first

    def use_math_stand_ins(self) -> None:
        """Provide *202 SQRT, *204 LN and *230 SIN, COS as Python stand-ins.

        Their code is not in the scans.  Registers follow the function
        table (CHM 102726230 page 9) and the way the Bessel programs
        *240-*243 use them: the argument is in T6 and the result in T6;
        SQRT also leaves x in T7, and SIN, COS returns sin x in T6 and
        cos x in T7.  Results are rounded to the nearest R1 float, so they
        are better than the originals' stated accuracy.
        """
        self.native(0o202, _sqrt)
        self.native(0o204, _ln)
        self.native(0o230, _sin_cos)

    def vector(self, number: int, values: list[int]) -> int:
        """Store a standard vector (index 1, B1 modifier) under ``number``.

        Returns
        -------
        int
            The address of element 1.
        """
        first = self.take(len(values))
        self.machine.load_words(first, values)
        self.machine.mem[number] = codeword(
            len(values), first - 1, index=1, modifiers=("B1",)
        )
        return first

    def block(self, number: int) -> tuple[int, int]:
        """Return (first address, length) of the block labelled at ``number``.

        Returns
        -------
        tuple of int
            First address F and length n.
        """
        cw = self.machine.mem[number]
        length = cw >> 39 & SHORT_MASK
        index = cw >> 27 & 0o7777
        return (cw + index) & SHORT_MASK, length

    def _xcwd(self, m: Machine) -> None:
        """*126 XCWD, only the control word that creates a vector.

        SPIREL IV.4 (Read): ``nnnnn 02yz 0000 fffff`` with y = 2 creates a
        standard vector (index 1, B1-modified) of n words labelled by the
        codeword at f, filled with SPIREL-generated zeros stored with tag
        z.  The control word is in T7 (SPIREL IV.1); return to PF.  MERGE
        (*227) and HISTO (*225) use it.  Anything else raises.
        """
        cw = m.a[7]
        n = cw >> 39 & SHORT_MASK
        wxyz = cw >> 27 & 0o7777
        rest = cw >> 15 & 0o7777
        f = cw & SHORT_MASK
        if wxyz >> 3 != 0o22 or rest:
            msg = f"XCWD stand-in cannot do control word {cw:018o}"
            raise NotImplementedError(msg)
        first = self.take(n)
        m.load_words(first, [0] * n, [wxyz & 7] * n)
        m.mem[f] = codeword(n, first - 1, index=1, modifiers=("B1",))
        _return_via_pf(m)

    # ------------------------------------------------------------ calling

    def call(self, number: int, steps: int = 100_000) -> Halt:
        """Run ``TSR *number`` and stop when the program returns.

        Registers and memory are set up by the caller beforehand.

        Returns
        -------
        Halt
            `Halt.HTR` when the program returned normally.
        """
        m = self.machine
        start = self.take(2)
        tsr = isa.encode(setu=0, op=0o40000, aux=0, im=0, ia=1, bm=0, m=number)
        htr = isa.encode(setu=0, op=0, aux=0, im=0, ia=0, bm=0, m=start + 1)
        m.load_words(start, [tsr, htr])
        m.start(start)
        halt = m.run(steps)
        if halt is Halt.HTR and m.cc != start + 2:
            m.halt_detail = f"HTR at {m.cc - 1:05o}, not on return"
            return Halt.HANG
        return halt


# ------------------------------------------------------------ system programs


def _return_via_pf(m: Machine) -> None:
    m.b[0] = m.b[7]


def _return_via_p2(m: Machine) -> None:
    m.b[0] = m.special[4]  # P2: CC before the TRA *136 / *137


def _push(m: Machine, value: int) -> None:
    m.write(m.b[6], value)
    m.b[6] = (m.b[6] + 1) & SHORT_MASK


def _pop(m: Machine) -> int:
    m.b[6] = (m.b[6] - 1) & SHORT_MASK
    return m.read(m.b[6])


def _take(m: Machine) -> None:
    """*135 TAKE: (B2) words -> (B1) = first address, 0 if no room."""
    first = m.mem[STORAGE_POINTER] & SHORT_MASK
    if first + m.b[2] > B6_LIST:
        m.b[1] = 0
    else:
        m.b[1] = first
        m.mem[STORAGE_POINTER] = first + m.b[2]
    _return_via_pf(m)


def _save(m: Machine) -> None:
    """*136 SAVE: push the registers selected by (R) bits 46-54, then (R)."""
    select = m.r & 0o777
    for k, (series, reg) in enumerate(_SAVE_ORDER):
        if select >> k & 1:
            if series == "a":
                _push(m, m.a[reg])
            else:
                _push(m, short_to_word(m.b[reg]))
    _push(m, m.r)
    _return_via_p2(m)


def _unsave(m: Machine) -> None:
    """*137 UNSAVE: restore the registers the matching SAVE stored."""
    select = _pop(m) & 0o777
    for k in reversed(range(len(_SAVE_ORDER))):
        if select >> k & 1:
            series, reg = _SAVE_ORDER[k]
            value = _pop(m)
            if series == "a":
                m.a[reg] = value
            else:
                m.b[reg] = word_to_short(value)
    _return_via_p2(m)


# ------------------------------------------------------------ math stand-ins


def _sqrt(m: Machine) -> None:
    """*202 x^(1/2): x in T6 -> sqrt x in T6, and x -> T7."""
    m.a[7] = m.a[6]
    m.a[6] = float_word(math.sqrt(float_value(m.a[6])))
    _return_via_pf(m)


def _ln(m: Machine) -> None:
    """*204 ln x: x in T6 -> ln x in T6."""
    m.a[6] = float_word(math.log(float_value(m.a[6])))
    _return_via_pf(m)


def _sin_cos(m: Machine) -> None:
    """*230 SIN, COS: x in T6 -> sin x in T6, cos x in T7."""
    x = float_value(m.a[6])
    m.a[6] = float_word(math.sin(x))
    m.a[7] = float_word(math.cos(x))
    _return_via_pf(m)

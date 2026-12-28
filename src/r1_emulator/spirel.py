"""A small stand-in for the SPIREL system, enough to run library programs.

The SPIREL library programs (CHM 102726230 and 102726235) are subroutines
for the SPIREL operating system ("The SPIREL System", April 1964, CHM
102726214).  This module sets up the parts of SPIREL that they rely on:

* memory layout (SPIREL III.1): primary codewords at 200-277, blocks from
  300, the B6 push-down list ("B6-list") from 17600;
* codewords (SPIREL II), through which programs are called (``TSR *P``)
  and vectors addressed (``SB1 p``, ``CLA *V``);
* the system programs *135 TAKE, *136 SAVE and *137 UNSAVE, written here
  in Python from their descriptions (SPIREL VII, pages 5-6), and the
  forms of *126 XCWD that create a vector (SPIREL IV.4) or a matrix
  (SP68 p.21), since their code does not survive in the scans;
* other library programs that are not transcribed, as Python stand-ins
  (``native``), so that a program that calls, say, the square root can
  still be run.  A stand-in is not the original code; tests say which
  programs ran as stand-ins.

Library programs are relocatable (CC-relative), and their listings number
words from 1; `load` places word 1 at the first word of the block.
"""

from __future__ import annotations

import importlib.resources
import math
import weakref
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, override

from . import isa, octfile
from .asm import assemble, name_word, printer_char
from .cpu import Halt, Machine
from .devices import (
    FLEX_CR,
    FLEX_FEED,
    FLEX_LOWER_CASE,
    FLEX_UPPER_CASE,
    matrix_chars,
    octal_word_frames,
)
from .era import Era
from .sample import COMMANDS, ENDS, TEXT_WORDS, SampleLine, text_words
from .scope import Scope, character
from .word import (
    SHORT_MASK,
    WORD_MASK,
    float_value,
    float_word,
    short_to_word,
    word_to_short,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

__all__ = [
    "ACCUMULATOR_1968",
    "ACTIVATE_STEX",
    "B6_LIST",
    "CHECK",
    "DITTO",
    "DITTO_BITS",
    "EXECUTE_BY_NAME",
    "FIRST_BLOCK",
    "GENIE_ACCUMULATOR",
    "GENIE_FREE",
    "LASTEX_1968",
    "LISTB6",
    "LISTB6_LENGTH",
    "READER_1968",
    "SAVE_FRAME_1968",
    "SPIREL_ENTRY",
    "SPIREL_STOP",
    "STEX_PROGRAM",
    "STOP_1968",
    "STORAGE_POINTER",
    "ST_SIZE",
    "ST_SIZE_1968",
    "SYMBOL_TABLE",
    "TABLE_LENGTH",
    "TEXT",
    "VALUE_TABLE",
    "GenieSpirel",
    "GenieSpirel1964",
    "Spirel",
    "Spirel1968",
    "codeword",
    "genie_spirel",
    "name_word",
    "program_codeword",
    "run_tape",
]

STORAGE_POINTER = 0o100
"""TAKE keeps the address of the first inactive word here (SPIREL VII-5)."""

FIRST_BLOCK = 0o300
"""First address for blocks labelled by codewords (SPIREL III.1)."""

B6_LIST = 0o17600
"""Initial setting of B6, the push-down list pointer (SPIREL III.2)."""

PRINT_MATRIX = 0o116
"""Codeword of the print matrix PM (SP68 p.80, SP64 p.44)."""

PRINT_MATRIX_LENGTH = 0o200
"""The print matrix is 200 (octal) words, two per printer code."""

GENIE_ACCUMULATOR = 0o240  # U*, 1964 p.23, p.82
GENIE_FREE = range(0o241, 0o300)  # free to the coder, 1964 p.55
SYMBOL_TABLE, VALUE_TABLE, TABLE_LENGTH = (
    0o113,
    0o122,
    0o117,
)  # 1964 p.9, p.52
ST_SIZE = 64  # external names, 1964 p.38
STEX_PROGRAM = 0o154  # becomes *135 when activated, SP64 p.40
SPIREL_ENTRY, SPIREL_STOP = 0o20, 0o21  # 1964 p.57
ACTIVATE_STEX = 0o00000_3120_0000_00135  # control word, 1964 p.57, SP64 p.23
EXECUTE_BY_NAME = 0o00000_3100_0000_00000

# The 1968 layout (Spirel1968).
ACCUMULATOR_1968 = 0o10  # U*, SP68 p.11; 1967 p.87, p.94
LISTB6, LISTB6_LENGTH = 0o112, 0o200  # B6-list block, SP68 p.13, p.80
ST_SIZE_1968 = 0o400  # ST and VT, SP68 p.13
LASTEX_1968 = 0o57400  # end of STEX's domain on 24K, SP68 p.102
CHECK = 0o20  # SP68 p.14
TEXT = 0o174  # SP68 p.81: SAMPLE's line
READER_1968, STOP_1968 = 0o21, 0o22  # planner's call 25
SAVE_FRAME_1968 = 0o12  # SP68 p.89-90

_CASE_SHIFTS = (FLEX_LOWER_CASE, FLEX_UPPER_CASE)  # BMO Table 1
# The STEX transcription is shipped as package data, so that an installed
# package can run GENIE programs; tests check that it is a byte-for-byte
# copy of programs/spirel-154-stex.ap1, the transcription's home.
_STEX_SOURCE = "spirel-154-stex.ap1"
_NAME_BITS = ((1 << 30) - 1) << 24  # bits 1-30 of a name word
_LINE_WORDS = 12  # words per line of hexad print: 108 characters
_BLANK_HEXAD = 0o25  # the printer's blank (asm._BCD_BLANK, INFERRED there)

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
    codewords: bool = False,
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
    codewords
        The a-bit (bit 28), set when the block holds codewords: the
        primary codeword of a standard matrix has both (bits 28-39 are
        4402, SPIREL manual, "Codewords" p.3).  STEX tests it (MASK1) to
        free a block level by level and, when it reorganizes, to update
        the back-references of the blocks a moved block's codewords label.

    Returns
    -------
    int
        The 54-bit codeword.
    """
    bm = sum(_B_MODS[name] for name in modifiers)
    return (
        (length & SHORT_MASK) << 39
        | (index & 0o7777) << 27
        | int(codewords) << 26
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
        self.reconstructions_used: set[str] = set()
        """Reconstruction ids the run used (docs/genie/reconstructions.md)."""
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
        self.machine.mem[number] = self._block_codeword(len(words), first)
        return first

    def _block_codeword(self, length: int, first: int) -> int:
        """Return the codeword of a program block at FIRST."""
        return codeword(length, first)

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

    def use_printer_stand_ins(self) -> None:
        """Provide *127 SETPM, *152 PWRTN and *155 BINDC as stand-ins.

        *252 PRINTER GENERAL PLOT calls all three (planner's call 145).
        Their code is lost in both SPIRELs: SP68 gives only their
        write-ups (SETPM p.84-87, PWRTN p.93, BINDC p.94).  SETPM does
        modes 1 and 2, which *252 uses, and 3, which *225 and *226 use
        to print their limits; BINDC is GENIE's stand-in, whose output
        form is reconstruction ``bindc-form``.
        """
        self.native(0o127, self._setpm)
        self.native(0o152, _pwrtn)
        self.native(0o155, self._bindc)

    def _setpm(self, m: Machine) -> None:
        """*127 SETPM, entered at its first word, modes (B1) = 1, 2 and 3.

        SP68 p.84-87: (B1) = 1 sets (T7) up as 9 hexads in the print
        matrix at print position (B3), 1-108, and adds 9 to (B3);
        positions below 1 (allowed) or above 108 are not set up.
        (B1) = 2 prints and clears the print matrix and sets (B3) to 1.
        (B1) = 3 sets (T7) up in "general long decimal format" in 18
        positions and adds 18 to (B3), through *155 BINDC (SP64 III-4,
        SP68 p.III-6): the 18 hexads of the BINDC stand-in (reconstruction
        ``bindc-form``), set up as mode 1 sets up two words.
        Hexads are ORed into the matrix; code 25, the blank, sets no bit,
        so that blanks print as blanks (the code the assembler and
        `print_hexads` take as the blank).  SP68 does not preserve T7;
        the stand-in leaves it.  Any other mode raises.
        """
        mode = m.b[1]
        base = m.mem[PRINT_MATRIX] & SHORT_MASK
        if mode == 1:
            _set_up_hexads(m, base, m.a[7])
        elif mode == 3:
            from .genie.bindc import bindc_hexads  # noqa: PLC0415 - import cycle

            self.reconstructions_used.add("bindc-form")
            for word in bindc_hexads(m.a[7]):
                _set_up_hexads(m, base, word)
        elif mode == 2:
            line = [" "] * 108
            matrix_chars(m, base, 0o100, line)
            m.printer.lines.append("".join(line).rstrip())
            m.load_words(base, [0] * PRINT_MATRIX_LENGTH)
            m.b[3] = 1
        else:
            msg = f"SETPM stand-in cannot do mode (B1) = {m.b[1]:05o}"
            raise NotImplementedError(msg)
        _return_via_pf(m)

    def _bindc(self, m: Machine) -> None:
        """*155 BINDC: (T4) to 18 printer hexads in T4 and T5, as GENIE's
        stand-in makes them (reconstruction ``bindc-form``).
        """
        from .genie.bindc import bindc_hexads  # noqa: PLC0415 - import cycle

        self.reconstructions_used.add("bindc-form")
        m.a[4], m.a[5] = bindc_hexads(m.a[4])
        _return_via_pf(m)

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

    def matrix(
        self, number: int, rows: Sequence[Sequence[int]], tag: int = 0
    ) -> int:
        """Store a standard matrix under ``number``, one block per row.

        SPIREL "Codewords" p.3: the primary codeword (m rows, index 1,
        4402: the a-bit, the * bit and B1) labels a block of secondary
        codewords, one a row (n columns, index 1, B2).

        Returns
        -------
        int
            The address of the first secondary codeword.
        """
        m = self.machine
        first = self.take(len(rows))
        for p, row in enumerate(rows):
            start = self.take(len(row))
            m.load_words(start, list(row), [tag] * len(row))
            m.mem[first + p] = codeword(
                len(row), start - 1, index=1, modifiers=("B2",)
            )
        m.mem[number] = codeword(
            len(rows),
            first - 1,
            index=1,
            modifiers=("B1",),
            indirect=True,
            codewords=True,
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
        (*227) and HISTO (*225) use it.

        The control word ``nnnnn 4010 0000 fffff`` prints n words from f as
        hexads, as `print_hexads` does (SP64 p.20-21).

        ``nnnnn 04yz irrr fffff`` with y = 2 creates a standard matrix of
        n rows and r columns of zeros with tag z, its primary codeword at
        f (SP68 p.21), laid out as `matrix` lays it out.  *252 uses it
        (planner's call 145).

        ``nnnnn 4410 rrrr fffff`` prints "all of the lowest level blocks
        in the array labelled by codeword at F" as hexads, each block
        from a new line (SP64 p.III-7, SP68 p.14).

        RECONSTRUCTION xcwd-print-rows: what N means in that form.
        Evidence: SP64 p.III-7 and SP68 p.14 give it as ``00000 44yz 0000
        fffff``; *226 (102726235 p.75-79, lines 304-310) sends a count
        there, B1 from LENGTH, with R = 14: for the demo its counts over
        eight bands are 12, 12, 13, 12, 12, 13, 12 and 14, which make the
        "100 x 100 resolution" of the write-up (p.74).  Ours: a nonzero N
        prints only the first N lowest-level blocks; R is ignored.
        Anything else raises.
        """
        cw = m.a[7]
        n, wxyz, rest, f = _control_fields(cw)
        if wxyz == 0o4010 and not rest:
            self.print_hexads(n, f)
            _return_via_pf(m)
            return
        if wxyz == 0o4410:
            self.reconstructions_used.add("xcwd-print-rows")
            self._print_blocks(f, n or None)
            _return_via_pf(m)
            return
        if wxyz >> 3 == 0o42 and not rest >> 9:
            columns = rest & 0o777
            self.matrix(f, [[0] * columns for _ in range(n)], tag=wxyz & 7)
            _return_via_pf(m)
            return
        if wxyz >> 3 != 0o22 or rest:
            msg = f"XCWD stand-in cannot do control word {cw:018o}"
            raise NotImplementedError(msg)
        first = self.take(n)
        m.load_words(first, [0] * n, [wxyz & 7] * n)
        m.mem[f] = codeword(n, first - 1, index=1, modifiers=("B1",))
        _return_via_pf(m)

    def print_matrix(self) -> int:
        """Set up *116, the print matrix, cleared; return its first address.

        SP68 p.80 (and SP64 p.44): a block of 200 (octal) words, not
        B-modified, whose first word's address is the address field of
        SPIREL's print orders.  Library programs set lines up in it and
        print it with ``PRN *116``.
        """
        first = self.take(PRINT_MATRIX_LENGTH)
        self.machine.load_words(first, [0] * PRINT_MATRIX_LENGTH)
        self.machine.mem[PRINT_MATRIX] = codeword(PRINT_MATRIX_LENGTH, first)
        return first

    def print_matrix_line(self) -> str:
        """Return the line the print matrix holds, as PRA would print it.

        All 64 codes are read, and trailing blanks are stripped.
        """
        m = self.machine
        line = [" "] * 108
        matrix_chars(m, m.mem[PRINT_MATRIX] & SHORT_MASK, 0o100, line)
        return "".join(line).rstrip()

    def _print_blocks(self, number: int, limit: int | None = None) -> None:
        """Print the lowest-level blocks under the codeword at NUMBER as
        hexads (`print_hexads`), the first LIMIT of them if LIMIT is
        given, descending through blocks of codewords (the a-bit).
        """
        blocks: list[tuple[int, int]] = []

        def walk(cw: int) -> None:
            first, length = self.block(cw)
            if self.machine.mem[cw] >> 26 & 1:  # the a-bit
                for k in range(length):
                    walk(first + k)
            else:
                blocks.append((first, length))

        walk(number)
        for first, length in blocks[:limit]:
            self.print_hexads(length, first)

    def print_hexads(self, n: int, first: int) -> None:
        """Print ``n`` words from ``first`` as hexads on the line printer.

        Twelve words (108 characters) make a line, and each line is
        right-stripped.  Code 25, the blank, prints as a space (SP64
        p.20-21).
        """
        mem = self.machine.mem
        chars = [
            printer_char(mem[first + k] >> shift & 0o77)
            for k in range(n)
            for shift in range(48, -1, -6)
        ]
        width = _LINE_WORDS * 9
        self.machine.printer.lines.extend(
            "".join(chars[k : k + width]).rstrip()
            for k in range(0, len(chars), width)
        )

    # ------------------------------------------------------------ calling

    def _call_stub(self) -> int:
        """Return two words for the calling sequence of `call`."""
        return self.take(2)

    def driver(self, number: int) -> int:
        """Load ``TSR *number`` and an HTR to itself; return the TSR's
        address.  Started there, the machine runs the program and stops
        at the HTR when it returns.
        """
        start = self._call_stub()
        tsr = isa.encode(setu=0, op=0o40000, aux=0, im=0, ia=1, bm=0, m=number)
        htr = isa.encode(setu=0, op=0, aux=0, im=0, ia=0, bm=0, m=start + 1)
        self.machine.load_words(start, [tsr, htr])
        return start

    def call(self, number: int, steps: int = 100_000) -> Halt:
        """Run ``TSR *number`` and stop when the program returns.

        Registers and memory are set up by the caller beforehand.

        Returns
        -------
        Halt
            `Halt.HTR` when the program returned normally.
        """
        m = self.machine
        start = self.driver(number)
        m.start(start)
        halt = m.run(steps)
        if halt is Halt.HTR and m.cc != start + 2:
            m.halt_detail = f"HTR at {m.cc - 1:05o}, not on return"
            return Halt.HANG
        return halt


# ------------------------------------------------------------ system programs


def _package_data(name: str) -> str:
    """Return the text of file NAME in the package's ``data`` folder."""
    return (importlib.resources.files(__package__) / "data" / name).read_text()


def _return_via_pf(m: Machine) -> None:
    m.b[0] = m.b[7]


def _return_via_p2(m: Machine) -> None:
    m.b[0] = m.special[4]  # P2: CC before the TRA *136 / *137


def _control_fields(cw: int) -> tuple[int, int, int, int]:
    """Return a control word's fields ``nnnnn wxyz rrrr fffff``: n, wxyz,
    r and f (SPIREL IV.4; SP68 p.20-21).
    """
    return (
        cw >> 39 & SHORT_MASK,
        cw >> 27 & 0o7777,
        cw >> 15 & 0o7777,
        cw & SHORT_MASK,
    )


def _saved(m: Machine, k: int) -> int:
    """Return the word SAVE stores for the k-th register of `_SAVE_ORDER`."""
    series, reg = _SAVE_ORDER[k]
    return m.a[reg] if series == "a" else short_to_word(m.b[reg])


def _restore(m: Machine, k: int, value: int) -> None:
    """Put back the k-th register of `_SAVE_ORDER` from the word VALUE."""
    series, reg = _SAVE_ORDER[k]
    if series == "a":
        m.a[reg] = value
    else:
        m.b[reg] = word_to_short(value)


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
    for k in range(len(_SAVE_ORDER)):
        if select >> k & 1:
            _push(m, _saved(m, k))
    _push(m, m.r)
    _return_via_p2(m)


def _unsave(m: Machine) -> None:
    """*137 UNSAVE: restore the registers the matching SAVE stored."""
    select = _pop(m) & 0o777
    for k in reversed(range(len(_SAVE_ORDER))):
        if select >> k & 1:
            _restore(m, k, _pop(m))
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


def _pwrtn(m: Machine) -> None:
    """*152 PWRTN: (T5) = P and (B2) = Q -> (T5) = P x 10^Q (SP68 p.93).

    Q is in ones' complement.  (PF) is 0 on return, or 1 with (T5) = 0
    if |Q| >= 75 (decimal); the stand-in returns through PF before
    setting it.  B1 and T4 are allowed to change and are left alone.
    The result is rounded to the nearest R1 float.
    """
    q = m.b[2]
    if q >> 14:
        q = -(q ^ SHORT_MASK)
    _return_via_pf(m)
    if abs(q) >= 75:  # SP68's limit
        m.a[5] = 0
        m.b[7] = 1
        return
    m.a[5] = float_word(float_value(m.a[5]) * 10.0**q)
    m.b[7] = 0


# ------------------------------------------------------------ 1964 Genie


def run_tape(entry: str, *, activate_stex: bool = True) -> list[int]:
    """Return the run tape that executes program ``entry`` (1964 p.57).

    The tape is a CR and the control word that activates STEX (unless
    ``activate_stex`` is false), a CR and the control word that executes by
    name, and a CR and the five hexad frames of the name.  A hexad frame
    carries the printer code in its six low bits.
    """
    word = name_word(entry) >> 24
    frames = octal_word_frames(ACTIVATE_STEX) if activate_stex else []
    frames += octal_word_frames(EXECUTE_BY_NAME)
    frames.append(FLEX_CR)
    frames += [word >> 6 * (4 - k) & 0o77 for k in range(5)]
    return frames


@dataclass
class _Return:
    """What `GenieSpirel.call_stex` keeps of a stand-in while STEX runs."""

    pf: int
    b1: int
    b2: int
    u: int
    r: int
    t7: int
    then: Callable[[Machine, int], None]


class GenieSpirel(Spirel):
    """What the SPIREL layouts GENIE programs run under have in common.

    It adds to `Spirel` the Symbol Table and Value Table, loading by name
    with linked reference words, STEX from ``programs/spirel-154-stex.ap1``
    (shipped as the package data file
    ``r1_emulator/data/spirel-154-stex.ap1``) activated as *135, a way for
    stand-ins to call STEX (`call_stex`), and the reader that executes a
    run tape.  The Python stand-ins of a layout are named in the
    `stand_ins_named` attribute and returned by `stand_in_names`.

    Parameters
    ----------
    machine
        Machine to set up.
    accumulator
        U*, the non-scalar accumulator's codeword address.
    stex_limit
        The end of STEX's domain (LASTEX), and of what TAKE gives out.
    st_size
        Entries in ST and VT.
    reader, stop
        The run-tape reader's address and the HTR it stops at.
    """

    _stex_active = False
    _st_source = ""
    """Page that gives ST's size, for the overflow message."""
    _stex_source = ""
    """Pages that say vectors and matrices need STEX."""

    def __init__(
        self,
        machine: Machine,
        *,
        accumulator: int,
        stex_limit: int,
        st_size: int,
        reader: int,
        stop: int,
    ) -> None:
        self.stex_limit = stex_limit
        """LASTEX: the end of STEX's domain, and of TAKE's storage."""
        super().__init__(machine)  # TAKEs for its stand-ins
        self.accumulator = accumulator
        """U*, the non-scalar accumulator's codeword address."""
        self.b6_start = self.machine.b[6]
        """The first word of the B6-list."""
        self.st_size = st_size
        """Entries in ST and VT."""
        self.reader = reader
        """The run-tape reader's address; programs it runs return here."""
        self.stop = stop
        """The HTR the reader stops at; CONTINUE resumes at `reader`."""
        self.run_tape_stop = 0
        """Reader position of the last control word the reader read."""
        self.trampoline: int | None = None
        """The word STEX returns to for `call_stex`, once it is made."""
        self._pending: list[_Return] = []
        self.stand_ins_named: dict[str, str] = {}
        """Python stand-ins of the layout, by program, with a description."""
        self.reconstructions_used: set[str] = set()
        """The reconstructions the run has used (planner's call 114)."""
        self.more_controls: Callable[[Machine, int], bool | None] | None = None
        """The reader's other control words, if a runtime gives them:
        called with each control word the reader does not know, it
        returns None if it does not know it either, True when the reader
        is to read on, and False when it is to stop here (the run stopped,
        or STEX was called and returns to the reader)."""
        _BY_MACHINE[id(self.machine)] = self
        m = self.machine
        for table in (SYMBOL_TABLE, VALUE_TABLE):
            m.mem[table] = self._table_codeword(st_size, self.take(st_size))
        m.mem[TABLE_LENGTH] = 0
        self.load_words(
            STEX_PROGRAM,
            assemble(_package_data(_STEX_SOURCE)).block(),
        )
        self._stub = self.take(2)
        m.mem[stop] = isa.encode(
            setu=0, op=0, aux=0, im=0, ia=0, bm=0, m=reader
        )
        m.native[reader] = self._read_run_tape

    def _table_codeword(self, length: int, first: int) -> int:
        """Return the codeword of ST or VT, a block at ``first``."""
        return codeword(length, first)

    # ------------------------------------------------------------ storage

    @override
    def take(self, length: int) -> int:
        """Allocate ``length`` words below `stex_limit`, as TAKE does.

        Raises
        ------
        RuntimeError
            After `activate_stex`: TAKE is discarded and STEX owns (100).
        MemoryError
            If there is no room.
        """
        if self._stex_active:
            msg = "TAKE was discarded when STEX was activated; call *135"
            raise RuntimeError(msg)
        m = self.machine
        first = m.mem[STORAGE_POINTER] & SHORT_MASK
        if first + length > self.stex_limit:
            msg = f"no room for a block of {length} words"
            raise MemoryError(msg)
        m.mem[STORAGE_POINTER] = first + length
        return first

    @override
    def _call_stub(self) -> int:
        return self._stub

    def word_one(self, address: int) -> int:
        """Return the address of word 1 of the program labelled at ADDRESS.

        It is the codeword's address field f in both layouts: 1964
        programs have initial index 0 and f = F, 1968 programs have their
        reference words before word 1 and f = F + k (SP68 p.8).  `block`
        gives F, the block's first word.
        """
        return self.machine.mem[address] & SHORT_MASK

    # ------------------------------------------------------- ST and VT

    def _find(self, key: int) -> int | None:
        """Return the index in ST of name bits ``key``, or `None`."""
        first = self.block(SYMBOL_TABLE)[0]
        mem = self.machine.mem
        for k in range(mem[TABLE_LENGTH]):
            if mem[first + k] == key:
                return k
        return None

    def _define(self, key: int) -> int:
        index = self._find(key)
        m = self.machine
        if index is None:
            index = m.mem[TABLE_LENGTH]
            if index >= self.st_size:
                msg = (
                    f"more than {self.st_size} external names"
                    f" ({self._st_source})"
                )
                raise ValueError(msg)
            m.mem[self.block(SYMBOL_TABLE)[0] + index] = key
            m.mem[self.block(VALUE_TABLE)[0] + index] = 0
            m.mem[TABLE_LENGTH] = index + 1
        return self.block(VALUE_TABLE)[0] + index

    def define(self, name: str) -> int:
        """Return the VT address of ``name``, making an entry of 0 if new."""
        return self._define(name_word(name))

    def define_bits(self, key: int) -> int:
        """Return the VT address of the name whose bits 1-30 are KEY's (a
        name read from tape), making an entry of 0 if new.

        Raises
        ------
        ValueError
            If ST is full.
        """
        return self._define(key & _NAME_BITS)

    def lookup(self, name: str) -> int | None:
        """Return the VT address of ``name``, or `None` if it has none."""
        index = self._find(name_word(name))
        return None if index is None else self.block(VALUE_TABLE)[0] + index

    def load_program(
        self,
        name: str,
        words: list[int],
        refs: Sequence[tuple[int, int]] = (),
        fixed: int | None = None,
    ) -> int:
        """Load a program as SPIREL's symbolic load does (1964 p.49-51).

        Parameters
        ----------
        name
            The program's name; its codeword goes in the VT entry.
        words
            The program from word 1.
        refs
            ``(first, count)`` blocks of reference words, numbered from 1
            as in the listing; they are linked.
        fixed
            A codeword address for the program instead of a name (LET #,
            1964 p.15); no ST entry is made.

        Returns
        -------
        int
            The address of word 1.

        Raises
        ------
        ValueError
            If the program's name and the names it refers to make more
            external names than ST holds.
        """
        first = self.take(len(words))
        self.machine.load_words(first, words)
        address = self.define(name) if fixed is None else fixed
        self.machine.mem[address] = codeword(len(words), first)
        for start, count in refs:
            self.link(first + start - 1, count)
        return first

    def link(self, first: int, count: int) -> None:
        """Link ``count`` reference words from address ``first``.

        The address field of each becomes the VT address of the name in its
        bits 1-30; the ``*`` bit is kept (SXREF, 1964 p.49-51; CHINDX,
        SP68 p.34).
        """
        mem = self.machine.mem
        for addr in range(first, first + count):
            word = mem[addr]
            vt = self._define(word & _NAME_BITS)
            mem[addr] = word & WORD_MASK & ~SHORT_MASK | vt

    # ------------------------------------------------------------- STEX

    def activate_stex(self) -> None:
        """Do what the control word ``ACTIVATE_STEX`` does (SP64 p.40).

        STEX takes over the free words from the first one to `stex_limit`
        (LASTEX, 102), as `tests/library_test.py` sets it up, and *135
        becomes the program at *154.  TAKE is discarded.  A second
        activation does nothing (SP68 p.25).
        """
        if self._stex_active:
            return
        m = self.machine
        vector = self.take(6)
        m.mem[0o125] = codeword(6, vector)
        m.mem[vector] = vector + 1
        first = m.mem[STORAGE_POINTER] & SHORT_MASK
        n = self.stex_limit - first
        m.mem[STORAGE_POINTER] = n << 39 | first
        m.mem[first] = n << 39
        m.mem[0o101] = first
        m.mem[0o102] = self.stex_limit
        m.mem[0o135] = m.mem[STEX_PROGRAM]
        self._stex_active = True

    def make_trampoline(self) -> int:
        """Take the one word `call_stex` makes STEX return to; name it.

        It must be done before STEX is activated.

        Returns
        -------
        int
            The trampoline's address.
        """
        address = self.take(1)
        self.machine.native[address] = self._return_from_stex
        self.trampoline = address
        self.stand_ins_named["trampoline"] = (
            "where STEX returns to a stand-in that called it"
        )
        return address

    def call_stex(
        self,
        codeword_address: int,
        length: int,
        then: Callable[[Machine, int], None],
    ) -> None:
        """Run the transcribed STEX (*135) from a stand-in, then THEN.

        STEX frees the block of the codeword at CODEWORD_ADDRESS if it is
        not null, and takes a block of LENGTH words and a header unless
        LENGTH is 0 (``programs/spirel-154-stex.md``).  The stand-in's PF,
        B1, B2, U, R and T7 are kept here; B1 and B2 are set for STEX and
        PF to the trampoline (`make_trampoline`).  When STEX returns
        there, they are restored, CC is set to return through PF, and
        ``then(m, b1)`` is called with STEX's B1: the first word of the
        new block, or 0 if there was no room.  THEN sets the codeword, and
        finishes the stand-in or calls `call_stex` again.

        A codeword address inside the STEX domain (a matrix's row, an
        element of an ARRAY) moves when STEX reorganizes.  The April 1966
        STEX moves B1 with its block by ``PF ADD-> T4`` (REORG8), a
        full-word add of a 15-bit displacement, which is one short when
        the block moves down by more than 37777 words, as it can only in
        a 24K domain (reconstruction stex-1968).  The next reorganization
        then follows the wrong back-reference and runs past LASTEX.  So
        the back-reference of the block taken is set here to where the
        codeword address went, as SP68 p.76 bids whoever moves a
        codeword ("the back-reference for the block must be
        appropriately altered").
        """
        m = self.machine
        if self.trampoline is None:
            msg = "call_stex needs make_trampoline first"
            raise RuntimeError(msg)
        stex = self.word_one(STEX_PROGRAM)
        if self.word_one(0o135) != stex:
            self._fail(
                "vectors and matrices need STEX activated"
                f" ({self._stex_source})"
            )
            return
        if length and self._in_domain(codeword_address):
            where = self._locator(codeword_address)
            given = then

            def then(m: Machine, first: int) -> None:
                if first:  # a new block has no duplicate back-reference
                    m.mem[first - 1] = where()
                given(m, first)

        self._pending.append(
            _Return(m.b[7], m.b[1], m.b[2], m.a[1], m.r, m.a[7], then)
        )
        m.b[1] = codeword_address & SHORT_MASK
        m.b[2] = length & SHORT_MASK
        m.b[7] = self.trampoline
        m.b[0] = stex

    def _in_domain(self, address: int) -> bool:
        """Whether ADDRESS is in the STEX domain, FIRSTEX to LASTEX."""
        mem = self.machine.mem
        return mem[0o101] & SHORT_MASK <= address < mem[0o102] & SHORT_MASK

    def _locator(self, address: int) -> Callable[[], int]:
        """Return a function giving where ADDRESS, a word of an active
        block in the STEX domain, is after STEX has moved blocks.

        The block is found by walking the domain's headers from FIRSTEX
        (``programs/spirel-154-stex.md``: an inactive header holds its
        length in bits 1-15, an active one its codeword's address); the
        word is then found again through that codeword, which may itself
        be in the domain.
        """
        mem = self.machine.mem
        header, last = mem[0o101] & SHORT_MASK, mem[0o102] & SHORT_MASK
        while header < last:
            word = mem[header]
            if word >> 39:  # inactive: its length, header included
                size = word >> 39 & SHORT_MASK
            else:  # active: its codeword's length, and the header
                size = (mem[word & SHORT_MASK] >> 39 & SHORT_MASK) + 1
                if header < address < header + size:
                    owner = self._locator_of(word & SHORT_MASK)
                    offset = address - self.block(owner())[0]
                    return lambda: self.block(owner())[0] + offset
            header += size
        return lambda: address  # not in an active block: left to STEX

    def _locator_of(self, address: int) -> Callable[[], int]:
        """`_locator` of ADDRESS if it is in the STEX domain; else ADDRESS."""
        if self._in_domain(address):
            return self._locator(address)
        return lambda: address

    def _return_from_stex(self, m: Machine) -> None:
        """Where STEX returns to a stand-in: see `call_stex`."""
        if not self._pending:
            self._fail(
                "STEX returned to the trampoline with no stand-in waiting"
            )
            return
        back = self._pending.pop()
        first = m.b[1]
        m.b[7], m.b[1], m.b[2] = back.pf, back.b1, back.b2
        m.a[1], m.r, m.a[7] = back.u, back.r, back.t7
        m.b[0] = back.pf
        back.then(m, first)

    # --------------------------------------------------------- running

    def execute(
        self, name: str, params: Sequence[int] = (), steps: int = 1_000_000
    ) -> Halt:
        """Call program ``name`` as compiled code does (1964 p.80).

        One parameter goes in T7 and several on the B6 list, first lowest;
        then ``TSR *`` the VT entry.

        Returns
        -------
        Halt
            `Halt.HTR` when the program returned normally.

        Raises
        ------
        KeyError
            If ``name`` is not in ST.
        """
        vt = self.lookup(name)
        if vt is None:
            raise KeyError(name)
        m = self.machine
        if len(params) == 1:
            m.a[7] = params[0]
        else:
            for value in params:
                _push(m, value)
        return self.call(vt, steps)

    def stand_in_names(self) -> dict[str, str]:
        """Return every Python stand-in of this layout, with a description.

        The keys are addresses (``"20"``), codewords (``"*126"``) and the
        words ``"loader"`` and ``"trampoline"``.
        """
        return dict(self.stand_ins_named)

    # ------------------------------------------------- the reader

    def _fail(self, message: str) -> None:
        """Stop the run with ``"GENIE: <message>"``, as `runtime.fail`
        does (reconstruction error-halts).
        """
        self.reconstructions_used.add("error-halts")
        self.machine.halt = Halt.HANG
        self.machine.halt_detail = f"GENIE: {message}"

    def no_room(self, operation: str) -> None:
        """Stop the run when STEX has no room for OPERATION's block.

        OPERATION is ``READ`` (a block made of zeros, or read) or
        ``INSERT`` (a block lengthened).  1964 names SPIREL's programmed
        error halt for it (SP64 p.37: ``41 00010 47 4001 XXXXX`` for a
        read, ``... 11 ...`` for an insert), whose XXXXX the page does
        not give, and stops as error-halts does; `Spirel1968.no_room`
        gives SPIREL's message.
        """
        code = {"READ": "47", "INSERT": "11"}[operation]
        self._fail(
            f"SPIREL halt 41 00010 {code} 4001 XXXXX: sufficient space is"
            " not available in memory for execution of the"
            f' "{operation.lower()}" control word (SP64 p.37)'
        )

    def _next_frame(self, *, hexad: bool = False) -> int | None:
        """Return the next frame that is not a feed or a case shift.

        A ``hexad`` frame carries printer code, in which 74 and 76 are
        characters, not Flexowriter case shifts: only a feed is skipped.
        """
        reader = self.machine.reader
        while (frame := reader.next_frame()) is not None:
            if frame == FLEX_FEED or (not hexad and frame in _CASE_SHIFTS):
                continue
            return frame
        return None

    def _read_run_tape(self, m: Machine) -> None:
        """Read control words and act on them, as SPIREL's reader (p.57).

        After each CR it reads 18 octal digits.  ``ACTIVATE_STEX``
        activates STEX; ``EXECUTE_BY_NAME`` reads a CR and 5 hexads and
        runs the named program with T7 = 0 and PF = `reader`, so that it
        returns here.  Another control word goes to `more_controls`, if
        the runtime gave one, and is otherwise unknown.  A null word, an
        empty reader, or the first frame that does not start a control
        word stops at `stop` with HTR, where CONTINUE resumes at `reader`
        (planner's calls 13 and 18).

        RECONSTRUCTION run-tape-stop: where the run-tape reader stops
        when the tape goes on after the entry program returns. Evidence:
        1964 p.57 has the reader at 20 read control words and execute
        programs by name, and SP64 p.23 gives the control words; no page
        says what the reader does with a frame that does not start one,
        such as DATA's numbers left on the tape. Ours: it stops with HTR
        at the first frame that is not a feed, a case shift or a CR, and
        the rest of the tape is not read (planner's call 18); the 1968
        reader does the same (reconstruction run-tape-reader).
        """
        while True:
            self.run_tape_stop = m.reader.pos
            frame = self._next_frame()
            if frame != FLEX_CR:
                if frame is not None:
                    self.reconstructions_used.add("run-tape-stop")
                m.b[0] = self.stop  # empty, or not a control word
                return
            control = 0
            for _ in range(18):
                digit = self._next_frame()
                if digit is None or digit > 7:
                    self._fail("run tape: bad control word")
                    return
                control = control << 3 | digit
            if control == 0:
                m.b[0] = self.stop
                return
            if control == ACTIVATE_STEX:
                self.activate_stex()
            elif control == EXECUTE_BY_NAME:
                self._execute_named(m)
                return
            elif not self._other_control(m, control):
                return

    def _other_control(self, m: Machine, control: int) -> bool:
        """Give CONTROL to `more_controls`; return whether to read on."""
        more = self.more_controls
        go_on = None if more is None else more(m, control)
        if go_on is None:
            self._fail(f"run tape: unknown control word {control:018o}")
            return False
        return go_on

    def _execute_named(self, m: Machine) -> None:
        frames = [self._next_frame()]
        frames += [self._next_frame(hexad=True) for _ in range(5)]
        got = [f for f in frames if f is not None]
        if len(got) < 6 or got[0] != FLEX_CR:
            self._fail("run tape: no program name after the control word")
            return
        word = 0
        for frame in got[1:]:
            word = word << 6 | frame & 0o77
        text = "".join(
            printer_char(word >> 6 * (4 - k) & 0o77) for k in range(5)
        ).rstrip()
        index = self._find(word << 24)
        vt = None if index is None else self.block(VALUE_TABLE)[0] + index
        if vt is None or not m.mem[vt]:
            self._fail(f"program {text} is not loaded")
            return
        m.a[7] = 0
        m.b[7] = self.reader
        m.b[0] = self.word_one(vt)


_BY_MACHINE: weakref.WeakValueDictionary[int, GenieSpirel] = (
    weakref.WeakValueDictionary()
)


def genie_spirel(m: Machine) -> GenieSpirel | None:
    """Return the GENIE layout set up on M, or None if there is none.

    For run-time code that is handed only the machine and must record a
    reconstruction it used (planner's call 114).  A layout keeps its
    machine alive, so the machine's id is not reused while it is listed.
    """
    s = _BY_MACHINE.get(id(m))
    return s if s is not None and s.machine is m else None


class GenieSpirel1964(GenieSpirel):
    """The SPIREL layout GENIE programs of 1964 run under.

    `GenieSpirel` with the 1964 values: the 8K machine, U* at 240, ST and
    VT of 64 entries (1964 p.9, p.38, p.52), loading by name with
    SXREF-style linking (p.49-51), STEX activated as *135 (SP64 p.40),
    and the reader at 20 that executes a run tape, stopping at 21 (p.57).

    Parameters
    ----------
    machine
        Machine to set up; the 8K machine of 1963 if `None`.
    """

    _st_source = "1964 p.38"
    _stex_source = "1964 p.57, p.82"

    def __init__(self, machine: Machine | None = None) -> None:
        super().__init__(
            machine if machine is not None else Machine(era=Era.Y1963),
            accumulator=GENIE_ACCUMULATOR,
            stex_limit=B6_LIST,
            st_size=ST_SIZE,
            reader=SPIREL_ENTRY,
            stop=SPIREL_STOP,
        )
        self.stand_ins_named.update(
            {
                "20": "reader: SPIREL's control-word reader (1964 p.57)",
                "*126": "XCWD: vector creation and hexad print (SP64 p.20-21)",
                "*135": "TAKE, until STEX replaces it (SP64 p.40)",
                "*136": "SAVE (SP64 VII-6)",
                "*137": "UNSAVE (SP64 VII-6)",
                "loader": (
                    "SPIREL's symbolic load and SXREF *173 (1964 p.49-51)"
                ),
            }
        )


# ------------------------------------------------------------ 1968 SPIREL

_SAVE_SLOTS = 9  # PF B5 B4 B3 B2 B1 T6 T5 T4, then (R) (SP68 p.89)
DITTO = "\u2190" * 5
"""The name "ditto" of the second component of a double operand, printer
code 75 five times, as 1967 p.39 and p.80 print it (SP68 p.48)."""
DITTO_BITS = name_word(DITTO)
"""The name bits of `DITTO` (bits 1-30, as a reference word holds them)."""


def _name_of(key: int) -> str:
    """Return the name whose bits 1-30 are KEY's, blanks dropped."""
    return "".join(
        printer_char(key >> 24 + 6 * (4 - k) & 0o77) for k in range(5)
    ).rstrip()


_ARRAY_BITS = 1 << 26 | 1 << 23  # the a-bit and the * bit (SP68 p.7)


def program_codeword(length: int, word1: int, refs: int = 0) -> int:
    """Return the 1968 codeword of a program with ``refs`` reference words.

    SP68 p.7-8: a codeword with no B-mods addresses its first word as
    word 1 of the program, with f = F - i + 1, and the words before word
    1 are cross-reference words when the initial index i < 1.  So a
    program with k reference words at relative -(k-1) ... -0 (AL p.38)
    has i = -(k-1) in 12-bit ones' complement (k = 0: 0001, the "no
    cross references" form of p.8; k = 1: 7777, zero; k = 2: 7776, as
    p.8 shows), and f = F + k is word 1, where ``TSR *P`` enters.  The
    block's length n includes the reference words.
    """
    index = 1 if refs == 0 else 0o7777 - (refs - 1)
    return codeword(length, word1, index=index)


class Spirel1968(GenieSpirel):
    """The 1968 SPIREL layout 1967 GENIE programs run under.

    `GenieSpirel` with the 1968 values (SP68 p.11-14, p.72, p.80, p.102):
    the 24K machine, U* at 10, the B6-list a block of 200 octal words
    labelled at *112, ST and VT blocks of 400 octal words, STEX's domain
    up to LASTEX = 57400, and the 1968 forms of codewords (SP68 p.7-8),
    with a program's reference words before word 1.  SAVE and UNSAVE use
    a fixed frame (SP68 p.89-90).  XCWD (*126) also activates STEX when a
    program gives it the control word, creates blocks with ``01yz`` and
    lengthens a block with ``1150`` (SP68 p.21, p.25, p.33).  20 is the
    CHECK codeword, the reader is at 21 and its stop at 22 (planner's
    calls 25 and 26).

    Parameters
    ----------
    machine
        Machine to set up; the 24K machine of 1968 if `None`.
    """

    _st_source = "SP68 p.13"
    _stex_source = "SP68 p.59; 1967 p.94"

    def __init__(self, machine: Machine | None = None) -> None:
        super().__init__(
            machine if machine is not None else Machine(era=Era.Y1968),
            accumulator=ACCUMULATOR_1968,
            stex_limit=LASTEX_1968,
            st_size=ST_SIZE_1968,
            reader=READER_1968,
            stop=STOP_1968,
        )
        m = self.machine
        listb6 = self.take(LISTB6_LENGTH)
        m.mem[LISTB6] = program_codeword(LISTB6_LENGTH, listb6)
        m.b[6] = self.b6_start = listb6
        m.native[self.word_one(0o136)] = self._save
        m.native[self.word_one(0o137)] = self._unsave
        self.native(CHECK, self._check)
        self.native(0o170, self._plot)
        self.native(0o171, self._sample)
        self.text = self.vector(TEXT, [0] * TEXT_WORDS)
        """Word 1 of TEXT (*174), SAMPLE's line in printer hexads."""
        self._line: SampleLine | None = None
        """The line SAMPLE is taking, between its entries."""
        self.sample_for = "SAMPLE"
        """Who SAMPLE takes a line for, as its stop names it."""
        self._scratch = self.take(1)
        """A codeword XCWD uses while it lengthens a block (1150)."""
        self.stand_ins_named.update(
            {
                "20": "CHECK: halts if called (SP68 p.14; planner's call 26)",
                "21": (
                    "reader: SPIREL's control-word reader, stopping at 22"
                    " (SP68 p.24, p.59; planner's call 25)"
                ),
                "*126": (
                    "XCWD: STEX activation, 0120 and 0220 zeros, 1150 append,"
                    " hexad print; other forms halt (SP68 p.20-21, p.25, p.33)"
                ),
                "*135": "TAKE, until STEX replaces it (SP68 p.73-74)",
                "*136": "SAVE, fixed frame (SP68 p.89; planner's call 27)",
                "*137": "UNSAVE, fixed frame (SP68 p.90; planner's call 27)",
                "*170": (
                    "PLOT: one character dot by dot with *120's font and"
                    " size-2 grid (SP68 p.95-96; 102726235 p.18-22;"
                    " planner's call 126)"
                ),
                "*171": (
                    "SAMPLE: a typed line, edited, on the scope and in TEXT"
                    " (SP68 p.50-51, p.96; planner's calls 127, 130, 131)"
                ),
                "*174": "TEXT, SAMPLE's line in printer hexads (SP68 p.81)",
                "loader": (
                    "SPIREL's load by name and CHINDX *141, a ditto word"
                    " linked after its name's entry (SP68 p.34, p.48,"
                    " AL p.38; 1967 p.80; planner's call 95)"
                ),
            }
        )
        self.make_trampoline()

    @override
    def activate_stex(self) -> None:
        """Activate the transcribed April 1966 STEX (planner's call 21).

        RECONSTRUCTION stex-1968: which STEX the 1968 layout runs, and how
        the run tape activates it. Evidence: SP68 describes the 1968
        STEX (p.76-78), which messages REORGANIZATION under SL14 (p.78)
        and is 364 or 332 octal words (p.101), but its code is lost; p.24
        and p.59 disagree on whether the first execute activates it; the
        April 1966 STEX survives (AL p.56-61). Ours: the April 1966 STEX,
        loaded at *154 and made *135, which messages REORGANIZATION under
        SL2; the run tape activates it with ``ACTIVATE_STEX`` before the
        execute, and XCWD with that control word does the same (SP68
        p.25); a stand-in that takes a block for a codeword in the STEX
        domain sets the block's back-reference itself (`call_stex`), as
        the April 1966 STEX's is one word short after a move of more
        than 37777 words, which only a 24K domain allows.
        """
        self.reconstructions_used.add("stex-1968")
        super().activate_stex()

    @override
    def no_room(self, operation: str) -> None:
        """Print SPIREL's message for a block STEX has no room for, and
        stop the run.

        RECONSTRUCTION stex-no-room: what the 1968 system does when STEX
        has no room for a block a stand-in makes. Evidence: SP68 p.89:
        STEX returns (B1) = 0 "if allocation requested and insufficient
        space available", and prints nothing; SP68 p.70: "There are no
        error halts in the SPIREL system"; ERPR (*172) prints the
        message, with the program and order number where it can, and
        returns through 24 to the console loop; its messages include "2.
        INSUFFICIENT SPACE IN MEMORY FOR READ" and "3. ... FOR INSERT";
        a block of zeros is made by a read control word with y = 2
        (SP68 p.20, SP64 p.17), though SP68 p.8 calls it one "to take
        space"; LIB67's MSPACE (p.123) and TTAKE (p.154) list no errors,
        and MSPACE and MTAKE (p.125) make their arrays through XCWD
        unless SL14 is on. Ours: a block made of zeros or read (VSPACE,
        MSPACE, TTAKE, MTAKE, MINSE, a result, XCWD ``01yz``, READ of a
        program) gives message 2, and XCWD's insert ``1150`` message 3,
        printed alone on the printer, with no program or order number;
        the run stops, `Halt.HANG` with the detail ``GENIE: <message>
        (SP68 p.70)``.
        """
        text = f"INSUFFICIENT SPACE IN MEMORY FOR {operation}"
        self.reconstructions_used.add("stex-no-room")
        m = self.machine
        m.printer.lines.append(text)
        m.halt = Halt.HANG
        m.halt_detail = f"GENIE: {text} (SP68 p.70)"

    @override
    def _table_codeword(self, length: int, first: int) -> int:
        """ST and VT are standard B1 vectors (SP68 p.13)."""
        return codeword(length, first - 1, index=1, modifiers=("B1",))

    @override
    def _block_codeword(self, length: int, first: int) -> int:
        """Return a program block's 1968 codeword (SP68 p.7-8)."""
        return program_codeword(length, first)

    @override
    def block(self, number: int) -> tuple[int, int]:
        """Return (first address, length) of the block labelled at ``number``.

        SP68 p.7-8: F = f + i with B-mods, f + i - 1 without, where the
        initial index i is in 12-bit ones' complement (7777 and 0000 are
        zero).

        Returns
        -------
        tuple of int
            First address F and length n.
        """
        cw = self.machine.mem[number]
        length = cw >> 39 & SHORT_MASK
        index = cw >> 27 & 0o7777
        signed = index if index < 0o4000 else index - 0o7777
        if not cw >> 15 & 0o377:
            signed -= 1
        return (cw + signed) & SHORT_MASK, length

    @override
    def load_program(
        self,
        name: str,
        words: list[int],
        refs: Sequence[tuple[int, int]] = (),
        fixed: int | None = None,
        *,
        prefix: Sequence[int] = (),
    ) -> int:
        """Load a program with its reference words before word 1.

        The block is the k words of PREFIX, at relative -(k-1) ... -0,
        then WORDS from word 1 (AL p.38).  Its codeword, in the VT entry of
        NAME or at FIXED, is `program_codeword`: initial index -(k-1) and
        address word 1 (SP68 p.7-8).  The prefix is linked as CHINDX
        (*141) does on the control word that sets the initial index:
        each name entered in ST and its VT address put in the word's
        address field (SP68 p.34).

        Returns
        -------
        int
            The address of word 1.

        Raises
        ------
        ValueError
            If REFS is given: 1968 programs carry their reference words
            before word 1.
        """
        if refs:
            msg = (
                "1968 programs carry their reference words before word 1"
                " (prefix=), not in refs (SP68 p.8)"
            )
            raise ValueError(msg)
        k = len(prefix)
        start = self.take(k + len(words))
        self.machine.load_words(start, [*prefix, *words])
        address = self.define(name) if fixed is None else fixed
        self.machine.mem[address] = program_codeword(
            k + len(words), start + k, k
        )
        self.link_block(start, k)
        return start + k

    def link_block(self, at: int, prefix: int) -> None:
        """Link the PREFIX reference words of the program block at AT, as
        CHINDX (*141) does on the control word that sets the initial
        index (SP68 p.34): each name is entered in ST and its VT address
        put in the word's address field.  The loader does it for each
        program it loads, and READ of a function for the block it reads
        (`genie.blocks.read_program`).
        """
        self.link(at, prefix)

    def define_pair(self, name: str) -> int:
        """Return the VT address of the double operand NAME, making its ST
        and VT entries if new: NAME, then ``ditto`` at +1, each VT entry
        0 (SP68 p.48: "For any double operand, its name and 'ditto'
        appear consecutively on the Symbol Table"; planner's call 95).

        Raises
        ------
        ValueError
            If NAME is in ST without its ditto after it, or there is no
            room for the pair.
        """
        return self._define_pair(name_word(name))

    def _define_pair(self, key: int) -> int:
        mem = self.machine.mem
        st = self.block(SYMBOL_TABLE)[0]
        vt = self.block(VALUE_TABLE)[0]
        index = self._find(key)
        if index is not None:
            after = index + 1
            if after < mem[TABLE_LENGTH] and mem[st + after] == DITTO_BITS:
                return vt + index
            name = _name_of(key)
            msg = (
                f"{name} is in the Symbol Table without its ditto (SP68 p.48)"
            )
            raise ValueError(msg)
        index = mem[TABLE_LENGTH]
        if index + 2 > self.st_size:
            msg = (
                f"more than {self.st_size} external names ({self._st_source})"
            )
            raise ValueError(msg)
        mem[st + index], mem[st + index + 1] = key, DITTO_BITS
        mem[vt + index] = mem[vt + index + 1] = 0
        mem[TABLE_LENGTH] = index + 2
        return vt + index

    @override
    def link(self, first: int, count: int) -> None:
        """Link COUNT reference words from FIRST, as `GenieSpirel.link`
        does, with the 1968 rule for double operands (planner's call 95).

        A word named ``ditto`` at X links to the VT entry after the one
        the word at X - 1 links to: 1967 p.80 gives a complex external A
        the reference words "name 'A' ... VT address for A", then "name
        'ditto' ... VT address for A's ditto", and SP68 p.48 makes
        ``ditto`` the second component of the name given before it.  A
        name followed by a ditto word is made a pair (`define_pair`).  So
        two complex externals in one program each reach their own ditto,
        where linking by name would give every ditto the first one.

        Raises
        ------
        ValueError
            "a ditto reference word with no name before it", for a ditto
            word first in the block or after another ditto: no page says
            what CHINDX did with one (our choice).
        """
        mem = self.machine.mem
        end = first + count
        before: int | None = None  # the VT address the name before links to
        for addr in range(first, end):
            word = mem[addr]
            key = word & _NAME_BITS
            if key == DITTO_BITS:
                if before is None:
                    msg = "a ditto reference word with no name before it"
                    raise ValueError(msg)
                vt, before = before + 1, None
            elif addr + 1 < end and mem[addr + 1] & _NAME_BITS == DITTO_BITS:
                vt = before = self._define_pair(key)
            else:
                vt, before = self._define(key), None
            mem[addr] = word & WORD_MASK & ~SHORT_MASK | vt

    # ------------------------------------------------------- the reader

    @override
    def _read_run_tape(self, m: Machine) -> None:
        """Read the run tape at 21, stopping at 22 (planner's calls 25 and
        58).

        RECONSTRUCTION run-tape-reader: where the 1968 run-tape reader
        and its stop are, and how the entry program is entered. Evidence:
        SP68 p.13 marks 21 and 22 "not used" and p.14 makes 20 the CHECK
        codeword and 11-20 traps; SP68 p.24 describes the run tape but
        not the registers the entry program gets; the 1964 reader is at
        20 (1964 p.57). Ours: the reader is a native at 21 and its HTR at
        22; the entry program gets T7 = 0 and PF = 21, and returns to the
        reader through PF, as in 1964.
        """
        self.reconstructions_used.add("run-tape-reader")
        super()._read_run_tape(m)

    # --------------------------------------------------- SAVE, UNSAVE

    def _save(self, m: Machine) -> None:
        """*136 SAVE with the fixed 12-octal-word frame (SP68 p.89).

        B6+0 ... B6+8 take PF, B5, B4, B3, B2, B1, T6, T5, T4 when (R)
        selects them (unselected slots are skipped), B6+9 takes (R), and
        B6 moves on by 12 octal; return through P2.  SP68 does not say
        what SAVE did when the B6-list was full: here the run stops
        (planner's call 27).

        RECONSTRUCTION save-frame-1968: where SAVE puts what it saves,
        and SAVE and UNSAVE at the ends of the B6-list. Evidence: SP68
        p.89 gives SAVE 12 (octal) words of the B6-list, the registers
        stored "in the order shown from right to left (i.e., PF saved
        first)", then (R); p.90 has UNSAVE restore them, decrement B6 by
        12 (octal) and clear the T-flags. Neither page says where each
        register goes when not all are selected, nor what happens when
        the B6-list (*112) is full or empty. Ours: PF, B5, B4, B3, B2,
        B1, T6, T5, T4 at B6+0 ... B6+8 when selected (an unselected
        slot is skipped, not written) and (R) at B6+9; a frame that
        would pass the block's end stops the run, one that ends exactly
        there is saved, and UNSAVE with no frame below B6 stops the run.
        """
        self.reconstructions_used.add("save-frame-1968")
        base = m.b[6]
        first, length = self.block(LISTB6)
        if base + SAVE_FRAME_1968 > first + length:
            self._fail("SAVE: the B6-list (*112) is full")
            return
        select = m.r & 0o777
        for k in range(len(_SAVE_ORDER)):
            if select >> k & 1:
                m.write(base + k, _saved(m, k))
        m.write(base + _SAVE_SLOTS, m.r)
        m.b[6] = (base + SAVE_FRAME_1968) & SHORT_MASK
        _return_via_p2(m)

    def _unsave(self, m: Machine) -> None:
        """*137 UNSAVE: restore what SAVE's frame selects (SP68 p.90).

        B6 goes back by 12 octal, the T-flags are cleared, and the return
        is through P2.  SP68 does not say what UNSAVE did with no frame on
        the B6-list: here the run stops, as SAVE's does when it is full
        (planner's call 27; reconstruction save-frame-1968).
        """
        self.reconstructions_used.add("save-frame-1968")
        first, _ = self.block(LISTB6)
        if m.b[6] < first + SAVE_FRAME_1968:
            self._fail("UNSAVE: the B6-list (*112) is empty")
            return
        base = (m.b[6] - SAVE_FRAME_1968) & SHORT_MASK
        select = m.read(base + _SAVE_SLOTS) & 0o777
        for k in range(len(_SAVE_ORDER)):
            if select >> k & 1:
                _restore(m, k, m.read(base + k))
        m.b[6] = base
        m.tflags = 0
        _return_via_p2(m)

    def _plot(self, m: Machine) -> None:
        """*170 PLOT: plot the printer hexad (B2) at position (B5) on the
        scope, add 1 to B5 and return to PF (SP68 p.95-96).

        `scope.character` draws it (reconstruction plot-character). B2
        and T4-T7, which PLOT need not preserve, are left alone.  On a
        machine without the scope (before 1963) nothing is drawn.
        """
        if m.rules.has_scope:
            self.reconstructions_used.add("plot-character")
            character(m.scope, m.b[2], m.b[5])
        m.b[5] = (m.b[5] + 1) & SHORT_MASK
        _return_via_pf(m)

    def _sample(self, m: Machine) -> None:
        """*171 SAMPLE: take a typed line (SP68 p.96; `sample.SampleLine`,
        reconstruction sample-input).

        Keys come from `Machine.keys`. With none left, the blue light
        comes on and *PAUSE* shows on an empty line; then
        `Machine.typewriter_prompt` is asked for a line, or, if the
        machine waits for keys, SAMPLE stops with
        `Halt.TYPEWRITER_WAIT` and CC at its entry, to run again when
        `Machine.type_keys` types more (planner's call 130). Otherwise
        the run stops: no line is typed.

        A carriage return or ``;`` ends the line: TEXT gets its hexads,
        B5 their number, the typewriter's paper the line in red, and the
        return is to PF, or to PF+1 with (B1) = 0, 1 or 2 for the
        commands H, F and C.
        """
        line = self.take_line(m)
        if line is None:
            return
        m.b[5] = len(line.hexads)
        if line.text in COMMANDS:
            m.b[1] = COMMANDS[line.text]
            m.b[0] = (m.b[7] + 1) & SHORT_MASK
        else:
            _return_via_pf(m)

    def take_line(self, m: Machine) -> SampleLine | None:
        """Take SAMPLE's line from the keys, as `_sample` says, and
        return it, or return None if SAMPLE waits for keys or has
        stopped the run.  The line is in TEXT, on the typewriter's paper
        and in the text echo; the registers are left alone.  1967
        GENIE's ACCEPT calls it too.
        """
        scope = self._scope(m)
        if self._line is None:
            self._line = SampleLine.begin(scope)
        line = self._line
        while True:
            if not m.keys:
                line.show(scope, pause=True)
                m.blue_light = True
                typed = (
                    None
                    if m.typewriter_prompt is None
                    else m.typewriter_prompt()
                )
                if typed is not None:
                    m.keys.extend(typed + "\n")
                    continue
                if m.typewriter_waits:
                    m.halt = Halt.TYPEWRITER_WAIT
                    return None
                m.blue_light = False
                self._line = None
                self._fail(f"SAMPLE: no typed line for {self.sample_for}")
                return None
            m.blue_light = False
            key = m.keys.popleft()
            if key in ENDS:
                break
            line.key(key)
            line.show(scope)
        self._end_line(m, line)
        return line

    @staticmethod
    def _scope(m: Machine) -> Scope:
        """Return M's scope, or one nobody sees on a machine without it."""
        return m.scope if m.rules.has_scope else Scope()

    def _end_line(self, m: Machine, line: SampleLine) -> None:
        """Finish SAMPLE's LINE: TEXT, the paper and the echo."""
        self._line = None
        line.show(self._scope(m))
        self.reconstructions_used.update({"sample-input", "plot-character"})
        m.load_words(self.text, text_words(line.hexads))
        m.typed.append((len(m.typewriter), line.text))
        m.scope.text(f"typed: {line.text}")

    def _check(self, m: Machine) -> None:
        """*20 CHECK, which no GENIE program here needs (planner's call 26)."""
        del m
        self._fail("CHECK not implemented")

    # ------------------------------------------------------------- XCWD

    @override
    def _xcwd(self, m: Machine) -> None:
        """*126 XCWD with the 1968 forms 1967 GENIE programs use.

        Besides `Spirel._xcwd`'s hexad print:

        - ``00000 3120 0000 00135`` activates STEX, as from the reader
          (SP68 p.25; EXAMPLE3 gives it by ``TSR *126``, 1967 p.68).  A
          second activation does nothing.
        - ``nnnnn 01yz rrrr fffff`` with y = 2 frees F's old array if STEX
          is active, and makes a block of n zeros with tag z, its codeword
          at F with R's bits in bits 28-39 and initial index 1 (SP68
          p.21).  ``nnnnn 02yz 0000 fffff`` is ``01yz 0002``.
        - ``nnnnn 1150 0000 fffff`` adds n zero words at the end of the
          block labelled at F (SP68 p.33), with STEX active.

        The zeros are made with tag z = 0, the only tag GENIE's programs
        give.  Any other control word, or 1150 before STEX is active,
        stops the run with ``GENIE: XCWD: ...`` (planner's call 13), as
        it is reached only from AP2 lines.
        """
        cw = m.a[7]
        n, wxyz, rest, f = _control_fields(cw)
        if cw == ACTIVATE_STEX:
            self.activate_stex()
            _return_via_pf(m)
        elif wxyz == 0o4010 and not rest:
            self.print_hexads(n, f)
            _return_via_pf(m)
        elif n and wxyz == 0o0120:  # 01yz, y = 2, z = 0: zeros
            self._zeros(m, n, rest, f)
        elif n and wxyz == 0o0220 and not rest:  # 02yz = 01yz 0002
            self._zeros(m, n, 0o0002, f)
        elif wxyz == 0o1150 and not rest and 0 < n < 0o40000 and m.mem[f]:
            if self._stex_active:
                self._append(m, n, f)
            else:
                self._fail(
                    "XCWD: 1150 lengthens a block only with STEX active"
                )
        else:
            self._fail(
                f"XCWD: the stand-in does not do control word {cw:018o}"
            )

    def _zeros(self, m: Machine, n: int, r: int, f: int) -> None:
        """Make a block of N zeros labelled at F, with R's codeword bits."""

        def made(m: Machine, first: int) -> None:
            if first == 0:
                self.no_room("READ")
                return
            m.load_words(first, [0] * n)
            # SP68 p.8: f = F - i with B-mods, F - i + 1 without; i = 1.
            address = first - 1 if r & 0o377 else first
            m.mem[f] = n << 39 | 1 << 27 | r << 15 | address

        if self._stex_active:
            self.call_stex(f, n, made)
        else:
            made(m, self.take(n))
            _return_via_pf(m)

    def _append(self, m: Machine, n: int, f: int) -> None:
        """XCWD ``1150`` with R empty: N zeros at the end of F's block.

        SP68 p.33: the new form of the block is made while the old one
        exists, and the old form is freed when the new one is complete.
        The new block is taken through STEX with `_scratch` as its
        codeword; its header is then made to refer to F, and, when F's
        codeword has the a-bit, the back-references of the blocks the
        copied codewords label to their new places.  The old block alone
        (not the blocks its codewords label) is freed through `_scratch`.
        """

        def made(m: Machine, first: int) -> None:
            if first == 0:
                self.no_room("INSERT")
                return
            old = m.mem[f]
            old_first, length = self.block(f)  # STEX may have moved it
            words = m.mem[old_first : old_first + length]
            tags = m.tags[old_first : old_first + length]
            m.load_words(first, [*words, *[0] * n], [*tags, *[0] * n])
            m.mem[first - 1] = f  # the back-reference
            if old & 1 << 26:
                for j, word in enumerate(words):
                    if word:
                        header = self.block(first + j)[0] - 1
                        m.mem[header] = first + j
            m.mem[old_first - 1] = self._scratch
            m.mem[self._scratch] = old & ~_ARRAY_BITS
            moved = (old + first - old_first) & SHORT_MASK
            m.mem[f] = (
                (length + n) << 39
                | old & ~(SHORT_MASK << 39) & ~SHORT_MASK
                | moved
            )
            self.call_stex(self._scratch, 0, lambda m, _: None)

        length = self.block(f)[1]
        self.call_stex(self._scratch, length + n, made)


def _set_up_hexads(m: Machine, base: int, word: int) -> None:
    """SETPM's mode 1: WORD's 9 hexads into the print matrix at BASE, at
    print position (B3), 1-108; add 9 to (B3).  The blank, 25, sets no
    bit, and positions outside 1-108 are lost (SP68 p.84-87).
    """
    position = m.b[3]
    if position >> 14:  # ones' complement: 77775 is -2
        position = -(position ^ SHORT_MASK)
    for k in range(9):
        code = word >> (48 - 6 * k) & 0o77
        column = position + k - 1
        if code == _BLANK_HEXAD or not 0 <= column < 108:
            continue
        bit = 107 - column
        address = base + 2 * code + (0 if bit >= 54 else 1)
        m.mem[address] |= 1 << (bit % 54)
    after = position + 9
    m.b[3] = after if after >= 0 else -after ^ SHORT_MASK

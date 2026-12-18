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

import importlib.resources
import math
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
    octal_word_frames,
)
from .era import Era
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
    "ACTIVATE_STEX",
    "B6_LIST",
    "EXECUTE_BY_NAME",
    "FIRST_BLOCK",
    "GENIE_ACCUMULATOR",
    "GENIE_FREE",
    "SPIREL_ENTRY",
    "SPIREL_STOP",
    "STEX_PROGRAM",
    "STORAGE_POINTER",
    "ST_SIZE",
    "SYMBOL_TABLE",
    "TABLE_LENGTH",
    "VALUE_TABLE",
    "GenieSpirel1964",
    "Spirel",
    "codeword",
    "name_word",
    "run_tape",
]

STORAGE_POINTER = 0o100
"""TAKE keeps the address of the first inactive word here (SPIREL VII-5)."""

FIRST_BLOCK = 0o300
"""First address for blocks labelled by codewords (SPIREL III.1)."""

B6_LIST = 0o17600
"""Initial setting of B6, the push-down list pointer (SPIREL III.2)."""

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

_CASE_SHIFTS = (FLEX_LOWER_CASE, FLEX_UPPER_CASE)  # BMO Table 1
# The STEX transcription is shipped as package data, so that an installed
# package can run GENIE programs; tests check that it is a byte-for-byte
# copy of programs/spirel-154-stex.ap1, the transcription's home.
_STEX_SOURCE = "spirel-154-stex.ap1"
_NAME_BITS = ((1 << 30) - 1) << 24  # bits 1-30 of a name word
_LINE_WORDS = 12  # words per line of hexad print: 108 characters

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
        (*227) and HISTO (*225) use it.

        The control word ``nnnnn 4010 0000 fffff`` prints n words from f as
        hexads, as `print_hexads` does (SP64 p.20-21).  Anything else
        raises.
        """
        cw = m.a[7]
        n = cw >> 39 & SHORT_MASK
        wxyz = cw >> 27 & 0o7777
        rest = cw >> 15 & 0o7777
        f = cw & SHORT_MASK
        if wxyz == 0o4010 and not rest:
            self.print_hexads(n, f)
            _return_via_pf(m)
            return
        if wxyz >> 3 != 0o22 or rest:
            msg = f"XCWD stand-in cannot do control word {cw:018o}"
            raise NotImplementedError(msg)
        first = self.take(n)
        m.load_words(first, [0] * n, [wxyz & 7] * n)
        m.mem[f] = codeword(n, first - 1, index=1, modifiers=("B1",))
        _return_via_pf(m)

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

    def call(self, number: int, steps: int = 100_000) -> Halt:
        """Run ``TSR *number`` and stop when the program returns.

        Registers and memory are set up by the caller beforehand.

        Returns
        -------
        Halt
            `Halt.HTR` when the program returned normally.
        """
        m = self.machine
        start = self._call_stub()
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


def _package_data(name: str) -> str:
    """Return the text of file NAME in the package's ``data`` folder."""
    return (importlib.resources.files(__package__) / "data" / name).read_text()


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


class GenieSpirel1964(Spirel):
    """The SPIREL layout GENIE programs of 1964 run under.

    It adds to `Spirel` the Symbol Table and Value Table (1964 p.9, p.52),
    loading by name with SXREF-style linking (p.49-51), STEX from
    ``programs/spirel-154-stex.ap1`` (shipped as the package data file
    ``r1_emulator/data/spirel-154-stex.ap1``) activated as *135 (SP64
    p.40), and the reader at 20 that executes a run tape (p.57).  The
    Python stand-ins of this layout are named in the `stand_ins_named`
    attribute and returned by `stand_in_names`.

    Parameters
    ----------
    machine
        Machine to set up; the 8K machine of 1963 if `None`.
    """

    _stex_active = False

    def __init__(self, machine: Machine | None = None) -> None:
        super().__init__(
            machine if machine is not None else Machine(era=Era.Y1963)
        )
        self.run_tape_stop = 0
        """Reader position of the last control word the reader at 20 read."""
        m = self.machine
        self.stand_ins_named: dict[str, str] = {
            "20": "reader: SPIREL's control-word reader (1964 p.57)",
            "*126": "XCWD: vector creation and hexad print (SP64 p.20-21)",
            "*135": "TAKE, until STEX replaces it (SP64 p.40)",
            "*136": "SAVE (SP64 VII-6)",
            "*137": "UNSAVE (SP64 VII-6)",
            "loader": "SPIREL's symbolic load and SXREF *173 (1964 p.49-51)",
        }
        """Python stand-ins of the layout, by program, with a description."""
        for table in (SYMBOL_TABLE, VALUE_TABLE):
            m.mem[table] = codeword(ST_SIZE, self.take(ST_SIZE))
        m.mem[TABLE_LENGTH] = 0
        self.load_words(
            STEX_PROGRAM,
            assemble(_package_data(_STEX_SOURCE)).block(),
        )
        self._stub = self.take(2)
        m.mem[SPIREL_STOP] = isa.encode(
            setu=0, op=0, aux=0, im=0, ia=0, bm=0, m=SPIREL_ENTRY
        )
        m.native[SPIREL_ENTRY] = self._read_run_tape

    # ------------------------------------------------------------ storage

    @override
    def take(self, length: int) -> int:
        """Allocate ``length`` words as `Spirel.take` does.

        Raises
        ------
        RuntimeError
            After `activate_stex`: TAKE is discarded and STEX owns (100).
        """
        if self._stex_active:
            msg = "TAKE was discarded when STEX was activated; call *135"
            raise RuntimeError(msg)
        return super().take(length)

    @override
    def _call_stub(self) -> int:
        return self._stub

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
            if index >= ST_SIZE:
                msg = f"more than {ST_SIZE} external names (1964 p.38)"
                raise ValueError(msg)
            m.mem[self.block(SYMBOL_TABLE)[0] + index] = key
            m.mem[self.block(VALUE_TABLE)[0] + index] = 0
            m.mem[TABLE_LENGTH] = index + 1
        return self.block(VALUE_TABLE)[0] + index

    def define(self, name: str) -> int:
        """Return the VT address of ``name``, making an entry of 0 if new."""
        return self._define(name_word(name))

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
            than 64 external names (1964 p.38).
        """
        first = self.take(len(words))
        self.machine.load_words(first, words)
        address = self.define(name) if fixed is None else fixed
        self.machine.mem[address] = codeword(len(words), first)
        for start, count in refs:
            self.link(first + start - 1, count)
        return first

    def link(self, first: int, count: int) -> None:
        """Link ``count`` reference words from address ``first`` (SXREF).

        The address field of each becomes the VT address of the name in its
        bits 1-30; the ``*`` bit is kept (1964 p.49-51).
        """
        mem = self.machine.mem
        for addr in range(first, first + count):
            word = mem[addr]
            vt = self._define(word & _NAME_BITS)
            mem[addr] = word & WORD_MASK & ~SHORT_MASK | vt

    # ------------------------------------------------------------- STEX

    def activate_stex(self) -> None:
        """Do what the control word ``ACTIVATE_STEX`` does (SP64 p.40).

        STEX takes over the free words from the first one to the B6 list,
        as `tests/library_test.py` sets it up, and *135 becomes the
        program at *154.  TAKE is discarded.  A second activation does
        nothing.
        """
        if self._stex_active:
            return
        m = self.machine
        vector = self.take(6)
        m.mem[0o125] = codeword(6, vector)
        m.mem[vector] = vector + 1
        first = m.mem[STORAGE_POINTER] & SHORT_MASK
        n = B6_LIST - first
        m.mem[STORAGE_POINTER] = n << 39 | first
        m.mem[first] = n << 39
        m.mem[0o101] = first
        m.mem[0o102] = B6_LIST
        m.mem[0o135] = m.mem[STEX_PROGRAM]
        self._stex_active = True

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

        The keys are ``"20"``, ``"*126"``, ``"*135"``, ``"*136"``,
        ``"*137"`` and ``"loader"``.
        """
        return dict(self.stand_ins_named)

    # ----------------------------------------------- the reader at 20

    def _fail(self, message: str) -> None:
        self.machine.halt = Halt.HANG
        self.machine.halt_detail = f"GENIE: {message}"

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
        """Read control words and act on them, as the reader at 20 (p.57).

        After each CR it reads 18 octal digits.  ``ACTIVATE_STEX``
        activates STEX; ``EXECUTE_BY_NAME`` reads a CR and 5 hexads and
        runs the named program with T7 = 0 and PF = 20, so that it returns
        here.  A null word, an empty reader, or the first frame that does
        not start a control word stops at 21 with HTR, where CONTINUE
        resumes at 20 (planner's calls 13 and 18).
        """
        while True:
            self.run_tape_stop = m.reader.pos
            frame = self._next_frame()
            if frame != FLEX_CR:
                m.b[0] = SPIREL_STOP  # empty, or not a control word
                return
            control = 0
            for _ in range(18):
                digit = self._next_frame()
                if digit is None or digit > 7:
                    self._fail("run tape: bad control word")
                    return
                control = control << 3 | digit
            if control == 0:
                m.b[0] = SPIREL_STOP
                return
            if control == ACTIVATE_STEX:
                self.activate_stex()
            elif control == EXECUTE_BY_NAME:
                self._execute_named(m)
                return
            else:
                self._fail(f"run tape: unknown control word {control:018o}")
                return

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
        m.b[7] = SPIREL_ENTRY
        m.b[0] = self.block(vt)[0]

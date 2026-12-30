"""The Rice R1 central processor.

Primary sources:

* "Rice University Computer: Basic Machine Operation", January 1962
  (CHM 102726213), sections IV-XII.  Cited below as BMO.
* "Assembly Language", Programming Systems manual set, November 1966
  revision (CHM 102726215-05-04).  Cited below as AL68.  It documents
  orders added after 1962 (store option 2, DBL, T-flags, LTi, TFU, Class 7).

Where the documents are silent, the behaviour chosen here is marked
``INFERRED`` and listed in docs/isa.md.
"""

from __future__ import annotations

import contextlib
from collections import deque
from dataclasses import dataclass, field
from enum import Enum, IntEnum
from typing import TYPE_CHECKING, NoReturn

from . import isa
from .devices import (
    MagTape,
    Printer,
    TapeError,
    TapePunch,
    TapeReader,
    TapeWord,
)
from .era import Era, EraRules
from .scope import Scope

if TYPE_CHECKING:
    from collections.abc import Callable

from .word import (
    ADDR24_MASK,
    EXP_BITS,
    EXP_MASK,
    MAG_BITS,
    MAG_MASK,
    MANT_BITS,
    MANT_MASK,
    SHORT_BITS,
    SHORT_MASK,
    WORD_BITS,
    WORD_MASK,
    exponent,
    field_mask,
    make_word,
    mant_sign,
    mantissa,
    oc_add,
    oc_from_int,
    oc_is_zero,
    oc_neg,
    oc_to_int,
    short_to_word,
)

MEMORY_SIZE = 0o100000
SPECIAL_BASE = 0o77770
SL, IL, ML, TL, P2, X, TT, FT = range(0o77770, 0o100000)

# Positions of individual lights: light #1 is the high-order bit (BMO IX-1).


def light(n: int) -> int:
    """Return the bit for light number ``n`` of a 15-bit light register."""
    return 1 << (SHORT_BITS - n)


IL_TAG = {1: light(1), 2: light(2), 3: light(3)}
IL_MOV = light(4)
IL_EOV = light(5)
IL_DIVCHK = light(6)
IL_TAPE_ERROR = light(7)
ML_NOROUND = light(1)
ML_REPEAT = light(2)
ML_TRAP = light(3)
ML_NOTAG = light(4)

LOAD_ORDER = 0o00_60020_00_0000_00000  # BMO XII-5
TRAP_ORDER = 0o01_01000_00_4400_00000  # BMO IX-4, address added at trap time


class Switch(Enum):
    """Position of a three-position console toggle switch (BMO XII-3)."""

    UP = "up"
    NEUTRAL = "neutral"
    DOWN = "down"


class Field(IntEnum):
    """A field of the instruction cycle, in order of execution (BMO XII-6).

    BMO numbers them F0 (FETCH), F1 (SETU), F4 (SETS), F2 (OPN) and
    F3 (AUX); the values here are the order the console lights show.
    """

    FETCH = 0
    SETU = 1
    SETS = 2
    OPN = 3
    AUX = 4


# The fields as plain names, for the cycle's inner loop.
_FETCH, _SETU, _SETS, _OPN, _AUX = Field


class Halt(Enum):
    """Why the machine stopped (or `RUNNING` if it has not)."""

    RUNNING = "running"
    HTR = "halt and transfer"
    HANG = "hang up (unassigned order)"
    TAPE_EMPTY = "paper tape reader empty"
    READER_WAIT = "waiting for paper tape"
    TRAP_HALT = "trap halt"
    INDIRECT_LOOP = "indirect address loop"
    UNIMPLEMENTED = "unimplemented order"
    STEP_LIMIT = "step limit"
    FIELD_STOP = "stopped at field switch"
    TYPEWRITER_WAIT = "waiting for the typewriter"


class _AbortError(Exception):
    """Raised inside an instruction to stop it (halt or trap)."""


@dataclass
class Machine:
    """The R1 central processor, memory and peripherals.

    Registers follow BMO VI: ``a`` holds the A-series registers
    Z U R S T4-T7 (addresses 0-7), ``b`` the B-series registers
    CC B1-B6 PF, and ``special`` the 15-bit registers at 77770-77777.
    """

    mem: list[int] = field(default_factory=lambda: [0] * MEMORY_SIZE)
    tags: list[int] = field(default_factory=lambda: [0] * MEMORY_SIZE)
    a: list[int] = field(
        default_factory=lambda: [0] * 8
    )  # Z U R S T4 T5 T6 T7
    b: list[int] = field(default_factory=lambda: [0] * 8)  # CC B1..B6 PF
    special: list[int] = field(
        default_factory=lambda: [0] * 8
    )  # SL IL ML TL P2 X TT FT
    i: int = 0
    atr: int = 0
    ctr: int = 0
    tflags: int = 0  # bit 0 = T4 ... bit 3 = T7
    halt: Halt = Halt.HTR
    halt_detail: str = ""
    repeat_active: bool = False
    continue_switch: Switch = Switch.NEUTRAL  # DOWN ignores HTR halts
    # Trap switch (BMO XII-7): DOWN transfers at once; NEUTRAL halts with
    # the trapping light and one trap light on until `press_trap`.  UP
    # behaves like NEUTRAL (INFERRED: no source describes it).
    trap_switch: Switch = Switch.DOWN
    trap_point: int = 0  # 0 none, else the trap light 1-4 (BMO XII-8)
    bell: int = 0  # rings so far (continue switch up); the page plays it
    # Field control (BMO XII-6/7): a switch per field, all down for
    # automatic running; the field to execute next, and the one executing
    # while `step_field` runs it (None otherwise).
    field_switches: list[Switch] = field(
        default_factory=lambda: [Switch.DOWN] * len(Field)
    )
    primed: Field = Field.FETCH
    executing: Field | None = None
    # Console toggles force light bits on or off (BMO IX-6, XII-3); masks
    # for SL IL ML TL, zero while every toggle is neutral.
    forced_on: list[int] = field(default_factory=lambda: [0] * 4)
    forced_off: list[int] = field(default_factory=lambda: [0] * 4)
    reader: TapeReader = field(default_factory=TapeReader)
    # With the reader empty, wait for tape (`Halt.READER_WAIT`, resumed by
    # `place_tape`) instead of stopping with `Halt.TAPE_EMPTY`.  INFERRED:
    # no source says what the machine does at an empty reader.
    reader_waits: bool = False
    punch: TapePunch = field(default_factory=TapePunch)
    printer: Printer = field(default_factory=Printer)
    mag_tapes: dict[int, MagTape] = field(default_factory=dict)
    typewriter: list[str] = field(default_factory=list)
    # Lines typed at the console typewriter, which it prints in red: each
    # with the number of `typewriter` entries printed before it (planner's
    # call 131).
    typed: list[tuple[int, str]] = field(default_factory=list)
    # Keys typed at the console typewriter, not yet taken by SAMPLE; a
    # line ends with "\n", the carriage return (planner's call 127).
    keys: deque[str] = field(default_factory=deque)
    # The typewriter's blue light: on while SAMPLE is ready for a key
    # (SP68 p.50, p.96; planner's call 130).
    blue_light: bool = False
    # Asked for a line when SAMPLE finds no keys (the terminal); `None`
    # for none, or if there is no more.
    typewriter_prompt: Callable[[], str | None] | None = None
    # With no keys and no line from `typewriter_prompt`, wait for keys
    # (`Halt.TYPEWRITER_WAIT`, resumed by `type_keys`), as the panel does,
    # instead of stopping the run.
    typewriter_waits: bool = False
    scope: Scope = field(default_factory=Scope)
    steps: int = 0
    trace: list[str] | None = None
    # The machine as it was in this era (see era.py); None is the most
    # compatible superset.  A plain year is accepted if it is an Era.
    era: Era | None = None
    # Routines written in Python that stand in for R1 code not available
    # (for example parts of the SPIREL system, see spirel.py).  When control
    # reaches one of these addresses the function is called instead of
    # fetching an order; it must leave CC where the routine would return.
    native: dict[int, Callable[[Machine], None]] = field(default_factory=dict)

    # internal per-instruction state
    _pending_target: int | None = None
    _pending_trap: int | None = None
    _repeat_exit: bool = False
    _s_from_memory_tag: int | None = None
    _orig_i: int = 0
    _next_from_u: bool = False
    _in_order: bool = False  # an order has begun and not yet ended
    _rules: EraRules = field(default_factory=EraRules)

    def __post_init__(self) -> None:
        if self.era is not None:
            self.era = Era(self.era)  # ValueError for a year with no era
        self.scope.clock = lambda: self.steps

    @property
    def rules(self) -> EraRules:
        """The rules of `era` (see era.py), kept in step if it changes."""
        if self._rules.era != self.era:
            self._rules = EraRules(None if self.era is None else Era(self.era))
        return self._rules

    # ------------------------------------------------------------ registers

    @property
    def u(self) -> int:
        return self.a[1]

    @u.setter
    def u(self, value: int) -> None:
        self.a[1] = value & WORD_MASK

    @property
    def r(self) -> int:
        return self.a[2]

    @r.setter
    def r(self, value: int) -> None:
        self.a[2] = value & WORD_MASK

    @property
    def s(self) -> int:
        return self.a[3]

    @s.setter
    def s(self, value: int) -> None:
        self.a[3] = value & WORD_MASK

    @property
    def cc(self) -> int:
        return self.b[0]

    def set_cc(self, value: int) -> None:
        """Change CC other than by the fetch increment; old CC goes to P2."""
        self.special[P2 - SPECIAL_BASE] = self.b[0]
        self.b[0] = value & SHORT_MASK

    def lights(self, reg: int) -> int:
        return self.special[reg - SPECIAL_BASE]

    def set_lights(self, reg: int, value: int) -> None:
        idx = reg - SPECIAL_BASE
        value &= SHORT_MASK
        if idx < 4:
            on, off = self.forced_on[idx], self.forced_off[idx]
            value = (value & ~(on | off)) | on
        self.special[idx] = value

    def set_toggle(self, reg: int, n: int, pos: Switch) -> None:
        """Set toggle ``n`` (1-15) of light register ``reg`` (SL..TL).

        Only when a toggle is neutral can the program change its light
        (BMO IX-6, XII-3); UP forces the light on and DOWN forces it off.
        The change is applied to the light at once.
        """
        idx = reg - SPECIAL_BASE
        bit = light(n)
        self.forced_on[idx] &= ~bit
        self.forced_off[idx] &= ~bit
        if pos is Switch.UP:
            self.forced_on[idx] |= bit
        elif pos is Switch.DOWN:
            self.forced_off[idx] |= bit
        self.set_lights(reg, self.special[idx])

    def toggle(self, reg: int, n: int) -> Switch:
        """Return the position of toggle ``n`` of light register ``reg``."""
        idx = reg - SPECIAL_BASE
        bit = light(n)
        if self.forced_on[idx] & bit:
            return Switch.UP
        if self.forced_off[idx] & bit:
            return Switch.DOWN
        return Switch.NEUTRAL

    def light_on(self, reg: int, mask: int) -> bool:
        return bool(self.lights(reg) & mask)

    def turn_on(self, reg: int, mask: int) -> None:
        self.set_lights(reg, self.lights(reg) | mask)

    def turn_off(self, reg: int, mask: int) -> None:
        self.set_lights(reg, self.lights(reg) & ~mask)

    def tflag(self, reg: int) -> bool:
        return 4 <= reg <= 7 and bool(self.tflags >> (reg - 4) & 1)

    # ------------------------------------------------------------ memory

    def _special_index(self, addr: int) -> int | None:
        """Index into `special` of the register at ``addr``, if it is one.

        Before 1962 X and P2 swap addresses and 77777 is memory (era.py).
        """
        if addr < SPECIAL_BASE:
            return None
        idx = addr - SPECIAL_BASE
        if idx == FT - SPECIAL_BASE and self.rules.ft_is_memory:
            return None
        if idx in (P2 - SPECIAL_BASE, X - SPECIAL_BASE) and (
            self.rules.x_p2_swapped
        ):
            return idx ^ 1
        return idx

    def is_memory(self, addr: int) -> bool:
        """Whether ``addr`` is a memory word (with tags), not a register."""
        return addr >= 8 and self._special_index(addr) is None

    def _check_memory(self, addr: int) -> None:
        """Hang on an address the era's machine has no memory for.

        INFERRED: no source says what an 8K R1 did with a larger address.
        """
        if addr > self.rules.memory_top and addr < SPECIAL_BASE:
            self._hang(
                f"no memory at {addr:05o} "
                f"(top {self.rules.memory_top:05o} in {self.era:d})"
            )

    def read(self, addr: int) -> int:
        """Read a location without tag side effects.

        An address the era's machine has no memory for hangs it: `halt`
        becomes HANG and the order is abandoned.
        """
        addr &= SHORT_MASK
        if addr < 8:
            return 0 if addr == 0 else self.a[addr]
        idx = self._special_index(addr)
        if idx is not None:
            return short_to_word(self.special[idx])
        self._check_memory(addr)
        return self.mem[addr]

    def write(self, addr: int, value: int, tag: int = 0) -> None:
        addr &= SHORT_MASK
        value &= WORD_MASK
        if addr < 8:
            if addr:
                self.a[addr] = value
            return
        idx = self._special_index(addr)
        if idx is not None:
            if idx < 4:  # SL IL ML TL: logical OR (BMO IX-6)
                self.set_lights(
                    SPECIAL_BASE + idx, self.special[idx] | value & SHORT_MASK
                )
            else:
                self.special[idx] = value & SHORT_MASK
            return
        self._check_memory(addr)
        self.mem[addr] = value
        self.tags[addr] = tag & 3

    def load_words(
        self, origin: int, words: list[int], tags: list[int] | None = None
    ) -> None:
        for k, w in enumerate(words):
            self.mem[origin + k] = w & WORD_MASK
            self.tags[origin + k] = tags[k] if tags else 0

    # ------------------------------------------------------------ console

    def load_paper_tape(self) -> None:
        """Press the console LOAD PAPER TAPE switch (BMO XII-5).

        U, I and CC are cleared, the read order 60020 is put in I, and "an
        execution sequence is started in OPN": the order is primed at OPN
        and carried on, as `run` would, to the end of AUX.
        """
        self.prime(Field.OPN)
        self.u = 0
        self.b[0] = 0
        self.i = LOAD_ORDER
        self.ctr = 0  # I's control tag, cleared with I (INFERRED)
        self.halt = Halt.RUNNING
        self._begin_order()
        self._finish_order()

    def _take_next_from_u(self) -> None:
        """After a read order with ERM (e.g. the LOAD order 60020), the next
        instruction is brought to I from U and obeyed in repeat mode with
        (CC) = 1 (BMO XII-5).  Treated as a property of the order, not of
        the console switch, because the 11-27-61 adder tape ends with a
        stored 60020 that reads the next tape.  INFERRED.
        """
        self._next_from_u = False
        self.i = self.u
        self.ctr = 0
        self.b[0] = 1
        self.repeat_active = self.light_on(ML, ML_REPEAT)

    @property
    def low_paper_tape(self) -> bool:
        """The reader ran out in the middle of an order (INFERRED)."""
        return self.halt is Halt.READER_WAIT

    @property
    def continue_light(self) -> bool:
        """The console continue light: an HTR halt whose transfer waits
        for CONTINUE (BMO XII-7).
        """
        return self.halt is Halt.HTR and self._pending_target is not None

    def place_tape(self, frames: list[int]) -> None:
        """Put tape in the reader behind what is left.

        If the machine is waiting for tape, the waiting order carries on
        from its OPN (the partial word is still in U and R) through AUX,
        as `press_continue` finishes an order.  The caller then runs.
        """
        self.reader.append(frames)
        if self.halt is not Halt.READER_WAIT:
            return
        self.halt = Halt.RUNNING
        self._finish_order()

    def type_keys(self, text: str) -> None:
        """Type TEXT at the console typewriter.

        If SAMPLE is waiting for keys (`Halt.TYPEWRITER_WAIT`), the
        machine runs again from SAMPLE's entry, which CC still holds, as
        `place_tape` resumes a waiting order.  The caller then runs.
        """
        self.keys.extend(text)
        if self.halt is Halt.TYPEWRITER_WAIT:
            self.halt = Halt.RUNNING

    def start(self, address: int) -> None:
        """Start a new order at ``address``: FETCH is primed."""
        self.prime(Field.FETCH)
        self.b[0] = address & SHORT_MASK
        self.halt = Halt.RUNNING

    def press_continue(self) -> None:
        """Continue after an HTR halt: (M) -> CC, then finish the order.

        After any other stop the machine runs on from the primed field.
        While the reader waits for tape it does nothing: `place_tape`
        resumes the waiting order.
        """
        if self.halt is Halt.READER_WAIT:
            return
        self.trap_point = 0
        if self.halt is not Halt.HTR or self._pending_target is None:
            self.halt = Halt.RUNNING
            return
        target = self._pending_target
        self._pending_target = None
        self.halt = Halt.RUNNING
        self.set_cc(target)
        self._finish_order()

    def press_trap(self) -> None:
        """Press the console TRAP button (BMO XII-7).

        After a trap halt this lets calculation proceed: the pending trap
        transfer is taken at the next fetch.  Does nothing otherwise.
        """
        if self.halt is Halt.TRAP_HALT:
            self.halt = Halt.RUNNING
            self.trap_point = 0

    def reset(self) -> None:
        """Press the console RESET switch (BMO XII-5): turn off all control
        flip-flops and stop.  Registers, lights and memory are untouched.
        FETCH is primed, so CONTINUE afterwards resumes at CC (INFERRED).
        """
        self.prime(Field.FETCH)
        self._pending_trap = None
        self.repeat_active = False
        self.trap_point = 0
        self.halt = Halt.HTR

    def prime(self, field: Field) -> None:
        """Prime ``field``: raise its switch and return it to neutral.

        There is only ever one primed field, so priming abandons the rest
        of the cycle in progress; the registers keep whatever the completed
        fields left in them.  The next field executed begins an order (it
        counts in `steps`).  A halt and transfer waiting for CONTINUE, or a
        read waiting for tape, is abandoned with the cycle: the machine is
        left stopped (`Halt.HTR`).  The I a double-length order (DBL)
        goes back to is the one SETU last saw, so after priming SETS or OPN
        by hand it may be an older order's.  INFERRED (no source describes
        priming mid-cycle).
        """
        self.primed = field
        self._in_order = False
        self._pending_target = None
        self._next_from_u = False
        if self.halt is Halt.READER_WAIT:
            self.halt = Halt.HTR

    def run(self, max_steps: int = 1_000_000) -> Halt:
        """Run until the machine halts.  Use start(), press_continue() or
        load_paper_tape() to set it running first.

        With every field switch down, orders run whole (`step`).  Otherwise
        the cycle runs a field at a time and stops (`Halt.FIELD_STOP`) with
        the field primed when it reaches one whose switch is not down
        (BMO XII-7).  ``max_steps`` counts orders begun either way.
        """
        if any(s is not Switch.DOWN for s in self.field_switches):
            return self._run_fields(max_steps)
        n = 0
        while self.halt is Halt.RUNNING:
            if n >= max_steps:
                self.halt = Halt.STEP_LIMIT
                break
            self.step()
            n += 1
        return self.halt

    def _run_fields(self, max_steps: int) -> Halt:
        n = 0
        while self.halt is Halt.RUNNING:
            if self.field_switches[self.primed] is not Switch.DOWN:
                self.halt = Halt.FIELD_STOP
                break
            if not self._in_order:
                if n >= max_steps:
                    self.halt = Halt.STEP_LIMIT
                    break
                n += 1
            self.step_field()
        return self.halt

    def _finish_order(self) -> None:
        """Carry the order in progress on to its end, as `run` would."""
        while self._in_order and self.halt is Halt.RUNNING:
            if self.field_switches[self.primed] is not Switch.DOWN:
                self.halt = Halt.FIELD_STOP
                return
            self.step_field()

    # ------------------------------------------------------------ cycle
    #
    # One method per field (BMO VII-1/2, XII-6).  Each executes its field,
    # then primes the next one and returns True, or ends the order: it
    # primes the field the next order starts at and returns False.  An
    # order abandoned by _AbortError (a hang, an arithmetic tag trap, an
    # empty reader...) ends with FETCH primed; a read waiting for tape
    # leaves OPN primed so that `place_tape` re-enters it; an HTR halt
    # leaves AUX primed for `press_continue`.

    def _begin_order(self) -> None:
        self.steps += 1
        self._repeat_exit = False
        self._in_order = True

    def _abandon(self) -> bool:
        self._in_order = False
        self.primed = _FETCH
        return False

    def step(self) -> None:
        """Execute one order: the primed field (normally FETCH, or SETU
        when repeat mode carries on) through AUX.

        Does nothing while halted on an HTR with the continue light on:
        only CONTINUE completes that order (BMO XII-7).  INFERRED.
        """
        if self._pending_target is not None and self.halt is Halt.HTR:
            return
        if not self._in_order:  # _begin_order, inline for speed
            self.steps += 1
            self._repeat_exit = False
            self._in_order = True
        primed = self.primed
        if primed is _FETCH:
            if not self._fetch_field():
                return
            primed = _SETU
        if primed is _SETU:
            if not self._setu_field():
                return
            primed = _SETS
        if primed is _SETS:
            if not self._sets_field():
                return
            primed = _OPN
        if primed is _OPN and not self._opn_field():
            return
        self._aux_field()

    def step_field(self) -> None:
        """Execute the primed field and prime the next: the field's push
        button, or its switch depressed (BMO XII-6/7).

        Does nothing while halted on an HTR with the continue light on, as
        `step` (INFERRED).
        """
        if self._pending_target is not None and self.halt is Halt.HTR:
            return
        if not self._in_order:
            self._begin_order()
        primed = self.executing = self.primed
        try:
            if primed is _FETCH:
                self._fetch_field()
            elif primed is _SETU:
                self._setu_field()
            elif primed is _SETS:
                self._sets_field()
            elif primed is _OPN:
                self._opn_field()
            else:
                self._aux_field()
        finally:
            self.executing = None

    def _fetch_field(self) -> bool:
        """FETCH (F0): bring the next order to I and advance CC.

        A pending trap transfer is fetched instead, and a native stand-in
        runs here as the whole order.  In repeat mode I is obeyed again
        without a fetch, as it always has been by `step` (INFERRED for a
        FETCH primed by hand).
        """
        if (
            self._pending_trap is None
            and not self.repeat_active
            and self.cc in self.native
        ):
            with contextlib.suppress(_AbortError):
                self.native[self.cc](self)
            self._in_order = False
            return False
        if self._pending_trap is not None:
            self.i = TRAP_ORDER | self._pending_trap
            self._pending_trap = None
        elif not (self.repeat_active and self.light_on(ML, ML_REPEAT)):
            self.repeat_active = False
            try:
                self.i = self.read(self.cc)
            except _AbortError:
                return self._abandon()
            self.ctr = self.tags[self.cc] if self.is_memory(self.cc) else 0
            self.b[0] = (self.b[0] + 1) & SHORT_MASK
            if self.light_on(ML, ML_REPEAT):
                self.repeat_active = True
            if self.trace is not None:
                addr = (self.cc - 1) & SHORT_MASK
                self.trace.append(f"{addr:05o}  {isa.disassemble(self.i)}")
            # Trap point 1: control tag after fetching I (TL 4-6).
            if self.ctr and self._trap_enabled(light(3 + self.ctr)):
                self._trap(0o10 + self.ctr, 1)
                return self._abandon()
        self.primed = _SETU
        return True

    def _sets_field(self) -> bool:
        try:
            self._sets()
        except _AbortError:
            return self._abandon()
        # Trap point 2: arithmetic tag after SETS, before OPN (TL 1-3).
        # "Arithmetic tag trapping takes place on the basis of the bits in
        # ATR" (BMO IX-7), not only when S has just come from memory; the
        # 11/15/64 TAG TEST depends on this.
        tag = self.atr
        if tag and self._trap_enabled(light(tag)):
            self._trap(0o14 + tag, 2)
            return self._abandon()
        self.primed = _OPN
        return True

    def _trap_enabled(self, tl_mask: int) -> bool:
        return self.light_on(ML, ML_TRAP) and self.light_on(TL, tl_mask)

    def _status_trap(self) -> bool:
        if not self.light_on(ML, ML_TRAP):
            return False
        tl = self.lights(TL)
        sign = mant_sign(self.u)
        return bool(
            (tl & light(10) and not sign)
            or (tl & light(11) and sign)
            or (tl & light(12) and self.light_on(IL, IL_MOV))
            or (tl & light(13) and self.light_on(IL, IL_EOV))
        )

    def _trap(self, address: int, point: int) -> None:
        self.turn_off(ML, ML_TRAP)
        self._pending_trap = address
        if self.trap_switch is not Switch.DOWN:
            self.halt = Halt.TRAP_HALT
            self.trap_point = point

    def _hang(self, why: str) -> NoReturn:
        self.halt = Halt.HANG
        self.halt_detail = why
        raise _AbortError

    # ---------------------------------------------------- fields 1 and 4

    def _setu_field(self) -> bool:
        """SETU (F1): set U from the register the SETU field names."""
        self._orig_i = self.i
        f = isa.decode(self.i)
        try:
            if not f.setu_if & 4 and f.setu_f == 0 and f.setu_if & 2:
                # |Z| and -|Z| give the integers +1 and -1 (AL68 p.21).
                self.u = oc_from_int(-1 if f.setu_if & 1 else 1, MANT_BITS)
            else:
                if f.setu_if & 4:
                    value = short_to_word(self.b[f.setu_f])
                elif self.tflag(f.setu_f):
                    value = self.read(
                        self._resolve24(self.a[f.setu_f])
                    )  # INFERRED
                else:
                    value = self.read(f.setu_f)
                self.u = self._inflect(value, f.setu_if & 2, f.setu_if & 1)
        except _AbortError:
            return self._abandon()
        self.primed = _SETS
        return True

    @staticmethod
    def _inflect(value: int, absolute: int, negate: int) -> int:
        """Apply |.| and - to the mantissa (the exponent is unchanged)."""
        if absolute and mant_sign(value):
            value ^= MANT_MASK
        if negate:
            value ^= MANT_MASK
        return value

    def _indirect_word(self, addr: int) -> int:
        """Return the 24 address bits of an indirect word.  A special register
        gives its plain 15 bits, not the sign-extended word an ordinary
        fetch sees: the MT System's ``TRA @*P2`` returns (1968) need this
        for P2 >= 40000.  INFERRED.
        """
        idx = self._special_index(addr)
        if idx is not None:
            return self.special[idx]
        return self.read(addr) & ADDR24_MASK

    def _resolve(self, ia: int, bm: int, m: int) -> int:
        """Field 4 address formation (BMO VII-5)."""
        for _ in range(100_000):
            for bit, reg in zip(range(7, -1, -1), isa.BM_REG, strict=True):
                if bm >> bit & 1:
                    m = oc_add(m, self.b[reg], SHORT_BITS)
            if not ia:
                return m
            ind = self._indirect_word(m)
            ia, bm, m = ind >> 23, (ind >> 15) & 0o377, ind & SHORT_MASK
        self.halt = Halt.INDIRECT_LOOP
        raise _AbortError

    def _resolve24(self, word: int) -> int:
        w = word & ADDR24_MASK
        return self._resolve(w >> 23, (w >> 15) & 0o377, w & SHORT_MASK)

    def _sets(self) -> None:
        f = isa.decode(self.i)
        m = f.m
        ia, bm = f.ia, f.bm
        # Each B addition and each indirect step rewrites the last 24 bits
        # of I; in repeat mode the modified I is what gets obeyed next time.
        for _ in range(100_000):
            for bit, reg in zip(range(7, -1, -1), isa.BM_REG, strict=True):
                if bm >> bit & 1:
                    m = oc_add(m, self.b[reg], SHORT_BITS)
            self.i = (self.i & ~SHORT_MASK) | m
            if not ia:
                break
            ind = self._indirect_word(m)
            self.i = (self.i & ~ADDR24_MASK) | ind
            ia, bm, m = ind >> 23, (ind >> 15) & 0o377, ind & SHORT_MASK
        else:
            self.halt = Halt.INDIRECT_LOOP
            raise _AbortError
        im = f.im
        if f.cls == 5 and self.rules.class5_immediate_reads_memory:
            im &= ~4  # 1961: ORU-> @242 takes (242) (era.py)
        self._load_s(m, im)

    def _load_s(self, m: int, im: int) -> None:
        self._s_from_memory_tag = None
        if im & 4:
            value = short_to_word(m)
        else:
            value = self.read(m)
            if self.is_memory(m):
                tag = self.tags[m]
                self.atr = tag
                if tag:
                    self._s_from_memory_tag = tag
                    if not self.light_on(ML, ML_NOTAG):
                        self.turn_on(IL, IL_TAG[tag])
                        self._repeat_exit = True
        self.s = self._inflect(value, im & 2, im & 1)

    @property
    def m(self) -> int:
        return self.i & SHORT_MASK

    # ------------------------------------------------------------ field 3

    def _aux_field(self) -> bool:
        """AUX (F3), then trap points 3 and 4; ends the order."""
        f = isa.decode(self.i)
        of, reg = f.aux_of, f.aux_f
        try:
            if of in (0, 1):
                value = self.u if of == 0 else self.r
                if reg == 0:
                    if of == 1:
                        self.r = 0  # R->Z clears R (AL68 p.21)
                elif self.tflag(reg):
                    self.write(
                        self._resolve24(self.a[reg]), value, self.atr
                    )  # INFERRED
                else:
                    self.a[reg] = value
            elif of in (2, 3, 6):
                inc = {
                    2: 1,
                    3: self.special[X - SPECIAL_BASE],
                    6: SHORT_MASK - 1,
                }[of]
                new = oc_add(self.b[reg], inc, SHORT_BITS)
                if oc_is_zero(new, SHORT_BITS):
                    self._repeat_exit = True
                self._set_b(reg, new)
            else:
                self._set_b(
                    reg,
                    {
                        4: self.u & SHORT_MASK,
                        5: self.r & SHORT_MASK,
                        7: self.m,
                    }[of],
                )
        except _AbortError:
            return self._abandon()
        # Trap points 3 and 4: after AUX (TL 7-13).
        if self.ctr and self._trap_enabled(light(6 + self.ctr)):
            self._trap(0o10 + self.ctr, 3)
        elif self._status_trap():
            self._trap(0o14, 4)
        if self._repeat_exit:
            self.turn_off(ML, ML_REPEAT)
            self.repeat_active = False
        if self._next_from_u:
            self._take_next_from_u()
        self._in_order = False
        if (
            self.repeat_active
            and self._pending_trap is None
            and self.light_on(ML, ML_REPEAT)
        ):
            self.primed = _SETU  # repeat mode: no fetch
        else:
            self.primed = _FETCH
        return False

    def _set_b(self, reg: int, value: int) -> None:
        if reg == 0:
            self.set_cc(value)
        else:
            self.b[reg] = value & SHORT_MASK

    # ------------------------------------------------------------ field 2

    def _opn_field(self) -> bool:
        """OPN (F2): the operation, by class."""
        try:
            f = isa.decode(self.i)
            self._OPN[f.cls](self, f)
        except _AbortError:
            if self.halt is Halt.READER_WAIT:
                return False  # OPN stays primed for place_tape (INFERRED)
            return self._abandon()
        self.primed = _AUX
        return self.halt is Halt.RUNNING  # HTR: AUX waits for CONTINUE

    def _store(self, option: int, value: int, tag: int = 0) -> None:
        """Store options in OP4: 1 -> M, 2 -> (B6), 3 -> M+(B6)."""
        if option == 1:
            self.write(self.m, value, tag)
        elif option == 2:
            self.write(self.b[6], value, tag)
        elif option == 3:
            self.write(oc_add(self.m, self.b[6], SHORT_BITS), value, tag)

    # Class 0 --------------------------------------------------------

    def _class0(self, f: isa.Fields) -> None:
        kind = f.op1 & 3
        if kind in (2, 3):
            if f.op3 in (0, 1, 2, 5, 6):
                self.u = self._add(
                    self.u, self.s ^ MANT_MASK, floating=True, flags=0
                )
            elif f.op3 == 4:
                self.u = (self.u ^ self.s) & ~self.r & WORD_MASK
        tests: list[bool] = []
        il = self.lights(IL)
        if f.op2 not in (0, 4):
            positive = f.op2 < 4
            what = f.op2 & 3
            if what == 1:
                ok = mant_sign(self.u) == 0
            else:
                mask = IL_MOV if what == 2 else IL_EOV
                ok = bool(il & mask)
                self.turn_off(IL, mask)
            tests.append(ok if positive else not ok)
        if f.op3:
            mant = mantissa(self.u)
            sl = self.lights(SL)
            m = self.m
            tests.append(
                {
                    1: oc_is_zero(mant, MANT_BITS),
                    2: not self.u & 1,
                    3: sl & m == m,
                    4: self.u == 0,
                    5: not oc_is_zero(mant, MANT_BITS),
                    6: bool(self.u & 1),
                    7: sl & m == 0,
                }[f.op3]
            )
        if f.op4:
            tagbits = il & (IL_TAG[1] | IL_TAG[2] | IL_TAG[3])
            if f.op4 == 4:
                tests.append(tagbits == 0)
                self.turn_off(IL, IL_TAG[1] | IL_TAG[2] | IL_TAG[3])
            else:
                n = f.op4 & 3
                on = bool(il & IL_TAG[n])
                tests.append(on if f.op4 < 4 else not on)
                self.turn_off(IL, IL_TAG[n])
        if tests:
            taken = all(tests) if f.op1 & 4 else any(tests)
            if taken:
                self._repeat_exit = True
        else:
            taken = True
        if not taken:
            return
        if kind == 0:
            if self.continue_switch is Switch.DOWN:
                self.set_cc(self.m)
            else:
                if self.continue_switch is Switch.UP:
                    self.bell += 1  # INFERRED: the bell rings on the halt
                self._pending_target = self.m
                self.halt = Halt.HTR
        elif kind == 1:
            self.set_cc(self.m)
        elif kind == 2:
            self.set_cc(self.cc + 1)
        else:
            self.set_cc(
                oc_add(self.cc, self.special[X - SPECIAL_BASE], SHORT_BITS)
            )

    # Class 1 --------------------------------------------------------

    def _class1(self, f: isa.Fields) -> None:
        if f.op1 & 4:
            self.a[1], self.a[3] = self.s, self.u
        if f.op1 & 2:
            sign_fill = MANT_MASK if mant_sign(self.u) else 0
            self.r = (self.r & ~MANT_MASK) | sign_fill
        if f.op1 & 1:
            self.a[1], self.a[2] = self.r, self.u
        op = f.op2
        floating = op >= 4
        no_norm = bool(f.op3 & 4)
        flag2 = bool(f.op3 & 2)
        if op & 3 in (0, 1):
            s = self.s ^ MANT_MASK if op & 3 == 1 else self.s
            if flag2 and not floating:
                es = (
                    exponent(s)
                    if op & 3 == 0
                    else oc_neg(exponent(self.s), EXP_BITS)
                )
                new_e = oc_add(exponent(self.u), es, EXP_BITS)
                self.u = make_word(
                    new_e,
                    mantissa(self._add(self.u, s, floating=False, flags=0)),
                )
            else:
                self.u = self._add(
                    self.u,
                    s,
                    floating=floating,
                    flags=no_norm,
                    double=flag2 and floating,
                )
        elif op & 3 == 2:
            self._multiply(floating=floating, no_norm=no_norm)
            if flag2:
                self.a[1], self.a[2] = self.r, self.u
        else:
            self._divide(floating=floating)
            if flag2:
                self.a[1], self.a[2] = self.r, self.u
        if f.op3 & 1 and not self.light_on(ML, ML_NOROUND):
            self.u |= 1
        self._store(f.op4 & 3, self.u, self.atr)

    @staticmethod
    def _split(word: int) -> tuple[int, int, int]:
        """(exponent field, sign, magnitude) of a word."""
        mant = mantissa(word)
        sign = mant >> MAG_BITS
        mag = (mant ^ MANT_MASK) & MAG_MASK if sign else mant & MAG_MASK
        return exponent(word), sign, mag

    @staticmethod
    def _signed(sign: int, mag: int) -> int:
        mag &= MAG_MASK
        return (mag ^ MANT_MASK) if sign else mag

    @staticmethod
    def _exp_field(e: int) -> int:
        # Floating results carry a ones'-complement exponent; true exponent 0
        # is written as minus zero (77) because plus zero marks fixed point.
        return EXP_MASK if e == 0 else oc_from_int(e, EXP_BITS)

    def _add(
        self,
        u: int,
        s: int,
        *,
        floating: bool,
        flags: int | bool,
        double: bool = False,
    ) -> int:
        eu, ss_u, mu = self._split(u)
        es, ss_s, ms = self._split(s)
        if not floating or (eu == 0 and es == 0):
            mant = oc_add(mantissa(u), mantissa(s), MANT_BITS)
            if ss_u == ss_s and (mant >> MAG_BITS) != ss_u:
                self.turn_on(IL, IL_MOV)
            return make_word(eu, mant)
        if eu == 0:
            u, (eu, ss_u, mu) = 0, (es, 0, 0)
        if es == 0:
            s, (es, ss_s, ms) = 0, (eu, 0, 0)
        e_u = oc_to_int(eu, EXP_BITS)
        e_s = oc_to_int(es, EXP_BITS)
        e = max(e_u, e_s)
        extra = MAG_BITS if double else 0
        a = (mu << extra) >> (8 * (e - e_u))
        b = (ms << extra) >> (8 * (e - e_s))
        total = (-a if ss_u else a) + (-b if ss_s else b)
        return self._normalise(
            total, e, extra, max_shifts=5, no_norm=bool(flags)
        )

    def _normalise(
        self, total: int, e: int, extra: int, *, max_shifts: int, no_norm: bool
    ) -> int:
        sign = 1 if total < 0 or (total == 0) else 0
        mag = abs(total)
        limit = 1 << (MAG_BITS + extra)
        while mag >= limit:
            mag >>= 8
            e += 1
        if not no_norm:
            shifts = 0
            while mag < (limit >> 8) and shifts < max_shifts:
                mag <<= 8
                e -= 1
                shifts += 1
        if e < -31:
            self.r = 0
            return 0
        if e > 31:
            self.turn_on(IL, IL_EOV)
        hi = mag >> extra
        if extra:
            lo = mag & ((1 << extra) - 1)
            self.r = make_word(self._exp_field(e), self._signed(sign, lo))
        return make_word(self._exp_field(e), self._signed(sign, hi))

    def _multiply(self, *, floating: bool, no_norm: bool) -> None:
        eu, su, mu = self._split(self.u)
        es, ss, ms = self._split(self.s)
        sign = su ^ ss
        if floating and (eu == 0) != (es == 0):
            self.u = self.r = 0
            return
        prod = mu * ms
        if floating and eu != 0:
            e = oc_to_int(eu, EXP_BITS) + oc_to_int(es, EXP_BITS)
            total = -prod if sign else prod
            if prod == 0:
                total = 0
            self.u = self._normalise(
                total, e, MAG_BITS, max_shifts=12, no_norm=no_norm
            )
            if prod == 0:
                # A zero product takes all twelve normalisation shifts
                # (BMO XI-4), as a zero sum takes its five; inferred,
                # see docs/isa.md.  Below -31 it underflows to null.
                if not no_norm:
                    e -= 12
                if e < -31:
                    self.u = self.r = 0
                    return
                self.u = self.r = make_word(
                    self._exp_field(e), self._signed(sign, 0)
                )
            return
        hi, lo = prod >> MAG_BITS, prod & MAG_MASK
        self.u = make_word(eu, self._signed(sign, hi))
        self.r = make_word(eu, self._signed(sign, lo))

    def _divide(self, *, floating: bool) -> None:
        eu, su, mu = self._split(self.u)
        es, ss, ms = self._split(self.s)
        _, _sr, mr = self._split(self.r)
        if floating and eu == 0 and es != 0:
            self.u = self.r = 0
            return
        dividend = (mu << MAG_BITS) | mr
        if ms == 0:
            self.turn_on(IL, IL_DIVCHK)
            if floating and es != 0:
                # INFERRED: dividing by an approximate zero (BMO XI-6) gives
                # the largest quotient, as if every quotient bit came out 1,
                # with the exponent formed as usual.  The SPIREL 2^x program
                # (*236) relies on a huge quotient when its reduced argument
                # is exactly zero, as for 2^0.25.
                e = oc_to_int(eu, EXP_BITS) - oc_to_int(es, EXP_BITS) + 1
                self.u = make_word(
                    self._exp_field(e), self._signed(su ^ ss, MAG_MASK)
                )
                self.r = make_word(self._exp_field(e), self._signed(su, 0))
                if e > 31:
                    self.turn_on(IL, IL_EOV)
            return
        if floating and es != 0:
            # The remainder satisfies A = Q*B + R*2^-47 exactly, so R carries
            # the exponent of Q*B (= the dividend's, plus one if the dividend
            # was pre-shifted).  Confirmed by the FLOATING POINT TEST THROUGH
            # FULL RANGE program (programs/float-range-test.oct).
            ea = oc_to_int(eu, EXP_BITS)
            e = ea - oc_to_int(es, EXP_BITS)
            e_r = ea
            if mu >= ms:  # quotient would be >= 1: shift the dividend right 8
                dividend >>= 8
                e += 1
                e_r += 1
            q, rem = divmod(dividend, ms)
            self.u = make_word(self._exp_field(e), self._signed(su ^ ss, q))
            self.r = make_word(self._exp_field(e_r), self._signed(su, rem))
            if e > 31:
                self.turn_on(IL, IL_EOV)
            return
        q, rem = divmod(dividend, ms)
        if q > MAG_MASK:
            self.turn_on(IL, IL_DIVCHK)
        self.u = make_word(eu, self._signed(su ^ ss, q))
        self.r = make_word(exponent(self.r), self._signed(su, rem))

    # Class 2 --------------------------------------------------------

    _CLASS2_FIELDS = (
        (0, 1, field_mask(1, 6)),  # OP1 bit 3
        (1, 4, field_mask(7, 27)),  # OP2 bit 1
        (1, 2, field_mask(28, 39)),  # OP2 bit 2
        (1, 1, field_mask(40, 54)),  # OP2 bit 3
    )

    def _class2(self, f: isa.Fields) -> None:
        mask = 0
        for which, bit, fm in self._CLASS2_FIELDS:
            if (f.op1 if which == 0 else f.op2) & bit:
                mask |= fm
        if f.op3 < 4:
            self.atr = f.op3
        option = f.op4 & 3
        double = bool(f.op4 & 4)
        if mask and option == 1 and f.im & 4:
            # The "replace" orders RPE, RPM, RPL, RPR, RPA, RPI (AL68
            # p.8), in the immediate forms the MT System hand-codes
            # (`21600-> -@SAP2` at CALL 57703; `21601 -@NEXBLK/-@NEXEND`
            # at MAIN 57477, 57501, 57646): the selected part of (U)
            # replaces that part of the word at M, the rest of which is
            # kept.  Ordinary RPA (21601, IM 0, as in the SPIREL listings,
            # e.g. programs/spirel-226-sort.oct:18) already replaces via
            # the bring-then-store path.  INFERRED for how the hardware
            # did it.
            kept = self.read(self.m) & mask
            self.write(self.m, (self.u & ~mask) | kept, self.atr)
            return
        self.u = (self.u & ~mask) | (self.s & mask)
        if not double:
            self._store(option, self.u, self.atr)
            return
        # DBL (AL68 p.9): repeat for R with the original F4 address + 1.
        first_m = self.m
        if option == 2:
            self.write(self.b[6], self.u, self.atr)
        else:
            self._store(option, self.u, self.atr)
        orig = self._orig_i
        self.i = (orig & ~SHORT_MASK) | ((orig + 1) & SHORT_MASK)
        self._sets()
        self.r = (self.r & ~mask) | (self.s & mask)
        if option == 1:
            self.write(self.m, self.r, self.atr)
        elif option == 2:
            self.b[6] = (self.b[6] + 1) & SHORT_MASK
            self.write(self.b[6], self.r, self.atr)
        elif option == 3:
            self.write(
                oc_add(first_m, self.b[6], SHORT_BITS), self.r, self.atr
            )

    # Class 4 --------------------------------------------------------

    def _shift_count(self) -> tuple[int, bool]:
        m = self.m
        reverse = bool(m & 0o40000)
        if reverse:
            m = oc_neg(m, SHORT_BITS)
        return m % 128, reverse

    def _class4(self, f: isa.Fields) -> None:
        m = self.m
        if f.op1 == 0:
            if f.op4 == 0:  # TSR
                self.b[7] = self.cc
                self.set_cc(m)
            else:
                self.b[f.op4] = m
        elif f.op1 == 1:
            self._set_b(f.op4, oc_add(self.b[f.op4], m, SHORT_BITS))
        elif f.op1 == 2:
            reg = SL + (f.op4 & 3)
            if f.op4 & 4:
                self.turn_off(reg, m)
            else:
                self.turn_on(reg, m)
        elif f.op1 == 3:
            if f.op4 < 4:
                self._hang("class 4 OP1=3 with OP4<4")
            # OP4 numbers the register, not its address, so the 1961
            # X/P2 address swap (era.py) does not apply here.
            self.special[f.op4] = m
        elif f.op1 == 4:
            n, reverse = self._shift_count()
            left = bool(f.op3 & 1) != reverse
            self._mantissa_shift(n, left=left)
        elif f.op1 == 5:
            n, reverse = self._shift_count()
            self._logical_shift(n, f.op3, f.op4, reverse=reverse)
        elif f.op1 == 6:
            n, _ = self._shift_count()
            count = 0
            r = self.r
            for _ in range(n):
                count += r & 1
                r >>= 1
            self.r = r
            self.u = count
        else:  # TFU (AL68 p.12)
            tf = self.tflags
            bits4 = (
                (tf & 1) << 3
                | (tf >> 1 & 1) << 2
                | (tf >> 2 & 1) << 1
                | (tf >> 3 & 1)
            )
            self.u = (self.ctr << 4) | bits4
        if f.op1 in (0, 1) and f.op3 & 2:  # ERM
            self.turn_on(ML, ML_REPEAT)

    def _mantissa_shift(self, n: int, *, left: bool) -> None:
        """DMR/DML: arithmetic shift of the U,R mantissas (BMO VII-14).

        Bit 47 of the U mantissa is connected to bit 1 of R's; vacated bits
        take the original U sign, and R's sign is set to U's.  A left shift
        moves bits through the U sign, so DML @1 overflows exactly as ADD
        does: the 11-27-61 adder test (programs/adder-test-1961.oct)
        compares the two.  INFERRED.
        """
        sign = mant_sign(self.u)
        mu = mantissa(self.u)  # 48 bits, sign included
        mr = mantissa(self.r) & MAG_MASK
        width = MANT_BITS + MAG_BITS
        joined = (mu << MAG_BITS) | mr
        full = (1 << width) - 1
        if left:
            fill = ((1 << n) - 1) if sign else 0
            joined = ((joined << n) | fill) & full
        else:
            magbits = (1 << (width - 1)) - 1  # everything below the U sign
            mag = joined & magbits
            mag >>= n
            if sign:
                mag |= magbits & ~((1 << max(width - 1 - n, 0)) - 1)
            joined = (sign << (width - 1)) | mag
        new_sign = joined >> (width - 1)
        self.u = (self.u & ~MANT_MASK) | (joined >> MAG_BITS)
        self.r = (
            (self.r & ~MANT_MASK)
            | (new_sign << MAG_BITS)
            | (joined & MAG_MASK)
        )

    def _logical_shift(
        self, n: int, op3: int, op4: int, *, reverse: bool
    ) -> None:
        """Class 4 OP1=5 (BMO VII-14, AL68 p.11-12)."""
        u, r = self.u, self.r
        u_dir = -1 if op3 & 2 else (1 if op3 & 1 else 0)  # -1 left, +1 right
        r_dir = -1 if op4 & 2 else (1 if op4 & 1 else 0)
        if reverse:
            u_dir, r_dir = -u_dir, -r_dir
        top = 1 << (WORD_BITS - 1)
        for _ in range(n):
            u_spill = r_spill = 0
            if u_dir < 0:
                u_spill = 1 if u & top else 0
            elif u_dir > 0:
                u_spill = u & 1
            if r_dir < 0:
                r_spill = 1 if r & top else 0
            elif r_dir > 0:
                r_spill = r & 1
            if u_dir < 0:
                u = ((u << 1) & WORD_MASK) | (r_spill if op3 & 4 else 0)
            elif u_dir > 0:
                u = (u >> 1) | ((r_spill << (WORD_BITS - 1)) if op3 & 4 else 0)
            if r_dir < 0:
                r = ((r << 1) & WORD_MASK) | (u_spill if op4 & 4 else 0)
            elif r_dir > 0:
                r = (r >> 1) | ((u_spill << (WORD_BITS - 1)) if op4 & 4 else 0)
        self.u, self.r = u, r

    # Class 5 --------------------------------------------------------

    def _class5(self, f: isa.Fields) -> None:
        if f.op1 == 3:
            self.a[2], self.a[1] = self.u, self.s
        elif f.op1 == 4:
            self.a[1], self.a[2] = self.r, self.u
        elif f.op1:
            self._hang(f"class 5 OP1={f.op1}")
        if f.op2 in (4, 5):
            # Load orders (AL68 p.13): OP3 names the destination.
            dest = {0: 2, 1: 1, 4: 4, 5: 5, 6: 6, 7: 7}.get(f.op3)
            if dest is None:
                self._hang(f"class 5 load with OP3={f.op3}")
            self.a[dest] = self.s
            if dest >= 4:
                bit = 1 << (dest - 4)
                self.tflags = (
                    self.tflags | bit if f.op2 & 1 else self.tflags & ~bit
                )
        else:
            if f.op2 & 1:
                self.u ^= WORD_MASK
            if f.op2 & 2:
                self.s ^= WORD_MASK
            if f.op2 > 3:
                self._hang(f"class 5 OP2={f.op2}")
            if f.op3 == 1:
                self.u |= self.s
            elif f.op3 == 2:
                self.u = (self.u & ~self.r) | (self.s & self.r)
            elif f.op3:
                self._hang(f"class 5 OP3={f.op3}")
        if f.op4 & 4:
            self.u ^= WORD_MASK
        self._store(f.op4 & 3, self.u, self.atr)

    # Class 6 --------------------------------------------------------

    def _class6(self, f: isa.Fields) -> None:
        if f.op1 == 0:
            if f.op2 in (0, 1):
                self._read_tape(
                    3 if f.op2 == 0 else 6, no_tape_flag=bool(f.op3 & 4)
                )
            elif f.op2 in (4, 5):
                self._punch(6, seventh=f.op2 == 5)
            elif f.op2 == 6:
                self._punch(3, seventh=False)
            elif f.op2 == 7:
                self.typewriter.append(f"{self.s:018o}")
            else:
                self._hang(f"class 6 OP2={f.op2}")
            if f.op3 & 2:  # ERM, as in the LOAD order 60020
                self.turn_on(ML, ML_REPEAT)
                if f.op2 in (0, 1):
                    self._next_from_u = True
            self._store(f.op4 & 3, self.u, self.atr)
        elif f.op1 == 1:
            self.printer.order(self, f.op2, f.op3)
        elif f.op1 == 7:
            self._scope(f)
        elif f.op1 in (4, 5, 6) and self.rules.has_mag_tape:
            self._mag_tape(f)
        else:
            self.halt = Halt.UNIMPLEMENTED
            self.halt_detail = f"class 6 order {f.op:05o}"
            raise _AbortError

    def _scope(self, f: isa.Fields) -> None:
        """PLT 67000 plots (U, S); ADV 67700 advances the film (AL68 p.26).

        INFERRED: the other OP2 codes are in no source and hang, as other
        unassigned Class 6 codes do; OP3 and OP4 are ignored. Before the
        scope's era nothing happens (docs/isa.md, open question 23).
        """
        if not self.rules.has_scope:
            return
        if f.op2 == 0:
            self.scope.plot(self.u, self.s)
        elif f.op2 == 7:  # ADV
            self.scope.advance()
        else:
            self._hang(f"class 6 OP1=7 OP2={f.op2}")

    def mount_mag_tape(self, unit: int, tape: MagTape) -> None:
        self.mag_tapes[unit] = tape

    def _mag_tape(self, f: isa.Fields) -> None:
        """Write (OP1 4), read (5) and search/rewind (6) on tape unit OP2."""
        if f.op1 == 6 and f.op4 & 2 and not f.op4 & 1:
            return  # momentary forward: BMO p.47 says OP2 is ignored
        unit = f.op2 & 3
        tape = self.mag_tapes.get(unit)
        if tape is None:
            self._hang(f"no magnetic tape mounted on unit {unit}")
        backward = bool(f.op3 & 4)
        try:
            if f.op1 == 6:
                if f.op4 & 1:
                    tape.rewind()
                else:
                    marker = self.s & 0o377
                    if not tape.search(marker, backward=backward):
                        self._hang(f"marker {marker:03o} not found on tape")
                return
            if f.op1 == 4:
                self._tape_write(f, tape, backward=backward)
            else:
                self._tape_read(f, tape, backward=backward)
        except TapeError as e:
            self._hang(f"magnetic tape: {e}")

    def _tape_write(
        self, f: isa.Fields, tape: MagTape, *, backward: bool
    ) -> None:
        if tape.not_write:
            self._hang("write to a tape unit set to NOT WRITE")
        if f.op3 & 2:
            tape.write_marker(self.s & 0o377, backward=backward)
            return
        n = self.m
        tt = self.lights(TT)
        first = (tt - n + 1) & SHORT_MASK if backward else tt
        for k in range(n):  # hang before the tape moves
            self._check_memory((first + k) & SHORT_MASK)
        tape.write_words(
            [
                TapeWord(
                    self.mem[(first + k) & SHORT_MASK],
                    self.tags[(first + k) & SHORT_MASK],
                )
                for k in range(n)
            ],
            backward=backward,
        )
        self.set_lights(TT, tt - n if backward else tt + n)

    def _tape_read(
        self, f: isa.Fields, tape: MagTape, *, backward: bool
    ) -> None:
        got = tape.read_words(
            self.m, backward=backward, through_markers=bool(f.op4 & 2)
        )
        if f.op4 & 4:
            return  # no store: the tape only moves
        ft = self.lights(FT)
        k = len(got)
        first = (ft - k + 1) & SHORT_MASK if backward else ft
        for j in range(k):  # store nothing if any address is missing
            self._check_memory((first + j) & SHORT_MASK)
        for j, item in enumerate(got):
            self.write((first + j) & SHORT_MASK, item.word, item.tag)
        self.set_lights(FT, ft - k if backward else ft + k)

    def _read_tape(self, width: int, *, no_tape_flag: bool) -> None:
        """RTR / RHX (BMO VII-19): read frames until a 1 spills from U."""
        top_shift = WORD_BITS - width
        while True:
            frame = self.reader.next_frame()
            if frame is None:
                if no_tape_flag:
                    self.turn_on(IL, IL_MOV)
                    return
                self.halt = (
                    Halt.READER_WAIT if self.reader_waits else Halt.TAPE_EMPTY
                )
                raise _AbortError
            if frame & 0o100:  # 7th hole: not read into U (BMO VII-23)
                if frame == 0o127:  # stop code (INFERRED, docs/isa.md 25)
                    if not self.light_on(ML, ML_REPEAT):
                        return  # ends the order, U and R as they were
                    self._repeat_exit = True
                    self.turn_off(ML, ML_REPEAT)
                continue
            data = frame & ((1 << width) - 1)
            r = (self.r & ((1 << top_shift) - 1)) | (data << top_shift)
            spill = self.u >> top_shift
            self.u = ((self.u << width) | (r >> top_shift)) & WORD_MASK
            self.r = (r << width) & WORD_MASK
            if spill:
                return

    def _punch(self, width: int, *, seventh: bool) -> None:
        """PHX / PH7 / PTR (BMO VII-20), emulated literally."""
        code = 0o2  # "02" for hexads, "2" for triads: the same bit
        spill_window = 5 if width == 6 else 2
        for _ in range(64):
            frame = self.s >> (WORD_BITS - width)
            self.punch.punch(frame | (0o100 if seventh else 0))
            self.u = (self.u & ~((1 << width) - 1)) | code
            spilled = False
            for k in range(width):
                if self.u >> (WORD_BITS - 1) and k < spill_window:
                    spilled = True
                self.u = (self.u << 1) & WORD_MASK
                self.s = (self.s << 1) & WORD_MASK
            if spilled:
                return

    # Class 7 --------------------------------------------------------

    def _class7(self, f: isa.Fields) -> None:
        # WAT and the A-D orders have no effect without the analog hardware.
        self._store(f.op4 & 3, self.u, self.atr)

    def _class3(self, f: isa.Fields) -> None:
        pass  # class 3 is unassigned: no operation

    # OPN (field 2) by class, as plain functions of (self, fields).
    _OPN = (
        _class0,
        _class1,
        _class2,
        _class3,
        _class4,
        _class5,
        _class6,
        _class7,
    )

    # ------------------------------------------------------------ debugging

    def registers(self) -> str:
        names = ["Z", "U", "R", "S", "T4", "T5", "T6", "T7"]
        lines = [f"{n:>2} {self.a[k]:018o}" for k, n in enumerate(names) if k]
        lines.append(
            " ".join(f"{n}={self.b[k]:05o}" for k, n in enumerate(isa.B_NAMES))
        )
        lines.append(
            " ".join(
                f"{n}={self.special[k]:05o}"
                for k, n in enumerate(
                    ["SL", "IL", "ML", "TL", "P2", "X", "TT", "FT"]
                )
            )
        )
        return "\n".join(lines)

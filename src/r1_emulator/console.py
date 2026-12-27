"""Console typewriter, keyboard, clear switches, power (BMO XII-1 to 4).

Pure state and logic with no I/O: the front panel page drives it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .cpu import SPECIAL_BASE, Machine
from .word import SHORT_MASK, WORD_MASK

# Mnemonic -> (kind, index).  Kinds: "A" indexes Machine.a, "B" Machine.b,
# "SPECIAL" Machine.special, "I" is the instruction register.  The
# mnemonics are those BMO XII-2 types at the start of the line.
REGISTERS: dict[str, tuple[str, int]] = {
    "U": ("A", 1),
    "R": ("A", 2),
    "S": ("A", 3),
    "T4": ("A", 4),
    "T5": ("A", 5),
    "T6": ("A", 6),
    "T7": ("A", 7),
    "CC": ("B", 0),
    "B1": ("B", 1),
    "B2": ("B", 2),
    "B3": ("B", 3),
    "B4": ("B", 4),
    "B5": ("B", 5),
    "B6": ("B", 6),
    "PF": ("B", 7),
    "SL": ("SPECIAL", 0),
    "IL": ("SPECIAL", 1),
    "ML": ("SPECIAL", 2),
    "TL": ("SPECIAL", 3),
    "P2": ("SPECIAL", 4),
    "X": ("SPECIAL", 5),
    "TT": ("SPECIAL", 6),
    "FT": ("SPECIAL", 7),
    "I": ("I", 0),
}

LONG_DIGITS = 18  # 54 bits
SHORT_DIGITS = 5  # 15 bits
SHORT_TAB = 13  # BMO XII-2: a short register tabs across 13 positions
NOTE_TAB = 5  # BMO XII-2: after loading, tab across five positions
KEYBOARD_REGISTERS = ("U", "I", "CC")  # BMO XII-3


def _is_long(mnemonic: str) -> bool:
    return REGISTERS[mnemonic][0] in ("A", "I")


def _digits(mnemonic: str) -> int:
    return LONG_DIGITS if _is_long(mnemonic) else SHORT_DIGITS


def read_register(machine: Machine, mnemonic: str) -> int:
    """Return the contents of the register named by ``mnemonic``."""
    kind, idx = REGISTERS[mnemonic]
    if kind == "A":
        return machine.a[idx]
    if kind == "B":
        return machine.b[idx]
    if kind == "SPECIAL":
        return machine.special[idx]
    return machine.i


def write_register(machine: Machine, mnemonic: str, value: int) -> None:
    """Load a register as the console does.

    Light registers go through `Machine.set_lights` so forced toggles hold.
    CC is written directly: a console load is not a program transfer, so
    P2 is left alone.
    """
    kind, idx = REGISTERS[mnemonic]
    if kind == "A":
        machine.a[idx] = value & WORD_MASK
    elif kind == "B":
        machine.b[idx] = value & SHORT_MASK
    elif kind == "SPECIAL":
        machine.set_lights(SPECIAL_BASE + idx, value)
    else:
        machine.i = value & WORD_MASK


@dataclass
class Line:
    """One line of typewriter paper; ``red`` for operator input."""

    text: str
    red: bool


@dataclass
class Typewriter:
    """The console typewriter (BMO XII-1/2).

    ``read_in`` is the red light.  ``carriage`` is the digit position of the
    selected register while typing in (0 after `select`, counting up, 0-17
    long, 0-4 short) and -1 when not over a register: after the register is
    complete, during read-out, or before any selection.
    """

    paper: list[Line] = field(default_factory=list)
    read_in: bool = False
    selected: str | None = None
    carriage: int = -1
    # Digits typed so far, kept here so forced toggle bits that set_lights
    # applies to the register are never read back and shifted.
    typed: int = 0

    def press_read_in(self) -> None:
        """Depress the red Read-in button."""
        self.read_in = True
        self.selected = None
        self.carriage = -1

    def press_read_out(self) -> None:
        """Depress the green Read-out button."""
        self.read_in = False
        self.selected = None
        self.carriage = -1

    def select(self, machine: Machine, mnemonic: str) -> None:
        """Depress a register's white button.

        Read-in: return the carriage, type the mnemonic in red, clear the
        register and tab 13 for a short one.  Read-out: type the mnemonic
        and the contents in black.
        """
        if mnemonic not in REGISTERS:
            raise ValueError(f"unknown register {mnemonic!r}")
        head = mnemonic if _is_long(mnemonic) else mnemonic.ljust(SHORT_TAB)
        self.selected = mnemonic
        if self.read_in:
            write_register(machine, mnemonic, 0)
            self.paper.append(Line(head, red=True))
            self.carriage = 0
            self.typed = 0
        else:
            value = read_register(machine, mnemonic)
            text = f"{head}{value:0{_digits(mnemonic)}o}"
            self.paper.append(Line(text, red=False))
            self.carriage = -1

    def key(self, machine: Machine, digit: int) -> None:
        """Type a digit 0-7 on the current red line.

        While the carriage is over a register the digit shifts into it; once
        it is complete the carriage tabs 5 and further keys are notes that
        do not touch the machine (BMO XII-2).  Ignored outside read-in.
        """
        if not 0 <= digit <= 7:
            raise ValueError(f"not an octal digit: {digit}")
        if not self.read_in or self.selected is None:
            return
        line = self.paper[-1]
        line.text += str(digit)
        if self.carriage < 0:
            return
        mnemonic = self.selected
        self.typed = (self.typed << 3) | digit
        write_register(machine, mnemonic, self.typed)
        self.carriage += 1
        if self.carriage == _digits(mnemonic):
            line.text += " " * NOTE_TAB
            self.carriage = -1

    def keyboard(self, machine: Machine, mnemonic: str) -> None:
        """Press U, I or CC on the portable keyboard (BMO XII-3).

        Equivalent to Read-in followed by selecting the register.
        """
        if mnemonic not in KEYBOARD_REGISTERS:
            raise ValueError(f"portable keyboard has no {mnemonic!r} key")
        self.press_read_in()
        self.select(machine, mnemonic)

    def typed_line(self, text: str) -> None:
        """Print a line typed for SAMPLE in red, as typing puts it on the
        paper (BMO XII-1; planner's call 131).
        """
        self.paper.append(Line(text, red=True))

    def program_output(self, text: str) -> None:
        """Print one entry of `Machine.typewriter` in black."""
        self.paper.append(Line(text, red=False))


def clear(machine: Machine, group: str) -> None:
    """Depress a clear switch (BMO XII-4).

    ``group`` is ``"URS"``, ``"T"`` (T4-T7), ``"B"`` (all eight B
    registers), ``"SPECIAL"`` (special registers, I, ATR and CTR) or
    ``"MEMORY"`` (memory and tags; holding the switch for a second is the
    caller's concern).  Forced toggles still apply to SL-TL.
    """
    if group == "URS":
        machine.a[1:4] = [0] * 3
    elif group == "T":
        machine.a[4:8] = [0] * 4
    elif group == "B":
        machine.b[:] = [0] * len(machine.b)
    elif group == "SPECIAL":
        for n in range(len(machine.special)):
            machine.set_lights(SPECIAL_BASE + n, 0)
        machine.i = 0
        machine.atr = 0
        machine.ctr = 0
    elif group == "MEMORY":
        machine.mem[:] = [0] * len(machine.mem)
        machine.tags[:] = [0] * len(machine.tags)
    else:
        raise ValueError(f"unknown clear group {group!r}")


def power_on(machine: Machine) -> None:
    """Switch the machine on.

    INFERRED: the sources leave the power-up sequence open.  Registers, I,
    ATR and CTR are cleared, memory and tags kept (core store), and the
    machine is reset: halted with FETCH primed.
    """
    for group in ("URS", "T", "B", "SPECIAL"):
        clear(machine, group)
    machine.reset()

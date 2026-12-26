"""Operator actions and the panel state the runner publishes.

An action is a JSON object with a ``"type"`` and that type's fields, sent by
the page and checked here by `parse_action`.  The runner thread applies
actions and publishes snapshots into a `PanelState`; other threads read the
latest snapshot from it.
"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from typing import Any

from ..console import KEYBOARD_REGISTERS, REGISTERS, Typewriter
from ..cpu import Field, Switch
from ..sample import BACKSPACE, ERASE_LINE, key_hexad

__all__ = [
    "CRANK_NOTCHES",
    "HELD_MS_LIMIT",
    "LAMPS",
    "LIMIT_HEADROOM",
    "TAPE_BACKLOG_LIMIT",
    "Action",
    "AdvancePrinter",
    "Clear",
    "ContinueButton",
    "ContinueSwitch",
    "Crank",
    "EraseScope",
    "FeedTape",
    "FieldButton",
    "FieldSwitch",
    "Key",
    "Keyboard",
    "Load",
    "ManyOne",
    "PanelState",
    "Power",
    "ReadIn",
    "ReadOut",
    "Reset",
    "Select",
    "Snapshot",
    "TearPunch",
    "Throttle",
    "Toggle",
    "TrapButton",
    "TrapSwitch",
    "TypeKey",
    "parse_action",
]

#: A snapshot of the panel, ready for ``json.dumps``.
Snapshot = dict[str, Any]

#: Every lamp group in a snapshot and its number of lamps.  Within a group
#: lamp 0 is light #1, the high-order bit (BMO IX-1).
LAMPS: dict[str, int] = {
    "U": 54,
    "I": 54,
    "CTR": 2,
    "CC": 15,
    "SL": 15,
    "IL": 15,
    "ML": 15,
    "TL": 15,
    "primed": 5,
    "executing": 5,
    "continue": 1,
    "trapping": 1,
    "trap_points": 4,
    "on": 1,
    "off": 1,
    "memory_error": 1,
    "low_paper_tape": 1,
    "read_in": 1,
    "carriage": 19,
    "blue_light": 1,
}

LIGHT_REGISTERS = ("SL", "IL", "ML", "TL")
CLEAR_GROUPS = ("URS", "T", "B", "SPECIAL", "MEMORY")
#: BMO XII-4: the memory clear switch must be held about a second.
MEMORY_CLEAR_MS = 1000
#: Longest hold of a clear switch or the tape feed accepted: a minute.
HELD_MS_LIMIT = 60_000
#: Most frames waiting for the reader (queued plus not yet read), and most
#: frames the punch holds in the panel: about two tapes of a full 32K
#: memory (622,651 frames each, as `self_loading_tape` makes them).
TAPE_BACKLOG_LIMIT = 1_300_000
#: Output kept past a panel limit (punch, magnetic tape), so that what the
#: last batch of orders wrote past it is never lost; beyond this it is
#: dropped, as off the end of the reel.
LIMIT_HEADROOM = 2**16
TEAR_TO = ("reader", "discard")


@dataclass(frozen=True)
class Power:
    """The ON/OFF switch: turn the power on, or off."""


@dataclass(frozen=True)
class Toggle:
    """Set toggle ``light`` (1-15) under light register ``reg``."""

    reg: str
    light: int
    pos: Switch


@dataclass(frozen=True)
class FieldSwitch:
    """Set a field-control switch (BMO XII-6/7)."""

    field: Field
    pos: Switch


@dataclass(frozen=True)
class FieldButton:
    """Press a field's push button: execute it if primed (BMO XII-6)."""

    field: Field


#: Notches in one turn of the crank.
CRANK_NOTCHES = 60


@dataclass(frozen=True)
class Crank:
    """Turn the crank ``notches`` notches, each a press of the primed
    field's button.

    INFERRED (docs/isa.md): the real console's crank and cam stepped the
    machine, sixty instructions to a turn (Thornton, *A Brief History of
    the Rice Computer*, "Other Peculiarities", note 58).
    """

    notches: int


@dataclass(frozen=True)
class ContinueSwitch:
    """Set the continue switch (BMO XII-7)."""

    pos: Switch


@dataclass(frozen=True)
class ContinueButton:
    """Press CONTINUE."""


@dataclass(frozen=True)
class TrapSwitch:
    """Set the trap switch (BMO XII-7)."""

    pos: Switch


@dataclass(frozen=True)
class TrapButton:
    """Press TRAP."""


@dataclass(frozen=True)
class Clear:
    """Depress a clear switch for ``held_ms`` milliseconds (BMO XII-4)."""

    group: str
    held_ms: int


@dataclass(frozen=True)
class Reset:
    """Press RESET (BMO XII-5)."""


@dataclass(frozen=True)
class Load:
    """Press LOAD PAPER TAPE (BMO XII-5)."""


@dataclass(frozen=True)
class FeedTape:
    """Hold the punch's tape feed for ``held_ms`` milliseconds."""

    held_ms: int


@dataclass(frozen=True)
class AdvancePrinter:
    """Advance the printer paper to a new page."""


@dataclass(frozen=True)
class ManyOne:
    """Set the MANY/ONE switch.  Drawn on the panel; it has no effect."""

    pos: Switch


@dataclass(frozen=True)
class ReadIn:
    """Press the typewriter's red Read-in button."""


@dataclass(frozen=True)
class ReadOut:
    """Press the typewriter's green Read-out button."""


@dataclass(frozen=True)
class Select:
    """Press a register's white button on the typewriter."""

    reg: str


@dataclass(frozen=True)
class Keyboard:
    """Press U, I or CC on the portable keyboard (BMO XII-3)."""

    reg: str


@dataclass(frozen=True)
class Key:
    """Type an octal digit."""

    digit: int


@dataclass(frozen=True)
class TearPunch:
    """Tear off the punched tape and put it in the reader or throw it away.

    ``frames``, if given, tears off only the first that many frames (the
    ones a download of ``GET /punch`` held); later frames stay in the punch.
    """

    to: str
    frames: int | None = None


@dataclass(frozen=True)
class Throttle:
    """Choose real-machine speed (``real``) or full speed."""

    real: bool


@dataclass(frozen=True)
class TypeKey:
    """Type one key on the console typewriter for SAMPLE (planner's
    call 127): a character with a printer hexad, backspace, ``?``, ``;``
    or a carriage return (`TYPEWRITER_CONTROLS`).
    """

    key: str


@dataclass(frozen=True)
class EraseScope:
    """Press the display scope's erase button (planner's call 123)."""


#: Keys that edit or end SAMPLE's line rather than type a character.
TYPEWRITER_CONTROLS = frozenset({BACKSPACE, ERASE_LINE, ";", "\n"})


Action = (
    Power
    | Toggle
    | FieldSwitch
    | FieldButton
    | Crank
    | ContinueSwitch
    | ContinueButton
    | TrapSwitch
    | TrapButton
    | Clear
    | Reset
    | Load
    | FeedTape
    | AdvancePrinter
    | ManyOne
    | ReadIn
    | ReadOut
    | Select
    | Keyboard
    | Key
    | TearPunch
    | Throttle
    | TypeKey
    | EraseScope
)


class _Fields:
    """Reads the fields of one action object, checking each."""

    def __init__(self, data: dict[str, Any], kind: str) -> None:
        self.data = data
        self.kind = kind
        self.used = {"type"}

    def _get(self, name: str) -> Any:
        self.used.add(name)
        if name not in self.data:
            raise ValueError(f"{self.kind}: missing field {name!r}")
        return self.data[name]

    def choice(self, name: str, choices: tuple[str, ...]) -> str:
        value = self._get(name)
        if value not in choices:
            raise ValueError(
                f"{self.kind}: {name} must be one of {', '.join(choices)},"
                f" not {value!r}"
            )
        return value

    def integer(self, name: str, low: int, high: int) -> int:
        value = self._get(name)
        if (
            not isinstance(value, int)
            or isinstance(value, bool)
            or not low <= value <= high
        ):
            raise ValueError(
                f"{self.kind}: {name} must be an integer {low}-{high},"
                f" not {value!r}"
            )
        return value

    def boolean(self, name: str) -> bool:
        value = self._get(name)
        if not isinstance(value, bool):
            raise ValueError(  # noqa: TRY004 the contract is ValueError
                f"{self.kind}: {name} must be true or false, not {value!r}"
            )
        return value

    def text(self, name: str) -> str:
        value = self._get(name)
        if not isinstance(value, str):
            raise ValueError(  # noqa: TRY004 the contract is ValueError
                f"{self.kind}: {name} must be a string, not {value!r}"
            )
        return value

    def pos(self) -> Switch:
        return Switch(self.choice("pos", tuple(s.value for s in Switch)))

    def field(self) -> Field:
        return Field[self.choice("field", tuple(f.name for f in Field))]

    def done(self) -> None:
        extra = sorted(set(self.data) - self.used)
        if extra:
            raise ValueError(
                f"{self.kind}: unexpected field {', '.join(map(repr, extra))}"
            )


# One branch per action type.
def _parse(f: _Fields) -> Action:  # noqa: C901, PLR0912, PLR0915
    kind = f.kind
    action: Action
    if kind == "power":
        action = Power()
    elif kind == "toggle":
        action = Toggle(
            f.choice("reg", LIGHT_REGISTERS),
            f.integer("light", 1, 15),
            f.pos(),
        )
    elif kind == "field_switch":
        action = FieldSwitch(f.field(), f.pos())
    elif kind == "field_button":
        action = FieldButton(f.field())
    elif kind == "crank":
        action = Crank(f.integer("notches", 1, CRANK_NOTCHES))
    elif kind == "continue_switch":
        action = ContinueSwitch(f.pos())
    elif kind == "continue_button":
        action = ContinueButton()
    elif kind == "trap_switch":
        action = TrapSwitch(f.pos())
    elif kind == "trap_button":
        action = TrapButton()
    elif kind == "clear":
        group = f.choice("group", CLEAR_GROUPS)
        held = f.integer("held_ms", 0, HELD_MS_LIMIT)
        if group == "MEMORY" and held < MEMORY_CLEAR_MS:
            raise ValueError(
                f"clear: the MEMORY switch must be held for at least"
                f" {MEMORY_CLEAR_MS} ms (BMO XII-4), not {held} ms"
            )
        action = Clear(group, held)
    elif kind == "reset":
        action = Reset()
    elif kind == "load":
        action = Load()
    elif kind == "feed_tape":
        action = FeedTape(f.integer("held_ms", 0, HELD_MS_LIMIT))
    elif kind == "advance_printer":
        action = AdvancePrinter()
    elif kind == "many_one":
        action = ManyOne(f.pos())
    elif kind == "read_in":
        action = ReadIn()
    elif kind == "read_out":
        action = ReadOut()
    elif kind == "select":
        action = Select(f.choice("reg", tuple(REGISTERS)))
    elif kind == "keyboard":
        action = Keyboard(f.choice("reg", KEYBOARD_REGISTERS))
    elif kind == "key":
        action = Key(f.integer("digit", 0, 7))
    elif kind == "tear_punch":
        to = f.choice("to", TEAR_TO)
        frames = (
            f.integer("frames", 0, TAPE_BACKLOG_LIMIT + LIMIT_HEADROOM)
            if "frames" in f.data
            else None
        )
        action = TearPunch(to, frames)
    elif kind == "throttle":
        action = Throttle(f.boolean("real"))
    elif kind == "type_key":
        key = f.text("key")
        if key not in TYPEWRITER_CONTROLS and (
            len(key) != 1 or key_hexad(key) is None
        ):
            raise ValueError(f"type_key: the typewriter has no key {key!r}")
        action = TypeKey(key)
    elif kind == "erase_scope":
        action = EraseScope()
    else:
        raise ValueError(f"unknown action type {kind!r}")
    f.done()
    return action


def parse_action(data: Any) -> Action:
    """Check an action object from the page and return it as an `Action`.

    Parameters
    ----------
    data
        The decoded JSON: an object with ``"type"`` and that type's fields.

    Returns
    -------
    Action
        The action, with switch positions and fields as enums.

    Raises
    ------
    ValueError
        If anything is malformed (always `ValueError`, even for a wrong
        type, so that callers need catch only one): not an object, an
        unknown type, a missing or unexpected field, or a value out of
        range.  The message says what is wrong.
    """
    if not isinstance(data, dict):
        raise ValueError("an action must be a JSON object")  # noqa: TRY004
    kind = data.get("type")
    if not isinstance(kind, str):
        raise ValueError("an action needs a string 'type'")  # noqa: TRY004
    return _parse(_Fields(data, kind))


@dataclass
class PanelState:
    """What the operator has set outside the machine, and the snapshot.

    The runner thread owns the plain fields and is the only writer.  Other
    threads use `snapshot` and `wait_for_snapshot`, which are safe to call
    from any thread.

    Attributes
    ----------
    power
        Whether the machine is switched on.
    real_speed
        Run at the real machine's speed rather than flat out.
    note
        Why the machine stopped, for a stop the real R1 never had (shown
        on the desk); ``""`` when there is none.
    many_one
        The MANY/ONE switch, drawn but with no effect.
    typewriter
        The console typewriter and its paper.
    page_breaks
        Printer line counts at which the paper was advanced to a new page.
    """

    power: bool = False
    real_speed: bool = False
    note: str = ""
    many_one: Switch = Switch.NEUTRAL
    typewriter: Typewriter = field(default_factory=Typewriter)
    page_breaks: list[int] = field(default_factory=list)
    _published: Snapshot = field(default_factory=dict, repr=False)
    _encoded: bytes | None = field(default=None, repr=False)
    _version: int = field(default=0, repr=False)
    _cond: threading.Condition = field(
        default_factory=threading.Condition, repr=False
    )

    def publish(self, snapshot: Snapshot) -> None:
        """Make ``snapshot`` the latest; the caller must not change it.

        A snapshot equal to the latest is dropped: the version does not
        change, so streams send nothing new.  Only the runner publishes,
        so the comparison needs no lock.
        """
        if snapshot == self._published:
            return
        with self._cond:
            self._published = snapshot
            self._encoded = None
            self._version += 1
            self._cond.notify_all()

    def snapshot(self) -> Snapshot:
        """Return the latest published snapshot.

        The top-level dict is a copy the caller may add keys to; the values
        are shared and must not be changed.
        """
        with self._cond:
            return dict(self._published)

    def wait_for_snapshot(
        self, after: int, timeout: float | None = None
    ) -> tuple[int, Snapshot]:
        """Wait until a snapshot newer than version ``after`` is published.

        Parameters
        ----------
        after
            The version last seen (0 before any).
        timeout
            Seconds to wait at most; `None` waits for ever.

        Returns
        -------
        tuple of int and Snapshot
            The current version and snapshot; the version equals ``after``
            if the wait timed out.
        """
        with self._cond:
            self._cond.wait_for(lambda: self._version > after, timeout)
            return self._version, dict(self._published)

    def wait_for_encoded(
        self, after: int, timeout: float | None = None
    ) -> tuple[int, bytes]:
        """As `wait_for_snapshot`, but return the snapshot as compact JSON.

        Each version is encoded once, by the first caller to ask, and
        shared by every stream.
        """
        with self._cond:
            self._cond.wait_for(lambda: self._version > after, timeout)
            if self._encoded is None:
                self._encoded = json.dumps(
                    self._published, separators=(",", ":")
                ).encode()
            return self._version, self._encoded

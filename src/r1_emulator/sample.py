"""A line typed at the console typewriter for SPIREL's SAMPLE (*171).

SAMPLE takes keys from the console typewriter until a carriage return
or ``;``, keeping the line on the scope and, as printer hexads, in TEXT
(*174) (SP68 p.50, p.81, p.96). `SampleLine` is that line: the keys it
has taken, their hexads and what it has drawn. `Spirel1968` runs it.

RECONSTRUCTION sample-input: what SAMPLE keeps, shows and returns.
Evidence: SP68 p.96: SAMPLE "maintains the input text on the scope and
in memory, and exits when control input is received", returning to PF
on a carriage return and otherwise to PF+1 with (B1) = 0, 1 or 2 for
'halt', 'fetch' or 'cont'; "every command is displayed on the scope and
printed before exiting"; "when SAMPLE is ready to receive new input ...
the message *PAUSE* appears on the scope"; a pencil note on the page,
"B5 = # hexads in TEXT *174"; its code is lost (p.101). SP68 p.50:
backspace erases the last character, ``?`` the line, and a carriage
return or ``;`` ends it; p.51: the control commands are H, F and C in
upper case, each followed by a carriage return; p.81: TEXT is a standard
vector of 14 (octal) words, the text in printer hexads. 1967 p.40: the
scope is a storage scope. BMO XII-1: the typewriter prints what is typed
on it in red. Ours: a line holds at most 108 characters (TEXT's 12
words), and keys past that are dropped; TEXT holds the line's hexads,
nine to a word from the left, the rest blank (25), and B5 their number;
a line that is exactly H, F or C returns to PF+1 with (B1) = 0, 1 or 2,
whether a carriage return or ``;`` ends it; the line is echoed on the
scope through PLOT's grid from the first line below every point on the
screen (the whole screen is erased first if it would not fit), with
*PAUSE* there while SAMPLE waits for a key on an empty line; since a
storage scope cannot take back one character, an edit that does more
than add characters erases the screen and draws again what was on it
before SAMPLE began, then the line; the finished line goes on the
typewriter's paper in red and not on the line printer; a key is a
character of `PRINTER_CHARS` that *120's table agrees on, with
lower-case g-z taken as upper case, ``*`` as 31, ``x`` as 35, ``→`` as
76 and ``,`` as 37, *120's comma (BMO's printer table, whose codes
20-37 our `PRINTER_CHARS` marks uncertain, has 32); any other key is
dropped.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .scope import PLOT_CELLS, PLOT_COLUMNS, Point, Scope, character

__all__ = [
    "BACKSPACE",
    "BLANK",
    "COMMANDS",
    "ENDS",
    "ERASE_LINE",
    "PAUSE",
    "TEXT_CHARS",
    "TEXT_WORDS",
    "SampleLine",
    "key_hexad",
    "text_words",
]

TEXT_WORDS = 0o14
"""TEXT's length in words (SP68 p.81)."""

TEXT_CHARS = 9 * TEXT_WORDS
"""The most hexads TEXT holds: four lines of PLOT's 27."""

BLANK = 0o25
"""The printer's blank, which fills TEXT after the line."""

BACKSPACE = "\b"
"""The backspace key: erase the last character (SP68 p.50)."""

ERASE_LINE = "?"
"""Erase the line (SP68 p.50)."""

ENDS = frozenset({"\n", "\r", ";"})
"""Keys that end a line: carriage return or ``;`` (SP68 p.50)."""

COMMANDS = {"H": 0, "F": 1, "C": 2}
"""Control commands and the (B1) SAMPLE returns for each (SP68 p.96)."""

PAUSE = "*PAUSE*"
"""Shown while SAMPLE is ready for input (SP68 p.96)."""

_KEYS: dict[str, int] = {
    **{str(d): d for d in range(10)},
    **{c: 0o12 + i for i, c in enumerate("abcdef")},
    **{c: 0o40 + i for i, c in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ")},
    "+": 0o20,
    "-": 0o21,
    "/": 0o22,
    ".": 0o23,
    " ": BLANK,
    "*": 0o31,
    "(": 0o33,
    ")": 0o34,
    "x": 0o35,
    "\N{MULTIPLICATION SIGN}": 0o35,
    "=": 0o36,
    ",": 0o37,  # *120's comma (102726235 p.18)
    "<": 0o72,
    "↑": 0o74,
    "←": 0o75,
    "→": 0o76,
}


def key_hexad(key: str) -> int | None:
    """Return the printer hexad typing KEY puts in TEXT, or `None` if it
    has none (reconstruction sample-input).
    """
    if key in _KEYS:
        return _KEYS[key]
    if "g" <= key <= "z":
        return _KEYS[key.upper()]
    return None


def text_words(hexads: list[int]) -> list[int]:
    """Return TEXT's words for HEXADS: nine to a word from the left,
    blank after the last.
    """
    padded = hexads + [BLANK] * (TEXT_CHARS - len(hexads))
    words = []
    for w in range(TEXT_WORDS):
        word = 0
        for h in padded[9 * w : 9 * w + 9]:
            word = word << 6 | h
        words.append(word)
    return words


def _first_free_line(screen: list[Point]) -> int:
    """Return the first of PLOT's lines below every point on SCREEN."""
    lowest = -1
    for point in screen:
        _, y = point.unit()
        lowest = max(lowest, int((1 - y) * 9))
    return lowest + 1


@dataclass
class SampleLine:
    """The line SAMPLE is taking, kept between its entries."""

    base: list[Point]
    """What was on the screen when the line began."""

    line: int
    """PLOT's line the echo starts on."""

    keys: list[str] = field(default_factory=list)
    hexads: list[int] = field(default_factory=list)
    drawn: list[int] = field(default_factory=list)
    """The hexads drawn on the scope, from the echo's first cell."""

    @classmethod
    def begin(cls, scope: Scope) -> SampleLine:
        """Start a line, echoed below what SCOPE shows."""
        return cls(
            base=list(scope.screen), line=_first_free_line(scope.screen)
        )

    @property
    def text(self) -> str:
        """The line as typed, after its edits."""
        return "".join(self.keys)

    def key(self, key: str) -> None:
        """Take one key that does not end the line."""
        if key == BACKSPACE:
            if self.keys:
                self.keys.pop()
                self.hexads.pop()
        elif key == ERASE_LINE:
            self.keys.clear()
            self.hexads.clear()
        else:
            hexad = key_hexad(key)
            if hexad is not None and len(self.hexads) < TEXT_CHARS:
                self.keys.append(key)
                self.hexads.append(hexad)

    def show(self, scope: Scope, *, pause: bool = False) -> None:
        """Bring SCOPE's echo up to date: the line, or *PAUSE* if PAUSE
        and the line is empty.
        """
        wanted = (
            [_KEYS[c] for c in PAUSE]
            if pause and not self.hexads
            else self.hexads
        )
        first = self.line * PLOT_COLUMNS
        if first + len(wanted) > PLOT_CELLS:
            self.base, self.line, first = [], 0, 0
            self._redraw(scope, wanted, first)
        elif wanted[: len(self.drawn)] == self.drawn:
            for k in range(len(self.drawn), len(wanted)):
                character(scope, wanted[k], first + k)
            self.drawn = list(wanted)
        else:
            self._redraw(scope, wanted, first)

    def _redraw(self, scope: Scope, wanted: list[int], first: int) -> None:
        scope.erase()
        scope.replot(self.base)
        for k, hexad in enumerate(wanted):
            character(scope, hexad, first + k)
        self.drawn = list(wanted)

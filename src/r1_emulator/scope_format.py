"""*244 and *245, the scope format programs: load them and run them.

*244 SCOPE FORMAT READ and *245 SCOPE FORMAT PLOT (Forest Baskett, July
1963; CHM 102726235 p.1-13) show a page typed on the Flexowriter on the
scope.  *244 reads the tape into blocks of hexads, a stop code between one
block and the next, and *245 draws a block, 27 characters to a line and 18
lines.  The transcriptions are ``programs/spirel-244-scope-format-read.ap1``
and ``programs/spirel-245-scope-format-plot.ap1``, shipped as
``data/spirel-24N-*.oct`` (planner's calls 164-168).
"""

from __future__ import annotations

import importlib.resources
from typing import TYPE_CHECKING

from . import isa, octfile
from .cpu import SL, Halt, X, light
from .devices import FLEX_STOP, flex_frames
from .spirel import FIRST_BLOCK, Spirel
from .word import SHORT_MASK

if TYPE_CHECKING:
    from collections.abc import Sequence

__all__ = [
    "DEMO_TEXT",
    "FORMAT_PLOT",
    "FORMAT_READ",
    "TEXT_CODEWORD",
    "format_plot",
    "format_read",
    "load_format",
    "prepare_demo",
]

FORMAT_READ = 0o244
"""*244, which reads the tape."""

FORMAT_PLOT = 0o245
"""*245, which draws a block."""

TEXT_CODEWORD = 0o246
"""The first block's codeword address when (B1) is under 200.  The
write-up says "if B1 > 200" (p.2), but line 13 takes 200 itself too."""

REVERSE = light(9)
ADVANCE_ON_EXIT = light(13)
REPEAT_X_TIMES = light(14)
REPEAT_UNTIL_OFF = light(15)
"""*245's sense lights (p.3); SL12 also advances the film, on entry."""

DEMO_TEXT = "The R1 Computer\nRice University, 1963\n0123456789 +-*/()="
"""The demo's tape: both cases, the digits and some signs."""

# Each program's file, and the words whose 0100 (IM, IA and BM) pencil
# changes to 4500 on the octal (p.5, p.11).  They restore the lights and X
# from the B6-list; as printed they would load the list's address instead.
_FILES = {
    FORMAT_READ: ("spirel-244-scope-format-read.oct", (0o54, 0o55)),
    FORMAT_PLOT: ("spirel-245-scope-format-plot.oct", (0o125, 0o127)),
}
_PENCILLED = 0o4500 << 15


def load_format(s: Spirel) -> None:
    """Load *244 and *245 into S, with the octal's pencilled corrections."""
    data = importlib.resources.files(__package__) / "data"
    for number, (name, corrected) in _FILES.items():
        words = octfile.parse((data / name).read_text(encoding="utf-8"))
        for k in corrected:
            words[k] |= _PENCILLED  # over the printed 0100
        s.load_words(number, [words[k] for k in range(1, max(words) + 1)])


def format_read(
    s: Spirel,
    frames: Sequence[int],
    codeword: int = TEXT_CODEWORD,
    steps: int = 10_000_000,
) -> list[int]:
    """Run *244 (loaded) on a tape of FRAMES.

    `devices.flex_frames` makes the frames of a text; `devices.FLEX_STOP`
    between two texts puts them in blocks of their own.

    Returns
    -------
    list
        The blocks' codeword addresses, CODEWORD and those after it.

    Raises
    ------
    ValueError
        If CODEWORD is under 200, which *244 would not use, or the blocks'
        codewords would run into the blocks' storage at 300.
    """
    codewords = list(
        range(codeword, codeword + list(frames).count(FLEX_STOP) + 1)
    )
    if codeword < 0o200 or codewords[-1] >= FIRST_BLOCK:
        msg = (
            f"no room for {len(codewords)} codewords at {codeword:o}: "
            f"they go from 200 to {FIRST_BLOCK - 1:o}"
        )
        raise ValueError(msg)
    m = s.machine
    m.reader.mount(list(frames))
    m.b[1] = codeword
    halt = s.call(FORMAT_READ, steps)
    if halt is not Halt.HTR:
        msg = f"*244 did not return: {halt.value} {m.halt_detail}"
        raise RuntimeError(msg)
    return codewords


def format_plot(
    s: Spirel,
    codeword: int,
    *,
    reverse: bool = False,
    repeat: int = 0,
    steps: int = 50_000_000,
) -> Halt:
    """Run *245 (loaded) on the block at CODEWORD.

    REVERSE turns SL9 on, for the display "reversed for poloroid".
    REPEAT, if not 0, goes in X with SL14 on, and the display is drawn
    REPEAT times more.  SL13 is on, "the preferred method" (p.3), so the
    picture ends up in a film frame of its own.

    Returns
    -------
    Halt
        `Halt.HTR` when the program returned.
    """
    m = s.machine
    m.b[1] = codeword
    m.turn_off(SL, REVERSE | light(12) | REPEAT_X_TIMES | REPEAT_UNTIL_OFF)
    m.turn_on(SL, ADVANCE_ON_EXIT)
    if reverse:
        m.turn_on(SL, REVERSE)
    if repeat:
        m.turn_on(SL, REPEAT_X_TIMES)
        m.set_lights(X, repeat & SHORT_MASK)
    return s.call(FORMAT_PLOT, steps)


def prepare_demo(s: Spirel) -> int:
    """Set S up to read `DEMO_TEXT` and draw it; return the driver.

    The driver is ``TSR *244``, ``SB1 @246``, ``TSR *245`` and an HTR to
    itself, and the text's tape is in the reader.  On the lab scope, whose
    picture fades, SL15 is on: *245 draws the text over and over until
    the operator turns SL15 off.  The 611 keeps it, so it is drawn once.
    """
    load_format(s)
    m = s.machine
    m.reader.mount(flex_frames(DEMO_TEXT))
    m.b[1] = 0
    if not m.rules.storage_scope:
        m.turn_on(SL, REPEAT_UNTIL_OFF)
    start = s.take(4)

    def tsr(number: int) -> int:
        return isa.encode(
            setu=1, op=0o40000, aux=0, im=4, ia=1, bm=0, m=number
        )

    sb1 = isa.encode(
        setu=1, op=0o40001, aux=0, im=4, ia=0, bm=0, m=TEXT_CODEWORD
    )
    htr = isa.encode(setu=1, op=0, aux=0, im=4, ia=0, bm=0, m=start + 3)
    m.load_words(start, [tsr(FORMAT_READ), sb1, tsr(FORMAT_PLOT), htr])
    return start

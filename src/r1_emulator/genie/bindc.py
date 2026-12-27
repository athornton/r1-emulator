"""BINDC (*155), SPIREL's binary to decimal conversion, as a stand-in.

*120 FIGDSP calls it for its decimal display modes (102726235 p.15-16,
p.20-22), and SCOPE calls *120 for its axis labels.  Its code is lost
in both SPIRELs (SP64 p.53, SP68 p.94 give only its write-up), so it is
Python.  It is provided only when a run loads SCOPE (planner's call 138),
so that other runs keep their storage layout.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..sample import BLANK, key_hexad
from .reconstruction import used
from .runtime import format_number, return_via_pf

if TYPE_CHECKING:
    from ..cpu import Machine
    from ..spirel import GenieSpirel

__all__ = ["BINDC", "HEXADS", "bindc_hexads", "bindc_text", "install"]

BINDC = 0o155
"""BINDC's program number in both SPIRELs (SP64 p.53, SP68 p.94)."""

HEXADS = 18
"""The length of BINDC's output, in printer hexads (T4 then T5)."""


def bindc_text(word: int) -> str:
    """Return the 18 characters BINDC makes of WORD (call 137).

    RECONSTRUCTION bindc-form: the characters BINDC puts in T4 and T5.
    Evidence: SP64 p.53 and SP68 p.94: 18 printer hexads, a float
    ``±d.d...d±dd`` of "12 decimal digits" and a 2-digit exponent (the
    scan sets an ``e`` before the exponent's sign, which 18 hexads leave
    no room for beside 13 digits), an integer as 1-16 blanks, a sign and
    1-15 digits; 102726235 p.15: *120's decimal field is
    ``±X.XXXXXXXXXXXX±XX``, and *120's corrected code (p.20-21) shows
    BINDC's T4 and T5 as they stand. Ours: a float as PRINT prints it
    without the ``e``, ``+4.690000000000+01``, as DISPLAY shows it
    (reconstruction display-layout); an integer as PRINT prints it
    (``-0`` for minus zero), right-aligned with blanks.
    """
    text = format_number(word)
    if "e" in text:
        return text.replace("e", "")
    return text.rjust(HEXADS)


def bindc_hexads(word: int) -> tuple[int, int]:
    """Return BINDC's T4 and T5 for WORD: `bindc_text` in printer hexads."""
    hexads = [BLANK if c == " " else key_hexad(c) for c in bindc_text(word)]
    t4 = t5 = 0
    for k, hexad in enumerate(hexads):
        if hexad is None:  # pragma: no cover - digits, signs, point
            msg = f"no hexad for {bindc_text(word)[k]!r}"
            raise ValueError(msg)
        if k < HEXADS // 2:
            t4 = t4 << 6 | hexad
        else:
            t5 = t5 << 6 | hexad
    return t4, t5


def install(s: GenieSpirel) -> None:
    """Provide BINDC on S, unless it is there already."""
    if BINDC in s.stand_ins:
        return

    def bindc(m: Machine) -> None:
        """*155: (T4) to 18 printer hexads in T4 and T5; returns through
        PF; T6, T7 and B1-B3 are not changed (SP64 p.53 allows it).
        """
        used(s, "bindc-form")
        m.a[4], m.a[5] = bindc_hexads(m.a[4])
        return_via_pf(m)

    s.native(BINDC, bindc)
    s.stand_ins_named[f"*{BINDC:o}"] = (
        "BINDC: (T4) to 18 printer hexads in T4, T5 (SP64 p.53, SP68 p.94;"
        " planner's call 137)"
    )

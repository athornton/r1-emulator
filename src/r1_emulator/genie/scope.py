"""SCOPE, GENIE's plotter on the storage scope, loaded for a run.

SCOPE is "a Genie-compatible version of the AP1 subroutine GRAPH, *123"
(102726235 p.48); its code survives (p.50-62) and is transcribed in
``programs/genie/scope.ap1``.  It calls *120 FIGDSP for its axis labels,
and *120 calls BINDC (*155), whose code is lost.  `load_scope` puts all
three into a GENIE run whose programs call SCOPE (planner's call 138).
SCOPE runs as written under both GENIE SPIRELs (call 139), so either
dialect's run loads it.
"""

from __future__ import annotations

import importlib.resources
from typing import TYPE_CHECKING

from .. import octfile
from ..asm import name_word
from .bindc import install as install_bindc
from .reconstruction import used

if TYPE_CHECKING:
    from collections.abc import Sequence

    from ..spirel import GenieSpirel
    from .objfile import CompiledProgram

__all__ = ["FIGDSP", "GRAPH", "SCOPE", "calls_scope", "load_scope"]

SCOPE = "SCOPE"
"""The name GENIE programs call SCOPE by (102726235 p.48)."""

GRAPH = 0o123
"""The codeword SCOPE was assembled for: GRAPH's, ``123 ORG`` (p.50)."""

FIGDSP = 0o120
"""*120 FIGDSP's codeword in both SPIRELs (102726235 p.14)."""

_NAME_BITS = ((1 << 30) - 1) << 24  # bits 1-30 of a reference word


def _block(name: str) -> list[int]:
    """Return the words, from word 1, of the package's listing NAME."""
    data = importlib.resources.files("r1_emulator") / "data" / name
    words = octfile.parse(data.read_text())
    return [words.get(k, 0) for k in range(1, max(words) + 1)]


def _reference_words(p: CompiledProgram) -> list[int]:
    """Return P's reference words: its SXREF blocks (1964) or its prefix
    (1967).
    """
    words = list(p.prefix)
    for first, count in p.refs:
        words += p.words[first - 1 : first - 1 + count]
    return words


def calls_scope(programs: Sequence[CompiledProgram]) -> bool:
    """Return whether a run of PROGRAMS needs SCOPE loaded.

    That is when one of them refers to the name SCOPE and none of them is
    named SCOPE: a program the user names SCOPE is theirs (call 138).
    """
    if any(p.name == SCOPE for p in programs):
        return False
    key = name_word(SCOPE)
    return any(
        w & _NAME_BITS == key for p in programs for w in _reference_words(p)
    )


def load_scope(s: GenieSpirel, programs: Sequence[CompiledProgram]) -> bool:
    """Load SCOPE, *120 and BINDC on S if PROGRAMS call SCOPE.

    RECONSTRUCTION scope-load: how SCOPE reaches the machine with a GENIE
    run. Evidence: 102726235 p.48-50 give SCOPE's call and code, and its
    ORG at GRAPH's codeword 123; no source says how a library program was
    loaded with a GENIE run (by the operator, from the library tape).
    Ours: when a program refers to SCOPE and none is named SCOPE, after
    the programs: BINDC (*155) as a stand-in, *120 at codeword 120, and
    SCOPE at codeword 123 with the name SCOPE given the same codeword.

    Returns
    -------
    bool
        Whether SCOPE was loaded.

    Raises
    ------
    ValueError
        If the name SCOPE does not fit in the Symbol Table.
    MemoryError
        If there is no room for the blocks.
    """
    if not calls_scope(programs):
        return False
    used(s, "scope-load")
    install_bindc(s)
    s.load_words(FIGDSP, _block("spirel-120-figdsp.oct"))
    s.load_words(GRAPH, _block("genie-scope.oct"))
    mem = s.machine.mem
    mem[s.define(SCOPE)] = mem[GRAPH]
    return True

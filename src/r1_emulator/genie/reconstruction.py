"""Reconstructions: the parts of GENIE built where no source survives.

The R1 is a broken vessel.  The surviving manuals and listings give its
dimensions and techniques and some of its glaze; the missing pieces are
filled in so that it holds water.  A museum makes such infill a
different colour, and this project's colour is a marker (planner's call
113): a comment or docstring line

    RECONSTRUCTION <id>: <what>. Evidence: <pages>. Ours: <our choice>.

at the code that makes the infill, with ``<id>`` in kebab case, defined
once in ``src/``.  Elsewhere the code names it in lower case, as
``(reconstruction <id>)``.  A marker covers behaviour that a program, or
its printed or punched output, could tell apart from the original's,
where no surviving source says what the original did.  A documented
behaviour done our own way (a Python body for MADD, the loader) is a
stand-in, not a reconstruction, and is not marked.
``docs/genie/reconstructions.md`` has a row for each id.

A run says when it used reconstructed parts (planner's call 114): run-
time code calls `used` where the reconstructed behaviour runs, which
adds the id to the layout's ``reconstructions_used``; `run.RunResult`
carries the set out, and ``r1 genie --run`` ends with `note`'s line on
standard error.  Compile-time reconstructions (code templates and
conventions) are listed on the docs page only.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from ..spirel import genie_spirel

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

    from ..cpu import Machine
    from ..spirel import GenieSpirel

__all__ = ["DOCS_PAGE", "MARKER", "markers", "note", "used", "used_by"]

MARKER = re.compile(r"RECONSTRUCTION ([a-z0-9]+(?:-[a-z0-9]+)*):")
"""A reconstruction's marker; group 1 is its id."""

DOCS_PAGE = "docs/genie/reconstructions.md"
"""The page that lists every reconstruction."""


def markers(root: Path) -> dict[str, Path]:
    """Return the reconstruction ids defined in the ``.py`` files under
    ROOT, with the file that defines each.

    Raises
    ------
    ValueError
        If an id is defined more than once.
    """
    found: dict[str, Path] = {}
    for path in sorted(root.rglob("*.py")):
        for rid in MARKER.findall(path.read_text(encoding="utf-8")):
            if rid in found:
                msg = (
                    f"reconstruction {rid} is defined in {found[rid]}"
                    f" and {path}"
                )
                raise ValueError(msg)
            found[rid] = path
    return found


def note(ids: Iterable[str]) -> str:
    """Return the line ``r1 genie --run`` ends with when a run used the
    reconstructions IDS (planner's call 114).
    """
    names = ", ".join(sorted(set(ids)))
    return (
        f"r1 genie: this run used reconstructed parts: {names}"
        f" (see {DOCS_PAGE})"
    )


def used(s: GenieSpirel, rid: str) -> None:
    """Record that the run on S used reconstruction RID."""
    s.reconstructions_used.add(rid)


def used_by(m: Machine, rid: str) -> None:
    """Record RID for the GENIE layout that M belongs to, if any.

    For the helpers that are handed only the machine (`runtime.fail`,
    `matrices.error_line`).
    """
    s = genie_spirel(m)
    if s is not None:
        used(s, rid)

"""Compile GENIE source to AP1 text and assembled programs.

`compile_source` parses, analyses, generates AP1 for each one-line
function and program (`codegen64.generate`), and assembles each with the
existing assembler (`asm.assemble`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from ..asm import assemble
from .analyse import analyse_set
from .codegen64 import generate
from .dialect import NOT_YET_1967, Dialect, GenieError
from .objfile import CompiledProgram
from .parser import parse

__all__ = ["CompiledSet", "compile_file", "compile_source", "split_ap1"]

_ORG = re.compile(r"\S+\s+ORG\b")


@dataclass
class CompiledSet:
    """The programs compiled from one source, in source order."""

    dialect: Dialect
    programs: list[CompiledProgram] = field(default_factory=list)
    ap1: str = ""
    """Every program's AP1 source, one after another."""
    comments: list[str] = field(default_factory=list)
    """The compiler's comments, such as on unlike types (1964 p.83)."""


def _compiled(name: str, ap1: str, fixed: int | None) -> CompiledProgram:
    """Assemble one program's AP1; find its END and reference words."""
    prog = assemble(ap1)
    end = prog.symbols["END"].value
    refs = [
        a
        for a, text in prog.source.items()
        if a > end + 2 and text.split()[1:2] == ["BCD"]
    ]
    blocks = ((min(refs), len(refs)),) if refs else ()
    return CompiledProgram(
        name, tuple(prog.block()), end, blocks, fixed, ap1
    )


def compile_source(text: str, dialect: Dialect) -> CompiledSet:
    """Compile GENIE source text.

    Raises
    ------
    GenieError
        For an error in the source, or a construct not implemented yet.
        1967 GENIE is not implemented yet.
    """
    if dialect is Dialect.GENIE_1967:
        raise GenieError(0, NOT_YET_1967)
    out = CompiledSet(dialect)
    for dset in parse(text, dialect):
        for info in analyse_set(dset, dialect):
            ap1 = generate(info, dialect)
            own = info.symbols.get(info.name)
            fixed = own.fixed if own is not None else None
            out.programs.append(_compiled(info.name, ap1, fixed))
            out.ap1 += ap1
            out.comments += info.comments
    return out


def compile_file(path: str | Path, dialect: Dialect) -> CompiledSet:
    """Compile a GENIE source file; see `compile_source`."""
    return compile_source(Path(path).read_text(), dialect)


def split_ap1(text: str) -> list[str]:
    """Split AP1 text into one source per program, each from its ORG."""
    sources: list[str] = []
    for line in text.splitlines(keepends=True):
        if _ORG.match(line) or not sources:
            sources.append("")
        sources[-1] += line
    return sources

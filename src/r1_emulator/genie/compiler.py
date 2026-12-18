"""Compile GENIE source to AP1 text and assembled programs.

`compile_source` parses, analyses, generates AP1 for each one-line
function and program (the dialect's `codegen.Generator` subclass), and
assembles each with the existing assembler (`asm.assemble`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from ..asm import assemble
from .analyse import analyse_set
from .codegen import Generator
from .codegen64 import Generator1964
from .dialect import NOT_YET_1967, Dialect, GenieError
from .objfile import CompiledProgram
from .parser import parse

__all__ = ["CompiledSet", "compile_file", "compile_source", "split_ap1"]

_ORG = re.compile(r"\S+\s+ORG\b")
_GENERATORS: dict[Dialect, type[Generator]] = {
    Dialect.GENIE_1964: Generator1964,
}


@dataclass
class CompiledSet:
    """The programs compiled from one source, in source order."""

    dialect: Dialect
    programs: list[CompiledProgram] = field(default_factory=list)
    ap1: str = ""
    """Every program's AP1 source, one after another."""
    comments: list[str] = field(default_factory=list)
    """The compiler's comments, such as on unlike types (1964 p.83)."""


def _compiled(
    name: str,
    ap1: str,
    ref_labels: tuple[str, ...],
    fixed: int | None,
    params: int,
) -> CompiledProgram:
    """Assemble one program's AP1; find its END and reference words."""
    prog = assemble(ap1)
    end = prog.symbols["END"].value
    # The generator writes the reference words as one block, in order.
    blocks = (
        ((prog.symbols[ref_labels[0]].value, len(ref_labels)),)
        if ref_labels
        else ()
    )
    return CompiledProgram(
        name, tuple(prog.block()), end, blocks, fixed, ap1, params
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
    infos = [i for d in parse(text, dialect) for i in analyse_set(d, dialect)]
    generator = _GENERATORS[dialect]
    fast = frozenset(
        i.name
        for i in infos
        if len(i.params) == 1 and i.params[0].name in generator.fast_parameters
    )
    for info in infos:
        gen = generator(info, fast).program()
        own = info.symbols.get(info.name)
        fixed = own.fixed if own is not None else None
        out.programs.append(
            _compiled(info.name, gen.ap1, gen.refs, fixed, len(info.params))
        )
        out.ap1 += gen.ap1
        out.comments += info.comments
    return out


def compile_file(path: str | Path, dialect: Dialect) -> CompiledSet:
    """Compile a GENIE source file; see `compile_source`."""
    return compile_source(Path(path).read_text(), dialect)


def split_ap1(text: str) -> list[str]:
    """Split AP1 text into one source per program, each from its ORG.

    A generated ``.ap1`` must be split so: `asm.assemble` of the whole
    text stops at the first program's END.
    """
    sources: list[str] = []
    for line in text.splitlines(keepends=True):
        if _ORG.match(line) or not sources:
            sources.append("")
        sources[-1] += line
    return sources

"""Compile GENIE source to AP1 text and assembled programs.

`compile_source` parses, analyses, generates AP1 for each one-line
function and program (the dialect's `codegen.Generator` subclass), and
assembles each with the existing assembler (`asm.assemble`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from ..asm import ap2_name, assemble
from .analyse import ProgramInfo, analyse_set
from .analyse_complex import parameter_words
from .codegen import Generated, Generator
from .codegen64 import Generator1964
from .codegen67 import Generator1967
from .dialect import Dialect
from .nodes import DefinitionSet, FunctionDef, Program
from .objfile import CompiledProgram
from .parser import parse
from .rules import rules_for

__all__ = [
    "CompiledSet",
    "compile_file",
    "compile_source",
    "generate_program",
    "split_ap1",
]

_ORG = re.compile(r"\S+\s+ORG\b")
_GENERATORS: dict[Dialect, type[Generator]] = {
    Dialect.GENIE_1964: Generator1964,
    Dialect.GENIE_1967: Generator1967,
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
    """Assemble one program's AP1; find its END and reference words.

    The reference words are either one block after the code (1964), or
    the prefix, every location at or below 0 (1967; planner's call 43).
    """
    prog = assemble(ap1)
    end = prog.symbols["END"].value
    prefix = tuple(prog.words[k] for k in sorted(prog.words) if k <= 0)
    # The generator writes the reference words as one block, in order.
    blocks = (
        ((prog.symbols[ref_labels[0]].value, len(ref_labels)),)
        if ref_labels and not prefix
        else ()
    )
    return CompiledProgram(
        name, tuple(prog.block()), end, blocks, fixed, ap1, params, prefix
    )


def _fast_callees(
    sets: list[DefinitionSet], dialect: Dialect
) -> dict[str, str]:
    """Return the programs of the compile whose single parameter is a fast
    register, each with its register (AP1 spelling; planner's call 77).
    """
    fast = rules_for(dialect).fast_parameters
    units: list[Program | FunctionDef] = []
    for d in sets:
        units += [*d.programs, *d.functions]
    return {
        ap2_name(u.name): ap2_name(u.params[0])
        for u in units
        if len(u.params) == 1 and ap2_name(u.params[0]) in fast
    }


def generate_program(
    info: ProgramInfo, fast_callees: frozenset[str] = frozenset()
) -> str:
    """Return the AP1 text of one analysed program in its dialect.

    Raises
    ------
    GenieError
        For a construct not implemented yet.
    """
    return _generate(info, fast_callees).ap1


def _generate(info: ProgramInfo, fast_callees: frozenset[str]) -> Generated:
    return _GENERATORS[info.dialect](info, fast_callees).program()


def compile_source(text: str, dialect: Dialect) -> CompiledSet:
    """Compile GENIE source text.

    Raises
    ------
    GenieError
        For an error in the source, or a construct not implemented yet.
    """
    out = CompiledSet(dialect)
    sets = parse(text, dialect)
    callees = _fast_callees(sets, dialect)
    infos = [
        i for d in sets for i in analyse_set(d, dialect, fast_callees=callees)
    ]
    fast = frozenset(callees)
    params = {info.name: info.params for info in infos}
    for info in infos:
        info.callees = params
        gen = _generate(info, fast)
        own = info.symbols.get(info.name)
        fixed = own.fixed if own is not None else None
        out.programs.append(
            _compiled(
                info.name,
                gen.ap1,
                gen.refs,
                fixed,
                parameter_words(info.params),
            )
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

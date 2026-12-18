"""Compiled GENIE programs and the multi-program ``.oct`` file.

Each program in the file is a header line (planner's call 7)::

    # genie program NAME end=OOO fixed=OOO|- refs=FFF+NNN,...|- [prefix=K]

followed by its words in the listing format of ``programs/*.oct``.  The
numbers are octal.  ``prefix=K`` is written only for a program with K > 0
reference words before word 1, as 1967 GENIE programs have them
(planner's call 43); they are listed at -(K-1) ... 0, so 1964 files are
unchanged.  `octfile.parse` skips ``#`` lines, so ``r1 disasm`` still
reads a file of one program.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .. import octfile
from ..asm import assemble
from ..word import to_octal

if TYPE_CHECKING:
    from collections.abc import Sequence

__all__ = ["CompiledProgram", "dumps", "loads"]

_HEADER = re.compile(
    r"# genie program (?P<name>\S+) end=(?P<end>[0-7]+) "
    r"fixed=(?P<fixed>[0-7]+|-) refs=(?P<refs>\S+)"
    r"(?: prefix=(?P<prefix>[0-7]+))?"
)


@dataclass(frozen=True)
class CompiledProgram:
    """One compiled program, relocatable from word 1.

    ``refs`` are the blocks of reference words, ``(first, count)``, that
    SXREF links (1964 p.49-51); ``fixed`` is a codeword address given by
    ``LET #NAME=+addr`` (p.15), else the program is loaded by name.
    ``prefix`` holds the reference words before word 1, at relative
    -(k-1) ... 0, of a 1967 GENIE program (planner's call 43; AL p.38).
    """

    name: str  # AP1 spelling, <= 5 characters
    words: tuple[int, ...]  # relative 1..n
    end: int  # relative address of the END sequence's first order
    refs: tuple[tuple[int, int], ...]  # SXREF blocks (first, count)
    fixed: int | None = None
    ap1: str = ""  # this program's AP1 source
    params: int | None = None  # number of parameters; None if not known
    prefix: tuple[int, ...] = ()  # reference words at -(k-1) ... 0


def _header(p: CompiledProgram) -> str:
    fixed = "-" if p.fixed is None else f"{p.fixed:o}"
    refs = ",".join(f"{a:o}+{n:o}" for a, n in p.refs) or "-"
    prefix = f" prefix={len(p.prefix):o}" if p.prefix else ""
    return (
        f"# genie program {p.name} end={p.end:o} fixed={fixed} refs={refs}"
        f"{prefix}"
    )


def _listing(p: CompiledProgram) -> str:
    if p.ap1:
        return assemble(p.ap1).listing()
    first = 1 - len(p.prefix)
    words = enumerate((*p.prefix, *p.words), first)
    width = len(f"{len(p.words):o}")
    if p.prefix:
        width = max(width, len(f"-{-first:o}"))
    return "".join(
        f"{f'{k:o}' if k >= 0 else f'-{-k:o}':<{width + 1}} {to_octal(w)}\n"
        for k, w in words
    )


def dumps(programs: Sequence[CompiledProgram]) -> str:
    """Return the ``.oct`` text of PROGRAMS."""
    return "".join(f"{_header(p)}\n{_listing(p)}" for p in programs)


def loads(text: str) -> list[CompiledProgram]:
    """Read the programs of a ``.oct`` text written by `dumps`.

    The AP1 source and the parameter count are not in the file, so
    ``ap1`` is empty and ``params`` is `None`.  The words listed at
    -(k-1) ... 0 are the prefix; there must be ``prefix=k`` of them.

    Raises
    ------
    ValueError
        If a word line comes before the first header, or a line is bad.
    """
    programs: list[CompiledProgram] = []
    header: re.Match[str] | None = None
    body: list[str] = []

    def flush() -> None:
        if header is None:
            if octfile.parse("\n".join(body)):
                msg = "words before the first '# genie program' line"
                raise ValueError(msg)
            return
        words = octfile.parse("\n".join(body))
        n = max(words, default=0)
        refs: tuple[tuple[int, int], ...] = ()
        if header["refs"] != "-":
            refs = tuple(
                (int(a, 8), int(c, 8))
                for a, c in (r.split("+") for r in header["refs"].split(","))
            )
        k = int(header["prefix"] or "0", 8)
        if any(a <= -k for a in words):
            msg = f"{header['name']}: words before its prefix of {k:o}"
            raise ValueError(msg)
        programs.append(
            CompiledProgram(
                header["name"],
                tuple(words.get(a, 0) for a in range(1, n + 1)),
                int(header["end"], 8),
                refs,
                None if header["fixed"] == "-" else int(header["fixed"], 8),
                prefix=tuple(words.get(a, 0) for a in range(1 - k, 1)),
            )
        )

    for line in text.splitlines():
        if m := _HEADER.fullmatch(line.strip()):
            flush()
            header, body = m, []
        else:
            body.append(line)
    flush()
    return programs

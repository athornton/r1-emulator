"""Helpers for the GENIE tests: order fields, compiling, reading results."""

from __future__ import annotations

import math
import re
from typing import TYPE_CHECKING

from r1_emulator.asm import ap2_name, assemble
from r1_emulator.genie import Dialect
from r1_emulator.genie.compiler import CompiledSet, compile_source

if TYPE_CHECKING:
    from r1_emulator.genie.objfile import CompiledProgram
    from r1_emulator.spirel import GenieSpirel1964

__all__ = [
    "assert_printout",
    "compile64",
    "fields",
    "load_all",
    "program",
    "value_of",
]

_FLOAT_TOKEN = re.compile(r"[+-]\d\.\d{12}e[+-]\d\d")


def fields(word: int) -> tuple[int, int, int, int, int, int]:
    """Return an order's (SETU, OP, AUX, IM, IA, BM) fields."""
    return (
        word >> 48 & 0o77,
        word >> 33 & 0o77777,
        word >> 27 & 0o77,
        word >> 24 & 7,
        word >> 23 & 1,
        word >> 15 & 0o377,
    )


def compile64(text: str) -> CompiledSet:
    """Compile 1964 GENIE source."""
    return compile_source(text, Dialect.GENIE_1964)


def program(cs: CompiledSet, name: str) -> CompiledProgram:
    """Return the compiled program NAME (AP1 spelling) of a set."""
    return next(p for p in cs.programs if p.name == name)


def load_all(s: GenieSpirel1964, cs: CompiledSet) -> None:
    """Load every program of a set, as SPIREL's symbolic load does."""
    for p in cs.programs:
        s.load_program(p.name, list(p.words), p.refs, p.fixed)


def value_of(
    s: GenieSpirel1964, cs: CompiledSet, program_name: str, name: str
) -> int:
    """Return the word at an internal scalar's label in a loaded program.

    NAME is a GENIE name (or a compiler name such as ``←T7ST``).
    """
    p = program(cs, program_name)
    key = name if name.startswith("←") else ap2_name(name)
    relative = assemble(p.ap1).symbols[key[:6]].value
    address = p.fixed if p.fixed is not None else s.lookup(p.name)
    assert address is not None, f"{p.name} is not loaded"
    first = s.block(address)[0]
    return s.machine.mem[first + relative - 1]


def assert_printout(
    got: list[str],
    want: list[str],
    *,
    rel: float = 1e-11,
    abs_tol: float = 1e-14,
) -> None:
    """Compare printer lines: floats in SPIREL's form within a tolerance,
    every other token exactly.
    """
    assert len(got) == len(want), f"{len(got)} lines, want {len(want)}"
    for k, (g, w) in enumerate(zip(got, want, strict=True)):
        gt, wt = g.split(), w.split()
        assert len(gt) == len(wt), f"line {k}: {g!r} vs {w!r}"
        for a, b in zip(gt, wt, strict=True):
            if _FLOAT_TOKEN.fullmatch(a) and _FLOAT_TOKEN.fullmatch(b):
                assert math.isclose(
                    float(a), float(b), rel_tol=rel, abs_tol=abs_tol
                ), f"line {k}: {a} vs {b}"
            else:
                assert a == b, f"line {k}: {g!r} vs {w!r}"

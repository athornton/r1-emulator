"""Helpers for the GENIE tests: order fields, compiling, reading results."""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import TYPE_CHECKING

from r1_emulator.asm import ap2_name, assemble, printer_char
from r1_emulator.genie import Dialect
from r1_emulator.genie.compiler import CompiledSet, compile_source
from r1_emulator.genie.run import RunResult, run_1967
from r1_emulator.word import SHORT_MASK

if TYPE_CHECKING:
    from r1_emulator.genie.objfile import CompiledProgram
    from r1_emulator.spirel import GenieSpirel, GenieSpirel1964, Spirel1968

__all__ = [
    "active_words",
    "assert_printout",
    "call_targets",
    "compile64",
    "compile67",
    "fields",
    "invert_reference",
    "load_all",
    "program",
    "run_pfit",
    "value_of",
]

_FLOAT_TOKEN = re.compile(r"[+-]\d\.\d{12}e[+-]\d\d")
_PROGRAMS = Path(__file__).parents[2] / "programs" / "genie"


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


def compile67(text: str) -> CompiledSet:
    """Compile 1967 GENIE source."""
    return compile_source(text, Dialect.GENIE_1967)


_TSR, _TRA = 0o40000, 0o01000
_CC = 1  # BM field of a CC-relative address


def prefix_name(word: int) -> str:
    """Return the name in a reference word's bits 1-30, blanks dropped."""
    codes = [word >> (48 - 6 * k) & 0o77 for k in range(5)]
    return "".join(printer_char(c) for c in codes).rstrip()


def call_targets(p: CompiledProgram) -> list[str]:
    """Return the targets of the indirect TSR and TRA orders from word 1
    to END, the first order of the END sequence, inclusive.

    A target through a codeword below 300 is written ``*nnn``; one
    through a reference word (CC-relative, into the prefix before word
    1) is the name in that word.
    """
    targets = []
    k_ref = len(p.prefix)
    for k in range(1, p.end + 1):
        w = p.words[k - 1]
        _, op, _, _, ia, bm = fields(w)
        m = w & 0o77777
        if op not in (_TSR, _TRA) or not ia:
            continue
        if bm == 0 and m < 0o300:
            targets.append(f"*{m:o}")
        elif bm == _CC:
            offset = m - 0o77777 if m >> 14 else m
            at = k + 1 + offset
            assert -k_ref < at <= 0, (
                f"word {k:o}: target {at} is not a reference word"
            )
            targets.append(prefix_name(p.prefix[at + k_ref - 1]))
    return targets


def program(cs: CompiledSet, name: str) -> CompiledProgram:
    """Return the compiled program NAME (AP1 spelling) of a set."""
    return next(p for p in cs.programs if p.name == name)


def load_all(s: GenieSpirel1964, cs: CompiledSet) -> None:
    """Load every program of a set, as SPIREL's symbolic load does."""
    for p in cs.programs:
        s.load_program(p.name, list(p.words), p.refs, p.fixed)


def value_of(
    s: GenieSpirel, cs: CompiledSet, program_name: str, name: str
) -> int:
    """Return the word at an internal scalar's label in a loaded program.

    NAME is a GENIE name (or a compiler name such as ``←T7ST``).
    """
    p = program(cs, program_name)
    key = name if name.startswith("←") else ap2_name(name)
    relative = assemble(p.ap1).symbols[key[:6]].value
    address = p.fixed if p.fixed is not None else s.lookup(p.name)
    assert address is not None, f"{p.name} is not loaded"
    return s.machine.mem[s.word_one(address) + relative - 1]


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


def run_pfit(data: str) -> RunResult[Spirel1968]:
    """Compile PFIT and its driver and run RUNPF with DATA's file."""
    pfit = compile67((_PROGRAMS / "1967-pfit.genie").read_text())
    driver = compile67((_PROGRAMS / "1967-pfit-driver.genie").read_text())
    return run_1967(
        [*pfit.programs, *driver.programs],
        entry="RUNPF",
        data=(_PROGRAMS / data).read_text(),
    )


def invert_reference(m: list[list[complex]]) -> list[list[complex]] | None:
    """Return INVERT's result for M, line by line as transcribed
    (`programs/genie/1967-invert.genie`, 1967 p.77-78; the listing's
    octal line numbers in the comments), or None on the singular path.

    Full pivoting by modulus (lines 15-27), the row and column swaps by
    GG and HH (31-44), the exchange step into NEW (45-63), and the
    unscramble from the last pivot back (65-103).  Python's complex
    arithmetic stands in for CADD, CMPY and CDIV.
    """
    n = len(m)
    r = range(1, n + 1)
    # Index from 1, as GENIE does: row and column 0 are unused.
    a = [[0j] * (n + 1)] + [[0j, *map(complex, row)] for row in m]
    new = [[0j] * (n + 1) for _ in range(n + 1)]
    roww, coll = [0] * (n + 1), [0] * (n + 1)

    def swap_rows(i: int, k: int) -> None:  # lines 33-37, 76-102
        for d in r:
            a[i][d], a[k][d] = a[k][d], a[i][d]

    def swap_columns(j: int, k: int) -> None:  # lines 40-44, 71-75
        for d in r:
            a[d][j], a[d][k] = a[d][k], a[d][j]

    def pivot(c: int) -> tuple[float, int, int]:  # lines 16-27
        gmod, gg, hh = 0.0, c, c
        for d in range(c, n + 1):
            for e in range(c, n + 1):
                kmod = abs(a[d][e])  # line 22: MOD
                if kmod <= gmod:  # line 23
                    continue
                gg, hh, gmod = d, e, kmod
        return gmod, gg, hh

    for c in r:  # line 15
        gmod, gg, hh = pivot(c)
        if gmod <= 1.0e-12:  # line 30: to BYE
            return None
        coll[c], roww[c] = gg, hh  # lines 31-32
        swap_rows(c, gg)
        swap_columns(c, hh)
        new[c][c] = (1.0 + 0j) / a[c][c]  # line 45
        for d in r:  # lines 46-51
            if d != c:
                new[d][c] = a[d][c] / a[c][c]
        for d in r:  # lines 52-55
            if d != c:
                new[c][d] = -(a[c][d] / a[c][c])
        for d in r:  # lines 56-63
            for e in r:
                if c not in (d, e):
                    new[d][e] = a[d][e] + new[c][e] * a[d][c]
        a = [row.copy() for row in new]  # line 64
    for c in reversed(r):  # line 66
        hh, gg = coll[c], roww[c]  # lines 67, 70
        swap_columns(c, hh)
        swap_rows(c, gg)
    return [a[i][1:] for i in r]  # line 104


def active_words(s: GenieSpirel) -> int:
    """Return the words of STEX's domain not counted free in (100)."""
    mem = s.machine.mem
    return mem[0o102] - mem[0o101] - (mem[0o100] >> 39 & SHORT_MASK)

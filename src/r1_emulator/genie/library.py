"""The 1964 GENIE vocabulary: library functions and reserved names.

A leaf module: `parser` and `analyse` both import it.  Library entries are
keyed by AP1 spelling (`asm.ap2_name` of the source name), since the
compiler keeps only five characters (1964 p.6).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

__all__ = [
    "FAST_PARAMETERS_1964",
    "LIBRARY_1964",
    "PRIVATE_REFUSED",
    "VOCABULARY_1964",
    "LibraryFunction",
    "Shape",
    "Type",
]


class Type(Enum):
    """The type of a 1964 GENIE value (1964 p.10-11)."""

    INTEGER = "integer"
    FLOAT = "floating point"
    BOOLEAN = "Boolean"


class Shape(Enum):
    """The shape of a 1964 GENIE value (1964 p.10)."""

    SCALAR = "scalar"
    VECTOR = "vector"
    MATRIX = "matrix"


@dataclass(frozen=True)
class LibraryFunction:
    """A function known to 1964 GENIE (1964 p.14), at a fixed codeword.

    Parameters
    ----------
    name
        The AP1 spelling, five characters at most.
    codeword
        The codeword address in Genie SPIREL (1964 p.54).
    args
        The shape of each argument.
    result
        The result's type for a scalar result, or the result's shape for a
        non-scalar one.  For an explicit-only routine it is the shape of
        what it creates (VSPACE, MSPACE), or SCALAR for CONTROL.
    explicit_only
        True if it may be used only with EXECUTE.
    """

    name: str
    codeword: int
    args: tuple[Shape, ...]
    result: Type | Shape
    explicit_only: bool = False


def _entries() -> dict[str, LibraryFunction]:
    s, v, m = Shape.SCALAR, Shape.VECTOR, Shape.MATRIX
    entries = [
        LibraryFunction(name, 0o200 + k, (s,), Type.FLOAT)
        for k, name in enumerate(
            ["SIN", "COS", "SQR", "EXP", "LOG", "ATAN", "TAN", "COT"]
        )
    ]
    entries += [
        # LENGTH and ROW are the same routine (1964 p.14, p.54).
        LibraryFunction("LENGT", 0o210, (v,), Type.INTEGER),
        LibraryFunction("ROW", 0o210, (m,), Type.INTEGER),
        LibraryFunction("COL", 0o211, (m,), Type.INTEGER),
        LibraryFunction("FIX", 0o217, (s,), Type.INTEGER),
        LibraryFunction("INV", 0o224, (m,), m),
        LibraryFunction("TRAN", 0o225, (m,), m),
        LibraryFunction("EVEN", 0o227, (s,), Type.BOOLEAN),
        LibraryFunction("VSPAC", 0o213, (v, s), v, explicit_only=True),
        LibraryFunction("MSPAC", 0o214, (m, s, s), m, explicit_only=True),
        LibraryFunction("CONTR", 0o230, (s, s, s, s), s, explicit_only=True),
    ]
    return {e.name: e for e in entries}


LIBRARY_1964: dict[str, LibraryFunction] = _entries()
"""The functions on 1964 p.14, keyed by AP1 spelling."""

VOCABULARY_1964 = frozenset(
    [
        "and",
        "ATAN",
        "B1",
        "B2",
        "B3",
        "B4",
        "B5",
        "B6",
        "BCD",
        "BOOLE",
        "CC",
        "COL",
        "CONTR",
        "COS",
        "COT",
        "DATA",
        "DEFIN",
        "END",
        "EOV",
        "EVEN",
        "EXECU",
        "EXP",
        "FALSE",
        "FIX",
        "FOR",
        "FUNCT",
        "I",
        "if",
        "IL",
        "INTEG",
        "INV",
        "LENGT",
        "LET",
        "LOG",
        "MATRI",
        "MSPAC",
        "not",
        "NEO",
        "NUMBE",
        "or",
        "PF",
        "PRINT",
        "PUNCH",
        "R",
        "READ",
        "REM",
        "REPEA",
        "RESUL",
        "ROW",
        "S",
        "SCALA",
        "SIN",
        "SL",
        "SQR",
        "T4",
        "T5",
        "T6",
        "T7",
        "TAN",
        "TRAN",
        "TRUE",
        "U",
        "VECTO",
        "VSPAC",
        "WAIT",
        "X",
        "Z",
    ]
)
"""The names on 1964 p.7, which "may not be used by the coder as private
names", in their retained (five-character) spelling."""

PRIVATE_REFUSED = frozenset("IRSUXZ")
"""Vocabulary names refused wherever they appear as a GENIE name: the
registers that have no use in the GENIE language (planner's call 15).  The
other register names keep the uses the manual gives them (T4-T7, B3-B5:
1964 p.34; SL, IL: p.21; CC: p.27)."""

FAST_PARAMETERS_1964 = frozenset({"T4", "T5", "T6", "B3", "B4", "B5"})
"""The registers a program's single "fast" parameter may be (1964 p.77).

It is the register used as itself, not a private name, so p.7 does not
refuse it.  T7 is never usable (p.47, p.102); B1 and B2 are the
compiler's (p.34).  A register among two or more parameters is refused
by p.7."""

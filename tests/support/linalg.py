"""Exact linear algebra for the tests: an oracle for the matrix stand-ins.

Test-only.  Every value is a `fractions.Fraction`, so results do not
depend on the order of the arithmetic or on rounding (ruling F20); the
stand-ins work in floats.  Elimination is Gauss-Jordan, choosing as pivot
the first row with a non-zero element, which in exact arithmetic is
enough.
"""

from __future__ import annotations

from fractions import Fraction
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

__all__ = [
    "Matrix",
    "determinant",
    "fractions",
    "identity",
    "inverse",
    "power",
    "product",
    "solve",
    "transpose",
]

type Matrix = list[list[Fraction]]


def fractions(values: Sequence[Sequence[float | int]]) -> Matrix:
    """Return VALUES as exact fractions (a float's exact binary value)."""
    return [[Fraction(x) for x in row] for row in values]


def identity(n: int) -> Matrix:
    """Return the unit matrix of order N."""
    return [[Fraction(int(i == j)) for j in range(n)] for i in range(n)]


def transpose(a: Matrix) -> Matrix:
    """Return A transposed."""
    return [list(col) for col in zip(*a, strict=True)]


def product(a: Matrix, b: Matrix) -> Matrix:
    """Return A times B."""
    return [
        [
            sum((r[t] * b[t][j] for t in range(len(b))), Fraction(0))
            for j in range(len(b[0]))
        ]
        for r in a
    ]


def _reduce(a: Matrix, b: Matrix) -> tuple[Matrix, Fraction] | None:
    """Reduce [A | B], A square, to [I | X]; return X and det A, or None
    if A is singular.
    """
    n = len(a)
    work = [[*a[i], *b[i]] for i in range(n)]
    det = Fraction(1)
    for k in range(n):
        pivot = next((i for i in range(k, n) if work[i][k] != 0), None)
        if pivot is None:
            return None
        if pivot != k:
            work[k], work[pivot] = work[pivot], work[k]
            det = -det
        p = work[k][k]
        det *= p
        work[k] = [x / p for x in work[k]]
        for i in range(n):
            if i != k:
                f = work[i][k]
                work[i] = [
                    x - f * y for x, y in zip(work[i], work[k], strict=True)
                ]
    return [row[n:] for row in work], det


def inverse(a: Matrix) -> Matrix:
    """Return the inverse of the square matrix A."""
    reduced = _reduce(a, identity(len(a)))
    if reduced is None:
        msg = "singular matrix"
        raise ZeroDivisionError(msg)
    return reduced[0]


def determinant(a: Matrix) -> Fraction:
    """Return the determinant of the square matrix A."""
    reduced = _reduce(a, [[] for _ in a])
    return Fraction(0) if reduced is None else reduced[1]


def solve(a: Matrix, b: Sequence[Fraction]) -> list[Fraction]:
    """Return x with A x = B, A square and not singular."""
    reduced = _reduce(a, [[x] for x in b])
    if reduced is None:
        msg = "singular matrix"
        raise ZeroDivisionError(msg)
    return [row[0] for row in reduced[0]]


def power(a: Matrix, k: int) -> Matrix:
    """Return the square matrix A to the integer power K."""
    base = inverse(a) if k < 0 else a
    out = identity(len(a))
    for _ in range(abs(k)):
        out = product(out, base)
    return out

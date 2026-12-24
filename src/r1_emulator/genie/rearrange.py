"""Reorder compound commands and rearrange formulae (1964 p.19, p.88-89).

`reorder` gives the equations of a compound command in coded order
(1964 p.19).  `rearrange_in` (1964 p.88-89) and `temporaries` serve the
code generator: `rearrange_in` rearranges only the numeric scalar
strings, leaving those in `ProgramInfo.as_written` (Boolean or
non-scalar strings) in the given order.  `analyse` re-exports all four.

Choices where the manual is silent (each is also noted where it is made):

- A cycle among equations 2..n of a compound command codes the
  highest-numbered remaining equation first (p.19 "preference ... from
  right to left").
- Rearrangement (p.88-89) applies to numeric scalar strings only.  A
  Boolean string, or one with a non-scalar term, keeps its given order:
  p.88-89 speak of "arithmetic formulae", and commuting would put a
  unary minus on a Boolean (refused by p.22 rule 10) or commute a matrix
  product.
- In `rearrange`, an element with name or number subscripts counts as a
  simple variable (p.22 rule 8 makes it "an element"), and a divisor
  never leads a x// string.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence
from typing import TYPE_CHECKING, cast

from .. import asm
from .nodes import (
    Abs,
    Address,
    And,
    ArithOp,
    ArrayRef,
    BinOp,
    Call,
    Complex,
    Equation,
    Expr,
    Flag,
    Name,
    Neg,
    Not,
    Num,
    Or,
    Power,
    Pred,
    Rel,
    Sub,
)

if TYPE_CHECKING:
    from .analyse import ProgramInfo
    from .library import Shape

__all__ = ["rearrange", "rearrange_in", "reorder", "temporaries"]

_CALL_TEMPORARIES = 9  # a call destroys T4-T7 (1964 p.80-81)


def _key(name: str) -> str:
    return asm.ap2_name(name)


# ------------------------------------------------------------ reordering


def _names(e: Expr | Pred, key: Callable[[str], str] = _key) -> set[str]:
    """Return the keys of the variables E mentions."""
    match e:
        case Name(name=n):
            return {key(n)}
        case Sub(base=b, indices=ix):
            return {key(b)}.union(*(_names(i, key) for i in ix))
        case ArrayRef(inner=inner, indices=ix):
            return _names(inner, key).union(*(_names(i, key) for i in ix))
        case Call(args=args):
            return set().union(*(_names(a, key) for a in args))
        case Neg(e=x) | Abs(e=x) | Not(e=x):
            return _names(x, key)
        case BinOp(left=lhs, right=rhs) | Rel(left=lhs, right=rhs):
            return _names(lhs, key) | _names(rhs, key)
        case Power(base=b, exponent=x) | Complex(re=b, im=x):
            return _names(b, key) | _names(x, key)
        case And(l=lhs, r=rhs) | Or(l=lhs, r=rhs):
            return _names(lhs, key) | _names(rhs, key)
        case Num() | Address() | Flag():
            return set()


def _target_key(target: Name | Sub, key: Callable[[str], str] = _key) -> str:
    return key(target.name if isinstance(target, Name) else target.base)


def reorder(
    equations: Sequence[Equation], key: Callable[[str], str] = _key
) -> list[Equation]:
    """Return the equations of a compound command in coded order.

    1964 p.19: with no interdependencies, the given order.  Otherwise the
    first equation is coded last, and equations 2..n are coded by taking,
    again and again, the highest-numbered uncoded one whose dependencies
    among 2..n are coded.  A cycle takes the highest-numbered remaining
    one (the manual is silent; it prefers "right to left").

    KEY maps a source name to the name it stands for: by default its AP1
    spelling.  The analyser passes one that also follows LET aliases, since
    ``LET ALPHA=BETA`` substitutes BETA for ALPHA "throughout the
    program" (p.16).
    """
    eqs = list(equations)
    keys = [_target_key(eq.target, key) for eq in eqs]
    uses = [_names(eq.value, key) for eq in eqs]
    dependent = any(
        keys[j] in uses[i]
        for i in range(len(eqs))
        for j in range(len(eqs))
        if i != j
    )
    if not dependent:
        return eqs
    pending = list(range(1, len(eqs)))
    coded: list[int] = []
    while pending:
        ready = [
            i
            for i in pending
            if not any(keys[j] in uses[i] for j in pending if j != i)
        ]
        pick = max(ready or pending)
        pending.remove(pick)
        coded.append(pick)
    return [eqs[i] for i in coded] + [eqs[0]]


# ------------------------------------------------------- rearrangement


def _pair(left: int, right: int) -> int:
    return left + 1 if left == right else max(left, right)


def temporaries(expr: Expr) -> int:
    """Return the temporary stores EXPR needs (the Sethi-Ullman number).

    A leaf needs none; a unary inflection as many as its operand; a binary
    operation l+1 when both sides need l, else the larger.  A subscripted
    name needs what its subscripts need (they go to B1-B5, p.22 rule 9).
    A call counts 9, because it destroys T4-T7.
    """
    match expr:
        case Num() | Name() | Address():
            return 0
        case Sub(indices=ix):
            return max((temporaries(i) for i in ix), default=0)
        case Neg(e=x) | Abs(e=x) | Not(e=x):
            return temporaries(x)
        case BinOp(left=lhs, right=rhs) | Rel(left=lhs, right=rhs):
            return _pair(temporaries(lhs), temporaries(rhs))
        case Power(base=b, exponent=x) | Complex(re=b, im=x):
            return _pair(temporaries(b), temporaries(x))
        case ArrayRef(inner=inner, indices=ix):
            return max(temporaries(i) for i in (inner, *ix))
        case Call():
            return _CALL_TEMPORARIES


def _is_constant(e: Expr) -> bool:
    return isinstance(e, Num) or (isinstance(e, Neg) and _is_constant(e.e))


def _integer_constant(e: Expr) -> int | None:
    """Return the value of an integer expression of numbers, or None.

    Division truncates toward zero (our choice); a division by zero or a
    negative power is left to the run.  So is a power whose exponent
    passes 64 and any value of 2^47 or more in size, outside a word's
    integer range: the fold is bounded, so a nested power such as
    ``9^(9^(9^9))`` cannot stall the compiler (our choice).
    """
    value = _unbounded_constant(e)
    if value is None or abs(value) >= _FOLD_LIMIT:
        return None
    return value


_FOLD_LIMIT = 1 << 47  # INTEGER_RANGE: an integer is the 48-bit mantissa
_FOLD_EXPONENT = 64


def _unbounded_constant(e: Expr) -> int | None:
    """`_integer_constant` of E, its operands each within the bound."""
    match e:
        case Num(kind="int" | "octal", value=v):
            return int(v)
        case Neg(e=x):
            inner = _integer_constant(x)
            return None if inner is None else -inner
        case Abs(e=x):
            inner = _integer_constant(x)
            return None if inner is None else abs(inner)
        case Power(base=lhs, exponent=rhs):
            a, b = _integer_constant(lhs), _integer_constant(rhs)
            if a is None or b is None or not 0 <= b <= _FOLD_EXPONENT:
                return None
            return a**b
        case BinOp(op=op, left=lhs, right=rhs):
            a, b = _integer_constant(lhs), _integer_constant(rhs)
            if a is None or b is None or (op == "/" and b == 0):
                return None
            if op == "/":
                q = abs(a) // abs(b)
                return -q if (a < 0) != (b < 0) else q
            return {"+": a + b, "-": a - b, "*": a * b}[op]
        case _:
            return None


def _is_simple(e: Expr) -> bool:
    """Say whether E is a name, or an element with simple subscripts."""
    if isinstance(e, Name | Address):
        return True
    return isinstance(e, Sub) and all(
        isinstance(i, Name | Num) for i in e.indices
    )


def _rank(term: tuple[str, Expr]) -> tuple[int, int]:
    e = term[1]
    if _is_constant(e):
        return (0, 0)
    if _is_simple(e):
        return (2, 0)
    return (1, -temporaries(e))


def _flatten(e: Expr, ops: str) -> list[tuple[str, Expr]]:
    if isinstance(e, BinOp) and e.op in ops:
        return [*_flatten(e.left, ops), (e.op, e.right)]
    return [(ops[0], e)]


def _signed(op: str, e: Expr) -> tuple[str, Expr]:
    """Fold a unary minus into a term's sign in a +/- string."""
    while isinstance(e, Neg) and not _is_constant(e):
        op = "-" if op == "+" else "+"
        e = e.e
    return op, e


def _string(
    expr: BinOp, keep: Collection[Expr], shapes: dict[int, Shape] | None
) -> Expr:
    """Rearrange one +/- or x// string (1964 p.88-89).

    Constants go left, then complex terms by temporaries needed (most
    first, stable), then simple names (stable).  Each term keeps its sign
    or operation.  A leading minus becomes a unary minus.  A divisor
    cannot lead a x// string (there is no reciprocal in GENIE), so the
    first multiplied term in the sorted order leads instead (the manual
    is silent).
    """
    additive = expr.op in "+-"
    ops = "+-" if additive else "*/"
    if any(n in keep for n in _chain(expr, ops)):
        return BinOp(
            expr.op,
            _walk(expr.left, keep, shapes),
            _walk(expr.right, keep, shapes),
        )
    items = _flatten(expr, ops)
    if additive:
        items = [_signed(op, e) for op, e in items]
    items = [(op, _walk(e, keep, shapes)) for op, e in items]
    items = sorted(items, key=_rank)
    if not additive and items[0][0] == "/":
        lead = next(k for k, (op, _) in enumerate(items) if op == "*")
        items.insert(0, items.pop(lead))
    op, first = items[0]
    acc: Expr = Neg(first) if op == "-" else first
    for op, e in items[1:]:
        acc = BinOp(cast("ArithOp", op), acc, e)
    return acc


def _chain(e: Expr, ops: str) -> list[BinOp]:
    """Return the operations of the string whose last operation is E."""
    out: list[BinOp] = []
    while isinstance(e, BinOp) and e.op in ops:
        out.append(e)
        e = e.left
    return out


def _walk(  # noqa: C901 (one case a node)
    expr: Expr, keep: Collection[Expr], shapes: dict[int, Shape] | None
) -> Expr:
    match expr:
        case BinOp():
            return _string(expr, keep, shapes)
        case Neg(e=x):
            return Neg(_walk(x, keep, shapes))
        case Abs(e=x):
            return Abs(_walk(x, keep, shapes))
        case Not(e=x):
            return Not(_walk(x, keep, shapes))
        case Power(base=b, exponent=x):
            return Power(_walk(b, keep, shapes), _walk(x, keep, shapes))
        case Sub(base=b, indices=ix):
            return _sub(
                expr, tuple(_walk(i, keep, shapes) for i in ix), shapes
            )
        case Call(name=n, args=args):
            return Call(n, tuple(_walk(a, keep, shapes) for a in args))
        case Rel(op=op, left=lhs, right=rhs):
            return Rel(op, _walk(lhs, keep, shapes), _walk(rhs, keep, shapes))
        case Complex(re=re, im=im, minus=minus):
            return Complex(
                _walk(re, keep, shapes), _walk(im, keep, shapes), minus=minus
            )
        case ArrayRef(inner=inner, indices=ix):
            sub = Sub(
                inner.base,
                tuple(_walk(i, keep, shapes) for i in inner.indices),
            )
            return ArrayRef(sub, tuple(_walk(i, keep, shapes) for i in ix))
        case Num() | Name() | Address():
            return expr


def _sub(
    sub: Sub, indices: tuple[Expr, ...], shapes: dict[int, Shape] | None
) -> Sub:
    """Return SUB with INDICES rearranged: SUB itself if they are
    unchanged, else a new node, which takes SUB's entry in SHAPES, the
    shape analysis gave an ARRAY's element (planner's call 76).
    """
    if indices == sub.indices:
        return sub
    new = Sub(sub.base, indices)
    if shapes is not None and id(sub) in shapes:
        shapes[id(new)] = shapes[id(sub)]
    return new


def rearrange(expr: Expr) -> Expr:
    """Rearrange the +/- and x// strings of EXPR, at every level.

    See `_string` for the order (1964 p.88-89).  A parenthesised string
    inside another is one complex term of it.

    Precondition: every string of EXPR is a numeric scalar string.
    p.88-89 rearrange arithmetic formulae; a Boolean string or one with a
    non-scalar term must keep its order.  Code generation uses
    `rearrange_in`, which knows the types.
    """
    return _walk(expr, (), None)


def rearrange_in(info: ProgramInfo, expr: Expr) -> Expr:
    """Rearrange EXPR of INFO's program, leaving the strings in
    ``info.as_written`` (Boolean or non-scalar) in their given order.  An
    ARRAY's element rebuilt with rearranged indices takes its entry in
    ``info.element_shapes`` (`_sub`).  An entry left by a copy that has
    since gone is never read: every ARRAY element code generation sees
    was analysed, and is alive in ``info.body``, or is a copy that wrote
    its own entry when it was made.
    """
    return _walk(expr, info.as_written, info.element_shapes)

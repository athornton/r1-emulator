"""Analyse 1964 GENIE: symbols, types, storage, LET, reordering.

`analyse_set` turns each one-line function and program of a definition
set into a `ProgramInfo`: its symbols (keyed by AP1 spelling, so names
agree in their first five characters, 1964 p.6 and p.59), its comments
on unlike types, and its body with compound commands in coded order
(`reorder`, 1964 p.19).  `rearrange_in` (1964 p.88-89) and
`temporaries` serve the code generator: `rearrange_in` rearranges only
the numeric scalar strings, leaving those in `ProgramInfo.as_written`
(Boolean or non-scalar strings) in the given order.

Choices where the manual is silent (each is also noted where it is made):

- An octal number's type is its word's: integer when the exponent field
  is +0 (BMO XI-5), floating point otherwise.
- ``LET K=3`` needs ``INTEGER K`` first and ``LET t=TRUE`` needs
  ``BOOLEAN t`` (p.15 "if the variable has first been appropriately
  declared"); otherwise the LET is refused, as is a floating point value
  for a name declared INTEGER or BOOLEAN.
- A program may name its own codeword in ``LET #NAME=+addr`` (p.15);
  it then has a symbol of its own, EXTERNAL and a function.
- A compound EXECUTE (p.30) becomes two statements in coded order: the
  equations as one `Assign`, and the EXECUTE without equations.  The
  first statement takes the label.
- A cycle among equations 2..n of a compound command codes the
  highest-numbered remaining equation first (p.19 "preference ... from
  right to left").
- Library arguments are checked for shape, exactly as p.14 types each
  position, except that ROW also takes a vector: NEWTN applies ROW to a
  vector (p.72), and ROW is the same routine as LENGTH (*210, p.14 and
  p.54).  CONTROL's 'f' is any name (p.14), so its arguments are not
  checked.
- Subscripts must be integer scalars (p.22 rules 8-9).
- PUNCH and READ apply to externals and parameters only (p.32).
- ``LET ALPHA=BETA`` is refused when ALPHA was declared: the alias
  stands for BETA, whose type it takes (p.16 substitutes BETA
  "throughout the program"), so ALPHA's own declaration would be lost.
- A shape mismatch across ``=`` (a scalar stored into a vector, say) is
  an error, not a comment: p.83's comment and unconverted store are for
  unlike types, and p.20-23 give no store between shapes.
- DATA and READ into a LET constant are refused: a LET constant has no
  storage, its value being "used in the program each time" the name
  appears (p.15).
- Rearrangement (p.88-89) applies to numeric scalar strings only.  A
  Boolean string, or one with a non-scalar term, keeps its given order:
  p.88-89 speak of "arithmetic formulae", and commuting would put a
  unary minus on a Boolean (refused by p.22 rule 10) or commute a matrix
  product.
- In `rearrange`, an element with name or number subscripts counts as a
  simple variable (p.22 rule 8 makes it "an element"), and a divisor
  never leads a x// string.
- Registers used by name: B1-B5, SL and IL are integer; T4-T7 take the
  type of their first value, as internals do (p.34, p.83).
"""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, cast

from .. import asm, isa
from ..spirel import GENIE_ACCUMULATOR
from ..word import WORD_MASK, float_word, int_to_word
from .dialect import NOT_YET_1967, Dialect, GenieError, not_yet
from .library import (
    FAST_PARAMETERS_1964,
    LIBRARY_1964,
    VOCABULARY_1964,
    Shape,
    Type,
)
from .nodes import (
    Abs,
    Address,
    And,
    Ap2,
    ArithOp,
    ArrayRef,
    Assign,
    BinOp,
    Call,
    CondAssign,
    Declare,
    DefinitionSet,
    Equation,
    Execute,
    Expr,
    Flag,
    For,
    FunctionDef,
    Io,
    Jump,
    Let,
    LetItem,
    Name,
    Neg,
    Not,
    Num,
    Or,
    Power,
    Pred,
    Program,
    Rel,
    Repeat,
    Stmt,
    Sub,
)

__all__ = [
    "FALSE_WORD",
    "TRUE_WORD",
    "ProgramInfo",
    "Shape",
    "Storage",
    "Symbol",
    "Type",
    "analyse_set",
    "rearrange",
    "rearrange_in",
    "reorder",
    "temporaries",
]

TRUE_WORD = 0o007777777777777777
"""TRUE, as 1964 p.20 gives it."""
FALSE_WORD = 0o007777777777777776
"""FALSE, as 1964 p.20 gives it."""

_CALL_TEMPORARIES = 9  # a call destroys T4-T7 (1964 p.80-81)
_RESULT = "RESUL"  # ap2_name("RESULT")

# Registers usable as GENIE names: T4-T7 and B3-B5 (1964 p.34), B1 and
# B2 "only if the user understands Genie coding conventions" (p.34), SL
# and IL (p.21).  B6 and PF "may not be used in Genie language" (p.34).
_REGISTERS = frozenset(
    {"T4", "T5", "T6", "T7", "B1", "B2", "B3", "B4", "B5", "SL", "IL"}
)
_NOT_GENIE = frozenset({"B6", "PF"})
# Registers a LET may name (the interface's list; p.16 shows B5).
_LET_REGISTERS = frozenset(
    {"T4", "T5", "T6", "B3", "B4", "B5", "CC", "SL", "IL"}
)
_SHORT_LOGICAL = frozenset({"SL", "IL"})  # p.21 rule 7
# "bits are numbered 1 to 15 from left to right" (p.21 rule 7): a constant
# k outside them is refused.  A variable k is not checked when it runs.
_LIGHT_BITS = range(1, 16)
_AP1_REGISTERS = frozenset(
    {*isa.A_NAMES, *isa.B_NAMES, *isa.SPECIAL_NAMES.values(), "I"}
)
_AP2_TAGS = frozenset({"TG1", "TG2", "TG3"})
_AP2_TERM = re.compile(
    r"(?P<num>\d+\.\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?|\d+)"
    r"|(?P<name>[.←%A-Za-z][A-Za-z0-9.←]*)"
)

_TYPE_WORDS = {
    "INTEGER": Type.INTEGER,
    "SCALAR": Type.FLOAT,
    "BOOLEAN": Type.BOOLEAN,
}
_SHAPE_WORDS = {"VECTOR": Shape.VECTOR, "MATRIX": Shape.MATRIX}


class Storage(Enum):
    """Where a name lives (1964 p.9, p.78-79)."""

    INTERNAL = "internal"
    """An internal scalar, stored in the program."""
    EXTERNAL = "external"
    """Declared before SEQ: reached through a reference word."""
    PARAMETER = "parameter"
    """A parameter, the kth at (PF)+k-1 (or T7 for one scalar)."""
    REGISTER = "register"
    """A fast or index register, or RESULT."""
    CONSTANT = "constant"
    """A LET constant: its word is used wherever the name appears."""
    LABEL = "label"
    """A statement label (labels are internal variables, p.9)."""


@dataclass
class Symbol:
    """A name of a program, by its AP1 spelling.

    RESULT (``RESUL``) is a REGISTER: ``register="T7"`` for a scalar, and
    ``fixed=0o240`` (the non-scalar accumulator's codeword) for a
    non-scalar (1964 p.78).
    """

    name: str  # AP1 spelling, ap2_name(source name)
    type: Type
    shape: Shape
    storage: Storage
    function: bool = False
    param_index: int = 0  # k (1-based) for PARAMETER
    register: str = ""  # T4-T6, B3-B5, CC, SL, IL; a fast parameter
    constant: int | None = None  # word value of a LET constant
    fixed: int | None = None  # LET #NAME=+addr


@dataclass
class ProgramInfo:
    """What the code generator needs to know of one program.

    LET aliases share their target's `Symbol` object, so
    ``symbols["ALPHA"] is symbols["BETA"]`` after ``LET ALPHA=BETA``.
    """

    name: str  # AP1 spelling
    params: list[Symbol]
    symbols: dict[str, Symbol]  # keyed by AP1 spelling
    body: list[Stmt]  # compound commands already reordered
    comments: list[str]
    is_function_def: bool  # a one-line function
    opcodes: dict[str, int] = field(default_factory=dict)
    """LET #NAME=+nnnnn (planner's call 16), keyed by source spelling."""
    as_written: set[BinOp] = field(default_factory=set)
    """The operations of Boolean or non-scalar strings.  `rearrange_in`
    leaves a string in its given order when any operation of it is here
    (1964 p.88-89 rearranges arithmetic formulae only)."""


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
        case Power(base=b, exponent=x):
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
        case Power(base=b, exponent=x):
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
    negative power is left to the run.
    """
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
            return None if a is None or b is None or b < 0 else a**b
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


def _string(expr: BinOp, keep: Collection[Expr]) -> Expr:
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
        return BinOp(expr.op, _walk(expr.left, keep), _walk(expr.right, keep))
    items = _flatten(expr, ops)
    if additive:
        items = [_signed(op, e) for op, e in items]
    items = [(op, _walk(e, keep)) for op, e in items]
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


def _walk(expr: Expr, keep: Collection[Expr]) -> Expr:  # noqa: C901 (one case a node)
    match expr:
        case BinOp():
            return _string(expr, keep)
        case Neg(e=x):
            return Neg(_walk(x, keep))
        case Abs(e=x):
            return Abs(_walk(x, keep))
        case Not(e=x):
            return Not(_walk(x, keep))
        case Power(base=b, exponent=x):
            return Power(_walk(b, keep), _walk(x, keep))
        case Sub(base=b, indices=ix):
            return Sub(b, tuple(_walk(i, keep) for i in ix))
        case Call(name=n, args=args):
            return Call(n, tuple(_walk(a, keep) for a in args))
        case Rel(op=op, left=lhs, right=rhs):
            return Rel(op, _walk(lhs, keep), _walk(rhs, keep))
        case ArrayRef(inner=inner, indices=ix):
            sub = Sub(inner.base, tuple(_walk(i, keep) for i in inner.indices))
            return ArrayRef(sub, tuple(_walk(i, keep) for i in ix))
        case Num() | Name() | Address():
            return expr


def rearrange(expr: Expr) -> Expr:
    """Rearrange the +/- and x// strings of EXPR, at every level.

    See `_string` for the order (1964 p.88-89).  A parenthesised string
    inside another is one complex term of it.

    Precondition: every string of EXPR is a numeric scalar string.
    p.88-89 rearrange arithmetic formulae; a Boolean string or one with a
    non-scalar term must keep its order.  Code generation uses
    `rearrange_in`, which knows the types.
    """
    return _walk(expr, ())


def rearrange_in(info: ProgramInfo, expr: Expr) -> Expr:
    """Rearrange EXPR of INFO's program, leaving the strings in
    ``info.as_written`` (Boolean or non-scalar) in their given order.
    """
    return _walk(expr, info.as_written)


# ------------------------------------------------------------ analysis


def _declared(d: Declare) -> dict[str, str]:
    """Return a declaration's words by group: type, shape and function."""
    groups: dict[str, str] = {}
    for word in d.words:
        group = (
            "type"
            if word in _TYPE_WORDS
            else "shape"
            if word in _SHAPE_WORDS
            else "function"
        )
        if groups.get(group, word) != word:
            raise GenieError(
                d.line,
                f"{groups[group]} and {word}: not more than one declaration "
                "in each group (1964 p.10)",
            )
        groups[group] = word
    return groups


def _symbol(key: str, groups: dict[str, str], storage: Storage) -> Symbol:
    return Symbol(
        key,
        _TYPE_WORDS.get(groups.get("type", ""), Type.FLOAT),
        _SHAPE_WORDS.get(groups.get("shape", ""), Shape.SCALAR),
        storage,
        function="function" in groups,
    )


def _octal_type(value: int) -> Type:
    """Return an octal word's type: integer if its exponent is +0."""
    return Type.INTEGER if (value & WORD_MASK) >> 48 == 0 else Type.FLOAT


def _num_type(n: Num) -> Type:
    """Return a number's type (1964 p.8)."""
    if n.kind == "int":
        return Type.INTEGER
    if n.kind == "float":
        return Type.FLOAT
    return _octal_type(int(n.value))


def _fixed_value(item: LetItem, line: int) -> int:
    value = item.value
    if not (isinstance(value, Num) and value.kind == "octal"):
        raise GenieError(line, f"LET #{item.name} takes +octal (1964 p.15)")
    return int(value.value)


class _SetAnalyser:
    """The externals of a definition set, then each program in turn."""

    def __init__(self, dset: DefinitionSet) -> None:
        self.dset = dset
        self.externals: dict[str, Symbol] = {}
        self.opcodes: dict[str, int] = {}
        programs = [p.name for p in dset.programs]
        functions = [f.name for f in dset.functions]
        self.set_names = {_key(n) for n in programs + functions}
        self.declare()
        for let in dset.lets:
            self.set_let(let)

    def declare(self) -> None:
        groups: dict[str, dict[str, str]] = {}
        for d in self.dset.declarations:
            new = _declared(d)
            for name in d.names:
                have = groups.setdefault(_key(name), {})
                for group, word in new.items():
                    if have.get(group, word) != word:
                        raise GenieError(
                            d.line,
                            f"{name} is declared {have[group]} and {word} "
                            "(1964 p.10)",
                        )
                    have[group] = word
        for key, g in groups.items():
            self.externals[key] = _symbol(key, g, Storage.EXTERNAL)
        for f in self.dset.functions:
            key = _key(f.name)
            sym = self.externals.setdefault(
                key, _symbol(key, {}, Storage.EXTERNAL)
            )
            sym.function = True

    def set_let(self, let: Let) -> None:
        """Apply a LET outside a program: only ``#NAME=+n`` (1964 p.15)."""
        for item in let.items:
            if not item.address:
                raise GenieError(
                    let.line,
                    "the only LET outside a program is LET #NAME=+address "
                    "(1964 p.15)",
                )
            value = _fixed_value(item, let.line)
            if item.opcode:
                self.opcodes[item.name] = value
                continue
            key = _key(item.name)
            if key not in self.externals and key in self.set_names:
                self.externals[key] = Symbol(
                    key,
                    Type.FLOAT,
                    Shape.SCALAR,
                    Storage.EXTERNAL,
                    function=True,
                )
            _fix(self.externals.get(key), item.name, value, let.line)

    def infos(self) -> list[ProgramInfo]:
        units: list[Program | FunctionDef] = [
            *self.dset.programs,
            *self.dset.functions,
        ]
        units.sort(key=lambda u: u.line)
        return [_ProgramAnalyser(self, u).run() for u in units]


def _fix(sym: Symbol | None, name: str, value: int, line: int) -> None:
    """Give a function, vector or matrix a fixed codeword (1964 p.15)."""
    if sym is None or not (sym.function or sym.shape is not Shape.SCALAR):
        raise GenieError(
            line,
            f"LET #{name}: a fixed codeword is for a declared function, "
            "vector or matrix (1964 p.15)",
        )
    sym.fixed = value


class _ProgramAnalyser:
    """Symbols and body of one program or one-line function."""

    def __init__(self, sa: _SetAnalyser, unit: Program | FunctionDef) -> None:
        self.unit = unit
        self.own = _key(unit.name)
        self.symbols = {
            k: dataclasses.replace(v) for k, v in sa.externals.items()
        }
        self.opcodes = dict(sa.opcodes)
        self.comments: list[str] = []
        self.as_written: set[BinOp] = set()
        self.aliases: dict[str, str] = {}
        self.seen: set[str] = set()
        self.loops: list[tuple[str, int]] = []
        self.params: list[Symbol] = []
        for k, name in enumerate(unit.params):
            self.params.append(self.param(k, name))

    # -- names

    def error(self, line: int, message: str) -> GenieError:
        return GenieError(line, message)

    def param(self, k: int, name: str) -> Symbol:
        key = _key(name)
        if any(p.name == key for p in self.params):
            raise self.error(self.unit.line, f"parameter {name} twice")
        base = self.symbols.get(key)
        if key in FAST_PARAMETERS_1964:  # a single fast parameter (p.77)
            type_ = Type.INTEGER if key[0] == "B" else Type.FLOAT
            sym = Symbol(
                key, type_, Shape.SCALAR, Storage.PARAMETER, register=key
            )
        elif base is None:
            sym = Symbol(key, Type.FLOAT, Shape.SCALAR, Storage.PARAMETER)
        else:
            sym = dataclasses.replace(base, storage=Storage.PARAMETER)
        sym.param_index = k + 1
        self.symbols[key] = sym
        return sym

    def name_key(self, src: str) -> str:
        """Return the key a source name stands for, through LET aliases."""
        return self.resolve(_key(src))

    def resolve(self, key: str) -> str:
        while key in self.aliases:
            key = self.aliases[key]
        return key

    def register(self, key: str, line: int, type_: Type) -> Symbol:
        """Return the symbol of a register used by name."""
        if key in _NOT_GENIE:
            raise self.error(
                line, f"{key} may not be used in Genie language (1964 p.34)"
            )
        if key[0] == "B" or key in _SHORT_LOGICAL:
            type_ = Type.INTEGER
        sym = Symbol(key, type_, Shape.SCALAR, Storage.REGISTER, register=key)
        self.symbols[key] = sym
        return sym

    def vocabulary(self, key: str, src: str, line: int) -> Symbol | None:
        """Return the symbol for a vocabulary name, or None if private."""
        if key in _REGISTERS or key in _NOT_GENIE:
            return self.register(key, line, Type.FLOAT)
        if key in ("TRUE", "FALSE"):
            word = TRUE_WORD if key == "TRUE" else FALSE_WORD
            sym = Symbol(
                key,
                Type.BOOLEAN,
                Shape.SCALAR,
                Storage.CONSTANT,
                constant=word,
            )
            self.symbols[key] = sym
            return sym
        if key == _RESULT:
            raise self.error(
                line,
                "RESULT may appear only on the left hand side (1964 p.78)",
            )
        if key in VOCABULARY_1964:
            raise self.error(
                line,
                f"{src} is in the GENIE vocabulary and may not be a private "
                "name (1964 p.7)",
            )
        return None

    def use(self, src: str, line: int) -> Symbol:
        """Return the symbol of a name used as a value, creating it."""
        key = self.resolve(_key(src))
        self.seen.add(key)
        if key in self.symbols:
            return self.symbols[key]
        if sym := self.vocabulary(key, src, line):
            return sym
        # p.11 and p.83 rule 1: first on the right, floating point.
        sym = Symbol(key, Type.FLOAT, Shape.SCALAR, Storage.INTERNAL)
        self.symbols[key] = sym
        return sym

    def result(self) -> Symbol:
        """Return RESULT: T7 for a scalar, else codeword 240 (1964 p.78)."""
        if _RESULT in self.symbols:
            return self.symbols[_RESULT]
        own = self.symbols.get(self.own)
        type_ = own.type if own else Type.FLOAT
        shape = own.shape if own else Shape.SCALAR
        sym = Symbol(_RESULT, type_, shape, Storage.REGISTER)
        if shape is Shape.SCALAR:
            sym.register = "T7"
        else:
            sym.fixed = GENIE_ACCUMULATOR  # U* (1964 p.78)
        self.symbols[_RESULT] = sym
        return sym

    def target(self, src: str, line: int, value: tuple[Type, Shape]) -> Symbol:
        """Return the symbol of a name stored into, creating it."""
        key = self.resolve(_key(src))
        self.seen.add(key)
        if key == _RESULT:
            return self.result()
        if key in self.symbols:
            sym = self.symbols[key]
            if sym.storage in (Storage.CONSTANT, Storage.LABEL):
                what = sym.storage.value
                raise self.error(line, f"{src} is a {what}, not a variable")
            if sym.function and sym.storage is Storage.EXTERNAL:
                raise self.error(line, f"{src} is a function, not a variable")
            return sym
        if key in _REGISTERS or key in _NOT_GENIE:
            return self.register(key, line, value[0])
        self.vocabulary(key, src, line)
        if value[1] is not Shape.SCALAR:
            raise self.error(
                line,
                f"{src} is internal, and internal variables are scalars; "
                "declare it before SEQ (1964 p.9)",
            )
        # p.83 rule 2: first on the left, the right side's type.
        sym = Symbol(key, value[0], Shape.SCALAR, Storage.INTERNAL)
        self.symbols[key] = sym
        return sym

    # -- the run

    def run(self) -> ProgramInfo:
        unit = self.unit
        if isinstance(unit, FunctionDef):
            eqs = (Equation(Name("RESULT"), unit.value), *unit.equations)
            source: Sequence[Stmt] = [Assign(eqs, line=unit.line)]
        else:
            source = unit.body
        self.labels(source)
        body: list[Stmt] = []
        for st in source:
            body += self.statement(st)
        if self.loops:
            param, line = self.loops[-1]
            raise self.error(line, f"FOR {param} has no REPEAT (1964 p.28)")
        for alias in self.aliases:
            target = self.resolve(alias)
            if target not in self.symbols:
                self.use(target, unit.line)
            self.symbols[alias] = self.symbols[target]
        return ProgramInfo(
            self.own,
            self.params,
            self.symbols,
            body,
            self.comments,
            isinstance(unit, FunctionDef),
            self.opcodes,
            self.as_written,
        )

    def labels(self, body: Sequence[Stmt]) -> None:
        for st in body:
            if not st.label:
                continue
            key = _key(st.label)
            if key in self.symbols:
                raise self.error(
                    st.line, f"label {st.label} is already a name"
                )
            self.symbols[key] = Symbol(
                key, Type.INTEGER, Shape.SCALAR, Storage.LABEL
            )

    def statement(self, st: Stmt) -> list[Stmt]:
        """Analyse one statement; return it in coded form."""
        if isinstance(st, Assign):
            return [dataclasses.replace(st, equations=self.assign(st))]
        if isinstance(st, Execute):
            return self.execute(st)
        handlers: dict[type, Callable[[Any], None]] = {
            Declare: self.declare,
            Let: self.let_statement,
            CondAssign: self.cond_assign,
            Jump: self.jump,
            For: self.for_,
            Repeat: self.repeat,
            Io: self.io,
            Ap2: self.ap2,
        }
        # Rem, Bcd and Numbers have nothing to analyse.
        if handler := handlers.get(type(st)):
            handler(st)
        return [st]

    def let_statement(self, st: Let) -> None:
        for item in st.items:
            self.let(item, st.line)

    # -- declarations and LET

    def declare(self, d: Declare) -> None:
        groups = _declared(d)
        if set(groups) - {"type"}:
            raise self.error(
                d.line,
                "non-scalars and functions are external, declared before "
                "SEQ (1964 p.9)",
            )
        for name in d.names:
            key = _key(name)
            sym = self.symbols.get(key)
            if sym is not None and sym.storage is Storage.PARAMETER:
                raise self.error(
                    d.line,
                    f"parameter {name} must be declared before SEQ "
                    "(1964 p.10)",
                )
            if sym is not None or key in self.seen:
                raise self.error(
                    d.line,
                    f"{name} already has a type, which may not change "
                    "(1964 p.83)",
                )
            self.symbols[key] = _symbol(key, groups, Storage.INTERNAL)

    def let(self, item: LetItem, line: int) -> None:
        """One NAME=value of a LET (1964 p.15-16)."""
        if item.address:
            value = _fixed_value(item, line)
            if item.opcode:
                self.opcodes[item.name] = value
                return
            key = self.resolve(_key(item.name))
            if key == self.own and key not in self.symbols:
                self.symbols[key] = Symbol(
                    key,
                    Type.FLOAT,
                    Shape.SCALAR,
                    Storage.EXTERNAL,
                    function=True,
                )
            _fix(self.symbols.get(key), item.name, value, line)
            return
        key = _key(item.name)
        declared = self.let_name(key, item.name, line)
        sym: Symbol | None
        if isinstance(item.value, Num):
            sym = self.let_number(key, item.name, item.value, declared, line)
        else:
            sym = self.let_name_value(
                key, item.name, item.value, declared, line
            )
        if sym is not None:
            self.symbols[key] = sym

    def let_name(self, key: str, src: str, line: int) -> Type | None:
        """Check a LET's name; return its declared type, if any."""
        if key in self.seen:
            raise self.error(
                line,
                f"LET {src} must come before {src} is used (1964 p.15)",
            )
        sym = self.symbols.get(key)
        if key in self.aliases or (
            sym is not None and sym.storage is not Storage.INTERNAL
        ):
            raise self.error(
                line, f"LET {src}: {src} is already a name (1964 p.15)"
            )
        return sym.type if sym else None

    def let_number(
        self,
        key: str,
        name: str,
        value: Num,
        declared: Type | None,
        line: int,
    ) -> Symbol:
        if value.kind == "octal":
            word = int(value.value) & WORD_MASK
            type_ = declared or _octal_type(word)
        elif value.kind == "int":
            if declared is not Type.INTEGER:
                raise self.error(
                    line,
                    f"LET {name}={value.value}: declare {name} "
                    "INTEGER first (1964 p.15)",
                )
            word, type_ = int_to_word(int(value.value)), Type.INTEGER
        else:
            if declared not in (None, Type.FLOAT):
                raise self.error(
                    line,
                    f"LET {name}: a floating point value for a name "
                    "declared otherwise (1964 p.15)",
                )
            word, type_ = float_word(float(value.value)), Type.FLOAT
        return Symbol(
            key, type_, Shape.SCALAR, Storage.CONSTANT, constant=word
        )

    def let_name_value(
        self,
        key: str,
        name: str,
        value: Name,
        declared: Type | None,
        line: int,
    ) -> Symbol | None:
        src = value.name
        other = _key(src)
        if other in ("TRUE", "FALSE"):
            if declared is not Type.BOOLEAN:
                raise self.error(
                    line,
                    f"LET {name}={src}: declare {name} BOOLEAN "
                    "first (1964 p.15)",
                )
            word = TRUE_WORD if other == "TRUE" else FALSE_WORD
            return Symbol(
                key,
                Type.BOOLEAN,
                Shape.SCALAR,
                Storage.CONSTANT,
                constant=word,
            )
        if other in _LET_REGISTERS:
            # LET COUNT=B5: the register is used for the name (p.16).
            type_ = declared or Type.FLOAT
            if other[0] in "BC" or other in _SHORT_LOGICAL:
                type_ = Type.INTEGER
            return Symbol(
                key, type_, Shape.SCALAR, Storage.REGISTER, register=other
            )
        if other in VOCABULARY_1964:
            raise self.error(
                line,
                f"LET {name}={src}: a LET may name T4-T6, B3-B5, CC, "
                "SL or IL (1964 p.16, p.34)",
            )
        if declared is not None:
            raise self.error(
                line,
                f"LET {name}={src}: {name} is declared, and an "
                f"alias takes {src}'s type",
            )
        # LET ALPHA=BETA: BETA is substituted for ALPHA (p.16).
        self.aliases[key] = other
        return None

    # -- commands

    def check_distinct(self, eqs: Sequence[Equation], line: int) -> None:
        keys = [_target_key(eq.target, self.name_key) for eq in eqs]
        for k, key in enumerate(keys):
            if key in keys[:k]:
                raise self.error(
                    line,
                    f"{key} is defined more than once in one command "
                    "(1964 p.23)",
                )

    def assign(self, st: Assign) -> tuple[Equation, ...]:
        self.check_distinct(st.equations, st.line)
        ordered = reorder(st.equations, self.name_key)
        for eq in ordered:
            self.store(eq.target, self.expr(eq.value, st.line), st.line)
        return tuple(ordered)

    def cond_assign(self, st: CondAssign) -> None:
        for value, pred in st.cases:
            if pred is not None:
                self.pred(pred, st.line)
            self.store(st.target, self.expr(value, st.line), st.line)

    def store(
        self, target: Name | Sub, value: tuple[Type, Shape], line: int
    ) -> None:
        """Store VALUE across ``=`` (1964 p.23, p.83)."""
        if isinstance(target, Name):
            src = target.name
            sym = self.target(src, line, value)
            shape = sym.shape
        else:
            src = target.base
            sym = self.use(src, line)
            self.subscripts(target.indices, line)
            shape = Shape.SCALAR
        if value[1] is not shape:
            raise self.error(
                line,
                f"{src} is a {shape.value}, right side is a {value[1].value}",
            )
        if value[0] is not sym.type:
            self.comments.append(
                f"line {line}: equating unlike types: {src} is "
                f"{sym.type.value}, right side is {value[0].value}"
            )

    def label_ref(self, label: str, line: int) -> None:
        """Check ``#label``.  "'END' is a label in every program and may be
        transferred to" (1964 p.27).
        """
        if label == "END":
            return
        sym = self.symbols.get(_key(label))
        if sym is None or sym.storage is not Storage.LABEL:
            raise self.error(
                line, f"{label} is not a label of this program (1964 p.27)"
            )

    def jump(self, st: Jump) -> None:
        for label, pred in st.cases:
            self.label_ref(label, st.line)
            if pred is not None:
                self.pred(pred, st.line)

    def repeat(self, st: Repeat) -> None:
        if not self.loops:
            raise self.error(st.line, "REPEAT without FOR (1964 p.28)")
        self.loops.pop()

    def for_(self, st: For) -> None:
        """FOR P=A,B,C: scalar elements (1964 p.28)."""
        if any(p == _key(st.param) for p, _ in self.loops):
            raise self.error(
                st.line,
                f"{st.param} already controls an enclosing loop (1964 p.28)",
            )
        first = self.expr(st.first, st.line)
        self.store(Name(st.param), first, st.line)
        for e in (st.step, st.last):
            if self.expr(e, st.line)[1] is not Shape.SCALAR:
                raise self.error(
                    st.line, "the elements of FOR are scalars (1964 p.28)"
                )
        self.loops.append((_key(st.param), st.line))

    def execute(self, st: Execute) -> list[Stmt]:
        """EXECUTE, its equations coded as an arithmetic command's."""
        if not st.equations:
            for call, pred in st.cases:
                if pred is not None:
                    self.pred(pred, st.line)
                self.call(call, st.line, explicit=True)
            return [st]
        ((call, _),) = st.cases
        self.check_distinct(st.equations, st.line)
        head = Equation(Name(""), call)  # stands for the EXECUTE (p.30)
        ordered = reorder([head, *st.equations], self.name_key)
        out: list[Stmt] = []
        run: list[Equation] = []

        def flush() -> None:
            if run:
                label = "" if out else st.label
                eqs = tuple(run)
                out.append(Assign(eqs, line=st.line, label=label))
                run.clear()

        for eq in ordered:
            if eq is head:
                flush()
                self.call(call, st.line, explicit=True)
                label = "" if out else st.label
                out.append(
                    Execute(((call, None),), (), line=st.line, label=label)
                )
            else:
                self.store(eq.target, self.expr(eq.value, st.line), st.line)
                run.append(eq)
        flush()
        return out

    def io(self, st: Io) -> None:
        for name in st.names:
            sym = self.use(name, st.line)
            if sym.storage is Storage.LABEL or sym.function:
                raise self.error(
                    st.line, f"{st.verb} {name}: not a variable (1964 p.31)"
                )
            if st.verb in ("DATA", "READ") and sym.storage is Storage.CONSTANT:
                raise self.error(
                    st.line,
                    f"{st.verb} {name}: {name} is a LET constant, with no "
                    "storage (1964 p.15)",
                )
            if st.verb in ("PUNCH", "READ") and sym.storage not in (
                Storage.EXTERNAL,
                Storage.PARAMETER,
            ):
                raise self.error(
                    st.line,
                    f"{st.verb} applies only to names on the symbol table: "
                    "externals and parameters (1964 p.32)",
                )

    def ap2(self, st: Ap2) -> None:
        """Names first seen in an AP2 address are internal floating point
        scalars; register names keep their AP1 meaning (planner's call
        15).
        """
        code = st.text.partition(";")[0]
        toks = code.split()
        if (
            len(toks) > 1
            and not asm.is_operation(toks[0], self.opcodes)
            and asm.is_setu(toks[0])
        ):
            toks.pop(0)
        toks = toks[1:]
        if toks and toks[-1] in _AP2_TAGS:
            toks.pop()
        addr = re.sub(r"\([^)]*\)", "", "".join(toks)).split(",", 1)[0]
        for m in _AP2_TERM.finditer(addr):
            name = m["name"]
            if not name or name[0] in "←%":
                continue
            key = self.resolve(_key(name))
            if name in _AP1_REGISTERS or key in VOCABULARY_1964:
                continue
            self.seen.add(key)
            self.symbols.setdefault(
                key, Symbol(key, Type.FLOAT, Shape.SCALAR, Storage.INTERNAL)
            )

    # -- expressions

    def pred(self, p: Pred, line: int) -> None:
        match p:
            case Rel(left=lhs, right=rhs):
                for e in (lhs, rhs):
                    if self.expr(e, line)[1] is not Shape.SCALAR:
                        raise self.error(
                            line, "relations compare scalars (1964 p.25)"
                        )
            case And(l=lhs, r=rhs) | Or(l=lhs, r=rhs):
                self.pred(lhs, line)
                self.pred(rhs, line)
            case Flag():
                pass
            case _:
                if self.expr(p, line) != (Type.BOOLEAN, Shape.SCALAR):
                    raise self.error(
                        line,
                        "a predicate is a relation or a Boolean scalar "
                        "(1964 p.25)",
                    )

    def subscripts(self, indices: Sequence[Expr], line: int) -> None:
        for i in indices:
            if self.expr(i, line) != (Type.INTEGER, Shape.SCALAR):
                raise self.error(
                    line, "subscripts are integer scalars (1964 p.22)"
                )

    def scalar(self, e: Expr, line: int, rule: str) -> Type:
        type_, shape = self.expr(e, line)
        if shape is not Shape.SCALAR:
            raise self.error(line, f"{rule} applies to scalars only")
        return type_

    def expr(self, e: Expr, line: int) -> tuple[Type, Shape]:  # noqa: C901
        """Return the type and shape of E (1964 p.20-23)."""
        match e:
            case Num():
                return _num_type(e), Shape.SCALAR
            case Name(name=n):
                sym = self.use(n, line)
                if sym.storage is Storage.LABEL:
                    raise self.error(
                        line,
                        f"{n} is a label; its address is #{n} (1964 p.27)",
                    )
                return sym.type, sym.shape
            case Address(label=label):
                self.label_ref(label, line)
                return Type.INTEGER, Shape.SCALAR
            case Neg() | Abs() | Not():
                return self.unary(e, line), Shape.SCALAR
            case BinOp():
                return self.binop(e, line)
            case Power():
                return self.power(e, line), Shape.SCALAR
            case Sub(base=b, indices=ix):
                sym = self.use(b, line)
                self.subscripts(ix, line)
                return sym.type, Shape.SCALAR
            case Call():
                return self.call(e, line, explicit=False)
            case Rel() | ArrayRef():  # pragma: no cover - 1967 GENIE only
                raise not_yet(line, f"{type(e).__name__} as a value")

    def unary(self, e: Neg | Abs | Not, line: int) -> Type:
        """Return the type of an inflected operand (1964 p.22-23)."""
        if isinstance(e, Not):
            if self.scalar(e.e, line, "not (1964 p.23)") is not Type.BOOLEAN:
                raise self.error(
                    line, "not applies to a Boolean operand (1964 p.23)"
                )
            return Type.BOOLEAN
        type_ = self.scalar(e.e, line, "unary - and |...| (1964 p.22)")
        if type_ is Type.BOOLEAN:
            raise self.error(
                line,
                "unary - and |...| apply to integer or floating point "
                "operands (1964 p.22)",
            )
        return type_

    def binop(self, e: BinOp, line: int) -> tuple[Type, Shape]:
        lt, ls = self.expr(e.left, line)
        rt, rs = self.expr(e.right, line)
        if (lt is Type.BOOLEAN) != (rt is Type.BOOLEAN):
            raise self.error(
                line,
                "Boolean operands combine only with Boolean operands "
                "(1964 p.20)",
            )
        if lt is Type.BOOLEAN:
            type_ = Type.BOOLEAN
        elif Type.FLOAT in (lt, rt):
            type_ = Type.FLOAT
        else:
            type_ = Type.INTEGER
        shape = self.shape(e.op, ls, rs, line)
        if type_ is Type.BOOLEAN or {ls, rs, shape} != {Shape.SCALAR}:
            self.as_written.add(e)  # not rearranged (p.88-89)
        return type_, shape

    def shape(self, op: str, ls: Shape, rs: Shape, line: int) -> Shape:
        """Return the shape of ``l op r`` (1964 p.20-21 rules 1-5)."""
        s = Shape.SCALAR
        if ls is s and rs is s:
            return s
        if op in "+-" and ls is rs:
            return ls  # rule 3
        if op == "*":
            if s in (ls, rs):
                return rs if ls is s else ls  # rule 4
            if ls is Shape.VECTOR and rs is Shape.VECTOR:
                return s  # the scalar product (rule 3)
            if ls is Shape.MATRIX and rs is Shape.MATRIX:
                return Shape.MATRIX
            return Shape.VECTOR  # a vector and a matrix
        raise self.error(
            line,
            f"{op} between a {ls.value} and a {rs.value} is not permitted "
            "(1964 p.20-21)",
        )

    def power(self, e: Power, line: int) -> Type:
        """``A^B`` (1964 p.21-22 rules 6-7)."""
        base = self.scalar(e.base, line, "exponentiation (1964 p.21)")
        exp = self.scalar(e.exponent, line, "exponentiation (1964 p.21)")
        short = isinstance(e.base, Name) and (
            self.symbols[self.resolve(_key(e.base.name))].register
            in _SHORT_LOGICAL
        )
        if short or base is Type.BOOLEAN:
            if exp is not Type.INTEGER:
                raise self.error(
                    line,
                    "a logical operand's exponent is an integer (1964 p.21)",
                )
            # A constant k is folded, so SL^(10+6) is checked as SL^16.
            k = _integer_constant(e.exponent)
            if (
                short
                and isinstance(e.base, Name)
                and k is not None
                and k not in _LIGHT_BITS
            ):
                raise self.error(
                    line,
                    f"{e.base.name}^{k}: a short logical word has bits "
                    "1-15 (1964 p.21 rule 7)",
                )
            return Type.BOOLEAN
        if exp is Type.BOOLEAN:
            raise self.error(line, "a Boolean exponent (1964 p.21)")
        return Type.FLOAT if Type.FLOAT in (base, exp) else Type.INTEGER

    def call(
        self, call: Call, line: int, *, explicit: bool
    ) -> tuple[Type, Shape]:
        key = _key(call.name)
        if key == self.own:
            raise self.error(
                line, f"{call.name} may not use itself (1964 p.13)"
            )
        if lib := LIBRARY_1964.get(key):
            if lib.explicit_only and not explicit:
                raise self.error(
                    line,
                    f"{call.name} may be used only with EXECUTE (1964 p.14)",
                )
            if len(call.args) != len(lib.args):
                raise self.error(
                    line,
                    f"{call.name} takes {len(lib.args)} arguments (1964 p.14)",
                )
            got = [
                self.control_f(a, line)
                if lib.name == "CONTR" and k == 3
                else self.expr(a, line)
                for k, a in enumerate(call.args)
            ]
            if lib.name != "CONTR":
                self.library_shapes(lib.name, call.name, got, line)
            if isinstance(lib.result, Type):
                return lib.result, Shape.SCALAR
            return got[0][0], lib.result
        sym = self.symbols.get(self.resolve(key))
        if sym is None or not sym.function:
            raise self.error(
                line, f"{call.name} is not declared FUNCTION (1964 p.30)"
            )
        for a in call.args:
            self.expr(a, line)
        return sym.type, sym.shape

    def control_f(self, e: Expr, line: int) -> tuple[Type, Shape]:
        """Type CONTROL's f, which may be a label.

        1964 p.36 passes MESS1, the label of BCD text, as
        ``CONTROL(2,+4010,0,MESS1)``.
        """
        if isinstance(e, Name) and self.use(e.name, line).storage is (
            Storage.LABEL
        ):
            return Type.INTEGER, Shape.SCALAR
        return self.expr(e, line)

    def library_shapes(
        self,
        key: str,
        name: str,
        got: Sequence[tuple[Type, Shape]],
        line: int,
    ) -> None:
        """Check library arguments' shapes as 1964 p.14 gives them.

        ROW also takes a vector: NEWTN applies ROW to a vector (1964
        p.72), and ROW is LENGTH's routine (*210, p.14 and p.54).
        """
        want = LIBRARY_1964[key].args
        for k, (w, (_, s)) in enumerate(zip(want, got, strict=True), 1):
            allowed = {w, Shape.VECTOR} if key == "ROW" else {w}
            if s not in allowed:
                what = " or ".join(sorted(x.value for x in allowed))
                raise self.error(
                    line,
                    f"argument {k} of {name} must be a {what} (1964 p.14)",
                )


def analyse_set(dset: DefinitionSet, dialect: Dialect) -> list[ProgramInfo]:
    """Analyse a definition set: one entry per one-line function and
    program, in source order.

    Raises
    ------
    GenieError
        For a name, type or storage error, with its source line.  1967
        GENIE is not implemented yet.
    """
    if dialect is Dialect.GENIE_1967:
        raise GenieError(0, NOT_YET_1967)
    return _SetAnalyser(dset).infos()

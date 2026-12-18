"""The syntax tree of a GENIE definition set.

Every node is a frozen dataclass.  Statements carry ``line`` (the source
line) and ``label`` (``""`` when unlabelled) as keyword fields, so that
``Repeat()`` and ``Rem("text")`` read as in the manual.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

__all__ = [
    "Abs",
    "Address",
    "And",
    "Ap2",
    "ArithOp",
    "Assign",
    "Bcd",
    "BinOp",
    "Call",
    "CondAssign",
    "Declare",
    "DefinitionSet",
    "Equation",
    "Execute",
    "Expr",
    "Flag",
    "FlagName",
    "For",
    "FunctionDef",
    "Io",
    "IoVerb",
    "Jump",
    "Let",
    "LetItem",
    "Name",
    "Neg",
    "Not",
    "Num",
    "NumKind",
    "Numbers",
    "Or",
    "Power",
    "Pred",
    "Program",
    "Rel",
    "RelOp",
    "Rem",
    "Repeat",
    "Stmt",
    "Sub",
]

NumKind = Literal["int", "float", "octal"]
ArithOp = Literal["+", "-", "*", "/"]
RelOp = Literal["=", "/=", "<", "!<", "<=", "!<="]
FlagName = Literal["EOV", "NEO"]
IoVerb = Literal["DATA", "PRINT", "PUNCH", "READ"]

# ------------------------------------------------------------ expressions


@dataclass(frozen=True)
class Num:
    """A number: ``"int"``, ``"float"`` or ``"octal"`` (1964 p.8)."""

    value: int | float
    kind: NumKind = "int"


@dataclass(frozen=True)
class Name:
    """A name, in its source spelling."""

    name: str


@dataclass(frozen=True)
class Address:
    """``#LABEL``: the address of LABEL (1964 p.27)."""

    label: str


@dataclass(frozen=True)
class Neg:
    """Unary minus, which binds before ``^`` in 1964 (p.22)."""

    e: Expr


@dataclass(frozen=True)
class Abs:
    """``|e|`` (1964 p.22)."""

    e: Expr


@dataclass(frozen=True)
class Not:
    """``not e`` on a Boolean operand (1964 p.23)."""

    e: Expr


@dataclass(frozen=True)
class BinOp:
    """A binary operation: ``+ - * /``; implied multiplication is ``*``."""

    op: ArithOp
    left: Expr
    right: Expr


@dataclass(frozen=True)
class Power:
    """``base^exponent`` (1964 p.21)."""

    base: Expr
    exponent: Expr


@dataclass(frozen=True)
class Sub:
    """A subscripted name: one to five integer subscripts (1964 p.22)."""

    base: str
    indices: tuple[Expr, ...]


@dataclass(frozen=True)
class Call:
    """A function applied to its arguments."""

    name: str
    args: tuple[Expr, ...]


Expr = Num | Name | Address | Neg | Abs | Not | BinOp | Power | Sub | Call

# ------------------------------------------------------------ predicates


@dataclass(frozen=True)
class Rel:
    """An arithmetic predicate ``L r R`` (1964 p.25)."""

    op: RelOp
    left: Expr
    right: Expr


@dataclass(frozen=True)
class And:
    """``l and r``."""

    l: Pred  # noqa: E741 - the interface's field name
    r: Pred


@dataclass(frozen=True)
class Or:
    """``l or r``."""

    l: Pred  # noqa: E741 - the interface's field name
    r: Pred


@dataclass(frozen=True)
class Flag:
    """``EOV`` or ``NEO``, the exponent-overflow tests (1964 p.26)."""

    name: FlagName


Pred = Rel | And | Or | Flag | Expr

# ------------------------------------------------------------ statements


@dataclass(frozen=True)
class _Statement:
    line: int = field(default=0, kw_only=True)
    label: str = field(default="", kw_only=True)


@dataclass(frozen=True)
class Declare(_Statement):
    """A declaration: words such as ``("INTEGER", "VECTOR")``, singular."""

    words: tuple[str, ...]
    names: tuple[str, ...]


@dataclass(frozen=True)
class LetItem:
    """One ``NAME=value`` of a LET (1964 p.15-16).

    ``address`` is True for ``#NAME=+n``, and ``opcode`` is True when
    that ``n`` has five octal digits, an operation code for AP2 lines
    (planner's call 16).  The value is a number (a minus sign folded in) or
    a name: TRUE, FALSE, another name, or a register.
    """

    name: str
    value: Num | Name
    address: bool = False
    opcode: bool = False


@dataclass(frozen=True)
class Let(_Statement):
    """A LET statement."""

    items: tuple[LetItem, ...]


@dataclass(frozen=True)
class Rem(_Statement):
    """A remark (1964 p.17)."""

    text: str


@dataclass(frozen=True)
class Equation:
    """``target = value``."""

    target: Name | Sub
    value: Expr


@dataclass(frozen=True)
class Assign(_Statement):
    """A simple or compound arithmetic command (1964 p.19)."""

    equations: tuple[Equation, ...]


@dataclass(frozen=True)
class CondAssign(_Statement):
    """``A = E1 if P1, ..., En+1``; a None predicate is the default."""

    target: Name | Sub
    cases: tuple[tuple[Expr, Pred | None], ...]


@dataclass(frozen=True)
class Jump(_Statement):
    """``CC = #A1 if P1, ..., #An+1`` (1964 p.27)."""

    cases: tuple[tuple[str, Pred | None], ...]


@dataclass(frozen=True)
class For(_Statement):
    """``FOR param = first, step, last`` (1964 p.28)."""

    param: str
    first: Expr
    step: Expr
    last: Expr


@dataclass(frozen=True)
class Repeat(_Statement):
    """REPEAT, which closes the innermost FOR."""


@dataclass(frozen=True)
class Execute(_Statement):
    """EXECUTE, plain, conditional or compound (1964 p.30)."""

    cases: tuple[tuple[Call, Pred | None], ...]
    equations: tuple[Equation, ...]


@dataclass(frozen=True)
class Io(_Statement):
    """DATA, PRINT, PUNCH or READ of a list of names (1964 p.31)."""

    verb: IoVerb
    names: tuple[str, ...]


@dataclass(frozen=True)
class Bcd(_Statement):
    """BCD text, placed in the program (1964 p.36)."""

    text: str


@dataclass(frozen=True)
class Numbers(_Statement):
    """NUMBERS, placed in the program (1964 p.35)."""

    values: tuple[Num, ...]


@dataclass(frozen=True)
class Ap2(_Statement):
    """An AP2 order line, without its label (1964 p.35)."""

    text: str


Stmt = (
    Declare
    | Let
    | Rem
    | Assign
    | CondAssign
    | Jump
    | For
    | Repeat
    | Execute
    | Io
    | Bcd
    | Numbers
    | Ap2
)

# ------------------------------------------------------------ sets


@dataclass(frozen=True)
class Program:
    """``NAME(params).=SEQ`` ... ``END``."""

    name: str
    params: tuple[str, ...]
    body: tuple[Stmt, ...]
    line: int


@dataclass(frozen=True)
class FunctionDef:
    """A one-line function, ``f(x,y)=3ax+a^2y, a=2+x`` (1964 p.13)."""

    name: str
    params: tuple[str, ...]
    value: Expr
    equations: tuple[Equation, ...]
    line: int


@dataclass(frozen=True)
class DefinitionSet:
    """``DEFINE`` ... ``DEFINE``: what is declared before the programs."""

    declarations: tuple[Declare, ...]
    lets: tuple[Let, ...]
    functions: tuple[FunctionDef, ...]
    programs: tuple[Program, ...]
    line: int

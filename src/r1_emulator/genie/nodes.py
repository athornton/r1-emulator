"""The syntax tree of a GENIE definition set.

Every node is a frozen dataclass.  Statements carry ``line`` (the source
line) and ``label`` (``""`` when unlabelled) as keyword fields, so that
``Repeat()`` and ``Rem("text")`` read as in the manual.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from .library import Shape, Type

__all__ = [
    "Abs",
    "Address",
    "And",
    "Ap2",
    "ArithOp",
    "ArrayRef",
    "Assign",
    "Bcd",
    "BinOp",
    "Call",
    "Complex",
    "CondAssign",
    "Declare",
    "DefinitionSet",
    "Equation",
    "Erase",
    "Execute",
    "Expr",
    "Flag",
    "FlagName",
    "For",
    "Format",
    "FunctionDef",
    "Infer",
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
    "Page",
    "Power",
    "Pred",
    "Program",
    "ProgramKind",
    "Rel",
    "RelOp",
    "Rem",
    "Repeat",
    "SetLights",
    "Stmt",
    "Sub",
    "Title",
]

NumKind = Literal["int", "float", "octal"]
ArithOp = Literal["+", "-", "*", "/"]
RelOp = Literal["=", "/=", "<", "!<", "<=", "!<="]
FlagName = Literal["EOV", "NEO"]
IoVerb = Literal[
    "DATA",
    "PRINT",
    "PUNCH",
    "READ",
    # 1967 only (1967 p.38-43).
    "DPUNCH",
    "INPUT",
    "OUTPUT",
    "ACCEPT",
    "DISPLAY",
]
ProgramKind = Literal["SEQ", "RSEQ", "ORG"]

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
    """Unary minus, which binds before ``^`` in 1964 (p.22), after it in
    1967 (1967 p.27 rule 14).

    ``bare_power`` is True for a 1967 ``-A^B`` written without parentheses
    round ``A^B``, which 1964 GENIE read as ``(-A)^B`` (planner's call 63).
    It does not take part in comparisons, so ``-(A^B)`` and ``-A^B`` are
    equal trees.
    """

    e: Expr
    bare_power: bool = field(default=False, compare=False)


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


@dataclass(frozen=True)
class Complex:
    """``re+/im``: a complex value in Cartesian form, 1967 only (1967 p.23
    rule 2).

    ``re-/im`` is ``re+/(-im)`` (p.23), so it parses as ``Complex(re,
    Neg(im))`` with ``minus`` True: analysis refuses it for non-scalar
    parts.  ``minus`` does not take part in comparisons.
    """

    re: Expr
    im: Expr
    minus: bool = field(default=False, compare=False)


@dataclass(frozen=True)
class ArrayRef:
    """``(A_J)_K``: an element of an element of an ARRAY (1967 p.26 rule
    12).  INNER selects the non-scalar; INDICES subscript it.
    """

    inner: Sub
    indices: tuple[Expr, ...]


@dataclass(frozen=True)
class Rel:
    """``L r R``: an arithmetic predicate (1964 p.25), and in 1967 also a
    value, TRUE or FALSE (1967 p.26 rule 13).
    """

    op: RelOp
    left: Expr
    right: Expr


Expr = (
    Num
    | Name
    | Address
    | Neg
    | Abs
    | Not
    | BinOp
    | Power
    | Sub
    | Call
    | ArrayRef
    | Rel
    | Complex
)

# ------------------------------------------------------------ predicates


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
    (planner's call 16).  The value is a number (a minus sign folded in),
    a name (TRUE, FALSE, another name, or a register), or in 1967 a
    complex constant ``[-]num+/[-]num`` or ``-/``: a `Complex` of two
    numbers, each sign folded in (1967 p.18; planner's call 105).
    """

    name: str
    value: Num | Name | Complex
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


@dataclass(frozen=True)
class Infer(_Statement):
    """``INFER`` a type, a shape, or both (1967 p.14); None where not
    given.
    """

    type: Type | None
    shape: Shape | None


@dataclass(frozen=True)
class Erase(_Statement):
    """``ERASE A,B,C``: free non-scalars (1967 p.35-36)."""

    names: tuple[str, ...]


@dataclass(frozen=True)
class Title(_Statement):
    """``TITLE text``: print one line (1967 p.42)."""

    text: str


@dataclass(frozen=True)
class Page(_Statement):
    """``PAGE k,...``: printer spacing (1967 p.42); empty for a new page."""

    numbers: tuple[int, ...]


@dataclass(frozen=True)
class SetLights(_Statement):
    """``SET not SL^5, SL^9``: (k, on) for each light, in order (1967
    p.44).
    """

    items: tuple[tuple[int, bool], ...]


@dataclass(frozen=True)
class Format(_Statement):
    """A FORMAT's text, verbatim (1967 p.41; planner's call 34)."""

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
    | Infer
    | Erase
    | Title
    | Page
    | SetLights
    | Format
)

# ------------------------------------------------------------ sets


@dataclass(frozen=True)
class Program:
    """``NAME(params).=SEQ`` ... ``END``; 1967 also has ``.=RSEQ`` and
    ``.=ORG`` (1967 p.6, p.49).
    """

    name: str
    params: tuple[str, ...]
    body: tuple[Stmt, ...]
    line: int
    kind: ProgramKind = "SEQ"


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
    """``DEFINE`` ... ``DEFINE``: what is declared before the programs.

    ``infers`` are the 1967 INFER declarations outside programs, in
    source order (1967 p.14).
    """

    declarations: tuple[Declare, ...]
    lets: tuple[Let, ...]
    functions: tuple[FunctionDef, ...]
    programs: tuple[Program, ...]
    line: int
    infers: tuple[Infer, ...] = ()

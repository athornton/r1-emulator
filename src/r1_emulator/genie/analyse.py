"""Analyse GENIE: symbols, types, storage, LET, reordering.

`analyse_set` turns each one-line function and program of a definition
set into a `ProgramInfo`: its symbols (keyed by AP1 spelling, so names
agree in their first five characters, 1964 p.6 and p.59), its comments
on unlike types, and its body with compound commands in coded order
(`reorder`, 1964 p.19).  `rearrange_in` (1964 p.88-89) and
`temporaries` serve the code generator: `rearrange_in` rearranges only
the numeric scalar strings, leaving those in `ProgramInfo.as_written`
(Boolean or non-scalar strings) in the given order.  Those four live in
`rearrange` and are re-exported here; the expression checks are the
mixin `analyse_expr.ExpressionAnalyser`, each module with its own
choices.

Choices where the manual is silent (each is also noted where it is made):

- ``LET K=3`` needs ``INTEGER K`` first and ``LET t=TRUE`` needs
  ``BOOLEAN t`` (p.15 "if the variable has first been appropriately
  declared"); otherwise the LET is refused, as is a floating point value
  for a name declared INTEGER or BOOLEAN.
- A program may name its own codeword in ``LET #NAME=+addr`` (p.15);
  it then has a symbol of its own, EXTERNAL and a function.
- A compound EXECUTE (p.30) becomes two statements in coded order: the
  equations as one `Assign`, and the EXECUTE without equations.  The
  first statement takes the label.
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
- Registers used by name: B1-B5, SL and IL are integer; T4-T7 take the
  type of their first value, as internals do (p.34, p.83).

1967 GENIE is analysed by the same classes with `rules.RULES_1967`; page
references for it are "1967 p.N".  Its choices where the manual is silent:

- INFER (1967 p.14) holds from where it stands, in source order, to the
  INFER that respecifies it, across the programs of the definition set.
  It gives the type of an internal first seen on the right (internals
  are scalars, p.14, so its shape does not apply to them), and the type
  and shape of an undeclared parameter first used on the right.  An
  undeclared parameter first stored into takes the right side's type and
  shape (p.14 "inference will give a proper description").
- An element of an ARRAY is a vector, or a matrix while ``INFER MATRIX``
  holds (planner's call 47): a declaration has one shape word (p.14), so
  it cannot say.
- ``LET #NAME=+addr`` may also fix a declared external scalar: p.19 says
  the form "must be used for every numbered scalar".
- PRINT and the other list commands refuse ARRAYs and fast registers
  (p.38); a function, which p.38 allows, is PUNCHed and READ as its
  program block, and refused by the others (planner's call 78).  ERASE
  takes vectors, matrices and arrays (p.35).
- Several elements of one non-scalar may be stored in one command
  (p.28), so only whole names must differ across ``=``.
"""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, override

from .. import asm, isa
from ..word import WORD_MASK, float_word, int_to_word
from .analyse_expr import _SHORT_LOGICAL, ExpressionAnalyser, _octal_type
from .dialect import Dialect, GenieError
from .library import Shape, Storage, Type
from .nodes import (
    Ap2,
    Assign,
    BinOp,
    Complex,
    CondAssign,
    Declare,
    DefinitionSet,
    Equation,
    Erase,
    Execute,
    Expr,
    For,
    Format,
    FunctionDef,
    Infer,
    Io,
    Jump,
    Let,
    LetItem,
    Name,
    Num,
    Program,
    Repeat,
    Stmt,
    Sub,
    Title,
)
from .rearrange import (
    _key,
    _target_key,
    rearrange,
    rearrange_in,
    reorder,
    temporaries,
)
from .rules import Rules, rules_for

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

_RESULT = "RESUL"  # ap2_name("RESULT")

# The registers usable as GENIE names are `Rules.registers`.  In 1964 B6
# and PF "may not be used in Genie language" (1964 p.34); in 1967 they
# are private names (1967 p.8).
_NOT_GENIE = frozenset({"B6", "PF"})
# Registers a LET may name (the interface's list; p.16 shows B5).
_LET_REGISTERS = frozenset(
    {"T4", "T5", "T6", "B3", "B4", "B5", "CC", "SL", "IL"}
)
_LET_REGISTERS_1967 = _LET_REGISTERS - {"IL"}  # no IL in 1967 (p.8)
_NONE: Mapping[str, str] = MappingProxyType({})
_ZERO = "Z"  # the zero register: 1967 reads it, never stores it (call 42)


def _article(noun: str) -> str:
    """Return NOUN with its indefinite article: "a vector", "an array"."""
    return f"{'an' if noun[0] in 'aeiou' else 'a'} {noun}"


_AP1_REGISTERS = frozenset(
    {*isa.A_NAMES, *isa.B_NAMES, *isa.SPECIAL_NAMES.values(), "I"}
)
_AP2_TAGS = frozenset({"TG1", "TG2", "TG3"})
_AP2_TERM = re.compile(
    r"(?P<num>\d+\.\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?|\d+)"
    r"|(?P<name>[.←%A-Za-z][A-Za-z0-9.←]*)"
)


def _cite(rules: Rules, p64: str, p67: str) -> str:
    """Return the page citation for the dialect: ``1964 p.N`` or 1967's."""
    if rules.dialect is Dialect.GENIE_1964:
        return f"1964 p.{p64}"
    return f"1967 p.{p67}"


@dataclass
class Symbol:
    """A name of a program, by its AP1 spelling.

    RESULT (``RESUL``) is a REGISTER: ``register="T7"`` for a scalar, and
    ``fixed`` the non-scalar accumulator's codeword, the dialect's
    `Rules.accumulator`, for a non-scalar (1964 p.78; 1967 p.87).
    A parameter that is a function has ``function=True`` (planner's call
    46).
    """

    name: str  # AP1 spelling, ap2_name(source name)
    type: Type
    shape: Shape
    storage: Storage
    function: bool = False
    param_index: int = 0  # k (1-based) for PARAMETER
    register: str = ""  # T4-T6, B3-B5, CC, SL, IL; a fast parameter
    constant: int | None = None  # word value of a LET constant
    pair: tuple[float, float] | None = None  # a complex LET constant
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
    kind: str = "SEQ"
    """``SEQ``, or 1967's ``RSEQ`` or ``ORG`` (1967 p.6, p.49)."""
    dialect: Dialect = Dialect.GENIE_1964
    declared_order: list[str] = field(default_factory=list)
    """The internals the program declares, in declaration order (planner's
    call 44)."""
    element_shapes: dict[int, Shape] = field(default_factory=dict)
    """The shape analysis gave each ARRAY element in a formula, the INFER
    shape where it stands, keyed by the `Sub` node's ``id()`` (planner's
    call 76).  `rearrange_in` carries an entry to a node it rebuilds."""
    complex_line: int | None = None
    """The first line that needs a complex value, or None: the 1967 code
    generator refuses complex values until milestone 3 generates them."""
    io_copies: list[Symbol] = field(default_factory=list)
    """An RSEQ's private words that an I/O list names, in order of first
    I/O use: each is listed through a word ``←IOn`` (planner's call 78)."""
    callees: dict[str, list[Symbol]] = field(default_factory=dict)
    """The parameters of each program of the compile, by name, which the
    compiler sets: a complex one is two words (1967 p.91)."""


# ------------------------------------------------------------ analysis


def _declared(d: Declare, rules: Rules) -> dict[str, str]:
    """Return a declaration's words by group: type, shape and function."""
    groups: dict[str, str] = {}
    for word in d.words:
        group = (
            "type"
            if word in rules.type_words
            else "shape"
            if word in rules.shape_words
            else "function"
        )
        if groups.get(group, word) != word:
            raise GenieError(
                d.line,
                f"{groups[group]} and {word}: not more than one declaration "
                f"in each group ({_cite(rules, '10', '14')})",
            )
        groups[group] = word
    return groups


def _symbol(
    key: str, groups: dict[str, str], storage: Storage, rules: Rules
) -> Symbol:
    return Symbol(
        key,
        rules.type_words.get(groups.get("type", ""), Type.FLOAT),
        rules.shape_words.get(groups.get("shape", ""), Shape.SCALAR),
        storage,
        function="function" in groups,
    )


def _fixed_value(item: LetItem, line: int, rules: Rules) -> int:
    value = item.value
    if not (isinstance(value, Num) and value.kind == "octal"):
        raise GenieError(
            line,
            f"LET #{item.name} takes +octal ({_cite(rules, '15', '18-19')})",
        )
    return int(value.value)


class _SetAnalyser:
    """The externals of a definition set, then each program in turn.

    It also holds the INFER defaults (1967 p.14), which change in source
    order as the set's programs are analysed.
    """

    def __init__(
        self,
        dset: DefinitionSet,
        rules: Rules,
        fast_callees: Mapping[str, str] = _NONE,
    ) -> None:
        self.dset = dset
        self.rules = rules
        self.fast_callees = fast_callees
        """The compile's programs whose single parameter is a fast
        register: name -> register (planner's call 77)."""
        self.externals: dict[str, Symbol] = {}
        self.opcodes: dict[str, int] = {}
        self.infer_type = Type.FLOAT  # p.14: real, scalar, non-function
        self.infer_shape = Shape.SCALAR
        programs = [p.name for p in dset.programs]
        functions = [f.name for f in dset.functions]
        self.set_names = {_key(n) for n in programs + functions}
        if rules.dialect is Dialect.GENIE_1967:
            self.declared_first()
        self.declare()
        for let in dset.lets:
            self.set_let(let)

    def declared_first(self) -> None:
        """Externals and parameters are declared before any ``.=`` (1967
        p.14).
        """
        first = min((p.line for p in self.dset.programs), default=None)
        for d in self.dset.declarations:
            if first is not None and d.line > first:
                raise GenieError(
                    d.line,
                    "externals and parameters are declared before any .= "
                    "(1967 p.14)",
                )

    def declare(self) -> None:
        rules = self.rules
        groups: dict[str, dict[str, str]] = {}
        for d in self.dset.declarations:
            new = _declared(d, rules)
            for name in d.names:
                have = groups.setdefault(_key(name), {})
                for group, word in new.items():
                    if have.get(group, word) != word:
                        raise GenieError(
                            d.line,
                            f"{name} is declared {have[group]} and {word} "
                            f"({_cite(rules, '10', '14')})",
                        )
                    have[group] = word
        for key, g in groups.items():
            self.externals[key] = _symbol(key, g, Storage.EXTERNAL, rules)
        for f in self.dset.functions:
            key = _key(f.name)
            sym = self.externals.setdefault(
                key, _symbol(key, {}, Storage.EXTERNAL, rules)
            )
            sym.function = True

    def set_let(self, let: Let) -> None:
        """Apply a LET outside a program: only ``#NAME=+n`` (1964 p.15)."""
        for item in let.items:
            if not item.address:
                raise GenieError(
                    let.line,
                    "the only LET outside a program is LET #NAME=+address "
                    f"({_cite(self.rules, '15', '5')})",
                )
            value = _fixed_value(item, let.line, self.rules)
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
            _fix(
                self.externals.get(key), item.name, value, let.line, self.rules
            )

    def infer(self, st: Infer) -> None:
        """Respecify what ST specifies (1967 p.14)."""
        if st.type is not None:
            self.infer_type = st.type
        if st.shape is not None:
            self.infer_shape = st.shape

    def infos(self) -> list[ProgramInfo]:
        units: list[Program | FunctionDef] = [
            *self.dset.programs,
            *self.dset.functions,
        ]
        units.sort(key=lambda u: u.line)
        infers = sorted(self.dset.infers, key=lambda i: i.line)
        out = []
        for unit in units:
            while infers and infers[0].line < unit.line:
                self.infer(infers.pop(0))
            out.append(_ProgramAnalyser(self, unit).run())
        return out


def _fix(
    sym: Symbol | None, name: str, value: int, line: int, rules: Rules
) -> None:
    """Give a function, vector or matrix a fixed codeword (1964 p.15).

    1967 also fixes a declared external scalar's address: the form "must
    be used for every numbered scalar, program, vector, or matrix" (1967
    p.19).
    """
    numbered = sym is not None and (
        sym.function
        or sym.shape is not Shape.SCALAR
        or (
            rules.dialect is Dialect.GENIE_1967
            and sym.storage is Storage.EXTERNAL
        )
    )
    if sym is None or not numbered:
        what = (
            "function, vector or matrix (1964 p.15)"
            if rules.dialect is Dialect.GENIE_1964
            else "external, function, vector or matrix (1967 p.18-19)"
        )
        raise GenieError(
            line, f"LET #{name}: a fixed codeword is for a declared {what}"
        )
    sym.fixed = value


class _ProgramAnalyser(ExpressionAnalyser):
    """Symbols and body of one program or one-line function."""

    def __init__(self, sa: _SetAnalyser, unit: Program | FunctionDef) -> None:
        self.sa = sa
        self.rules = sa.rules
        self.is_1967 = sa.rules.dialect is Dialect.GENIE_1967
        self.unit = unit
        self.own = _key(unit.name)
        self.symbols = {
            k: dataclasses.replace(v) for k, v in sa.externals.items()
        }
        self.opcodes = dict(sa.opcodes)
        self.comments: list[str] = []
        self.as_written: set[BinOp] = set()
        self.element_shapes: dict[int, Shape] = {}
        self.aliases: dict[str, str] = {}
        self.seen: set[str] = set()
        self.loops: list[tuple[str, int]] = []
        self.formats: set[str] = set()  # labels of FORMAT statements
        self.declared_order: list[str] = []
        self.complex_line: int | None = None
        self.switched: dict[int, str] = {}
        # 1967 parameters whose type and shape come from their first use.
        self.pending: set[str] = set()
        self.params: list[Symbol] = []
        for k, name in enumerate(unit.params):
            self.params.append(self.param(k, name))

    # -- names

    @override
    def error(self, line: int, message: str) -> GenieError:
        return GenieError(line, message)

    @override
    def cite(self, p64: str, p67: str) -> str:
        return _cite(self.rules, p64, p67)

    def param(self, k: int, name: str) -> Symbol:
        key = _key(name)
        if any(p.name == key for p in self.params):
            raise self.error(self.unit.line, f"parameter {name} twice")
        base = self.symbols.get(key)
        if key in self.rules.fast_parameters:  # a single fast parameter (p.77)
            type_ = Type.INTEGER if key[0] == "B" else Type.FLOAT
            sym = Symbol(
                key, type_, Shape.SCALAR, Storage.PARAMETER, register=key
            )
        elif base is None:
            sym = Symbol(key, Type.FLOAT, Shape.SCALAR, Storage.PARAMETER)
            if self.is_1967:
                self.pending.add(key)  # inferred where first used (p.14)
        else:
            sym = dataclasses.replace(base, storage=Storage.PARAMETER)
        sym.param_index = k + 1
        self.symbols[key] = sym
        return sym

    @override
    def name_key(self, src: str) -> str:
        """Return the key a source name stands for, through LET aliases."""
        return self.resolve(_key(src))

    @override
    def resolve(self, key: str) -> str:
        while key in self.aliases:
            key = self.aliases[key]
        return key

    def is_register(self, key: str) -> bool:
        """Say whether KEY names a register in GENIE commands."""
        return key in self.rules.registers or (
            not self.is_1967 and key in _NOT_GENIE
        )

    def register(self, key: str, line: int, type_: Type) -> Symbol:
        """Return the symbol of a register used by name."""
        if key in _NOT_GENIE and not self.is_1967:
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
        if self.is_register(key):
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
                "RESULT may appear only on the left hand side "
                f"({self.cite('78', '15')})",
            )
        if key in self.rules.vocabulary:
            raise self.error(
                line,
                f"{src} is in the GENIE vocabulary and may not be a private "
                f"name ({self.cite('7', '8')})",
            )
        return None

    def infer_pending(self, key: str, value: tuple[Type, Shape]) -> None:
        """Describe a 1967 parameter at its first use (1967 p.14)."""
        if key in self.pending:
            self.pending.discard(key)
            sym = self.symbols[key]
            sym.type, sym.shape = value

    def inferred(self) -> tuple[Type, Shape]:
        """Return the INFER defaults now in force (1967 p.14)."""
        return self.sa.infer_type, self.sa.infer_shape

    @override
    def element_shape(self) -> Shape:
        """Return the shape of an ARRAY's element (planner's call 47)."""
        shape = self.sa.infer_shape
        return shape if shape in (Shape.VECTOR, Shape.MATRIX) else Shape.VECTOR

    @override
    def use(self, src: str, line: int) -> Symbol:
        """Return the symbol of a name used as a value, creating it."""
        key = self.resolve(_key(src))
        self.seen.add(key)
        if key in self.symbols:
            self.infer_pending(key, self.inferred())
            return self.symbols[key]
        if sym := self.vocabulary(key, src, line):
            return sym
        # p.11 and p.83 rule 1: first on the right, floating point.  In
        # 1967 INFER may give another type; internals are scalars (p.14).
        sym = Symbol(key, self.sa.infer_type, Shape.SCALAR, Storage.INTERNAL)
        self.symbols[key] = sym
        return sym

    def result(self, value: tuple[Type, Shape]) -> Symbol:
        """Return RESULT: T7 for a scalar, else the accumulator U*'s
        codeword (1964 p.78; 1967 p.87).  An undeclared 1967 program's
        RESULT takes the shape of its first store, and is complex if that
        is ("RESULT=scalar or non-scalar arithmetic expression", p.15;
        p.87; INVERT, p.78 line 104, is declared only by its caller).
        """
        if _RESULT in self.symbols:
            return self.symbols[_RESULT]
        own = self.symbols.get(self.own)
        if own:
            type_, shape = own.type, own.shape
        elif self.is_1967:
            shape = value[1]
            type_ = Type.COMPLEX if value[0] is Type.COMPLEX else Type.FLOAT
        else:
            type_, shape = Type.FLOAT, Shape.SCALAR
        sym = Symbol(_RESULT, type_, shape, Storage.REGISTER)
        if shape is Shape.SCALAR:
            sym.register = "T7"
        else:
            sym.fixed = self.rules.accumulator  # U*
        self.symbols[_RESULT] = sym
        return sym

    def target(self, src: str, line: int, value: tuple[Type, Shape]) -> Symbol:
        """Return the symbol of a name stored into, creating it."""
        key = self.resolve(_key(src))
        self.seen.add(key)
        if key == _RESULT:
            return self.result(value)
        if self.is_1967 and key == _ZERO:
            raise self.error(
                line,
                "Z is the zero register, and may not be stored into "
                "(1967 p.8; planner's call 42)",
            )
        if key in self.symbols:
            self.infer_pending(key, value)
            sym = self.symbols[key]
            if sym.storage in (Storage.CONSTANT, Storage.LABEL):
                what = sym.storage.value
                raise self.error(line, f"{src} is a {what}, not a variable")
            if sym.function and sym.storage is Storage.EXTERNAL:
                raise self.error(line, f"{src} is a function, not a variable")
            return sym
        if self.is_register(key):
            return self.register(key, line, value[0])
        self.vocabulary(key, src, line)
        if value[1] is not Shape.SCALAR:
            where = (
                "SEQ (1964 p.9)" if not self.is_1967 else "any .= (1967 p.14)"
            )
            raise self.error(
                line,
                f"{src} is internal, and internal variables are scalars; "
                f"declare it before {where}",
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
            raise self.error(
                line, f"FOR {param} has no REPEAT ({self.cite('28', '33')})"
            )
        for key in sorted(self.pending):
            self.infer_pending(key, self.inferred())
        for alias in self.aliases:
            target = self.resolve(alias)
            if target not in self.symbols:
                self.use(target, unit.line)
            self.symbols[alias] = self.symbols[target]
        if any(s.type is Type.COMPLEX for s in self.symbols.values()):
            self.complex_line = self.complex_line or unit.line
        return ProgramInfo(
            self.own,
            self.params,
            self.symbols,
            body,
            self.comments,
            isinstance(unit, FunctionDef),
            self.opcodes,
            self.as_written,
            kind=unit.kind if isinstance(unit, Program) else "SEQ",
            dialect=self.rules.dialect,
            declared_order=self.declared_order,
            element_shapes=self.element_shapes,
            complex_line=self.complex_line,
            io_copies=self.io_copies(body),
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
            if isinstance(st, Format):
                self.formats.add(key)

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
            Infer: self.sa.infer,
            Erase: self.erase,
            Title: self.title,
        }
        # Rem, Bcd, Numbers, Format, Page and SetLights have nothing to
        # analyse.
        if handler := handlers.get(type(st)):
            handler(st)
        return [st]

    def let_statement(self, st: Let) -> None:
        for item in st.items:
            self.let(item, st.line)

    # -- declarations and LET

    def declare(self, d: Declare) -> None:
        groups = _declared(d, self.rules)
        if set(groups) - {"type"}:
            raise self.error(
                d.line,
                "non-scalars and functions are external, declared before "
                + (
                    "SEQ (1964 p.9)"
                    if not self.is_1967
                    else "any .= (1967 p.14)"
                ),
            )
        for name in d.names:
            key = _key(name)
            sym = self.symbols.get(key)
            if sym is not None and sym.storage is Storage.PARAMETER:
                raise self.error(
                    d.line,
                    f"parameter {name} must be declared before "
                    + (
                        "SEQ (1964 p.10)"
                        if not self.is_1967
                        else "any .= (1967 p.14)"
                    ),
                )
            if sym is not None or key in self.seen:
                raise self.error(
                    d.line,
                    f"{name} already has a type, which may not change "
                    f"({self.cite('83', '14')})",
                )
            self.symbols[key] = _symbol(
                key, groups, Storage.INTERNAL, self.rules
            )
            self.declared_order.append(key)

    def let(self, item: LetItem, line: int) -> None:
        """One NAME=value of a LET (1964 p.15-16; 1967 p.18-19)."""
        if item.address:
            value = _fixed_value(item, line, self.rules)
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
            _fix(self.symbols.get(key), item.name, value, line, self.rules)
            return
        key = _key(item.name)
        declared = self.let_name(key, item.name, line)
        sym: Symbol | None
        if isinstance(item.value, Num):
            sym = self.let_number(key, item.name, item.value, declared, line)
        elif isinstance(item.value, Complex):
            pair = self.complex_constant(item, declared, line)
            sym = Symbol(
                key, Type.COMPLEX, Shape.SCALAR, Storage.CONSTANT, pair=pair
            )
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
                f"LET {src} must come before {src} is used "
                f"({self.cite('15', '18')})",
            )
        sym = self.symbols.get(key)
        if key in self.aliases or (
            sym is not None and sym.storage is not Storage.INTERNAL
        ):
            raise self.error(
                line,
                f"LET {src}: {src} is already a name "
                f"({self.cite('15', '18')})",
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
            # 1967: "The variable K takes on integer type" (p.18).
            if declared is not Type.INTEGER and not (
                self.is_1967 and declared is None
            ):
                raise self.error(
                    line,
                    f"LET {name}={value.value}: declare {name} "
                    "INTEGER first (1964 p.15)"
                    if not self.is_1967
                    else f"LET {name}={value.value}: an integer value for "
                    "a name declared otherwise (1967 p.18)",
                )
            word, type_ = int_to_word(int(value.value)), Type.INTEGER
        else:
            if declared not in (None, Type.FLOAT):
                raise self.error(
                    line,
                    f"LET {name}: a floating point value for a name "
                    f"declared otherwise ({self.cite('15', '18')})",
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
            # 1967: "The variables t and No take on Boolean type" (p.18).
            if declared is not Type.BOOLEAN and not (
                self.is_1967 and declared is None
            ):
                raise self.error(
                    line,
                    f"LET {name}={src}: declare {name} BOOLEAN "
                    "first (1964 p.15)"
                    if not self.is_1967
                    else f"LET {name}={src}: a Boolean value for a name "
                    "declared otherwise (1967 p.18)",
                )
            word = TRUE_WORD if other == "TRUE" else FALSE_WORD
            return Symbol(
                key,
                Type.BOOLEAN,
                Shape.SCALAR,
                Storage.CONSTANT,
                constant=word,
            )
        registers = _LET_REGISTERS_1967 if self.is_1967 else _LET_REGISTERS
        if other in registers:
            # LET COUNT=B5: the register is used for the name (p.16).
            type_ = declared or Type.FLOAT
            if type_ is Type.COMPLEX:  # a register is one word (call 102)
                raise self.error(
                    line, f"LET {name}={src}: {name} is complex (1967 p.96)"
                )
            if other[0] in "BC" or other in _SHORT_LOGICAL:
                type_ = Type.INTEGER
            return Symbol(
                key, type_, Shape.SCALAR, Storage.REGISTER, register=other
            )
        if other in self.rules.vocabulary:
            raise self.error(
                line,
                f"LET {name}={src}: a LET may name T4-T6, B3-B5, CC, "
                + (
                    "SL or IL (1964 p.16, p.34)"
                    if not self.is_1967
                    else "or SL (1967 p.19, p.47)"
                ),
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
        # 1967: "More than one element of the same non-scalar may be
        # defined in one command" (p.28); whole names must still differ.
        if self.rules.several_elements:
            eqs = [eq for eq in eqs if isinstance(eq.target, Name)]
        keys = [_target_key(eq.target, self.name_key) for eq in eqs]
        for k, key in enumerate(keys):
            if key in keys[:k]:
                raise self.error(
                    line,
                    f"{key} is defined more than once in one command "
                    f"({self.cite('23', '28')})",
                )

    def assign(self, st: Assign) -> tuple[Equation, ...]:
        self.check_distinct(st.equations, st.line)
        ordered = reorder(st.equations, self.name_key)
        for eq in ordered:
            self.store_value(eq.target, eq.value, st.line)
        return tuple(ordered)

    def cond_assign(self, st: CondAssign) -> None:
        for value, pred in st.cases:
            if pred is not None:
                self.pred(pred, st.line)
            self.store_value(st.target, value, st.line)

    def store_value(self, target: Name | Sub, value: Expr, line: int) -> None:
        """Store the expression VALUE across ``=``.

        In 1967 the zero register Z (planner's call 42) has no type in
        the manual: it reads 0, which is 0 of either type, so a store of
        Z alone gives no unlike-types comment (final review Minor 3).
        """
        typeless = (
            self.is_1967
            and isinstance(value, Name)
            and _key(value.name) == _ZERO
        )
        self.store(target, self.expr(value, line), line, typeless=typeless)

    def store(
        self,
        target: Name | Sub,
        value: tuple[Type, Shape],
        line: int,
        *,
        typeless: bool = False,
    ) -> None:
        """Store VALUE across ``=`` (1964 p.23, p.83).

        TYPELESS says the value has no type of its own (`store_value`).
        """
        if isinstance(target, Name):
            src = target.name
            sym = self.target(src, line, value)
            shape = sym.shape
        else:
            src = target.base
            sym = self.use(src, line)
            self.subscripts(target.indices, line)
            # An ARRAY's element is a non-scalar (1967 p.26; call 47).
            shape = (
                self.element_shape()
                if sym.shape is Shape.ARRAY
                else Shape.SCALAR
            )
        if value[1] is not shape:
            raise self.error(
                line,
                f"{src} is {_article(shape.value)}, right side is "
                f"{_article(value[1].value)}",
            )
        self.store_complex(sym, src, value, line)
        if value[0] is not sym.type and not typeless:
            self.comments.append(
                f"line {line}: equating unlike types: {src} is "
                f"{sym.type.value}, right side is {value[0].value}"
            )

    @override
    def label_ref(self, label: str, line: int) -> None:
        """Check ``#label``.  "'END' is a label in every program and may be
        transferred to" (1964 p.27).
        """
        if label == "END":
            return
        sym = self.symbols.get(_key(label))
        if sym is None or sym.storage is not Storage.LABEL:
            raise self.error(
                line,
                f"{label} is not a label of this program "
                f"({self.cite('27', '32')})",
            )

    def jump(self, st: Jump) -> None:
        for label, pred in st.cases:
            self.label_ref(label, st.line)
            if pred is not None:
                self.pred(pred, st.line)

    def repeat(self, st: Repeat) -> None:
        if not self.loops:
            raise self.error(
                st.line, f"REPEAT without FOR ({self.cite('28', '33')})"
            )
        self.loops.pop()

    def for_(self, st: For) -> None:
        """FOR P=A,B,C: scalar elements (1964 p.28; 1967 p.33)."""
        if any(p == _key(st.param) for p, _ in self.loops):
            raise self.error(
                st.line,
                f"{st.param} already controls an enclosing loop "
                f"({self.cite('28', '33')})",
            )
        self.store_value(Name(st.param), st.first, st.line)
        types = [self.symbols[self.name_key(st.param)].type]
        for e in (st.step, st.last):
            type_, shape = self.expr(e, st.line)
            types.append(type_)
            if shape is not Shape.SCALAR:
                raise self.error(
                    st.line,
                    "the elements of FOR are scalars "
                    f"({self.cite('28', '33')})",
                )
        if Type.COMPLEX in types:
            raise self.error(
                st.line,
                "the elements of FOR are integer or floating point (1967 "
                "p.33)",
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
                self.store_value(eq.target, eq.value, st.line)
                run.append(eq)
        flush()
        return out

    def io(self, st: Io) -> None:
        for name in st.names:
            sym = self.use(name, st.line)
            if sym.storage is Storage.PARAMETER and sym.register:
                raise self.error(
                    st.line,
                    f"{st.verb} {name}: fast registers may not be listed "
                    f"({self.cite('76', '38')})",
                )  # planner's call 78
            if self.is_1967:
                self.io_1967(st, name, sym)
            elif sym.function:
                raise self.error(
                    st.line,
                    f"{st.verb} of a function is not 1964 GENIE (1964 p.31)",
                )
            if sym.storage is Storage.LABEL:
                raise self.error(
                    st.line, f"{st.verb} {name}: not a variable (1964 p.31)"
                )
            if st.verb in ("DATA", "READ") and sym.storage is Storage.CONSTANT:
                raise self.error(
                    st.line,
                    f"{st.verb} {name}: {name} is a LET constant, with no "
                    f"storage ({self.cite('15', '18')})",
                )
            if st.verb in ("PUNCH", "READ") and sym.storage not in (
                Storage.EXTERNAL,
                Storage.PARAMETER,
            ):
                raise self.error(
                    st.line,
                    f"{st.verb} applies only to names on the symbol table: "
                    f"externals and parameters ({self.cite('32', '39')})",
                )

    def title(self, st: Title) -> None:
        """TITLE prints its text as it stands (1967 p.42): it compiles as a
        FORMAT and a SCRIBE with no other argument (planner's call 35), so
        a dummy character ``a``-``f`` in it is an error.
        """
        if dummies := sorted(set(st.text) & set("abcdef")):
            raise self.error(
                st.line,
                f"TITLE text is printed as it stands: {', '.join(dummies)} "
                "would be a FORMAT dummy (1967 p.42; planner's call 35)",
            )

    def erase(self, st: Erase) -> None:
        """ERASE frees non-scalars (1967 p.35)."""
        for name in st.names:
            if self.use(name, st.line).shape is Shape.SCALAR:
                raise self.error(
                    st.line,
                    f"ERASE {name}: ERASE frees vectors, matrices and "
                    "arrays (1967 p.35)",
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
            if name in _AP1_REGISTERS or key in self.rules.vocabulary:
                continue
            self.seen.add(key)
            self.symbols.setdefault(
                key, Symbol(key, Type.FLOAT, Shape.SCALAR, Storage.INTERNAL)
            )


def analyse_set(
    dset: DefinitionSet,
    dialect: Dialect,
    *,
    fast_callees: Mapping[str, str] = _NONE,
) -> list[ProgramInfo]:
    """Analyse a definition set: one entry per one-line function and
    program, in source order.  FAST_CALLEES maps the compile's programs
    whose single parameter is a fast register to that register, for the
    check of their calls' arguments (planner's call 77).

    Raises
    ------
    GenieError
        For a name, type or storage error, with its source line, or a 1967
        construct not implemented yet.
    """
    return _SetAnalyser(dset, rules_for(dialect), fast_callees).infos()

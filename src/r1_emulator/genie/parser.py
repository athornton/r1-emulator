"""Parse GENIE source into definition sets, 1964 or 1967.

Recursive descent over the statements of `source.statements` and the
tokens of `lexer.tokenize`, with the dialect's `rules.Rules`.  What
follows describes 1964 GENIE; 1967 GENIE differs as its rules say:
relations are values (1967 p.26), ``-A^B`` is ``-(A^B)`` (p.27), one
command may store several elements of a non-scalar (p.28), and it has
``GO TO``, ``.=RSEQ``, ``.=ORG``, INFER, ARRAY, TITLE, PAGE, SET, FORMAT,
ERASE and more input-output verbs.  Precedence follows 1964 p.19 and p.25,
tightest first: unary inflections, subscription, exponentiation, ``*``
and ``/``, ``+`` and binary ``-``, relations, ``and``, ``or``.  Unary minus
binds before ``^``, so ``-A^B`` is ``(-A)^B`` (p.22).  Adjacent operands
multiply (p.21 rule 5).  A name followed by ``(`` is a call only if it is a
function: declared FUNCTION in the set, defined by a one-line function,
or in the 1964 library (p.14).  Otherwise it is implied multiplication.

Choices where the manual is silent:

- A library or declared function followed by a single operand without
  parentheses is a call on that operand, as ``SIN X2`` on p.12.
- Declarations are read in one pass, as a one-pass compiler would: a
  function must be declared before the line that calls it.
- Several declaration words may share a statement (``INTEGER VECTOR A``),
  as the 1967 manual allows (p.13); the 1964 notes are silent.

In 1967 GENIE, a FUNCTION name in an argument list that is not followed
by arguments is the function itself, parsed as a `Name` (planner's call
46); analysis knows it is a function from its declaration.  A function
name followed by arguments is a `Call`, as in 1964.
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Collection, Mapping, Sequence
from typing import cast

from .. import asm
from .dialect import Dialect, GenieError, not_yet, refused_1967
from .lexer import Token, TokenKind, tokenize
from .library import PRIVATE_REFUSED
from .nodes import (
    Abs,
    Address,
    And,
    Ap2,
    ArithOp,
    ArrayRef,
    Assign,
    Bcd,
    BinOp,
    Call,
    CondAssign,
    Declare,
    DefinitionSet,
    Equation,
    Erase,
    Execute,
    Expr,
    Flag,
    FlagName,
    For,
    Format,
    FunctionDef,
    Infer,
    Io,
    IoVerb,
    Jump,
    Let,
    LetItem,
    Name,
    Neg,
    Not,
    Num,
    Numbers,
    NumKind,
    Or,
    Page,
    Power,
    Pred,
    Program,
    ProgramKind,
    Rel,
    RelOp,
    Rem,
    Repeat,
    SetLights,
    Stmt,
    Sub,
    Title,
)
from .rules import Rules, rules_for
from .source import Statement, statements

__all__ = ["parse"]

_NAME = r"[A-Z]+[a-z]*[0-9]*|[a-z]"
_NAME_RE = re.compile(_NAME)
_HEADER = re.compile(
    rf"(?P<name>{_NAME})\s*\((?P<params>[^)]*)\)\s*\.=\s*(?P<kind>\w+)"
)
_FUNCTION = re.compile(
    rf"(?P<name>{_NAME})\s*\((?P<params>[^)]*)\)\s*=(?P<rest>.*)"
)
_GO_TO = re.compile(r"GO\s*TO\b")
_GO_TO_1967 = re.compile(r"GO\s+TO\s+")

_DECLARATIONS = {
    "INTEGER": "INTEGER",
    "INTEGERS": "INTEGER",
    "SCALAR": "SCALAR",
    "SCALARS": "SCALAR",
    "BOOLEAN": "BOOLEAN",
    "BOOLEANS": "BOOLEAN",
    "VECTOR": "VECTOR",
    "VECTORS": "VECTOR",
    "MATRIX": "MATRIX",
    "MATRICES": "MATRIX",
    "FUNCTION": "FUNCTION",
    "FUNCTIONS": "FUNCTION",
}
# Declarations that exist only in 1967 GENIE (digest §5).
_DECLARATIONS_1967 = {
    "COMPLEX": "COMPLEX",
    "REAL": "REAL",
    "ARRAY": "ARRAY",
    "ARRAYS": "ARRAY",
}
# Commands that exist only in 1967 GENIE (1967 p.35-44; digest §5).
_COMMANDS_1967 = frozenset(
    {
        "TITLE",
        "PAGE",
        "SET",
        "ACCEPT",
        "DISPLAY",
        "DPUNCH",
        "INPUT",
        "OUTPUT",
        "INFER",
        "ERASE",
        "FORMAT",
    }
)
_ROUTINES_1967 = frozenset({"SCRIBE", "PRESCRIBE"})
_IO_VERBS = frozenset({"DATA", "PRINT", "PUNCH", "READ"})
_IO_VERBS_1967 = _IO_VERBS | {"DPUNCH", "INPUT", "OUTPUT", "ACCEPT", "DISPLAY"}
_RELATIONS = frozenset({"=", "/=", "<", "!<", "<=", "!<="})
_MAX_SUBSCRIPTS = 5  # 1964 p.22 rule 9; 1967 p.26 rule 12
_MAX_EQUATIONS_1967 = 15  # 1967 p.76, on INVERT line 24
_TEXT_COMMANDS_1967 = frozenset({"FORMAT", "TITLE", "REM"})
_PROGRAM_KINDS_1967 = frozenset({"SEQ", "RSEQ", "ORG"})
_PAGE_NUMBERS = range(1, 8)  # 1967 p.42; planner's call 36
_LIGHTS = range(1, 16)  # 1967 p.44
# The singular each 1967 declaration word stands for (1967 p.13).
_SINGULAR_1967 = {
    "INTEGERS": "INTEGER",
    "SCALARS": "SCALAR",
    "REALS": "REAL",
    "BOOLEANS": "BOOLEAN",
    "VECTORS": "VECTOR",
    "MATRICES": "MATRIX",
    "ARRAYS": "ARRAY",
    "FUNCTIONS": "FUNCTION",
}
_MODE_WORDS = frozenset({"FUNCTION", "FUNCTIONS"})

_RELATION_REFUSED = (
    "relations stand only in predicates in 1964 GENIE (1964 p.25)"
)


def _cite(rules: Rules, p64: str, p67: str) -> str:
    """Return the page citation for the dialect: ``1964 p.N`` or 1967's."""
    if rules.dialect is Dialect.GENIE_1964:
        return f"1964 p.{p64}"
    return f"1967 p.{p67}"


def _vocabulary_error(rules: Rules, line: int, name: str) -> GenieError:
    return GenieError(
        line,
        f"{name} is in the GENIE vocabulary and may not be a private name "
        f"({_cite(rules, '7', '8')})",
    )


def _private(rules: Rules, line: int, name: str) -> str:
    """Check a name the coder invents: a label, program, parameter, etc."""
    if asm.ap2_name(name) in rules.vocabulary:
        raise _vocabulary_error(rules, line, name)
    return name


def _parameters(rules: Rules, line: int, text: str) -> tuple[str, ...]:
    """Split and check a parameter list.

    A single parameter may be a fast register (1964 p.77; planner's call
    41); every other parameter is a private name (p.7).
    """
    params = _split_names(line, text)
    if len(params) == 1 and asm.ap2_name(params[0]) in rules.fast_parameters:
        return params
    for p in params:
        _private(rules, line, p)
    return params


def _genie_name(rules: Rules, line: int, name: str) -> str:
    """Check a name used in a GENIE command (planner's calls 15, 42)."""
    if rules.dialect is Dialect.GENIE_1964:
        if name in PRIVATE_REFUSED:
            raise _vocabulary_error(rules, line, name)
    elif name == "T7":
        raise GenieError(
            line, "T7 should never be used in the Genie language (1967 p.47)"
        )
    return name


class _Tokens:
    """A cursor over one statement's tokens, with the expression grammar."""

    def __init__(
        self,
        text: str,
        line: int,
        functions: Collection[str],
        rules: Rules,
        *,
        complex_construct: str = "+/",
    ) -> None:
        self.tokens = tokenize(text)
        self.line = line
        self.functions = functions
        self.rules = rules
        self.k = 0
        self.power_end = -1  # the cursor after the last A^B read
        if any(t.text == "+/" for t in self.tokens):
            if rules.dialect is Dialect.GENIE_1964:
                raise refused_1967(line, "+/")
            raise not_yet(line, complex_construct, milestone=3)
        if rules.dialect is Dialect.GENIE_1967:
            for a, b in itertools.pairwise(self.tokens):
                if (a.text, b.text) == ("-", "/") and b.pos == a.pos + 1:
                    raise not_yet(line, "-/", milestone=3)

    # -- cursor

    def peek(self, ahead: int = 0) -> Token:
        return self.tokens[min(self.k + ahead, len(self.tokens) - 1)]

    def next(self) -> Token:
        tok = self.peek()
        self.k += 1
        return tok

    def at(self, text: str) -> bool:
        tok = self.peek()
        return tok.kind in (TokenKind.OP, TokenKind.WORD) and tok.text == text

    def accept(self, text: str) -> bool:
        if self.at(text):
            self.k += 1
            return True
        return False

    def error(self, message: str) -> GenieError:
        return GenieError(self.line, message)

    def cite(self, p64: str, p67: str) -> str:
        return _cite(self.rules, p64, p67)

    def unexpected(self) -> GenieError:
        tok = self.peek()
        if tok.kind is TokenKind.END:
            return self.error("statement ends too soon")
        return self.error(f"cannot read {tok.text!r} here")

    def expect(self, text: str) -> None:
        if not self.accept(text):
            raise self.unexpected()

    def end(self) -> None:
        if self.peek().kind is not TokenKind.END:
            self.no_relation()
            raise self.unexpected()

    def name(self) -> str:
        tok = self.next()
        if tok.kind is not TokenKind.NAME:
            self.k -= 1
            raise self.unexpected()
        return tok.text

    def at_relation(self) -> bool:
        tok = self.peek()
        return tok.kind is TokenKind.OP and tok.text in _RELATIONS

    # -- operands

    def operand(self, e: Pred) -> Expr:
        """Return E if it may be an operand; refuse a predicate.

        In 1967 a relation is a value (1967 p.26 rule 13).
        """
        if isinstance(e, Rel):
            if self.rules.relations_are_values:
                return e
            raise self.error(_RELATION_REFUSED)
        if isinstance(e, (And, Or)):
            raise self.error(
                f"and, or join predicates only ({self.cite('25', '30')})"
            )
        if isinstance(e, Flag):
            raise self.error(
                "EOV and NEO stand only as predicates "
                f"({self.cite('26', '30-31')})"
            )
        return e

    # -- predicates (1964 p.25; 1967 p.26, p.30)

    def pred(self) -> Pred:
        p = self.pred_and()
        while self.accept("or"):
            p = Or(p, self.pred_and())
        return p

    def pred_and(self) -> Pred:
        p = self.pred_rel()
        while self.accept("and"):
            p = And(p, self.pred_rel())
        return p

    def pred_rel(self) -> Pred:
        left = self.sum(pred=True)
        if not self.at_relation():
            return left
        return self.relation(left, pred=True)

    def relation(self, left: Pred, *, pred: bool) -> Rel:
        """Read ``r R`` after LEFT; a second relation is refused."""
        op = cast("RelOp", self.next().text)
        rel = Rel(op, self.operand(left), self.operand(self.sum(pred=pred)))
        if self.at_relation():
            if self.rules.dialect is Dialect.GENIE_1964:
                raise self.error(
                    "F1 r F2 r' F3 is not permitted; write F1 r F2 and "
                    "F2 r' F3 (1964 p.25)"
                )
            raise self.error(
                "A r B r' C is not permitted; write (A r B)*(B r' C) "
                "(1967 p.26)"
            )
        return rel

    # -- expressions (1964 p.19-23; 1967 p.22-27)

    def no_relation(self) -> None:
        tok = self.peek()
        if (
            self.rules.dialect is Dialect.GENIE_1964
            and tok.kind is TokenKind.OP
            and tok.text in _RELATIONS - {"="}
        ):
            raise self.error(_RELATION_REFUSED)
        if tok.kind is TokenKind.WORD and tok.text in ("and", "or"):
            raise self.error(
                f"and, or join predicates only ({self.cite('25', '30')})"
            )

    def expression(self) -> Expr:
        e: Expr = self.operand(self.sum(pred=False))
        if self.rules.relations_are_values and self.at_relation():
            e = self.relation(e, pred=False)
        self.no_relation()
        return e

    def sum(self, *, pred: bool) -> Pred:
        e = self.term(pred=pred)
        while self.at("+") or self.at("-"):
            op = cast("ArithOp", self.next().text)
            left = self.operand(e)
            e = BinOp(op, left, self.operand(self.term(pred=pred)))
        return e

    def starts_operand(self) -> bool:
        tok = self.peek()
        if tok.kind in (TokenKind.NAME, TokenKind.INT, TokenKind.FLOAT):
            return True
        return tok.kind is TokenKind.OP and (
            tok.text == "(" or (tok.text == "|" and tok.value == 1)
        )

    def term(self, *, pred: bool) -> Pred:
        e = self.factor(pred=pred)
        while True:
            if self.at("*") or self.at("/"):
                op = cast("ArithOp", self.next().text)
            elif self.starts_operand():
                op = "*"  # implied multiplication (1964 p.21 rule 5)
            else:
                return e
            left = self.operand(e)
            e = BinOp(op, left, self.operand(self.factor(pred=pred)))

    def factor(self, *, pred: bool) -> Pred:
        if not self.rules.minus_before_power and self.accept("-"):
            # 1967: unary minus applies after exponentiation (p.27 rule 14).
            inner = self.factor(pred=pred)
            bare = isinstance(inner, Power) and self.k == self.power_end
            return Neg(self.operand(inner), bare_power=bare)
        if not self.rules.minus_before_power and self.accept("not"):
            # 1967: 'not' complements after exponentiation too (p.27 rule
            # 16), so not SL^3 is not (SL^3).
            return self.complement(self.factor(pred=pred))
        u = self.unary(pred=pred)
        if not self.accept("^"):
            return u
        power = Power(self.operand(u), self.exponent())
        self.power_end = self.k
        return power

    def exponent(self) -> Expr:
        tok = self.next()
        if tok.kind is TokenKind.OP and tok.text == "(":
            e = self.expression()
            self.expect(")")
            return e
        if tok.kind is TokenKind.NAME:
            return Name(_genie_name(self.rules, self.line, tok.text))
        if tok.kind is TokenKind.INT:
            return Num(cast("int", tok.value))
        if tok.kind is TokenKind.FLOAT:
            return Num(cast("float", tok.value), "float")
        raise self.error("a superscript of more than one token is ^(...)")

    def unary(self, *, pred: bool) -> Pred:
        if self.accept("-"):
            return Neg(self.operand(self.unary(pred=pred)))
        if self.accept("not"):
            return self.complement(self.unary(pred=pred))
        if self.at("+"):
            raise self.error(
                f"a unary + makes an octal number ({self.cite('8', '9')})"
            )
        return self.primary(pred=pred)

    def complement(self, e: Pred) -> Not:
        """Return ``not E``, refusing EOV, NEO and relations."""
        if isinstance(e, Flag):
            raise self.error(
                "EOV and NEO may not be inflected by not "
                f"({self.cite('26', '31')})"
            )
        if isinstance(e, (Rel, And, Or)):
            # 'not' applies to a Boolean operand (1964 p.23 rule 12);
            # predicates combine only with 'and' and 'or' (p.25).
            raise self.error(
                "not applies to a Boolean operand, not to a relation "
                f"({self.cite('23, p.25', '27, p.30')})"
            )
        return Not(self.operand(e))

    def is_function(self, name: str) -> bool:
        key = asm.ap2_name(name)
        return (
            key in self.functions
            or key in self.rules.library
            or key in self.rules.recognised
        )

    def primary(self, *, pred: bool) -> Pred:
        tok = self.next()
        match tok.kind:
            case TokenKind.INT:
                return Num(cast("int", tok.value))
            case TokenKind.FLOAT:
                return Num(cast("float", tok.value), "float")
            case TokenKind.OCTAL:
                return Num(cast("int", tok.value), "octal")
            case TokenKind.HASH_NAME:
                return Address(tok.text)
            case TokenKind.NAME:
                return self.named(tok.text, pred=pred)
            case _:
                pass
        if tok.kind is TokenKind.OP and tok.text == "(":
            inner = self.pred() if pred else self.expression()
            self.expect(")")
            if (
                self.rules.dialect is Dialect.GENIE_1967
                and isinstance(inner, Sub)
                and self.accept("_")
            ):
                # (A_J)_K: an element of an ARRAY's element (1967 p.26).
                return ArrayRef(inner, self.subscripts())
            return inner
        if tok.kind is TokenKind.OP and tok.text == "|" and tok.value == 1:
            inner = self.expression()
            if not (self.at("|") and self.peek().value == 0):
                raise self.unexpected()
            self.next()
            return Abs(inner)
        self.k -= 1
        raise self.unexpected()

    def named(self, name: str, *, pred: bool) -> Pred:
        if name in ("EOV", "NEO"):
            if not pred:
                # p.7 vocabulary; p.26 calls them predicates, not operands.
                raise self.error(
                    "EOV and NEO stand only as predicates "
                    f"({self.cite('26', '30-31')})"
                )
            return Flag(cast("FlagName", name))
        _genie_name(self.rules, self.line, name)
        if self.is_function(name):
            if self.accept("("):
                return Call(name, self.arguments())
            if self.starts_operand():
                arg = self.operand(self.primary(pred=False))
                return Call(name, (arg,))
            if self.rules.dialect is Dialect.GENIE_1967 and (
                self.at(",") or self.at(")")
            ):
                # A function passed as an argument (planner's call 46).
                return Name(name)
            raise self.error(
                f"function {name} needs arguments ({self.cite('12', '16')})"
            )
        if self.accept("_"):
            return Sub(name, self.subscripts())
        return Name(name)

    def arguments(self) -> tuple[Expr, ...]:
        """Read ``a, b, ...)`` after the ``(`` of a call."""
        args = [self.expression()]
        while self.accept(","):
            args.append(self.expression())
        self.expect(")")
        return tuple(args)

    def subscripts(self) -> tuple[Expr, ...]:
        """Read the subscripts after ``_``: ``_I``, ``_3`` or ``_(I,J)``."""
        if self.accept("("):
            indices = self.arguments()
        else:
            tok = self.next()
            if tok.kind is TokenKind.NAME:
                indices = (Name(_genie_name(self.rules, self.line, tok.text)),)
            elif tok.kind is TokenKind.INT:
                indices = (Num(cast("int", tok.value)),)
            else:
                raise self.error(
                    "a subscript of more than one token is _(...)"
                )
        if len(indices) > _MAX_SUBSCRIPTS:
            raise self.error(
                f"at most five subscripts ({self.cite('22', '26')})"
            )
        return indices

    # -- pieces of commands

    def target(self) -> Name | Sub:
        name = _genie_name(self.rules, self.line, self.name())
        if self.accept("_"):
            return Sub(name, self.subscripts())
        return Name(name)

    def at_equation(self) -> bool:
        """Say whether the tokens ahead start ``NAME =``."""
        return self.peek().kind is TokenKind.NAME and (
            self.peek(1).kind is TokenKind.OP and self.peek(1).text == "="
        )

    def stand_alone(self) -> GenieError:
        return self.error(
            f"a conditional command must stand alone ({self.cite('26', '31')})"
        )

    def equation(self) -> Equation:
        target = self.target()
        self.expect("=")
        value = self.expression()
        if self.at("if"):
            raise self.stand_alone()
        return Equation(target, value)

    def equations(self) -> tuple[Equation, ...]:
        eqs = [self.equation()]
        while self.accept(","):
            eqs.append(self.equation())
        self.end()
        if self.rules.dialect is Dialect.GENIE_1967:
            if len(eqs) > _MAX_EQUATIONS_1967:
                raise self.error(
                    "at most 15 equations in one command (1967 p.76)"
                )
        if not self.rules.several_elements:
            bases = [
                eq.target.base for eq in eqs if isinstance(eq.target, Sub)
            ]
            for base in bases:
                if bases.count(base) > 1:
                    raise self.error(
                        f"several elements of {base} in one command is 1967 "
                        "GENIE (1964 p.23)"
                    )
        return tuple(eqs)


def _split_names(line: int, text: str) -> tuple[str, ...]:
    names = tuple(n.strip() for n in text.split(","))
    for name in names:
        if not _NAME_RE.fullmatch(name):
            raise GenieError(line, f"{name!r} is not a name (1964 p.6)")
    return names


class _Reader:
    """Read statements into definition sets, one pass."""

    def __init__(self, stmts: Sequence[Statement], rules: Rules) -> None:
        self.stmts = stmts
        self.rules = rules
        self.k = 0
        # AP1 spellings of the functions of the set being read.
        self.functions: set[str] = set()
        # Operation codes made by LET (planner's call 16), as spelled.
        self.opcodes: set[str] = set()

    @property
    def is_1967(self) -> bool:
        return self.rules.dialect is Dialect.GENIE_1967

    def cite(self, p64: str, p67: str) -> str:
        return _cite(self.rules, p64, p67)

    def sets(self) -> list[DefinitionSet]:
        out: list[DefinitionSet] = []
        while self.k < len(self.stmts):
            st = self.stmts[self.k]
            self.k += 1
            if st.text == "LEAVE" and not st.label:
                if self.k < len(self.stmts):
                    extra = self.stmts[self.k]
                    raise GenieError(extra.line, "text after LEAVE")
                return out
            if st.text != "DEFINE" or st.label:
                raise GenieError(
                    st.line, "expected DEFINE to begin a definition set"
                )
            out.append(self.definition_set(st.line))
        last = self.stmts[-1].line if self.stmts else 0
        raise GenieError(last, f"no LEAVE at the end ({self.cite('5', '6')})")

    def definition_set(self, line: int) -> DefinitionSet:
        declarations: list[Declare] = []
        lets: list[Let] = []
        functions: list[FunctionDef] = []
        programs: list[Program] = []
        infers: list[Infer] = []
        self.functions = set()
        self.opcodes = set()
        while self.k < len(self.stmts):
            st = self.stmts[self.k]
            self.k += 1
            if st.label:
                raise GenieError(
                    st.line, f"label {st.label} outside a program"
                )
            if st.text == "DEFINE":
                return DefinitionSet(
                    tuple(declarations),
                    tuple(lets),
                    tuple(functions),
                    tuple(programs),
                    line,
                    tuple(infers),
                )
            if m := _HEADER.fullmatch(st.text):
                programs.append(self.program(st, m))
                continue
            stmt = self.statement(st, define=True)
            if isinstance(stmt, FunctionDef):
                functions.append(stmt)
            elif isinstance(stmt, Declare):
                declarations.append(stmt)
            elif isinstance(stmt, Let):
                lets.append(stmt)
            elif isinstance(stmt, Infer):
                infers.append(stmt)
        raise GenieError(line, "definition set has no closing DEFINE")

    def program(self, head: Statement, m: re.Match[str]) -> Program:
        line = head.line
        kind = m["kind"]
        if self.is_1967:
            if kind not in _PROGRAM_KINDS_1967:
                raise GenieError(
                    line, f".={kind}: expected .=SEQ, .=RSEQ or .=ORG"
                )
            if not m["params"].strip():
                raise GenieError(
                    line,
                    "a program needs at least one parameter, if only a "
                    "dummy (1967 p.6)",
                )
        else:
            if kind in ("RSEQ", "ORG"):
                raise refused_1967(line, f".={kind}")
            if kind != "SEQ":
                raise GenieError(line, f".={kind}: expected .=SEQ")
        name = _private(self.rules, line, m["name"])
        params = _parameters(self.rules, line, m["params"])
        set_opcodes = set(self.opcodes)
        body: list[Stmt] = []
        while self.k < len(self.stmts):
            st = self.stmts[self.k]
            self.k += 1
            if st.text == "END" and not st.label:
                if not st.margin:
                    raise GenieError(st.line, "END belongs at the margin")
                self.opcodes = set_opcodes
                return Program(
                    name,
                    params,
                    tuple(body),
                    line,
                    cast("ProgramKind", kind),
                )
            if st.text in ("DEFINE", "LEAVE") or _HEADER.fullmatch(st.text):
                break
            stmt = self.statement(st, define=False)
            body.append(cast("Stmt", stmt))
        raise GenieError(line, f"program {name} has no END")

    def statement(
        self, st: Statement, *, define: bool
    ) -> Stmt | FunctionDef | None:
        try:
            return self.dispatch(st, define=define)
        except GenieError as err:
            if err.line:
                raise
            raise GenieError(st.line, err.message) from None

    def tokens(
        self, text: str, line: int, *, complex_construct: str = "+/"
    ) -> _Tokens:
        return _Tokens(
            text,
            line,
            self.functions,
            self.rules,
            complex_construct=complex_construct,
        )

    def declaration_words(self) -> Mapping[str, str]:
        """Return each declaration word with the singular it stands for."""
        if not self.is_1967:
            return _DECLARATIONS
        words = [
            *self.rules.type_words,
            *self.rules.shape_words,
            *_MODE_WORDS,
        ]
        return {w: _SINGULAR_1967.get(w, w) for w in words}

    def dispatch(
        self, st: Statement, *, define: bool
    ) -> Stmt | FunctionDef | None:
        line, label, text = st.line, st.label, st.text
        if label:
            _private(self.rules, line, label)
        if not text:
            raise GenieError(line, f"label {label} has no statement")
        if self.is_1967:
            word, newline, verbatim = text.partition("\n")
            if newline and word in _TEXT_COMMANDS_1967:
                return self.text_command(st, word, verbatim, define=define)
        first, _, rest = text.partition(" ")
        first, _, more = first.partition("\t")
        rest = f"{more} {rest}".strip()
        assigns = rest.startswith("=")
        if self.is_1967:
            if first in ("INFER", "COMPLEX") and not assigns:
                return self.infer(st, rest, first)
        else:
            self.refuse_1967(st, first, assigns=assigns)
        if first == "REM":
            return None if define else Rem(rest, line=line, label=label)
        if first in self.declaration_words() and not assigns:
            return self.declare(st, rest)
        if first == "LET":
            return self.let(st, rest)
        if define:
            if m := _FUNCTION.fullmatch(text):
                return self.function_def(st, m)
            raise GenieError(
                line,
                "before SEQ come only declarations, LET, REM and one-line "
                f"functions ({self.cite('5', '5-6')})",
            )
        return self.command(st, first, rest)

    @staticmethod
    def refuse_1967(st: Statement, first: str, *, assigns: bool) -> None:
        """Refuse a 1967 command or declaration in 1964 GENIE."""
        if _GO_TO.match(st.text):
            raise refused_1967(st.line, "GO TO")
        if assigns:
            return
        if first in _COMMANDS_1967:
            raise refused_1967(st.line, first)
        if first in _DECLARATIONS_1967:
            raise refused_1967(st.line, _DECLARATIONS_1967[first])

    def text_command(
        self, st: Statement, word: str, text: str, *, define: bool
    ) -> Stmt | None:
        """Read a 1967 FORMAT, TITLE or REM whose text is the next line."""
        line, label = st.line, st.label
        if word == "REM":
            return None if define else Rem(text, line=line, label=label)
        if define:
            raise GenieError(
                line, f"{word} belongs in a program (1967 p.41-42)"
            )
        if word == "TITLE":
            return Title(text, line=line, label=label)
        return Format(text, line=line, label=label)

    def keyword_command(
        self, st: Statement, first: str, rest: str
    ) -> Stmt | None:
        """Read a command that begins with its keyword, or return None."""
        line, label = st.line, st.label
        assigns = rest.startswith("=")
        if first == "BCD":
            return Bcd(rest, line=line, label=label)
        if first == "FOR":
            return self.for_(st, rest)
        if st.text == "REPEAT":
            return Repeat(line=line, label=label)
        if first == "EXECUTE":
            return self.execute(st, rest)
        verbs = _IO_VERBS_1967 if self.is_1967 else _IO_VERBS
        if first in verbs and not assigns:
            return self.io(st, first, rest)
        if first == "NUMBERS":
            return self.numbers(st, rest)
        if self.is_1967 and not assigns:
            return self.command_1967(st, first, rest)
        return None

    def command(self, st: Statement, first: str, rest: str) -> Stmt:
        line, label, text = st.line, st.label, st.text
        if stmt := self.keyword_command(st, first, rest):
            return stmt
        if _is_ap2(text, self.opcodes):
            return Ap2(text, line=line, label=label)
        toks = self.tokens(text, line)
        if toks.peek().text == "CC" and toks.peek(1).text == "=":
            toks.k = 2
            return self.jump(toks, label)
        target = toks.target()
        toks.expect("=")
        value = toks.expression()
        if not toks.at("if"):
            toks.k = 0
            return Assign(toks.equations(), line=line, label=label)
        toks.next()
        cases: list[tuple[Expr, Pred | None]] = [(value, toks.pred())]
        while toks.accept(","):
            if self.is_1967 and toks.at_equation():
                raise toks.stand_alone()
            value = toks.expression()
            if toks.at("="):
                raise toks.stand_alone()
            cases.append((value, toks.pred() if toks.accept("if") else None))
            self.default_last(toks, cases)
        toks.end()
        return CondAssign(target, tuple(cases), line=line, label=label)

    def command_1967(
        self, st: Statement, first: str, rest: str
    ) -> Stmt | None:
        """Read a command that only 1967 GENIE has, or return None."""
        line, label, text = st.line, st.label, st.text
        if _GO_TO_1967.match(text):
            toks = self.tokens(_GO_TO_1967.sub("", text, count=1), line)
            return self.jump(toks, label, go_to=True)
        match first:
            case "TITLE":
                return Title(rest, line=line, label=label)
            case "FORMAT":
                return Format(rest, line=line, label=label)
            case "PAGE":
                return self.page(st, rest)
            case "SET":
                return self.set_lights(st, rest)
            case "ERASE":
                names = self.names(self.tokens(rest, line), "ERASE", "35")
                return Erase(names, line=line, label=label)
            case _:
                return None

    @staticmethod
    def default_last(
        toks: _Tokens, cases: Sequence[tuple[object, object]]
    ) -> None:
        if cases[-1][1] is None and toks.at(","):
            raise toks.error(
                "only the last case may stand without a predicate "
                f"({toks.cite('25', '30')})"
            )

    def jump(self, toks: _Tokens, label: str, *, go_to: bool = False) -> Jump:
        """Read the cases of ``CC = #A if P, ...`` or ``GO TO A if P, ...``."""
        cases: list[tuple[str, Pred | None]] = []
        kind = TokenKind.NAME if go_to else TokenKind.HASH_NAME
        while True:
            tok = toks.next()
            if tok.kind is not kind:
                raise toks.error(
                    "GO TO takes a label (1967 p.32)"
                    if go_to
                    else f"CC = takes #label ({toks.cite('27', '32')})"
                )
            pred = toks.pred() if toks.accept("if") else None
            cases.append((tok.text, pred))
            self.default_last(toks, cases)
            if not toks.accept(","):
                break
        toks.end()
        return Jump(tuple(cases), line=toks.line, label=label)

    def declare(self, st: Statement, rest: str) -> Declare:
        known = self.declaration_words()
        words = [known[st.text.split()[0]]]
        while True:
            word, _, more = rest.partition(" ")
            if self.is_1967 and word == "COMPLEX":
                raise not_yet(st.line, "COMPLEX", milestone=3)
            if not self.is_1967 and word in _DECLARATIONS_1967:
                raise refused_1967(st.line, _DECLARATIONS_1967[word])
            if word not in known:
                break
            words.append(known[word])
            rest = more.strip()
        if self.is_1967:
            self.one_word_a_group(st.line, words)
        names = _split_names(st.line, rest)
        for name in names:
            _private(self.rules, st.line, name)
        if "FUNCTION" in words:
            self.functions.update(asm.ap2_name(n) for n in names)
        return Declare(tuple(words), names, line=st.line, label=st.label)

    def one_word_a_group(self, line: int, words: Sequence[str]) -> None:
        """Refuse two types, two shapes or two modes in one statement."""
        groups = (self.rules.type_words, self.rules.shape_words, _MODE_WORDS)
        for group in groups:
            if sum(w in group for w in words) > 1:
                raise GenieError(
                    line,
                    "not more than one declaration in each group (type, "
                    "shape, mode) may appear in a declaration statement "
                    "(1967 p.14)",
                )

    def infer(self, st: Statement, rest: str, first: str) -> Infer:
        """``INFER`` a type, a shape, or both in either order (1967 p.14).

        A COMPLEX declaration (FIRST) is milestone 3.
        """
        if first == "COMPLEX":
            raise not_yet(st.line, "COMPLEX", milestone=3)
        type_ = shape = None
        words = rest.split()
        for word in words:
            if word == "COMPLEX":
                raise not_yet(st.line, "COMPLEX", milestone=3)
            if word in self.rules.type_words and type_ is None:
                type_ = self.rules.type_words[word]
            elif word in self.rules.shape_words and shape is None:
                shape = self.rules.shape_words[word]
            else:
                raise GenieError(
                    st.line,
                    "INFER takes a type, a shape, or both (1967 p.14)",
                )
        if not words:
            raise GenieError(
                st.line, "INFER takes a type, a shape, or both (1967 p.14)"
            )
        return Infer(type_, shape, line=st.line, label=st.label)

    def let(self, st: Statement, rest: str) -> Let:
        toks = self.tokens(rest, st.line, complex_construct="complex LET")
        items: list[LetItem] = []
        while True:
            tok = toks.next()
            if tok.kind not in (TokenKind.NAME, TokenKind.HASH_NAME):
                raise toks.error(
                    f"LET needs NAME=value ({self.cite('15', '18')})"
                )
            address = tok.kind is TokenKind.HASH_NAME
            name = _private(self.rules, st.line, tok.text)
            toks.expect("=")
            given = toks.peek()
            value = self.let_value(toks)
            # Five octal digits are an operation code for AP2 lines; fewer
            # are a fixed codeword address (planner's call 16).
            opcode = (
                address
                and given.kind is TokenKind.OCTAL
                and len(given.text) == len("+nnnnn")
            )
            if opcode:
                self.opcodes.add(name)
            items.append(LetItem(name, value, address, opcode))
            if not toks.accept(","):
                break
        toks.end()
        return Let(tuple(items), line=st.line, label=st.label)

    @staticmethod
    def let_value(toks: _Tokens) -> Num | Name:
        if toks.peek().kind is TokenKind.NAME:
            return Name(toks.next().text)
        return _signed_number(toks)

    def function_def(self, st: Statement, m: re.Match[str]) -> FunctionDef:
        name = _private(self.rules, st.line, m["name"])
        params = _parameters(self.rules, st.line, m["params"])
        self.functions.add(asm.ap2_name(name))
        toks = self.tokens(m["rest"], st.line)
        value = toks.expression()
        equations: tuple[Equation, ...] = ()
        if toks.accept(","):
            equations = toks.equations()
        toks.end()
        return FunctionDef(name, params, value, equations, st.line)

    def for_(self, st: Statement, rest: str) -> For:
        toks = self.tokens(rest, st.line)
        param = _genie_name(self.rules, st.line, toks.name())
        toks.expect("=")
        first = toks.expression()
        toks.expect(",")
        step = toks.expression()
        toks.expect(",")
        last = toks.expression()
        toks.end()
        return For(param, first, step, last, line=st.line, label=st.label)

    def execute(self, st: Statement, rest: str) -> Execute:
        toks = self.tokens(rest, st.line)
        cases: list[tuple[Call, Pred | None]] = []
        call = self.explicit_call(toks)
        if not toks.at("if"):
            equations: tuple[Equation, ...] = ()
            if toks.accept(","):
                equations = toks.equations()
            toks.end()
            return Execute(
                ((call, None),), equations, line=st.line, label=st.label
            )
        toks.next()
        cases.append((call, toks.pred()))
        while toks.accept(","):
            call = self.explicit_call(toks)
            cases.append((call, toks.pred() if toks.accept("if") else None))
            self.default_last(toks, cases)
        toks.end()
        return Execute(tuple(cases), (), line=st.line, label=st.label)

    def explicit_call(self, toks: _Tokens) -> Call:
        name = toks.name()
        if name in _ROUTINES_1967 and not self.is_1967:
            raise refused_1967(toks.line, name)
        _genie_name(self.rules, toks.line, name)
        if not toks.accept("("):
            raise toks.error(
                f"EXECUTE takes NAME(arguments) ({self.cite('30', '37')})"
            )
        return Call(name, toks.arguments())

    def names(self, toks: _Tokens, verb: str, page: str) -> tuple[str, ...]:
        """Read the list of names after VERB (1967 p.PAGE for 1967)."""
        names = [_genie_name(self.rules, toks.line, toks.name())]
        while toks.accept(","):
            names.append(_genie_name(self.rules, toks.line, toks.name()))
        if toks.at("_") or toks.at("("):
            raise toks.error(
                f"{verb} lists names only, not elements or expressions "
                f"({self.cite('31', page)})"
            )
        toks.end()
        return tuple(names)

    def io(self, st: Statement, verb: str, rest: str) -> Io:
        names = self.names(self.tokens(rest, st.line), verb, "38")
        return Io(
            cast("IoVerb", verb),
            names,
            line=st.line,
            label=st.label,
        )

    def page(self, st: Statement, rest: str) -> Page:
        """``PAGE k, ...`` or ``PAGE`` (1967 p.42; planner's call 36)."""
        toks = self.tokens(rest, st.line)
        numbers: list[int] = []
        while toks.peek().kind is not TokenKind.END:
            tok = toks.next()
            if tok.kind is not TokenKind.INT or tok.value not in _PAGE_NUMBERS:
                raise toks.error("PAGE takes numbers 1 to 7 (1967 p.42)")
            numbers.append(cast("int", tok.value))
            if not toks.accept(","):
                break
        toks.end()
        return Page(tuple(numbers), line=st.line, label=st.label)

    def set_lights(self, st: Statement, rest: str) -> SetLights:
        """``SET not SL^5, SL^9``: a number 1-15 each (1967 p.44)."""
        toks = self.tokens(rest, st.line)
        items: list[tuple[int, bool]] = []
        while True:
            on = not toks.accept("not")
            tok = toks.next()
            if tok.text != "SL" or not toks.accept("^"):
                raise toks.error("SET takes SL^k or not SL^k (1967 p.44)")
            k = toks.next()
            if k.kind is not TokenKind.INT or k.value not in _LIGHTS:
                raise toks.error("SET's k is a number 1 to 15 (1967 p.44)")
            items.append((cast("int", k.value), on))
            if not toks.accept(","):
                break
        toks.end()
        return SetLights(tuple(items), line=st.line, label=st.label)

    def numbers(self, st: Statement, rest: str) -> Numbers:
        toks = self.tokens(rest, st.line)
        values = [_signed_number(toks)]
        while toks.accept(","):
            values.append(_signed_number(toks))
        toks.end()
        return Numbers(tuple(values), line=st.line, label=st.label)


def _signed_number(toks: _Tokens) -> Num:
    """Read a number with an optional minus sign folded into it."""
    minus = toks.accept("-")
    tok = toks.next()
    kinds: dict[TokenKind, NumKind] = {
        TokenKind.INT: "int",
        TokenKind.FLOAT: "float",
        TokenKind.OCTAL: "octal",
    }
    if tok.kind not in kinds or (minus and tok.kind is TokenKind.OCTAL):
        toks.k -= 1
        raise toks.unexpected()
    value = cast("int | float", tok.value)
    return Num(-value if minus else value, kinds[tok.kind])


def _is_ap2(text: str, opcodes: Collection[str]) -> bool:
    """Say whether a statement is an AP2 line (planner's call 5).

    It is AP2 when it has no ``=`` outside parentheses and its first token
    is an operation code; or its first token is a SETU register form and
    its second an operation code.
    """
    depth = 0
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "=" and depth == 0:
            return False
    toks = text.split()
    if asm.is_operation(toks[0], opcodes):
        return True
    return (
        asm.is_setu(toks[0])
        and len(toks) > 1
        and asm.is_operation(toks[1], opcodes)
    )


def parse(text: str, dialect: Dialect) -> list[DefinitionSet]:
    """Parse GENIE source of DIALECT into its definition sets.

    Raises
    ------
    GenieError
        For anything that is not GENIE of the dialect, with the source
        line.  A construct of the other dialect is refused naming it
        (``"<construct> is 1967 GENIE"``); a 1967 construct this milestone
        does not implement is ``"not implemented yet: <construct>
        (milestone 3)"``.
    """
    rules = rules_for(dialect)
    return _Reader(statements(text, dialect=dialect), rules).sets()

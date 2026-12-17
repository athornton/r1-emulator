"""Parse 1964 GENIE source into definition sets.

Recursive descent over the statements of `source.statements` and the
tokens of `lexer.tokenize`.  Precedence follows 1964 p.19 and p.25,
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
"""

from __future__ import annotations

import re
from collections.abc import Collection, Sequence
from typing import cast

from .. import asm
from .dialect import NOT_YET_1967, Dialect, GenieError, refused_1967
from .lexer import Token, TokenKind, tokenize
from .library import (
    FAST_PARAMETERS_1964,
    LIBRARY_1964,
    PRIVATE_REFUSED,
    VOCABULARY_1964,
)
from .nodes import (
    Abs,
    Address,
    And,
    Ap2,
    ArithOp,
    Assign,
    Bcd,
    BinOp,
    Call,
    CondAssign,
    Declare,
    DefinitionSet,
    Equation,
    Execute,
    Expr,
    Flag,
    FlagName,
    For,
    FunctionDef,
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
    Power,
    Pred,
    Program,
    Rel,
    RelOp,
    Rem,
    Repeat,
    Stmt,
    Sub,
)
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
_RELATIONS = frozenset({"=", "/=", "<", "!<", "<=", "!<="})
_MAX_SUBSCRIPTS = 5  # 1964 p.22 rule 9

_RELATION_REFUSED = (
    "relations stand only in predicates in 1964 GENIE (1964 p.25)"
)


def _vocabulary_error(line: int, name: str) -> GenieError:
    return GenieError(
        line,
        f"{name} is in the GENIE vocabulary and may not be a private name "
        "(1964 p.7)",
    )


def _private(line: int, name: str) -> str:
    """Check a name the coder invents: a label, program, parameter, etc."""
    if asm.ap2_name(name) in VOCABULARY_1964:
        raise _vocabulary_error(line, name)
    return name


def _parameters(line: int, text: str) -> tuple[str, ...]:
    """Split and check a parameter list.

    A single parameter may be a fast register (1964 p.77); every other
    parameter is a private name (p.7).
    """
    params = _split_names(line, text)
    if len(params) == 1 and asm.ap2_name(params[0]) in FAST_PARAMETERS_1964:
        return params
    for p in params:
        _private(line, p)
    return params


def _genie_name(line: int, name: str) -> str:
    """Check a name used in a GENIE command (planner's call 15)."""
    if name in PRIVATE_REFUSED:
        raise _vocabulary_error(line, name)
    return name


def _not_pred(line: int, e: Pred) -> Expr:
    """Return E if it may be an operand; refuse a predicate."""
    if isinstance(e, Rel):
        raise GenieError(line, _RELATION_REFUSED)
    if isinstance(e, (And, Or)):
        raise GenieError(line, "and, or join predicates only (1964 p.25)")
    if isinstance(e, Flag):
        raise GenieError(
            line, "EOV and NEO stand only as predicates (1964 p.26)"
        )
    return e


class _Tokens:
    """A cursor over one statement's tokens, with the expression grammar."""

    def __init__(
        self, text: str, line: int, functions: Collection[str]
    ) -> None:
        self.tokens = tokenize(text)
        self.line = line
        self.functions = functions
        self.k = 0
        if any(t.text == "+/" for t in self.tokens):
            raise refused_1967(line, "+/")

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

    # -- predicates (1964 p.25)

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
        tok = self.peek()
        if tok.kind is not TokenKind.OP or tok.text not in _RELATIONS:
            return left
        self.next()
        op = cast("RelOp", tok.text)
        rel = Rel(
            op,
            _not_pred(self.line, left),
            _not_pred(self.line, self.sum(pred=True)),
        )
        nxt = self.peek()
        if nxt.kind is TokenKind.OP and nxt.text in _RELATIONS:
            raise self.error(
                "F1 r F2 r' F3 is not permitted; write F1 r F2 and F2 r' F3 "
                "(1964 p.25)"
            )
        return rel

    # -- expressions (1964 p.19-23)

    def no_relation(self) -> None:
        tok = self.peek()
        if tok.kind is TokenKind.OP and tok.text in _RELATIONS - {"="}:
            raise self.error(_RELATION_REFUSED)
        if tok.kind is TokenKind.WORD and tok.text in ("and", "or"):
            raise self.error("and, or join predicates only (1964 p.25)")

    def expression(self) -> Expr:
        e = _not_pred(self.line, self.sum(pred=False))
        self.no_relation()
        return e

    def sum(self, *, pred: bool) -> Pred:
        e = self.term(pred=pred)
        while self.at("+") or self.at("-"):
            op = cast("ArithOp", self.next().text)
            left = _not_pred(self.line, e)
            e = BinOp(op, left, _not_pred(self.line, self.term(pred=pred)))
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
            left = _not_pred(self.line, e)
            e = BinOp(op, left, _not_pred(self.line, self.factor(pred=pred)))

    def factor(self, *, pred: bool) -> Pred:
        u = self.unary(pred=pred)
        if not self.accept("^"):
            return u
        return Power(_not_pred(self.line, u), self.exponent())

    def exponent(self) -> Expr:
        tok = self.next()
        if tok.kind is TokenKind.OP and tok.text == "(":
            e = self.expression()
            self.expect(")")
            return e
        if tok.kind is TokenKind.NAME:
            return Name(_genie_name(self.line, tok.text))
        if tok.kind is TokenKind.INT:
            return Num(cast("int", tok.value))
        if tok.kind is TokenKind.FLOAT:
            return Num(cast("float", tok.value), "float")
        raise self.error("a superscript of more than one token is ^(...)")

    def unary(self, *, pred: bool) -> Pred:
        if self.accept("-"):
            return Neg(_not_pred(self.line, self.unary(pred=pred)))
        if self.accept("not"):
            e = self.unary(pred=pred)
            if isinstance(e, Flag):
                raise self.error(
                    "EOV and NEO may not be inflected by not (1964 p.26)"
                )
            if isinstance(e, (Rel, And, Or)):
                # 'not' applies to a Boolean operand (1964 p.23 rule 12);
                # predicates combine only with 'and' and 'or' (p.25).
                raise self.error(
                    "not applies to a Boolean operand, not to a relation "
                    "(1964 p.23, p.25)"
                )
            return Not(_not_pred(self.line, e))
        if self.at("+"):
            raise self.error("a unary + makes an octal number (1964 p.8)")
        return self.primary(pred=pred)

    def is_function(self, name: str) -> bool:
        key = asm.ap2_name(name)
        return key in self.functions or key in LIBRARY_1964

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
                    "EOV and NEO stand only as predicates (1964 p.26)"
                )
            return Flag(cast("FlagName", name))
        _genie_name(self.line, name)
        if self.is_function(name):
            if self.accept("("):
                return Call(name, self.arguments())
            if self.starts_operand():
                arg = _not_pred(self.line, self.primary(pred=False))
                return Call(name, (arg,))
            raise self.error(f"function {name} needs arguments (1964 p.12)")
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
                indices = (Name(_genie_name(self.line, tok.text)),)
            elif tok.kind is TokenKind.INT:
                indices = (Num(cast("int", tok.value)),)
            else:
                raise self.error(
                    "a subscript of more than one token is _(...)"
                )
        if len(indices) > _MAX_SUBSCRIPTS:
            raise self.error("at most five subscripts (1964 p.22)")
        return indices

    # -- pieces of commands

    def target(self) -> Name | Sub:
        name = _genie_name(self.line, self.name())
        if self.accept("_"):
            return Sub(name, self.subscripts())
        return Name(name)

    def equation(self) -> Equation:
        target = self.target()
        self.expect("=")
        value = self.expression()
        if self.at("if"):
            raise self.error(
                "a conditional command must stand alone (1964 p.26)"
            )
        return Equation(target, value)

    def equations(self) -> tuple[Equation, ...]:
        eqs = [self.equation()]
        while self.accept(","):
            eqs.append(self.equation())
        self.end()
        bases = [eq.target.base for eq in eqs if isinstance(eq.target, Sub)]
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

    def __init__(self, stmts: Sequence[Statement]) -> None:
        self.stmts = stmts
        self.k = 0
        # AP1 spellings of the functions of the set being read.
        self.functions: set[str] = set()
        # Operation codes made by LET (planner's call 16), as spelled.
        self.opcodes: set[str] = set()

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
        raise GenieError(last, "no LEAVE at the end (1964 p.5)")

    def definition_set(self, line: int) -> DefinitionSet:
        declarations: list[Declare] = []
        lets: list[Let] = []
        functions: list[FunctionDef] = []
        programs: list[Program] = []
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
        raise GenieError(line, "definition set has no closing DEFINE")

    def program(self, head: Statement, m: re.Match[str]) -> Program:
        line = head.line
        if m["kind"] in ("RSEQ", "ORG"):
            raise refused_1967(line, f".={m['kind']}")
        if m["kind"] != "SEQ":
            raise GenieError(line, f".={m['kind']}: expected .=SEQ")
        name = _private(line, m["name"])
        params = _parameters(line, m["params"])
        set_opcodes = set(self.opcodes)
        body: list[Stmt] = []
        while self.k < len(self.stmts):
            st = self.stmts[self.k]
            self.k += 1
            if st.text == "END" and not st.label:
                if not st.margin:
                    raise GenieError(st.line, "END belongs at the margin")
                self.opcodes = set_opcodes
                return Program(name, params, tuple(body), line)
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

    def tokens(self, text: str, line: int) -> _Tokens:
        return _Tokens(text, line, self.functions)

    def dispatch(
        self, st: Statement, *, define: bool
    ) -> Stmt | FunctionDef | None:
        line, label, text = st.line, st.label, st.text
        if label:
            _private(line, label)
        if not text:
            raise GenieError(line, f"label {label} has no statement")
        first, _, rest = text.partition(" ")
        first, _, more = first.partition("\t")
        rest = f"{more} {rest}".strip()
        assigns = rest.startswith("=")
        if _GO_TO.match(text):
            raise refused_1967(line, "GO TO")
        if first in _COMMANDS_1967 and not assigns:
            raise refused_1967(line, first)
        if first in _DECLARATIONS_1967 and not assigns:
            raise refused_1967(line, _DECLARATIONS_1967[first])
        if first == "REM":
            return None if define else Rem(rest, line=line, label=label)
        if first in _DECLARATIONS and not assigns:
            return self.declare(st, rest)
        if first == "LET":
            return self.let(st, rest)
        if define:
            if m := _FUNCTION.fullmatch(text):
                return self.function_def(st, m)
            raise GenieError(
                line,
                "before SEQ come only declarations, LET, REM and one-line "
                "functions (1964 p.5)",
            )
        return self.command(st, first, rest)

    def command(self, st: Statement, first: str, rest: str) -> Stmt:
        line, label, text = st.line, st.label, st.text
        assigns = rest.startswith("=")
        if first == "BCD":
            return Bcd(rest, line=line, label=label)
        if first == "FOR":
            return self.for_(st, rest)
        if text == "REPEAT":
            return Repeat(line=line, label=label)
        if first == "EXECUTE":
            return self.execute(st, rest)
        if first in _IO_VERBS and not assigns:
            return self.io(st, first, rest)
        if first == "NUMBERS":
            return self.numbers(st, rest)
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
            value = toks.expression()
            if toks.at("="):
                raise toks.error(
                    "a conditional command must stand alone (1964 p.26)"
                )
            cases.append((value, toks.pred() if toks.accept("if") else None))
            self.default_last(toks, cases)
        toks.end()
        return CondAssign(target, tuple(cases), line=line, label=label)

    @staticmethod
    def default_last(
        toks: _Tokens, cases: Sequence[tuple[object, object]]
    ) -> None:
        if cases[-1][1] is None and toks.at(","):
            raise toks.error(
                "only the last case may stand without a predicate (1964 p.25)"
            )

    def jump(self, toks: _Tokens, label: str) -> Jump:
        cases: list[tuple[str, Pred | None]] = []
        while True:
            tok = toks.next()
            if tok.kind is not TokenKind.HASH_NAME:
                raise toks.error("CC = takes #label (1964 p.27)")
            pred = toks.pred() if toks.accept("if") else None
            cases.append((tok.text, pred))
            self.default_last(toks, cases)
            if not toks.accept(","):
                break
        toks.end()
        return Jump(tuple(cases), line=toks.line, label=label)

    def declare(self, st: Statement, rest: str) -> Declare:
        words = [_DECLARATIONS[st.text.split()[0]]]
        while True:
            word, _, more = rest.partition(" ")
            if word in _DECLARATIONS_1967:
                raise refused_1967(st.line, _DECLARATIONS_1967[word])
            if word not in _DECLARATIONS:
                break
            words.append(_DECLARATIONS[word])
            rest = more.strip()
        names = _split_names(st.line, rest)
        for name in names:
            _private(st.line, name)
        if "FUNCTION" in words:
            self.functions.update(asm.ap2_name(n) for n in names)
        return Declare(tuple(words), names, line=st.line, label=st.label)

    def let(self, st: Statement, rest: str) -> Let:
        toks = self.tokens(rest, st.line)
        items: list[LetItem] = []
        while True:
            tok = toks.next()
            if tok.kind not in (TokenKind.NAME, TokenKind.HASH_NAME):
                raise toks.error("LET needs NAME=value (1964 p.15)")
            address = tok.kind is TokenKind.HASH_NAME
            name = _private(st.line, tok.text)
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
        name = _private(st.line, m["name"])
        params = _parameters(st.line, m["params"])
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
        param = _genie_name(st.line, toks.name())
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

    @staticmethod
    def explicit_call(toks: _Tokens) -> Call:
        name = toks.name()
        if name in _ROUTINES_1967:
            raise refused_1967(toks.line, name)
        _genie_name(toks.line, name)
        if not toks.accept("("):
            raise toks.error("EXECUTE takes NAME(arguments) (1964 p.30)")
        return Call(name, toks.arguments())

    def io(self, st: Statement, verb: str, rest: str) -> Io:
        toks = self.tokens(rest, st.line)
        names = [_genie_name(st.line, toks.name())]
        while toks.accept(","):
            names.append(_genie_name(st.line, toks.name()))
        if toks.at("_") or toks.at("("):
            raise toks.error(
                f"{verb} lists names only, not elements or expressions "
                "(1964 p.31)"
            )
        toks.end()
        return Io(
            cast("IoVerb", verb),
            tuple(names),
            line=st.line,
            label=st.label,
        )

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
    """Parse GENIE source into its definition sets.

    Raises
    ------
    GenieError
        For anything that is not 1964 GENIE, with the source line.  A
        1967 construct is refused with ``"<construct> is 1967 GENIE"``.
        1967 GENIE itself is not implemented yet.
    """
    if dialect is Dialect.GENIE_1967:
        raise GenieError(0, NOT_YET_1967)
    return _Reader(statements(text)).sets()

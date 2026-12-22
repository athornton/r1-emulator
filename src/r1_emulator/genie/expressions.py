"""Parse GENIE expressions and equations, 1964 or 1967.

`ExpressionParser` is a cursor over one statement's tokens, from
`lexer.tokenize`, with the expression grammar of the dialect's
`rules.Rules`; `parser._Reader` reads the statements around it.
Precedence follows 1964 p.19 and p.25, tightest first: unary
inflections, subscription, exponentiation, ``*`` and ``/``, ``+`` and
binary ``-``, relations, ``and``, ``or``.  Unary minus binds before
``^``, so ``-A^B`` is ``(-A)^B`` (p.22).  Adjacent operands multiply
(p.21 rule 5).  A name followed by ``(`` is a call only if it is a
function: declared FUNCTION in the set, defined by a one-line function,
or in the 1964 library (p.14).  Otherwise it is implied multiplication.

Choices where the manual is silent:

- A library or declared function followed by a single operand without
  parentheses is a call on that operand, as ``SIN X2`` on p.12.

In 1967 GENIE, a FUNCTION name that is a whole argument of a call, not
followed by arguments, is the function itself, parsed as a `Name`
(planner's call 46); analysis knows it is a function from its
declaration.  Anywhere else a function name needs arguments.  A function
name followed by arguments is a `Call`, as in 1964.

1967's ``x+/y`` and ``x-/y`` (1967 p.23 rule 2) are a `Complex`, read at
the level of ``+``: each operand is a primary or in parentheses, and
``x+/y`` is a whole formula (planner's call 105; `cartesian`).
"""

from __future__ import annotations

from collections.abc import Collection
from typing import cast

from .. import asm
from .dialect import Dialect, GenieError, refused_1967
from .lexer import Token, TokenKind, tokenize
from .library import PRIVATE_REFUSED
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
    FlagName,
    Name,
    Neg,
    Not,
    Num,
    Or,
    Power,
    Pred,
    Rel,
    RelOp,
    Sub,
)
from .rules import Rules

__all__ = ["ExpressionParser"]

_RELATIONS = frozenset({"=", "/=", "<", "!<", "<=", "!<="})
_MAX_SUBSCRIPTS = 5  # 1964 p.22 rule 9; 1967 p.26 rule 12
_MAX_EQUATIONS_1967 = 15  # 1967 p.76, on INVERT line 24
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


class ExpressionParser:
    """A cursor over one statement's tokens, with the expression grammar."""

    def __init__(
        self,
        text: str,
        line: int,
        functions: Collection[str],
        rules: Rules,
    ) -> None:
        self.tokens = tokenize(text)
        self.line = line
        self.functions = functions
        self.rules = rules
        self.k = 0
        self.power_end = -1  # the cursor after the last A^B read
        self.primary_span = (-1, -1)
        """The cursor before and after the last primary read: a primary
        or a parenthesised expression, which may be an operand of ``+/``
        (1967 p.23; planner's call 105)."""
        if rules.dialect is Dialect.GENIE_1964 and any(
            t.text == "+/" for t in self.tokens
        ):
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
        start = self.k
        e = self.term(pred=pred)
        if op := self.complex_op():
            return self.cartesian(e, start, op)
        while (self.at("+") or self.at("-")) and not self.complex_op():
            op = cast("ArithOp", self.next().text)
            left = self.operand(e)
            e = BinOp(op, left, self.operand(self.term(pred=pred)))
        if self.complex_op():
            raise self.larger_formula()
        return e

    # -- complex values (1967 p.23 rule 2; planner's call 105)

    def complex_op(self) -> str:
        """Return ``+/`` or ``-/`` if one is next, else ``""``.

        In 1967 a ``-`` directly followed by ``/`` is ``-/`` (call 105).
        """
        if self.rules.dialect is not Dialect.GENIE_1967:
            return ""
        tok, after = self.peek(), self.peek(1)
        if tok.kind is TokenKind.OP and tok.text == "+/":
            return "+/"
        if (
            tok.kind is TokenKind.OP
            and tok.text == "-"
            and after.kind is TokenKind.OP
            and after.text == "/"
            and after.pos == tok.pos + 1
        ):
            return "-/"
        return ""

    def take_complex_op(self, op: str) -> None:
        """Step over OP, ``+/`` (one token) or ``-/`` (two)."""
        self.k += 1 if op == "+/" else 2

    def larger_formula(self) -> GenieError:
        return self.error(
            "x+/y in a larger formula must be in parentheses (1967 p.23)"
        )

    def cartesian(self, re: Pred, start: int, op: str) -> Complex:
        """Read ``x+/y`` or ``x-/y`` after X, read from START.

        "If the operands joined by +/ are expressions, they must be
        enclosed in parentheses.  If the operand x+/y is combined
        arithmetically with other terms, it must be enclosed in
        parentheses" (1967 p.23).  So each operand is a primary, a
        parenthesised expression, or a signed number, as LET's
        ``-3.2+/5.19`` (p.18), and nothing may follow ``x+/y`` in the
        same formula.  ``x-/y`` is ``x+/(-y)`` (p.23).
        """
        if not self.cartesian_operand(re, start):
            raise self.larger_formula()
        self.take_complex_op(op)
        signed = self.accept("-")
        if signed and self.peek().kind not in (TokenKind.INT, TokenKind.FLOAT):
            raise self.larger_formula()
        im: Expr = self.operand(self.primary(pred=False))
        if signed:
            im = Neg(im)
        if self.continues():
            raise self.larger_formula()
        re = self.operand(re)
        if op == "-/":
            return Complex(re, Neg(im), minus=True)
        return Complex(re, im)

    def cartesian_operand(self, e: Pred, start: int) -> bool:
        """Say whether E, read from START, may be the x of ``x+/y``: a
        primary, or a minus and a number.
        """
        if self.primary_span == (start, self.k):
            return True
        return (
            isinstance(e, Neg)
            and isinstance(e.e, Num)
            and self.primary_span == (start + 1, self.k)
        )

    def continues(self) -> bool:
        """Say whether a formula goes on after ``x+/y``."""
        return (
            any(self.at(op) for op in ("+", "-", "*", "/", "^", "_"))
            or bool(self.complex_op())
            or self.starts_operand()
        )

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
        if not self.rules.not_before_relation and self.accept("not"):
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
            or key in self.rules.special
        )

    def primary(self, *, pred: bool) -> Pred:
        start = self.k
        e = self.read_primary(pred=pred)
        self.primary_span = (start, self.k)
        return e

    def read_primary(self, *, pred: bool) -> Pred:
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
            cite = self.cite("12", "16")
            message = f"function {name} needs arguments ({cite})"
            if self.rules.dialect is Dialect.GENIE_1967:
                # A function passed is read by `argument`; elsewhere a
                # name alone is no operand (1967 p.16; planner's call 46).
                message += (
                    ": a FUNCTION name stands alone only in an argument "
                    "list (planner's call 46)"
                )
            raise self.error(message)
        if self.accept("_"):
            return Sub(name, self.subscripts())
        return Name(name)

    def arguments(self) -> tuple[Expr, ...]:
        """Read ``a, b, ...)`` after the ``(`` of a call."""
        args = [self.argument()]
        while self.accept(","):
            args.append(self.argument())
        self.expect(")")
        return tuple(args)

    def argument(self) -> Expr:
        """Read one argument of a call.

        In 1967 an argument that is a function's name alone, or in
        parentheses as p.17's ``(F1(F2))`` has it, is the function
        itself, a `Name` (1967 p.16: "A function name, without
        arguments, may be supplied as an argument"; planner's call 46).
        """
        if self.rules.dialect is Dialect.GENIE_1967:
            opened = 0
            while self.peek(opened).kind is TokenKind.OP and (
                self.peek(opened).text == "("
            ):
                opened += 1
            tok = self.peek(opened)
            after = [self.peek(opened + 1 + k) for k in range(opened + 1)]
            if (
                tok.kind is TokenKind.NAME
                and self.is_function(tok.text)
                and all(t.text == ")" for t in after[:opened])
                and after[opened].kind is TokenKind.OP
                and after[opened].text in (",", ")")
            ):
                self.k += 2 * opened + 1
                return Name(_genie_name(self.rules, self.line, tok.text))
        return self.expression()

    def expressions(self) -> tuple[Expr, ...]:
        """Read ``a, b, ...)`` after a ``(`` that is not a call's."""
        items = [self.expression()]
        while self.accept(","):
            items.append(self.expression())
        self.expect(")")
        return tuple(items)

    def subscripts(self) -> tuple[Expr, ...]:
        """Read the subscripts after ``_``: ``_I``, ``_3`` or ``_(I,J)``."""
        if self.accept("("):
            indices = self.expressions()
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

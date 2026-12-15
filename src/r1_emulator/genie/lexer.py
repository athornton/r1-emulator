"""Tokens of 1964 GENIE: names with implied multiplication, numbers, operators.

Names follow 1964 p.6: a single lower-case letter, or upper-case letters,
then lower-case letters, then numerals.  Anything else ends a name, so
``ab`` is two names (a times b), ``Pt4p`` is ``Pt4`` and ``p``, and ``w10`` is
``w`` and ``10``.  A maximal lower-case run that is exactly ``if``,
``and``, ``or`` or ``not`` is a WORD (1964 p.40: these are punched in lower
case).  Spaces end names and numbers and are otherwise ignored (p.39).

Numbers follow 1964 p.8.  ``*`` is the power point only inside a number:
directly after a numeral or ``.`` and directly followed by a digit or
``-digit`` (planner's call 1), so ``2*3`` is 2000.0 and ``2 * 3`` is 2 times 3.
A ``+`` in unary position directly followed by octal digits is an octal
number.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from .dialect import GenieError

__all__ = ["Token", "TokenKind", "tokenize"]


class TokenKind(Enum):
    """The kind of a `Token`."""

    NAME = "name"
    INT = "int"
    FLOAT = "float"
    OCTAL = "octal"
    OP = "op"
    WORD = "word"
    """One of the lower-case operators ``if and or not``."""
    HASH_NAME = "hash name"
    """``#LABEL``: the address of LABEL (1964 p.27)."""
    END = "end"


@dataclass(frozen=True)
class Token:
    """One token.

    Parameters
    ----------
    kind
        What the token is.
    text
        Its text; for a HASH_NAME, the name without ``#``.
    value
        The number's value; for an OP ``|``, 1 when it opens an absolute
        value and 0 when it closes one; otherwise None.
    pos
        Its offset in the text.
    """

    kind: TokenKind
    text: str
    value: int | float | None
    pos: int


WORDS = frozenset({"if", "and", "or", "not"})
_UPPER_NAME = re.compile(r"[A-Z]+[a-z]*[0-9]*")
_LOWER_RUN = re.compile(r"[a-z]+")
_NUMBER = re.compile(
    r"(?P<mant>\d+(?:\.\d*)?|\.\d+)(?:\*(?P<exp>-?\d+))?(?![\d.])"
)
_OCTAL = re.compile(r"\+(?P<digits>[0-9]+)(?![\d.*])")
_HASH = re.compile(r"#\s*([A-Z]+[a-z]*[0-9]*|[a-z])")
# Longest first.
_OPS = (
    *("!<=", "!<", "<=", "/=", "+/", "+", "-", "*", "/", "^", "_"),
    *("(", ")", ",", "=", "<", "|"),
)
_MAX_INT = 1 << 14  # 1964 p.8: "DDD < 2^14"
_MAX_DIGITS = 14
_MAX_EXPONENT = 70
_MAX_OCTAL_DIGITS = 18


def _number(text: str, pos: int, m: re.Match[str]) -> Token:
    mant, exp = m["mant"], m["exp"]
    if "." not in mant and exp is None:
        value = int(mant)
        if value >= _MAX_INT:
            raise GenieError(
                0, f"integer {mant} is not less than 2^14 (1964 p.8)"
            )
        return Token(TokenKind.INT, m.group(), value, pos)
    if len(mant.replace(".", "")) > _MAX_DIGITS:
        raise GenieError(0, f"more than 14 numerals in {m.group()} (1964 p.8)")
    if exp is not None and abs(int(exp)) > _MAX_EXPONENT:
        raise GenieError(0, f"exponent of {m.group()} is beyond 70 (1964 p.8)")
    return Token(TokenKind.FLOAT, m.group(), float(f"{mant}e{exp or 0}"), pos)


def tokenize(text: str) -> list[Token]:
    """Return the tokens of one statement's text, ending with an END token.

    Raises
    ------
    GenieError
        With line 0, for a character or number that cannot be read.
    """
    tokens: list[Token] = []
    operand_end = False  # True after an operand: a + there is binary
    pos = 0
    while pos < len(text):
        ch = text[pos]
        if ch.isspace():
            pos += 1
            continue
        tok: Token
        if ch == "+" and not operand_end and (m := _OCTAL.match(text, pos)):
            digits = m["digits"]
            if re.search(r"[89]", digits) or len(digits) > _MAX_OCTAL_DIGITS:
                raise GenieError(
                    0,
                    f"+{digits} is not 18 or fewer octal numerals (1964 p.8)",
                )
            tok = Token(TokenKind.OCTAL, m.group(), int(digits, 8), pos)
            end = m.end()
        elif m := _NUMBER.match(text, pos):
            tok = _number(text, pos, m)
            end = m.end()
        elif m := _UPPER_NAME.match(text, pos):
            tok = Token(TokenKind.NAME, m.group(), None, pos)
            end = m.end()
        elif m := _LOWER_RUN.match(text, pos):
            if m.group() in WORDS:
                tok = Token(TokenKind.WORD, m.group(), None, pos)
            else:
                # Each letter of the run is a name: ab is a times b (1964 p.6).
                tokens.extend(
                    Token(TokenKind.NAME, letter, None, pos + k)
                    for k, letter in enumerate(m.group()[:-1])
                )
                tok = Token(TokenKind.NAME, m.group()[-1], None, m.end() - 1)
            end = m.end()
        elif m := _HASH.match(text, pos):
            tok = Token(TokenKind.HASH_NAME, m.group(1), None, pos)
            end = m.end()
        else:
            op = next((o for o in _OPS if text.startswith(o, pos)), None)
            if op is None:
                raise GenieError(0, f"cannot read {text[pos:]!r}")
            value = None
            if op == "|":
                value = 0 if operand_end else 1
            tok = Token(TokenKind.OP, op, value, pos)
            end = pos + len(op)
        tokens.append(tok)
        operand_end = tok.kind in (
            TokenKind.NAME,
            TokenKind.INT,
            TokenKind.FLOAT,
            TokenKind.OCTAL,
            TokenKind.HASH_NAME,
        ) or (tok.text in (")", "|") and tok.value != 1)
        pos = end
    tokens.append(Token(TokenKind.END, "", None, len(text)))
    return tokens

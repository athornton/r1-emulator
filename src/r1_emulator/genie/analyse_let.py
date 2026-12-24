"""Analyse GENIE declarations and LET (1964 p.10, p.15-16; 1967 p.14,
p.18-19).

`Symbol` is a name of a program, as declarations and LET make it.
`LetAnalyser` is the mixin of `analyse._ProgramAnalyser` that handles a
program's own type declarations and its LET items: constants, register
names, aliases and fixed codewords.  The helpers `_declared`, `_symbol`,
`_fixed_value` and `_fix` serve the definition set's externals too.
Their choices where the manual is silent are listed in `analyse`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..word import WORD_MASK, float_word, int_to_word
from .analyse_expr import _SHORT_LOGICAL, ExpressionAnalyser, _octal_type
from .dialect import Dialect, GenieError
from .library import Shape, Storage, Type
from .nodes import Complex, Declare, LetItem, Name, Num
from .rearrange import _key

if TYPE_CHECKING:
    from .rules import Rules

__all__ = [
    "FALSE_WORD",
    "TRUE_WORD",
    "LetAnalyser",
    "Symbol",
    "opcode_comment",
]

TRUE_WORD = 0o007777777777777777
"""TRUE, as 1964 p.20 gives it."""
FALSE_WORD = 0o007777777777777776
"""FALSE, as 1964 p.20 gives it."""

# Registers a LET may name (the interface's list; p.16 shows B5).
_LET_REGISTERS = frozenset(
    {"T4", "T5", "T6", "B3", "B4", "B5", "CC", "SL", "IL"}
)
_LET_REGISTERS_1967 = _LET_REGISTERS - {"IL"}  # no IL in 1967 (p.8)

_TOP_ADDRESS = 0o77777
"""The last 15-bit address, a fixed address's bound (planner's call 120)."""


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
    _in_range(sym, name, value, line, rules)
    sym.fixed = value


def _in_range(
    sym: Symbol, name: str, value: int, line: int, rules: Rules
) -> None:
    """Refuse a fixed address past the top of the address space (user's
    ruling, planner's call 120).

    An address is 15 bits, so 77777 is the last one; a larger n would
    run into the reference word's ``*`` bit.  A complex name's ditto is
    at n+1 (`complex67.Complex1967.fixed_pair_ref`), so its n+1 must be an
    address too.  A complex function has one word (1967 p.91).  Nothing
    is refused below the top: the pages show no lower bound.
    """
    page = _cite(rules, "15", "18-19")
    if value > _TOP_ADDRESS:
        raise GenieError(
            line,
            f"LET #{name}: address {value:o} is past {_TOP_ADDRESS:o}, the "
            f"last address ({page})",
        )
    if (
        sym.type is Type.COMPLEX
        and not sym.function
        and value + 1 > _TOP_ADDRESS
    ):
        raise GenieError(
            line,
            f"LET #{name}: address {value:o} is too high for a complex "
            f"name: ditto, its imaginary part, would be at {value + 1:o}, "
            f"past {_TOP_ADDRESS:o}, the last address ({page})",
        )


def opcode_comment(name: str, value: int, line: int, rules: Rules) -> str:
    """Return the comment on ``LET #NAME=+nnnnn`` for a declared NAME.

    Five digits define an operation code, for AP2 lines (planner's call
    16), so a declared name keeps its declared meaning in GENIE lines and
    the LET does not fix its address; an address of 10000 or more is
    written with six digits (user's ruling, 2026-12-24).
    """
    return (
        f"line {line}: LET #{name}=+{value:05o} defines an operation "
        f"code, five digits ({_cite(rules, '15-16', '18-19')}), not an "
        f"address for the declared {name}; an address is written "
        f"+{value:06o}"
    )


class LetAnalyser(ExpressionAnalyser):
    """The declarations and LET of `analyse._ProgramAnalyser`.

    A mixin: the attributes declared here are the analyser's.
    """

    opcodes: dict[str, int]
    comments: list[str]
    aliases: dict[str, str]
    seen: set[str]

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
                if _key(item.name) in self.symbols:
                    self.comments.append(
                        opcode_comment(item.name, value, line, self.rules)
                    )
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

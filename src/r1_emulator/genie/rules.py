"""The rules that differ between 1964 and 1967 GENIE, one object a dialect.

Reading (`parser`) takes its vocabulary, library, fast parameters,
declaration words and expression rules from a `Rules`; analysis and code
generation will too.  `rules_for` gives a dialect's.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from ..spirel import ACCUMULATOR_1968, GENIE_ACCUMULATOR
from .dialect import Dialect
from .library import (
    FAST_PARAMETERS_1964,
    FAST_PARAMETERS_1967,
    LIBRARY_1964,
    LIBRARY_1967,
    RECOGNISED_1967,
    SPECIAL_1967,
    VOCABULARY_1964,
    VOCABULARY_1967,
    LibraryFunction,
    Shape,
    Type,
)

__all__ = ["RULES_1964", "RULES_1967", "Rules", "rules_for"]


@dataclass(frozen=True)
class Rules:
    """What a GENIE dialect allows, and how it reads.

    Parameters
    ----------
    dialect
        The dialect these rules are for.
    vocabulary
        The names the coder may not use as private names, in AP1
        spelling (1964 p.7; 1967 p.8).
    registers
        The register names GENIE commands may use (1964 p.21, p.34; 1967
        p.25, p.47).
    fast_parameters
        The registers a single parameter may be (1964 p.77; planner's
        call 41).
    library
        The library functions implemented, keyed by AP1 spelling.
    recognised
        Library names known to the dialect but not implemented yet
        (planner's call 59), each mapped to the milestone that
        implements it.
    special
        Library names a program may not use: LIB67's routines for
        special execution, and CALL (planner's call 79).
    type_words
        Declaration words that give a type (1964 p.10-11; 1967 p.13).
    shape_words
        Declaration words that give a shape.
    accumulator
        The codeword address of the non-scalar accumulator U* (1964 p.23;
        1967 p.29).
    let_needs_declaration
        True if a LET constant must be declared first (1964 p.15); in
        1967 the value gives the type (1967 p.18).
    relations_are_values
        True if a relation may stand as a value (1967 p.26 rule 13); in
        1964 relations stand only in predicates (1964 p.25).
    minus_before_power
        True if unary minus binds before ``^``, so ``-A^B`` is ``(-A)^B``
        (1964 p.22); in 1967 it is ``-(A^B)`` (1967 p.27 rule 14).
    not_before_relation
        True if ``not`` is a unary inflection, binding before
        subscription and ``^`` as unary minus does (1964 p.19); in 1967
        it complements after exponentiation, so ``not SL^3`` is
        ``not (SL^3)`` (1967 p.27 rule 16).  Split from
        `minus_before_power`, though the two agree in both dialects.
    several_elements
        True if one command may store several elements of one non-scalar
        (1967 p.28); 1964 allows one (1964 p.23).
    """

    dialect: Dialect
    vocabulary: frozenset[str]
    registers: frozenset[str]
    fast_parameters: frozenset[str]
    library: Mapping[str, LibraryFunction]
    recognised: Mapping[str, int]
    special: frozenset[str]
    type_words: Mapping[str, Type]
    shape_words: Mapping[str, Shape]
    accumulator: int
    let_needs_declaration: bool
    relations_are_values: bool
    minus_before_power: bool
    not_before_relation: bool
    several_elements: bool


_TYPES_1964 = {
    "INTEGER": Type.INTEGER,
    "INTEGERS": Type.INTEGER,
    "SCALAR": Type.FLOAT,
    "SCALARS": Type.FLOAT,
    "BOOLEAN": Type.BOOLEAN,
    "BOOLEANS": Type.BOOLEAN,
}
_SHAPES_1964 = {
    "VECTOR": Shape.VECTOR,
    "VECTORS": Shape.VECTOR,
    "MATRIX": Shape.MATRIX,
    "MATRICES": Shape.MATRIX,
}

RULES_1964 = Rules(
    dialect=Dialect.GENIE_1964,
    vocabulary=VOCABULARY_1964,
    registers=frozenset(
        {"T4", "T5", "T6", "T7", "B1", "B2", "B3", "B4", "B5", "SL", "IL"}
    ),
    fast_parameters=FAST_PARAMETERS_1964,
    library=LIBRARY_1964,
    recognised={},
    special=frozenset(),
    type_words=_TYPES_1964,
    shape_words=_SHAPES_1964,
    accumulator=GENIE_ACCUMULATOR,
    let_needs_declaration=True,
    relations_are_values=False,
    minus_before_power=True,
    not_before_relation=True,
    several_elements=False,
)
"""1964 GENIE (*Notes on the Genie compiler*, January 1964)."""

RULES_1967 = Rules(
    dialect=Dialect.GENIE_1967,
    vocabulary=VOCABULARY_1967,
    # T7 "should never be used in the Genie language" (1967 p.47); Z is
    # the zero register (planner's call 42); IL is not 1967 GENIE.
    registers=frozenset(
        {"T4", "T5", "T6", "B1", "B2", "B3", "B4", "B5", "SL", "Z"}
    ),
    fast_parameters=FAST_PARAMETERS_1967,
    library=LIBRARY_1967,
    recognised=RECOGNISED_1967,
    special=SPECIAL_1967 | {"CALL"},
    # "either singular or plural" (1967 p.13); p.13 prints COMPLEX alone.
    type_words={
        **_TYPES_1964,
        "REAL": Type.FLOAT,
        "REALS": Type.FLOAT,
        "COMPLEX": Type.COMPLEX,
    },
    shape_words={
        **_SHAPES_1964,
        "ARRAY": Shape.ARRAY,
        "ARRAYS": Shape.ARRAY,
    },
    accumulator=ACCUMULATOR_1968,
    let_needs_declaration=False,
    relations_are_values=True,
    minus_before_power=False,
    not_before_relation=False,
    several_elements=True,
)
"""1967 GENIE (the GENIE section of the 1966-68 binder)."""


def rules_for(dialect: Dialect) -> Rules:
    """Return the rules of DIALECT."""
    return RULES_1964 if dialect is Dialect.GENIE_1964 else RULES_1967

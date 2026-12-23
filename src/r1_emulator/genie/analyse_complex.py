"""Analyse GENIE complex values (1967 only).

`ComplexAnalyser` is the mixin of `analyse_expr.ExpressionAnalyser` that
types 1967 GENIE's complex numbers: ``x+/y`` and ``x-/y`` (1967 p.23
rule 2), complex LET constants (p.18), stores across ``=`` (p.96), and
the library's complex routines, to which a generic name switches by its
arguments' type (LIB67 p.1-9; planner's call 110).

Choices where the manuals are silent (each is also noted where it is
made):

- The complex scalar routines RE, IM, MOD, CONJ, POLAR, CARTN and ITIMES
  take a complex argument: they are "functions of a single complex
  argument" (LIB67 p.3), and a real or integer argument is an error.
- A complex name a program writes itself, such as CSQR or MRE, keeps
  milestone 2's ``not implemented yet`` refusal; only the generic name
  switches to it.
- A complex value is never stored into a register: a register is one
  word, so ``T4 = G`` is the error of planner's call 102.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from .library import (
    COMPLEX_FORMS_1967,
    GENERIC_COMPLEX,
    GENERIC_NONSCALAR,
    LibraryFunction,
    Shape,
    Storage,
    Type,
)
from .nodes import Call, Complex, Neg, Num
from .rearrange import _key

if TYPE_CHECKING:
    from collections.abc import Sequence

    from .analyse import Symbol
    from .dialect import GenieError
    from .nodes import Expr, LetItem

__all__ = [
    "ComplexAnalyser",
    "parameter_width",
    "parameter_word",
    "parameter_words",
]

_PARTS = frozenset({Type.INTEGER, Type.FLOAT})


class ComplexAnalyser:
    """The complex checks of `analyse_expr.ExpressionAnalyser`.

    A mixin: the attributes and methods declared here are the analyser's.
    """

    complex_line: int | None
    """The first line whose code needs a complex value, or None
    (`ProgramInfo.complex_line`)."""
    switched: dict[int, str]
    """The generic name of each call switched to its complex form, by the
    `Call`'s ``id()`` (`switch`)."""

    if TYPE_CHECKING:

        def error(self, line: int, message: str) -> GenieError: ...
        def typed(self, e: Expr, line: int) -> tuple[Type, Shape]: ...
        def library_shapes(
            self,
            key: str,
            name: str,
            got: Sequence[tuple[Type, Shape]],
            line: int,
        ) -> None: ...

    def expr(self, e: Expr, line: int) -> tuple[Type, Shape]:
        """Return the type and shape of E (`typed`), noting the line of
        the first complex value (`complex_line`).
        """
        got = self.typed(e, line)
        if got[0] is Type.COMPLEX and self.complex_line is None:
            self.complex_line = line
        return got

    def complex_value(self, e: Complex, line: int) -> tuple[Type, Shape]:
        """Type ``x+/y`` or ``x-/y`` (1967 p.23 rule 2).

        The operands are integer or real floating point, "both parts must
        be of the same shape" (scalar, vector or matrix), and ``-/`` is
        "between integer or real floating point scalar operands".  The
        result is complex, of the parts' shape.
        """
        op = "x-/y" if e.minus else "x+/y"
        # x-/y is x+/(-y): its Neg is the sign, not rule 14's inflection.
        im = e.im.e if e.minus and isinstance(e.im, Neg) else e.im
        (rt, rs), (it, is_) = self.expr(e.re, line), self.expr(im, line)
        if not {rt, it} <= _PARTS:
            raise self.error(
                line,
                f"{op} joins integer or floating point operands (1967 p.23)",
            )
        if e.minus and (rs, is_) != (Shape.SCALAR, Shape.SCALAR):
            raise self.error(line, "x-/y joins scalars only (1967 p.23)")
        if Shape.ARRAY in (rs, is_):
            raise self.error(
                line, f"{op} joins scalars, vectors or matrices (1967 p.23)"
            )
        if rs is not is_:
            raise self.error(
                line,
                f"the parts of {op} have the same shape: {rs.value} and "
                f"{is_.value} (1967 p.23)",
            )
        return Type.COMPLEX, rs

    def join(self, lt: Type, rt: Type) -> Type:
        """Return the type of an arithmetic combination of LT and RT
        (1967 p.22-25 rules 1, 4-8): complex if either is, then floating
        point if either is (an integer is floated first), else integer.
        """
        if Type.COMPLEX in (lt, rt):
            return Type.COMPLEX
        if Type.FLOAT in (lt, rt):
            return Type.FLOAT
        return Type.INTEGER

    def store_complex(
        self, sym: Symbol, src: str, value: tuple[Type, Shape], line: int
    ) -> None:
        """Refuse a complex VALUE stored into SYM, a name of another type
        (1967 p.96; planner's call 102, Review Focus 1): a two-word store
        over one word would overwrite the next word.  A register is one
        word whatever its type; a complex function's RESULT is CMPLX (1967
        p.87).  A store into a complex name needs complex
        code, of whatever type VALUE is (`complex_line`).
        """
        if Type.COMPLEX in (value[0], sym.type) and self.complex_line is None:
            self.complex_line = line
        if value[0] is not Type.COMPLEX:
            return
        register = sym.storage is Storage.REGISTER and sym.name != "RESUL"
        if sym.type is not Type.COMPLEX or register:
            what = (
                Type.FLOAT.value
                if sym.type is Type.COMPLEX
                else sym.type.value
            )
            raise self.error(
                line,
                f"{src} is {what}; a complex value cannot be stored in it "
                "(1967 p.96)",
            )

    # -- library calls (planner's call 110)

    def switch(self, call: Call, name: str) -> None:
        """Rename CALL to the complex form NAME, which code generation
        sees.

        The call is rewritten in place, as analysis returns types and not
        trees: a `Call` is a node of the body that `info.body` keeps, and
        nothing has hashed a node above it yet, since an operation is
        typed after its operands.
        """
        self.switched[id(call)] = call.name
        object.__setattr__(call, "name", name)

    def complex_form(
        self,
        lib: LibraryFunction,
        call: Call,
        got: Sequence[tuple[Type, Shape]],
        line: int,
    ) -> tuple[Type, Shape]:
        """Switch a library call with a complex argument to its complex
        form (`GENERIC_COMPLEX`), and return its result's type and shape.
        A routine with no complex form is an error (LIB67 p.8).
        """
        form = GENERIC_COMPLEX.get(lib.name)
        if form is None:
            raise self.error(
                line, f"{call.name} has no complex form (LIB67 p.8)"
            )
        if lib.args and lib.name != "CONTR":  # as `library_call` checks
            self.library_shapes(lib.name, call.name, got, line)
        self.switch(call, form)
        return self.form_result(COMPLEX_FORMS_1967[form], got)

    @staticmethod
    def form_result(
        lib: LibraryFunction, got: Sequence[tuple[Type, Shape]]
    ) -> tuple[Type, Shape]:
        """Return the type and shape of a complex form's result."""
        if isinstance(lib.result, Type):
            return lib.result, Shape.SCALAR
        if lib.explicit_only:  # CVSPACE, CMSPACE: what A becomes
            return got[0]
        return Type.COMPLEX, lib.result

    def complex_part(self, call: Call, line: int) -> tuple[Type, Shape]:
        """Type RE, IM, MOD, CONJ, POLAR, CARTN or ITIMES of one complex
        argument (LIB67 p.3).  A vector or matrix switches the call to
        the complex matrix routine (`GENERIC_NONSCALAR`; LIB67 p.3.1,
        p.7), whose result has its argument's shape: real for MRE and
        MIM, complex for the others.  MOD has no matrix form.
        """
        key = self.switched.get(id(call), call.name)
        name = _key(key)
        if len(call.args) != 1:
            raise self.error(line, f"{key} takes 1 argument (LIB67 p.3)")
        type_, shape = self.expr(call.args[0], line)
        if type_ is not Type.COMPLEX:
            raise self.error(
                line, f"{key} takes a complex argument (LIB67 p.3)"
            )
        lib = COMPLEX_FORMS_1967[name]
        if shape is Shape.SCALAR:
            return self.form_result(lib, [(type_, shape)])
        matrix = GENERIC_NONSCALAR.get(name)
        if matrix is None or shape is Shape.ARRAY:
            what = "a complex scalar" if matrix is None else "no ARRAY"
            raise self.error(line, f"{key} takes {what} (LIB67 p.3, p.7)")
        self.switch(call, matrix)
        real = name in ("RE", "IM")
        return (Type.FLOAT if real else Type.COMPLEX), shape

    # -- LET (1967 p.18)

    def complex_constant(
        self, item: LetItem, declared: Type | None, line: int
    ) -> tuple[float, float]:
        """Return the parts of ITEM's complex constant (1967 p.18), each
        floated; the parser has folded each sign into its number.  The
        name takes on complex type, so DECLARED must be None or COMPLEX.
        """
        if declared not in (None, Type.COMPLEX):
            raise self.error(
                line,
                f"LET {item.name}: a complex value for a name declared "
                "otherwise (1967 p.18)",
            )
        value = cast("Complex", item.value)
        re, im = cast("Num", value.re), cast("Num", value.im)
        return float(re.value), float(im.value)


# -- parameters (1967 p.83, p.91)


def parameter_width(sym: Symbol) -> int:
    """Return the words the parameter SYM takes: two for a complex one,
    the real part, then the imaginary part (1967 p.83: "Each complex
    parameter is counted as two parameters"; p.91).  A function passed as
    a parameter is one word, its ``*`` codeword address (p.16).
    """
    return 2 if sym.type is Type.COMPLEX and not sym.function else 1


def parameter_words(params: Sequence[Symbol]) -> int:
    """Return p, the words of the parameters PARAMS (1967 p.83)."""
    return sum(parameter_width(p) for p in params)


def parameter_word(params: Sequence[Symbol], sym: Symbol) -> int:
    """Return k, counted from 1, of the parameter SYM's first word among
    PARAMS: a complex parameter before it counts two (1967 p.83).
    """
    return parameter_words(params[: sym.param_index - 1]) + 1

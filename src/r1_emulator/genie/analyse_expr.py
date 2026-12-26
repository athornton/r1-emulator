"""Analyse GENIE expressions: types, shapes and library calls.

`ExpressionAnalyser` is the mixin of `analyse._ProgramAnalyser` that
checks expressions and predicates (1964 p.20-25; 1967 p.22-30) and
library calls (1964 p.14; LIB67).  The statements, names and storage are
`analyse`'s.

Choices where the manual is silent (each is also noted where it is made):

- An octal number's type is its word's: integer when the exponent field
  is +0 (BMO XI-5), floating point otherwise.
- Library arguments are checked for shape, exactly as p.14 types each
  position, except that ROW also takes a vector: NEWTN applies ROW to a
  vector (p.72), and ROW is the same routine as LENGTH (*210, p.14 and
  p.54).  CONTROL's 'f' is any name (p.14), so its arguments are not
  checked.
- Subscripts must be integer scalars (p.22 rules 8-9).

1967 GENIE's choices where the manual is silent:

- A relation between a scalar and a non-scalar gets a comment and a
  constant result, FALSE for ``=`` and TRUE for ``/=`` (planner's call
  23); ordering them is an error, as is relating two non-scalars or a
  Boolean (p.26 rule 13).
- Unary minus on a Boolean scalar is its complement (p.27 rule 16).
- ``IL^k`` with IL not declared is refused as 1964 GENIE (planner's call
  56); declared, IL is a private name.
- SCRIBE's last argument, and PRESCRIBE's fourth from last, name a FORMAT
  statement (p.41); the values before them are any expressions.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, override

from ..word import WORD_MASK
from .analyse_complex import ComplexAnalyser, parameter_words
from .dialect import GenieError, refused_1964
from .library import (
    COMPLEX_FORMS_1967,
    COMPLEX_PARTS_1967,
    FLOATING_RESULT_1967,
    TRANSFORM_TYPES_1967,
    VARIABLE_ARGS_1967,
    Z_ARGUMENTS_1967,
    LibraryFunction,
    Shape,
    Storage,
    Type,
)
from .nodes import (
    Abs,
    Address,
    And,
    ArrayRef,
    BinOp,
    Call,
    Complex,
    Expr,
    Flag,
    FunctionDef,
    Io,
    Name,
    Neg,
    Not,
    Num,
    Or,
    Power,
    Pred,
    Program,
    Rel,
    Stmt,
    Sub,
)
from .rearrange import _integer_constant, _key

if TYPE_CHECKING:
    from .analyse import Symbol, _SetAnalyser
    from .rules import Rules

__all__ = ["ExpressionAnalyser"]

_SCRIBES = {"SCRIB": 1, "PRESC": 4}  # arguments from the FORMAT on (p.41)
_SHORT_LOGICAL = frozenset({"SL", "IL"})  # p.21 rule 7
# "bits are numbered 1 to 15 from left to right" (p.21 rule 7): a constant
# k outside them is refused.  A variable k is not checked when it runs.
_LIGHT_BITS = range(1, 16)
DISPLAY_LINES = 8  # "As many as eight lines" (1967 p.40)


# Where each list command's items are described, none a function's block
# (planner's call 78): only PUNCH and READ take a function (1967 p.40).
_FUNCTION_IO = {
    "DATA": "1967 p.38",
    "PRINT": "1967 p.39",
    "DPUNCH": "1967 p.41",
    "INPUT": "LIB67 p.95",
    "OUTPUT": "LIB67 p.95",
    "DISPLAY": "1967 p.40",
    "ACCEPT": "1967 p.43",
}


def _octal_type(value: int) -> Type:
    """Return an octal word's type: integer if its exponent is +0."""
    return Type.INTEGER if (value & WORD_MASK) >> 48 == 0 else Type.FLOAT


def _num_type(n: Num) -> Type:
    """Return a number's type (1964 p.8)."""
    if n.kind == "int":
        return Type.INTEGER
    if n.kind == "float":
        return Type.FLOAT
    return _octal_type(int(n.value))


def _describe(e: Expr, otherwise: str) -> str:
    """Name E in a comment: its name, or OTHERWISE for an expression."""
    return e.name if isinstance(e, Name) else otherwise


class ExpressionAnalyser(ComplexAnalyser):
    """The expression checks of `analyse._ProgramAnalyser`; its complex
    checks are `ComplexAnalyser`'s.

    A mixin: the attributes and methods declared here are the analyser's.
    """

    sa: _SetAnalyser
    rules: Rules
    is_1967: bool
    unit: Program | FunctionDef
    own: str
    symbols: dict[str, Symbol]
    comments: list[str]
    as_written: set[BinOp]
    element_shapes: dict[int, Shape]
    formats: set[str]
    declared_order: list[str]
    params: list[Symbol]

    if TYPE_CHECKING:

        @override
        def error(self, line: int, message: str) -> GenieError: ...
        def cite(self, p64: str, p67: str) -> str: ...
        def name_key(self, src: str) -> str: ...
        def resolve(self, key: str) -> str: ...
        def element_shape(self) -> Shape: ...
        def use(self, src: str, line: int) -> Symbol: ...
        def label_ref(self, label: str, line: int) -> None: ...

    def pred(self, p: Pred, line: int) -> None:
        match p:
            case Rel(left=lhs, right=rhs):
                if self.is_1967:
                    self.relation(p, line)
                    return
                for e in (lhs, rhs):
                    if self.expr(e, line)[1] is not Shape.SCALAR:
                        raise self.error(
                            line, "relations compare scalars (1964 p.25)"
                        )
            case And(l=lhs, r=rhs) | Or(l=lhs, r=rhs):
                self.pred(lhs, line)
                self.pred(rhs, line)
            case Flag():
                pass
            case _:
                if self.expr(p, line) != (Type.BOOLEAN, Shape.SCALAR):
                    raise self.error(
                        line,
                        "a predicate is a relation or a Boolean scalar "
                        f"({self.cite('25', '30')})",
                    )

    def relation(self, e: Rel, line: int) -> None:
        """Check a 1967 relation, which is a Boolean value (1967 p.26
        rule 13).

        A scalar related to a non-scalar gets a comment, and ``=`` is
        FALSE and ``/=`` TRUE, since values of different shapes are never
        equal; ordering them is an error (planner's call 23).

        RECONSTRUCTION unlike-shape-relation: what a relation between a
        scalar and a non-scalar compiles to. Evidence: ADAMS line 105,
        ``CC=#NSHIFT if J=C`` (1967 p.69), relates the scalar J to the
        vector C, and the listing goes on to END (p.72-74), so the 1966
        compiler accepted it; mismatches are commented and compiled
        (1967 p.29, p.96); relations compare scalars (p.26). Ours: the
        comment ``comparing unlike shapes: ...; the relation is FALSE``
        (or TRUE); ``=`` compiles as FALSE and ``/=`` as TRUE, values of
        different shapes never being equal, as ``CLA @Z`` and a test
        that always fails or always succeeds; ``<``, ``!<``, ``<=`` and
        ``!<=`` between shapes are errors.
        """
        lt, ls = self.expr(e.left, line)
        rt, rs = self.expr(e.right, line)
        if {lt, rt} & {Type.BOOLEAN, Type.COMPLEX}:
            raise self.error(
                line,
                "relations compare integer and floating point values "
                "(1967 p.26)",
            )
        if ls is Shape.SCALAR and rs is Shape.SCALAR:
            return
        lhs = _describe(e.left, "the left side")
        rhs = _describe(e.right, "the right side")
        if ls is rs:
            raise self.error(
                line,
                f"relations compare scalars: {lhs} and {rhs} are "
                f"{ls.value}s (1967 p.26)",
            )
        unlike = (
            f"comparing unlike shapes: {lhs} is a {ls.value}, "
            f"{rhs} is a {rs.value}"
        )
        if e.op not in ("=", "/="):
            raise self.error(
                line, f"{unlike}; {e.op} orders scalars only (1967 p.26)"
            )
        value = "FALSE" if e.op == "=" else "TRUE"
        self.comments.append(f"line {line}: {unlike}; the relation is {value}")

    def subscripted(self, name: str, sym: Symbol, line: int) -> None:
        """Refuse a 1967 scalar with subscripts: "any non-scalar may be
        subscripted" (1967 p.26 rule 12), where 1964 p.22 rule 9 let any
        operand be.  A function's name, external or a parameter, is no
        operand: its subscripts would reach the words of its program, as
        ``F = ...`` is refused.  Nor is CC, which is not a value.
        """
        if sym.function:
            raise self.error(line, f"{name} is a function, not a variable")
        if sym.register == "CC":  # through LET K=CC (p.15, p.19)
            raise self.error(
                line,
                f"{name} is CC, which is set by CC = #label and is "
                f"not a value ({self.cite('27', '32')})",
            )
        if self.is_1967 and sym.shape is Shape.SCALAR:
            raise self.error(
                line,
                f"{name} is a scalar; subscripts select an element of a "
                "vector, matrix or array (1967 p.26)",
            )

    def subscripts(self, indices: Sequence[Expr], line: int) -> None:
        for i in indices:
            if self.expr(i, line) != (Type.INTEGER, Shape.SCALAR):
                raise self.error(
                    line,
                    "subscripts are integer scalars "
                    f"({self.cite('22', '26')})",
                )

    def scalar(self, e: Expr, line: int, rule: str) -> Type:
        type_, shape = self.expr(e, line)
        if shape is not Shape.SCALAR:
            raise self.error(line, f"{rule} applies to scalars only")
        return type_

    @override
    def typed(  # noqa: C901, PLR0912 (one case a node)
        self, e: Expr, line: int
    ) -> tuple[Type, Shape]:
        """Return the type and shape of E (1964 p.20-23; 1967 p.22-27).

        Analysis calls `expr`, which notes complex values.
        """
        match e:
            case Num():
                return _num_type(e), Shape.SCALAR
            case Name(name=n):
                sym = self.use(n, line)
                if sym.register == "CC":  # through LET K=CC (p.15, p.19)
                    raise self.error(
                        line,
                        f"{n} is CC, which is set by CC = #label and is "
                        f"not a value ({self.cite('27', '32')})",
                    )
                if sym.function:
                    self.fast_argument(n, (), line)
                if sym.storage is Storage.LABEL:
                    raise self.error(
                        line,
                        f"{n} is a label; its address is #{n} "
                        f"({self.cite('27', '32')})",
                    )
                return sym.type, sym.shape
            case Address(label=label):
                self.label_ref(label, line)
                return Type.INTEGER, Shape.SCALAR
            case Neg() | Abs() | Not():
                if isinstance(e, Neg) and e.bare_power and self.is_1967:
                    self.comments.append(
                        f"line {line}: -A^B is -(A^B) in 1967 GENIE; "
                        "1964 GENIE read (-A)^B"
                    )  # planner's call 63
                return self.unary(e, line), Shape.SCALAR
            case BinOp():
                return self.binop(e, line)
            case Power():
                return self.power(e, line)
            case Sub(base=b, indices=ix):
                sym = self.use(b, line)
                self.subscripted(b, sym, line)
                self.subscripts(ix, line)
                if sym.shape is Shape.ARRAY:
                    # 1967 p.26; kept for code generation (call 76)
                    shape = self.element_shape()
                    self.element_shapes[id(e)] = shape
                    return sym.type, shape
                return sym.type, Shape.SCALAR
            case Call():
                return self.call(e, line, explicit=False)
            case Rel():
                self.relation(e, line)
                return Type.BOOLEAN, Shape.SCALAR
            case Complex():
                return self.complex_value(e, line)
            case ArrayRef(inner=inner, indices=ix):
                sym = self.use(inner.base, line)
                if sym.shape is not Shape.ARRAY:
                    raise self.error(
                        line,
                        f"({inner.base}_..)_.. selects an element of an "
                        "ARRAY's element (1967 p.26)",
                    )
                self.subscripts(inner.indices, line)
                self.subscripts(ix, line)
                return sym.type, Shape.SCALAR

    def unary(self, e: Neg | Abs | Not, line: int) -> Type:
        """Return the type of an inflected operand (1964 p.22-23; 1967
        p.27).
        """
        if isinstance(e, Not):
            rule = f"not ({self.cite('23', '27')})"
            if self.scalar(e.e, line, rule) is not Type.BOOLEAN:
                raise self.error(
                    line,
                    "not applies to a Boolean operand "
                    f"({self.cite('23', '27')})",
                )
            return Type.BOOLEAN
        rule = f"unary - and |...| ({self.cite('22', '27')})"
        type_ = self.scalar(e.e, line, rule)
        if type_ is Type.COMPLEX and isinstance(e, Abs):
            # Rule 15: |...| of an integer or real floating point operand.
            raise self.error(
                line,
                "|...| applies to integer or floating point operands "
                "(1967 p.27)",
            )
        if type_ is Type.BOOLEAN:
            if self.is_1967 and isinstance(e, Neg):
                return Type.BOOLEAN  # the complement (1967 p.27 rule 16)
            raise self.error(
                line,
                "unary - and |...| apply to integer or floating point "
                f"operands ({self.cite('22', '27')})",
            )
        return type_

    def binop(self, e: BinOp, line: int) -> tuple[Type, Shape]:
        lt, ls = self.expr(e.left, line)
        rt, rs = self.expr(e.right, line)
        if (lt is Type.BOOLEAN) != (rt is Type.BOOLEAN):
            raise self.error(
                line,
                "Boolean operands combine only with Boolean operands "
                f"({self.cite('20', '97')})",
            )
        type_ = Type.BOOLEAN if lt is Type.BOOLEAN else self.join(lt, rt)
        shape = self.shape(e.op, ls, rs, line)
        if type_ is Type.BOOLEAN or {ls, rs, shape} != {Shape.SCALAR}:
            self.as_written.add(e)  # not rearranged (p.88-89)
        return type_, shape

    def shape(self, op: str, ls: Shape, rs: Shape, line: int) -> Shape:
        """Return the shape of ``l op r`` (1964 p.20-21 rules 1-5; 1967
        p.23-24 rules 4-6).
        """
        s = Shape.SCALAR
        if ls is s and rs is s:
            return s
        if Shape.ARRAY not in (ls, rs):
            if op in "+-" and ls is rs:
                return ls  # rule 3
            if op == "*":
                if s in (ls, rs):
                    return rs if ls is s else ls  # rule 4
                if ls is Shape.VECTOR and rs is Shape.VECTOR:
                    return s  # the scalar product (rule 3)
                if ls is Shape.MATRIX and rs is Shape.MATRIX:
                    return Shape.MATRIX
                return Shape.VECTOR  # a vector and a matrix
            if self.is_1967 and op == "/" and rs is s:
                return ls  # non-scalar / scalar (1967 p.24 rule 6)
        raise self.error(
            line,
            f"{op} between a {ls.value} and a {rs.value} is not permitted "
            f"({self.cite('20-21', '23-24')})",
        )

    def is_declared(self, key: str) -> bool:
        """Say whether KEY is declared: an external, a declaration in the
        program, or a parameter.  An internal only assigned is not.
        """
        return (
            key in self.sa.externals
            or key in self.declared_order
            or any(p.name == key for p in self.params)
        )

    def power(self, e: Power, line: int) -> tuple[Type, Shape]:
        """``A^B`` (1964 p.21-22 rules 6-7; 1967 p.25-26 rules 8-10)."""
        if (
            self.is_1967
            and isinstance(e.base, Name)
            and self.name_key(e.base.name) == "IL"
            and not self.is_declared("IL")
        ):
            raise refused_1964(line, "IL^k")  # planner's call 56
        rule = f"exponentiation ({self.cite('21', '25')})"
        base, shape = self.expr(e.base, line)
        if self.is_1967 and shape is Shape.MATRIX:
            # A square matrix to an integer power: always a floating
            # point matrix (1967 p.25-26 rule 10).
            if base is Type.COMPLEX:
                raise self.error(
                    line,
                    "a matrix raised to a power is integer or floating "
                    "point (1967 p.25)",
                )
            if self.expr(e.exponent, line) != (Type.INTEGER, Shape.SCALAR):
                raise self.error(
                    line,
                    "a matrix is raised to an integer scalar power "
                    "(1967 p.25)",
                )
            return Type.FLOAT, Shape.MATRIX
        if shape is not Shape.SCALAR:
            raise self.error(line, f"{rule} applies to scalars only")
        exp = self.scalar(e.exponent, line, rule)
        short = isinstance(e.base, Name) and (
            self.symbols[self.resolve(_key(e.base.name))].register
            in _SHORT_LOGICAL
        )
        if short or base is Type.BOOLEAN:
            if exp is not Type.INTEGER:
                raise self.error(
                    line,
                    "a logical operand's exponent is an integer "
                    f"({self.cite('21', '25')})",
                )
            # A constant k is folded, so SL^(10+6) is checked as SL^16.
            k = _integer_constant(e.exponent)
            if (
                short
                and isinstance(e.base, Name)
                and k is not None
                and k not in _LIGHT_BITS
            ):
                raise self.error(
                    line,
                    f"{e.base.name}^{k}: a short logical word has bits "
                    f"1-15 ({self.cite('21 rule 7', '25 rule 9')})",
                )
            return Type.BOOLEAN, Shape.SCALAR
        if exp is Type.BOOLEAN:
            raise self.error(
                line, f"a Boolean exponent ({self.cite('21', '25')})"
            )
        # Rule 8: complex if either operand is (1967 p.25).
        return self.join(base, exp), Shape.SCALAR

    def call(
        self, call: Call, line: int, *, explicit: bool
    ) -> tuple[Type, Shape]:
        key = _key(self.switched.get(id(call), call.name))
        if key == self.own:
            self.own_call(call, line)
        if self.is_1967 and key in COMPLEX_PARTS_1967:
            return self.complex_part(call, line)
        self.not_a_function(key, call.name, line)
        if self.is_1967 and key in ("CMTAK", "CATAK"):
            return self.complex_take(call, key, line, explicit=explicit)
        if self.is_1967 and key in COMPLEX_FORMS_1967:
            return self.complex_routine(call, key, line, explicit=explicit)
        if lib := self.rules.library.get(key):
            return self.library_call(lib, call, line, explicit=explicit)
        sym = self.symbols.get(self.resolve(key))
        if sym is None or not sym.function:
            raise self.error(
                line,
                f"{call.name} is not declared FUNCTION "
                f"({self.cite('30', '37')})",
            )
        self.fast_argument(call.name, call.args, line)
        for a in call.args:
            self.argument(a, line)
        return sym.type, sym.shape

    def not_a_function(self, key: str, name: str, line: int) -> None:
        """Refuse a library name a program may not use (planner's call 79).

        "In the Genie language only function execution may be specified"
        (LIB67 p.18): the routines for special execution are the
        compiler's, and CALL is the Magnetic Tape System's (MT p.8).
        """
        if key == "CALL" and key in self.rules.special:
            raise self.error(
                line,
                "CALL is the Magnetic Tape System's resident program (MT "
                "p.8), not a library function (LIB67 p.18)",
            )
        if key in self.rules.special:
            raise self.error(
                line,
                f"{name} is a library routine for special execution, not a "
                "function (LIB67 p.18)",
            )

    def fast_argument(
        self, name: str, args: Sequence[Expr], line: int
    ) -> None:
        """Check a call of a program of the set whose single parameter is
        a fast register (planner's call 77; reconstruction fast-call).

        The callee "assumes no parameter addressing" (1964 p.76, 1967
        p.83): it reads its register itself, so the argument must be
        that register; a ``Z`` parameter takes anything.
        """
        reg = self.sa.fast_callees.get(_key(name))
        if reg is None or reg == "Z":
            return
        if not (
            len(args) == 1
            and isinstance(args[0], Name)
            and self.name_key(args[0].name) == reg
        ):
            raise self.error(
                line,
                f"{name}'s parameter is the fast register {reg}; pass {reg}"
                f" itself ({self.cite('76', '83')})",
            )

    def library_call(
        self, lib: LibraryFunction, call: Call, line: int, *, explicit: bool
    ) -> tuple[Type, Shape]:
        """Check a library call's arguments (1964 p.14; LIB67).

        In 1964 every library function but VSPACE, MSPACE and CONTROL
        may be used only implicitly (1964 p.14), so ``EXECUTE SIN(X)`` is
        an error (planner's call 72); 1967's execution types are LIB67's.
        INV's result is floating whatever its argument's type, and TRAN's
        has its argument's (call 71).  A complex argument switches the
        call to its complex form (planner's call 110; `complex_form`).
        """
        self.execution(lib, call, line, explicit=explicit)
        if self.is_1967 and self.counted_apart(lib.name, call, line):
            return Type.FLOAT, Shape.SCALAR
        where = "1964 p.14" if not self.is_1967 else "LIB67"
        if len(call.args) != len(lib.args):
            raise self.error(
                line,
                f"{call.name} takes {len(lib.args)} arguments ({where})",
            )
        got = self.arguments(lib, call, line)
        if self.is_1967 and lib.name in TRANSFORM_TYPES_1967:
            self.library_shapes(lib.name, call.name, got, line)
            return self.transform(lib, call, got, line)
        if any(t is Type.COMPLEX for t, _ in got):
            return self.complex_form(lib, call, got, line)
        if lib.name != "CONTR":
            self.library_shapes(lib.name, call.name, got, line)
        if lib.name == "MODUL":
            self.integer_arguments(call, got, line)
        if isinstance(lib.result, Type):
            return lib.result, Shape.SCALAR
        if lib.name == "INV" and not self.is_1967:
            return Type.FLOAT, lib.result
        if lib.name in FLOATING_RESULT_1967 and self.is_1967:
            return Type.FLOAT, lib.result
        return got[0][0], lib.result

    @override
    def execution(
        self, lib: LibraryFunction, call: Call, line: int, *, explicit: bool
    ) -> None:
        """Check that LIB is executed as it may be (1964 p.14; LIB67)."""
        if lib.explicit_only and not explicit:
            raise self.error(
                line,
                f"{call.name} may be used only with EXECUTE "
                f"({self.cite('14', '37')})",
            )
        if explicit and not lib.explicit_only and not self.is_1967:
            raise self.error(
                line, f"{call.name} may be used only implicitly (1964 p.14)"
            )

    def arguments(
        self, lib: LibraryFunction, call: Call, line: int
    ) -> list[tuple[Type, Shape]]:
        """Return the type and shape of each argument of a call of LIB:
        CONTROL's f may be a label, and a Z stands for a vector or matrix
        where LIB takes one (`z_arguments`).
        """
        got = [
            self.control_f(a, line)
            if lib.name == "CONTR" and k == 3
            else self.expr(a, line)
            for k, a in enumerate(call.args)
        ]
        return self.z_arguments(lib, call, got)

    def counted_apart(self, key: str, call: Call, line: int) -> bool:
        """Check the arguments of a 1967 routine whose number of arguments
        varies, SCRIBE's and PRESCRIBE's or `VARIABLE_ARGS_1967`'s, and
        say whether KEY is one.
        """
        if key in _SCRIBES:
            self.scribe(call, line)
            return True
        if key in VARIABLE_ARGS_1967:
            self.variable_args(key, call, line)
            return True
        return False

    @override
    def variable_args(self, key: str, call: Call, line: int) -> None:
        """Check the arguments of MINDEX, MINSERT, MPATCH, MTAKE or ATAKE,
        whose number varies (LIB67 p.113, p.114, p.119, p.125, p.26;
        planner's call 94): their shapes by `VARIABLE_ARGS_1967`; the
        output argument a simple name (LIB67 p.18); MTAKE's and ATAKE's
        N against the count when N is a constant (otherwise the stand-in
        checks it); and ATAKE's one Z, with dimensions on both sides.
        """
        args = call.args
        got = [self.expr(a, line) for a in args]
        text = VARIABLE_ARGS_1967[key]([s for _, s in got])
        if text is not None:
            raise self.error(line, text)
        if any(t is Type.COMPLEX for t, _ in got):
            # Planner's call 110: MTAKE -> CMTAKE, ATAKE -> CATAKE.
            self.complex_form(self.rules.library[key], call, got, line)
        take = key in ("MTAKE", "ATAKE")
        out = args[0] if take else args[-1]
        if not isinstance(out, Name):
            raise self.error(
                line,
                f"{call.name}'s {'first' if take else 'last'} argument is "
                "output, and must be given as a simple name (LIB67 p.18)",
            )
        if not take:
            return
        page = "LIB67 p.125" if key == "MTAKE" else "LIB67 p.26"
        between = len(args) - 2
        n = _integer_constant(args[-1])
        if n is not None and n != between:
            what = (
                f"{between} dimension{'s' if between != 1 else ''} given"
                if key == "MTAKE"
                else f"{between} arguments between A and N"
            )
            raise self.error(line, f"{key}: {what}, N is {n} ({page})")
        if key == "ATAKE":
            zs = [
                k
                for k, a in enumerate(args[1:-1])
                if isinstance(a, Name) and a.name == "Z"
            ]
            if len(zs) != 1 or zs[0] in (0, between - 1):
                raise self.error(
                    line,
                    "ATAKE: one Z, with dimensions before and after it, "
                    f"separates D1 ... Dm from D1 ... Dn ({page})",
                )

    def z_arguments(
        self,
        lib: LibraryFunction,
        call: Call,
        got: list[tuple[Type, Shape]],
    ) -> list[tuple[Type, Shape]]:
        """Return GOT with the shape LIB wants for each ``Z`` where a 1967
        routine takes Z for a vector or matrix, "actually zero on the
        B6-list" (LIB67 p.129-130, p.81; planner's call 92).
        """
        zeros = Z_ARGUMENTS_1967.get(lib.name, frozenset())
        if not self.is_1967 or not zeros:
            return got
        return [
            (t, lib.args[k - 1])
            if k in zeros and isinstance(a, Name) and a.name == "Z"
            else (t, s)
            for k, (a, (t, s)) in enumerate(
                zip(call.args, got, strict=True), 1
            )
        ]

    def integer_arguments(
        self, call: Call, got: Sequence[tuple[Type, Shape]], line: int
    ) -> None:
        """Check that MODUL's arguments are integers, or Z: "where A and
        B are integers" (LIB67 p.118).
        """
        for k, (a, (t, _)) in enumerate(zip(call.args, got, strict=True), 1):
            zero = isinstance(a, Name) and a.name == "Z"
            if t is not Type.INTEGER and not zero:
                raise self.error(
                    line,
                    f"argument {k} of {call.name} must be an integer "
                    "(LIB67 p.118)",
                )

    def own_call(self, call: Call, line: int) -> None:
        """Refuse a call to itself, except from an RSEQ (1967 p.16)."""
        if not self.is_1967:
            raise self.error(
                line, f"{call.name} may not use itself (1964 p.13)"
            )
        if not (isinstance(self.unit, Program) and self.unit.kind == "RSEQ"):
            raise self.error(
                line,
                f"{call.name} may not use itself unless it is .=RSEQ "
                "(1967 p.16)",
            )

    def argument(self, a: Expr, line: int) -> None:
        """Check an argument of a program.  In 1967 a library function
        may be passed by name (planner's call 46), as ``P(SIN)``.

        1967 p.16 lets "a function name, without arguments" be supplied
        as an argument, and counts the library's among the functions
        ("All functions except those in the library must be declared");
        LIB67 p.17 gives a library function of one scalar its argument in
        T7 and its result in U and T7, as a GENIE program takes and gives
        them, so the program executing it need not know which it has.
        """
        if self.is_1967 and isinstance(a, Name):
            key = self.name_key(a.name)
            self.not_a_function(key, a.name, line)
            if key in self.rules.library:
                return
            sym = self.symbols.get(self.resolve(key))
            if sym is not None and sym.function:
                self.use(a.name, line)  # passed, not executed: call 46
                return
        self.expr(a, line)

    def scribe(self, call: Call, line: int) -> None:
        """``SCRIBE(A1,...,AK,F)`` and ``PRESCRIBE(A1,...,AK,F,N,NAME,
        LIMIT)``: F names a FORMAT statement, as PRESCRIBE's NAME may;
        the values are any expressions (1967 p.41).
        """
        key = _key(call.name)
        after = _SCRIBES[key]
        args = call.args
        if len(args) < after:
            raise self.error(
                line,
                f"{call.name} takes at least {after} arguments (1967 p.41)",
            )
        k = len(args) - after
        fmt = args[k]
        if not (
            isinstance(fmt, Name) and self.name_key(fmt.name) in self.formats
        ):
            raise self.error(
                line,
                f"argument {k + 1} of {call.name} must name a FORMAT "
                "statement (1967 p.41)",
            )
        for a in args[:k]:
            self.expr(a, line)
        if key == "PRESC":
            n, name, limit = args[k + 1 :]
            for count in (n, limit):
                if self.expr(count, line) != (Type.INTEGER, Shape.SCALAR):
                    raise self.error(
                        line,
                        f"{call.name}'s N and LIMIT are integer scalars "
                        "(1967 p.41)",
                    )
            if (
                not (
                    isinstance(name, Name)
                    and self.name_key(name.name) in self.formats
                )
                and self.expr(name, line)[1] is not Shape.VECTOR
            ):
                raise self.error(
                    line,
                    f"{call.name}'s NAME is a FORMAT or a vector of BCD "
                    "(1967 p.41)",
                )

    def control_f(self, e: Expr, line: int) -> tuple[Type, Shape]:
        """Type CONTROL's f, which may be a label.

        1964 p.36 passes MESS1, the label of BCD text, as
        ``CONTROL(2,+4010,0,MESS1)``.
        """
        if isinstance(e, Name) and self.use(e.name, line).storage is (
            Storage.LABEL
        ):
            return Type.INTEGER, Shape.SCALAR
        return self.expr(e, line)

    @override
    def library_shapes(
        self,
        key: str,
        name: str,
        got: Sequence[tuple[Type, Shape]],
        line: int,
    ) -> None:
        """Check library arguments' shapes as 1964 p.14 gives them.

        ROW also takes a vector: NEWTN applies ROW to a vector (1964
        p.72), and ROW is LENGTH's routine (*210, p.14 and p.54).  In 1967
        VSPACE and MSPACE also make an ARRAY (planner's call 47).
        """
        want = self.rules.library[key].args
        for k, (w, (_, s)) in enumerate(zip(want, got, strict=True), 1):
            allowed = {w}
            if key == "ROW" and not self.is_1967:
                allowed.add(Shape.VECTOR)
            if key in ("VSPAC", "MSPAC") and k == 1 and self.is_1967:
                allowed.add(Shape.ARRAY)
            if s not in allowed:
                what = " or ".join(sorted(x.value for x in allowed))
                where = "1964 p.14" if not self.is_1967 else "LIB67"
                raise self.error(
                    line,
                    f"argument {k} of {name} must be a {what} ({where})",
                )

    def io_1967(self, st: Io, name: str, sym: Symbol) -> None:
        """Check a 1967 list item: a scalar other than a fast register, a
        standard vector or matrix, or a function (1967 p.38).
        """
        if sym.storage is Storage.LABEL:
            raise self.error(
                st.line, f"{st.verb} {name}: not a variable (1967 p.38)"
            )
        if sym.function and st.verb not in ("PUNCH", "READ"):
            raise self.error(
                st.line,
                f"{st.verb} {name}: {name} is a function; {st.verb} takes "
                f"scalars, vectors and matrices ({_FUNCTION_IO[st.verb]})",
            )  # planner's call 78
        if sym.storage is Storage.REGISTER:
            raise self.error(
                st.line,
                f"{st.verb} {name}: fast registers may not be listed "
                "(1967 p.38)",
            )
        if sym.shape is Shape.ARRAY:
            raise self.error(
                st.line,
                f"{st.verb} {name}: an array; a list holds scalars and "
                "standard vectors and matrices (1967 p.38)",
            )
        if st.verb == "DISPLAY" and sym.shape is not Shape.SCALAR:
            raise self.error(
                st.line,
                f"DISPLAY {name}: not a scalar; non-scalars may not be "
                "displayed (1967 p.40)",
            )
        if st.verb == "DPUNCH" and sym.storage is not Storage.EXTERNAL:
            raise self.error(
                st.line,
                f"DPUNCH {name}: DPUNCH applies only to external variables "
                "(1967 p.41)",
            )

    def display_lines(self, st: Io, syms: Sequence[Symbol]) -> None:
        """Refuse a DISPLAY list needing more than eight lines of the
        scope, a complex scalar taking two (1967 p.40; planner's call
        128).
        """
        lines = sum(2 if s.type is Type.COMPLEX else 1 for s in syms)
        if lines > DISPLAY_LINES:
            raise self.error(
                st.line,
                f"DISPLAY: {lines} lines; as many as {DISPLAY_LINES} are "
                "displayed by a single command (1967 p.40)",
            )

    def io_copies(self, body: Sequence[Stmt]) -> list[Symbol]:
        """Return an RSEQ's private words that BODY's I/O lists name, in
        order of first use (planner's call 78): its internal scalars and
        a single scalar parameter, which is stored at a private word
        (1967 p.85).
        """
        if not (isinstance(self.unit, Program) and self.unit.kind == "RSEQ"):
            return []
        single = ""
        if parameter_words(self.params) == 1 and not self.params[0].register:
            if self.params[0].shape is Shape.SCALAR:
                single = self.params[0].name
        out: dict[str, Symbol] = {}
        for st in body:
            for name in st.names if isinstance(st, Io) else ():
                sym = self.symbols[self.name_key(name)]
                if sym.storage is Storage.INTERNAL or sym.name == single:
                    out.setdefault(sym.name, sym)
        return list(out.values())

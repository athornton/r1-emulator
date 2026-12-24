"""The 1964 GENIE code generator: one program's AP1 text.

`generate` writes a program as AP1 (``NAME ORG`` ... ``END``) in the
templates of the 1964 notes (*Notes on the Genie compiler*, appendix
"Genie coding conventions", 1964 p.76-89) and the compile listings that
survive: REMND (p.62), SUBR (p.63-65) and POLY (SP64 p.99).

Layout (planner's call 3): the ←BGIN sequence, the code, the END
sequence; then constants and internal scalars in order of first use;
then the reference words, one block, in the p.50 AP1 form
``NAME BCD NAME  0000`` (``A000`` sets the ``*`` bit, for a function or a
non-scalar).

Expressions (p.83-89, read against the listings):

- Formulae are rearranged first (`rearrange_in`, p.88-89).
- A scalar mentioned two or more times on the right side of an equation
  is loaded into T6, T5, T4 before the formula (p.87, "storage of scalars
  mentioned two or more times in one equation"); REMND's B goes to T6 and
  A to T5, so the right-most is taken first.  Temporaries take the other
  T registers from T4 up (REMND's T4, POLY's T4 beside Q in T6), then the
  B6-list (p.79-80).  Fast registers the command names are not used.
- ``l op r``: with r simple, l then ``op r``; with l simple, r then
  ``op l``, or the reverse operation (BSF, VDF; SUBR word 74's
  ``16700 ←ONEF``) when op does not commute; otherwise l, saved to a
  temporary, then r, then the reverse operation on the temporary.  A
  negated l is saved without its sign, which goes on the operand
  (REMND's ``FAD -T4``).
- The first load of a formula with operations is ``21740`` (CLA with
  OP3 = 4), as every such load in the SUBR and POLY listings; a formula
  that is one operand is loaded with CLA (SUBR word 53, ``j=1``).  A load
  of T4-T7 folds into the next order's SETU (REMND words 6 and 11).
- Floating division clears R first (``12700``, REMND word 6).

Choices where the manual is silent (each is also noted where it is made):

- Integer arithmetic uses ADD, SUB, IMP and IDV (their reverses BUS and
  VDI); the manual gives no integer templates.  ``LDR @Z`` clears R
  before IDV and VDI, which move R (exponent field included) into U.
- A float raised to a constant integer 1-7 is multiplied out (p.84, SP64
  p.99 words 40-41 and 47-50); every other power calls *215 (integer to
  integer) or *216, with the exponent in R and the base in U (p.55).
- A program with no parameters gets the k=1 scalar frame without the
  store to ←T7ST.
- A single parameter that is a fast register (T4-T6, B3-B5) is the
  "fast" case of p.77; uses of it in the program are the register.  A
  call of such a program passes the register (planner's call 77;
  `Generator.call`), checked when the callee is in the same compile; a
  call from another file passes T7 unchecked.
- Calls: one argument that is a name or number is loaded with
  ``CLA x,U->T7`` (SUBR word 4); one computed argument goes to T7 by the
  TSR's AUX (REMND word 7).  Several arguments are pushed as SUBR words
  47-50 and 56-61 push them: ``CLA+2 PF+k-1,B6+1`` for a parameter,
  ``Z BAU+2 @NAME,B6+1`` for an internal or named constant,
  ``CLA+2 REF,B6+1`` for an external, and ``STO ←Pn,I->B1`` then
  ``B1 BNA+2 @Z,B6+1`` for anything else (p.80-81); a computed vector
  or matrix is left at ←Pn and pushed as ``*←Pn``
  (`nonscalar.NonScalarWalk.push`).  ←Pn are numbered through the
  program, never reused.
- Integer arguments of SIN ... COT and FIX are floated; other arguments
  are passed as they are.
- A store into B1-B5 whose last order has its AUX in use is
  ``CLA U,U->Bi``.

Commands (1964 p.24-30, p.84-87; SP64 p.99):

- Booleans and ``SL^k``/``IL^k`` are the p.84-85 templates.  The shift
  of ``SL^k`` is the listing's 45015 (LRS) where p.85 reads LUR.
- A jump is the SP64 p.99 template (words 4-32).  Transfers inside one
  command are CC-relative, as in the listing.
- A conditional equation is SUBR words 146-173 (1964 p.64-65): the
  scalars named twice or more in it are loaded first, each case leaves
  its value in U, and one store follows.  A conditional EXECUTE is
  coded case by case as the jump is (our choice).
- FOR and REPEAT are the p.86-87 templates, as SUBR words 141-145 and
  174-176 have them; computed increments and final values are kept in
  ←INCk and ←FINk after END, not in the code as p.86 has them (our
  choice).
- A relation is decided by the tests of L-R (`codegen._REL_TESTS`, our choice
  from before the notes were to hand; SUBR's listing tests with
  ``IF(...)SKP`` of the other side, words 105, 153 and 162).
- AP2 lines (p.35) are translated by `asm.ap2_line`; a LET operation
  code they use becomes an EQU after ORG.  NUMBERS and BCD words go
  where written (p.35-36).

Vectors and matrices (1964 p.81-83; SUBR, p.63-65):

- A scalar may be subscripted (p.22 rule 9): its word is the indirect
  word, as a codeword is a vector's (`Generator1964.scalar_codeword`).
- Subscripts go into B1 ... B5 by p.81's procedure.  An index that is
  a name or number is loaded with ``21740 J,U->B1`` in a formula and with
  CLA for a store (SUBR words 55, 76); an element is then addressed
  through the codeword, ``*PF+k`` or ``*REF`` (words 56, 100).  A
  stored element's value waits on the B6-list while the indices are
  loaded (words 75-100), except a value of one operand, loaded after
  them, and 0, stored as Z (word 114).
- A non-scalar is passed by its ``*`` codeword address: its parameter
  word or its reference word.  The scalar product of two vectors is
  ``CLA V1,U->B1``, ``CLA V2,U->B2``, ``TSR *223`` (words 24-30).
- A non-scalar equation copies a named operand to U* with *220, scales
  it with *226 if a scalar multiplies it (planner's call 10; words
  31-36), and ends with the store template of p.83 (words 37-44).
- Other vector and matrix arithmetic is `nonscalar.NonScalarWalk`'s walk
  (planner's calls 67-70): ``+ - *`` of two non-scalars call *221, *222
  and *223 (p.55) with B1 or B2 null for an operand in U*; a scalar
  times a computed non-scalar is *226 on U*; a named integer operand of
  a floating result is copied to U* with *220 and floated there by
  *231 (p.56), never floated in place (call 68).  The forms milestone 1
  compiled keep their code.
- INV and TRAN (*224, *225) take the argument's ``*`` codeword address
  in T7 (p.80), a formula's computed into U* and passed as ``@240``,
  and leave the result in U* (p.78; planner's call 71), as a program
  with a vector or matrix result does (call 74).
"""

from __future__ import annotations

from typing import override

from ..asm import ap2_name
from .analyse import ProgramInfo, Symbol, rearrange_in
from .codegen import mentions, name_order_fields
from .dialect import Dialect, GenieError
from .emit import pf
from .library import Shape, Type
from .nodes import BinOp, Call, Expr, Io, Name, Num, Power, Sub
from .nonscalar import NonScalarWalk
from .rules import RULES_1964

__all__ = ["Generator1964", "generate", "name_order_fields"]

_SAVE = 0o136  # SAVE, p.77
_UNSAVE = 0o137  # UNSAVE, p.77
_INT_POWER, _FLOAT_POWER = 0o215, 0o216  # p.55
_IO = 0o212  # the I/O program, p.54
_STEX = 0o135  # STEX, once activated (p.82-83; SP64 p.40)
_COPY, _ADD, _SUBTRACT, _MULTIPLY = 0o220, 0o221, 0o222, 0o223  # p.55
_SCALE, _FLOAT = 0o226, 0o231  # p.55-56
_ROUTINES = {
    "int^int": _INT_POWER,
    "float^float": _FLOAT_POWER,
    "copy": _COPY,
    "scalar product": _MULTIPLY,
    "add": _ADD,
    "subtract": _SUBTRACT,
    "multiply": _MULTIPLY,
    "float": _FLOAT,
    "scale": _SCALE,
    "io": _IO,
    "stex": _STEX,
    "save": _SAVE,
    "unsave": _UNSAVE,
}
_IO_OPS = {"DATA": 1, "PRINT": 2, "PUNCH": 3, "READ": 4}  # (B1), p.54
_DATA_MATRICES = 5  # (B1): DATA of matrices, our choice (see `io`)
_FLOATED_ARGS = frozenset(
    {"SIN", "COS", "SQR", "EXP", "LOG", "ATAN", "TAN", "COT", "FIX"}
)


class Generator1964(NonScalarWalk):
    """The code of one 1964 GENIE program (1964 p.76-89)."""

    rules = RULES_1964
    library = RULES_1964.library
    fast_parameters = RULES_1964.fast_parameters
    floated_args = _FLOATED_ARGS
    accumulator = RULES_1964.accumulator  # U* (p.82)
    multiplied_powers = frozenset({Type.FLOAT})  # p.84

    @override
    def frame(self) -> None:
        """Choose p.77's frame: fast, ←T7ST, or parameters through PF."""
        self.standard_frame()

    @override
    def parameter_operand(self, sym: Symbol) -> str:
        """Parameter k through its word on the B6-list, ``*PF+d(k-1)``."""
        return "*" + self.parameter_word_operand(sym)

    @override
    def parameter_word_operand(self, sym: Symbol) -> str:
        """Parameter k's word on the B6-list, ``PF+d(k-1)`` (p.77)."""
        return pf(sym.param_index)

    @override
    def single_parameter_label(self, sym: Symbol) -> str:
        """Store a single scalar parameter at ←T7ST (REMND word 2)."""
        return "←T7ST"

    @override
    def scalar_codeword(self, sym: Symbol) -> str:
        """Return the operand of a subscripted scalar, ``S_(i,j)``, its
        indices already in B1 ... Bn.

        1964 p.22 rule 9: "any operand may be subscripted by as many as
        five integer operands ... The operand which is subscripted will
        be indirectly addressed after the integer subscripts are loaded
        into B1, ..., B5 from left to right"; p.81: "any variable may be
        subscripted", a subscripted variable being, "in the sense of
        SPIREL", an array, addressed through its codeword.

        RECONSTRUCTION scalar-subscript-1964: the order that reaches a
        subscripted scalar's element. Evidence: 1964 p.22 rule 9 and p.81
        above; BMO VII-5: an indirect word's own BM bits and ``*`` bit go
        on forming the address. No page shows the code for any kind of
        storage. Ours: the scalar's word is the indirect word, as a
        codeword is a vector's: ``*S`` for a scalar with an address of
        its own (an internal, a LET constant, a single stored parameter
        at ←T7ST, T4-T7, SL and IL, or a preloaded T register); one
        reached through a word of its own (an external's reference word,
        a parameter's word on the B6-list), held in a B register, or a
        label's address, is copied to ←SUB after the indices are loaded,
        with nothing between the copy and its use, and reached as
        ``*←SUB``.  No bound is checked (none is named on p.22 or p.81).
        """
        text = self.value(sym)
        if not text.startswith(("*", "@")):
            return "*" + text
        self.emit("CLA", text)
        self.emit("STO", self.scratch("←SUB"))
        return "*←SUB"

    @override
    def routine(self, key: str) -> str:
        """Call the fixed codewords of p.55 and SPIREL, by key or name."""
        lib = self.library.get(key)
        number = lib.codeword if lib is not None else _ROUTINES[key]
        return f"@*{number:o}"

    @override
    def call_target(self, c: Call) -> str:
        """Call a library function by its fixed codeword, and a program
        by its reference word (``@*REF``, p.80) or its LET codeword.

        A vector or matrix result, INV's and TRAN's (*224, *225) or a
        program's, is left in U* (p.78; planner's calls 71 and 74), so it
        is generated only where `accumulate` wants it there.
        """
        key = ap2_name(c.name)
        accumulate = self.accumulating()
        lib = self.library.get(key)
        if lib is not None:
            if isinstance(lib.result, Shape) and not (
                lib.explicit_only or accumulate
            ):
                raise AssertionError(c)  # analysis types it a non-scalar
            return self.routine(key)
        sym = self.symbol(c.name)
        if sym.shape is not Shape.SCALAR and not accumulate:
            raise AssertionError(c)  # EXECUTE accumulates it (`command`)
        if sym.fixed is not None:
            return f"@*{sym.fixed:o}"
        return "@*" + self.ref(sym)

    @override
    def single(self, arg: Expr, key: str, target: str) -> None:
        """Pass a vector or matrix formula to a library function, such as
        ``INV(A+B)``'s, by computing it into U* and passing ``@240``,
        U*'s codeword address (p.80, p.82; planner's call 71); the rest,
        a program's computed argument too, as `NonScalarWalk.single`.
        """
        if (
            key in self.library
            and not isinstance(arg, Name)
            and self.shape_of(arg) is not Shape.SCALAR
        ):
            self.accumulate(rearrange_in(self.info, arg), self.type_of(arg))
            self.emit("CLA", f"@{self.accumulator:o}", "U->T7")
            self.tsr(target)
            return
        super().single(arg, key, target)

    @override
    def type_of(self, e: Expr) -> Type:
        """Return E's type; TRAN's result has its argument's (1964 p.14:
        the transpose of A; planner's call 71), INV's is floating.
        """
        if isinstance(e, Call) and ap2_name(e.name) == "TRAN" and e.args:
            return self.type_of(e.args[0])
        return super().type_of(e)

    # -------------------------------------------------------- non-scalars

    @override
    def scalar(self, sym: Symbol) -> None:
        """Check that analysis left no vector or matrix as a scalar."""
        if sym.shape is not Shape.SCALAR:
            raise AssertionError(sym.name)

    @override
    def scalar_product(self, e: BinOp) -> None:
        """Code an operation with a non-scalar operand in a formula.

        ``V1 * V2`` of two named vectors is milestone 1's ``CLA
        V1,U->B1``, ``CLA V2,U->B2``, ``TSR *223``, the result in U (SUBR
        words 24-30), whatever their types (planner's call 68); the rest
        is `nonscalar_binop`.
        """
        left, right = self.nonscalar(e.left), self.nonscalar(e.right)
        if (
            e.op == "*"
            and left is not None
            and right is not None
            and left.shape is right.shape is Shape.VECTOR
        ):
            self.to_b(left, "B1")
            self.to_b(right, "B2")
            self.tsr(self.routine("scalar product"))
            return
        self.nonscalar_binop(e)

    @override
    def nonscalar_assign(self, target: Symbol | Sub, value: Expr) -> None:
        """Code a vector or matrix equation: `make_accumulator`, then
        `store_nonscalar`.
        """
        self.make_accumulator(target, value)
        self.store_nonscalar(target)

    @override
    def make_accumulator(self, target: Symbol | Sub, value: Expr) -> None:
        """Leave the value of a vector or matrix equation in U*, for
        `store_nonscalar` to store by the template of p.83 (words 37-44).

        The forms milestone 1 compiled keep their code: a named operand
        is copied to U* (*220, p.83), since *226 consumes its operand
        (planner's call 10; SUBR words 31-33); a named operand times a
        scalar is copied, then ``LDR`` the scalar and ``R TSR *226``
        (words 34-36), or the scalar computed into U.  Every other value
        is `accumulate`'s.  A call's result, INV's, TRAN's or a
        program's, is stored as it comes, as a named copy is: ``T =
        TRAN(K)`` keeps K's integers (planner's call 71).
        """
        value = rearrange_in(self.info, value)
        if (sym := self.nonscalar(value)) is not None:
            self.copy_to_accumulator(sym)
        elif (named := self.named_times_scalar(value)) is not None:
            sym, scalar = named
            self.copy_to_accumulator(sym)
            self.scale(scalar)
        elif isinstance(value, Call):
            self.accumulate(value, self.type_of(value))
        else:
            self.accumulate(value, self.held_type(target))

    @override
    def store_nonscalar(self, target: Symbol | Sub) -> None:
        """Store U* in TARGET by the template of p.83.  A non-scalar
        RESULT is left in U* (p.78), not stored: the caller takes it from
        there (planner's call 74).
        """
        if isinstance(target, Sub) or target.fixed != self.accumulator:
            super().store_nonscalar(target)

    def named_times_scalar(self, value: Expr) -> tuple[Symbol, Expr] | None:
        """Return the named non-scalar and the scalar of VALUE if it is
        their product, the scalar mentioning no non-scalar: milestone 1's
        ``W = 2.0 V``.
        """
        if not isinstance(value, BinOp) or value.op != "*":
            return None
        left, right = self.nonscalar(value.left), self.nonscalar(value.right)
        if (left is None) == (right is None):
            return None
        scalar = value.right if left is not None else value.left
        sym = left or right
        if sym is None or mentions(scalar, self.nonscalar):
            return None
        if self.shape_of(scalar) is not Shape.SCALAR:
            return None
        return sym, scalar

    @override
    def float_operand(self, sym: Symbol) -> None:
        """Float a named integer non-scalar in U*: copied there by *220,
        then floated in place by ``Z TSR *231,U->B1`` (p.56, p.82).  *231
        is never aimed at the named operand, which would turn the user's
        integers into floats (planner's call 68).
        """
        self.copy_to_accumulator(sym)
        self.tsr(self.routine("float"), "U->B1", setu="Z")

    @override
    def scaled(
        self, nonscalar: Expr, scalar: Expr, key: str, want: Type
    ) -> None:
        """Code a scalar times a non-scalar inside a formula: *226
        (p.55), which multiplies by a floating scalar (planner's call 69).

        A named non-scalar with a scalar that mentions no non-scalar is
        copied and scaled as milestone 1 does (`scale`).  Otherwise a
        computed scalar is computed first and kept in a temporary, the
        non-scalar is made in U*, B1 is cleared (*226 of U*), and the
        scalar comes back to U by the TSR's SETU or from the B6-list.
        """
        del key  # 1964 has no non-scalar division (analysis refuses it)
        named = self.nonscalar(nonscalar)
        if named is not None and not mentions(scalar, self.nonscalar):
            self.copy_to_accumulator(named)
            self.scale(scalar)
            return
        text = self.operand(scalar, Type.FLOAT)
        temp = ""
        if text is None:
            self.gen(rearrange_in(self.info, scalar), Type.FLOAT, top=True)
            temp = self.save()
        self.accumulate(nonscalar, want)
        self.emit("SB1", "@Z")
        if text is not None:
            self.emit("LDR", text)
            self.tsr(self.routine("scale"), setu="R")
        elif temp == "B6":
            self.emit("CLA", "B6-1", "B6-1")
            self.tsr(self.routine("scale"))
        else:
            self.tsr(self.routine("scale"), setu=temp)
            self.free.append(temp)
            self.free.sort()

    @override
    def copy_to_accumulator(self, sym: Symbol) -> None:
        """Copy a named non-scalar to U* (p.83: CLA A,U->B2; Z TSR *220)."""
        self.to_b(sym, "B2")
        self.tsr(self.routine("copy"), "U->B1", setu="Z")

    @override
    def scale(self, scalar: Expr) -> None:
        """U* times a floating scalar: *226 with the scalar in U and B1
        null (SUBR words 34-35).  A computed scalar may have used B1, so
        B1 is cleared after it.
        """
        text = self.operand(scalar, Type.FLOAT)
        if text is not None:
            self.emit("LDR", text)
            self.tsr(self.routine("scale"), setu="R")
            return
        self.gen(rearrange_in(self.info, scalar), Type.FLOAT, top=True)
        self.emit("SB1", "@Z")
        self.tsr(self.routine("scale"))

    @override
    def light(self, power: Power, line: int) -> None:
        """``SL^k`` or ``IL^k`` (p.85; SP64 p.99 words 4-6).

        The listing's shift is 45015, LRS (p.85 says LUR, 45010); the
        listing's order is used, for both a constant and a variable k.
        """
        match power:
            case Power(base=Name(name=n), exponent=k):
                reg = self.symbol(n).register
            case _:  # pragma: no cover - `logical` checked the base
                raise AssertionError(power)
        if isinstance(k, Num) and k.kind == "int":
            self.emit("CLA", reg)
            self.emit("LRS", f"@d{15 - int(k.value)}")
        else:
            self.gen(k, Type.INTEGER, top=True)
            self.emit("BUS", "@d15", "U->R")
            self.emit("CLA", reg)
            self.emit("LRS", "*R")
        self.emit("ORU", "@77776")

    @override
    def boolean_apply(self, op: str, right: str, aux: str = "") -> None:
        """``+ * - /`` of Booleans: ORU, AND, SYD, SYS (p.84-85)."""
        match op:
            case "+":
                self.emit("ORU", right, aux)
            case "*":
                self.emit("AND", right, aux)
            case "-":
                self.emit("SYD", right, aux)
                self.emit("ORU", "@77776")
            case _:
                self.emit("SYS", right, aux)
                self.emit("AND", "@77777")

    # -------------------------------------------------------- I/O

    @override
    def io(self, st: Io) -> None:
        """Code DATA, PRINT, PUNCH or READ (1964 p.31-33; p.65 words 200-206).

        ``SB1 @op`` and ``TRA @*212``, then a parameter word for each
        name, then a null word (`Generator.io_calls`).  A parameter word
        has no room for a shape (planner's call 8), so DATA of a matrix,
        which reads m, n and the rows (p.31-32), is a call of its own with
        ``SB1 @5`` (our choice).
        """
        self.io_calls(
            st,
            _IO_OPS[st.verb],
            _DATA_MATRICES if st.verb == "DATA" else None,
        )

    # -------------------------------------------------------- the frame

    @override
    def prologue(self) -> None:
        """Emit the ←BGIN sequence (p.77; REMND words 1-3)."""
        self.standard_prologue()

    @override
    def epilogue(self) -> None:
        """Emit the END sequence (p.77; REMND words 13-15)."""
        self.standard_epilogue()

    @override
    def layout(self) -> tuple[list[str], list[str]]:
        """Nothing before word 1; after the code, constants and internal
        scalars in order of first use, then the reference words, one
        block, in the p.50 form (planner's call 3).
        """
        after = [f"{label} {data}" for label, data in self.storage.items()]
        for label, star in self.refs.items():
            after.append(f"{label} BCD {label:<5}{'A000' if star else '0000'}")
        return [], after


def generate(info: ProgramInfo, dialect: Dialect) -> str:
    """Return the AP1 text of one analysed program, ``NAME ORG`` ... ``END``.

    Raises
    ------
    GenieError
        For a construct not generated yet, ``"not implemented yet:
        <what>"``; for 1967 GENIE, which `compiler.generate_program`
        generates.
    """
    if dialect is not Dialect.GENIE_1964:
        msg = "codegen64 generates 1964 GENIE; use compiler.generate_program"
        raise GenieError(0, msg)
    return Generator1964(info).program().ap1

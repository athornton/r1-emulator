"""The 1967 GENIE code generator's vectors, matrices and ARRAYs.

`NonScalar1967` is the mixin of `codegen67.Generator1967` that codes
non-scalar values (1967 p.87, p.94-97; LIB67).

Vectors and matrices (1967 p.87, p.94-97; LIB67): a value is made in
U* and stored by p.95's template (planner's call 57).  A named one is
copied by MCOPY; ``+ - *`` of two non-scalars are MADD, MSUB and MMPY,
with B1 or B2 null for an operand computed into U* (PFIT words
217-223); a scalar times a non-scalar, or a non-scalar over a scalar,
is SMMPY or SMDIV with the scalar in U, a computed one kept in a
temporary and brought back by the TSR's SETU (PFIT words 264-276).
An integer non-scalar in a floating result is floated by MFLT (p.97).
An ARRAY's element is stored by the template aimed at its codeword and
read at two levels (planner's call 47); VSPACE and MSPACE of an ARRAY
first mark its codeword with the a-bit, our choice, since the routine
cannot tell an ARRAY from its arguments (`matrices`).

When both operands are formulas, the left is kept in a non-scalar
temporary on the B6-list (p.29, p.94-95; `push_accumulator`) and freed
when the operation is done.

A matrix to an integer power is MPOWE's (LIB67 p.121; PFIT words
271-273).
"""

from __future__ import annotations

from typing import override

from ..asm import ap2_name
from .analyse import Symbol, rearrange_in
from .codegen import Generator
from .library import Shape, Type
from .nodes import (
    Abs,
    ArrayRef,
    BinOp,
    Call,
    Equation,
    Expr,
    Name,
    Neg,
    Power,
    Sub,
)

__all__ = ["NonScalar1967"]

_STAR = 1 << 23  # the * bit of an indirect word (bit 31)


def _minus(n: int) -> str:
    """Return ``@`` and the 15-bit ones' complement of N: -N as an
    address (1967 p.86's ``[-i]``).
    """
    return f"@{0o77777 - n:o}"


class NonScalar1967(Generator):
    """The vectors, matrices and ARRAYs of `codegen67.Generator1967`."""

    into_accumulator: bool
    """The next call's non-scalar result goes to U* and is stored."""

    @override
    def scalar(self, sym: Symbol) -> None:
        """Refuse a vector or matrix as a scalar operand, as 1964 GENIE
        does; analysis leaves none for 1967 GENIE.
        """
        if sym.shape is not Shape.SCALAR:
            self.not_yet("vector and matrix operations")

    @override
    def copy_to_accumulator(self, sym: Symbol) -> None:
        """Copy a named non-scalar to U* by MCOPY: ``CLA A,U->B2``, ``Z
        TSR *MCOPY,U->B1`` (1967 p.95).
        """
        self.to_b(sym, "B2")
        self.tsr(self.routine("copy"), "U->B1", setu="Z")

    @override
    def nonscalar_assign(self, target: Symbol, value: Expr) -> None:
        """Code a vector or matrix equation: the value to U*, then stored
        by the inline template of p.95 (planner's call 57).
        """
        self.accumulate(rearrange_in(self.info, value), target.type)
        self.store_accumulator(target)

    @override
    def equation(self, eq: Equation) -> None:
        """Store an ARRAY's element as a non-scalar (planner's call 47);
        the rest as `Generator.equation`.
        """
        target = eq.target
        if isinstance(target, Sub) and self.is_array(target.base):
            sym = self.symbol(target.base)
            self.accumulate(rearrange_in(self.info, eq.value), sym.type)
            self.element_codeword(target, "B1")
            self.store_accumulator_at_b1()
            return
        super().equation(eq)

    def accumulate(self, e: Expr, want: Type) -> None:
        """Leave the vector or matrix E in U* (1967 p.87, p.94-97).

        A named one is copied by MCOPY (``CLA A,U->B2``, ``Z TSR
        *MCOPY,U->B1``, p.95), or floated into U* by MFLT when WANT is
        FLOAT and it is integer (p.97); a call leaves its result in U*
        (p.87; PFIT words 113-123); an ARRAY's element is copied by
        MCOPY from its codeword (planner's call 47); arithmetic is
        `nonscalar_binop`.  An integer result wanted floating is floated
        in U* by MFLT with B1 null.
        """
        match e:
            case Name() if (sym := self.nonscalar(e)) is not None:
                if want is Type.FLOAT and sym.type is Type.INTEGER:
                    self.to_b(sym, "B1")
                    self.tsr(self.routine("MFLT"))
                else:
                    self.copy_to_accumulator(sym)
                return
            case Call():
                self.into_accumulator = True
                self.call(e)
            case Sub() if self.is_array(e.base):
                self.element_codeword(e, "B2")
                self.tsr(self.routine("copy"), "U->B1", setu="Z")
            case BinOp():
                self.nonscalar_binop(e)
            case Power():
                self.matrix_power(e)
            case _:
                self.not_yet("this vector or matrix expression")
        if want is Type.FLOAT and self.type_of(e) is Type.INTEGER:
            self.tsr(self.routine("MFLT"), "U->B1", setu="Z")

    def matrix_power(self, e: Power) -> None:
        """``M^k``, a matrix to an integer power: MPOWE with the power in
        R and the matrix's codeword address in U (LIB67 p.121).  PFIT's
        ``SIGMA^(-1)`` is ``LDR -@1``, ``CLA PF+7``, ``TSR *MPOWE``
        (1967 p.64 words 271-273).  A computed matrix is made in U*
        first and U is null at the call (``Z TSR *MPOWE``: "If (U) null
        on entry, the input matrix is taken as *10"); a computed power
        is brought from U to R by ``LDR U``.  An integer matrix is
        floated first, as MPOWE takes a floating one (p.121).
        """
        base = self.direct(e.base, Type.FLOAT)
        if base is None:
            self.accumulate(e.base, Type.FLOAT)
        if (power := self.operand(e.exponent, Type.INTEGER)) is not None:
            self.emit("LDR", power)
        else:
            self.gen(rearrange_in(self.info, e.exponent), Type.INTEGER)
            self.emit("LDR", "U")
        if base is None:
            self.tsr(self.routine("MPOWE"), setu="Z")
        else:
            self.emit("CLA", self.representation(base))
            self.tsr(self.routine("MPOWE"))

    @override
    def scalar_product(self, e: BinOp) -> None:
        """Code the scalar product of two vectors: MMPY, the result in U."""
        self.nonscalar_binop(e)

    def nonscalar_binop(self, e: BinOp) -> None:
        """Code ``+ - * /`` with a vector or matrix operand (1967 p.23-24,
        p.97; LIB67): MADD, MSUB and MMPY of two non-scalars, SMMPY of a
        scalar and a non-scalar, SMDIV of a non-scalar by a scalar.  The
        result is in U*, or in U for two vectors' scalar product.
        Integer operands of a floating result are floated (p.97): a
        non-scalar by MFLT, a scalar as in a formula.
        """
        want = self.type_of(e)
        left, right = e.left, e.right
        if self.shape_of(left) is Shape.SCALAR:
            self.scaled(right, left, "SMMPY", want)
        elif self.shape_of(right) is Shape.SCALAR:
            self.scaled(left, right, "SMDIV" if e.op == "/" else "SMMPY", want)
        else:
            routines = {"+": "MADD", "-": "MSUB", "*": "MMPY"}
            self.pair(left, right, routines[e.op], want)

    def pair(self, left: Expr, right: Expr, key: str, want: Type) -> None:
        """Two non-scalar operands: their codeword addresses in B1 and B2,
        B1 or B2 null for the one computed into U* (PFIT words 217-223:
        ``CLA PF+3,U->B2``, ``Z TSR *MMPY,U->B1``).  When both are
        computed, the left is kept in a temporary on the B6-list while
        the right is computed (1967 p.29), and freed after.
        """
        named = (self.direct(left, want), self.direct(right, want))
        match named:
            case (Symbol() as a, Symbol() as b):
                self.to_b(a, "B1")
                self.to_b(b, "B2")
                self.tsr(self.routine(key))
            case (None, Symbol() as b):
                self.accumulate(left, want)
                self.to_b(b, "B2")
                self.tsr(self.routine(key), "U->B1", setu="Z")
            case (Symbol() as a, None):
                self.accumulate(right, want)
                self.to_b(a, "B1")
                self.tsr(self.routine(key), "U->B2", setu="Z")
            case _:
                self.accumulate(left, want)
                self.push_accumulator()
                self.accumulate(right, want)
                self.emit("CLA", "@B6-1", "U->B1")
                self.tsr(self.routine(key), "U->B2", setu="Z")
                dot = key == "MMPY" and all(
                    self.shape_of(x) is Shape.VECTOR for x in (left, right)
                )
                self.pop_temporary(keep_u=dot)

    def push_accumulator(self) -> None:
        """Save U* in a non-scalar temporary on the B6-list (1967 p.29,
        p.94-95): p.95's store template with B the word at (B6), less
        STEX's free ("not on B6-list"), then B6 moved past it.

        ``CLA @B6,U->B1``, ``Z LDR-> 10,R->B2``, ``R STO @B1``, ``B1
        RPA,WTG B2``, ``AB6 @1``.  The manual shows no code for the
        temporary; this is the template as p.95 gives it, our choice.
        """
        self.emit("CLA", "@B6", "U->B1")
        self.move_accumulator_to_b1()
        self.emit("AB6", "@1")

    def pop_temporary(self, *, keep_u: bool) -> None:
        """Free the non-scalar temporary at B6-1 through STEX, as ERASE
        frees (p.95), and drop it from the B6-list: ``CLA @B6-1,U->B1``,
        ``Z TSR @*135,U->B2``, ``AB6 -1``.  STEX uses U and T7, so a
        scalar product's result (KEEP_U) is pushed above the temporary
        first (``STO B6,B6+1``) and popped after (``CLA B6-1,B6-1``).
        """
        below = "@B6-1"
        if keep_u:
            self.emit("STO", "B6", "B6+1")
            below = "@B6-2"
        self.emit("CLA", below, "U->B1")
        self.tsr(self.routine("stex"), "U->B2", setu="Z")
        if keep_u:
            self.emit("CLA", "B6-1", "B6-1")
        self.emit("AB6", _minus(1))

    def scaled(
        self, nonscalar: Expr, scalar: Expr, key: str, want: Type
    ) -> None:
        """SMMPY or SMDIV: the non-scalar's codeword address in B1, U*'s
        if it is computed (``SB1 10``, PFIT word 275), and the scalar in
        U.  A computed scalar is computed first and kept in a temporary,
        then brought to U by the TSR's SETU (``T4 TSR *SMMPY``, PFIT
        words 264-276).
        """
        text = self.operand(scalar, want)
        temp = ""
        if text is None:
            self.gen(rearrange_in(self.info, scalar), want, top=True)
            temp = self.save()
        if (sym := self.direct(nonscalar, want)) is not None:
            self.to_b(sym, "B1")
        else:
            self.accumulate(nonscalar, want)
            self.emit("SB1", f"@{self.accumulator:o}")
        if text is not None:
            self.emit("CLA", text)
            self.tsr(self.routine(key))
        elif temp == "B6":
            self.emit("CLA", "B6-1", "B6-1")
            self.tsr(self.routine(key))
        else:
            self.tsr(self.routine(key), setu=temp)
            self.free.append(temp)
            self.free.sort()

    def direct(self, e: Expr, want: Type) -> Symbol | None:
        """Return E's symbol if E names a non-scalar that a routine can
        take as it is: not an integer one wanted floating.
        """
        sym = self.nonscalar(e)
        if sym is None or (want is Type.FLOAT and sym.type is Type.INTEGER):
            return None
        return sym

    def shape_of(self, e: Expr) -> Shape:
        """Return the shape of E's value; ARRAY for an ARRAY's element,
        which may be a vector or a matrix (planner's call 47).
        """
        match e:
            case Name():
                sym = self.nonscalar(e)
                return Shape.SCALAR if sym is None else sym.shape
            case Call(name=n):
                lib = self.library.get(ap2_name(n))
                if lib is not None:
                    if lib.explicit_only or not isinstance(lib.result, Shape):
                        return Shape.SCALAR
                    return lib.result
                return self.symbol(n).shape
            case Sub(base=b):
                return Shape.ARRAY if self.is_array(b) else Shape.SCALAR
            case Neg(e=x) | Abs(e=x) | Power(base=x):
                return self.shape_of(x)
            case BinOp(left=lhs, right=rhs, op=op):
                return self.combined(
                    op, self.shape_of(lhs), self.shape_of(rhs)
                )
            case _:
                return Shape.SCALAR

    def combined(self, op: str, left: Shape, right: Shape) -> Shape:
        """Return the shape of ``left op right`` (1967 p.23-24 rules
        4-6), as analysis has checked it.  An ARRAY's element in a
        product with another non-scalar inside a larger formula is not
        generated yet: which of a vector and a matrix it is is not known
        here.  A product's shape is asked for only when it is an operand
        of another operation, so ``S = Q_1*V`` and ``W = M*Q_1`` are
        generated.
        """
        if left is Shape.SCALAR:
            return right
        if right is Shape.SCALAR or op in "+-":
            return left
        if Shape.ARRAY in (left, right):
            self.not_yet("a product with an ARRAY's element inside a formula")
        if left is Shape.VECTOR and right is Shape.VECTOR:
            return Shape.SCALAR
        if left is Shape.MATRIX and right is Shape.MATRIX:
            return Shape.MATRIX
        return Shape.VECTOR

    def is_array(self, name: str) -> bool:
        """Say whether NAME is an ARRAY (1967 p.13)."""
        sym = self.info.symbols.get(ap2_name(name))
        return sym is not None and sym.shape is Shape.ARRAY

    def element_codeword(self, sub: Sub, reg: str) -> None:
        """Load the address of an ARRAY element's codeword into REG.

        The indices go into B1 ... Bn (p.81), and the address is the
        ARRAY's element operand taken as an immediate: ``CLA @*A,U->B1``
        (planner's call 47).
        """
        text = self.element(sub, store=True)
        self.emit("CLA", "@" + text, f"U->{reg}")

    @override
    def array_element(self, e: ArrayRef) -> str:
        """``(A_J)_K``: element K of the ARRAY A's element J (1967 p.26
        rule 12; planner's call 47).  Element J's codeword address, with
        the ``*`` bit, is kept in ←ELMT, and K is addressed through it,
        the indices again from B1.
        """
        text = self.element(e.inner, store=False)
        self.emit("CLA", "@" + text)
        self.emit("ORU", self.constant(_STAR, f"OCT {_STAR:o}"))
        word = self.scratch("←ELMT")
        self.emit("STO", word)
        self.indices(e.indices, store=False)
        return "*" + word

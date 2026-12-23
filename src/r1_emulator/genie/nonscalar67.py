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

The walk itself, and the non-scalar temporaries used when both operands
are formulas, are `nonscalar.NonScalarWalk`'s, shared with 1964 GENIE.

A matrix to an integer power is MPOWE's (LIB67 p.121; PFIT words
271-273).
"""

from __future__ import annotations

from typing import override

from .analyse import Symbol, rearrange_in
from .library import Shape, Type
from .nodes import ArrayRef, BinOp, Equation, Expr, Power, Sub
from .nonscalar import NonScalarWalk

__all__ = ["NonScalar1967"]

_STAR = 1 << 23  # the * bit of an indirect word (bit 31)
_RESULT = "RESUL"  # ap2_name("RESULT"): U* for a real non-scalar (p.87)


class NonScalar1967(NonScalarWalk):
    """The vectors, matrices and ARRAYs of `codegen67.Generator1967`."""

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
    def float_operand(self, sym: Symbol) -> None:
        """Float a named integer non-scalar into U* by MFLT with B1 its
        codeword address (1967 p.97).
        """
        self.to_b(sym, "B1")
        self.tsr(self.routine("float"))

    @override
    def nonscalar_assign(self, target: Symbol | Sub, value: Expr) -> None:
        """Code a vector or matrix equation, or one of an ARRAY's element
        (1967): `make_accumulator`, then `store_nonscalar`.
        """
        self.make_accumulator(target, value)
        self.store_nonscalar(target)

    @override
    def make_accumulator(self, target: Symbol | Sub, value: Expr) -> None:
        """Leave the value of a vector or matrix equation in U*, of
        TARGET's type; `store_nonscalar` stores it by the inline template
        of p.95 (planner's call 57).
        """
        self.accumulate(rearrange_in(self.info, value), self.held_type(target))

    @override
    def store_nonscalar(self, target: Symbol | Sub) -> None:
        """Store U* in TARGET by p.95's template.  A real vector or matrix
        RESULT is left in U*, whose codeword is at +10 (1967 p.87: RESULT
        "is interpreted by the compiler ... as codeword address +10 for a
        non-complex non-scalar"), not stored: the caller takes it from
        there (`call_into_accumulator`), as 1964's does (planner's call
        74) and a complex one is left in CSTAR (call 106).
        """
        if isinstance(target, Symbol) and target.name == _RESULT:
            return
        super().store_nonscalar(target)

    @override
    def equation(self, eq: Equation) -> None:
        """Store an ARRAY's element as a non-scalar (planner's call 47);
        the rest as `Generator.equation`.
        """
        target = eq.target
        if isinstance(target, Sub) and self.is_array(target.base):
            self.nonscalar_assign(target, eq.value)
            return
        super().equation(eq)

    @override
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

    @override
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

"""The walk both GENIE code generators share for vectors and matrices.

`NonScalarWalk` is the mixin of `codegen64.Generator1964` and, through
`nonscalar67.NonScalar1967`, of `codegen67.Generator1967`.  It leaves a
non-scalar value in U* (1964 p.82; 1967 p.87):

- a named one is copied (1964 *220, p.83; 1967 MCOPY, p.95), or, when
  it is integer and the result floating, floated by `float_operand`;
- ``+ - *`` of two non-scalars call the routine of the keys ``"add"``,
  ``"subtract"`` and ``"multiply"`` (1964 *221-*223, p.55; 1967 MADD,
  MSUB, MMPY), with B1 or B2 null for an operand computed into U*
  (PFIT words 217-223); two vectors' product is a scalar, in U;
- a scalar times a non-scalar is each dialect's `scaled`;
- an integer result wanted floating is floated in U* by the routine of
  the key ``"float"`` with B1 null (1964 *231, p.56, p.82; 1967 MFLT,
  p.97).

When both operands are computed, the left is kept in a non-scalar
temporary on the B6-list (`push_accumulator`) while the right is
computed, and freed when the operation is done (`pop_temporary`).  1967
p.95 and 1964 p.24 and p.82 describe the temporary in words; the code is
our template in both dialects (planner's call 70).
"""

from __future__ import annotations

from typing import override

from ..asm import ap2_name
from .analyse import Symbol, rearrange_in
from .codegen import Generator
from .library import Shape, Type
from .nodes import Abs, BinOp, Call, Expr, Name, Neg, Power, Sub

__all__ = ["NonScalarWalk", "minus"]

_ROUTINE_KEYS = {"+": "add", "-": "subtract", "*": "multiply"}
_STAR = 1 << 23  # the * bit of an indirect word (bit 31)


def minus(n: int) -> str:
    """Return ``@`` and the 15-bit ones' complement of N: -N as an
    address (1967 p.86's ``[-i]``).
    """
    return f"@{0o77777 - n:o}"


class NonScalarWalk(Generator):
    """The non-scalar walk of both dialects' code generators."""

    # ------------------------------------------------------ dialect hooks

    def float_operand(self, sym: Symbol) -> None:
        """Leave the named integer non-scalar SYM floated in U*."""
        raise NotImplementedError

    def scaled(
        self, nonscalar: Expr, scalar: Expr, key: str, want: Type
    ) -> None:
        """Leave NONSCALAR times (or, KEY ``"SMDIV"``, over) SCALAR in U*."""
        raise NotImplementedError

    def matrix_power(self, e: Power) -> None:
        """Leave a matrix to an integer power in U*: 1967's; 1964
        analysis refuses ``^`` of a non-scalar (1964 p.21).
        """
        raise AssertionError(e)

    # ------------------------------------------------------ the walk

    @override
    def binop(self, e: BinOp, want: Type) -> None:
        """Code an operation with a non-scalar operand by
        `scalar_product`: in a formula, the scalar product of two
        vectors, the result in U; the rest as `Generator.binop`.
        """
        if self.shape_of(e.left) is not Shape.SCALAR or (
            self.shape_of(e.right) is not Shape.SCALAR
        ):
            self.scalar_product(e)
            return
        super().binop(e, want)

    def accumulate(self, e: Expr, want: Type) -> None:
        """Leave the vector or matrix E in U* (1964 p.82-83; 1967 p.87,
        p.94-97).

        A named one is copied (`copy_to_accumulator`), or floated into
        U* by `float_operand` when WANT is FLOAT and it is integer; a
        call leaves its result in U* (1967 p.87; PFIT words 113-123); an
        ARRAY's element is copied from its codeword (planner's call 47);
        arithmetic is `nonscalar_binop`.  An integer result wanted
        floating is floated in U* by the ``"float"`` routine with B1
        null.
        """
        match e:
            case Name() if (sym := self.nonscalar(e)) is not None:
                if want is Type.FLOAT and sym.type is Type.INTEGER:
                    self.float_operand(sym)
                else:
                    self.copy_to_accumulator(sym)
                return
            case Call():
                self.call_into_accumulator(e)
            case Sub() if self.is_array(e.base):
                self.element_codeword(e, "B2")
                self.tsr(self.routine("copy"), "U->B1", setu="Z")
            case BinOp():
                self.nonscalar_binop(e)
            case Power():
                self.matrix_power(e)
            case _:  # analysis gives no other node a non-scalar shape
                raise AssertionError(e)
        if want is Type.FLOAT and self.type_of(e) is Type.INTEGER:
            self.tsr(self.routine("float"), "U->B1", setu="Z")

    def nonscalar_binop(self, e: BinOp) -> None:
        """Code ``+ - * /`` with a vector or matrix operand (1964 p.21,
        p.55; 1967 p.23-24, p.97): the ``"add"``, ``"subtract"`` and
        ``"multiply"`` routines of two non-scalars, `scaled` of a scalar
        and a non-scalar (SMDIV for a non-scalar over a scalar, 1967
        only).  The result is in U*, or in U for two vectors' scalar
        product.  Integer operands of a floating result are floated: a
        non-scalar by the ``"float"`` routine, a scalar as in a formula.
        """
        want = self.type_of(e)
        left, right = e.left, e.right
        if self.shape_of(left) is Shape.SCALAR:
            self.scaled(right, left, "SMMPY", want)
        elif self.shape_of(right) is Shape.SCALAR:
            self.scaled(left, right, "SMDIV" if e.op == "/" else "SMMPY", want)
        else:
            self.pair(left, right, _ROUTINE_KEYS[e.op], want)

    def pair(self, left: Expr, right: Expr, key: str, want: Type) -> None:
        """Two non-scalar operands: their codeword addresses in B1 and B2,
        B1 or B2 null for the one computed into U* (PFIT words 217-223:
        ``CLA PF+3,U->B2``, ``Z TSR *MMPY,U->B1``).  When both are
        computed, the left is kept in a temporary on the B6-list while
        the right is computed (1964 p.24; 1967 p.29), and freed after.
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
                dot = key == "multiply" and all(
                    self.shape_of(x) is Shape.VECTOR for x in (left, right)
                )
                self.pop_temporary(keep_u=dot)

    @override
    def hold(self, arg: Expr) -> str | None:
        """Leave a computed vector or matrix argument at a new ←Pn: the
        value is made in U*, and U*'s codeword moves to ←Pn by the store
        template less its STEX (``CLA @←Pn,U->B1``, ``Z LDR-> U*,R->B2``,
        ``R STO @B1``, ``B1 RPA,WTG B2``).  B1 is left holding ←Pn's
        address, which the caller pushes, or puts in T7, with the ``*``
        bit (`push`, `single`).  ←Pn is null here, since `release` frees
        it after every call, so the template's STEX is not needed.

        1964 p.80-81 and 1967 p.91: "If one of a group of parameters is
        given by a number or an expression, then the quantity must be
        given a name ... The quantity is stored at ←Pn, and then ←Pn for
        a scalar or *←Pn for a non-scalar is stored on the B6-list."  The
        pages say this of a group; a single argument is named the same
        way, our choice (see `single`).  A named non-scalar and an
        ARRAY's element are passed as they are, so they are not held.
        """
        if isinstance(arg, Name | Sub) or self.shape_of(arg) is Shape.SCALAR:
            return None
        self.accumulate(rearrange_in(self.info, arg), self.type_of(arg))
        self.p_count += 1
        name = self.scratch(f"←P{self.p_count}")
        self.emit("CLA", "@" + name, "U->B1")
        self.move_accumulator_to_b1()
        self.held.append(name)
        return name

    @override
    def release(self) -> None:
        """Free the non-scalars `hold` left at ←Pn for the call just made,
        as ERASE frees (1967 p.91: "A non-scalar at ←Pn is freed upon
        return from the program for which it was stored"; p.95): ``CLA
        @←Pn,U->B1``, ``Z TSR @*135,U->B2`` for each.  STEX uses U and
        T7, so a scalar result in U waits on the B6-list (``STO
        B6,B6+1`` ... ``CLA B6-1,B6-1``).  1964 is silent on freeing; it
        is done the same way there, our choice.
        """
        if not self.held:
            return
        self.emit("STO", "B6", "B6+1")
        for name in self.held:
            self.emit("CLA", "@" + name, "U->B1")
            self.tsr(self.routine("stex"), "U->B2", setu="Z")
        self.emit("CLA", "B6-1", "B6-1")

    @override
    def single(self, arg: Expr, key: str, target: str) -> None:
        """Pass a computed vector or matrix as the one argument by its
        ←Pn (`hold`): ``B1 BNA ←NUMk,U->T7``, ←NUMk the `star_word`, so
        T7 holds ``*←Pn`` as a named argument's ``*NSP``; freed after
        the call.

        The manuals give a single non-scalar argument as ``*NSP->T7``
        (1964 p.80; 1967 p.91) and name an expression only among a group
        of arguments.  A program's single non-scalar parameter addresses
        it through T7 for the whole run of the program, which may use
        U* for its own work, so the value cannot be left in U*; it is
        named as a group's would be (our choice).  1964's INV, TRAN and
        the other library functions take it in U* instead (planner's
        call 71; `codegen64.Generator1964.single`).
        """
        if self.hold(arg) is not None:
            self.emit("BNA", self.star_word(), "U->T7", setu="B1")
            self.tsr(target)
            return
        super().single(arg, key, target)

    @override
    def push(self, arg: Expr) -> None:
        """Push a computed vector or matrix argument as ``*←Pn`` (1964
        p.80-81; 1967 p.91: "The quantity is stored at ←Pn, and then ←Pn
        for a scalar or *←Pn for a non-scalar is stored on the
        B6-list"): `hold` leaves ←Pn's address in B1, and ``B1 BNA+2
        ←NUMk,B6+1``, ←NUMk the `star_word`, pushes it with the ``*``
        bit, as a named non-scalar's reference or parameter word has it.
        The callee addresses an element through the word (``*PF+k-1``),
        and the library tells a non-scalar's word from a scalar's by the
        bit (SCRIBE, MTAKE, ATAKE).  The rest as `Generator.push`.
        """
        if self.hold(arg) is not None:
            self.emit("BNA+2", self.star_word(), "B6+1", setu="B1")
            return
        super().push(arg)

    def star_word(self) -> str:
        """Return the label of the constant holding only the ``*`` bit
        (bit 31), a ←NUMk (planner's call 4), which ``BNA`` (bring all
        but the address) joins to the address in U, as the scalar's
        ``B1 BNA+2 @Z,B6+1`` joins nothing.  The manuals show no code
        for ``*←Pn``; this is ours.
        """
        return self.constant(_STAR, f"OCT {_STAR:o}")

    def push_accumulator(self) -> None:
        """Save U* in a non-scalar temporary on the B6-list (1964 p.82;
        1967 p.29, p.94-95): the store template with B the word at (B6),
        less STEX's free ("not on B6-list"), then B6 moved past it.

        ``CLA @B6,U->B1``, ``Z LDR-> U*,R->B2``, ``R STO @B1``, ``B1
        RPA,WTG B2``, ``AB6 @1``.  The manuals show no code for the
        temporary; this is the store template, our choice (planner's
        call 70).
        """
        self.emit("CLA", "@B6", "U->B1")
        self.move_accumulator_to_b1()
        self.emit("AB6", "@1")

    def pop_temporary(self, *, keep_u: bool) -> None:
        """Free the non-scalar temporary at B6-1 through STEX, as ERASE
        frees (1967 p.95), and drop it from the B6-list: ``CLA
        @B6-1,U->B1``, ``Z TSR @*135,U->B2``, ``AB6 -1``.  STEX uses U
        and T7, so a scalar product's result (KEEP_U) is pushed above the
        temporary first (``STO B6,B6+1``) and popped after (``CLA
        B6-1,B6-1``).
        """
        below = "@B6-1"
        if keep_u:
            self.emit("STO", "B6", "B6+1")
            below = "@B6-2"
        self.emit("CLA", below, "U->B1")
        self.tsr(self.routine("stex"), "U->B2", setu="Z")
        if keep_u:
            self.emit("CLA", "B6-1", "B6-1")
        self.emit("AB6", minus(1))

    @override
    def store_nonscalar(self, target: Symbol | Sub) -> None:
        """Store U* in TARGET by the store template (1964 p.83; 1967
        p.95), aimed at an ARRAY element's codeword through
        `element_codeword` (planner's call 47).
        """
        if isinstance(target, Sub):
            self.element_codeword(target, "B1")
            self.store_accumulator_at_b1()
            return
        self.store_accumulator(target)

    def held_type(self, target: Symbol | Sub) -> Type:
        """Return the type of what TARGET holds: an ARRAY's elements
        have the ARRAY's.
        """
        if isinstance(target, Sub):
            return self.symbol(target.base).type
        return target.type

    def direct(self, e: Expr, want: Type) -> Symbol | None:
        """Return E's symbol if E names a non-scalar that a routine can
        take as it is: not an integer one wanted floating.
        """
        sym = self.nonscalar(e)
        if sym is None or (want is Type.FLOAT and sym.type is Type.INTEGER):
            return None
        return sym

    @override
    def shape_of(self, e: Expr) -> Shape:
        """Return the shape of E's value.  An ARRAY's element is a vector
        or a matrix (planner's call 47), the shape analysis gave it
        where it stands (call 76): its contents must match that shape at
        run time, as call 47 assumes.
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
                if self.is_array(b):
                    return self.info.element_shapes[id(e)]
                return Shape.SCALAR
            case Neg(e=x) | Abs(e=x) | Power(base=x):
                return self.shape_of(x)
            case BinOp(left=lhs, right=rhs, op=op):
                return self.combined(
                    op, self.shape_of(lhs), self.shape_of(rhs)
                )
            case _:
                return Shape.SCALAR

    def combined(self, op: str, left: Shape, right: Shape) -> Shape:
        """Return the shape of ``left op right`` (1964 p.21; 1967 p.23-24
        rules 4-6), as analysis has checked it.
        """
        if left is Shape.SCALAR:
            return right
        if right is Shape.SCALAR or op in "+-":
            return left
        if left is Shape.VECTOR and right is Shape.VECTOR:
            return Shape.SCALAR
        if left is Shape.MATRIX and right is Shape.MATRIX:
            return Shape.MATRIX
        return Shape.VECTOR

    def is_array(self, name: str) -> bool:
        """Say whether NAME is an ARRAY (1967 p.13; 1964 has none)."""
        sym = self.info.symbols.get(ap2_name(name))
        return sym is not None and sym.shape is Shape.ARRAY

    def element_codeword(self, sub: Sub, reg: str) -> None:
        """Load the address of an ARRAY element's codeword into REG.

        The indices go into B1 ... Bn (1967 p.81), and the address is the
        ARRAY's element operand taken as an immediate: ``CLA @*A,U->B1``
        (planner's call 47).
        """
        text = self.element(sub, store=True)
        self.emit("CLA", "@" + text, f"U->{reg}")

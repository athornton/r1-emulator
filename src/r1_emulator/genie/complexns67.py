"""The 1967 GENIE code generator's complex vectors and matrices.

`ComplexNonScalar1967` is the mixin of `codegen67.Generator1967` for
complex non-scalars (1967 p.87, p.94-95; LIB67 p.17, p.38-78, p.106;
planner's calls 70, 98, 109 and 110).  It extends `complex67.Complex1967`
and comes first in the generator's bases.

A standard complex vector or matrix is a pair of standard ones whose
codewords are adjacent, real then imaginary; the name adheres to the
real part and the imaginary part is named ditto (1967 p.94).  Its two
reference words, the name's and ditto's, are adjacent too
(`Complex1967.pair_ref`), so ``CLA,DBL A`` loads both.  A value is made
in CSTAR, the complex non-scalar accumulator (p.94):

- a named one is copied by CMCPY (p.95; LIB67 p.53), and a real one, or
  a real formula in a complex one, made complex by MCMPL (LIB67 p.106),
  floated first if integer (MFLT, p.97);
- ``R+/J`` is CMCON of the two real parts (LIB67 p.52; 1967 p.23);
- ``+ - *`` of two non-scalars are CMADD, CMSUB and CMMPY (LIB67 p.51,
  p.57, p.54), with B1 or B2 null for an operand computed into CSTAR, as
  MADD's are for U* (PFIT words 217-223); two vectors' product is a
  complex scalar, in CMPLX;
- a scalar times a non-scalar, or a non-scalar over a scalar, is CSMMP or
  CSMDV (LIB67 p.71, p.70), the non-scalar's codeword address in B1
  (null for CSTAR) and the address of the scalar's real part in U.

The value is stored by p.95's complex template, inline as printed
(planner's call 109): CMCPY to CSTAR unless the value is there, STEX
twice to free the target's halves, then CSTAR's codewords moved to the
target's with ``STO,DBL``, both back-references updated by ``RPA``, and
CSTAR cleared.

When both operands are computed, the left is kept on the B6-list as two
codewords while the right is computed, CSTAR's codewords moved there by
the template's second half, and freed by two STEX calls after (p.94:
"a word or pair of words on the B6-list are taken as codewords for the
storage addressed"; planner's call 70's protocol).  A real operand
computed in U* while a complex one waits is kept the same way, by the
real walk's temporaries.

LENGTH, ROW, COL, VSPACE and MSPACE of a complex argument are CLENG,
CROW, CCOL, CVSPA and CMSPA (planner's call 110), each complex argument
two words on the B6-list, the reference words of its real part and its
ditto (LIB67 p.17: "Each complex argument is actually two arguments ...
Two words are used on the B6-list for each complex argument").

Choices where the manuals are silent (each is also noted where it is
made):

- The complex template's two STEX calls have no ``SPF *END+1`` after
  them, as printed; the one after the template restores PF, which the
  template's ``CLA CSTAR,U->PF`` changes.
- A scalar operand of CSMMP or CSMDV is made before the non-scalar, and
  kept in a ←Qn pair if the non-scalar's code may change CMPLX.
- A complex ARRAY (1967 p.13) is refused, as is a computed complex
  argument of a library routine: their storage and passing wait for
  later work (``not implemented yet``).
"""

from __future__ import annotations

from typing import override

from ..asm import ap2_name
from .analyse import Storage, Symbol, rearrange_in
from .complex67 import DITTO_LABEL, LATER_ARRAYS, LATER_CALLS, Complex1967
from .library import Shape, Type
from .nodes import BinOp, Call, Complex, Erase, Expr, Name, Sub
from .nonscalar import minus

__all__ = ["ComplexNonScalar1967"]

_CSTAR = "CSTAR"
_ROUTINES = {"+": "CMADD", "-": "CMSUB", "*": "CMMPY"}
_SPACES = frozenset({"CVSPA", "CMSPA", "CLENG", "CROW", "CCOL"})
"""The complex forms of VSPACE, MSPACE, LENGTH, ROW and COL (planner's
call 110), whose arguments go on the B6-list."""


class ComplexNonScalar1967(Complex1967):
    """The complex vectors and matrices of `codegen67.Generator1967`."""

    # -------------------------------------------------------- operands

    def complex_nonscalar(self, e: Expr) -> Symbol | None:
        """Return E's symbol if E names a complex vector or matrix that a
        routine can take by its codeword address; refuse a complex ARRAY
        or parameter.
        """
        sym = self.nonscalar(e)
        if sym is None or not self.is_complex(sym):
            return None
        self.plain(sym)
        return sym

    def plain(self, sym: Symbol) -> None:
        """Refuse a complex ARRAY and a complex non-scalar parameter."""
        if sym.shape is Shape.ARRAY:
            self.not_yet(LATER_ARRAYS)
        if sym.storage is not Storage.EXTERNAL or sym.fixed is not None:
            self.not_yet(LATER_CALLS)

    def cstar(self) -> str:
        """Return the label of CSTAR's reference word, ditto's after it."""
        sym = Symbol(_CSTAR, Type.COMPLEX, Shape.MATRIX, Storage.EXTERNAL)
        return self.pair_ref(sym)

    # -------------------------------------------------------- values

    def complex_accumulate(self, e: Expr) -> None:
        """Leave the complex vector or matrix E in CSTAR (1967 p.94-95).

        A named one is copied by CMCPY (``CLA A,U->B2``, ``Z TSR
        *CMCPY,U->B1``, p.95); ``R+/J`` is CMCON; a complex operation is
        `complex_operation`; a real value is made complex by MCMPL
        (`real_to_cstar`).
        """
        if (sym := self.complex_nonscalar(e)) is not None:
            self.to_b(sym, "B2")
            self.tsr(self.routine("CMCPY"), "U->B1", setu="Z")
            return
        if self.type_of(e) is not Type.COMPLEX:
            self.real_to_cstar(e)
            return
        match e:
            case Complex(re=re, im=im):
                # CMCON (LIB67 p.52): the parts by the real walk's pair,
                # floated, B1 or B2 null for one in U*.
                self.pair(re, im, "CMCON", Type.FLOAT)
            case BinOp():
                self.complex_operation(e)
            case Name() | Call():  # a complex function, or MRE ... MCART
                if isinstance(e, Call):
                    self.call(e)  # refuses it
                self.not_yet(LATER_CALLS)
            case Sub():
                self.not_yet(LATER_ARRAYS)
            case _:  # pragma: no cover - analysis types no other
                self.not_yet(f"the complex non-scalar {type(e).__name__}")

    def real_to_cstar(self, e: Expr) -> None:
        """Make the real vector or matrix E complex in CSTAR by MCMPL
        (LIB67 p.106): ``CLA R,U->B1``, ``TSR *MCMPL`` for a named
        floating one; otherwise E is made in U*, floated (1967 p.97), and
        ``Z TSR *MCMPL,U->B1``.
        """
        if (sym := self.direct(e, Type.FLOAT)) is not None:
            self.to_b(sym, "B1")
            self.tsr(self.routine("MCMPL"))
            return
        self.accumulate(rearrange_in(self.info, e), Type.FLOAT)
        self.tsr(self.routine("MCMPL"), "U->B1", setu="Z")

    def complex_operation(self, e: BinOp) -> None:
        """``+ - * /`` with a complex vector or matrix result: CMADD,
        CMSUB or CMMPY of two non-scalars (`complex_pair`), CSMMP or
        CSMDV of a non-scalar and a scalar (`complex_scaled`).
        """
        left, right = e.left, e.right
        if self.shape_of(left) is Shape.SCALAR:
            self.complex_scaled(right, left, "CSMMP")
        elif self.shape_of(right) is Shape.SCALAR:
            routine = "CSMDV" if e.op == "/" else "CSMMP"
            self.complex_scaled(left, right, routine)
        else:
            self.complex_pair(left, right, _ROUTINES[e.op])

    def complex_pair(self, left: Expr, right: Expr, routine: str) -> None:
        """Two non-scalar operands of ROUTINE: their real parts' codeword
        addresses in B1 and B2, B1 or B2 null for the one computed into
        CSTAR (LIB67 p.51).  When both are computed, the left is kept on
        the B6-list as two codewords (`push_cstar`) while the right is
        computed, and freed after (`pop_pair`).  A product of two vectors
        is a scalar in CMPLX, and then U and R are loaded from CMPLX.
        """
        a, b = self.complex_nonscalar(left), self.complex_nonscalar(right)
        target = self.routine(routine)
        if a is not None and b is not None:
            self.to_b(a, "B1")
            self.to_b(b, "B2")
            self.tsr(target)
        elif b is not None:
            self.complex_accumulate(left)
            self.to_b(b, "B2")
            self.tsr(target, "U->B1", setu="Z")
        elif a is not None:
            self.complex_accumulate(right)
            self.to_b(a, "B1")
            self.tsr(target, "U->B2", setu="Z")
        else:
            self.complex_accumulate(left)
            self.push_cstar()
            self.complex_accumulate(right)
            self.emit("CLA", "@B6-2", "U->B1")
            self.tsr(target, "U->B2", setu="Z")
            self.pop_pair()
            if self.shape_of(BinOp("*", left, right)) is Shape.SCALAR:
                self.emit("CLA,DBL", self.cmplx())

    def complex_scaled(
        self, nonscalar: Expr, scalar: Expr, routine: str
    ) -> None:
        """CSMMP or CSMDV (LIB67 p.71, p.70): the non-scalar's codeword
        address in B1, null if it is computed into CSTAR, and the address
        of the scalar's real part in U.  The scalar is made first, kept
        in a ←Qn pair if the non-scalar's code may change CMPLX (our
        choice; `Complex1967.kept`).
        """
        at = self.kept(self.complex_operand(scalar), nonscalar)
        if (sym := self.complex_nonscalar(nonscalar)) is not None:
            self.to_b(sym, "B1")
        else:
            self.complex_accumulate(nonscalar)
            self.emit("SB1", "@0")
        self.emit("CLA", "@" + at)
        self.tsr(self.routine(routine))

    @override
    def computed(self, e: Expr) -> bool:
        """Leave the product of two complex vectors (LIB67 p.54), or of a
        complex and a real one, a scalar, in CMPLX; the rest as
        `Complex1967.computed`.
        """
        if isinstance(e, BinOp) and self.shape_of(e.left) is not Shape.SCALAR:
            self.complex_pair(e.left, e.right, "CMMPY")
            return True
        return super().computed(e)

    # -------------------------------------------------------- stores

    @override
    def make_accumulator(self, target: Symbol | Sub, value: Expr) -> None:
        """Leave the value of a complex vector or matrix equation in
        CSTAR; the rest as `NonScalar1967.make_accumulator`.
        """
        if isinstance(target, Symbol) and self.is_complex(target):
            self.complex_accumulate(rearrange_in(self.info, value))
            return
        super().make_accumulator(target, value)

    @override
    def store_nonscalar(self, target: Symbol | Sub) -> None:
        """Store CSTAR in a complex vector or matrix by
        `store_complex_nonscalar`; the rest as
        `NonScalarWalk.store_nonscalar`.
        """
        if isinstance(target, Symbol) and self.is_complex(target):
            self.store_complex_nonscalar(target)
            return
        super().store_nonscalar(target)

    def store_complex_nonscalar(self, target: Symbol) -> None:
        """Store CSTAR in TARGET by 1967 p.95's complex template.

        This is the template from its second part (planner's call 109;
        `make_accumulator` made the value in CSTAR, by CMCPY if named):

        ``CLA,DBL B,R->B1``, ``Z TSR *+135,U->B2``, ``NOP Z,B1-1``, ``Z
        TSR *+135,U->B2`` free the storage of both halves; then
        `cstar_to_b1`.  The STEX calls have no ``SPF *END+1`` after them,
        as printed.
        """
        self.plain(target)
        self.emit("CLA,DBL", self.ref(target), "R->B1")
        self.free_pair_at_b1()
        self.cstar_to_b1()

    def free_pair_at_b1(self) -> None:
        """Free the imaginary part whose codeword address is in B1, then
        the real part's at B1-1, through STEX (1967 p.95): ``Z TSR
        *+135,U->B2``, ``NOP Z,B1-1``, ``Z TSR *+135,U->B2``.
        """
        stex = self.routine("stex")
        self.emit("TSR", stex, "U->B2", "Z").aux_ok = False
        self.emit("NOP", "Z", "B1-1")
        self.emit("TSR", stex, "U->B2", "Z").aux_ok = False

    def cstar_to_b1(self) -> None:
        """Move CSTAR's two codewords to the pair whose first word's
        address is in B1, update both back-references, and clear CSTAR
        (1967 p.95): ``CLA CSTAR,U->PF``, ``CLA,DBL PF,U->B2``, ``STO,DBL
        B1``, ``B1 RPA B2,R->B2``, ``NOP Z,B1+1``, ``B1 RPA B2,R->Z``, ``Z
        STO,DBL PF``, then ``SPF *END+1`` if the program addresses
        through PF.
        """
        self.emit("CLA", self.cstar(), "U->PF")
        self.emit("CLA,DBL", "PF", "U->B2")
        self.emit("STO,DBL", "@B1")
        self.emit("RPA", "B2", "R->B2", setu="B1")
        self.emit("NOP", "Z", "B1+1")
        self.emit("RPA", "B2", "R->Z", setu="B1")
        self.emit("STO,DBL", "PF", setu="Z")
        if self.uses_pf:
            self.emit("SPF", "@*END+1")

    def push_cstar(self) -> None:
        """Save CSTAR in a complex temporary, two codewords on the B6-list
        (1967 p.94): ``CLA @B6,U->B1``, `cstar_to_b1`, ``AB6 @2``.  The
        manuals show no code for the temporary; this is the store
        template's second half, our choice (planner's call 70).
        """
        self.emit("CLA", "@B6", "U->B1")
        self.cstar_to_b1()
        self.emit("AB6", "@2")

    def pop_pair(self) -> None:
        """Free the complex temporary at B6-2 and B6-1 through STEX, as
        the store template frees (1967 p.95), and drop it: ``CLA
        @B6-1,U->B1``, `free_pair_at_b1`, ``AB6 -2``.
        """
        self.emit("CLA", "@B6-1", "U->B1")
        self.free_pair_at_b1()
        self.emit("AB6", minus(2))

    # -------------------------------------------------------- commands

    @override
    def erase(self, st: Erase) -> None:
        """``ERASE A`` of a complex vector or matrix frees both halves, as
        the store template does (1967 p.35, p.95): ``CLA,DBL A,R->B1``,
        `free_pair_at_b1`.  The other names as `Text1967.erase`.
        """
        for name in st.names:
            sym = self.symbol(name)
            if not self.is_complex(sym):
                super().erase(Erase((name,), line=st.line))
                continue
            self.plain(sym)
            self.emit("CLA,DBL", self.ref(sym), "R->B1")
            self.free_pair_at_b1()
            if self.uses_pf:
                self.emit("SPF", "@*END+1")

    @override
    def call(self, c: Call) -> None:
        """CVSPA, CMSPA, CLENG, CROW and CCOL (planner's call 110; LIB67
        p.78, p.56, p.49, p.67, p.38): each argument pushed on the
        B6-list, a complex one as two words, its reference word's and
        ditto's (LIB67 p.17); then ``TSR``.  The rest as
        `Complex1967.call`.
        """
        if ap2_name(c.name) not in _SPACES:
            super().call(c)
            return
        for arg in c.args:
            if self.type_of(arg) is not Type.COMPLEX:
                self.push(arg)
                continue
            sym = self.complex_nonscalar(arg)
            if sym is None:
                self.not_yet(LATER_CALLS)  # a computed complex argument
            ref = self.ref(sym)
            self.emit("CLA+2", ref, "B6+1")
            self.emit("CLA+2", ref + DITTO_LABEL, "B6+1")
        self.tsr(self.routine(ap2_name(c.name)))

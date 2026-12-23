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
Two words are used on the B6-list for each complex argument").  A
program's complex arguments are pushed the same way (1967 p.80, p.91;
`push_complex`), and a complex vector or matrix RESULT is left in CSTAR
(p.87; planner's call 106).

Choices where the manuals are silent (each is also noted where it is
made):

- The complex template's two STEX calls have no ``SPF *END+1`` after
  them, as printed; the one after the template restores PF, which the
  template's ``CLA CSTAR,U->PF`` changes.
- A scalar operand of CSMMP or CSMDV is made before the non-scalar, and
  kept in a ←Qn pair if the non-scalar's code may change CMPLX.
- A computed complex vector or matrix argument, of a program or of
  CLENG, CROW or CCOL, is made in CSTAR and moved to a fresh pair ←Qn by
  the template's second half, pushed as ``*←Qn`` and ``*←Qn+1``, and
  freed after the call by the template's two STEX calls (`push_complex`,
  `release`): 1967 p.91 names the pair and frees a non-scalar ←Pn, and
  shows no code.
- A complex ARRAY (1967 p.13) is two ARRAYs, the real parts' and
  ditto's, of one shape: its codeword and ditto's each label a block of
  codewords (reconstruction complex-array).  Its element ``A_(J)`` is a
  complex vector or matrix whose two codewords are at the same place in
  the two blocks, which A's and ditto's reference words reach with the
  same indices.  Read, the two codewords are copied by ``CLA,DBL`` to a
  fresh pair ←Qn, from which CMCPY copies the element to CSTAR
  (`complex_element_value`); stored, the two places are found and
  freed, and CSTAR's codewords moved there one by one, each
  back-reference updated (`store_complex_element`), as p.95's template
  moves a pair.  VSPACE, MSPACE and MTAKE of a complex ARRAY mark both
  codewords with the a-bit (`mark_complex_array`).
"""

from __future__ import annotations

from typing import override

from ..asm import ap2_name
from .analyse import ProgramInfo, Storage, Symbol, rearrange_in
from .complex67 import DITTO_LABEL, Complex1967
from .library import ARRAY_MARK, Shape, Type
from .nodes import BinOp, Call, Complex, Erase, Expr, Name, Sub
from .nonscalar import minus

__all__ = ["ComplexNonScalar1967"]

_CSTAR = "CSTAR"
_RESULT = "RESUL"  # ap2_name("RESULT"): CSTAR for a complex non-scalar
_ROUTINES = {"+": "CMADD", "-": "CMSUB", "*": "CMMPY"}
_SPACES = frozenset({"CVSPA", "CMSPA", "CLENG", "CROW", "CCOL"})
"""The complex forms of VSPACE, MSPACE, LENGTH, ROW and COL (planner's
call 110), whose arguments go on the B6-list."""
_MARKED = frozenset({"CVSPA", "CMSPA", "CMTAK"})
"""The complex forms of VSPACE, MSPACE and MTAKE, which mark a complex
ARRAY's codewords first (reconstruction array-a-bit)."""


class ComplexNonScalar1967(Complex1967):
    """The complex vectors and matrices of `codegen67.Generator1967`."""

    def __init__(
        self, info: ProgramInfo, fast_callees: frozenset[str] = frozenset()
    ) -> None:
        self.held_pairs: set[str] = set()
        """The pairs ←Qn that hold computed complex non-scalar arguments
        (`hold_pair`), freed after each call (`release`)."""
        super().__init__(info, fast_callees)

    # -------------------------------------------------------- operands

    def complex_nonscalar(self, e: Expr) -> Symbol | None:
        """Return E's symbol if E names a complex vector or matrix that a
        routine can take by its codeword address.
        """
        sym = self.nonscalar(e)
        if sym is None or not self.is_complex(sym):
            return None
        return sym

    def pair_word(self, sym: Symbol) -> str:
        """Return the first of the two words that hold the complex vector
        or matrix SYM's codeword addresses, real then imaginary: its
        reference word, ditto's after it (1967 p.80), or its parameter
        word, the imaginary part's after it (p.83, p.91).  ``CLA,DBL``
        of it loads both.
        """
        if sym.storage is Storage.PARAMETER:
            return self.parameter_word(sym)
        return self.ref(sym)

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
            case Call():
                # A complex function's result is in CSTAR (LIB67 p.17),
                # and so is a program's complex non-scalar RESULT (1967
                # p.87; planner's call 106).
                self.call_into_accumulator(e)
            case Name(name=n):  # a complex function executed implicitly
                self.call_into_accumulator(Call(n, ()))
            case Sub():
                self.complex_element_value(e)
            case _:  # pragma: no cover - analysis types no other
                self.not_yet(f"the complex non-scalar {type(e).__name__}")

    def complex_element_value(self, sub: Sub) -> None:
        """Copy the complex ARRAY's element SUB to CSTAR: its two
        codewords, the real half's and ditto's, to a fresh pair ←Qn by
        ``CLA,DBL *A``, ``STO,DBL ←Qn`` (AL68 p.9), then CMCPY from ←Qn,
        ``CLA @←Qn,U->B2``, ``Z TSR *CMCPY,U->B1`` (p.95).  The pair holds
        copies, which only CMCPY reads.

        RECONSTRUCTION complex-array: how a complex ARRAY is stored and
        how GENIE code reaches its elements. Evidence: 1967 p.13 allows a
        complex ARRAY and p.94 makes a complex vector or matrix a pair of
        real ones, the imaginary part named ditto; LIB67 p.34 (CATAKE)
        and p.58 (CMTAKE) make complex arrays with ATAKE and MTAKE as
        support, and p.39 (CCONTROL) works on "the real then the
        imaginary part"; AL68 p.9 has a DBL order repeat through the
        next word; no page shows a complex ARRAY's storage or the code
        for its elements. Ours: two ARRAYs of one shape, the real parts'
        under the name and ditto's, made by the routines on each half in
        turn; an element is the pair of codewords at one place in the
        two, reached with the same indices through the two reference
        words; GENIE code copies the pair to a ←Qn to read it, and moves
        CSTAR's codewords to the two places one by one to store it.
        """
        text = self.element(sub, store=True)
        pair = self.new_pair()
        self.emit("CLA,DBL", text)
        self.emit("STO,DBL", pair)
        self.emit("CLA", "@" + pair, "U->B2")
        self.tsr(self.routine("CMCPY"), "U->B1", setu="Z")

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
        if self.is_complex(self.target_symbol(target)):
            self.complex_accumulate(rearrange_in(self.info, value))
            return
        super().make_accumulator(target, value)

    def target_symbol(self, target: Symbol | Sub) -> Symbol:
        """Return TARGET's symbol, an ARRAY's for its element."""
        if isinstance(target, Symbol):
            return target
        return self.symbol(target.base)

    @override
    def store_nonscalar(self, target: Symbol | Sub) -> None:
        """Store CSTAR in a complex vector or matrix by
        `store_complex_nonscalar`; the rest as
        `NonScalarWalk.store_nonscalar`.
        """
        if isinstance(target, Symbol) and self.is_complex(target):
            self.store_complex_nonscalar(target)
            return
        if isinstance(target, Sub) and self.is_complex(
            self.target_symbol(target)
        ):
            self.store_complex_element(target)
            return
        super().store_nonscalar(target)

    def store_complex_element(self, target: Sub) -> None:
        """Store CSTAR in the complex ARRAY's element TARGET, whose two
        codewords are at the same place in the real parts' block and
        ditto's (reconstruction complex-array).

        The places' addresses, ``CLA @*A`` and ``CLA @*A.`` with the
        indices loaded, are kept in a fresh pair ←Qn; each place's
        storage is freed through STEX, ``CLA ←Qn,U->B1``, ``Z TSR
        *+135,U->B2``; then each of CSTAR's codewords is moved to its
        place and its block's back-reference updated, as p.95's template
        moves a pair: ``CLA ←Qn,U->B1``, ``CLA CSTAR,U->B2``, ``CLA B2``,
        ``STO @B1``, ``Z STO @B2`` (CSTAR's half cleared), ``CLA
        B1,U->B2``, ``B1 RPA B2``.  PF is left alone, as ←Qn may be an
        RSEQ's private pair.
        """
        text = self.element(target, store=True)
        pair = self.new_pair()
        places = (pair, self.imaginary(pair))
        for at, place in zip(
            (text, self.imaginary(text)), places, strict=True
        ):
            self.emit("CLA", "@" + at)
            self.emit("STO", place)
        for place in places:
            self.emit("CLA", place, "U->B1")
            self.tsr(self.routine("stex"), "U->B2", setu="Z")
        cstar = self.cstar()
        for place, ref in zip(
            places, (cstar, cstar + DITTO_LABEL), strict=True
        ):
            self.emit("CLA", place, "U->B1")
            self.emit("CLA", ref, "U->B2")
            self.emit("CLA", "B2")
            self.emit("STO", "@B1")
            self.emit("STO", "@B2", setu="Z")
            self.emit("CLA", "B1", "U->B2")
            self.emit("RPA", "B2", setu="B1")

    def store_complex_nonscalar(self, target: Symbol) -> None:
        """Store CSTAR in TARGET by 1967 p.95's complex template.

        This is the template from its second part (planner's call 109;
        `make_accumulator` made the value in CSTAR, by CMCPY if named):

        ``CLA,DBL B,R->B1``, ``Z TSR *+135,U->B2``, ``NOP Z,B1-1``, ``Z
        TSR *+135,U->B2`` free the storage of both halves; then
        `cstar_to_b1`.  The STEX calls have no ``SPF *END+1`` after them,
        as printed.
        """
        if target.name == _RESULT:
            # RESULT of a complex non-scalar is CSTAR (1967 p.87), where
            # `make_accumulator` left the value: a named one copied by
            # CMCPY with B1 null (planner's call 106; INVERT words
            # 515-527).
            return
        self.emit("CLA,DBL", self.pair_word(target), "R->B1")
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
            self.emit("CLA,DBL", self.pair_word(sym), "R->B1")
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
        key = ap2_name(c.name)
        if key in _MARKED:
            self.mark_complex_array(c)
        if key not in _SPACES:
            super().call(c)
            return
        outer, self.held = self.held, []
        for arg in c.args:
            if self.type_of(arg) is not Type.COMPLEX:
                self.push(arg)
            else:
                self.push_complex(arg)
        self.tsr(self.routine(ap2_name(c.name)))
        self.release()
        self.held = outer

    def mark_complex_array(self, c: Call) -> None:
        """Mark both codewords of a complex ARRAY, C's first argument,
        with the a-bit before CVSPACE, CMSPACE or CMTAKE, as
        `codegen67.Generator1967.call_in_order` marks a real one's
        (reconstruction array-a-bit): ``CLA A,U->B1``, ``CLA B1``, ``ORU
        a-bit``, ``STO @B1``, then the same through ditto's word.
        """
        first = c.args[0] if c.args else None
        if not isinstance(first, Name):
            return
        sym = self.symbol(first.name)
        if sym.shape is not Shape.ARRAY or not self.is_complex(sym):
            return
        word = self.pair_word(sym)
        mark = self.constant(ARRAY_MARK, f"OCT {ARRAY_MARK:o}")
        for at in (word, self.imaginary_word(word)):
            self.emit("CLA", at, "U->B1")
            self.emit("CLA", "B1")
            self.emit("ORU", mark)
            self.emit("STO", "@B1")

    # -------------------------------------------------------- arguments

    def push_complex(self, arg: Expr) -> None:
        """Push the complex argument ARG as two words, the first
        addressing its real part and the second its imaginary part (1967
        p.80, p.91; LIB67 p.17).

        - A complex vector or matrix, or a complex parameter, pushes its
          two words, ``CLA+2 A,B6+1`` and ``CLA+2 A.,B6+1`` (ditto's
          reference word), or the parameter's two words.
        - A named complex scalar pushes its parts' addresses, ``Z BAU+2
          @*G,B6+1`` and ``Z BAU+2 @*G.,B6+1`` for an external, as an
          external real scalar's is pushed (p.88-89, p.91).
        - A computed complex scalar, an element, or a constant is stored
          in a fresh pair ←Qn, "then each part is treated like a
          non-complex parameter" (p.91): ``Z BAU+2 @←Qn,B6+1`` and
          ``Z BAU+2 @←Qn+1,B6+1``.
        - A computed complex vector or matrix is made in CSTAR and moved
          to a fresh pair ←Qn (`hold_pair`), which is pushed as
          ``*←Qn`` and ``*←Qn+1``, each with the ``*`` bit as a real
          ←Pn is (`NonScalarWalk.push`), and freed after the call
          (`release`).
        """
        sym = self.symbol(arg.name) if isinstance(arg, Name) else None
        if sym is not None and (
            sym.storage is Storage.PARAMETER or sym.shape is not Shape.SCALAR
        ):
            word = self.pair_word(sym)
            self.emit("CLA+2", word, "B6+1")
            self.emit("CLA+2", self.imaginary_word(word), "B6+1")
            return
        if self.shape_of(arg) is not Shape.SCALAR:
            pair = self.hold_pair(arg)
            for part in (pair, self.imaginary(pair)):
                self.emit("CLA", "@" + part, "U->B1")
                self.emit("BNA+2", self.star_word(), "B6+1", setu="B1")
            return
        at = self.pair_at(arg) if sym is not None else None
        if at is None:
            at = self.new_pair()
            self.complex_value(rearrange_in(self.info, arg))
            self.emit("STO,DBL", at)
        for part in (at, self.imaginary(at)):
            self.emit("BAU+2", "@" + part, "B6+1", setu="Z")

    def imaginary_word(self, word: str) -> str:
        """Return the word after WORD, a pair's first: ditto's reference
        word, or the next parameter word.
        """
        if word.startswith("PF"):
            return self.imaginary(word)
        return word + DITTO_LABEL

    def hold_pair(self, arg: Expr) -> str:
        """Leave the computed complex vector or matrix ARG at a fresh pair
        ←Qn: made in CSTAR, whose two codewords move there by the store
        template's second half (`cstar_to_b1`), as a real one is moved
        to ←Pn (`NonScalarWalk.hold`; 1967 p.91: "Complex quantities are
        stored as pairs named ←Q1, ←Q2, etc.").  ←Qn is null here, since
        `release` frees it after every call.
        """
        self.complex_accumulate(rearrange_in(self.info, arg))
        pair = self.new_pair()
        self.emit("CLA", "@" + pair, "U->B1")
        self.cstar_to_b1()
        self.held.append(pair)
        self.held_pairs.add(pair)
        return pair

    @override
    def release(self) -> None:
        """Free the complex pairs `hold_pair` filled for the call just
        made, both halves through STEX as ERASE frees them (1967 p.91:
        "A non-scalar at ←Pn is freed upon return"; p.95), U kept on the
        B6-list meanwhile; the real ←Pn as `NonScalarWalk.release`.
        """
        pairs = [name for name in self.held if name in self.held_pairs]
        self.held = [name for name in self.held if name not in pairs]
        super().release()
        if not pairs:
            return
        self.emit("STO", "B6", "B6+1")
        for pair in pairs:
            self.emit("CLA", "@" + self.imaginary(pair), "U->B1")
            self.free_pair_at_b1()
        if self.uses_pf:
            self.emit("SPF", "@*END+1")
        self.emit("CLA", "B6-1", "B6-1")

    @override
    def single(self, arg: Expr, key: str, target: str) -> None:
        """Push a single complex argument on the B6-list, as a group's
        would, not in T7: it is two words (1967 p.83: "Each complex
        parameter is counted as two parameters"; p.91).  The rest as
        `NonScalarWalk.single`.
        """
        if self.complex_argument(arg):
            self.push_complex(arg)
            self.tsr(target)
            return
        super().single(arg, key, target)

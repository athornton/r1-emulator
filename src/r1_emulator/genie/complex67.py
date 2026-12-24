"""The 1967 GENIE code generator's complex values.

`Complex1967` is the mixin of `codegen67.Generator1967` for complex
scalars (1967 p.23-26, p.80, p.96; LIB67 p.3, p.30-79; planner's calls
98, 102, 104 and 110).  It comes first in the generator's bases, so that
each of its methods sees a complex value before the real walk does, and
passes everything else on unchanged.

A complex scalar is two words, the real part, then the imaginary part
(LIB67 p.30).

- An internal one is two words after END, or two private words of an
  RSEQ (`pair_scratch`); a LET constant is its two words under its own
  name, and any other constant a pair ``←Kn`` (call 98).
- An external one has two reference words, its name's and then ditto's
  (``REF ←←←←←``) at +1 (1967 p.80; call 95): ``CLA,DBL *G`` and
  ``STO,DBL *G`` reach both parts, as a DBL order repeats for R "with
  the original F4 address + 1" (AL68 p.9), here the ditto's reference
  word.  An element of a complex vector or matrix is reached the same
  way, through the name's and ditto's codewords with the same indices.
- CMPLX, the complex scalar accumulator, is such an external (LIB67
  p.16; 1967 p.80 lists CMPLX and ditto among INVERT's reference words).

Operations (call 98): ``+ - * /`` are CADD, CSUB, CMPY and CDIV with the
operands' real-part addresses in B1 and B2; ``A^K`` is CXEXP for an
integer power, CFEXP for a floating one and CCEXP for a complex one, the
base's address in U and the power, or its address, in R.  The result is
in U, R and CMPLX.  An operand that is not a named scalar or a constant
is first put in a fresh pair ``←Qn`` (``←Q1``, ``←Q2``, ... numbered as
←Pn are), or left in CMPLX when nothing coded after it can change
CMPLX.  Unary minus is inline, ``CLA -x``, ``LDR -x+1`` (call 104); RE
and IM are a load of the part (call 110); MOD(A) pushes the addresses
of A's two parts and calls MOD (LIB67 p.17-19, p.117).  A complex value
is stored by ``STO,DBL`` (call 98).

Choices where the manuals are silent (each is also noted where it is
made):

- A real or integer operand of a complex operation is made a pair with
  a zero imaginary part, and the complex routine called (1967 p.25 rule
  8 makes the result complex, and gives no mixed routine).
- A real value stored into a complex name is ``LDR @Z``, then the store
  (1967 p.96: "made complex, with a zero imaginary part"; call 102).
- An element of a complex vector or matrix is stored by one
  ``STO,DBL`` through the name's reference word, which reaches the
  ditto's block too (AL68 p.9), not by two stores.

Parameters and results (1967 p.83, p.87, p.91; planner's call 106): a
complex parameter is two words, the real part's address then the
imaginary part's, so ``*PF+k`` reaches its value with a DBL order
(`imaginary`); a complex scalar RESULT is stored in CMPLX, and the caller
loads U and R from CMPLX after the call.  Arguments are pushed by
`complexns67.ComplexNonScalar1967.push_complex`.  Within one compile a
complex argument must meet a complex parameter (`complex_parameters`;
our check).

Complex vectors, matrices and ARRAYs are
`complexns67.ComplexNonScalar1967`'s, which extends this mixin.  A
complex ARRAY's element's element, ``(A_J)_K``, is a complex scalar
(`complex_array_element`).

Input and output (planner's calls 99-101): a complex item of a list is
two parameter words, the second named ditto (`io_words`); a complex
argument of SCRIBE or PRESCRIBE is two words and fills two dummies
(`argument_words`).
"""

from __future__ import annotations

import re
from typing import override

from ..asm import ap2_name, name_word
from ..spirel import DITTO
from ..word import float_word
from .analyse import ProgramInfo, Storage, Symbol, rearrange_in
from .analyse_complex import parameter_width
from .dialect import GenieError
from .iolist import ParameterWord, parameter_word_text
from .library import (
    COMPLEX_FORMS_1967,
    COMPLEX_RESULT_1967,
    GENERIC_NONSCALAR,
    Shape,
    Type,
)
from .nodes import (
    ArrayRef,
    BinOp,
    Call,
    Complex,
    Equation,
    Expr,
    Name,
    Neg,
    Num,
    Power,
    Pred,
    Sub,
)
from .nonscalar import NonScalarWalk
from .text67 import Text1967

__all__ = ["DITTO_LABEL", "Complex1967"]

DITTO_LABEL = "."
"""What a ditto reference word's label adds to its name's label: the
label of G's ditto word is ``G.``, of X's (label ``X.``) ``X..``.  A
name's own label may end in ``.`` too (``TT.``, ``ABCD.`` for ABCDe), so
ditto's are known by `ditto_refs`, not by the ``.``."""

NOT_SCALAR = "a complex vector or matrix as a scalar operand"
"""What `Complex1967.scalar_operands` refuses; analysis leaves none."""

_CMPLX = "CMPLX"
_RESULT = "RESUL"  # ap2_name("RESULT"): CMPLX for a complex scalar (p.87)
_PAIR = 2  # the words of a complex value (1967 p.91)
_PF_WORD = re.compile(r"(\*?)PF(?:([+-])d(\d+))?")
"""A parameter's operand (``*PF+d2``), or an RSEQ's private word."""
_CMPLX_AT = "*" + _CMPLX  # CMPLX's operand (`Complex1967.cmplx`)
_ROUTINES = {"+": "CADD", "-": "CSUB", "*": "CMPY", "/": "CDIV"}
_POWERS = {Type.INTEGER: "CXEXP", Type.FLOAT: "CFEXP", Type.COMPLEX: "CCEXP"}
_REAL_PARTS = frozenset({"RE", "IM", "MOD"})  # LIB67 p.3: real results
_COMPLEX_ROUTINES = frozenset(COMPLEX_FORMS_1967) | frozenset(
    GENERIC_NONSCALAR.values()
)
"""The complex routines analysis switches a generic call to (planner's
call 110), and the complex scalar routines (LIB67 p.3)."""


class Complex1967(NonScalarWalk, Text1967):
    """The complex values of `codegen67.Generator1967`."""

    def __init__(
        self, info: ProgramInfo, fast_callees: frozenset[str] = frozenset()
    ) -> None:
        self.q_count = 0
        """The pairs ←Qn so far (planner's call 98)."""
        self.constant_pairs: dict[tuple[int, int], str] = {}
        """Each complex constant's two words -> its pair ←Kn (call 98)."""
        self.ditto_refs: set[str] = set()
        """The labels of ditto's reference words in `refs` (`pair_ref`)."""
        super().__init__(info, fast_callees)

    # -------------------------------------------------------- storage

    def pair_scratch(self, label: str) -> str:
        """Return the operand of a two-word pair the program writes, kept
        after END under LABEL (an RSEQ's: `codegen67`).
        """
        return self.keep(label, "OCT 0\n OCT 0")

    def pair_ref(self, sym: Symbol) -> str:
        """Return the label of a complex external's reference word, with
        ditto's after it (1967 p.80; planner's call 95).

        The reference words are laid out in the reverse of their first
        use (`codegen67.Generator1967.layout`), so ditto's is taken
        first: it then sits at the name's +1.
        """
        star = sym.function or sym.shape is not Shape.SCALAR
        label = self.label(sym.name)
        if sym.name not in self.refs:
            self.refs[label + DITTO_LABEL] = star
            self.ditto_refs.add(label + DITTO_LABEL)
        return self.ref_name(sym.name, star=star)

    @override
    def ref(self, sym: Symbol) -> str:
        """Give a complex external's reference word ditto's after it; a
        complex function's is one word, its program's (1967 p.91).
        """
        if sym.type is Type.COMPLEX and not sym.function:
            if sym.fixed is not None:
                return self.fixed_pair_ref(sym, sym.fixed)
            return self.pair_ref(sym)
        return super().ref(sym)

    def fixed_pair_ref(self, sym: Symbol, address: int) -> str:
        """Return the label of the two constant words that stand for a
        complex external's reference words when ``LET #G=+n`` fixes its
        address (1967 p.18-19): the real part's at n, ditto's at n+1
        (user's ruling, 2026-12-23).

        A double operand's name and ditto are consecutive (SP68 p.48),
        and a DBL order reaches the address and the next (AL68 p.9), so
        ditto's word is the next.  Each word is what the loader would
        have linked (1964 p.49-51; SP68 p.34, as `emit.Emitter.ref`): the
        name, ditto's for the second (1967 p.80), the ``*`` bit of a
        codeword address, and the address.  The second word is labelled
        as ditto's reference word is (`DITTO_LABEL`).
        """
        star = sym.shape is not Shape.SCALAR
        label = self.label(sym.name)
        real = name_word(sym.name, star=star) | address
        ditto = name_word(DITTO, star=star) | (address + 1)
        return self.keep(
            label, f"OCT {real:o}\n{label}{DITTO_LABEL} OCT {ditto:o}"
        )

    @override
    def storage_label(self, sym: Symbol) -> str:
        """Keep a complex internal as two words, and a complex LET
        constant as two DEC words, under its name.
        """
        if sym.type is Type.COMPLEX and sym.storage is Storage.INTERNAL:
            return self.pair_scratch(self.label(sym.name))
        if sym.pair is not None:
            re, im = sym.pair
            return self.keep(
                self.label(sym.name), f"DEC {re + 0.0!r}\n DEC {im + 0.0!r}"
            )
        return super().storage_label(sym)

    def constant_pair(self, re: float, im: float) -> str:
        """Return the label of the two-word constant ``re+/im``, ←Kn
        (planner's call 98).
        """
        re, im = re + 0.0, im + 0.0  # no minus zero
        words = (float_word(re), float_word(im))
        if words not in self.constant_pairs:
            label = f"←K{len(self.constant_pairs) + 1}"
            self.constant_pairs[words] = label
            self.keep(label, f"DEC {re!r}\n DEC {im!r}")
        return self.constant_pairs[words]

    def new_pair(self) -> str:
        """Return a fresh pair ←Qn (planner's call 98)."""
        self.q_count += 1
        return self.pair_scratch(f"←Q{self.q_count}")

    def cmplx(self) -> str:
        """Return CMPLX's operand, through its reference word."""
        sym = Symbol(_CMPLX, Type.COMPLEX, Shape.SCALAR, Storage.EXTERNAL)
        return "*" + self.pair_ref(sym)

    @staticmethod
    def imaginary(at: str) -> str:
        """Return the operand of the imaginary part of the pair whose real
        part is the operand AT: through the next parameter word for a
        complex parameter (``*PF+d1`` for ``*PF``; 1967 p.83, p.91), the
        next private word in an RSEQ (``PF+d3`` for ``PF+d2``), ditto's
        reference word for an external, and the next word otherwise.
        """
        if (m := _PF_WORD.fullmatch(at)) is not None:
            k = int(m[3] or 0) * (-1 if m[2] == "-" else 1) + 1
            word = "PF" if k == 0 else f"PF+d{k}" if k > 0 else f"PF-d{-k}"
            return m[1] + word
        if at.startswith("*"):
            return at + DITTO_LABEL
        return at + "+1"

    # -------------------------------------------------------- types

    @override
    def type_of(self, e: Expr) -> Type:
        """Complex if either operand is (1967 p.25 rule 8); RE, IM and MOD
        are real (LIB67 p.3); the rest as `Generator.type_of`.
        """
        match e:
            case Complex():
                return Type.COMPLEX
            case BinOp(left=lhs, right=rhs) | Power(base=lhs, exponent=rhs):
                if Type.COMPLEX in (self.type_of(lhs), self.type_of(rhs)):
                    return Type.COMPLEX
            case Call(name=n) if ap2_name(n) in COMPLEX_RESULT_1967:
                return Type.COMPLEX  # FTRAN's spectrum (LIB67 p.91)
            case Call(name=n) if (key := ap2_name(n)) in _COMPLEX_ROUTINES:
                lib = COMPLEX_FORMS_1967.get(key)
                if lib is not None and isinstance(lib.result, Type):
                    return lib.result  # CLENG, CROW, CCOL: integer
                return Type.FLOAT if key in ("MRE", "MIM") else Type.COMPLEX
            case _:
                pass
        return super().type_of(e)

    @override
    def shape_of(self, e: Expr) -> Shape:
        """``x+/y`` has its parts' shape (1967 p.23), and a complex
        routine its argument's; the rest as `NonScalarWalk.shape_of`.
        """
        match e:
            case Complex(re=re):
                return self.shape_of(re)
            case Call(name=n, args=(first, *_)) if (
                key := ap2_name(n)
            ) in _COMPLEX_ROUTINES:
                lib = COMPLEX_FORMS_1967.get(key)
                if lib is not None and isinstance(lib.result, Type):
                    return Shape.SCALAR
                if key == "CSOLN":  # a vector, from a matrix (LIB67 p.72)
                    return Shape.VECTOR
                return self.shape_of(first)
            case _:
                return super().shape_of(e)

    def is_complex(self, sym: Symbol) -> bool:
        """Say whether SYM is complex."""
        return sym.type is Type.COMPLEX

    def scalar_operands(self, *exprs: Expr) -> None:
        """Refuse a vector or matrix operand of a scalar complex operation
        (`complexns67` codes the products of two vectors).
        """
        if any(self.shape_of(e) is not Shape.SCALAR for e in exprs):
            raise AssertionError(NOT_SCALAR)

    # -------------------------------------------------------- values

    @override
    def gen(self, e: Expr, want: Type, *, top: bool = False) -> None:
        """Leave a complex value in U and R (`complex_value`); the rest as
        `Generator.gen`.
        """
        if want is Type.COMPLEX or self.type_of(e) is Type.COMPLEX:
            self.complex_value(e)
            return
        super().gen(e, want, top=top)

    def complex_value(self, e: Expr) -> None:
        """Leave E's value in U (real part) and R (imaginary part), and,
        after an operation, in CMPLX (LIB67 p.30).  A real or integer E
        is floated and gets a zero imaginary part (1967 p.96).
        """
        if self.type_of(e) is not Type.COMPLEX:
            self.gen(e, Type.FLOAT, top=True)
            self.emit("LDR", "@Z")
            return
        if (at := self.pair_at(e)) is not None:
            self.emit("CLA,DBL", at)
            return
        self.computed(e)

    def computed(self, e: Expr) -> bool:
        """Leave the complex value E, which has no operand of its own, in
        U and R; return whether CMPLX holds it too.
        """
        match e:
            case BinOp(op=op, left=lhs, right=rhs):
                self.scalar_operands(lhs, rhs)
                self.operation(_ROUTINES[op], lhs, rhs)
                return True
            case Power():
                self.complex_power(e)
                return True
            case Neg(e=x):
                # Inline (planner's call 104): CLA -x, LDR -x+1.
                at = self.complex_operand(x)
                self.emit("CLA", "-" + at)
                self.emit("LDR", "-" + self.imaginary(at))
                return False
            case Complex(re=re, im=im):
                self.scalar_operands(re, im)
                self.cartesian(re, im)
                return False
            case Sub():
                self.emit("CLA,DBL", self.complex_element(e, store=False))
                return False
            case ArrayRef():
                self.emit("CLA,DBL", self.complex_array_element(e))
                return False
            case Call():
                # A program's complex RESULT is left in CMPLX (1967 p.87;
                # planner's call 106); the END sequence's ``T7 TRA PF``
                # sets U from T7, so U and R are loaded from CMPLX.  A
                # complex routine not yet generated is refused by `call`.
                self.call(e)
                self.emit("CLA,DBL", self.cmplx())
                return True
            case Name(name=n):  # a complex function executed implicitly
                return self.computed(Call(n, ()))
            case _:  # pragma: no cover - analysis types no other
                raise AssertionError(e)

    def pair_at(self, e: Expr) -> str | None:
        """Return the operand of E's real part if E needs no code: a
        named complex scalar, a complex LET constant, or a constant
        ``x+/y``.  A complex function's name is a call (`computed`).
        """
        match e:
            case Name(name=n):
                sym = self.symbol(n)
                if not self.is_complex(sym) or sym.function:
                    return None
                if sym.shape is not Shape.SCALAR:
                    raise AssertionError(NOT_SCALAR)
                match sym.storage:
                    case Storage.INTERNAL | Storage.CONSTANT:
                        return self.storage_label(sym)
                    case Storage.EXTERNAL:
                        return "*" + self.ref(sym)
                    case Storage.PARAMETER:
                        # Its two words, real then imaginary (1967 p.91).
                        return self.parameter_operand(sym)
                    case _ if sym.name == _RESULT:
                        return self.cmplx()  # 1967 p.87
                    case _:  # pragma: no cover - no other complex scalar
                        raise AssertionError(sym.name)
            case Complex(re=re, im=im):
                parts = _constant(re), _constant(im)
                if parts[0] is None or parts[1] is None:
                    return None
                return self.constant_pair(parts[0], parts[1])
            case _:
                return None

    def complex_operand(self, e: Expr) -> str:
        """Return the operand of the real part of a pair holding E's
        value, the imaginary part at +1 (planner's call 98): a named
        scalar, a constant, ←Qn, or CMPLX after an operation.  A real
        or integer E is a pair with a zero imaginary part: a constant
        ←Kn, or ←Qn.
        """
        if (at := self.pair_at(e)) is not None:
            return at
        if self.type_of(e) is not Type.COMPLEX:
            if (x := _constant(e)) is not None:
                return self.constant_pair(x, 0.0)
            self.complex_value(e)
        elif self.computed(e):
            return self.cmplx()
        pair = self.new_pair()
        self.emit("STO,DBL", pair)
        return pair

    def kept(self, at: str, later: Expr) -> str:
        """Return the operand AT, copied from CMPLX to a fresh ←Qn if the
        code of LATER may change CMPLX (a call, a power, or a complex
        operation); U and R still hold it.
        """
        if at != _CMPLX_AT or not self.changes_cmplx(later):
            return at
        pair = self.new_pair()
        self.emit("STO,DBL", pair)
        return pair

    def changes_cmplx(self, e: Expr | Pred) -> bool:
        """Say whether E's code may call a routine, which may change
        CMPLX: a call, a function's name, a power or a complex operation.
        """
        match e:
            case Call() | Power():
                return True
            case Name(name=n):
                return self.symbol(n).function
            case BinOp(left=lhs, right=rhs):
                return (
                    self.type_of(e) is Type.COMPLEX
                    or self.changes_cmplx(lhs)
                    or self.changes_cmplx(rhs)
                )
            case Complex(re=lhs, im=rhs):
                return self.changes_cmplx(lhs) or self.changes_cmplx(rhs)
            case Neg(e=x):
                return self.changes_cmplx(x)
            case Sub(indices=ix):
                return any(self.changes_cmplx(i) for i in ix)
            case _:
                return not isinstance(e, Num)

    def cartesian(self, re: Expr, im: Expr) -> None:
        """Leave ``re+/im`` in U and R, each part floated (1967 p.23 rule
        2): the real part, then ``LDR`` of the imaginary part's operand;
        or the imaginary part brought to R by ``LDR U`` before the real
        part's operand is loaded; or both computed, the imaginary part
        kept in a temporary (`Generator.save`) meanwhile.
        """
        if (im_at := self.operand(im, Type.FLOAT)) is not None:
            self.gen(re, Type.FLOAT, top=True)
            self.emit("LDR", im_at)
            return
        self.gen(rearrange_in(self.info, im), Type.FLOAT, top=True)
        if (re_at := self.operand(re, Type.FLOAT)) is not None:
            self.emit("LDR", "U")
            self.emit("CLA", re_at)
            return
        temp = self.save()
        self.gen(rearrange_in(self.info, re), Type.FLOAT, top=True)
        if temp == "B6":
            self.emit("LDR", "B6-1", "B6-1")
        else:
            self.emit("LDR", temp)
            self.free.append(temp)
            self.free.sort()

    def operation(self, routine: str, left: Expr, right: Expr) -> None:
        """``left op right`` by ROUTINE, CADD, CSUB, CMPY or CDIV: the
        operands' real-part addresses in B1 and B2 (LIB67 p.30, p.74,
        p.55, p.44; planner's call 98).
        """
        a = self.kept(self.complex_operand(left), right)
        b = self.complex_operand(right)
        self.emit("CLA", "@" + a, "U->B1")
        self.emit("CLA", "@" + b, "U->B2")
        # The result is in CMPLX, whose reference words come before the
        # routine's (INVERT line 45: CMPLX at 77761-2, CDIV at 77760,
        # 1967 p.80; our reading).
        self.cmplx()
        self.tsr(self.routine(routine))

    def complex_power(self, e: Power) -> None:
        """``A^K`` of a complex A or K (LIB67 p.79, p.46, p.37): CXEXP
        with R the integer power, CFEXP with R the floating power, CCEXP
        with R's address part the complex power's address; U's address
        part is the base's address.  A real base of a complex power is a
        pair with a zero imaginary part.
        """
        self.scalar_operands(e.base, e.exponent)
        kind = self.type_of(e.exponent)
        base = self.kept(self.complex_operand(e.base), e.exponent)
        if kind is Type.COMPLEX:
            power = self.complex_operand(e.exponent)
            self.emit("CLA", "@" + power, "U->R")
        elif (text := self.operand(e.exponent, kind)) is not None:
            self.emit("LDR", text)
        else:
            self.gen(rearrange_in(self.info, e.exponent), kind, top=True)
            self.emit("LDR", "U")
        self.emit("CLA", "@" + base)
        self.tsr(self.routine(_POWERS[kind]))

    def complex_element(self, sub: Sub, *, store: bool) -> str:
        """Load SUB's indices; return the operand of its real part, whose
        imaginary part a DBL order reaches through ditto's reference
        word (AL68 p.9; 1967 p.80).
        """
        return self.element(sub, store=store)

    def complex_array_element(self, e: ArrayRef) -> str:
        """``(A_J)_K`` of a complex ARRAY A: return the operand of element
        K of A's element J, whose imaginary part a DBL order reaches (1967
        p.26 rule 12; AL68 p.9).

        As a real one's (`NonScalar1967.array_element`, planner's call
        47), element J's codeword addresses, each with the ``*`` bit, are
        kept, here in a fresh pair ←Qn, the real half's, then ditto's,
        which A's and ditto's reference words reach with the same indices
        (`complexns67`); then K's indices are loaded, and ``*←Qn`` reaches
        the real part and, by DBL, ``*←Qn+1`` the imaginary part.
        """
        text = self.element(e.inner, store=False)
        pair = self.new_pair()
        star = self.star_word()
        for at, word in (
            (text, pair),
            (self.imaginary(text), self.imaginary(pair)),
        ):
            self.emit("CLA", "@" + at)
            self.emit("ORU", star)
            self.emit("STO", word)
        self.indices(e.indices, store=False)
        return "*" + pair

    # -------------------------------------------------------- RE, IM, MOD

    @override
    def call(self, c: Call) -> None:
        """RE and IM inline, MOD by name (planner's call 110; LIB67 p.3,
        p.117).  The other complex functions are called as any
        library function is (`Generator.call`): each complex argument two
        words on the B6-list (LIB67 p.17; `push_complex`), a complex
        scalar result in CMPLX, a complex vector or matrix in CSTAR, and
        MRE's and MIM's in U* (LIB67 p.17, p.122, p.111).
        """
        key = ap2_name(c.name)
        if key in _REAL_PARTS:
            (arg,) = c.args
            self.scalar_operands(arg)
            at = self.complex_operand(arg)
            if key == "MOD":
                # Two words on the B6-list (LIB67 p.17-19).
                self.emit("BAU+2", "@" + at, "B6+1", setu="Z")
                self.emit("BAU+2", "@" + self.imaginary(at), "B6+1", setu="Z")
                self.tsr(self.routine("MOD"))
            else:
                self.emit("CLA", self.imaginary(at) if key == "IM" else at)
            return
        if key not in self.library:
            self.complex_parameters(c)
        super().call(c)

    def complex_argument(self, arg: Expr) -> bool:
        """Say whether ARG, an argument, is complex, and so two words
        (1967 p.91).  A function passed by its name alone (1967 p.16) is
        one word, its ``*`` codeword address.
        """
        if isinstance(arg, Name):
            sym = self.info.symbols.get(ap2_name(arg.name))
            if sym is None or sym.function:
                return False
        return self.type_of(arg) is Type.COMPLEX

    def complex_parameters(self, c: Call) -> None:
        """Refuse a call of a program of the compile whose complex and
        real parameters the arguments do not match.

        A complex argument is two words and a complex parameter takes
        two (1967 p.83, p.91), so a mismatch would shift every word
        after it, and a single real argument would go to T7 where two
        words on the B6-list are read.  The manuals give no check and no
        conversion; within one compile the compiler sees both sides, so
        it is an error here (our choice).  A program compiled apart is
        not checked.
        """
        params = self.info.callees.get(ap2_name(c.name), [])
        for k, (arg, param) in enumerate(zip(c.args, params, strict=False)):
            want = parameter_width(param) == _PAIR
            if self.complex_argument(arg) != want:
                what = "complex" if want else "not complex"
                raise GenieError(
                    self.line,
                    f"argument {k + 1} of {c.name}: its parameter "
                    f"{param.name} is {what}, and a complex value is two "
                    "words (1967 p.91)",
                )

    # -------------------------------------------------------- stores

    @override
    def equation(self, eq: Equation) -> None:
        """``G = E`` and ``A_(I,J) = E`` with G or A complex: E's value,
        then `store_complex`; the rest as `Generator.equation`.
        """
        if not self.complex_target(eq.target):
            super().equation(eq)
            return
        self.complex_value(rearrange_in(self.info, eq.value))
        self.store_complex(eq.target)

    def complex_target(self, target: Name | Sub) -> bool:
        """Say whether TARGET is a complex scalar or element; a complex
        vector or matrix, or a complex ARRAY's element, is stored as a
        non-scalar (`store_nonscalar`).
        """
        name = target.base if isinstance(target, Sub) else target.name
        sym = self.symbol(name)
        if not self.is_complex(sym) or sym.shape is Shape.ARRAY:
            return False
        return isinstance(target, Sub) or sym.shape is Shape.SCALAR

    def store_complex(self, target: Name | Sub) -> None:
        """Store U and R in TARGET by ``STO,DBL`` (planner's call 98).

        An element's indices are loaded while the value waits in a fresh
        ←Qn, as a real element's value waits on the B6-list (SUBR words
        170-173); then ``CLA,DBL ←Qn`` and ``STO,DBL`` through the
        element's reference word, which reaches ditto's block too (AL68
        p.9; our choice, where the plan has two stores).
        """
        if isinstance(target, Name):
            at = self.pair_at(target)
            if at is None:  # pragma: no cover - `complex_target` checked
                raise AssertionError(target)
            self.emit("STO,DBL", at)
            return
        pair = self.new_pair()
        self.emit("STO,DBL", pair)
        at = self.complex_element(target, store=True)
        self.emit("CLA,DBL", pair)
        self.emit("STO,DBL", at)

    @override
    def store_u(self, target: Name | Sub) -> None:
        """Store a complex value, in U and R, by `store_complex`."""
        if self.complex_target(target):
            self.store_complex(target)
            return
        super().store_u(target)

    @override
    def cond_assign(
        self,
        target: Name | Sub,
        cases: tuple[tuple[Expr, Pred | None], ...],
    ) -> None:
        """``G = E1 if P1, ..., En+1`` with G complex: each real case is
        made complex (1967 p.96), so that each leaves U and R set for
        the one store; the rest as `Commands.cond_assign`.
        """
        if self.complex_target(target):
            cases = tuple(
                (
                    v
                    if self.type_of(v) is Type.COMPLEX
                    else Complex(v, Num(0.0, "float")),
                    p,
                )
                for v, p in cases
            )
        super().cond_assign(target, cases)

    # ------------------------------------------------- input and output

    @override
    def io_words(self, verb: str, name: str) -> list[ParameterWord]:
        """Give a complex item two parameter words: its own, then one
        named ditto (``←←←←←``) addressing the imaginary part, as a second
        item (planner's calls 99 and 100).

        The ditto word's address is the imaginary part's as `imaginary`
        gives it: ditto's reference word (``G.``) for an external, the
        next parameter word for a parameter (``*PF+d3`` after ``*PF+d2``,
        ``PF+d3`` after ``PF+d2``; 1967 p.91), and the next word for an
        internal, a LET constant or an RSEQ's ``←IOn`` copy.

        RECONSTRUCTION complex-data: how a list's complex value is read,
        punched and passed. Evidence: 1967 p.39-40 make PRINT of a
        complex value "two items", the real part under the name and the
        imaginary part under "ditto"; p.80 and SP68 p.48 make ditto the
        second component of a double operand; p.38 (DATA), p.39-40 (PUNCH
        and READ), p.41 (DPUNCH) and LIB67 p.95 (INPUT and OUTPUT) say
        nothing of complex values. Ours: every verb takes a complex item
        as the same two items, the real part, then the imaginary part
        named ditto, each in its usual form: DATA reads two numbers for a
        scalar and two vector or matrix records for a vector or matrix
        (SL14 off prints ``DATA ←←←←←`` before the second); PUNCH punches
        two blocks, the second named ditto, which READ reads back by that
        name; DPUNCH punches the two halves as DATA reads them; and the
        user's INPUT or OUTPUT program is entered twice, the second time
        with ditto's name and the imaginary part's address in T7.
        """
        words = super().io_words(verb, name)
        sym = self.symbol(name)
        if not self.is_complex(sym) or sym.function:
            return words
        address = self.io_address(verb, sym)
        if sym.storage is Storage.EXTERNAL:
            ditto = address + DITTO_LABEL
        else:
            ditto = self.imaginary(address)
        return [*words, parameter_word_text(DITTO, ditto)]

    @override
    def io_copies_of(self, name: str) -> list[tuple[str, str]]:
        """Copy a complex RSEQ private's two words, to ``←IOn`` and
        ``←IOn+1`` (reconstruction rseq-io-copy; `codegen67` keeps two
        words for it).
        """
        copies = super().io_copies_of(name)
        if copies and self.is_complex(self.symbol(name)):
            private, word = copies[0]
            copies.append((self.imaginary(private), word + "+1"))
        return copies

    @override
    def argument_words(self, arg: Expr) -> int:
        """Count a complex argument of SCRIBE or PRESCRIBE as two words
        (1967 p.91; planner's call 101).
        """
        return _PAIR if self.complex_argument(arg) else 1


def _constant(e: Expr) -> float | None:
    """Return the value of a decimal number, signed or not, else None."""
    match e:
        case Num(value=v, kind=kind) if kind != "octal":
            return float(v)
        case Neg(e=Num(value=v, kind=kind)) if kind != "octal":
            return -float(v)
        case _:
            return None

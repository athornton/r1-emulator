"""The 1967 GENIE code generator: one program's AP1 text.

`Generator1967` writes a program in the templates of the 1967 manual's
coding conventions (1967 p.83-103) and PFIT's compile listing and
back-translation (p.59-64), under the 1968 SPIREL (`spirel.Spirel1968`).
The walk is `codegen.Generator`'s; this module gives the 1967 hooks.

Layout (planner's calls 43 and 44): the reference words before word 1,
as AP1 ``REF`` lines after ``NAME ORG`` (AL p.38), so the k words sit at
-(k-1) ... 0, the first used at 0 (PFIT: LENGT at 77777, p.59); then the
←BGIN sequence, the code, the END sequence; then the declared internals
in declaration order, then the other internals and constants in order of
first use (PFIT ``.N .M .H .J .I ←TW47``, p.59).  Scalar externals have
no ``*`` bit; non-scalars, programs and library routines have it.

Frame (p.83-86; p.59 and ML p.105 give the octal): as 1964's, except that
a single scalar parameter is stored under its own name (``T7 STO P``),
not at ←T7ST.  A recursive program (RSEQ) keeps its PF setting, its p
parameters and its i private words on the B6-list (p.84-86): parameters
at PF-p ... PF-1, privates (internal scalars, a single scalar parameter,
←Pn, ←INCk, ←FINk) at PF+1 ... PF+i.  An ORG program has no prologue
and ends ``TRA Z`` (p.49).

Calls (p.91, p.94-95; p.61-64): the library and other programs are
called by name, ``TSR *REF`` through the program's reference word; only
STEX, SAVE and UNSAVE keep their numbers (*135 *136 *137).  ROW calls
LENGT, as PFIT's ``h = ROW(XDATA)`` does (p.61 words 14-15).  Several
arguments are pushed as PFIT pushes them (p.62-64): ``CLA+2 PF+k-1,B6+1``
for a parameter's word, ``Z BAU+2 @L,B6+1`` for an internal's address and
``Z BAU+2 @*X,B6+1`` for an external scalar's.

Choices where the manual is silent (each is also noted where it is made):

- A load of the integer 1, -1 or 0, or of 0.0, folds into the SETU of a
  store or an add that follows it (``I STO``, ``I FAD->``, ``I ADD``,
  ``Z STO``), as PFIT's code has it (p.59 ←FORk, ←RPTk, SUMM); PFIT shows
  no unfolded form.
- A relation between a scalar and a non-scalar compiles as FALSE for
  ``=`` and TRUE for ``/=`` (planner's call 23).
- Integer arguments of the elementary functions and FIX are floated, as
  in 1964.
- In an AP2 line, a parameter's name stands for its word, ``PF+k-1``
  (PFIT line 14, ``XDATA``, is ``PF`` at p.61 word 30).
- A relation used as a value loads the TRUE or FALSE constant after
  its test (planner's call 38; `Generator.relation_value`).
- Register names used as private names, ``B6 I PF R S U X``, are spelled
  with a trailing ``.`` in AP1 (planner's call 42); in AP2 lines they
  stay registers.

Commands (1967 p.35, p.42, p.44; planner's calls 20, 36, 37, 46, 53):
``A^k`` of SL or a Boolean is p.99's LUR template; ``SET`` is SLN or SLF
of each light; ``PAGE k`` the printer's spacing order; ``ERASE`` STEX of
each name (p.95).  A function passed as an argument is its ``*``
codeword's word; a function parameter is called ``TSR *PF+k-1``.  An AP2
octal operand too long for an address becomes a constant.

Printing with a format (1967 p.41-42, p.46; LIB67 p.132-143; planner's
calls 33 and 35): a FORMAT is its header and text words where written;
SCRIBE and PRESCRIBE push their arguments, the FORMAT's address and
minus their number, and are called by name; TITLE is a FORMAT kept
after the storage and a SCRIBE of it.

Input and output (1967 p.38-43; LIB67 p.164): ``SB1 @op`` and ``TRA
*←INOU``, the parameter words of planner's call 8 and a null word, with
LIB67's operation numbers (planner's call 30).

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

Not generated yet (``not implemented yet: ... (milestone 3)``): a
product of an ARRAY's element and another non-scalar inside a larger
formula (``W = M*Q_1 + V``; a product that is the whole right side,
``S = Q_1*V`` or ``W = M*Q_1``, is generated); a conditional vector or
matrix equation (1967 p.28); a call of a program whose parameter is
fast; and PRINT, DATA, PUNCH and READ of a fast parameter or of an
RSEQ's private word.
"""

from __future__ import annotations

import re
from typing import NoReturn, override

from .. import isa
from ..asm import ap2_name, is_operation
from ..word import WORD_MASK, float_word
from .analyse import ProgramInfo, Storage, Symbol, rearrange_in
from .codegen import Generator
from .dialect import GenieError
from .emit import Order, negated, pf
from .library import Shape, Type
from .matrices import ARRAY_MARK
from .nodes import (
    Abs,
    ArrayRef,
    BinOp,
    Call,
    Equation,
    Erase,
    Expr,
    Format,
    Infer,
    Io,
    Name,
    Neg,
    Not,
    Num,
    Page,
    Power,
    Pred,
    Rel,
    SetLights,
    Stmt,
    Sub,
    Title,
)
from .rules import RULES_1967
from .scribe import format_words

__all__ = ["Generator1967"]

_STEX, _SAVE, _UNSAVE = 0o135, 0o136, 0o137  # SP68 p.72-73; 1967 p.83
_NUMBERED = {"stex": _STEX, "save": _SAVE, "unsave": _UNSAVE}
_BY_NAME = {  # runtime routines, called by name (LIB67 p.3)
    "copy": "MCOPY",  # 1967 p.95
    "int^int": "FXEXP",  # planner's call 40; LIB67 p.92
    "float^float": "FLEXP",  # LIB67 p.89
    "scalar product": "MMPY",
    "scale": "SMMPY",  # 1967 p.64 word 276
    "io": "←INOU",  # LIB67 p.164
    "ROW": "LENGT",  # 1967 p.61 words 14-15
}
_IO_OPS = {  # (B1) for ←INOU: LIB67 p.164; planner's call 30
    "DPUNCH": 0,
    "READ": 1,
    "PRINT": 2,
    "PUNCH": 3,
    "DATA": 4,
    "INPUT": 5,
    "OUTPUT": 6,
    "DISPLAY": 7,
    "ACCEPT": 0o10,
}
# (B1) for a list's matrices, our extension (planner's call 30): DATA,
# and INPUT and OUTPUT, whose user program is told the shape (call 48).
_MATRICES = {"DATA": 0o14, "INPUT": 0o15, "OUTPUT": 0o16}
_STAR = 1 << 23  # the * bit of an indirect word (bit 31)
_SETU_CONSTANTS = {"@d1": "I", "-@d1": "-I", "@d0": "Z"}
_TAKES_SETU = frozenset(
    {"STO", "ADD", "SUB", "BUS", "BUS+2", "FAD", "FAD->", "FSB", "BSF"}
)
_FLOATED_ARGS = frozenset(
    name
    for name, lib in RULES_1967.library.items()
    if lib.args == (Shape.SCALAR,) and lib.result is Type.FLOAT
) - {"FLOAT"} | {"FIX"}
_NAME = re.compile(r"[.←A-Za-z][A-Za-z0-9.←]*")
_OCTAL_OPERAND = re.compile(r"(-?)([0-7]+)")
# Register names that are private names in 1967 GENIE, spelled with a
# trailing "." in AP1 (planner's call 42; 1967 p.8, p.48).
_REGISTER_NAMES = frozenset({"B6", "I", "PF", "R", "S", "U", "X"})
# AP1 register names, which an AP2 line keeps as registers (call 42).
_AP1_REGISTERS = frozenset(
    {*isa.A_NAMES, *isa.B_NAMES, *isa.SPECIAL_NAMES.values(), "I"}
)
_PRINTER_SPACING = {  # PAGE k (planner's call 36; AL68 p.14-15)
    1: "SPA",
    2: "SP2",
    3: "SP3",
    4: "SP4",
    5: "SP5",
    6: "SP6",
    7: "PAG",
}


class Generator1967(Generator):
    """The code of one 1967 GENIE program (1967 p.83-103)."""

    rules = RULES_1967
    library = RULES_1967.library
    fast_parameters = RULES_1967.fast_parameters
    floated_args = _FLOATED_ARGS
    accumulator = RULES_1967.accumulator  # U* at 10 (1967 p.87; SP68 p.11)

    def __init__(
        self, info: ProgramInfo, fast_callees: frozenset[str] = frozenset()
    ) -> None:
        self.into_accumulator = False
        """The next call's non-scalar result goes to U* and is stored."""
        self.recursive = info.kind == "RSEQ"
        """An RSEQ program: its private storage is on the B6-list."""
        self.on_list = 0
        """p, the parameters on the B6-list below PF (1967 p.85)."""
        self.privates: dict[str, int] = {}
        """An RSEQ's private storage: label -> i, at PF+i (p.85)."""
        self.titles: list[str] = []
        """TITLE's FORMATs, AP1 lines kept after the storage (call 35)."""
        super().__init__(info, fast_callees)

    # -------------------------------------------------------- errors

    @override
    def not_yet(self, what: str) -> NoReturn:
        """Refuse WHAT, naming the milestone that will implement it.

        Every 1967 construct milestone 2 does not generate is milestone
        3's (Global Constraints; final review): those of the shared walk
        too, whose texts do not name one.
        """
        if "(milestone" not in what:
            what += " (milestone 3)"
        super().not_yet(what)

    # -------------------------------------------------------- the frame

    @override
    def frame(self) -> None:
        """Choose p.83's frame: fast, a scalar stored under its name, or
        parameters through PF.

        An RSEQ program (p.84-85) addresses through PF in every case:
        its p parameters at PF-p ... PF-1, where p is 0 for a single
        scalar or fast parameter, and its private storage at PF+1 ...
        PF+i.
        """
        self.standard_frame()
        if self.recursive:
            self.on_list = (
                0 if self.fast or self.single_store else len(self.params)
            )
            self.uses_pf = True

    @override
    def prologue(self) -> None:
        """Emit the ←BGIN sequence (1967 p.83; PFIT words 1-3, p.59).

        As 1964's, but a single scalar is stored under its own name
        (``T7 STO P``); a fast one gets ``PF RWT END`` alone (p.70 word
        1).  An ORG program has none (p.49).  An RSEQ's is p.86's.
        """
        if self.recursive:
            self.recursive_prologue()
        elif self.info.kind != "ORG":
            self.standard_prologue()

    def recursive_prologue(self) -> None:
        """Emit an RSEQ's ←BGIN sequence (1967 p.86).

        The PF setting of the last execution, in END+1, is pushed and
        END+1 set to point at it: that is this execution's PF.  B6 is
        advanced over the i private words, by ``-@*END+3``: END+3 is
        ``PF AB6 [-i]``, and the negated immediate of its address is i.
        Then a full SAVE, PF from END+1, and a single scalar parameter
        stored at its private word.  A single non-scalar is pushed first.
        """
        self.pending = "←BGIN"
        if self.on_list == 1 and len(self.params) == 1:
            self.emit("STO", "B6", "B6+1", setu="T7")
        self.emit("CLA,WTG+2", "END+1")
        self.emit("RWT", "END+1", "B6+1", setu="B6")
        self.emit("ADD", "-@*END+3", "U->B6", setu="B6")
        self.emit("TRA", self.routine("save"), "U->R", setu="-Z")
        self.emit("SPF", "@*END+1")
        if self.single_store:
            label = self.single_parameter_label(self.params[0])
            self.emit("STO", self.scratch(label), setu="T7")

    @override
    def epilogue(self) -> None:
        """Emit the END sequence (1967 p.83; PFIT words 306-310, p.59).

        An ORG program ends with ``TRA Z`` (p.49), as a fast one does.
        An RSEQ's is p.86's.
        """
        if self.recursive:
            self.recursive_epilogue()
        else:
            self.standard_epilogue(bare=self.info.kind == "ORG")

    def recursive_epilogue(self) -> None:
        """Emit an RSEQ's END sequence, for all cases (1967 p.86).

        UNSAVE; the last execution's PF setting back to END+1 (END+1 is
        ``CLA,WTG`` of this execution's PF); B6 backed up by 1, i and p
        (p.85); T7 to U and out to the PF of entry, by R.  An AB6's
        address is the number itself, not the operand's value (BMO
        VII-13), so -i and -p are written as their 15-bit complements.
        """
        if self.pending:
            self.emit("NOP")
        self.pending = "END"
        self.emit("TRA", self.routine("unsave"))
        self.emit("CLA,WTG", "Z")
        self.emit("STO,WTG", "END+1", "B6-1")
        self.emit("AB6", _minus(len(self.privates)), "U->R", setu="PF")
        self.emit("AB6", _minus(self.on_list), "R->CC", setu="T7")

    @override
    def parameter_operand(self, sym: Symbol) -> str:
        """Parameter k through its word, ``*PF+k-1`` (1967 p.88); in an
        RSEQ, ``*PF-(p-k+1)`` (p.85).
        """
        if self.recursive:
            return f"*PF-d{self.on_list - sym.param_index + 1}"
        return "*" + pf(sym.param_index)

    @override
    def single_parameter_label(self, sym: Symbol) -> str:
        """Store a single scalar parameter under its name (p.83)."""
        return self.label(sym.name)

    @override
    def scratch(self, label: str) -> str:
        """In an RSEQ, a word the program writes is private, on the
        B6-list at PF+i, i counted from 1 in order of first use (1967
        p.85; p.89's "recursive: internal storage").
        """
        if not self.recursive:
            return super().scratch(label)
        i = self.privates.setdefault(label, len(self.privates) + 1)
        return f"PF+d{i}"

    @override
    def label(self, name: str) -> str:
        """``B6 I PF R S U X`` as private names are ``B6.`` ... ``X.``
        (planner's call 42).
        """
        return name + "." if name in _REGISTER_NAMES else name

    @override
    def ref_name(self, name: str, *, star: bool) -> str:
        """Return the label of NAME's reference word, by `label` (call 42)."""
        super().ref_name(name, star=star)
        return self.label(name)

    @override
    def layout(self) -> tuple[list[str], list[str]]:
        """``REF`` lines before word 1; storage after END (calls 43, 44)."""
        before = [
            f"{self.label(name)} REF {'*' if star else ''}{name}"
            for name, star in reversed(self.refs.items())
        ]
        declared = [
            self.label(name)
            for name in self.info.declared_order
            if (sym := self.info.symbols.get(name)) is not None
            and sym.storage is Storage.INTERNAL
            and not self.recursive
        ]
        after = [f"{name} OCT 0" for name in declared]
        after += [
            f"{label} {data}"
            for label, data in self.storage.items()
            if label not in declared
        ]
        return before, after + self.titles

    # -------------------------------------------------------- calls

    @override
    def routine(self, key: str) -> str:
        """STEX, SAVE and UNSAVE by number; the rest by name (p.91)."""
        if key in _NUMBERED:
            return f"@*{_NUMBERED[key]:o}"
        return "*" + self.ref_name(_BY_NAME.get(key, key), star=True)

    @override
    def call_target(self, c: Call) -> str:
        """``*REF`` for a library routine or a program (1967 p.91).

        A non-scalar result goes to U* (p.87), so it is generated only
        for a non-scalar equation, which stores it (`nonscalar_assign`).
        """
        key = ap2_name(c.name)
        accumulate, self.into_accumulator = self.into_accumulator, False
        lib = self.library.get(key)
        if lib is not None:
            result = lib.result
            if isinstance(result, Shape) and not (
                lib.explicit_only or accumulate
            ):
                self.not_yet("vector and matrix arithmetic")
            return self.routine(key)
        if key in self.fast_callees:
            self.not_yet(f"a call of {c.name}, whose parameter is fast")
        sym = self.symbol(c.name)
        if sym.storage is Storage.PARAMETER:
            return "*" + self.function_word(sym)
        if sym.shape is not Shape.SCALAR and not accumulate:
            self.not_yet("vector and matrix arithmetic")
        if sym.fixed is not None:
            return f"@*{sym.fixed:o}"
        return "*" + self.ref(sym)

    def passed_function(self, arg: Expr) -> str | None:
        """Return the word a function argument is passed by, or None.

        A FUNCTION name not followed by ``(`` is passed as a function, by
        its ``*`` codeword address, as an external non-scalar is
        (planner's call 46): an external's reference word, a library
        routine's (LIB67 p.3), or a function parameter's own word.
        """
        if not isinstance(arg, Name):
            return None
        key = ap2_name(arg.name)
        sym = self.info.symbols.get(key)
        if sym is None and key in self.library:
            return self.ref_name(key, star=True)
        if sym is None or not sym.function:
            return None
        if sym.storage is Storage.PARAMETER:
            return self.function_word(sym)
        return self.ref(sym)

    def function_word(self, sym: Symbol) -> str:
        """Return the word holding a function parameter: its parameter
        word, or the word a single one is stored in.  ``TSR *`` it calls
        the function (planner's call 46).
        """
        if self.single_store:
            return self.storage_label(sym)
        if self.fast:
            return self.not_yet(f"the fast function parameter {sym.name}")
        return self.parameter_word(sym)

    @override
    def single(self, arg: Expr, key: str, target: str) -> None:
        """Pass a function as the one argument in T7, as its word
        (planner's call 46); the rest as `Generator.single`.
        """
        if (word := self.passed_function(arg)) is not None:
            self.emit("CLA", word, "U->T7")
            self.tsr(target)
            return
        super().single(arg, key, target)

    @override
    def push(self, arg: Expr) -> None:
        """Push a function argument's word by ``CLA+2`` (planner's call
        46), and an external scalar's address by ``Z BAU+2 @*X,B6+1``
        (1967 p.88-89, p.91); the rest as `Generator.push`.
        """
        if (word := self.passed_function(arg)) is not None:
            self.emit("CLA+2", word, "B6+1")
            return
        if isinstance(arg, Name):
            sym = self.symbol(arg.name)
            if (
                sym.storage is Storage.EXTERNAL
                and sym.fixed is None
                and sym.shape is Shape.SCALAR
                and not sym.function
            ):
                self.emit("BAU+2", "@*" + self.ref(sym), "B6+1", setu="Z")
                return
        super().push(arg)

    # -------------------------------------------------------- non-scalars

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
    def type_of(self, e: Expr) -> Type:
        """Return E's type: a matrix to a power is floating (1967 p.25-26
        rule 10); the rest as `Generator.type_of`.
        """
        if isinstance(e, Power) and self.shape_of(e.base) is Shape.MATRIX:
            return Type.FLOAT
        return super().type_of(e)

    @override
    def binop(self, e: BinOp, want: Type) -> None:
        """Code an operation with a non-scalar operand by
        `nonscalar_binop`: in a formula, the scalar product of two
        vectors, MMPY's result in U (LIB67 p.116); the rest as
        `Generator.binop`.
        """
        if self.shape_of(e.left) is not Shape.SCALAR or (
            self.shape_of(e.right) is not Shape.SCALAR
        ):
            self.nonscalar_binop(e)
            return
        super().binop(e, want)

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

    def scribe(self, c: Call) -> None:
        """``SCRIBE(A1,...,AK,F)`` and ``PRESCRIBE(A1,...,AK,F,N,TITLE,
        LIMIT)`` (LIB67 p.139, p.132; 1967 p.41, p.81).

        Each argument is pushed on the B6-list, an expression through
        ←Pn (1967 p.41); a FORMAT's address by ``CLA+2 @F,B6+1``, as
        INVERT's BYE is (p.80 word 541); then minus the number of
        arguments, ``CLA+2 -@dn,B6+1``, and ``TSR *SCRIB`` or ``TSR
        *PRESC``.  EXAMPLE3's SCRIBE(HEADER) is three words (LOOP at 15,
        1967 p.70) and INVERT's four with its SPF (p.80), so the count is
        one word.  PRESCRIBE's count includes F, as SCRIBE's does (see
        `scribe`).
        """
        for arg in c.args:
            if isinstance(arg, Name) and (
                self.symbol(arg.name).storage is Storage.LABEL
            ):
                label = self.label(ap2_name(arg.name))
                self.emit("CLA+2", "@" + label, "B6+1")
            else:
                self.push(arg)
        self.emit("CLA+2", f"-@d{len(c.args)}", "B6+1")
        self.tsr(self.routine(ap2_name(c.name)))

    @override
    def call(self, c: Call) -> None:
        """VSPACE and MSPACE of an ARRAY mark its codeword with the a-bit
        first, ``CLA A,U->B1; CLA B1; ORU a-bit; STO B1``, for the
        routine cannot tell an ARRAY from its arguments (planner's call
        47; `matrices`); the rest as `Generator.call`.
        """
        key = ap2_name(c.name)
        if key in ("SCRIB", "PRESC"):
            self.scribe(c)
            return
        if key in ("VSPAC", "MSPAC") and c.args:
            first = c.args[0]
            if isinstance(first, Name) and self.is_array(first.name):
                self.to_b(self.symbol(first.name), "B1")
                self.emit("CLA", "B1")
                self.emit(
                    "ORU", self.constant(ARRAY_MARK, f"OCT {ARRAY_MARK:o}")
                )
                self.emit("STO", "@B1")
        super().call(c)

    # -------------------------------------------------------- Booleans

    @override
    def logical(self, e: Expr) -> bool:
        """Say whether E is ``A^k`` of a Boolean A: SL, or any Boolean
        variable (1967 p.25 rule 9, p.99).
        """
        return (
            isinstance(e, Power)
            and isinstance(e.base, Name)
            and (
                self.symbol(e.base.name).register == "SL"
                or self.type_of(e.base) is Type.BOOLEAN
            )
        )

    @override
    def light(self, power: Power, line: int) -> None:
        """``A^k``, bit k of A's 15 rightmost bits, by 1967 p.99's LUR
        template (planner's call 20): ``CLA A; LUR 15-k; ORU #+77776``
        for a number k, ``CLA k; BUS #15,U->R; CLA A; LUR *R; ORU
        #+77776`` otherwise.  1964 GENIE keeps SP64 p.99's LRS.
        """
        base = self.operand(power.base, Type.BOOLEAN)
        if base is None:  # pragma: no cover - `logical` checked the base
            raise AssertionError(power)
        k = power.exponent
        if isinstance(k, Num) and k.kind == "int":
            self.emit("CLA", base)
            self.emit("LUR", f"@d{15 - int(k.value)}")
        else:
            self.gen(k, Type.INTEGER, top=True)
            self.emit("BUS", "@d15", "U->R")
            self.emit("CLA", base)
            self.emit("LUR", "*R")
        self.emit("ORU", "@77776")

    @override
    def boolean(self, e: Expr) -> None:
        """``not A``, and unary minus on a Boolean (p.27 rule 16), are
        ``-I ORU -A`` (1967 p.98); the rest as `Generator.boolean`.

        When A is computed into U, the SETU ``-U`` complements it and
        ``ORU -@d1`` ors in -1: the same or of -1 and -A, with the
        operands' places exchanged.  Both give the exact TRUE and FALSE
        words of p.98 (-1 is ...7776, FALSE).
        """
        match e:
            case Not(e=x) | Neg(e=x):
                if (text := self.operand(x, Type.BOOLEAN)) is not None:
                    self.emit("ORU", negated(text), setu="-I")
                    return
                self.boolean(x)
                self.emit("ORU", "-@d1", setu="-U")
            case _:
                super().boolean(e)

    @override
    def boolean_apply(self, op: str, right: str, aux: str = "") -> None:
        """``+ * - /`` of Booleans with A in U (1967 p.98).

        ``*`` is ``AND``: p.98 prints ORU, a misprint (1964 p.84 has
        AND).  ``/`` is p.98's ``CLA -A; SYD B``, with A already in U:
        the SETU ``-U`` gives -A (a ``-U`` address would not, as U is not
        an operand address).
        """
        match op:
            case "+":
                self.emit("ORU", right, aux)
            case "*":
                self.emit("AND", right, aux)
            case "-":
                self.emit("SYD", right, aux)
                self.emit("ORU", "@77776")
            case _:
                self.emit("SYD", right, aux, setu="-U")

    @override
    def test(self, p: Pred) -> str:
        """A relation between a scalar and a non-scalar is FALSE for
        ``=`` and TRUE for ``/=`` (planner's call 23): U is cleared and
        tested non-zero or zero.
        """
        if isinstance(p, Rel):
            if self.is_scalar(p.left) != self.is_scalar(p.right):
                self.emit("CLA", "@Z")
                return "ZER" if p.op == "/=" else "NZE"
        return super().test(p)

    def is_scalar(self, e: Expr) -> bool:
        """Say whether E, a side of a relation, is a scalar, for `test`."""
        return self.shape_of(e) is Shape.SCALAR

    # -------------------------------------------------------- commands

    @override
    def statement(self, st: Stmt) -> None:
        """ERASE, PAGE and SET here; the rest as `Generator.statement`.

        INFER is a declaration (1967 p.14), already applied by analysis:
        it generates no code.
        """
        match st:
            case Infer():
                self.begin(st)
            case Erase():
                self.begin(st)
                self.erase(st)
            case Page():
                self.begin(st)
                self.page(st)
            case SetLights():
                self.begin(st)
                self.set_lights(st)
            case Format():
                self.begin(st)
                self.format(st)
            case Title():
                self.begin(st)
                self.title(st)
            case _:
                super().statement(st)

    def erase(self, st: Erase) -> None:
        """``ERASE A,B``: STEX frees each one's storage (1967 p.35, p.95):
        ``CLA A,U->B1``, ``Z TSR @*135,U->B2``, ``SPF @*END+1``.
        """
        for name in st.names:
            self.to_b(self.symbol(name), "B1")
            self.tsr(self.routine("stex"), "U->B2", setu="Z")

    def format_words(self, text: str) -> list[int]:
        """Return a FORMAT's words (planner's call 33), or refuse a
        character with no printer code.
        """
        try:
            return format_words(text)
        except ValueError as exc:
            raise GenieError(self.line, str(exc)) from None

    def format(self, st: Format) -> None:
        """``F FORMAT text``: the header word and the text words, in place
        (planner's call 33; EXAMPLE3's HEADER, IN and OUT at 51, 61 and
        72, 1967 p.70; INVERT's MESS, p.80).  p.46 says a FORMAT need not
        be branched around; the listings show no branch, so the words
        stand where written, and control must not reach them.
        """
        for word in self.format_words(st.text):
            self.emit("OCT", f"{word:o}")

    def title(self, st: Title) -> None:
        """``TITLE text``: a FORMAT of the text and a SCRIBE of it with no
        other argument (planner's call 35; 1967 p.42).  The FORMAT's words
        are kept after the storage, under ``←TLn``, so no branch is
        needed around them; analysis has refused dummies in the text.
        """
        label = f"←TL{sum(1 for t in self.titles if t[0] != ' ') + 1:02d}"
        words = self.format_words(st.text)
        self.titles.append(f"{label} OCT {words[0]:o}")
        self.titles += [f" OCT {w:o}" for w in words[1:]]
        self.emit("CLA+2", "@" + label, "B6+1")
        self.emit("CLA+2", "-@d1", "B6+1")
        self.tsr(self.routine("SCRIB"))

    def page(self, st: Page) -> None:
        """``PAGE k``: the printer order for k, in order; no k is 7
        (planner's call 36; 1967 p.42).
        """
        for k in st.numbers or (7,):
            self.emit(_PRINTER_SPACING[k])

    def set_lights(self, st: SetLights) -> None:
        """``SET SL^k, not SL^k``: ``SLN`` or ``SLF`` of bit k, in order
        (planner's call 37; 1967 p.44).
        """
        for k, on in st.items:
            self.emit("SLN" if on else "SLF", f"@{1 << (15 - k):o}")

    # -------------------------------------------------------- I/O

    @override
    def io(self, st: Io) -> None:
        """Code an input or output command as ←INOU calls (LIB67 p.164).

        ``SB1 @op``, ``TRA *←INOU``, a parameter word for each name and
        a null word (`Generator.io_calls`), with LIB67's operation
        numbers (planner's call 30; EXAMPLE3's DATA is ``SB1 @4``, 1967
        p.70).  DATA, INPUT and OUTPUT of a declared matrix are calls of
        their own with ``SB1 @14``, ``@15`` and ``@16``, our extension
        (call 30): a parameter word has no room for the shape that INPUT
        and OUTPUT must give the user's program (LIB67 p.95; call 48), and
        a null codeword does not tell it.
        """
        self.io_calls(st, _IO_OPS[st.verb], _MATRICES.get(st.verb))

    @override
    def io_word(self, verb: str, name: str) -> tuple[str, str, str, str]:
        """As `Generator.io_word`; an RSEQ's private words are on the
        B6-list, which a parameter word cannot address as a scalar's
        location (planner's call 8), so they are refused.
        """
        sym = self.symbol(name)
        if self.recursive and (
            sym.storage is Storage.INTERNAL
            or (sym.storage is Storage.PARAMETER and self.single_store)
        ):
            self.not_yet(f"{verb} of {name}, a private word of an RSEQ")
        return super().io_word(verb, name)

    # -------------------------------------------------------- orders

    @override
    def number(self, n: Num, want: Type) -> str:
        """Zero is the word 0 as a float too, so it is ``@d0`` (PFIT's ``Z
        STO`` for ``SQSUM = 0.0``, p.59).
        """
        if n.kind != "octal" and float_word(float(n.value)) == 0:
            return "@d0"
        return super().number(n, want)

    @override
    def emit(
        self, op: str, addr: str = "", aux: str = "", setu: str = ""
    ) -> Order:
        """Fold a load of 1, -1 or 0 into the SETU of a store or add that
        follows it (``I STO``, ``I FAD->``, ``Z STO``; PFIT p.59), unless
        the order is the target of a transfer.
        """
        last = self.orders[-1] if self.orders else None
        if (
            last is not None
            and op in _TAKES_SETU
            and not setu
            and not self.pending
            and last.op in ("CLA", "CLA+40")
            and last.addr in _SETU_CONSTANTS
            and not (last.aux or last.setu or last.raw)
            and len(self.orders) != self.barrier
        ):
            self.orders.pop()
            order = Order(
                op,
                addr,
                _SETU_CONSTANTS[last.addr],
                aux,
                last.label,
                last.comment or self.comment,
            )
            self.comment = ""
            self.orders.append(order)
            return order
        return super().emit(op, addr, aux, setu)

    @override
    def ap2_operands(self, line: str) -> str:
        """Resolve names in an AP2 operand: a parameter's is its word,
        ``PF+k-1`` (PFIT line 14's XDATA is PF at p.61 word 30); an
        external's is its reference word.
        """
        parts = line.split(" ")
        if len(parts) < 3:
            return line
        k = 1 if is_operation(parts[1], self.info.opcodes) else 2
        if k + 1 >= len(parts):
            return line
        addr, comma, aux = parts[k + 1].partition(",")
        if (octal := _OCTAL_OPERAND.fullmatch(addr)) and int(
            octal[2], 8
        ) > 0o77777:
            word = int(octal[2], 8) & WORD_MASK
            label = self.constant(word, f"OCT {word:o}")
            addr = negated(label) if octal[1] else label
        else:
            addr = _NAME.sub(self.ap2_name_operand, addr)
        parts[k + 1] = addr + comma + aux
        return " ".join(parts)

    def ap2_name_operand(self, m: re.Match[str]) -> str:
        """Resolve one name of an AP2 operand (planner's call 42 keeps
        a register name a register).
        """
        sym = self.info.symbols.get(m[0])
        if sym is None or m[0] in _AP1_REGISTERS:
            return m[0]
        match sym.storage:
            case Storage.PARAMETER if self.fast:
                return self.not_yet(f"the fast parameter {m[0]} in AP2")
            case Storage.PARAMETER if self.single_store:
                return self.storage_label(sym)
            case Storage.PARAMETER:
                return self.parameter_word(sym)
            case Storage.EXTERNAL if sym.fixed is None:
                return self.ref(sym)
            case Storage.INTERNAL | Storage.LABEL:
                return self.storage_label(sym)
            case _:
                pass
        return m[0]


def _minus(n: int) -> str:
    """Return ``@`` and the 15-bit ones' complement of N: -N as an
    address (1967 p.86's ``[-i]``).
    """
    return f"@{0o77777 - n:o}"

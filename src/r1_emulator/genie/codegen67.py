"""The 1967 GENIE code generator: one program's AP1 text.

`Generator1967` writes a program in the templates of the 1967 manual's
coding conventions (1967 p.83-103) and PFIT's compile listing and
back-translation (p.59-64), under the 1968 SPIREL (`spirel.Spirel1968`).
The walk is `codegen.Generator`'s; this module gives the 1967 hooks.
Non-scalars are the mixin `nonscalar67.NonScalar1967`'s, and the text and
input-output commands the mixin `text67.Text1967`'s, and complex values
the mixin `complexns67.ComplexNonScalar1967`'s, which extends
`complex67.Complex1967` (complex scalars) with complex vectors and
matrices; each module describes its own templates and choices.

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
and ends ``TRA Z`` (p.49).  A complex parameter counts as two, its real
and imaginary parts' words (p.83), so p counts words.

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
- A single computed vector or matrix argument is named ←Pn, as p.91
  names one of a group, and freed after the call
  (`nonscalar.NonScalarWalk.single`).

Commands (planner's calls 20, 46, 53): ``A^k`` of SL or a Boolean is
p.99's LUR template; SET, PAGE and ERASE are `text67`'s.  A function
passed as an argument is its ``*`` codeword's word; a function parameter
is called ``TSR *PF+k-1``.  An AP2 octal operand too long for an address
becomes a constant.

A program whose single parameter is a fast register is called with the
register as its argument (planner's call 77; `Generator.call`).  An
RSEQ's private words are listed through ``←IOn`` (planner's call 78;
`text67`).
"""

from __future__ import annotations

import re
from typing import override

from .. import isa
from ..asm import AP2_SPECIAL_AP1, ap2_name, is_operation
from ..spirel import DITTO
from ..word import WORD_MASK, float_word
from .analyse import ProgramInfo, Storage, Symbol
from .analyse_complex import parameter_word, parameter_words
from .codegen import Generator
from .complexns67 import ComplexNonScalar1967
from .emit import Order, negated, pf
from .library import ARRAY_MARK, Shape, Type
from .nodes import (
    Call,
    Erase,
    Expr,
    Format,
    Infer,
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
    Title,
)
from .nonscalar import minus
from .nonscalar67 import NonScalar1967
from .rules import RULES_1967
from .text67 import Text1967

__all__ = ["Generator1967"]

_STEX, _SAVE, _UNSAVE = 0o135, 0o136, 0o137  # SP68 p.72-73; 1967 p.83
_NUMBERED = {"stex": _STEX, "save": _SAVE, "unsave": _UNSAVE}
_BY_NAME = {  # runtime routines, called by name (LIB67 p.3)
    "copy": "MCOPY",  # 1967 p.95
    "int^int": "FXEXP",  # planner's call 40; LIB67 p.92
    "float^float": "FLEXP",  # LIB67 p.89
    "scalar product": "MMPY",
    "add": "MADD",  # LIB67 p.103
    "subtract": "MSUB",  # LIB67 p.124
    "multiply": "MMPY",  # LIB67 p.116
    "float": "MFLT",  # 1967 p.97
    "scale": "SMMPY",  # 1967 p.64 word 276
    "io": "←INOU",  # LIB67 p.164
    "ROW": "LENGT",  # 1967 p.61 words 14-15
}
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


class Generator1967(ComplexNonScalar1967, NonScalar1967, Text1967, Generator):
    """The code of one 1967 GENIE program (1967 p.83-103)."""

    rules = RULES_1967
    library = RULES_1967.library
    fast_parameters = RULES_1967.fast_parameters
    floated_args = _FLOATED_ARGS
    accumulator = RULES_1967.accumulator  # U* at 10 (1967 p.87; SP68 p.11)
    multiplied_powers = frozenset({Type.FLOAT, Type.INTEGER})  # p.97, p.102

    def __init__(
        self, info: ProgramInfo, fast_callees: frozenset[str] = frozenset()
    ) -> None:
        self.recursive = info.kind == "RSEQ"
        """An RSEQ program: its private storage is on the B6-list."""
        self.on_list = 0
        """p, the parameters on the B6-list below PF (1967 p.85)."""
        self.privates: dict[str, int] = {}
        """An RSEQ's private storage: label -> i, at PF+i (p.85)."""
        self.titles: list[str] = []
        """TITLE's FORMATs, AP1 lines kept after the storage (call 35)."""
        self.title_count = 0
        """The TITLEs so far: the nth is labelled ``←TLn``."""
        super().__init__(info, fast_callees)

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
                0
                if self.fast or self.single_store
                else parameter_words(self.params)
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
        if self.on_list == 1:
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
        self.emit("AB6", minus(len(self.privates)), "U->R", setu="PF")
        self.emit("AB6", minus(self.on_list), "R->CC", setu="T7")

    @override
    def parameter_operand(self, sym: Symbol) -> str:
        """Parameter k through its word, ``*PF+k-1`` (1967 p.88); in an
        RSEQ, ``*PF-(p-k+1)`` (p.85).  A complex parameter's imaginary
        part is through the next word (`Complex1967.imaginary`).
        """
        return "*" + self.parameter_word_operand(sym)

    @override
    def parameter_word_operand(self, sym: Symbol) -> str:
        """Parameter k's word, ``PF+k-1`` (1967 p.88); in an RSEQ,
        ``PF-(p-k+1)`` (p.85).  k counts words: "Each complex parameter
        is counted as two parameters, the real part followed by the
        imaginary part" (p.83), so a complex parameter before SYM moves
        it on by two.
        """
        k = parameter_word(self.params, sym)
        if self.recursive:
            return f"PF-d{self.on_list - k + 1}"
        return pf(k)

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
    def pair_scratch(self, label: str) -> str:
        """In an RSEQ, a pair the program writes is two private words,
        PF+i and PF+i+1 (1967 p.85).
        """
        if not self.recursive:
            return super().pair_scratch(label)
        if label not in self.privates:
            self.scratch(label)
            self.scratch(label + "+1")
        return self.scratch(label)

    @override
    def label(self, name: str) -> str:
        """``B6 I PF R S U X`` as private names are ``B6.`` ... ``X.``
        (planner's call 42).
        """
        return name + "." if name in _REGISTER_NAMES else name

    @override
    def io_name(self, name: str) -> str:
        """Hold a name in an I/O parameter word as given in the list, so
        that PRINT, DATA and PUNCH label it so (1967 p.39: output is
        "labelled by the name given in the argument list"): ``TT``, not
        its AP1 spelling ``TT.`` (call 15; planner's call 117, user's
        ruling 2026-12-23: 1967 only).  A register name is ``X`` already,
        its label ``X.`` being `label`'s (call 42).
        """
        base = name.removesuffix(".")
        return base if base in AP2_SPECIAL_AP1 else name

    @override
    def ref_name(self, name: str, *, star: bool) -> str:
        """Return the label of NAME's reference word, by `label` (call 42)."""
        super().ref_name(name, star=star)
        return self.label(name)

    @override
    def layout(self) -> tuple[list[str], list[str]]:
        """``REF`` lines before word 1; storage after END (calls 43, 44),
        then an RSEQ's ``←IOn`` words (planner's call 78; `io_copy`).
        """
        before = [
            f"{name} REF {'*' if star else ''}{DITTO}"
            if name in self.ditto_refs
            else f"{self.label(name)} REF {'*' if star else ''}{name}"
            for name, star in reversed(self.refs.items())
        ]
        internal = [
            sym
            for name in self.info.declared_order
            if (sym := self.info.symbols.get(name)) is not None
            and sym.storage is Storage.INTERNAL
            and not self.recursive
        ]
        declared = [self.label(sym.name) for sym in internal]
        after = [
            f"{self.label(sym.name)} OCT 0"
            + ("\n OCT 0" if sym.type is Type.COMPLEX else "")
            for sym in internal
        ]
        after += [
            f"{label} {data}"
            for label, data in self.storage.items()
            if label not in declared
        ]
        if self.recursive:
            after += [  # a complex private's copy is two words
                f"←IO{k + 1} OCT 0"
                + ("\n OCT 0" if sym.type is Type.COMPLEX else "")
                for k, sym in enumerate(self.info.io_copies)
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
        accumulate = self.accumulating()
        lib = self.library.get(key)
        if lib is not None:
            result = lib.result
            if isinstance(result, Shape) and not (
                lib.explicit_only or accumulate
            ):
                raise AssertionError(c)  # analysis types it a non-scalar
            return self.routine(key)
        sym = self.symbol(c.name)
        if sym.storage is Storage.PARAMETER:
            return "*" + self.function_word(sym)
        if sym.shape is not Shape.SCALAR and not accumulate:
            raise AssertionError(c)  # EXECUTE accumulates it (`command`)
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
        if self.fast:  # a fast parameter is a register, never a FUNCTION
            raise AssertionError(sym.name)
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
        46), ``Z`` as 0 by ``CLA+2 @Z,B6+1`` (call 92), and an external
        scalar's address by ``Z BAU+2 @*X,B6+1`` (1967 p.88-89, p.91);
        the rest as `Generator.push`.
        """
        if (word := self.passed_function(arg)) is not None:
            self.emit("CLA+2", word, "B6+1")
            return
        if self.complex_argument(arg):
            self.push_complex(arg)  # two words (1967 p.91)
            return
        if isinstance(arg, Name) and arg.name == "Z":
            # The Z register's address, 0: "actually zero on the B6-list"
            # (LIB67 p.129), which a routine can test for null (planner's
            # call 92).
            self.emit("CLA+2", "@Z", "B6+1")
            return
        if isinstance(arg, Name):
            sym = self.symbol(arg.name)
            if (
                sym.storage is Storage.EXTERNAL
                and sym.shape is Shape.SCALAR
                and not sym.function
            ):
                self.emit("BAU+2", "@*" + self.ref(sym), "B6+1", setu="Z")
                return
        super().push(arg)

    # -------------------------------------------------------- non-scalars

    @override
    def type_of(self, e: Expr) -> Type:
        """Return E's type: a matrix to a power is floating (1967 p.25-26
        rule 10); the rest as `Generator.type_of`.
        """
        if isinstance(e, Power) and self.shape_of(e.base) is Shape.MATRIX:
            return Type.FLOAT
        return super().type_of(e)

    @override
    def call(self, c: Call) -> None:
        """VSPACE, MSPACE and MTAKE of an ARRAY mark its codeword with the
        a-bit first, ``CLA A,U->B1; CLA B1; ORU a-bit; STO @B1``, for the
        routine cannot tell an ARRAY from its arguments (planner's calls
        47 and 94; `matrices`, `forms`); the rest as `Generator.call`.

        RECONSTRUCTION array-a-bit: how an ARRAY is stored and how VSPACE
        and MSPACE know one. Evidence: 1967 p.13 makes an ARRAY a vector
        or matrix whose elements are vectors or matrices, and p.26 rule
        12 subscripts it; SP68 p.7 gives the codeword's a-bit for a block
        of codewords; LIB67's VSPACE and MSPACE pages take a codeword and
        dimensions and do not say how they make an ARRAY. Ours: an
        ARRAY's codeword has the a-bit and its elements are codewords
        (a matrix ARRAY's row codewords have it too); the compiler ORs
        `ARRAY_MARK` into the codeword before VSPACE or MSPACE of an
        ARRAY, and the routines take a codeword as an ARRAY's by
        `forms.is_array`'s test.  MTAKE of an ARRAY is marked too: its
        lowest level holds null codewords, the ARRAY's elements, as
        MSPACE's does (LIB67 p.125 "an n-dimensional array of zeroes";
        planner's call 94).
        """
        key = ap2_name(c.name)
        before = set(self.refs)
        self.call_in_order(c, key)
        # The arguments' reference words come before the routine's, so a
        # routine's new reference word moves after theirs (ADAMS's B
        # before VSPAC, and XE and H before FIX, p.73; INVERT's ROWW
        # before VSPAC, p.80; our reading of first use).
        for name in (_BY_NAME.get(key, key), self.label(key)):
            if name in self.refs and name not in before:
                self.refs[name] = self.refs.pop(name)

    def call_in_order(self, c: Call, key: str) -> None:
        """Code the call C, KEY its AP2 name, for `call`: SCRIBE, the
        ARRAY mark, then `Generator.call`.
        """
        if key in ("SCRIB", "PRESC"):
            self.scribe(c)
            return
        if key in ("VSPAC", "MSPAC", "MTAKE") and c.args:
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
        ):
            folded = self.fold_load(
                op,
                addr,
                aux,
                _SETU_CONSTANTS[last.addr],
                last.comment or self.comment,
            )
            if folded is not None:
                self.comment = ""
                return folded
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
                # A fast parameter is a register, so AP1 names it as one.
                raise AssertionError(m[0])
            case Storage.PARAMETER if self.single_store:
                return self.storage_label(sym)
            case Storage.PARAMETER:
                return self.parameter_word(sym)
            case Storage.EXTERNAL:
                return self.ref(sym)
            case Storage.INTERNAL | Storage.LABEL:
                return self.storage_label(sym)
            case _:
                pass
        return m[0]

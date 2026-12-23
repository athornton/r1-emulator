"""The GENIE code generator's walk of a program, shared by the dialects.

`Generator` walks one analysed program statement by statement and writes
its AP1 text: operands, temporaries, expressions, elements of vectors and
matrices, Booleans, predicates, calls, commands, loops and inline words.
Where a dialect's templates differ it calls a hook (`HOOKS`), which the
dialect's subclass gives: `codegen64.Generator1964` for 1964 GENIE and
`codegen67.Generator1967` for 1967 GENIE.  The templates and the choices
behind them are described in those modules.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import NoReturn, override

from ..asm import AssemblyError, ap2_line, ap2_name, name_word
from ..word import WORD_MASK, float_word, int_to_word, mant_to_int
from .analyse import (
    FALSE_WORD,
    TRUE_WORD,
    ProgramInfo,
    Storage,
    Symbol,
    rearrange_in,
)
from .analyse_complex import parameter_words
from .commands import Commands, _Loop, calls_in
from .dialect import GenieError
from .emit import REGISTER_TEXT, Mark, absolute, negated
from .library import LibraryFunction, Shape, Type
from .nodes import (
    Abs,
    Address,
    And,
    Ap2,
    ArrayRef,
    Bcd,
    BinOp,
    Call,
    Complex,
    Expr,
    Flag,
    Io,
    Name,
    Neg,
    Not,
    Num,
    Numbers,
    Or,
    Power,
    Pred,
    Rel,
    Sub,
)
from .rules import Rules

__all__ = [
    "HOOKS",
    "Generated",
    "Generator",
    "calls_in",
    "mentions",
    "name_order_fields",
]

HOOKS = (
    "frame",
    "prologue",
    "epilogue",
    "parameter_operand",
    "parameter_word_operand",
    "single_parameter_label",
    "routine",
    "call_target",
    "light",
    "boolean_apply",
    "io",
    "layout",
)
"""The methods a dialect's generator gives; `Generator`'s raise."""

# Operations by type: (as written, reversed).  p.84; FDV clears R first
# (12700, REMND word 6); VDF is 16700 (SUBR word 74).
_FLOAT_OPS = {
    "+": ("FAD", "FAD"),
    "-": ("FSB", "BSF"),
    "*": ("FMP", "FMP"),
    "/": ("FDV+2000", "VDF"),
}
_INT_OPS = {  # the manual is silent: ADD, SUB, IMP, IDV
    "+": ("ADD", "ADD"),
    "-": ("SUB", "BUS"),
    "*": ("IMP", "IMP"),
    "/": ("IDV", "VDI"),
}

# A relation L r R is decided by the tests of L-R (our choice; see
# `Generator.test`).  POS is PSN or ZER (>= 0), NEG is NSN or ZER (<= 0),
# PNZ is PSN and NZE (> 0), NNZ is NSN and NZE (< 0).
_REL_TESTS = {
    "=": "ZER",
    "/=": "NZE",
    "<": "NNZ",
    "!<": "POS",
    "<=": "NEG",
    "!<=": "PNZ",
}


class Generator(Commands):
    """The code of one program, statement by statement.

    A dialect's subclass gives the hooks named in `HOOKS` and the class
    attributes below.  FAST_CALLEES are the programs of the compile whose
    single parameter is a fast register (AP1 spelling; `call`).
    """

    rules: Rules
    """The dialect's rules (`rules.RULES_1964` or `rules.RULES_1967`)."""
    library: Mapping[str, LibraryFunction]
    """The dialect's library functions, by AP1 name."""
    fast_parameters: frozenset[str]
    """The registers that may be a program's single, fast parameter."""
    floated_args: frozenset[str]
    """Library functions whose integer argument is floated first."""
    accumulator: int
    """U*, the non-scalar accumulator's codeword address."""

    def __init__(
        self, info: ProgramInfo, fast_callees: frozenset[str] = frozenset()
    ) -> None:
        super().__init__()
        self.info = info
        self.fast_callees = fast_callees
        self.p_count = 0
        self.line = 0
        self.preloaded: dict[str, str] = {}  # symbol name -> register
        self.free: list[str] = []
        self.params = info.params
        self.loops: list[_Loop] = []
        self.loop_count = 0
        self.equ: dict[str, int] = {}  # LET opcodes used by AP2 lines
        self.fast = False
        """The single parameter is a fast register (1964 p.77)."""
        self.single_store = False
        """The single scalar parameter is stored in the program."""
        self.uses_pf = False
        """Parameters are addressed through PF."""
        self.reserved: set[str] = set()
        """Registers held all through the program, never temporaries."""
        self.into_accumulator = False
        """The next call's non-scalar result goes to U* (`accumulating`)."""
        self.held: list[str] = []
        """The ←Pn holding the computed non-scalar arguments of the call
        being coded, freed when it returns (`hold`, `release`)."""
        self.frame()

    # -------------------------------------------------------- hooks

    def frame(self) -> None:
        """Set `fast`, `single_store`, `uses_pf` and `reserved`."""
        raise NotImplementedError

    def prologue(self) -> None:
        """Emit the program's entry sequence."""
        raise NotImplementedError

    def epilogue(self) -> None:
        """Emit the program's END sequence."""
        raise NotImplementedError

    def parameter_operand(self, sym: Symbol) -> str:
        """Return the operand a parameter is reached by, as ``*PF+d2``."""
        raise NotImplementedError

    def parameter_word_operand(self, sym: Symbol) -> str:
        """Return the address of a parameter's word, as ``PF+d2``."""
        raise NotImplementedError

    def single_parameter_label(self, sym: Symbol) -> str:
        """Return the label a single stored scalar parameter is kept at."""
        raise NotImplementedError

    def routine(self, key: str) -> str:
        """Return the call target of a runtime routine.

        KEY is ``"int^int"``, ``"float^float"``, ``"copy"``, ``"scalar
        product"``, ``"scale"``, ``"io"``, ``"stex"``, ``"save"``,
        ``"unsave"``, or a library function's AP1 name.
        """
        raise NotImplementedError

    def call_target(self, c: Call) -> str:
        """Return the TSR target of the call C, refusing what the dialect
        does not generate yet.
        """
        raise NotImplementedError

    def light(self, power: Power, line: int) -> None:
        """Leave ``SL^k`` (or another short logical word's bit) in U."""
        raise NotImplementedError

    def boolean_apply(self, op: str, right: str, aux: str = "") -> None:
        """Apply a Boolean OP to U and the operand RIGHT."""
        raise NotImplementedError

    @override
    def io(self, st: Io) -> None:
        """Code an input or output command."""
        raise NotImplementedError

    def layout(self) -> tuple[list[str], list[str]]:
        """Return the AP1 lines before word 1 and those after the code.

        The first are reference words a dialect puts before word 1; the
        second, the storage and reference words up to END.
        """
        raise NotImplementedError

    # -------------------------------------------------------- the frame

    def standard_frame(self) -> None:
        """Set the frame flags as both dialects do (1964 p.77; 1967 p.83).

        A single parameter that is a fast register is the fast case; a
        single scalar is stored in the program (`single_parameter_label`);
        otherwise the parameters are reached through PF.
        """
        k = parameter_words(self.params)  # a complex one counts two
        first = self.params[0] if k == 1 else None
        self.fast = first is not None and first.name in self.fast_parameters
        self.single_store = (
            first is not None and not self.fast and first.shape is Shape.SCALAR
        )
        self.uses_pf = k > 1 or (
            first is not None and not self.fast and not self.single_store
        )
        # A fast parameter's register holds it all through the program, so
        # it is never a temporary or a preload (p.77, p.87).
        self.reserved = (
            {first.name} if first is not None and self.fast else set()
        )

    def standard_prologue(self) -> None:
        """Emit the ←BGIN sequence both dialects share (1964 p.77, REMND
        words 1-3; 1967 p.83, PFIT words 1-3).

        Fast: ``PF RPA,WTG END``.  Otherwise ``T7 STO B6,B6+1`` for a
        single parameter through PF, ``-Z TRA SAVE,U->R``, ``T7 STO`` at
        `single_parameter_label` for a single scalar, and ``SPF
        @B6-d(k+10)``, ``PF RPA,WTG END+1`` when PF holds the parameters
        (planner's call 2).
        """
        k = parameter_words(self.params)  # p (1967 p.83)
        self.pending = "←BGIN"
        if self.fast:
            self.emit("RPA,WTG", "END", setu="PF")
            return
        if self.uses_pf and k == 1:
            self.emit("STO", "B6", "B6+1", setu="T7")
        self.emit("TRA", self.routine("save"), "U->R", setu="-Z")
        if self.single_store:
            label = self.single_parameter_label(self.params[0])
            self.emit("STO", self.scratch(label), setu="T7")
        if self.uses_pf:
            self.emit("SPF", f"@B6-d{k + 10}")
            self.emit("RPA,WTG", "END+1", setu="PF")

    def standard_epilogue(self, *, bare: bool = False) -> None:
        """Emit the END sequence both dialects share (1964 p.77, REMND
        words 13-15; 1967 p.83, PFIT words 306-310).

        ``TRA UNSAVE``, ``SB6 @Z`` when PF holds the parameters, and ``T7
        TRA @PF``.  A fast program, or a BARE one, ends with ``TRA Z``,
        whose address a fast ←BGIN's WTG sets.
        """
        if self.pending:
            self.emit("NOP")
        self.pending = "END"
        if self.fast or bare:
            self.emit("TRA", "Z")
            return
        self.emit("TRA", self.routine("unsave"))
        if self.uses_pf:
            self.emit("SB6", "@Z")
        self.emit("TRA", "@PF", setu="T7")

    # -------------------------------------------------------- errors

    @override
    def not_yet(self, what: str) -> NoReturn:
        raise GenieError(self.line, f"not implemented yet: {what}")

    @override
    def symbol(self, name: str) -> Symbol:
        return self.info.symbols[ap2_name(name)]

    # -------------------------------------------------------- operands

    @override
    def value(self, sym: Symbol) -> str:
        """Return the operand text of a scalar's value (p.79)."""
        if sym.name in self.preloaded:
            return self.preloaded[sym.name]
        match sym.storage:
            case Storage.REGISTER | Storage.PARAMETER if sym.register:
                reg = sym.register
                if reg == "CC":
                    self.not_yet("CC as a value")
                return f"@{reg}" if reg.startswith("B") else reg
            case Storage.REGISTER:
                return self.not_yet(f"{sym.name} as a value")
            case Storage.PARAMETER if not self.single_store:
                return self.parameter_operand(sym)
            case Storage.EXTERNAL:
                return "*" + self.ref(sym)
            case Storage.LABEL:
                return "@" + self.label(sym.name)
            case _:
                return self.storage_label(sym)

    def number(self, n: Num, want: Type) -> str:
        """Return a number's operand: an immediate integer below 2^15, or
        a constant word.  An integer wanted floating is floated now
        (p.84).
        """
        if n.kind == "octal":
            word = int(n.value) & WORD_MASK
            if want is Type.FLOAT and word >> 48 == 0:
                x = float(mant_to_int(word))
                return self.constant(float_word(x), f"DEC {x!r}")
            return self.constant(word, f"OCT {word:o}")
        if n.kind == "float" or want is Type.FLOAT:
            x = float(n.value)
            return self.constant(float_word(x), f"DEC {x!r}")
        v = int(n.value)
        if abs(v) <= 0o77777:
            return f"@d{v}" if v >= 0 else f"-@d{-v}"
        return self.constant(int_to_word(v), f"DEC {v}")

    @override
    def operand(self, e: Expr, want: Type) -> str | None:
        """Return E as one order's operand of type WANT, or None."""
        match e:
            case Num():
                return self.number(e, want)
            case Name(name=n):
                sym = self.symbol(n)
                if sym.function and sym.storage is Storage.EXTERNAL:
                    return None
                self.scalar(sym)
                if want is Type.FLOAT and sym.type is Type.INTEGER:
                    if sym.storage is Storage.CONSTANT:
                        x = float(mant_to_int(sym.constant or 0))
                        return self.constant(float_word(x), f"DEC {x!r}")
                    return None
                return self.value(sym)
            case Address(label=label):
                return "@" + self.label(ap2_name(label))
            case Neg(e=x):
                inner = self.operand(x, want)
                return None if inner is None else negated(inner)
            case Abs(e=x):
                inner = self.operand(x, want)
                return None if inner is None else absolute(inner)
            case (
                Not() | BinOp() | Power() | Sub() | Call() | Rel() | ArrayRef()
            ) | Complex():
                return None

    def scalar(self, sym: Symbol) -> None:
        """Refuse SYM as a scalar operand if it is a vector or matrix."""
        raise NotImplementedError

    @override
    def type_of(self, e: Expr) -> Type:  # noqa: C901 (one case a node)
        """Return the type of E (1964 p.20-22, p.84)."""
        match e:
            case Num(kind="octal"):
                return Type.INTEGER if int(e.value) >> 48 == 0 else Type.FLOAT
            case Num(kind=kind):
                return Type.INTEGER if kind == "int" else Type.FLOAT
            case Name(name=n) | Sub(base=n):
                return self.symbol(n).type
            case Address():
                return Type.INTEGER
            case Neg(e=x) | Abs(e=x):
                return self.type_of(x)
            case Not():
                return Type.BOOLEAN
            case BinOp(left=lhs, right=rhs) | Power(base=lhs, exponent=rhs):
                types = {self.type_of(lhs), self.type_of(rhs)}
                if Type.BOOLEAN in types or self.logical(e):
                    return Type.BOOLEAN
                return Type.FLOAT if Type.FLOAT in types else Type.INTEGER
            case Call(name=n):
                return self.result_type(n)
            case Rel():
                return Type.BOOLEAN
            case ArrayRef(inner=inner):
                return self.symbol(inner.base).type
            case Complex():  # refused before code (`complex67`)
                return Type.COMPLEX

    def result_type(self, name: str) -> Type:
        """Return the type of a call's result (a non-scalar's is FLOAT)."""
        lib = self.library.get(ap2_name(name))
        if lib is None:
            return self.symbol(name).type
        return lib.result if isinstance(lib.result, Type) else Type.FLOAT

    def logical(self, e: Expr) -> bool:
        """Say whether E is SL^k or IL^k (p.21 rule 7)."""
        return (
            isinstance(e, Power)
            and isinstance(e.base, Name)
            and self.symbol(e.base.name).register in ("SL", "IL")
        )

    # -------------------------------------------------------- temporaries

    def save(self) -> str:
        """Save U as a temporary: T4 up, else the B6-list (p.79-80, p.87)."""
        if self.free:
            reg = self.free.pop(0)
            self.to_register(reg)
            return reg
        self.emit("STO", "B6", "B6+1")
        return "B6"

    def use(self, op: str, temp: str, *, negate: bool) -> None:
        if temp == "B6":
            self.op(op, negated("B6-1") if negate else "B6-1", "B6-1")
            return
        self.op(op, negated(temp) if negate else temp)
        self.free.append(temp)
        self.free.sort()

    # -------------------------------------------------------- expressions

    @override
    def gen(self, e: Expr, want: Type, *, top: bool = False) -> None:
        """Leave E's value in U, as type WANT (an integer may be floated)."""
        if self.type_of(e) is Type.BOOLEAN:
            self.boolean(e)
            return
        if want is Type.FLOAT and self.type_of(e) is Type.INTEGER:
            self.floated(e)
            return
        if (text := self.operand(e, want)) is not None:
            self.load(text, top=top)
            return
        self.compute(e, want)

    def compute(self, e: Expr, want: Type) -> None:
        """Leave in U the value of E, which is not one order's operand."""
        match e:
            case Neg(e=x):
                self.gen(x, want)
                self.emit("CLA", "-U")
            case Abs(e=x):
                self.gen(x, want)
                self.emit("CLA", "|U|")
            case BinOp():
                self.binop(e, want)
            case Power():
                self.power(e, want)
            case Call():
                self.call(e)
            case Name(name=n):  # a function executed implicitly (p.78)
                self.call(Call(n, ()))
            case Sub():
                self.load(self.element(e, store=False), top=False)
            case ArrayRef():
                self.load(self.array_element(e), top=False)
            case (
                Num() | Address() | Not() | Rel() | Complex()
            ):  # pragma: no cover
                self.not_yet(type(e).__name__)

    def floated(self, e: Expr) -> None:
        """Float an integer: ``+53100 -A``, ``FMP ←TW47`` (p.84)."""
        if (text := self.operand(e, Type.FLOAT)) is not None:
            self.load(text, top=False)  # a constant, floated now
            return
        if (text := self.operand(e, Type.INTEGER)) is None:
            self.gen(e, Type.INTEGER)
            text = "U"
        self.emit("53100", negated(text))
        self.emit("FMP", self.tw47())

    def binop(self, e: BinOp, want: Type) -> None:
        if self.nonscalar(e.left) or self.nonscalar(e.right):
            self.scalar_product(e)
            return
        ops = _FLOAT_OPS if want is Type.FLOAT else _INT_OPS
        forward, reverse = ops[e.op]
        clear_r = forward == "IDV"  # R's exponent would reach U
        if (right := self.operand(e.right, want)) is not None:
            self.gen(e.left, want)
            if clear_r:
                self.emit("LDR", "@Z")
            self.op(forward, right)
        elif (left := self.operand(e.left, want)) is not None:
            self.gen(e.right, want)
            if clear_r:
                self.emit("LDR", "@Z")
            self.op(reverse, left)
        else:
            negate = isinstance(e.left, Neg)
            first = e.left.e if isinstance(e.left, Neg) else e.left
            self.gen(first, want)
            temp = self.save()
            self.gen(e.right, want)
            if clear_r:
                self.emit("LDR", "@Z")
            self.use(reverse, temp, negate=negate)

    def power(self, e: Power, want: Type) -> None:
        """``A^B`` (p.21, p.84; SP64 p.99 words 40-41 and 47-50)."""
        ex = e.exponent
        k = None
        if isinstance(ex, Num) and ex.kind == "int":
            k = int(ex.value)
        base_float = self.type_of(e.base) is Type.FLOAT
        if want is Type.FLOAT and base_float and k is not None and 1 <= k <= 7:
            self.multiplied(e.base, k)
            return
        exponent = self.operand(ex, want)
        if exponent is not None:
            self.gen(e.base, want)
            self.emit("LDR", exponent)
        else:
            self.gen(ex, want)
            temp = self.save()
            self.gen(e.base, want)
            if temp == "B6":
                self.emit("LDR", "B6-1", "B6-1")
            else:
                self.emit("LDR", temp)
                self.free.append(temp)
                self.free.sort()
        key = "int^int" if want is Type.INTEGER else "float^float"
        self.tsr(self.routine(key))

    def multiplied(self, base: Expr, k: int) -> None:
        """Multiply out a float to a constant power 1-7 (p.84)."""
        text = self.operand(base, Type.FLOAT)
        reg = text if text and REGISTER_TEXT.fullmatch(text) else ""
        if k == 1:
            self.gen(base, Type.FLOAT)
        elif k == 2 and reg:
            self.emit("FMP", reg, setu=reg)  # SP64 p.99 word 41
        elif k == 2:
            self.gen(base, Type.FLOAT)
            self.emit("FMP", text or "U")
        else:  # SP64 p.99 words 47-50: repeat FMP T7 k-1 times
            if not reg:
                self.gen(base, Type.FLOAT)
            self.emit("SB1,ERM", f"@d{k - 1}", "U->T7", setu=reg)
            self.emit("FMP", "T7", "B1-1")

    # -------------------------------------------------------- non-scalars

    def nonscalar(self, e: Expr) -> Symbol | None:
        """Return E's symbol if E names a vector or matrix, else None."""
        if not isinstance(e, Name):
            return None
        sym = self.info.symbols.get(ap2_name(e.name))
        if sym is None or sym.function or sym.shape is Shape.SCALAR:
            return None
        return sym

    def element(self, sub: Sub, *, store: bool) -> str:
        """Load SUB's indices into B1 ... Bn; return the element's operand.

        p.81: the indices that are not numbers or simple names are
        computed left to right, all but the last kept on the B6-list;
        then from right to left each goes into its B register.  The last
        computed one goes in as soon as it is computed, so that loading a
        simple index on its right through U cannot lose it.  An index
        is loaded with 21740 in a formula and with CLA for a store
        (SUBR words 55 and 76).
        """
        text = self.element_base(self.symbol(sub.base))
        self.indices(sub.indices, store=store)
        return text

    def indices(self, indices: Sequence[Expr], *, store: bool) -> None:
        """Load INDICES into B1 ... Bn, as `element` describes."""
        n = len(indices)
        for k in range(1, n + 1):
            if f"B{k}" in self.reserved:
                self.not_yet(f"a subscript in B{k}, the fast parameter")
        simple = [
            self.operand(ix, Type.INTEGER)
            if isinstance(ix, Name | Num)
            else None
            for ix in indices
        ]
        computed = [k for k, s in enumerate(simple) if s is None]
        last = computed[-1] if computed else None
        for k in computed:
            self.gen(rearrange_in(self.info, indices[k]), Type.INTEGER)
            if k == last:
                self.to_register(f"B{k + 1}")
            else:
                self.emit("STO", "B6", "B6+1")
        for k in reversed(range(n)):
            if k == last:
                continue
            reg = f"B{k + 1}"
            if (index := simple[k]) is None:
                self.emit("CLA", "B6-1", "B6-1")
                self.emit("CLA", "U", f"U->{reg}")
            else:
                self.emit("CLA" if store else "CLA+40", index, f"U->{reg}")

    def array_element(self, e: ArrayRef) -> str:
        """Load an ARRAY element's element; return its operand (1967
        p.26 rule 12).  1964 GENIE has no ARRAY.
        """
        return self.not_yet(f"({e.inner.base}_..)_..")

    def element_base(self, sym: Symbol) -> str:
        """Return the indirect address of a non-scalar's codeword (p.81)."""
        if sym.shape is Shape.SCALAR:
            return self.not_yet(f"subscripts of the scalar {sym.name}")
        if sym.storage is Storage.PARAMETER and not (
            self.fast or self.single_store
        ):
            return self.parameter_operand(sym)
        if sym.storage is Storage.EXTERNAL and sym.fixed is None:
            return "*" + self.ref(sym)
        return self.not_yet(f"subscripts of {sym.name}")

    def to_b(self, sym: Symbol, reg: str) -> None:
        """Load a non-scalar's codeword address into B1 or B2."""
        self.emit("CLA", self.representation(sym), f"U->{reg}")

    def scalar_product(self, e: BinOp) -> None:
        """Leave the scalar product of two vectors, ``V1 * V2``, in U."""
        raise NotImplementedError

    @override
    def nonscalar_assign(self, target: Symbol | Sub, value: Expr) -> None:
        """Code a vector or matrix equation: the value in U*, then stored."""
        raise NotImplementedError

    def copy_to_accumulator(self, sym: Symbol) -> None:
        """Copy a named non-scalar to U*."""
        raise NotImplementedError

    def scale(self, scalar: Expr) -> None:
        """Multiply U* by a floating scalar."""
        raise NotImplementedError

    def store_accumulator(self, target: Symbol) -> None:
        """Store U* in a named non-scalar: the template of p.83 (SUBR
        words 37-44).  STEX frees the target's old storage, U*'s codeword
        moves to the target, and the block's back-reference is updated.
        """
        self.to_b(target, "B1")
        self.store_accumulator_at_b1()

    def store_accumulator_at_b1(self) -> None:
        """Store U* at the codeword whose address is in B1: the template
        of p.83 after its ``CLA A,U->B1``.
        """
        self.tsr(self.routine("stex"), "U->B2", setu="Z")
        self.move_accumulator_to_b1()

    def move_accumulator_to_b1(self) -> None:
        """Move U*'s codeword to the word whose address is in B1, clear
        U*, and point the block's back-reference at the word (p.83).
        """
        self.emit("LDR->", f"{self.accumulator:o}", "R->B2", setu="Z")
        self.emit("STO", "@B1", setu="R")
        self.emit("RPA,WTG", "B2", setu="B1")

    @override
    def store_element(self, target: Sub, value: Expr) -> None:
        """Store VALUE in an element (SUBR words 70-100 and 113-114)."""
        if (
            isinstance(value, Num)
            and value.kind != "octal"
            and value.value == 0
        ):
            self.emit("STO", self.element(target, store=True), setu="Z")
            return
        want = self.type_of(value)
        if isinstance(value, Name | Num) and (
            text := self.operand(value, want)
        ):
            at = self.element(target, store=True)
            self.emit("CLA", text)
            self.emit("STO", at)
            return
        self.gen(value, want, top=True)
        self.store_u(target)

    @override
    def store_u(self, target: Name | Sub) -> None:
        """Store U in TARGET; an element's indices are loaded while U
        waits on the B6-list (SUBR words 170-173).
        """
        if isinstance(target, Name):
            self.store(self.symbol(target.name))
            return
        self.emit("STO", "B6", "B6+1")
        at = self.element(target, store=True)
        self.emit("CLA", "B6-1", "B6-1")
        self.emit("STO", at)

    # -------------------------------------------------------- Booleans

    def boolean(self, e: Expr) -> None:
        """Leave a Boolean value in U (1964 p.84-85; SP64 p.99 words 4-6).

        TRUE is ...7777 and FALSE ...7776 (p.20): bit 1 is the value.
        """
        match e:
            case Power() if self.logical(e):
                self.light(e, self.line)
            case Not(e=x):
                self.boolean(x)
                self.emit("ORU", "@77776", setu="-U")
            case BinOp():
                self.boolean_op(e)
            case Call():
                self.call(e)
            case Rel():
                self.relation_value(e)
            case _:
                text = self.operand(e, Type.BOOLEAN)
                if text is None:  # a function executed implicitly (p.78)
                    self.compute(e, Type.BOOLEAN)
                else:
                    self.emit("CLA", text)

    def relation_value(self, r: Rel) -> None:
        """Leave TRUE or FALSE in U for a relation used as a value (1967
        p.26 rule 13; planner's call 38).

        The manual shows no template.  Call 38 loads the FALSE constant,
        tests, and loads the TRUE constant on the true path; our test
        leaves the difference of the sides in U (`test`), so the loads
        follow it: ``IF(test)TRA`` to ``CLA ←TRUE``, else ``CLA ←FALSE``
        and a transfer past it.  Only 1967 GENIE has relations as values.
        """
        true, end = Mark(), Mark()
        self.branch_true(r, true)
        self.emit("CLA", self.constant(FALSE_WORD, f"OCT {FALSE_WORD:o}"))
        self.transfer("TRA", end)
        self.place(true)
        self.emit("CLA", self.constant(TRUE_WORD, f"OCT {TRUE_WORD:o}"))
        self.place(end)

    def boolean_op(self, e: BinOp) -> None:
        """``+ * - /`` of Booleans (p.84-85), in the order written."""
        right = self.operand(e.right, Type.BOOLEAN)
        left = self.operand(e.left, Type.BOOLEAN)
        if right is not None:
            self.boolean(e.left)
            self.boolean_apply(e.op, right)
        elif left is not None and e.op != "/":  # ORU, AND, SYD commute
            self.boolean(e.right)
            self.boolean_apply(e.op, left)
        else:
            self.boolean(e.right)
            temp = self.save()
            self.boolean(e.left)
            if temp == "B6":
                self.boolean_apply(e.op, "B6-1", "B6-1")
            else:
                self.boolean_apply(e.op, temp)
                self.free.append(temp)
                self.free.sort()

    # -------------------------------------------------------- predicates

    def test(self, p: Pred) -> str:
        """Code P up to its test; return the test's name for IF(...).

        A relation is coded as the difference of its sides, whose sign
        and zero tests decide it.  This is our choice, made before the
        notes (1964 p.85) were to hand; SUBR's listing tests with
        ``IF(...)SKP`` of the other side instead.  A Boolean is tested
        by its bit 1 (SP64 p.99 word 7).
        """
        match p:
            case Rel(op=op, left=lhs, right=rhs):
                types = {self.type_of(lhs), self.type_of(rhs)}
                want = Type.FLOAT if Type.FLOAT in types else Type.INTEGER
                diff = BinOp(
                    "-",
                    rearrange_in(self.info, lhs),
                    rearrange_in(self.info, rhs),
                )
                self.gen(diff, want, top=True)
                return _REL_TESTS[op]
            case Flag(name=name):
                return name
            case And() | Or():  # pragma: no cover - branch_* take these
                raise AssertionError(p)
            case _:
                self.boolean(rearrange_in(self.info, p))
                return "ODD"

    @override
    def branch_false(self, p: Pred, false: Mark) -> None:
        """Fall through when P holds, else go to FALSE (SP64 p.99 words
        7-10: ``IF(...)TRA CC+1``, ``TRA`` on).
        """
        match p:
            case And(l=lhs, r=rhs):
                self.branch_false(lhs, false)
                self.branch_false(rhs, false)
            case Or(l=lhs, r=rhs):
                true = Mark()
                self.branch_true(lhs, true)
                self.branch_false(rhs, false)
                self.place(true)
            case _:
                self.emit(f"IF({self.test(p)})TRA", "CC+1")
                self.transfer("TRA", false)

    def branch_true(self, p: Pred, true: Mark) -> None:
        """Go to TRUE when P holds, else fall through."""
        match p:
            case And(l=lhs, r=rhs):
                false = Mark()
                self.branch_false(lhs, false)
                self.branch_true(rhs, true)
                self.place(false)
            case Or(l=lhs, r=rhs):
                self.branch_true(lhs, true)
                self.branch_true(rhs, true)
            case _:
                self.transfer(f"IF({self.test(p)})TRA", true)

    # -------------------------------------------------------- calls

    def tsr(self, target: str, aux: str = "", setu: str = "") -> None:
        """TSR, then ``SPF @*END+1`` if parameters are addressed through
        PF (p.82, p.88).
        """
        self.emit("TSR", target, aux, setu).aux_ok = False
        if self.uses_pf:
            self.emit("SPF", "@*END+1")

    @override
    def call(self, c: Call) -> None:
        """Execute a program or library function; its result is in U.

        RECONSTRUCTION fast-call: how a program whose single parameter is
        a fast register is called. Evidence: 1964 p.76-77 and 1967 p.83
        give only the callee's side, which saves only PF, "assumes no
        parameter addressing" and ends ``TRA Z``, not fetching T7 as the
        other ENDs do; no caller survives. Ours: a one-argument call, the
        argument the callee's own register (anything for ``Z``; analysis
        checks it) with its value in T7; no preload or temporary in T4-T6
        across it (`registers_in`); then ``CLA T7`` takes RESULT.
        """
        key = ap2_name(c.name)
        target = self.call_target(c)
        outer, self.held = self.held, []
        if len(c.args) == 1:
            self.single(c.args[0], key, target)
        else:
            for arg in c.args:
                self.push(arg)
            self.tsr(target)
        self.release()
        self.held = outer
        if key in self.fast_callees:  # reconstruction fast-call
            self.emit("CLA", "T7")

    def hold(self, arg: Expr) -> str | None:
        """Leave a computed non-scalar ARG at ←Pn; return ←Pn, or None."""
        del arg
        return None

    def release(self) -> None:
        """Free the ←Pn `hold` filled for the call just made."""

    def call_into_accumulator(self, c: Call) -> None:
        """Execute C, whose result is a vector or matrix: the callee
        leaves it in U* (1964 p.78; 1967 p.87; PFIT words 113-123), for
        the caller to store or operate on.  `call_target` asks
        `accumulating` whether a non-scalar result is wanted.
        """
        self.into_accumulator = True
        self.call(c)

    def accumulating(self) -> bool:
        """Say whether the call being coded was made by
        `call_into_accumulator`, and clear the flag for the calls in its
        arguments.
        """
        accumulate, self.into_accumulator = self.into_accumulator, False
        return accumulate

    def single(self, arg: Expr, key: str, target: str) -> None:
        """One argument goes to T7 (p.80; SUBR word 4, REMND word 7)."""
        if isinstance(arg, Name):
            sym = self.symbol(arg.name)
            if sym.shape is not Shape.SCALAR:
                self.emit("CLA", self.representation(sym), "U->T7")
                self.tsr(target)
                return
        want = self.type_of(arg)
        if key in self.floated_args and key in self.library:
            want = Type.FLOAT
        if isinstance(arg, Name | Num | Neg | Abs) and (
            text := self.operand(arg, want)
        ):
            self.emit("CLA", text, "U->T7")
            self.tsr(target)
            return
        self.gen(arg, want, top=True)
        self.tsr(target, "U->T7")

    # -------------------------------------------------------- I/O calls

    def io_calls(
        self,
        st: Io,
        op: int,
        matrices: int | None,
        functions: int | None = None,
    ) -> None:
        """Code the I/O program's calls for ST (1964 p.65 words 200-206).

        ``SB1 @op`` and ``TRA`` to the I/O program, then a parameter word
        for each name, then a null word; the I/O program returns after
        the null.  A parameter word has no room for a shape (planner's
        call 8), so where MATRICES is given (DATA, and in 1967 INPUT and
        OUTPUT) a matrix is a call of its own with ``SB1 @matrices``; the
        other names of the list keep their order around it; so is a
        function, with ``SB1 @functions`` (1967 PUNCH and READ).  The I/O
        program's reference is taken before the names' (EXAMP's ←INOU
        at 77774, before X0 ... XE, 1967 p.70).
        """
        runs: list[tuple[int, list[str]]] = []
        for name in st.names:
            item = op
            sym = self.symbol(name)
            if matrices is not None and sym.shape is Shape.MATRIX:
                item = matrices
            if functions is not None and sym.function:
                item = functions
            if runs and runs[-1][0] == item:
                runs[-1][1].append(name)
            else:
                runs.append((item, [name]))
        for item, names in runs:
            target = self.routine("io")
            words = [self.io_word(st.verb, name) for name in names]
            self.emit("SB1", f"@{item:o}")
            self.emit("TRA", target)
            for setu, opn, address, aux in words:
                self.emit(opn, address, aux, setu)
            self.emit("OCT", "0")

    def io_word(self, verb: str, name: str) -> tuple[str, str, str, str]:
        """Return the (SETU, OPN, ADDR, AUX) text of NAME's parameter
        word (planner's call 8): the name in bits 1-30, and an address
        field in bits 31-54.

        RECONSTRUCTION io-parameter-word: how an I/O command's parameter
        word addresses its item. Evidence: SUBR's listing (1964 p.65,
        words 202-206) shows five parameter words after the call of the
        I/O program, each a name in printer hexads followed by an
        address field; LIB67 p.164 says each holds "name in BCD and
        addressing information"; no page says how the I/O program reads
        the field. Ours: the name in bits 1-30, blank 25 filling it;
        bits 31-54 read as an order's address field: ``*PF+(k-1)`` for
        a scalar parameter, ``PF+(k-1)`` for a non-scalar one, the
        CC-relative label of an internal scalar, and for an external the
        address of its reference word, which the I/O program knows by
        the name in its bits 1-30.
        """
        sym = self.symbol(name)
        address = self.io_address(verb, sym)
        # The name as AP1 spells it: in 1967, I. for the private I (call 42).
        setu, opn, aux, im = name_order_fields(self.label(sym.name))
        if im & 2:
            address = f"|{address}|"
        if im & 1:
            address = "-" + address
        if im & 4:
            address = "@" + address
        return f"{setu:02o}", f"{opn:05o}", address, f"{aux:02o}"

    def io_address(self, verb: str, sym: Symbol) -> str:
        """Return the address field of SYM's I/O parameter word (planner's
        call 8; reconstruction io-parameter-word).  A function parameter's
        is its word, which holds the function's ``*`` codeword address.
        """
        scalar = sym.shape is Shape.SCALAR and not sym.function
        match sym.storage:
            case Storage.PARAMETER if self.single_store:
                return self.storage_label(sym)
            case Storage.PARAMETER if scalar:
                return self.parameter_operand(sym)
            case Storage.PARAMETER:
                return self.parameter_word(sym)
            case Storage.EXTERNAL if sym.fixed is None:
                return self.ref(sym)
            case Storage.INTERNAL | Storage.CONSTANT if scalar:
                return self.storage_label(sym)
            case _:
                return self.not_yet(f"{verb} of {sym.name}")

    def parameter_word(self, sym: Symbol) -> str:
        """Return the address of a parameter's word: what it is passed by,
        in the dialect's spelling (`parameter_word_operand`).
        """
        return self.parameter_word_operand(sym)

    def representation(self, sym: Symbol) -> str:
        """Return the word a non-scalar is passed by: its codeword address."""
        if sym.storage is Storage.PARAMETER and not self.single_store:
            return self.parameter_word(sym)
        if sym.storage is Storage.EXTERNAL and sym.fixed is None:
            return self.ref(sym)
        return self.not_yet("this non-scalar as an argument")

    def storage_label(self, sym: Symbol) -> str:
        """Return the label of a scalar stored in the program, or ""."""
        match sym.storage:
            case Storage.INTERNAL:
                return self.scratch(self.label(sym.name))
            case Storage.CONSTANT:
                return self.keep(
                    self.label(sym.name), f"OCT {sym.constant or 0:o}"
                )
            case Storage.LABEL:
                return self.label(sym.name)
            case Storage.PARAMETER if self.single_store:
                return self.scratch(self.single_parameter_label(sym))
        return ""

    @override
    def scratch(self, label: str) -> str:
        """Return the operand of a word the program writes: an internal
        scalar, ←Pn, ←INCk or ←FINk, kept after END under LABEL.
        """
        return self.keep(label, "OCT 0")

    @override
    def label(self, name: str) -> str:
        """Return the AP1 label of a GENIE name (AP1 spelling): itself."""
        return name

    def push(self, arg: Expr) -> None:
        """Push an argument's address on the B6-list (p.80-81): a number
        or a scalar expression is stored at ←Pn and ←Pn's address pushed
        (a computed vector or matrix: `NonScalarWalk.push`).
        """
        sym = self.symbol(arg.name) if isinstance(arg, Name) else None
        if sym is not None and not sym.function:
            if sym.storage is Storage.PARAMETER and not (
                self.fast or self.single_store
            ):
                self.emit("CLA+2", self.parameter_word(sym), "B6+1")
                return
            if sym.storage is Storage.EXTERNAL and sym.fixed is None:
                self.emit("CLA+2", self.ref(sym), "B6+1")
                return
            if label := self.storage_label(sym):
                self.emit("BAU+2", "@" + label, "B6+1", setu="Z")
                return
            if sym.shape is not Shape.SCALAR:
                self.not_yet("this non-scalar as an argument")
        self.p_count += 1
        name = self.scratch(f"←P{self.p_count}")
        self.gen(arg, self.type_of(arg), top=True)
        self.emit("STO", name, "I->B1")
        self.emit("BNA+2", "@Z", "B6+1", setu="B1")

    # -------------------------------------------------------- inline words

    @override
    def inline(self, st: Ap2 | Bcd | Numbers) -> None:
        """Place an AP2 line, BCD text or NUMBERS where written (p.35-36)."""
        match st:
            case Ap2(text=text):
                self.ap2(text)
            case Bcd(text=text):
                self.bcd(text)
            case Numbers(values=values):
                self.numbers(values)

    def ap2(self, text: str) -> None:
        """Place an AP2 line, translated by `asm.ap2_line` (p.35)."""
        try:
            line = ap2_line(" " + text, opcodes=self.info.opcodes)
        except AssemblyError as exc:
            raise GenieError(self.line, str(exc)) from None
        line = self.ap2_operands(line)
        for name, code in self.info.opcodes.items():
            if re.search(
                rf"(?<![\w.←]){re.escape(ap2_name(name))}(?![\w.])", line
            ):
                self.equ[ap2_name(name)] = code
        for tok in re.findall(r"[.←A-Z][A-Za-z0-9.]*", line):
            sym = self.info.symbols.get(tok)
            if sym is not None and sym.storage in (
                Storage.INTERNAL,
                Storage.CONSTANT,
            ):
                self.storage_label(sym)
        order = self.emit("")
        order.raw = line

    def ap2_operands(self, line: str) -> str:
        """Return an AP2 line's AP1 text with its GENIE names resolved.

        1964 GENIE keeps them as written (p.35).
        """
        return line

    def bcd(self, text: str) -> None:
        """BCD text in the program, 9 characters a word (p.36)."""
        order = self.emit("BCD", text)
        order.comment = ""  # the rest of a BCD line is its text
        order.size = max(1, -(-len(text) // 9))

    def numbers(self, values: tuple[Num, ...]) -> None:
        """NUMBERS: real, integer or octal words in the program (p.35)."""
        for n in values:
            if n.kind == "octal":
                self.emit("OCT", f"{int(n.value) & WORD_MASK:o}")
            elif n.kind == "float":
                self.emit("DEC", repr(float(n.value)))
            else:
                self.emit("DEC", str(int(n.value)))

    # -------------------------------------------------------- the program

    def program(self) -> Generated:
        """Return the program's AP1 text and reference labels."""
        self.prologue()
        for st in self.info.body:
            self.statement(st)
        self.line = 0
        self.epilogue()
        self.resolve()
        before, after = self.layout()
        lines = [f"{self.info.name} ORG"]
        lines += [f"{name} EQU {code:05o}" for name, code in self.equ.items()]
        lines += before
        lines += [o.text() for o in self.orders]
        lines += after
        lines.append(" END")
        return Generated("\n".join(lines) + "\n", tuple(self.refs))


def name_order_fields(name: str) -> tuple[int, int, int, int]:
    """Return the (SETU, OPN, AUX, IM) fields that hold NAME's word.

    They put bits 1-30 of `name_word` (the name in printer hexads) in an
    order, for the I/O parameter words of 1964 p.65 (planner's call 8).
    """
    bits = name_word(name) >> 24
    return bits >> 24 & 0o77, bits >> 9 & 0o77777, bits >> 3 & 0o77, bits & 7


def mentions(e: Expr, nonscalar: Callable[[Expr], Symbol | None]) -> bool:
    """Say whether E names a vector or matrix outside subscripts."""
    match e:
        case Name():
            return nonscalar(e) is not None
        case Neg(e=x) | Abs(e=x) | Not(e=x):
            return mentions(x, nonscalar)
        case BinOp(left=lhs, right=rhs) | Power(base=lhs, exponent=rhs):
            return mentions(lhs, nonscalar) or mentions(rhs, nonscalar)
        case Call(args=args):
            return any(mentions(a, nonscalar) for a in args)
        case _:
            return False


@dataclass(frozen=True)
class Generated:
    """One program's AP1 text and the labels of its reference words."""

    ap1: str
    refs: tuple[str, ...]  # in order; one contiguous block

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
from typing import NoReturn

from ..asm import AssemblyError, ap2_line, ap2_name, name_word
from ..word import WORD_MASK, float_word, int_to_word, mant_to_int
from .analyse import ProgramInfo, Storage, Symbol, rearrange_in
from .dialect import GenieError
from .emit import REGISTER_TEXT, Emitter, Mark, Order, absolute, negated
from .library import LibraryFunction, Shape, Type
from .nodes import (
    Abs,
    Address,
    And,
    Ap2,
    ArrayRef,
    Assign,
    Bcd,
    BinOp,
    Call,
    CondAssign,
    Declare,
    Equation,
    Execute,
    Expr,
    Flag,
    For,
    Io,
    Jump,
    Let,
    Name,
    Neg,
    Not,
    Num,
    Numbers,
    Or,
    Power,
    Pred,
    Rel,
    Rem,
    Repeat,
    Stmt,
    Sub,
)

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
    "single_parameter_label",
    "routine",
    "call_target",
    "light",
    "boolean_apply",
    "io",
    "layout",
)
"""The methods a dialect's generator gives; `Generator`'s raise."""

TEMPS = ("T4", "T5", "T6")  # 1964 p.87
TRUE = 0o007777777777777777  # 1964 p.20; 1967 p.98
FALSE = 0o007777777777777776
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
_LOOP_DIGITS = "123456789abcdefghijklmnopqrstuvwxyz"  # ←FORk, k (p.86)


@dataclass
class _Loop:
    """An open FOR: what its REPEAT needs (1964 p.86-87)."""

    k: str  # the loop's digit, for ←FORk and ←RPTk
    param: Symbol
    head: str  # ←FORk, or the FOR's own label
    m: int  # the test is at head+m
    incr: str  # the increment's operand
    step: int | None  # the explicit integer increment, if it is one
    exits: list[Order]  # the test's transfers out of the loop


class Generator(Emitter):
    """The code of one program, statement by statement.

    A dialect's subclass gives the hooks named in `HOOKS` and the class
    attributes below.  FAST_CALLEES are the programs of the set whose
    single parameter is a fast register (AP1 spelling); a call of one is
    not generated yet.
    """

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
        k = len(self.params)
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
        k = len(self.params)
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

    def not_yet(self, what: str) -> NoReturn:
        raise GenieError(self.line, f"not implemented yet: {what}")

    def symbol(self, name: str) -> Symbol:
        return self.info.symbols[ap2_name(name)]

    # -------------------------------------------------------- operands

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
            ):
                return None

    def scalar(self, sym: Symbol) -> None:
        if sym.shape is not Shape.SCALAR:
            self.not_yet("vector and matrix operations")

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
            case Num() | Address() | Not() | Rel():  # pragma: no cover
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
        """``V1 * V2`` of two vectors: *223, the result in U (SUBR words
        24-30).  Other non-scalar arithmetic in a formula is milestone 2.
        """
        left, right = self.nonscalar(e.left), self.nonscalar(e.right)
        if e.op != "*" or left is None or right is None:
            self.not_yet("vector and matrix arithmetic (milestone 2)")
        if Shape.MATRIX in (left.shape, right.shape):
            self.not_yet("matrix products (milestone 2)")
        self.to_b(left, "B1")
        self.to_b(right, "B2")
        self.tsr(self.routine("scalar product"))

    def nonscalar_assign(self, target: Symbol, value: Expr) -> None:
        """Code a vector or matrix equation: the value in U*, then stored.

        A named operand is copied to U* first (*220, p.83), since *226
        consumes its operand (planner's call 10; SUBR words 31-33); a
        scalar times it is ``LDR`` the scalar and ``R TSR *226`` (words
        34-36), or the scalar computed into U.
        """
        value = rearrange_in(self.info, value)
        if (sym := self.nonscalar(value)) is not None:
            self.copy_to_accumulator(sym)
        elif isinstance(value, BinOp) and value.op == "*":
            left, right = (
                self.nonscalar(value.left),
                self.nonscalar(value.right),
            )
            if (left is None) == (right is None):
                self.not_yet("vector and matrix arithmetic (milestone 2)")
            sym = left or right
            scalar = value.right if left is not None else value.left
            if sym is None or mentions(scalar, self.nonscalar):
                self.not_yet("vector and matrix arithmetic (milestone 2)")
            self.copy_to_accumulator(sym)
            self.scale(scalar)
        else:
            self.not_yet("vector and matrix arithmetic (milestone 2)")
        self.store_accumulator(target)

    def copy_to_accumulator(self, sym: Symbol) -> None:
        """Copy a named non-scalar to U* (p.83: CLA A,U->B2; Z TSR *220)."""
        self.to_b(sym, "B2")
        self.tsr(self.routine("copy"), "U->B1", setu="Z")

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
        self.emit("CLA", self.constant(FALSE, f"OCT {FALSE:o}"))
        self.transfer("TRA", end)
        self.place(true)
        self.emit("CLA", self.constant(TRUE, f"OCT {TRUE:o}"))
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

    def call(self, c: Call) -> None:
        """Execute a program or library function; its result is in U."""
        key = ap2_name(c.name)
        target = self.call_target(c)
        if len(c.args) == 1:
            self.single(c.args[0], key, target)
            return
        for arg in c.args:
            self.push(arg)
        self.tsr(target)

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

    def io_calls(self, st: Io, op: int, matrices: int | None) -> None:
        """Code the I/O program's calls for ST (1964 p.65 words 200-206).

        ``SB1 @op`` and ``TRA`` to the I/O program, then a parameter word
        for each name, then a null word; the I/O program returns after
        the null.  A parameter word has no room for a shape (planner's
        call 8), so where MATRICES is given (DATA, and in 1967 INPUT and
        OUTPUT) a matrix is a call of its own with ``SB1 @matrices``; the
        other names of the list keep their order around it.  The I/O
        program's reference is taken before the names' (EXAMP's ←INOU
        at 77774, before X0 ... XE, 1967 p.70).
        """
        runs: list[tuple[int, list[str]]] = []
        for name in st.names:
            item = op
            shape = self.symbol(name).shape
            if matrices is not None and shape is Shape.MATRIX:
                item = matrices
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
        """
        sym = self.symbol(name)
        scalar = sym.shape is Shape.SCALAR
        match sym.storage:
            case Storage.PARAMETER if self.fast:
                return self.not_yet(f"{verb} of a fast parameter")
            case Storage.PARAMETER if self.single_store:
                address = self.storage_label(sym)
            case Storage.PARAMETER if scalar:
                address = self.parameter_operand(sym)
            case Storage.PARAMETER:
                address = self.parameter_word(sym)
            case Storage.EXTERNAL if sym.fixed is None:
                address = self.ref(sym)
            case Storage.INTERNAL | Storage.CONSTANT if scalar:
                address = self.storage_label(sym)
            case _:
                return self.not_yet(f"{verb} of {name}")
        # The name as AP1 spells it: in 1967, I. for the private I (call 42).
        setu, opn, aux, im = name_order_fields(self.label(sym.name))
        if im & 2:
            address = f"|{address}|"
        if im & 1:
            address = "-" + address
        if im & 4:
            address = "@" + address
        return f"{setu:02o}", f"{opn:05o}", address, f"{aux:02o}"

    def parameter_word(self, sym: Symbol) -> str:
        """Return the address of a parameter's word: what it is passed by."""
        return self.parameter_operand(sym).removeprefix("*")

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

    def scratch(self, label: str) -> str:
        """Return the operand of a word the program writes: an internal
        scalar, ←Pn, ←INCk or ←FINk, kept after END under LABEL.
        """
        return self.keep(label, "OCT 0")

    def label(self, name: str) -> str:
        """Return the AP1 label of a GENIE name (AP1 spelling): itself."""
        return name

    def push(self, arg: Expr) -> None:
        """Push an argument's address on the B6-list (p.80-81)."""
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

    # -------------------------------------------------------- commands

    def statement(self, st: Stmt) -> None:
        self.begin(st)
        match st:
            case Assign(equations=eqs):
                self.command(eqs)
            case Execute(cases=cases, equations=()):
                self.cases([(call, pred) for call, pred in cases])
            case CondAssign(target=target, cases=cases):
                self.cond_assign(target, cases)
            case Jump(cases=cases):
                self.jump(cases)
            case For():
                self.for_(st)
            case Repeat():
                self.repeat(st)
            case Ap2() | Bcd() | Numbers():
                self.inline(st)
            case Io():
                self.io(st)
            case Declare() | Let() | Rem():
                pass
            case _:
                self.not_yet(type(st).__name__)

    def begin(self, st: Stmt) -> None:
        """Start a statement: its line, its label and its comment."""
        self.line = st.line
        if st.label:
            self.label_next(self.label(ap2_name(st.label)))
        self.comment = f"line {st.line}"

    def command(
        self, eqs: tuple[Equation, ...], call: Call | None = None
    ) -> None:
        """Code an arithmetic command or EXECUTE, setting up T4-T6."""
        named = self.named_registers(eqs, call)
        if call is not None:
            self.free = [t for t in TEMPS if t not in named]
            self.call(call)
        for eq in eqs:
            self.free = [t for t in TEMPS if t not in named]
            self.equation(eq)
        self.preloaded = {}

    def named_registers(
        self, eqs: tuple[Equation, ...], call: Call | None
    ) -> set[str]:
        """T4-T6 named in the command, or held by a fast parameter, which
        the compiler leaves alone.
        """
        exprs: list[Pred] = [eq.value for eq in eqs]
        exprs += [eq.target for eq in eqs if isinstance(eq.target, Name)]
        if call is not None:
            exprs.append(call)
        return self.registers_in(exprs)

    def registers_in(self, exprs: Sequence[Pred]) -> set[str]:
        """T4-T6 named in EXPRS, or held by a fast parameter."""
        named = set()
        for e in exprs:
            for n in _names(e):
                sym = self.info.symbols.get(ap2_name(n))
                if sym is not None and sym.register in TEMPS:
                    named.add(sym.register)
        return named | self.reserved

    def equation(self, eq: Equation) -> None:
        value = rearrange_in(self.info, eq.value)
        if isinstance(eq.target, Sub):
            self.preload([value])
            self.store_element(eq.target, value)
            self.preloaded = {}
            return
        sym = self.symbol(eq.target.name)
        if sym.shape is not Shape.SCALAR:
            self.nonscalar_assign(sym, eq.value)
            return
        self.preload([value])
        self.gen(value, self.type_of(value), top=True)
        self.preloaded = {}
        self.store(sym)

    def preload(self, exprs: Sequence[Pred]) -> None:
        """Load scalars mentioned twice or more into T6, T5, T4 (p.87)."""
        counts: dict[str, int] = {}
        syms: dict[str, Symbol] = {}
        names = [n for e in exprs for n in _names(e)]
        for n in reversed(names):
            sym = self.info.symbols.get(ap2_name(n))
            if sym is None or sym.function or sym.shape is not Shape.SCALAR:
                continue
            if sym.storage not in (
                Storage.INTERNAL,
                Storage.EXTERNAL,
                Storage.PARAMETER,
            ) or (sym.storage is Storage.PARAMETER and self.fast):
                continue
            counts[sym.name] = counts.get(sym.name, 0) + 1
            syms[sym.name] = sym
        for name, count in counts.items():
            if count < 2 or not self.free:
                continue
            reg = self.free.pop()  # T6 first
            self.emit("CLA", self.value(syms[name]), f"U->{reg}")
            self.preloaded[name] = reg

    def store(self, sym: Symbol) -> None:
        """Store U in a scalar, unconverted (p.83)."""
        match sym.storage:
            case Storage.REGISTER:
                if sym.register in ("SL", "IL", "CC", ""):
                    self.not_yet(f"a store into {sym.register or sym.name}")
                self.to_register(sym.register)
            case Storage.PARAMETER if self.fast:
                self.to_register(sym.name)
            case Storage.INTERNAL | Storage.PARAMETER | Storage.EXTERNAL:
                self.emit("STO", self.value(sym))
            case _:  # pragma: no cover
                self.not_yet(f"a store into {sym.name}")

    def temporaries_for(self, exprs: Sequence[Pred]) -> None:
        """Free the T4-T6 that EXPRS and the program leave alone."""
        named = self.registers_in(exprs)
        self.free = [t for t in TEMPS if t not in named]

    def cases(self, cases: list[tuple[Expr, Pred | None]]) -> None:
        """Code a conditional EXECUTE (p.30).

        Each case is its predicate (falling through when it holds, as in
        SP64 p.99 words 7-10), its EXECUTE, and a transfer to the end.
        This is our choice, following the jump's case structure.
        """
        end = Mark()
        for k, (value, pred) in enumerate(cases):
            last = k == len(cases) - 1
            following = Mark()
            self.temporaries_for([value] if pred is None else [value, pred])
            if pred is not None:
                self.branch_false(pred, following)
            if isinstance(value, Call):
                self.command((), value)
            if not last:
                self.transfer("TRA", end)
            self.place(following)
        self.place(end)

    def cond_assign(
        self,
        target: Name | Sub,
        cases: tuple[tuple[Expr, Pred | None], ...],
    ) -> None:
        """Code ``A = E1 if P1, ..., En+1`` (p.24) as SUBR words 146-173.

        The scalars named twice or more in the predicates and values are
        loaded into T6, T5, T4 first (word 146).  Each case is its
        predicate, its value left in U and a transfer to the store
        (words 147-167); the store follows the last case (words 170-173).
        Without a default, a last case that fails skips the store, as
        the jump's does (our choice; the listing has a default).
        """
        sym = self.symbol(
            target.base if isinstance(target, Sub) else target.name
        )
        if isinstance(target, Name) and sym.shape is not Shape.SCALAR:
            self.not_yet("conditional vector and matrix equations")
        exprs: list[Pred] = [v for v, _ in cases]
        exprs += [p for _, p in cases if p is not None]
        self.temporaries_for([*exprs, target])
        self.preload([e for v, p in cases for e in (p, v) if e is not None])
        store, end = Mark(), Mark()
        for k, (value, pred) in enumerate(cases):
            last = k == len(cases) - 1
            following = end if last else Mark()
            if pred is not None:
                self.branch_false(pred, following)
            expr = rearrange_in(self.info, value)
            self.gen(expr, self.type_of(expr), top=True)
            if not last:
                self.transfer("TRA", store)
                self.place(following)
        self.place(store)
        self.store_u(target)
        self.place(end)
        self.preloaded = {}

    def jump(self, cases: tuple[tuple[str, Pred | None], ...]) -> None:
        """``CC = #A1 if P1, ..., #An+1`` (p.27; SP64 p.99 words 4-32).

        Each case is the predicate, ``IF(...)TRA CC+1``, ``TRA`` to the
        next case, ``CLA @label`` and a TRA to the shared store order,
        ``20040`` with AUX U->CC.  A lone ``CC = #A`` is ``CLA @A,U->CC``
        (word 37).  With no default, a case that fails at the end skips
        the store (our choice; the listing always has a default).
        """
        if len(cases) == 1 and cases[0][1] is None:
            self.emit("CLA", "@" + self.label(ap2_name(cases[0][0])), "U->CC")
            return
        store, after = Mark(), Mark()
        self.temporaries_for([p for _, p in cases if p is not None])
        for k, (label, pred) in enumerate(cases):
            last = k == len(cases) - 1
            following = after if last else Mark()
            if pred is not None:
                self.branch_false(pred, following)
            self.emit("CLA", "@" + self.label(ap2_name(label)))
            if pred is not None and not last:
                self.transfer("TRA", store)
            if not last:
                self.place(following)
        self.place(store)
        self.emit("20040", aux="U->CC")
        self.place(after)

    # -------------------------------------------------------- loops

    def for_(self, st: For) -> None:
        """``FOR P = A,B,C`` (p.28; the p.86-87 template).

        A to P; then the test at ←FORk+m.  With an explicit integer
        increment (condensation C) it is ``CLA C``, ``IF(POS)SKP P`` (or
        NEG for a negative increment) and ``TRA ←RPTk+n``, as SUBR words
        143-145; an explicit integer C is in the address field
        (condensation B).  Otherwise the increment's sign picks the test:
        ``LT7 C``, ``Z IF(POS)SKP B``, ``T7 IF(POS)SKP P,CC+1``, ``T7
        IF(NEG)SKP P``, ``TRA ←RPTk+n``.  A computed increment or final
        value is stored first (condensation A), in ←INCk or ←FINk after
        END: p.86 keeps it in the code (our choice).
        """
        if self.loop_count == len(_LOOP_DIGITS):
            self.not_yet(f"more than {len(_LOOP_DIGITS)} FOR loops")
        k = _LOOP_DIGITS[self.loop_count]
        self.loop_count += 1
        if st.label:
            head = self.label(ap2_name(st.label))
        else:
            head = f"←FOR{k}"
            self.label_next(head)
        start = len(self.orders)
        sym = self.symbol(st.param)
        want = sym.type
        self.temporaries_for([st.first, st.step, st.last])
        self.gen(rearrange_in(self.info, st.first), want, top=True)
        self.store(sym)
        step = _explicit_integer(st.step)
        incr = self.loop_value(st.step, want, f"←INC{k}")
        final = self.loop_value(st.last, want, f"←FIN{k}")
        self.barrier = len(self.orders)
        m = len(self.orders) - start
        param = self.value(sym)
        if step is not None:
            self.emit("CLA", final)
            self.emit(f"IF({'NEG' if step < 0 else 'POS'})SKP", param)
        else:
            self.emit("LT7", final)
            self.emit("IF(POS)SKP", incr, setu="Z")
            self.emit("IF(POS)SKP", param, "CC+1", setu="T7")
            self.emit("IF(NEG)SKP", param, setu="T7")
        exits = [self.emit("TRA")]
        self.loops.append(_Loop(k, sym, head, m, incr, step, exits))

    def loop_value(self, e: Expr, want: Type, label: str) -> str:
        """Return a FOR element's operand; an expression that is not an
        explicit number or simple name is computed and stored (p.87 A).
        """
        simple = isinstance(e, Name | Num) or (
            isinstance(e, Neg) and isinstance(e.e, Num)
        )
        if simple and (text := self.operand(e, want)) is not None:
            return text
        self.gen(rearrange_in(self.info, e), want, top=True)
        operand = self.scratch(label)
        self.emit("STO", operand)
        return operand

    def repeat(self, st: Repeat) -> None:
        """REPEAT: ``CLA incr; FAD-> P; TRA ←FORk+m`` (p.86-87; SUBR words
        174-176, FAD-> for an integer P as well).

        A fast T register adds in place (``T FAD incr,U->T``), and a B
        register counted by +-1 steps in the TRA's AUX (``TRA
        ←FORk+m,Bi+1``), as p.87 D gives them.
        """
        loop = self.loops.pop()
        tail = self.label(ap2_name(st.label)) if st.label else f"←RPT{loop.k}"
        if not st.label:
            self.label_next(tail)
        start = len(self.orders)
        sym = loop.param
        back = f"{loop.head}+{loop.m:o}"
        reg = sym.register
        if reg.startswith("B") and loop.step in (1, -1):
            self.emit("TRA", back, f"{reg}{'+' if loop.step > 0 else '-'}1")
        else:
            if reg.startswith("T"):
                self.emit("FAD", loop.incr, f"U->{reg}", setu=reg)
            elif reg:
                self.emit("CLA", self.value(sym))
                self.emit("FAD", loop.incr, f"U->{reg}")
            else:
                self.emit("CLA", loop.incr)
                self.emit("FAD->", self.value(sym))
            self.emit("TRA", back)
        after = f"{tail}+{len(self.orders) - start:o}"
        for order in loop.exits:
            order.addr = after

    # -------------------------------------------------------- inline words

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


def _explicit_integer(e: Expr) -> int | None:
    """Return the value of an explicit integer, signed or not, else None."""
    match e:
        case Num(value=v, kind="int"):
            return int(v)
        case Neg(e=Num(value=v, kind="int")):
            return -int(v)
        case _:
            return None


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


def calls_in(e: Expr) -> list[str]:
    """Return the names of the functions E calls."""
    match e:
        case Call(name=n, args=args):
            return [n] + [c for a in args for c in calls_in(a)]
        case Neg(e=x) | Abs(e=x) | Not(e=x):
            return calls_in(x)
        case BinOp(left=lhs, right=rhs):
            return calls_in(lhs) + calls_in(rhs)
        case Power(base=b, exponent=x):
            return calls_in(b) + calls_in(x)
        case Sub(indices=ix):
            return [c for i in ix for c in calls_in(i)]
        case Rel(left=lhs, right=rhs):
            return calls_in(lhs) + calls_in(rhs)
        case ArrayRef(inner=inner, indices=ix):
            return calls_in(inner) + [c for i in ix for c in calls_in(i)]
        case Num() | Name() | Address():
            return []


def _names(e: Pred) -> list[str]:
    """Return the names E mentions, left to right, with repeats."""
    match e:
        case Name(name=n):
            return [n]
        case Sub(indices=ix):
            return [n for i in ix for n in _names(i)]
        case ArrayRef(inner=inner, indices=ix):
            return _names(inner) + [n for i in ix for n in _names(i)]
        case Call(args=args):
            return [n for a in args for n in _names(a)]
        case Neg(e=x) | Abs(e=x) | Not(e=x):
            return _names(x)
        case BinOp(left=lhs, right=rhs) | Rel(left=lhs, right=rhs):
            return _names(lhs) + _names(rhs)
        case Power(base=b, exponent=x):
            return _names(b) + _names(x)
        case And(l=lhs, r=rhs) | Or(l=lhs, r=rhs):
            return _names(lhs) + _names(rhs)
        case Num() | Address() | Flag():
            return []


@dataclass(frozen=True)
class Generated:
    """One program's AP1 text and the labels of its reference words."""

    ap1: str
    refs: tuple[str, ...]  # in order; one contiguous block

"""The 1964 GENIE code generator: one program's AP1 text.

`generate` writes a program as AP1 (``NAME ORG`` ... ``END``) in the
templates of the 1964 notes (*Notes on the Genie compiler*, appendix
"Genie coding conventions", 1964 p.76-89) and the compile listings that
survive: REMND (p.62), SUBR (p.63-65) and POLY (SP64 p.99).

Layout (planner's call 3): the ←BGIN sequence, the code, the END
sequence; then constants and internal scalars in order of first use;
then the reference words, one block, in the p.50 AP1 form
``NAME BCD NAME  0000`` (``A000`` sets the ``*`` bit, for a function or a
non-scalar).

Expressions (p.83-89, read against the listings):

- Formulae are rearranged first (`rearrange_in`, p.88-89).
- A scalar mentioned two or more times on the right side of an equation
  is loaded into T6, T5, T4 before the formula (p.87, "storage of scalars
  mentioned two or more times in one equation"); REMND's B goes to T6 and
  A to T5, so the right-most is taken first.  Temporaries take the other
  T registers from T4 up (REMND's T4, POLY's T4 beside Q in T6), then the
  B6-list (p.79-80).  Fast registers the command names are not used.
- ``l op r``: with r simple, l then ``op r``; with l simple, r then
  ``op l``, or the reverse operation (BSF, VDF; SUBR word 74's
  ``16700 ←ONEF``) when op does not commute; otherwise l, saved to a
  temporary, then r, then the reverse operation on the temporary.  A
  negated l is saved without its sign, which goes on the operand
  (REMND's ``FAD -T4``).
- The first load of a formula with operations is ``21740`` (CLA with
  OP3 = 4), as every such load in the SUBR and POLY listings; a formula
  that is one operand is loaded with CLA (SUBR word 53, ``j=1``).  A load
  of T4-T7 folds into the next order's SETU (REMND words 6 and 11).
- Floating division clears R first (``12700``, REMND word 6).

Choices where the manual is silent (each is also noted where it is made):

- Integer arithmetic uses ADD, SUB, IMP and IDV (their reverses BUS and
  VDI); the manual gives no integer templates.  ``LDR @Z`` clears R
  before IDV and VDI, which move R (exponent field included) into U.
- A float raised to a constant integer 1-7 is multiplied out (p.84, SP64
  p.99 words 40-41 and 47-50); every other power calls *215 (integer to
  integer) or *216, with the exponent in R and the base in U (p.55).
- A program with no parameters gets the k=1 scalar frame without the
  store to ←T7ST.
- A single parameter that is a fast register (T4-T6, B3-B5) is the
  "fast" case of p.77; uses of it in the program are the register.  A
  call of such a program is refused only when the callee is in the same
  compile (one file); a call from another file passes T7 unchecked.
- Calls: one argument that is a name or number is loaded with
  ``CLA x,U->T7`` (SUBR word 4); one computed argument goes to T7 by the
  TSR's AUX (REMND word 7).  Several arguments are pushed as SUBR words
  47-50 and 56-61 push them: ``CLA+2 PF+k-1,B6+1`` for a parameter,
  ``Z BAU+2 @NAME,B6+1`` for an internal or named constant,
  ``CLA+2 REF,B6+1`` for an external, and ``STO ←Pn,I->B1`` then
  ``B1 BNA+2 @Z,B6+1`` for anything else (p.80-81).  ←Pn are numbered
  through the program, never reused.
- Integer arguments of SIN ... COT and FIX are floated; other arguments
  are passed as they are.
- A store into B1-B5 whose last order has its AUX in use is
  ``CLA U,U->Bi``.

Commands (1964 p.24-30, p.84-87; SP64 p.99):

- Booleans and ``SL^k``/``IL^k`` are the p.84-85 templates.  The shift
  of ``SL^k`` is the listing's 45015 (LRS) where p.85 reads LUR.
- A jump is the SP64 p.99 template (words 4-32).  Transfers inside one
  command are CC-relative, as in the listing.
- A conditional equation is SUBR words 146-173 (1964 p.64-65): the
  scalars named twice or more in it are loaded first, each case leaves
  its value in U, and one store follows.  A conditional EXECUTE is
  coded case by case as the jump is (our choice).
- FOR and REPEAT are the p.86-87 templates, as SUBR words 141-145 and
  174-176 have them; computed increments and final values are kept in
  ←INCk and ←FINk after END, not in the code as p.86 has them (our
  choice).
- A relation is decided by the tests of L-R (`_REL_TESTS`, our choice
  from before the notes were to hand; SUBR's listing tests with
  ``IF(...)SKP`` of the other side, words 105, 153 and 162).
- AP2 lines (p.35) are translated by `asm.ap2_line`; a LET operation
  code they use becomes an EQU after ORG.  NUMBERS and BCD words go
  where written (p.35-36).

Vectors and matrices (1964 p.81-83; SUBR, p.63-65):

- Subscripts go into B1 ... B5 by p.81's procedure.  An index that is
  a name or number is loaded with ``21740 J,U->B1`` in a formula and with
  CLA for a store (SUBR words 55, 76); an element is then addressed
  through the codeword, ``*PF+k`` or ``*REF`` (words 56, 100).  A
  stored element's value waits on the B6-list while the indices are
  loaded (words 75-100), except a value of one operand, loaded after
  them, and 0, stored as Z (word 114).
- A non-scalar is passed by its ``*`` codeword address: its parameter
  word or its reference word.  The scalar product of two vectors is
  ``CLA V1,U->B1``, ``CLA V2,U->B2``, ``TSR *223`` (words 24-30).
- A non-scalar equation copies a named operand to U* with *220, scales
  it with *226 if a scalar multiplies it (planner's call 10; words
  31-36), and ends with the store template of p.83 (words 37-44).
  Other non-scalar arithmetic is milestone 2.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import NoReturn

from ..asm import AssemblyError, ap2_line, ap2_name, name_word
from ..word import WORD_MASK, float_word, int_to_word, mant_to_int
from .analyse import ProgramInfo, Storage, Symbol, rearrange_in
from .dialect import NOT_YET_1967, Dialect, GenieError
from .library import FAST_PARAMETERS_1964, LIBRARY_1964, Shape, Type
from .nodes import (
    Abs,
    Address,
    And,
    Ap2,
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

__all__ = ["Generated", "generate", "generate_program", "name_order_fields"]

_TEMPS = ("T4", "T5", "T6")  # p.87
_SAVE = 0o136  # SAVE, p.77
_UNSAVE = 0o137  # UNSAVE, p.77
_INT_POWER, _FLOAT_POWER = 0o215, 0o216  # p.55
_IO = 0o212  # the I/O program, p.54
_STEX = 0o135  # STEX, once activated (p.82-83; SP64 p.40)
_COPY, _MULTIPLY, _SCALE = 0o220, 0o223, 0o226  # p.55
_ACCUMULATOR = 0o240  # U*, the non-scalar accumulator (p.82)
_IO_OPS = {"DATA": 1, "PRINT": 2, "PUNCH": 3, "READ": 4}  # (B1), p.54
_DATA_MATRICES = 5  # (B1): DATA of matrices, our choice (see `io`)
_FLOATED_ARGS = frozenset(
    {"SIN", "COS", "SQR", "EXP", "LOG", "ATAN", "TAN", "COT", "FIX"}
)
_REGISTER_TEXT = re.compile(r"-?(\|T[4-7]\||T[4-7])")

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
# `_Generator.test`).  POS is PSN or ZER (>= 0), NEG is NSN or ZER (<= 0),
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


def name_order_fields(name: str) -> tuple[int, int, int, int]:
    """Return the (SETU, OPN, AUX, IM) fields that hold NAME's word.

    They put bits 1-30 of `name_word` (the name in printer hexads) in an
    order, for the I/O parameter words of 1964 p.65 (planner's call 8).
    """
    bits = name_word(name) >> 24
    return bits >> 24 & 0o77, bits >> 9 & 0o77777, bits >> 3 & 0o77, bits & 7


@dataclass
class _Loop:
    """An open FOR: what its REPEAT needs (1964 p.86-87)."""

    k: str  # the loop's digit, for ←FORk and ←RPTk
    param: Symbol
    head: str  # ←FORk, or the FOR's own label
    m: int  # the test is at head+m
    incr: str  # the increment's operand
    step: int | None  # the explicit integer increment, if it is one
    exits: list[_Order]  # the test's transfers out of the loop


def _neg(text: str) -> str:
    return text[1:] if text.startswith("-") else "-" + text


def _abs(text: str) -> str:
    text = text.removeprefix("-")
    return text if text.startswith("|") else f"|{text}|"


def _const_label(n: int) -> str:
    """←NUMB, ←NUM2 ... ←NUM9, ←N10 ... (planner's call 4)."""
    if n == 1:
        return "←NUMB"
    return f"←NUM{n}" if n < 10 else f"←N{n}"


def _pf(k: int) -> str:
    """Return the address of parameter k's word on the B6-list (p.79)."""
    return "PF" if k == 1 else f"PF+d{k - 1}"


class _Mark:
    """A place in the code, the target of a CC-relative transfer.

    ``pos`` is the index of the order there, set by `_Generator.place`.
    """

    def __init__(self) -> None:
        self.pos: int | None = None


@dataclass
class _Order:
    op: str
    addr: str = ""
    setu: str = ""
    aux: str = ""
    label: str = ""
    comment: str = ""
    aux_ok: bool = True  # False for TSR: its AUX acts before the call
    fold: str = ""  # a T-register load that may become the next SETU
    target: _Mark | None = None  # addr becomes CC+n when resolved
    size: int = 1  # words: more for BCD text
    raw: str = ""  # an AP1 line translated from AP2, without its label

    def text(self) -> str:
        if self.raw:
            return f"{self.label}{self.raw}"
        operand = self.addr + (f",{self.aux}" if self.aux else "")
        body = " ".join(p for p in (self.setu, self.op, operand) if p)
        line = f"{self.label} {body}" if self.label else f" {body}"
        return f"{line}  ; {self.comment}" if self.comment else line


class _Generator:
    """The code of one program, statement by statement."""

    def __init__(
        self, info: ProgramInfo, fast_callees: frozenset[str] = frozenset()
    ) -> None:
        self.info = info
        self.fast_callees = fast_callees
        self.orders: list[_Order] = []
        self.storage: dict[str, str] = {}  # label -> data line, first use
        self.constants: dict[int, str] = {}  # word -> label
        self.numbered = 0
        self.refs: dict[str, bool] = {}  # label -> * bit
        self.p_count = 0
        self.pending = ""
        self.comment = ""
        self.line = 0
        self.preloaded: dict[str, str] = {}  # symbol name -> register
        self.free: list[str] = []
        self.params = info.params
        k = len(self.params)
        first = self.params[0] if k == 1 else None
        self.fast = first is not None and first.name in FAST_PARAMETERS_1964
        self.t7st = (
            first is not None and not self.fast and first.shape is Shape.SCALAR
        )
        self.uses_pf = k > 1 or (
            first is not None and not self.fast and not self.t7st
        )
        # A fast parameter's register holds it all through the program, so
        # it is never a temporary or a preload (p.77, p.87).
        self.reserved = (
            {first.name} if first is not None and self.fast else set()
        )
        self.barrier = -1  # orders before a placed mark are not changed
        self.loops: list[_Loop] = []
        self.loop_count = 0
        self.equ: dict[str, int] = {}  # LET opcodes used by AP2 lines

    # -------------------------------------------------------- errors

    def not_yet(self, what: str) -> NoReturn:
        raise GenieError(self.line, f"not implemented yet: {what}")

    # -------------------------------------------------------- emitting

    def emit(
        self, op: str, addr: str = "", aux: str = "", setu: str = ""
    ) -> _Order:
        order = _Order(op, addr, setu, aux, self.pending, self.comment)
        self.pending = self.comment = ""
        self.orders.append(order)
        return order

    def op(self, op: str, addr: str, aux: str = "") -> _Order:
        """Emit an operation on U, folding a T-register load into SETU."""
        last = self.orders[-1] if self.orders else None
        if (
            last is not None
            and last.fold
            and not last.aux
            and len(self.orders) != self.barrier
        ):
            self.orders.pop()
            order = _Order(op, addr, last.fold, aux, last.label, last.comment)
            self.orders.append(order)
            return order
        return self.emit(op, addr, aux)

    def load(self, text: str, *, top: bool) -> None:
        """Load an operand into U: CLA alone, 21740 in a formula."""
        order = self.emit("CLA" if top else "CLA+40", text)
        if not top and _REGISTER_TEXT.fullmatch(text):
            order.fold = text

    def to_register(self, reg: str) -> None:
        """Copy U to a register by the last order's AUX, if it is free."""
        last = self.orders[-1]
        if not last.aux and last.aux_ok and len(self.orders) != self.barrier:
            last.aux = f"U->{reg}"
        elif reg.startswith("T"):
            self.emit("STO", reg)
        else:
            self.emit("CLA", "U", f"U->{reg}")

    def label_next(self, label: str) -> None:
        if self.pending:
            self.emit("NOP")
        self.pending = label

    def place(self, mark: _Mark) -> None:
        """Put MARK at the next order; nothing before it changes after."""
        mark.pos = self.barrier = len(self.orders)

    def transfer(self, op: str, mark: _Mark) -> _Order:
        """Emit a transfer to MARK, CC-relative (SP64 p.99 words 7-12)."""
        order = self.emit(op)
        order.target = mark
        return order

    def resolve(self) -> None:
        """Write the CC+n address of every transfer to a mark."""
        at = [0]
        for o in self.orders:
            at.append(at[-1] + o.size)
        for k, o in enumerate(self.orders):
            if o.target is not None:
                if o.target.pos is None:  # pragma: no cover
                    msg = "a mark was never placed"
                    raise AssertionError(msg)
                n = at[o.target.pos] - at[k] - 1
                o.addr = f"CC+{n:o}" if n >= 0 else f"CC-{-n:o}"

    # -------------------------------------------------------- storage

    def keep(self, label: str, data: str) -> str:
        self.storage.setdefault(label, data)
        return label

    def constant(self, word: int, data: str) -> str:
        """Return the label of a constant word (planner's call 4)."""
        word &= WORD_MASK
        if word not in self.constants:
            if word == float_word(1.0):
                label = "←ONEF"
            elif word == float_word(2.0**47):
                label = "←TW47"
            else:
                self.numbered += 1
                label = _const_label(self.numbered)
            self.constants[word] = label
        return self.keep(self.constants[word], data)

    def tw47(self) -> str:
        return self.constant(float_word(2.0**47), "DEC 140737488355328.0")

    def ref(self, sym: Symbol) -> str:
        """Return the label of an external's reference word (p.78-79)."""
        star = sym.function or sym.shape is not Shape.SCALAR
        self.refs.setdefault(sym.name, star)
        return sym.name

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
            case Storage.PARAMETER if not self.t7st:
                return "*" + _pf(sym.param_index)
            case Storage.EXTERNAL:
                return "*" + self.ref(sym)
            case Storage.LABEL:
                return "@" + sym.name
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
                return "@" + ap2_name(label)
            case Neg(e=x):
                inner = self.operand(x, want)
                return None if inner is None else _neg(inner)
            case Abs(e=x):
                inner = self.operand(x, want)
                return None if inner is None else _abs(inner)
            case Not() | BinOp() | Power() | Sub() | Call():
                return None

    def scalar(self, sym: Symbol) -> None:
        if sym.shape is not Shape.SCALAR:
            self.not_yet("vector and matrix operations")

    def type_of(self, e: Expr) -> Type:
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

    def result_type(self, name: str) -> Type:
        """Return the type of a call's result (a non-scalar's is FLOAT)."""
        lib = LIBRARY_1964.get(ap2_name(name))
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
            self.op(op, _neg("B6-1") if negate else "B6-1", "B6-1")
            return
        self.op(op, _neg(temp) if negate else temp)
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
            case Num() | Address() | Not():  # pragma: no cover
                self.not_yet(type(e).__name__)

    def floated(self, e: Expr) -> None:
        """Float an integer: ``+53100 -A``, ``FMP ←TW47`` (p.84)."""
        if (text := self.operand(e, Type.FLOAT)) is not None:
            self.load(text, top=False)  # a constant, floated now
            return
        if (text := self.operand(e, Type.INTEGER)) is None:
            self.gen(e, Type.INTEGER)
            text = "U"
        self.emit("53100", _neg(text))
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
        routine = _INT_POWER if want is Type.INTEGER else _FLOAT_POWER
        self.tsr(f"@*{routine:o}")

    def multiplied(self, base: Expr, k: int) -> None:
        """Multiply out a float to a constant power 1-7 (p.84)."""
        text = self.operand(base, Type.FLOAT)
        reg = text if text and _REGISTER_TEXT.fullmatch(text) else ""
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
        base = self.symbol(sub.base)
        text = self.element_base(base)
        n = len(sub.indices)
        for k in range(1, n + 1):
            if f"B{k}" in self.reserved:
                self.not_yet(f"a subscript in B{k}, the fast parameter")
        simple = [
            self.operand(ix, Type.INTEGER)
            if isinstance(ix, Name | Num)
            else None
            for ix in sub.indices
        ]
        computed = [k for k, s in enumerate(simple) if s is None]
        last = computed[-1] if computed else None
        for k in computed:
            self.gen(rearrange_in(self.info, sub.indices[k]), Type.INTEGER)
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
        return text

    def element_base(self, sym: Symbol) -> str:
        """Return the indirect address of a non-scalar's codeword (p.81)."""
        if sym.shape is Shape.SCALAR:
            return self.not_yet(f"subscripts of the scalar {sym.name}")
        if sym.storage is Storage.PARAMETER and not (self.fast or self.t7st):
            return "*" + _pf(sym.param_index)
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
        self.tsr(f"@*{_MULTIPLY:o}")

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
            if sym is None or _mentions(scalar, self.nonscalar):
                self.not_yet("vector and matrix arithmetic (milestone 2)")
            self.copy_to_accumulator(sym)
            self.scale(scalar)
        else:
            self.not_yet("vector and matrix arithmetic (milestone 2)")
        self.store_accumulator(target)

    def copy_to_accumulator(self, sym: Symbol) -> None:
        """Copy a named non-scalar to U* (p.83: CLA A,U->B2; Z TSR *220)."""
        self.to_b(sym, "B2")
        self.tsr(f"@*{_COPY:o}", "U->B1", setu="Z")

    def scale(self, scalar: Expr) -> None:
        """U* times a floating scalar: *226 with the scalar in U and B1
        null (SUBR words 34-35).  A computed scalar may have used B1, so
        B1 is cleared after it.
        """
        text = self.operand(scalar, Type.FLOAT)
        if text is not None:
            self.emit("LDR", text)
            self.tsr(f"@*{_SCALE:o}", setu="R")
            return
        self.gen(rearrange_in(self.info, scalar), Type.FLOAT, top=True)
        self.emit("SB1", "@Z")
        self.tsr(f"@*{_SCALE:o}")

    def store_accumulator(self, target: Symbol) -> None:
        """Store U* in a named non-scalar: the template of p.83 (SUBR
        words 37-44).  STEX frees the target's old storage, U*'s codeword
        moves to the target, and the block's back-reference is updated.
        """
        self.to_b(target, "B1")
        self.tsr(f"@*{_STEX:o}", "U->B2", setu="Z")
        self.emit("LDR->", f"{_ACCUMULATOR:o}", "R->B2", setu="Z")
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
            case Power(base=Name(name=n), exponent=k) if self.logical(e):
                self.light(self.symbol(n).register, k)
            case Not(e=x):
                self.boolean(x)
                self.emit("ORU", "@77776", setu="-U")
            case BinOp():
                self.boolean_op(e)
            case Call():
                self.call(e)
            case _:
                text = self.operand(e, Type.BOOLEAN)
                if text is None:  # a function executed implicitly (p.78)
                    self.compute(e, Type.BOOLEAN)
                else:
                    self.emit("CLA", text)

    def light(self, reg: str, k: Expr) -> None:
        """``SL^k`` or ``IL^k`` (p.85; SP64 p.99 words 4-6).

        The listing's shift is 45015, LRS (p.85 says LUR, 45010); the
        listing's order is used, for both a constant and a variable k.
        """
        if isinstance(k, Num) and k.kind == "int":
            self.emit("CLA", reg)
            self.emit("LRS", f"@d{15 - int(k.value)}")
        else:
            self.gen(k, Type.INTEGER, top=True)
            self.emit("BUS", "@d15", "U->R")
            self.emit("CLA", reg)
            self.emit("LRS", "*R")
        self.emit("ORU", "@77776")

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

    def boolean_apply(self, op: str, text: str, aux: str = "") -> None:
        match op:
            case "+":
                self.emit("ORU", text, aux)
            case "*":
                self.emit("AND", text, aux)
            case "-":
                self.emit("SYD", text, aux)
                self.emit("ORU", "@77776")
            case _:
                self.emit("SYS", text, aux)
                self.emit("AND", "@77777")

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

    def branch_false(self, p: Pred, false: _Mark) -> None:
        """Fall through when P holds, else go to FALSE (SP64 p.99 words
        7-10: ``IF(...)TRA CC+1``, ``TRA`` on).
        """
        match p:
            case And(l=lhs, r=rhs):
                self.branch_false(lhs, false)
                self.branch_false(rhs, false)
            case Or(l=lhs, r=rhs):
                true = _Mark()
                self.branch_true(lhs, true)
                self.branch_false(rhs, false)
                self.place(true)
            case _:
                self.emit(f"IF({self.test(p)})TRA", "CC+1")
                self.transfer("TRA", false)

    def branch_true(self, p: Pred, true: _Mark) -> None:
        """Go to TRUE when P holds, else fall through."""
        match p:
            case And(l=lhs, r=rhs):
                false = _Mark()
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
        lib = LIBRARY_1964.get(key)
        if lib is not None:
            if key in ("INV", "TRAN"):
                self.not_yet(f"{c.name} (milestone 2)")
            if isinstance(lib.result, Shape) and not lib.explicit_only:
                self.not_yet("vector and matrix results")
            target = f"@*{lib.codeword:o}"
        else:
            if key in self.fast_callees:
                # How a 1964 caller loads a fast parameter is not in our
                # sources (p.77 gives only the callee's side).  Only a
                # callee in the same compile is known to be fast: a call
                # across files passes T7, and is not caught.
                self.not_yet(f"a call of {c.name}, whose parameter is fast")
            sym = self.symbol(c.name)
            if sym.shape is not Shape.SCALAR:
                self.not_yet("vector and matrix results")
            target = (
                f"@*{sym.fixed:o}"
                if sym.fixed is not None
                else "@*" + self.ref(sym)
            )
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
        if key in _FLOATED_ARGS and key in LIBRARY_1964:
            want = Type.FLOAT
        if isinstance(arg, Name | Num | Neg | Abs) and (
            text := self.operand(arg, want)
        ):
            self.emit("CLA", text, "U->T7")
            self.tsr(target)
            return
        self.gen(arg, want, top=True)
        self.tsr(target, "U->T7")

    def representation(self, sym: Symbol) -> str:
        """Return the word a non-scalar is passed by: its codeword address."""
        if sym.storage is Storage.PARAMETER and not self.t7st:
            return _pf(sym.param_index)
        if sym.storage is Storage.EXTERNAL and sym.fixed is None:
            return self.ref(sym)
        return self.not_yet("this non-scalar as an argument")

    def storage_label(self, sym: Symbol) -> str:
        """Return the label of a scalar stored in the program, or ""."""
        match sym.storage:
            case Storage.INTERNAL:
                return self.keep(sym.name, "OCT 0")
            case Storage.CONSTANT:
                return self.keep(sym.name, f"OCT {sym.constant or 0:o}")
            case Storage.LABEL:
                return sym.name
            case Storage.PARAMETER if self.t7st:
                return self.keep("←T7ST", "OCT 0")
        return ""

    def push(self, arg: Expr) -> None:
        """Push an argument's address on the B6-list (p.80-81)."""
        sym = self.symbol(arg.name) if isinstance(arg, Name) else None
        if sym is not None and not sym.function:
            if sym.storage is Storage.PARAMETER and not (
                self.fast or self.t7st
            ):
                self.emit("CLA+2", _pf(sym.param_index), "B6+1")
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
        name = self.keep(f"←P{self.p_count}", "OCT 0")
        self.gen(arg, self.type_of(arg), top=True)
        self.emit("STO", name, "I->B1")
        self.emit("BNA+2", "@Z", "B6+1", setu="B1")

    # -------------------------------------------------------- commands

    def statement(self, st: Stmt) -> None:  # noqa: C901 (one case per command)
        self.line = st.line
        if st.label:
            self.label_next(ap2_name(st.label))
        self.comment = f"line {st.line}"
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

    def command(
        self, eqs: tuple[Equation, ...], call: Call | None = None
    ) -> None:
        """Code an arithmetic command or EXECUTE, setting up T4-T6."""
        named = self.named_registers(eqs, call)
        if call is not None:
            self.free = [t for t in _TEMPS if t not in named]
            self.call(call)
        for eq in eqs:
            self.free = [t for t in _TEMPS if t not in named]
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
                if sym is not None and sym.register in _TEMPS:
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
            for n in _calls(eq.value):
                if ap2_name(n) in ("INV", "TRAN"):
                    self.not_yet(f"{n} (milestone 2)")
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
        self.free = [t for t in _TEMPS if t not in named]

    def cases(self, cases: list[tuple[Expr, Pred | None]]) -> None:
        """Code a conditional EXECUTE (p.30).

        Each case is its predicate (falling through when it holds, as in
        SP64 p.99 words 7-10), its EXECUTE, and a transfer to the end.
        This is our choice, following the jump's case structure.
        """
        end = _Mark()
        for k, (value, pred) in enumerate(cases):
            last = k == len(cases) - 1
            following = _Mark()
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
        store, end = _Mark(), _Mark()
        for k, (value, pred) in enumerate(cases):
            last = k == len(cases) - 1
            following = end if last else _Mark()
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
            self.emit("CLA", "@" + ap2_name(cases[0][0]), "U->CC")
            return
        store, after = _Mark(), _Mark()
        self.temporaries_for([p for _, p in cases if p is not None])
        for k, (label, pred) in enumerate(cases):
            last = k == len(cases) - 1
            following = after if last else _Mark()
            if pred is not None:
                self.branch_false(pred, following)
            self.emit("CLA", "@" + ap2_name(label))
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
            head = ap2_name(st.label)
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
        self.emit("STO", self.keep(label, "OCT 0"))
        return label

    def repeat(self, st: Repeat) -> None:
        """REPEAT: ``CLA incr; FAD-> P; TRA ←FORk+m`` (p.86-87; SUBR words
        174-176, FAD-> for an integer P as well).

        A fast T register adds in place (``T FAD incr,U->T``), and a B
        register counted by +-1 steps in the TRA's AUX (``TRA
        ←FORk+m,Bi+1``), as p.87 D gives them.
        """
        loop = self.loops.pop()
        tail = ap2_name(st.label) if st.label else f"←RPT{loop.k}"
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

    # -------------------------------------------------------- I/O

    def io(self, st: Io) -> None:
        """Code DATA, PRINT, PUNCH or READ (1964 p.31-33; p.65 words 200-206).

        ``SB1 @op`` and ``TRA @*212``, then a parameter word for each
        name, then a null word; the I/O program returns after the null.
        A parameter word has no room for a shape (planner's call 8), so
        DATA of a matrix, which reads m, n and the rows (p.31-32), is a
        call of its own with ``SB1 @5`` (our choice); the other names of
        the list keep their order around it.
        """
        runs: list[tuple[int, list[str]]] = []
        for name in st.names:
            op = _IO_OPS[st.verb]
            if st.verb == "DATA" and self.symbol(name).shape is Shape.MATRIX:
                op = _DATA_MATRICES
            if runs and runs[-1][0] == op:
                runs[-1][1].append(name)
            else:
                runs.append((op, [name]))
        for op, names in runs:
            words = [self.io_word(st.verb, name) for name in names]
            self.emit("SB1", f"@{op}")
            self.emit("TRA", f"@*{_IO:o}")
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
            case Storage.PARAMETER if self.t7st:
                address = self.keep("←T7ST", "OCT 0")
            case Storage.PARAMETER:
                address = ("*" if scalar else "") + _pf(sym.param_index)
            case Storage.EXTERNAL if sym.fixed is None:
                address = self.ref(sym)
            case Storage.INTERNAL | Storage.CONSTANT if scalar:
                address = self.storage_label(sym)
            case _:
                return self.not_yet(f"{verb} of {name}")
        setu, opn, aux, im = name_order_fields(sym.name)
        if im & 2:
            address = f"|{address}|"
        if im & 1:
            address = "-" + address
        if im & 4:
            address = "@" + address
        return f"{setu:02o}", f"{opn:05o}", address, f"{aux:02o}"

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

    def prologue(self) -> None:
        """Emit the ←BGIN sequence (p.77; REMND words 1-3)."""
        k = len(self.params)
        self.pending = "←BGIN"
        if self.fast:
            self.emit("RPA,WTG", "END", setu="PF")
            return
        if self.uses_pf and k == 1:
            self.emit("STO", "B6", "B6+1", setu="T7")
        self.emit("TRA", f"@*{_SAVE:o}", "U->R", setu="-Z")
        if self.t7st:
            self.emit("STO", self.keep("←T7ST", "OCT 0"), setu="T7")
        if self.uses_pf:
            self.emit("SPF", f"@B6-d{k + 10}")  # planner's call 2
            self.emit("RPA,WTG", "END+1", setu="PF")

    def epilogue(self) -> None:
        """Emit the END sequence (p.77; REMND words 13-15)."""
        if self.pending:
            self.emit("NOP")
        self.pending = "END"
        if self.fast:
            self.emit("TRA", "Z")  # its address is set by ←BGIN's WTG
            return
        self.emit("TRA", f"@*{_UNSAVE:o}")
        if self.uses_pf:
            self.emit("SB6", "@Z")
        self.emit("TRA", "@PF", setu="T7")

    def program(self) -> Generated:
        self.prologue()
        for st in self.info.body:
            self.statement(st)
        self.line = 0
        self.epilogue()
        self.resolve()
        lines = [f"{self.info.name} ORG"]
        lines += [f"{name} EQU {code:05o}" for name, code in self.equ.items()]
        lines += [o.text() for o in self.orders]
        lines += [f"{label} {data}" for label, data in self.storage.items()]
        for label, star in self.refs.items():
            lines.append(f"{label} BCD {label:<5}{'A000' if star else '0000'}")
        lines.append(" END")
        return Generated("\n".join(lines) + "\n", tuple(self.refs))


def _explicit_integer(e: Expr) -> int | None:
    """Return the value of an explicit integer, signed or not, else None."""
    match e:
        case Num(value=v, kind="int"):
            return int(v)
        case Neg(e=Num(value=v, kind="int")):
            return -int(v)
        case _:
            return None


def _mentions(e: Expr, nonscalar: Callable[[Expr], Symbol | None]) -> bool:
    """Say whether E names a vector or matrix outside subscripts."""
    match e:
        case Name():
            return nonscalar(e) is not None
        case Neg(e=x) | Abs(e=x) | Not(e=x):
            return _mentions(x, nonscalar)
        case BinOp(left=lhs, right=rhs) | Power(base=lhs, exponent=rhs):
            return _mentions(lhs, nonscalar) or _mentions(rhs, nonscalar)
        case Call(args=args):
            return any(_mentions(a, nonscalar) for a in args)
        case _:
            return False


def _calls(e: Expr) -> list[str]:
    """Return the names of the functions E calls."""
    match e:
        case Call(name=n, args=args):
            return [n] + [c for a in args for c in _calls(a)]
        case Neg(e=x) | Abs(e=x) | Not(e=x):
            return _calls(x)
        case BinOp(left=lhs, right=rhs):
            return _calls(lhs) + _calls(rhs)
        case Power(base=b, exponent=x):
            return _calls(b) + _calls(x)
        case Sub(indices=ix):
            return [c for i in ix for c in _calls(i)]
        case Num() | Name() | Address():
            return []


def _names(e: Pred) -> list[str]:
    """Return the names E mentions, left to right, with repeats."""
    match e:
        case Name(name=n):
            return [n]
        case Sub(indices=ix):
            return [n for i in ix for n in _names(i)]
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


def generate_program(
    info: ProgramInfo,
    dialect: Dialect,
    *,
    fast_callees: frozenset[str] = frozenset(),
) -> Generated:
    """Return one analysed program's AP1 text and reference labels.

    FAST_CALLEES are the programs of the set whose single parameter is a
    fast register (AP1 spelling); a call of one is not generated yet.

    Raises
    ------
    GenieError
        For a construct this milestone does not generate yet, ``"not
        implemented yet: <what>"`` (INV and TRAN add ``" (milestone
        2)"``); for 1967 GENIE.
    """
    if dialect is Dialect.GENIE_1967:
        raise GenieError(0, NOT_YET_1967)
    return _Generator(info, fast_callees).program()


def generate(info: ProgramInfo, dialect: Dialect) -> str:
    """Return the AP1 text of one analysed program, ``NAME ORG`` ... ``END``.

    See `generate_program`.
    """
    return generate_program(info, dialect).ap1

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
- A relation is decided by the tests of L-R (`codegen._REL_TESTS`, our choice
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

from typing import override

from ..asm import ap2_name, name_word
from ..spirel import GENIE_ACCUMULATOR
from .analyse import ProgramInfo, Storage, Symbol
from .codegen import Generator, calls_in
from .dialect import Dialect, GenieError
from .emit import pf
from .library import FAST_PARAMETERS_1964, LIBRARY_1964, Shape, Type
from .nodes import Call, Expr, Io, Name, Num, Power

__all__ = ["Generator1964", "generate", "name_order_fields"]

_SAVE = 0o136  # SAVE, p.77
_UNSAVE = 0o137  # UNSAVE, p.77
_INT_POWER, _FLOAT_POWER = 0o215, 0o216  # p.55
_IO = 0o212  # the I/O program, p.54
_STEX = 0o135  # STEX, once activated (p.82-83; SP64 p.40)
_COPY, _MULTIPLY, _SCALE = 0o220, 0o223, 0o226  # p.55
_ROUTINES = {
    "int^int": _INT_POWER,
    "float^float": _FLOAT_POWER,
    "copy": _COPY,
    "scalar product": _MULTIPLY,
    "scale": _SCALE,
    "io": _IO,
    "stex": _STEX,
    "save": _SAVE,
    "unsave": _UNSAVE,
}
_IO_OPS = {"DATA": 1, "PRINT": 2, "PUNCH": 3, "READ": 4}  # (B1), p.54
_DATA_MATRICES = 5  # (B1): DATA of matrices, our choice (see `io`)
_FLOATED_ARGS = frozenset(
    {"SIN", "COS", "SQR", "EXP", "LOG", "ATAN", "TAN", "COT", "FIX"}
)


def name_order_fields(name: str) -> tuple[int, int, int, int]:
    """Return the (SETU, OPN, AUX, IM) fields that hold NAME's word.

    They put bits 1-30 of `name_word` (the name in printer hexads) in an
    order, for the I/O parameter words of 1964 p.65 (planner's call 8).
    """
    bits = name_word(name) >> 24
    return bits >> 24 & 0o77, bits >> 9 & 0o77777, bits >> 3 & 0o77, bits & 7


class Generator1964(Generator):
    """The code of one 1964 GENIE program (1964 p.76-89)."""

    library = LIBRARY_1964
    fast_parameters = FAST_PARAMETERS_1964
    floated_args = _FLOATED_ARGS
    accumulator = GENIE_ACCUMULATOR  # U* (p.82)

    @override
    def frame(self) -> None:
        """Choose p.77's frame: fast, ←T7ST, or parameters through PF."""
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

    @override
    def parameter_operand(self, sym: Symbol) -> str:
        """Parameter k through its word on the B6-list, ``*PF+d(k-1)``."""
        return "*" + pf(sym.param_index)

    @override
    def single_parameter_label(self, sym: Symbol) -> str:
        """Store a single scalar parameter at ←T7ST (REMND word 2)."""
        return "←T7ST"

    @override
    def routine(self, key: str) -> str:
        """Call the fixed codewords of p.55 and SPIREL, by key or name."""
        lib = self.library.get(key)
        number = lib.codeword if lib is not None else _ROUTINES[key]
        return f"@*{number:o}"

    @override
    def call_target(self, c: Call) -> str:
        """Call a library function by its fixed codeword, and a program
        by its reference word (``@*REF``, p.80) or its LET codeword.

        INV, TRAN and other vector and matrix results are milestone 2.
        """
        key = ap2_name(c.name)
        lib = self.library.get(key)
        if lib is not None:
            if key in ("INV", "TRAN"):
                self.not_yet(f"{c.name} (milestone 2)")
            if isinstance(lib.result, Shape) and not lib.explicit_only:
                self.not_yet("vector and matrix results")
            return self.routine(key)
        if key in self.fast_callees:
            # How a 1964 caller loads a fast parameter is not in our
            # sources (p.77 gives only the callee's side).  Only a
            # callee in the same compile is known to be fast: a call
            # across files passes T7, and is not caught.
            self.not_yet(f"a call of {c.name}, whose parameter is fast")
        sym = self.symbol(c.name)
        if sym.shape is not Shape.SCALAR:
            self.not_yet("vector and matrix results")
        if sym.fixed is not None:
            return f"@*{sym.fixed:o}"
        return "@*" + self.ref(sym)

    @override
    def nonscalar_assign(self, target: Symbol, value: Expr) -> None:
        """INV and TRAN are milestone 2; see `Generator.nonscalar_assign`."""
        for n in calls_in(value):
            if ap2_name(n) in ("INV", "TRAN"):
                self.not_yet(f"{n} (milestone 2)")
        super().nonscalar_assign(target, value)

    @override
    def light(self, power: Power, line: int) -> None:
        """``SL^k`` or ``IL^k`` (p.85; SP64 p.99 words 4-6).

        The listing's shift is 45015, LRS (p.85 says LUR, 45010); the
        listing's order is used, for both a constant and a variable k.
        """
        match power:
            case Power(base=Name(name=n), exponent=k):
                reg = self.symbol(n).register
            case _:  # pragma: no cover - `logical` checked the base
                raise AssertionError(power)
        if isinstance(k, Num) and k.kind == "int":
            self.emit("CLA", reg)
            self.emit("LRS", f"@d{15 - int(k.value)}")
        else:
            self.gen(k, Type.INTEGER, top=True)
            self.emit("BUS", "@d15", "U->R")
            self.emit("CLA", reg)
            self.emit("LRS", "*R")
        self.emit("ORU", "@77776")

    @override
    def boolean_apply(self, op: str, right: str, aux: str = "") -> None:
        """``+ * - /`` of Booleans: ORU, AND, SYD, SYS (p.84-85)."""
        match op:
            case "+":
                self.emit("ORU", right, aux)
            case "*":
                self.emit("AND", right, aux)
            case "-":
                self.emit("SYD", right, aux)
                self.emit("ORU", "@77776")
            case _:
                self.emit("SYS", right, aux)
                self.emit("AND", "@77777")

    # -------------------------------------------------------- I/O

    @override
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
            self.emit("TRA", self.routine("io"))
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
        setu, opn, aux, im = name_order_fields(sym.name)
        if im & 2:
            address = f"|{address}|"
        if im & 1:
            address = "-" + address
        if im & 4:
            address = "@" + address
        return f"{setu:02o}", f"{opn:05o}", address, f"{aux:02o}"

    # -------------------------------------------------------- the frame

    @override
    def prologue(self) -> None:
        """Emit the ←BGIN sequence (p.77; REMND words 1-3)."""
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
            self.emit("STO", self.keep(label, "OCT 0"), setu="T7")
        if self.uses_pf:
            self.emit("SPF", f"@B6-d{k + 10}")  # planner's call 2
            self.emit("RPA,WTG", "END+1", setu="PF")

    @override
    def epilogue(self) -> None:
        """Emit the END sequence (p.77; REMND words 13-15)."""
        if self.pending:
            self.emit("NOP")
        self.pending = "END"
        if self.fast:
            self.emit("TRA", "Z")  # its address is set by ←BGIN's WTG
            return
        self.emit("TRA", self.routine("unsave"))
        if self.uses_pf:
            self.emit("SB6", "@Z")
        self.emit("TRA", "@PF", setu="T7")

    @override
    def layout(self) -> tuple[list[str], list[str]]:
        """Nothing before word 1; after the code, constants and internal
        scalars in order of first use, then the reference words, one
        block, in the p.50 form (planner's call 3).
        """
        after = [f"{label} {data}" for label, data in self.storage.items()]
        for label, star in self.refs.items():
            after.append(f"{label} BCD {label:<5}{'A000' if star else '0000'}")
        return [], after


def generate(info: ProgramInfo, dialect: Dialect) -> str:
    """Return the AP1 text of one analysed program, ``NAME ORG`` ... ``END``.

    Raises
    ------
    GenieError
        For a construct this milestone does not generate yet, ``"not
        implemented yet: <what>"`` (INV and TRAN add ``" (milestone
        2)"``); for 1967 GENIE, which `compiler.generate_program`
        generates.
    """
    if dialect is not Dialect.GENIE_1964:
        msg = "codegen64 generates 1964 GENIE; use compiler.generate_program"
        raise GenieError(0, msg)
    return Generator1964(info).program().ap1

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

Frame (p.83-84; p.59 and ML p.105 give the octal): as 1964's, except that
a single scalar parameter is stored under its own name (``T7 STO P``),
not at ←T7ST.  Recursive programs (RSEQ) are not generated yet.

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

Not generated yet (``not implemented yet``): input and output (Task 7),
``SL^k`` (Task 6: the LUR of p.99), RSEQ, relations as values, arguments
that are functions, and vector and matrix arithmetic other than a copy
(MCOPY) and a call's result (Tasks 8-9).
"""

from __future__ import annotations

import re
from typing import override

from ..asm import ap2_name, is_operation
from ..word import float_word
from .analyse import ProgramInfo, Storage, Symbol, rearrange_in
from .codegen import Generator, mentions
from .emit import Order, negated, pf
from .library import Shape, Type
from .nodes import (
    Abs,
    BinOp,
    Call,
    Expr,
    Io,
    Name,
    Neg,
    Not,
    Num,
    Power,
    Pred,
    Rel,
)
from .rules import RULES_1967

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
        super().__init__(info, fast_callees)

    # -------------------------------------------------------- the frame

    @override
    def frame(self) -> None:
        """Choose p.83's frame: fast, a scalar stored under its name, or
        parameters through PF.  RSEQ (p.84-86) is not generated yet.
        """
        if self.info.kind == "RSEQ":
            self.not_yet("RSEQ")
        self.standard_frame()

    @override
    def prologue(self) -> None:
        """Emit the ←BGIN sequence (1967 p.83; PFIT words 1-3, p.59).

        As 1964's, but a single scalar is stored under its own name
        (``T7 STO P``); a fast one gets ``PF RWT END`` alone (p.70 word
        1).  An ORG program has none (p.49).
        """
        if self.info.kind != "ORG":
            self.standard_prologue()

    @override
    def epilogue(self) -> None:
        """Emit the END sequence (1967 p.83; PFIT words 306-310, p.59).

        An ORG program ends with ``TRA Z`` (p.49), as a fast one does.
        """
        self.standard_epilogue(bare=self.info.kind == "ORG")

    @override
    def parameter_operand(self, sym: Symbol) -> str:
        """Parameter k through its word, ``*PF+k-1`` (1967 p.88)."""
        return "*" + pf(sym.param_index)

    @override
    def single_parameter_label(self, sym: Symbol) -> str:
        """Store a single scalar parameter under its name (p.83)."""
        return sym.name

    @override
    def layout(self) -> tuple[list[str], list[str]]:
        """``REF`` lines before word 1; storage after END (calls 43, 44)."""
        before = [
            f"{label} REF {'*' if star else ''}{label}"
            for label, star in reversed(self.refs.items())
        ]
        declared = [
            name
            for name in self.info.declared_order
            if (sym := self.info.symbols.get(name)) is not None
            and sym.storage is Storage.INTERNAL
        ]
        after = [f"{name} OCT 0" for name in declared]
        after += [
            f"{label} {data}"
            for label, data in self.storage.items()
            if label not in declared
        ]
        return before, after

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
        self.function_arguments(c)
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
            self.not_yet(f"a call of the function parameter {c.name}")
        if sym.shape is not Shape.SCALAR and not accumulate:
            self.not_yet("vector and matrix arithmetic")
        if sym.fixed is not None:
            return f"@*{sym.fixed:o}"
        return "*" + self.ref(sym)

    def function_arguments(self, c: Call) -> None:
        """Refuse a function passed as an argument (planner's call 46)."""
        for arg in c.args:
            if isinstance(arg, Name) and self.symbol(arg.name).function:
                self.not_yet(f"the function {arg.name} as an argument")

    @override
    def push(self, arg: Expr) -> None:
        """Push an external scalar's address by ``Z BAU+2 @*X,B6+1``
        (1967 p.88-89, p.91); the rest as `Generator.push`.
        """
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

        A named value is copied by MCOPY (``CLA A,U->B2``, ``Z TSR
        *MCOPY,U->B1``, p.95); a call leaves its result in U* (p.87;
        PFIT words 113-123).  Arithmetic needs the matrix routines.
        """
        value = rearrange_in(self.info, value)
        if (sym := self.nonscalar(value)) is not None:
            self.copy_to_accumulator(sym)
        elif isinstance(value, Call):
            self.into_accumulator = True
            self.call(value)
        else:
            self.not_yet("vector and matrix arithmetic")
        self.store_accumulator(target)

    @override
    def scalar_product(self, e: BinOp) -> None:
        """Refuse the scalar product of vectors, which needs MMPY."""
        self.not_yet("vector and matrix arithmetic")

    # -------------------------------------------------------- Booleans

    @override
    def light(self, power: Power, line: int) -> None:
        """``SL^k`` is 1967 p.99's LUR template: Task 6."""
        self.not_yet("SL^k")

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
        match e:
            case Name():
                return self.nonscalar(e) is None
            case Call(name=n):
                lib = self.library.get(ap2_name(n))
                if lib is not None:
                    return not isinstance(lib.result, Shape)
                return self.symbol(n).shape is Shape.SCALAR
            case Neg(e=x) | Abs(e=x):
                return self.is_scalar(x)
            case _ if mentions(e, self.nonscalar):
                return self.not_yet("relations of vector and matrix values")
            case _:
                return True

    # -------------------------------------------------------- I/O

    @override
    def io(self, st: Io) -> None:
        """Input and output need ←INOU's stand-in (Task 7)."""
        self.not_yet(st.verb)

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
        parts[k + 1] = _NAME.sub(self.ap2_name_operand, parts[k + 1])
        return " ".join(parts)

    def ap2_name_operand(self, m: re.Match[str]) -> str:
        sym = self.info.symbols.get(m[0])
        if sym is None:
            return m[0]
        match sym.storage:
            case Storage.PARAMETER if self.uses_pf:
                return self.parameter_word(sym)
            case Storage.PARAMETER if self.fast:
                return self.not_yet(f"the fast parameter {m[0]} in AP2")
            case Storage.EXTERNAL if sym.fixed is None:
                return self.ref(sym)
        return m[0]

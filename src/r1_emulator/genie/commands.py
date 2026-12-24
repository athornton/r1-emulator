"""The GENIE code generator's commands and loops, shared by the dialects.

`Commands` is the mixin of `codegen.Generator` that codes each statement:
arithmetic commands and EXECUTE, conditional equations, jumps, FOR and
REPEAT (1964 p.24-30, p.84-87; SP64 p.99).  The expressions, operands
and calls it uses are `Generator`'s; the templates and the choices
behind them are described in `codegen64` and `codegen67`.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, NoReturn

from ..asm import ap2_name
from .analyse import ProgramInfo, Storage, Symbol, rearrange_in
from .emit import Emitter, Mark, Order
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
    Complex,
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

__all__ = ["TEMPS", "Commands", "calls_in"]

TEMPS = ("T4", "T5", "T6")  # 1964 p.87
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


class Commands(Emitter):
    """The statements of one program: commands, jumps and loops.

    A mixin of `codegen.Generator`: the attributes and methods declared
    here are the generator's.
    """

    info: ProgramInfo
    line: int
    preloaded: dict[str, str]
    free: list[str]
    loops: list[_Loop]
    loop_count: int
    fast: bool
    reserved: set[str]
    fast_callees: frozenset[str]
    library: Mapping[str, LibraryFunction]

    if TYPE_CHECKING:

        def not_yet(self, what: str) -> NoReturn: ...
        def symbol(self, name: str) -> Symbol: ...
        def value(self, sym: Symbol) -> str: ...
        def operand(self, e: Expr, want: Type) -> str | None: ...
        def type_of(self, e: Expr) -> Type: ...
        def gen(self, e: Expr, want: Type, *, top: bool = False) -> None: ...
        def nonscalar_assign(
            self, target: Symbol | Sub, value: Expr
        ) -> None: ...
        def store_element(self, target: Sub, value: Expr) -> None: ...
        def store_u(self, target: Name | Sub) -> None: ...
        def branch_false(self, p: Pred, false: Mark) -> None: ...
        def call(self, c: Call) -> None: ...
        def call_into_accumulator(self, c: Call) -> None: ...
        def shape_of(self, e: Expr) -> Shape: ...
        def scratch(self, label: str) -> str: ...
        def label(self, name: str) -> str: ...
        def io(self, st: Io) -> None: ...
        def inline(self, st: Ap2 | Bcd | Numbers) -> None: ...

    # ------------------------------------------- the non-scalar hooks

    def make_accumulator(self, target: Symbol | Sub, value: Expr) -> None:
        """Leave VALUE, to be stored in TARGET, in U*: each dialect's."""
        raise NotImplementedError

    def store_nonscalar(self, target: Symbol | Sub) -> None:
        """Store U* in TARGET, a vector or matrix or an ARRAY's element:
        each dialect's.
        """
        raise NotImplementedError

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
            lib = self.library.get(ap2_name(call.name))
            if self.shape_of(call) is Shape.SCALAR or (
                lib is not None and lib.explicit_only
            ):
                self.call(call)
            else:
                # EXECUTE of a vector or matrix function: its result is
                # left in U* (or CSTAR), as any call's is (1964 p.78;
                # 1967 p.87), and nothing stores it.
                self.call_into_accumulator(call)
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
        exprs += [eq.target for eq in eqs]
        if call is not None:
            exprs.append(call)
        return self.registers_in(exprs)

    def registers_in(self, exprs: Sequence[Pred]) -> set[str]:
        """T4-T6 named in EXPRS, or held by a fast parameter.

        A command that calls a fast program holds nothing in T4-T6, so no
        preload or temporary is there across the call: a fast SEQ saves
        only PF (1964 p.76; 1967 p.83; planner's call 77).
        """
        named: set[str] = set()
        for e in exprs:
            for n in _names(e, bases=True):
                if ap2_name(n) in self.fast_callees:
                    named.update(TEMPS)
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
            if (
                sym is None
                or sym.function
                or sym.shape is not Shape.SCALAR
                or sym.type is Type.COMPLEX  # two words (1967 p.96)
            ):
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
                # Analysis refuses CC = other than CC = #label, and a
                # non-scalar RESULT, the one register named "", is stored
                # by the non-scalar walk.
                if sym.register in ("CC", ""):
                    raise AssertionError(sym.name)
                if sym.register in ("SL", "IL"):
                    self.light_store(sym.register)
                    return
                self.to_register(sym.register)
            case Storage.PARAMETER if self.fast:
                self.to_register(sym.name)
            case Storage.INTERNAL | Storage.PARAMETER | Storage.EXTERNAL:
                self.emit("STO", self.value(sym))
            case _:  # pragma: no cover - analysis refuses the rest
                msg = f"a store into the {sym.storage.value} {sym.name}"
                raise AssertionError(msg)

    def light_store(self, reg: str) -> None:
        """Store U in SL or IL exactly: the lights left on are U's low 15
        bits (the user's ruling, 2026-12-23).

        RECONSTRUCTION light-store: the code of a store into SL or IL.
        Evidence: 1964 p.16, p.34 and 1967 p.19, p.47 name SL (and 1964
        IL) as registers a program may use, p.21 (1967 p.25) reads SL^k;
        no page shows a store into one; an R1 store into a light register
        ORs its bits in (BMO IX-6), so ``STO SL`` alone could never turn
        a light off.  Ours: ``SLF @77777`` (``ILF``) turns every light
        off (BMO VII-13: class 4, OP1 = 2, OP4 = 4 or 5; 1967 SET's
        ``SLF``, p.44), then ``STO`` ORs U's low 15 bits in.  The light
        order leaves U alone, and the value is made before it, so
        ``SL = SL + 1`` reads the old lights.  All fifteen bits are
        lights 1-15, so no bit is dropped.
        """
        self.emit(f"{reg[0]}LF", "@77777")
        self.emit("STO", reg)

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

        A vector or matrix target, or an ARRAY's element, takes the same
        template (planner's call 75; 1964 p.25, 1967 p.30): each case
        makes its value in U* (`make_accumulator`), and the one store is
        the store template (`store_nonscalar`; 1964 p.83, 1967 p.95), an
        element's through its codeword.  Nothing is preloaded, as a
        non-scalar equation preloads nothing.  With no default and every
        predicate false, nothing is made or stored.
        """
        sym = self.symbol(
            target.base if isinstance(target, Sub) else target.name
        )
        dest: Symbol | Sub | None = None  # a non-scalar target
        if isinstance(target, Name) and sym.shape is not Shape.SCALAR:
            dest = sym
        elif isinstance(target, Sub) and sym.shape is Shape.ARRAY:
            dest = target
        exprs: list[Pred] = [v for v, _ in cases]
        exprs += [p for _, p in cases if p is not None]
        self.temporaries_for([*exprs, target])
        if dest is None:
            self.preload(
                [e for v, p in cases for e in (p, v) if e is not None]
            )
        store, end = Mark(), Mark()
        for k, (value, pred) in enumerate(cases):
            last = k == len(cases) - 1
            following = end if last else Mark()
            if pred is not None:
                self.branch_false(pred, following)
            if dest is not None:
                self.make_accumulator(dest, value)
            else:
                expr = rearrange_in(self.info, value)
                self.gen(expr, self.type_of(expr), top=True)
            if not last:
                self.transfer("TRA", store)
                self.place(following)
        self.place(store)
        if dest is not None:
            self.store_nonscalar(dest)
        else:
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
        # Analysis refuses a 36th FOR (1964 p.29; 1967 p.34).
        if self.loop_count == len(_LOOP_DIGITS):
            raise AssertionError(st)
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
            elif reg in ("SL", "IL"):  # no AUX reaches the lights
                self.emit("CLA", reg)
                self.emit("FAD", loop.incr)
                self.light_store(reg)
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


def _explicit_integer(e: Expr) -> int | None:
    """Return the value of an explicit integer, signed or not, else None."""
    match e:
        case Num(value=v, kind="int"):
            return int(v)
        case Neg(e=Num(value=v, kind="int")):
            return -int(v)
        case _:
            return None


def _names(e: Pred, *, bases: bool = False) -> list[str]:  # noqa: C901 (one case a node)
    """Return the names E mentions, left to right, with repeats: the
    functions it calls too.  BASES adds each subscripted name, which a
    1964 subscripted scalar in T4-T6 reads through its register (1964
    p.22 rule 9).
    """

    def each(xs: Sequence[Pred]) -> list[str]:
        return [n for x in xs for n in _names(x, bases=bases)]

    match e:
        case Name(name=n):
            return [n]
        case Sub(base=b, indices=ix):
            return [b, *each(ix)] if bases else each(ix)
        case ArrayRef(inner=inner, indices=ix):
            return _names(inner, bases=bases) + each(ix)
        case Call(name=c, args=args):
            return [c, *each(args)]
        case Neg(e=x) | Abs(e=x) | Not(e=x):
            return each([x])
        case BinOp(left=lhs, right=rhs) | Rel(left=lhs, right=rhs):
            return each([lhs, rhs])
        case Power(base=b, exponent=x) | Complex(re=b, im=x):
            return each([b, x])
        case And(l=lhs, r=rhs) | Or(l=lhs, r=rhs):
            return each([lhs, rhs])
        case Num() | Address() | Flag():
            return []


def calls_in(e: Expr) -> list[str]:
    """Return the names of the functions E calls."""
    match e:
        case Call(name=n, args=args):
            return [n] + [c for a in args for c in calls_in(a)]
        case Neg(e=x) | Abs(e=x) | Not(e=x):
            return calls_in(x)
        case BinOp(left=lhs, right=rhs):
            return calls_in(lhs) + calls_in(rhs)
        case Power(base=b, exponent=x) | Complex(re=b, im=x):
            return calls_in(b) + calls_in(x)
        case Sub(indices=ix):
            return [c for i in ix for c in calls_in(i)]
        case Rel(left=lhs, right=rhs):
            return calls_in(lhs) + calls_in(rhs)
        case ArrayRef(inner=inner, indices=ix):
            return calls_in(inner) + [c for i in ix for c in calls_in(i)]
        case Num() | Name() | Address():
            return []

"""Order bookkeeping for the GENIE code generators.

`Emitter` holds one program's orders, labels, constants, internal
storage and reference words as AP1 text, for `codegen.Generator`; it
knows nothing of GENIE's commands or of a dialect's templates.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..asm import name_word
from ..word import WORD_MASK, float_word
from .analyse import Symbol
from .library import Shape

__all__ = [
    "REGISTER_TEXT",
    "Emitter",
    "Mark",
    "Order",
    "absolute",
    "const_label",
    "negated",
    "pf",
]

REGISTER_TEXT = re.compile(r"-?(\|T[4-7]\||T[4-7])")
"""An operand that is T4-T7, perhaps negated or absolute."""


def negated(text: str) -> str:
    """Return the operand TEXT with its sign changed."""
    return text[1:] if text.startswith("-") else "-" + text


def absolute(text: str) -> str:
    """Return the absolute value of the operand TEXT."""
    text = text.removeprefix("-")
    return text if text.startswith("|") else f"|{text}|"


def const_label(n: int) -> str:
    """←NUMB, ←NUM2 ... ←NUM9, ←N10 ... (planner's call 4)."""
    if n == 1:
        return "←NUMB"
    return f"←NUM{n}" if n < 10 else f"←N{n}"


def pf(k: int) -> str:
    """Return the address of parameter k's word on the B6-list (1964 p.79)."""
    return "PF" if k == 1 else f"PF+d{k - 1}"


class Mark:
    """A place in the code, the target of a CC-relative transfer.

    ``pos`` is the index of the order there, set by `Emitter.place`.
    """

    def __init__(self) -> None:
        self.pos: int | None = None


@dataclass
class Order:
    """One order of the program, or a word of data, as AP1 text."""

    op: str
    addr: str = ""
    setu: str = ""
    aux: str = ""
    label: str = ""
    comment: str = ""
    aux_ok: bool = True  # False for TSR: its AUX acts before the call
    fold: str = ""  # a T-register load that may become the next SETU
    target: Mark | None = None  # addr becomes CC+n when resolved
    size: int = 1  # words: more for BCD text
    raw: str = ""  # an AP1 line translated from AP2, without its label

    def text(self) -> str:
        """Return the order's AP1 line."""
        if self.raw:
            return f"{self.label}{self.raw}"
        operand = self.addr + (f",{self.aux}" if self.aux else "")
        body = " ".join(p for p in (self.setu, self.op, operand) if p)
        line = f"{self.label} {body}" if self.label else f" {body}"
        return f"{line}  ; {self.comment}" if self.comment else line


class Emitter:
    """One program's orders, storage, constants and reference words."""

    def __init__(self) -> None:
        self.orders: list[Order] = []
        self.storage: dict[str, str] = {}  # label -> data line, first use
        self.constants: dict[int, str] = {}  # word -> label
        self.numbered = 0
        self.refs: dict[str, bool] = {}  # label -> * bit
        self.pending = ""
        self.comment = ""
        self.barrier = -1  # orders before a placed mark are not changed

    # -------------------------------------------------------- emitting

    def emit(
        self, op: str, addr: str = "", aux: str = "", setu: str = ""
    ) -> Order:
        """Append an order, with the pending label and comment."""
        order = Order(op, addr, setu, aux, self.pending, self.comment)
        self.pending = self.comment = ""
        self.orders.append(order)
        return order

    def op(self, op: str, addr: str, aux: str = "") -> Order:
        """Emit an operation on U, folding a T-register load into SETU."""
        last = self.orders[-1] if self.orders else None
        if last is not None and last.fold and not last.aux:
            folded = self.fold_load(op, addr, aux, last.fold, last.comment)
            if folded is not None:
                return folded
        return self.emit(op, addr, aux)

    def fold_load(
        self, op: str, addr: str, aux: str, setu: str, comment: str
    ) -> Order | None:
        """Replace the last order, a load into U, by OP with the load's
        register as its SETU, keeping the load's label; COMMENT is the
        new order's.  Return None, changing nothing, when the last order
        is before a placed mark, where a transfer may reach it.
        """
        if len(self.orders) == self.barrier:
            return None
        last = self.orders.pop()
        order = Order(op, addr, setu, aux, last.label, comment)
        self.orders.append(order)
        return order

    def load(self, text: str, *, top: bool) -> None:
        """Load an operand into U: CLA alone, 21740 in a formula."""
        order = self.emit("CLA" if top else "CLA+40", text)
        if not top and REGISTER_TEXT.fullmatch(text):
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
        """Label the next order (a NOP holds a label still pending)."""
        if self.pending:
            self.emit("NOP")
        self.pending = label

    def place(self, mark: Mark) -> None:
        """Put MARK at the next order; nothing before it changes after."""
        mark.pos = self.barrier = len(self.orders)

    def transfer(self, op: str, mark: Mark) -> Order:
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
        """Keep a word of storage after END under LABEL; return LABEL."""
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
                label = const_label(self.numbered)
            self.constants[word] = label
        return self.keep(self.constants[word], data)

    def tw47(self) -> str:
        """Return the label of the constant 2^47, floating (1964 p.84)."""
        return self.constant(float_word(2.0**47), "DEC 140737488355328.0")

    def ref(self, sym: Symbol) -> str:
        """Return the label of an external's reference word (1964 p.78-79).

        An external with a fixed address (``LET #V=+n``: the codeword of
        a function, vector or matrix "addressed at machine address n
        instead of in the value table", 1964 p.15; also a numbered
        scalar's own address, 1967 p.18-19) has no reference word for
        the loader to link by name: a constant word holds what the
        linked word would (1964 p.49-51; SP68 p.34): the name in bits
        1-30, the ``*`` bit of a codeword address, and n.
        """
        star = sym.function or sym.shape is not Shape.SCALAR
        if sym.fixed is not None:
            word = name_word(sym.name, star=star) | sym.fixed
            return self.constant(word, f"OCT {word:o}")
        return self.ref_name(sym.name, star=star)

    def ref_name(self, name: str, *, star: bool) -> str:
        """Return the label of NAME's reference word, which has the ``*``
        bit if STAR: a routine called by name, as 1967 GENIE calls its
        library (LIB67 p.3, p.20).
        """
        self.refs.setdefault(name, star)
        return name

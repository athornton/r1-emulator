"""The GENIE code generator's I/O calls, shared by the dialects.

`IoLists` is the mixin of `codegen.Generator` that codes an input or
output command's calls of the I/O program: ``SB1 @op``, ``TRA``, a
parameter word for each item and a null word (1964 p.65 words 200-206;
LIB67 p.164; planner's call 8).  Each dialect's `io` chooses the
operation numbers; 1967's `text67` adds its own items.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..asm import name_word
from .analyse import Storage, Symbol
from .commands import Commands
from .library import Shape
from .nodes import Io

__all__ = ["IoLists", "ParameterWord", "name_order_fields"]

type ParameterWord = tuple[str, str, str, str]
"""The (SETU, OPN, ADDR, AUX) text of an I/O parameter word."""


class IoLists(Commands):
    """The I/O calls of `codegen.Generator`."""

    single_store: bool

    if TYPE_CHECKING:

        def routine(self, key: str) -> str: ...
        def storage_label(self, sym: Symbol) -> str: ...
        def parameter_operand(self, sym: Symbol) -> str: ...
        def parameter_word(self, sym: Symbol) -> str: ...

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
        at 77774, before X0 ... XE, 1967 p.70).  A name may have more
        than one parameter word (`io_words`).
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
            words = [w for n in names for w in self.io_words(st.verb, n)]
            self.emit("SB1", f"@{item:o}")
            self.emit("TRA", target)
            for setu, opn, address, aux in words:
                self.emit(opn, address, aux, setu)
            self.emit("OCT", "0")

    def io_words(self, verb: str, name: str) -> list[ParameterWord]:
        """Return NAME's parameter words: one (`io_word`), or a complex
        value's two in 1967 (`complex67`).
        """
        return [self.io_word(verb, name)]

    def io_word(self, verb: str, name: str) -> ParameterWord:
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
        # The name as given in the list (1967 p.39: output is "labelled by
        # the name given in the argument list"; planner's call 117), in
        # its AP1 spelling (call 8), but without the "." a 1967 register
        # name's label has (call 42): X, not X.; so the tape PUNCH writes
        # carries X, as the reference word's Symbol Table name does.
        return parameter_word_text(sym.name, address)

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
            case Storage.EXTERNAL:
                return self.ref(sym)
            case Storage.INTERNAL | Storage.CONSTANT if scalar:
                return self.storage_label(sym)
            case _:
                # Analysis refuses a register, a label and RESULT in a
                # list (1964 p.31, p.78; 1967 p.38, p.87).
                raise AssertionError(f"{verb} {sym.name}")


def parameter_word_text(name: str, address: str) -> ParameterWord:
    """Return the text of a parameter word holding NAME, in its AP1
    spelling, and the address field ADDRESS (`io_word`).
    """
    setu, opn, aux, im = name_order_fields(name)
    if im & 2:
        address = f"|{address}|"
    if im & 1:
        address = "-" + address
    if im & 4:
        address = "@" + address
    return f"{setu:02o}", f"{opn:05o}", address, f"{aux:02o}"


def name_order_fields(name: str) -> tuple[int, int, int, int]:
    """Return the (SETU, OPN, AUX, IM) fields that hold NAME's word.

    They put bits 1-30 of `name_word` (the name in printer hexads) in an
    order, for the I/O parameter words of 1964 p.65 (planner's call 8).
    """
    bits = name_word(name) >> 24
    return bits >> 24 & 0o77, bits >> 9 & 0o77777, bits >> 3 & 0o77, bits & 7

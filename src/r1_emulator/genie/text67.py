"""The 1967 GENIE code generator's text and input-output commands.

`Text1967` is the mixin of `codegen67.Generator1967` that codes SCRIBE
and PRESCRIBE, FORMAT, TITLE, PAGE, SET, ERASE and the input-output
verbs.

Commands (1967 p.35, p.42, p.44; planner's calls 36 and 37): ``SET`` is
SLN or SLF of each light; ``PAGE k`` the printer's spacing order;
``ERASE`` STEX of each name (p.95).

Printing with a format (1967 p.41-42, p.46; LIB67 p.132-143; planner's
calls 33 and 35): a FORMAT is its header and text words where written;
SCRIBE and PRESCRIBE push their arguments, the FORMAT's address and
minus their number, and are called by name; TITLE is a FORMAT kept
after the storage and a SCRIBE of it.

Input and output (1967 p.38-43; LIB67 p.164): ``SB1 @op`` and ``TRA
*←INOU``, the parameter words of planner's call 8 and a null word, with
LIB67's operation numbers (planner's call 30).
"""

from __future__ import annotations

from typing import override

from ..asm import ap2_name
from .analyse import Storage, Symbol
from .codegen import Generator
from .dialect import GenieError
from .nodes import Call, Erase, Expr, Format, Io, Name, Page, SetLights, Title
from .scribe import format_words

__all__ = ["Text1967"]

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
# (B1) for a function's program block, our extension in call 30's manner
# (planner's call 78): the parameter word has no room for a shape.
_FUNCTIONS = {"PUNCH": 0o17, "READ": 0o20}
# The verbs that store into their list's items (1967 p.38-40; LIB67 p.95).
_STORING = frozenset({"DATA", "READ", "INPUT"})
_PRINTER_SPACING = {  # PAGE k (planner's call 36; AL68 p.14-15)
    1: "SPA",
    2: "SP2",
    3: "SP3",
    4: "SP4",
    5: "SP5",
    6: "SP6",
    7: "PAG",
}


class Text1967(Generator):
    """The text and input-output commands of `codegen67.Generator1967`."""

    recursive: bool
    """An RSEQ program: its private storage is on the B6-list."""
    titles: list[str]
    """TITLE's FORMATs, AP1 lines kept after the storage (call 35)."""
    title_count: int
    """The TITLEs so far: the nth is labelled ``←TLn``."""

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

        A complex argument is two words, its real part's and its
        imaginary part's, and counts as two, so that it fills two dummies,
        real then imaginary (planner's call 101; 1967 p.91: "each part is
        treated like a non-complex parameter").
        """
        outer, self.held = self.held, []
        for arg in c.args:
            if isinstance(arg, Name) and (
                self.symbol(arg.name).storage is Storage.LABEL
            ):
                label = self.label(ap2_name(arg.name))
                self.emit("CLA+2", "@" + label, "B6+1")
            else:
                self.push(arg)
        count = sum(self.argument_words(arg) for arg in c.args)
        self.emit("CLA+2", f"-@d{count}", "B6+1")
        self.tsr(self.routine(ap2_name(c.name)))
        self.release()
        self.held = outer

    def argument_words(self, arg: Expr) -> int:
        """Return the words ARG takes on the B6-list: one; a complex
        argument's two (`complex67`; 1967 p.91).
        """
        del arg
        return 1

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

        RECONSTRUCTION title-as-scribe: what TITLE compiles to. Evidence:
        1967 p.42: TITLE prints "a string of literal symbols for labeling
        pages like SCRIBE only with greater ease", with two examples of
        what it prints; no listing shows its code. Ours: a FORMAT of the
        text (reconstruction format-storage) kept after the storage, and
        a SCRIBE call with it as the only argument; a dummy character
        (``a``-``f``) in the text is an error, since the text is literal.
        """
        self.title_count += 1  # numbered by TITLE, not by text length
        label = f"←TL{self.title_count:02d}"
        words = self.format_words(st.text)
        self.titles.append(f"{label} OCT {words[0]:o}")
        self.titles += [f" OCT {w:o}" for w in words[1:]]
        self.emit("CLA+2", "@" + label, "B6+1")
        self.emit("CLA+2", "-@d1", "B6+1")
        self.tsr(self.routine("SCRIB"))

    def page(self, st: Page) -> None:
        """``PAGE k``: the printer order for k, in order; no k is 7
        (planner's call 36; 1967 p.42).

        RECONSTRUCTION page-orders: what PAGE compiles to. Evidence: 1967
        p.42 gives what PAGE 1-7 and a blank list do to the page (one
        space, 1/22, 1/11, 1/6, 1/3 and 1/2 of a page, a page restore);
        AL p.14-15 give the printer's spacing orders; no listing shows
        PAGE's code. Ours: ``SPA`` for 1, ``SP2``-``SP6`` for 2-6, and
        ``PAG`` for 7 or no list; several numbers give several orders,
        in order.
        """
        for k in st.numbers or (7,):
            self.emit(_PRINTER_SPACING[k])

    def set_lights(self, st: SetLights) -> None:
        """``SET SL^k, not SL^k``: ``SLN`` or ``SLF`` of bit k, in order
        (planner's call 37; 1967 p.44).
        """
        for k, on in st.items:
            self.emit("SLN" if on else "SLF", f"@{1 << (15 - k):o}")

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
        a null codeword does not tell it.  PUNCH and READ of a function
        are calls of their own with ``SB1 @17`` and ``@20`` (call 78).

        An RSEQ's private words are copied to their ``←IOn`` words before
        the calls, and back after DATA, READ and INPUT (`io_copy`).
        """
        copies = dict(c for name in st.names for c in self.io_copies_of(name))
        for private, word in copies.items():
            self.emit("CLA", private)
            self.emit("STO", word)
        self.io_calls(
            st,
            _IO_OPS[st.verb],
            _MATRICES.get(st.verb),
            _FUNCTIONS.get(st.verb),
        )
        if st.verb in _STORING:
            for private, word in copies.items():
                self.emit("CLA", word)
                self.emit("STO", private)

    def io_copies_of(self, name: str) -> list[tuple[str, str]]:
        """Return the (private word, ``←IOn`` word) pairs that `io` copies
        for NAME: none, or one (`io_copy`); a complex private's two
        (`complex67`).
        """
        copy = self.io_copy(name)
        return [] if copy is None else [copy]

    def io_copy(self, name: str) -> tuple[str, str] | None:
        """Return (the private word, its ``←IOn``) of NAME, an RSEQ's
        private word that an I/O list names, or None for another name.

        RECONSTRUCTION rseq-io-copy: how an I/O list names an RSEQ's
        private word. Evidence: 1967 p.38 lets a list name any scalar but
        a fast register; p.85 puts an RSEQ's private words on the B6-list
        at PF+i; p.83 forbids recursive code that alters itself, so the
        parameter word cannot be patched with PF; the parameter word
        addresses by an order's address field (reconstruction
        io-parameter-word), which cannot hold PF+i as a location. Ours:
        a word ``←IOn`` after END for each private an I/O list names
        (`ProgramInfo.io_copies`), two for a complex one, copied from
        PF+i before the ←INOU calls and back after DATA, READ and INPUT;
        the parameter word
        holds the private's own name, so monitoring lines print it.  A
        user's INPUT or OUTPUT program that runs the same RSEQ again
        while ←INOU waits shares the word.
        """
        sym = self.symbol(name)
        names = [s.name for s in self.info.io_copies]
        if not self.recursive or sym.name not in names:
            return None
        return self.value(sym), f"←IO{names.index(sym.name) + 1}"

    @override
    def io_address(self, verb: str, sym: Symbol) -> str:
        """As `Generator.io_address`; an RSEQ's private word is listed
        through its ``←IOn`` (`io_copy`), and a function with a fixed
        codeword (``LET #F=+n``, 1967 p.18-19) through a constant word
        holding the codeword's address, as a reference word would.
        """
        if (copy := self.io_copy(sym.name)) is not None:
            return copy[1]
        if sym.function and sym.fixed is not None:
            return self.constant(sym.fixed, f"OCT {sym.fixed:o}")
        return super().io_address(verb, sym)

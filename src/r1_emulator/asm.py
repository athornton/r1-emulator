"""A two-pass assembler for AP1, the Rice R1 assembly language.

The language is described in *Assembly Language*, November 1966 (CHM
102726215-05-04, "AL68" in ``docs/isa.md``).  Where the manual is silent,
the rules here reproduce the assembled octal in the surviving listings
word for word; ``tests/asm_test.py`` reassembles every transcribed
program that has an AP1 source to check this.

Source lines
------------
A line is ``LOCN SETU OPN ADDR+MOD,AUX TAG``.  The original was punched on
a Flexowriter with a tab between fields; here any run of blanks or tabs
separates them:

* LOCN is present only when the line starts in column 1.  A line that
  starts with a blank has no label.
* SETU is optional; when present it is a register form (``T4``, ``-U``,
  ``|B1|``, ``I``) or a two-digit octal code, which cannot be mistaken for
  an operation.
* ADDR+MOD,AUX may not contain blanks; anything in parentheses is ignored,
  as in AP1.
* TAG, if present, is ``TG1``, ``TG2`` or ``TG3``.
* ``;`` starts a comment, and a line whose first non-blank character is
  ``#`` is a comment.  (AP1 had only REM.)

Numbers are octal unless preceded by ``d`` (decimal).  The arrow is written
``->`` or ``→``.

Relocatable programs
--------------------
A program whose ORG has a LOCN (a SPIREL program, ``236 ORG``) or a zero
address is relocatable: its words are numbered from 1, and every reference
to one of its own locations is made through the control counter, as
``CC+(Q-P)-1`` (AL68, ORG).  Numbers and EQU'd numbers stay absolute.

Literals and undefined symbols
------------------------------
A number too long for the address field (more than 5 octal digits, or a
decimal integer above 32767) or any floating-point number in ADDR is
stored after the end of the program, and the order addresses that word.
So is a symbol that never appears in LOCN (AL68: "a blank location will be
reserved").  The pool is in order of first reference, and equal literals
share a word: the SPIREL 2^x listing (*236) has exactly this layout.

AP2
---
AP2 (*Assembly Language*, AL p.5-9; SP64 p.65-70) is the assembler of the
1964 SPIREL system and of GENIE's embedded assembly.  Its lines have the
AP1 fields but its numbers differ: a bare number is decimal, ``+n`` is
octal, ``++n`` and ``-+n`` are octal relative parts, ``#`` is the address
sign (AP1's ``@``), and names may contain lower-case letters, which
`ap2_name` folds into AP1 names.  A program is one relocatable program
from word 1 with no ORG or END, and "pseudo-orders do not exist in AP2"
(AL p.32), except ``LET NAME=+nnnnn``, which defines an operation code
(AL p.5).  `ap2_line` translates one line to AP1 and `assemble` with
``ap2=True`` assembles a whole file; a name in parentheses in ADDR is
dropped, as AP1 ignores it.

Not implemented: continuation lines, FLX and the self-loading tape
output.  (The Flexowriter code table FLX needs survives as BMO Table 1,
`devices.FLEX_LOWER` and `devices.FLEX_UPPER`.)
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from . import isa
from .devices import PRINTER_CHARS, PRINTER_COMMA
from .word import (
    SHORT_MASK,
    WORD_MASK,
    float_word,
    int_to_word,
    oc_from_int,
    to_octal,
)

__all__ = [
    "AP2_SPECIAL_AP1",
    "AssemblyError",
    "Program",
    "Symbol",
    "ap2_line",
    "ap2_name",
    "assemble",
    "assemble_file",
    "is_operation",
    "is_setu",
    "name_word",
    "printer_char",
]

# ------------------------------------------------------------ vocabulary

_AT = 4  # IM bit 1: load S with M instead of (M)

# Operation codes, and whether each sets IM bit 1 ("@" in the AL68 summary
# of operation codes).
_OPS: dict[str, tuple[int, bool]] = {
    name: (code, False) for code, name in isa.SIMPLE_OPS.items()
}
_OPS.update(
    {
        "HTR": (0o00000, True),
        "TRA": (0o01000, True),
        "SKP": (0o02000, False),
        "JMP": (0o03000, False),
        "BNA": (0o21600, False),
        "DBL": (0o20004, False),
        "ERM": (0o40020, False),
        "STF": (0o50540, False),
        "BCK": (0o60040, False),
        "NST": (0o65004, False),
        "LS1": (0o72010, False),
        "LS2": (0o72020, False),
        "LS4": (0o72040, False),
    }
)
for _i, _unit in enumerate("Z123"):
    _OPS[f"WD{_unit}"] = (0o64000 | _i << 6, True)
    _OPS[f"WM{_unit}"] = (0o64020 | _i << 6, False)
    _OPS[f"RD{_unit}"] = (0o65000 | _i << 6, True)
    _OPS[f"SM{_unit}"] = (0o66000 | _i << 6, False)
    _OPS[f"RW{_unit}"] = (0o66001 | _i << 6, False)
for _name in [
    "STO",
    "TSR",
    *(f"SB{i}" for i in range(1, 7)),
    "SPF",
    "ACC",
    *(f"AB{i}" for i in range(1, 7)),
    "APF",
    *("SLN", "ILN", "MLN", "TLN", "SLF", "ILF", "MLF", "TLF"),
    *("STX", "STT", "SFT", "DMR", "DML", "LUR", "LUL", "LRR", "LRL"),
    *("LRS", "LLS", "CRR", "CRL", "BCT"),
    *("RTR", "RHX", "PRN", "PRA", "PRO"),
]:
    _OPS[_name] = (_OPS[_name][0], True)

# Class 0 tests (AL68 Operation Codes, Class 0).  SLN and SLF are tests
# here and light orders elsewhere.
_TESTS: dict[str, tuple[int, bool]] = {
    **{name: (n << 6, False) for n, name in isa.CLASS0_G1.items()},
    **{name: (n << 3, False) for n, name in isa.CLASS0_G2.items()},
    **{name: (n, False) for n, name in isa.CLASS0_G3.items()},
    "SLN": (0o00030, True),
    "SLF": (0o00070, True),
    "POS": (0o00110, False),
    "NEG": (0o00510, False),
    "PNZ": (0o04150, False),
    "NNZ": (0o04550, False),
    "ANY": (0, False),
    "ALL": (0o04000, False),
}
_TRANSFERS = {"HTR": True, "TRA": True, "SKP": False, "JMP": False}
_ALL = 0o04000

_A = {name: n for n, name in enumerate(isa.A_NAMES)}
_B = {name: n for n, name in enumerate(isa.B_NAMES)}
_SPECIAL = {name: addr for addr, name in isa.SPECIAL_NAMES.items()}
_BM_BIT = {name: 1 << n for name, n in _B.items()}  # CC is bit 0

_TAGS = {"TG1": 1, "TG2": 2, "TG3": 3}

_PSEUDO = {
    "ORG",
    "END",
    "EQU",
    "BSS",
    "BES",
    "BCD",
    "FLX",
    "REM",
    "DEC",
    "OCT",
    "HDC",
    "REF",
    "MACRO",
    "MEND",
}
_TEXT_PSEUDO = {"BCD", "FLX", "REM"}

_ARROW = re.compile(r"->|→")
_NAME = re.compile(r"[.←]?[A-Z][A-Za-z0-9.]*|%\d+%[A-Z][A-Za-z0-9]*")
_OCTAL = re.compile(r"[0-7]+")
_DECIMAL = re.compile(r"d(\d+)")
_FLOAT = re.compile(r"d?(\d+\.\d*|\.\d+)(?:[eE][+-]?\d+)?")
_NAME_LENGTH = 6  # AP1 retains the first six characters of a name

# Printer codes for BCD and REF (BMO Table 2).  The blank is INFERRED from
# REF, which fills names to 5 characters with code 25.
_BCD_BLANK = 0o25


def printer_char(code: int) -> str:
    """Return the character a printer code (hexad) stands for in text.

    This is `PRINTER_CHARS`, except that the blank, code 25, is a space.
    BCD and REF fill with it, so printing text from words does too.
    """
    return " " if code == _BCD_BLANK else PRINTER_CHARS[code]


def _printer_codes() -> dict[str, int]:
    codes: dict[str, int] = {}
    for code, char in enumerate(PRINTER_CHARS):
        if char != "?" and char not in codes:
            codes[char] = code
    codes[" "] = _BCD_BLANK
    codes[","] = PRINTER_COMMA
    return codes


class AssemblyError(ValueError):
    """An error in the source, reported as AP1 did: field and line."""

    def __init__(self, lineno: int, fld: str, message: str) -> None:
        super().__init__(f"ERROR IN {fld} AT LINE {lineno}: {message}")
        self.lineno = lineno
        self.field = fld


# ------------------------------------------------------------ results


@dataclass
class Symbol:
    """A symbol defined in LOCN or by EQU."""

    name: str
    value: int
    relocatable: bool
    """Whether the value is a location in a relocatable program."""
    opcode: bool = False
    """Whether it was EQU'd to a 5-digit octal code and so may be an OPN."""
    lineno: int = 0


@dataclass
class Program:
    """An assembled program."""

    words: dict[int, int] = field(default_factory=dict)
    """Words by location.  A relocatable program starts at 1."""
    tags: dict[int, int] = field(default_factory=dict)
    """Tags of tagged words, by location."""
    relocatable: bool = True
    name: str = ""
    """ORG's LOCN: the SPIREL codeword address or name, if any."""
    symbols: dict[str, Symbol] = field(default_factory=dict)
    source: dict[int, str] = field(default_factory=dict)
    """Source line of each location, for the listing."""
    pool: dict[int, str] = field(default_factory=dict)
    """Literal and undefined-symbol words after the code, by location."""

    def block(self) -> list[int]:
        """Return the words of a relocatable program from location 1."""
        last = max(self.words, default=0)
        return [self.words.get(k, 0) for k in range(1, last + 1)]

    def listing(self) -> str:
        """Return the program in the listing format of ``programs/*.oct``."""
        lines = []
        width = max((len(f"{a:o}") for a in self.words), default=1)
        for addr in sorted(self.words):
            text = f"{addr:o}" if addr >= 0 else f"-{-addr:o}"
            note = self.source.get(addr) or self.pool.get(addr, "")
            tag = self.tags.get(addr)
            if tag:
                note = f"{note} (tag {tag})".strip()
            line = f"{text:<{width + 1}} {to_octal(self.words[addr])}"
            lines.append(f"{line}  ; {note}" if note else line)
        return "\n".join(lines) + "\n"


# ------------------------------------------------------------ statements


@dataclass
class _Line:
    lineno: int
    text: str
    locn: str
    setu: str
    opn: str
    operand: str
    tag: str


@dataclass
class _Address:
    im: int = 0
    ia: int = 0
    bm: int = 0
    terms: list[tuple[int, str]] = field(default_factory=list)
    """(sign, symbol name) terms; numbers are summed into ``number``."""
    number: int = 0
    literal: int | None = None
    """Word value when ADDR is a literal stored after the program."""
    literal_text: str = ""


@dataclass
class _Order:
    line: _Line
    location: int
    setu: int
    op: int
    aux: int
    address: _Address
    tag: int


@dataclass
class _Data:
    line: _Line
    location: int
    words: list[int]


@dataclass
class _Macro:
    params: list[str]
    body: list[tuple[int, str]]


def _strip_comment(text: str) -> str:
    return text.split(";", 1)[0]


def _parse_setu(text: str) -> int | None:
    """Return the SETU code for ``text``, or None if it is not a SETU."""
    if not text:
        return 0o01
    if re.fullmatch(r"[0-7]{1,2}", text):
        return int(text, 8)
    if text == "I":
        return 0o20
    if text == "-I":
        return 0o30
    neg = text.startswith("-")
    body = text[1:] if neg else text
    absval = len(body) > 2 and body[0] == "|" and body[-1] == "|"
    if absval:
        body = body[1:-1]
    body = body.removeprefix("*")
    infl = (2 if absval else 0) | (1 if neg else 0)
    if body in _A:
        return infl << 3 | _A[body]
    if body in _B:
        return (4 | infl) << 3 | _B[body]
    return None


def _parse_aux(text: str, lineno: int) -> int:
    if not text:
        return 0
    if re.fullmatch(r"[0-7]{1,2}", text):
        return int(text, 8)
    m = re.fullmatch(r"([URI])(?:->|→)\*?(\w+)", text)
    if m:
        src, dest = m.groups()
        if src in "UR" and dest in _A:
            return (0 if src == "U" else 1) << 3 | _A[dest]
        if dest in _B:
            return {"U": 4, "R": 5, "I": 7}[src] << 3 | _B[dest]
    m = re.fullmatch(r"(\w+)([+-])(1|X)", text)
    if m and m.group(1) in _B:
        reg, sign, what = m.groups()
        if sign == "-" and what == "1":
            return 0o60 | _B[reg]
        if sign == "+":
            return (0o20 if what == "1" else 0o30) | _B[reg]
    raise AssemblyError(lineno, "AUX", f"cannot read {text!r}")


def _macro_locals(macro: _Macro, subst: dict[str, str]) -> set[str]:
    """Return the labels of a macro body that are not parameters."""
    names = set()
    for _, raw in macro.body:
        if raw and not raw[0].isspace():
            name = raw.split()[0]
            if name not in subst:
                names.add(name)
    return names


def _expand(raw: str, subst: dict[str, str]) -> str:
    """Return a macro body line with its parameters and labels replaced."""
    if not raw[:1].strip():
        return _substitute(raw, subst)
    name, _, rest = _next_token(raw)
    locn = subst.get(name, name)
    text = f"{locn} {_substitute(rest, subst)}"
    return text if locn else " " + text


def _inflect(addr: _Address, text: str) -> str:
    """Set the inflection of a leading ``-`` or ``|..|``; return the rest."""
    if text.startswith("-|") and text.endswith("|"):
        addr.im |= 3
        return text[2:-1]
    if text.startswith("|") and text.endswith("|") and len(text) > 1:
        addr.im |= 2
        return text[1:-1]
    if text.startswith("-"):
        addr.im |= 1
        return text[1:]
    return text


def _add_term(line: _Line, addr: _Address, sign: int, term: str) -> None:
    """Add one signed term of an address field to ADDR."""
    if term in _B:
        if sign < 0:
            raise AssemblyError(line.lineno, "ADDR", f"-{term}")
        addr.bm |= _BM_BIT[term]
    elif term in _A:
        addr.number += sign * _A[term]
    elif term in _SPECIAL:
        addr.number += sign * _SPECIAL[term]
    elif _OCTAL.fullmatch(term):
        addr.number += sign * int(term, 8)
    elif m := _DECIMAL.fullmatch(term):
        addr.number += sign * int(m.group(1))
    elif _NAME.fullmatch(term):
        addr.terms.append((sign, term))
    else:
        raise AssemblyError(line.lineno, "ADDR", f"cannot read {term}")


class _Assembler:
    def __init__(self) -> None:
        self.program = Program()
        self.symbols = self.program.symbols
        self.macros: dict[str, _Macro] = {}
        self.items: list[_Order | _Data] = []
        self.location = 1
        self.org_seen = False
        self.code_seen = False
        self.refs: list[tuple[_Line, int]] = []
        self.expansions = 0
        self.ended = False

    # ------------------------------------------------------ line parsing

    def is_opn(self, token: str) -> bool:
        name = token.lstrip("-")
        if name.startswith("IF("):
            return True
        base = re.split(r"[,+]|->|→", name, maxsplit=1)[0]
        return (
            base in _OPS
            or base in _PSEUDO
            or base in self.macros
            or bool(re.fullmatch(r"[0-7]{5}", base))
            or self._opcode_symbol(base) is not None
        )

    def _opcode_symbol(self, name: str) -> Symbol | None:
        return self._op_symbol(name, combined=False)

    def _op_symbol(self, name: str, *, combined: bool) -> Symbol | None:
        """Return NAME's symbol if it may be an item of OPN, else None.

        An item may be an opcode symbol, and in a combined OPN
        (``SMZ,MTU+40``) any absolute symbol, whose value is ORed in: the
        MT System programs name the tape unit with ``MTU EQU 300``, a
        value for the OP2 field.
        """
        sym = self.symbols.get(_key(name))
        if sym is None:
            return None
        if sym.opcode or (combined and not sym.relocatable):
            return sym
        return None

    def split(self, lineno: int, raw: str) -> _Line | None:
        text = raw.rstrip()
        stripped = text.strip()
        if not stripped or stripped.startswith(("#", ";")):
            return None
        locn = ""
        rest = text
        if not text[0].isspace():
            locn, _, rest = _next_token(text)
        setu = ""
        first, _, after = _next_token(rest)
        if not self.is_opn(first) and _parse_setu(first) is not None:
            setu = first
            first, _, after = _next_token(after)
        opn = first
        if not opn:
            raise AssemblyError(lineno, "OPN", "no operation")
        if opn in _TEXT_PSEUDO:
            return _Line(lineno, stripped, locn, setu, opn, after, "")
        tokens = _strip_comment(after).split()
        tag = ""
        if len(tokens) > 1 and tokens[-1] in _TAGS:
            tag = tokens.pop()
        operand = "".join(tokens)
        text = _strip_comment(stripped).rstrip()
        return _Line(lineno, text, locn, setu, opn, operand, tag)

    # ------------------------------------------------------------ pass 1

    def pass1(self, source: str) -> None:
        lines = source.splitlines()
        k = 0
        while k < len(lines) and not self.ended:
            lineno = k + 1
            line = self.split(lineno, lines[k])
            k += 1
            if line is None:
                continue
            if line.opn == "MACRO":
                k = self.define_macro(line, lines, k)
                continue
            self.statement(line)

    def define_macro(self, line: _Line, lines: list[str], k: int) -> int:
        if not line.locn:
            raise AssemblyError(line.lineno, "LOCN", "MACRO needs a name")
        separators = r"[,=+x\u00d7/()]|->|→"
        params = [p for p in re.split(separators, line.operand) if p]
        body: list[tuple[int, str]] = []
        while k < len(lines):
            raw = lines[k]
            k += 1
            fields = _strip_comment(raw).split()
            if fields and fields[-1] == "MEND" and len(fields) <= 2:
                self.macros[line.locn] = _Macro(params, body)
                return k
            body.append((k, raw))
        raise AssemblyError(line.lineno, "OPN", "MACRO without MEND")

    def call_macro(self, line: _Line) -> None:
        macro = self.macros[line.opn]
        values = _split_args(line.operand)
        if len(values) > len(macro.params):
            raise AssemblyError(line.lineno, "ADDR", "too many parameters")
        values += [""] * (len(macro.params) - len(values))
        subst = dict(zip(macro.params, values, strict=True))
        self.expansions += 1
        n = self.expansions
        for name in _macro_locals(macro, subst):
            subst[name] = f"%{n}%{name}"
        first = macro.body[0][1] if macro.body else ""
        given = bool(first[:1].strip()) and bool(subst.get(first.split()[0]))
        if line.locn and not given:
            self.define(line.locn, self.location, line)
        for _, raw in macro.body:
            body_line = self.split(line.lineno, _expand(raw, subst))
            if body_line is not None:
                self.statement(body_line)

    def define(self, name: str, value: int, line: _Line) -> None:
        key = _key(name)
        if key in self.symbols:
            raise AssemblyError(line.lineno, "LOCN", f"{name} defined twice")
        self.symbols[key] = Symbol(
            name, value, self.program.relocatable, lineno=line.lineno
        )

    def directive(self, line: _Line) -> bool:
        """Obey LINE if it is a directive or macro call; say whether."""
        op = line.opn
        if op == "MEND":
            raise AssemblyError(line.lineno, "OPN", "MEND without MACRO")
        if op == "END":
            self.ended = True
        elif op == "ORG":
            self.org(line)
        elif op == "EQU":
            self.equ(line)
        elif op == "REF":
            self.ref(line)
        elif op in self.macros:
            self.call_macro(line)
        else:
            return op == "REM"
        return True

    def statement(self, line: _Line) -> None:
        if self.directive(line):
            return
        op = line.opn
        self.code_seen = True
        if line.locn and _OCTAL.fullmatch(line.locn):
            if self.program.relocatable:
                raise AssemblyError(
                    line.lineno, "LOCN", "absolute LOCN in a relative program"
                )
            self.location = int(line.locn, 8)
        elif line.locn and op != "BES":
            self.define(line.locn, self.location, line)
        if op in ("BSS", "BES"):
            count = self.absolute(line, line.operand)
            if line.locn and op == "BES":
                self.define(line.locn, self.location + count - 1, line)
            self.items.append(_Data(line, self.location, [0] * count))
            self.location += count
            return
        if op in ("DEC", "OCT", "HDC", "BCD", "FLX"):
            words = self.data(line)
            self.items.append(_Data(line, self.location, words))
            self.location += len(words)
            return
        self.items.append(self.order(line))
        self.location += 1

    def org(self, line: _Line) -> None:
        if self.org_seen or self.code_seen:
            raise AssemblyError(line.lineno, "OPN", "ORG must come first")
        self.org_seen = True
        origin = self.absolute(line, line.operand) if line.operand else 0
        if origin and line.locn:
            raise AssemblyError(
                line.lineno, "LOCN", "an absolute ORG has no LOCN"
            )
        self.program.name = line.locn
        self.program.relocatable = origin == 0
        self.location = origin or 1

    def equ(self, line: _Line) -> None:
        if not line.locn:
            raise AssemblyError(line.lineno, "LOCN", "EQU needs a name")
        addr = self.address(line, line.operand)
        if addr.literal is not None or addr.bm or addr.im or addr.ia:
            raise AssemblyError(line.lineno, "ADDR", "EQU needs a value")
        value, reloc = self.evaluate(line, addr, forward=False)
        key = _key(line.locn)
        if key in self.symbols:
            raise AssemblyError(line.lineno, "LOCN", f"{line.locn} twice")
        self.symbols[key] = Symbol(
            line.locn,
            value,
            reloc,
            opcode=bool(re.fullmatch(r"[0-7]{5}", line.operand)),
            lineno=line.lineno,
        )

    def ref(self, line: _Line) -> None:
        if self.code_seen:
            raise AssemblyError(line.lineno, "OPN", "REF must precede code")
        if not self.program.relocatable:
            raise AssemblyError(line.lineno, "OPN", "REF in absolute program")
        text = line.operand
        try:
            word = name_word(
                text.removeprefix("*").upper(), star=text[:1] == "*"
            )
        except ValueError as exc:
            raise AssemblyError(line.lineno, "ADDR", str(exc)) from None
        self.refs.append((line, word))

    def absolute(self, line: _Line, text: str) -> int:
        addr = self.address(line, text)
        value, reloc = self.evaluate(line, addr, forward=False)
        if reloc or addr.bm or addr.literal is not None:
            raise AssemblyError(line.lineno, "ADDR", "need an absolute number")
        return value

    def data(self, line: _Line) -> list[int]:
        op = line.opn
        if op == "BCD":
            codes = _printer_codes()
            text = line.operand
            words = []
            for start in range(0, max(len(text), 1), 9):
                chunk = text[start : start + 9].ljust(9)
                word = 0
                for ch in chunk:
                    if ch not in codes:
                        raise AssemblyError(
                            line.lineno, "ADDR", f"no printer code for {ch!r}"
                        )
                    word = word << 6 | codes[ch]
                words.append(word)
            return words
        if op == "FLX":
            raise AssemblyError(line.lineno, "OPN", "FLX is not supported")
        items = line.operand.split(",") if line.operand else ["0"]
        words = []
        for item in items:
            try:
                words.append(_number_word(op, item))
            except ValueError:
                raise AssemblyError(
                    line.lineno, "ADDR", f"bad {op} number {item!r}"
                ) from None
        return words

    def order(self, line: _Line) -> _Order:
        setu = _parse_setu(line.setu)
        if setu is None:
            raise AssemblyError(line.lineno, "SETU", f"bad {line.setu!r}")
        op, at = self.opcode(line)
        addr_text, _, aux_text = _split_operand(line.operand)
        addr = self.address(line, addr_text)
        if at and addr.literal is None:
            addr.im |= _AT
        aux = _parse_aux(aux_text, line.lineno)
        return _Order(
            line, self.location, setu, op, aux, addr, _TAGS.get(line.tag, 0)
        )

    def opcode(self, line: _Line) -> tuple[int, bool]:
        text = line.opn
        complement = text.startswith("-")
        text = text.removeprefix("-")
        if text.startswith("IF("):
            code, at = self.conditional(line, text)
        else:
            code, at = 0, False
            items = text.split(",")
            for item in items:
                c, a = self.mnemonic(line, item, combined=len(items) > 1)
                code |= c
                at |= a
        if complement:
            if code >> 12 != 5:
                raise AssemblyError(line.lineno, "OPN", "- needs a class 5 op")
            code |= 4
        return code, at

    def mnemonic(
        self, line: _Line, item: str, *, combined: bool = False
    ) -> tuple[int, bool]:
        """Return the code of one item of OPN and whether it sets @."""
        m = re.fullmatch(r"([.\u2190A-Z0-9]+)((?:->|→|\+[0-7]+)*)", item)
        if not m:
            raise AssemblyError(line.lineno, "OPN", f"cannot read {item!r}")
        base, options = m.groups()
        if base in _OPS:
            code, at = _OPS[base]
        elif re.fullmatch(r"[0-7]{5}", base):
            code, at = int(base, 8), False
        elif (sym := self._op_symbol(base, combined=combined)) is not None:
            code, at = sym.value, False
        else:
            raise AssemblyError(line.lineno, "OPN", f"unknown {base}")
        for opt in re.findall(r"->|→|\+[0-7]+", options):
            code |= 1 if opt in ("->", "→") else int(opt[1:], 8)
        return code, at

    def conditional(self, line: _Line, text: str) -> tuple[int, bool]:
        m = re.fullmatch(r"IF\(([^)]*)\)(HTR|TRA|SKP|JMP)", text)
        if not m:
            raise AssemblyError(line.lineno, "OPN", f"cannot read {text!r}")
        tests, transfer = m.groups()
        code = _OPS[transfer][0]
        at = _TRANSFERS[transfer]
        if re.search(r"[xX\u00d7]", tests):  # no test name contains an X
            code |= _ALL
        # A comma for "any", as in the 1964 discriminator test listing.
        for name in re.split(r"[+,xX\u00d7]", tests):
            if name not in _TESTS:
                raise AssemblyError(line.lineno, "OPN", f"unknown test {name}")
            c, a = _TESTS[name]
            code |= c
            at |= a
        return code, at

    def address(self, line: _Line, text: str) -> _Address:
        addr = _Address()
        text = re.sub(r"\([^)]*\)", "", text)
        if "@" in text:
            addr.im |= _AT
        if "*" in text:
            addr.ia = 1
        text = _inflect(addr, text.replace("@", "").replace("*", ""))
        if not text:
            return addr
        literal = _literal(text)
        if literal is not None:
            addr.literal = literal
            addr.literal_text = text
            addr.im &= 3
            return addr
        for sign_text, term in re.findall(r"([+-]?)([^+-]*)", text):
            if not term:
                if sign_text:
                    raise AssemblyError(line.lineno, "ADDR", f"bad {text!r}")
                continue
            _add_term(line, addr, -1 if sign_text == "-" else 1, term)
        return addr

    def evaluate(
        self, line: _Line, addr: _Address, *, forward: bool = True
    ) -> tuple[int, bool]:
        """Return the value of ADDR and whether it is relocatable."""
        value = addr.number
        reloc = 0
        for sign, name in addr.terms:
            sym = self.symbols.get(_key(name))
            if sym is None and forward:
                sym = self.symbols.get(_pool_key(name))
            if sym is None:
                if not forward:
                    raise AssemblyError(line.lineno, "ADDR", f"{name} unknown")
                raise AssemblyError(line.lineno, "ADDR", f"{name} not pooled")
            value += sign * sym.value
            if sym.relocatable:
                reloc += sign
        if reloc not in (0, 1):
            raise AssemblyError(line.lineno, "ADDR", "bad relocatable sum")
        return value, bool(reloc)

    # ------------------------------------------------------------ pool

    def define_refs(self) -> None:
        """Define REF labels: the k REFs sit at -(k-1) ... -0 (AL68 REF)."""
        k = len(self.refs)
        for j, (line, word) in enumerate(self.refs, start=1):
            loc = j - k
            if line.locn:
                self.define(line.locn, loc, line)
            self.program.words[loc] = word
            self.program.source[loc] = line.text

    def make_pool(self) -> None:
        location = self.location
        literals: dict[int, int] = {}
        for item in self.items:
            if not isinstance(item, _Order):
                continue
            addr = item.address
            if addr.literal is not None:
                if addr.literal not in literals:
                    literals[addr.literal] = location
                    self.program.words[location] = addr.literal
                    self.program.pool[location] = (
                        f"literal {addr.literal_text}"
                    )
                    location += 1
                name = f"={addr.literal:o}"
                if name not in self.symbols:
                    self.symbols[name] = Symbol(
                        name, literals[addr.literal], self.program.relocatable
                    )
                addr.terms = [(1, name)]
                continue
            for _, name in addr.terms:
                if _key(name) in self.symbols:
                    continue
                key = _pool_key(name)
                if key in self.symbols:
                    continue
                self.symbols[key] = Symbol(
                    name, location, self.program.relocatable
                )
                self.program.words[location] = 0
                self.program.pool[location] = f"{name} (not in LOCN)"
                location += 1

    # ------------------------------------------------------------ pass 2

    def pass2(self) -> None:
        prog = self.program
        for item in self.items:
            if isinstance(item, _Data):
                for n, word in enumerate(item.words):
                    prog.words[item.location + n] = word & WORD_MASK
                if item.words:
                    prog.source[item.location] = item.line.text
                continue
            prog.words[item.location] = self.encode(item)
            prog.source[item.location] = item.line.text
            if item.tag:
                prog.tags[item.location] = item.tag

    def encode(self, order: _Order) -> int:
        addr = order.address
        line = order.line
        value, reloc = self.evaluate(line, addr)
        bm = addr.bm
        if reloc and self.program.relocatable:
            if bm & 1:
                raise AssemblyError(line.lineno, "ADDR", "CC with a location")
            bm |= 1
            value -= order.location + 1
        if value < 0:
            if value < -SHORT_MASK:
                raise AssemblyError(line.lineno, "ADDR", "address too small")
            m = oc_from_int(value, 15)
        else:
            if value > SHORT_MASK:
                raise AssemblyError(line.lineno, "ADDR", "address too large")
            m = value
        return isa.encode(
            setu=order.setu,
            op=order.op,
            aux=order.aux,
            im=addr.im,
            ia=addr.ia,
            bm=bm,
            m=m,
        )


# ------------------------------------------------------------ helpers


def _key(name: str) -> str:
    """Return the symbol-table key: the first six characters of a name.

    Names made by the assembler (``%n%NAME`` for a label local to a macro
    call, ``=...`` for a pool entry) are kept whole.
    """
    return name if name[0] in "%=" else name[:_NAME_LENGTH]


def _pool_key(name: str) -> str:
    """Key of the pool word reserved for a name never defined in LOCN."""
    return "=" + _key(name)


def _next_token(text: str) -> tuple[str, str, str]:
    text = text.lstrip()
    parts = text.split(None, 1)
    if not parts:
        return "", "", ""
    if len(parts) == 1:
        return parts[0], "", ""
    return parts[0], " ", parts[1]


def _split_operand(text: str) -> tuple[str, str, str]:
    """Split ADDR+MOD,AUX at the first comma outside parentheses."""
    depth = 0
    for k, ch in enumerate(text):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "," and depth == 0:
            return text[:k], ",", text[k + 1 :]
    return text, "", ""


def _split_args(text: str) -> list[str]:
    args = []
    while text:
        head, comma, text = _split_operand(text)
        args.append(head)
        if comma and not text:
            args.append("")
    return args


def _substitute(raw: str, subst: dict[str, str]) -> str:
    code, semi, comment = raw.partition(";")
    if not subst:
        return raw
    pattern = re.compile(
        r"(?<![A-Za-z0-9%])("
        + "|".join(re.escape(k) for k in sorted(subst, key=len, reverse=True))
        + r")(?![A-Za-z0-9])"
    )
    return pattern.sub(lambda m: subst[m.group(1)], code) + semi + comment


def _literal(text: str) -> int | None:
    """Return the word for a number too big for M, else None."""
    if _OCTAL.fullmatch(text) and len(text) > 5:
        return int(text, 8) & WORD_MASK
    if (m := _DECIMAL.fullmatch(text)) and int(m.group(1)) > SHORT_MASK:
        return int_to_word(int(m.group(1)))
    if _FLOAT.fullmatch(text):
        return float_word(float(text.removeprefix("d")))
    return None


def _number_word(op: str, item: str) -> int:
    text = item.strip()
    neg = text.startswith("-")
    text = text.lstrip("+-")
    if op == "OCT":
        if text == "Z":  # the zero register: a zero word (MT System MAIN)
            return 0
        if not _OCTAL.fullmatch(text) or len(text) > 18:
            raise ValueError(item)
        value = int(text, 8)
        return int_to_word(-value) if neg else value
    if op == "HDC":
        value = int(text, 16)
        if value > WORD_MASK:
            raise ValueError(item)
        return int_to_word(-value) if neg else value
    text = text.removeprefix("d")
    if re.fullmatch(r"\d+", text):
        return int_to_word(-int(text) if neg else int(text))
    x = float(text)
    return float_word(-x if neg else x)


def name_word(name: str, *, star: bool = False) -> int:
    """Return the name word of REF and of GENIE's parameter words.

    The name is padded with blanks to five characters and set in bits 1-30
    as printer hexads (blank 25); bit 31 is the ``*`` bit.

    Raises
    ------
    ValueError
        If a character has no printer code.
    """
    codes = _printer_codes()
    word = 0
    for ch in (name + " " * 5)[:5]:
        if ch not in codes:
            raise ValueError(f"no code for {ch}")
        word = word << 6 | codes[ch]
    return word << 24 | int(star) << 23


# ------------------------------------------------------------ AP2

AP2_SPECIAL_AP1 = frozenset({"ML", "TL", "P2", "TT", "FT"})
"""Names `ap2_name` spells with a trailing ``.`` (``TT.``), so that AP1
cannot read them as special registers."""
_AP2_REGISTERS = {*_A, *_B, *_SPECIAL.keys(), "I"}
_AP2_NUMBER = r"\d+\.\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?|\d+"
_AP2_TOKEN = rf"(?P<tok>{_AP2_NUMBER}|[.\u2190%A-Za-z][A-Za-z0-9.\u2190]*)"
_AP2_FIRST = re.compile(rf"(?P<oct>\+)?{_AP2_TOKEN}")
_AP2_NEXT = re.compile(rf"(?P<sign>[+-])(?P<oct>\+)?{_AP2_TOKEN}")
_AP2_PAREN = re.compile(r"\([^)]*\)")
_AP2_LET = re.compile(r"\s*LET\s+(\S+?)\s*=\s*\+([0-7]{5})\s*(?:;.*)?")


def ap2_name(name: str) -> str:
    """Return the AP1 spelling of an AP2 or GENIE private name.

    The upper-case run is followed by ``.`` and the lower-case letters
    upper-cased, then the numerals, cut to five characters: 1964 p.6
    ("first lower-case tallied as two") and AL p.6 ("first four if lower
    case").  ``ML TL P2 TT FT`` get a trailing ``.`` so that AP1 cannot
    read them as special registers.
    """
    first = next((k for k, ch in enumerate(name) if ch.islower()), None)
    if first is not None:
        name = f"{name[:first]}.{name[first:]}"
    name = name.upper()[:5]
    return name + "." if name in AP2_SPECIAL_AP1 else name


def is_operation(token: str, opcodes: Collection[str] = ()) -> bool:
    """Say whether TOKEN is an operation code in an AP2 line.

    True for an AP1 or AP2 mnemonic (with options), ``IF(...)``, ``+`` and
    five octal digits, or a name in OPCODES (spelled as in the source, not
    through `ap2_name`); pseudo-orders are not
    operations.
    """
    name = token.lstrip("-")
    if name.startswith("IF("):
        return True
    if re.fullmatch(r"\+[0-7]{5}", name):
        return True
    base = re.split(r"[,+]|->|\u2192", name, maxsplit=1)[0]
    return (
        base in _OPS
        or base in opcodes
        or bool(re.fullmatch(r"[0-7]{5}", base))
    )


def is_setu(token: str) -> bool:
    """Say whether TOKEN is a SETU field: a register form or octal digits.

    In an AP2 line a SETU comes before the operation code, so a statement
    whose first token is a SETU is AP2 only if its second token is an
    operation code (planner's call 5).
    """
    return bool(token) and _parse_setu(token) is not None


def _ap2_term(lineno: int, tok: str, *, octal: bool) -> str:
    """Translate one number or name of an AP2 ADDR."""
    if tok[0].isdigit() or (tok[0] == "." and tok[1:2].isdigit()):
        if "." in tok or "e" in tok.lower():
            if octal:
                raise AssemblyError(lineno, "ADDR", f"octal float {tok}")
            return tok
        if octal:
            if not _OCTAL.fullmatch(tok):
                raise AssemblyError(lineno, "ADDR", f"bad octal {tok}")
            return tok
        return "d" + tok
    if octal:
        raise AssemblyError(lineno, "ADDR", f"+ before name {tok}")
    return tok if tok in _AP2_REGISTERS else ap2_name(tok)


def _ap2_addr(lineno: int, text: str) -> str:
    """Translate the ADDR+MOD field of an AP2 line to AP1."""
    text = _AP2_PAREN.sub("", text).replace("#", "@")
    k = 0
    while k < len(text) and text[k] in "-|@*":
        k += 1
    prefix, body = text[:k], text[k:]
    suffix = ""
    if "|" in prefix and body.endswith("|"):
        body, suffix = body[:-1], "|"
    out: list[str] = []
    pos = 0
    while pos < len(body):
        m = (_AP2_FIRST if pos == 0 else _AP2_NEXT).match(body, pos)
        if not m:
            raise AssemblyError(lineno, "ADDR", f"cannot read {body[pos:]!r}")
        term = _ap2_term(lineno, m["tok"], octal=bool(m["oct"]))
        out.append((m.groupdict().get("sign") or "") + term)
        pos = m.end()
    return prefix + "".join(out) + suffix


def _ap2_aux(text: str) -> str:
    """Translate AUX: absolute numbers follow AP2's rules, registers stay.

    AL p.2 allows a blank, an absolute number, or the register forms
    ``U-F``, ``Bi+1`` and so on; a bare number is decimal and ``+n`` octal,
    as in ADDR, and AP1's AUX takes octal.
    """
    if text.isdigit():
        return f"{int(text):o}"
    if re.fullmatch(r"\+[0-7]+", text):
        return text[1:]
    return text


def _ap2_fields(
    text: str, opcodes: Collection[str]
) -> tuple[str, str, str, list[str], str]:
    """Split an AP2 line into LOCN, SETU, OPN, the rest, and its comment."""
    code, semi, comment = text.partition(";")
    label = "" if code[:1].isspace() or not code else code.split()[0]
    tokens = code.split()[1:] if label else code.split()
    setu = ""
    if tokens and not is_operation(tokens[0], opcodes):
        if _parse_setu(tokens[0]) is not None and len(tokens) > 1:
            setu = tokens.pop(0)
    opn = tokens.pop(0) if tokens else ""
    return label, setu, opn, tokens, semi + comment


def _ap2_translate(text: str, opcodes: Collection[str], lineno: int) -> str:
    if not text.strip() or text.lstrip().startswith(("#", ";")):
        return text
    label, setu, opn, rest, comment = _ap2_fields(text, opcodes)
    if opn in _PSEUDO:
        raise AssemblyError(
            lineno,
            "OPN",
            f"{opn}: pseudo-orders do not exist in AP2 (AL p.32)",
        )
    if opn.startswith("+") and re.fullmatch(r"\+[0-7]{5}", opn):
        opn = opn[1:]
    elif opn in opcodes:
        opn = ap2_name(opn)
    tag = rest.pop() if len(rest) > 1 and rest[-1] in _TAGS else ""
    operand = ""
    if rest:
        addr, comma, aux = _split_operand("".join(rest))
        operand = _ap2_addr(lineno, addr) + comma + _ap2_aux(aux)
    parts = [setu, opn, operand, tag, comment.strip()]
    body = " ".join(p for p in parts if p)
    return f"{ap2_name(label)} {body}" if label else f" {body}"


def ap2_line(text: str, *, opcodes: Mapping[str, int] | None = None) -> str:
    """Translate one AP2 order line to AP1.

    A label in column 1 stays there, and a blank-led line stays
    blank-led.  ``#`` becomes ``@``, a bare number is decimal (``d48``),
    ``+octal`` and ``++n`` are octal, names go through `ap2_name`, and the
    names in OPCODES are operation codes.  The keys of OPCODES (and of
    the OPCODES given to `is_operation`) are spelled as in the AP2 source,
    as ``LET`` wrote them; they are emitted through `ap2_name`.  AUX
    numbers follow the same rules as ADDR (our choice: AL p.2 lists only
    AUX's forms).  AP1's macro-local names ``%n%NAME`` are not read, since
    AP2 has no macros (AL p.5).  Registers keep their AP1 meaning
    (planner's call 15).  Internal whitespace is normalised to single
    blanks.

    Raises
    ------
    AssemblyError
        If the ADDR field cannot be read, or the line is a pseudo-order.
    """
    return _ap2_translate(text, opcodes or (), 0)


def _ap2_source(source: str) -> str:
    """Translate AP2 source to AP1, one line to a line."""
    opcodes: dict[str, int] = {}
    out = []
    for lineno, raw in enumerate(source.splitlines(), start=1):
        if m := _AP2_LET.fullmatch(raw):
            opcodes[m.group(1)] = int(m.group(2), 8)
            out.append(f"{ap2_name(m.group(1))} EQU {m.group(2)}")
        elif raw.split(None, 1)[:1] == ["LET"]:
            raise AssemblyError(lineno, "OPN", "LET needs NAME=+nnnnn")
        else:
            out.append(_ap2_translate(raw, opcodes, lineno))
    return "\n".join(out) + "\n"


# ------------------------------------------------------------ entry points


def assemble(source: str, *, ap2: bool = False) -> Program:
    """Assemble AP1 source text, or AP2 if AP2 is true.

    Parameters
    ----------
    source
        The program, one order or pseudo-order per line.
    ap2
        Whether SOURCE is AP2: one relocatable program from word 1, with
        no ORG or END and no pseudo-orders but ``LET`` (AL p.5, p.32).

    Returns
    -------
    Program
        The assembled words, symbols and listing information.

    Raises
    ------
    AssemblyError
        If a line cannot be assembled.
    """
    asm = _Assembler()
    if ap2:
        asm.org_seen = True  # the program is relocatable from word 1
        source = _ap2_source(source)
    asm.pass1(source)
    asm.define_refs()
    asm.make_pool()
    asm.pass2()
    return asm.program


def assemble_file(path: str | Path, *, ap2: bool | None = None) -> Program:
    """Assemble an AP1 or AP2 source file.

    Parameters
    ----------
    path
        The source file.
    ap2
        Whether it is AP2; `None` means yes for the ``.ap2`` suffix.

    Returns
    -------
    Program
        The assembled program.
    """
    path = Path(path)
    if ap2 is None:
        ap2 = path.suffix == ".ap2"
    return assemble(path.read_text(), ap2=ap2)

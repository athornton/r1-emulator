"""Instruction fields, mnemonics and a disassembler for the Rice R1.

Instruction layout (Basic Machine Operation 1962, section VII; listing octal
groups ``xx xxxxx xx xxxx xxxxx``)::

    bits  1-3   IF   SETU inflection (B-series, absolute, negate)
    bits  4-6   F    SETU register
    bits  7-9   class
    bits 10-12  OP1
    bits 13-15  OP2
    bits 16-18  OP3
    bits 19-21  OP4
    bits 22-24  OF   AUX operation
    bits 25-27  F    AUX register
    bits 28-30  IM   SETS inflection (immediate, absolute, negate)
    bit  31     IA   indirect
    bits 32-39  BM   index mask: PF B6 B5 B4 B3 B2 B1 CC
    bits 40-54  M    address
"""

from __future__ import annotations

from dataclasses import dataclass

from .word import bits, oc_to_int

A_NAMES = ["Z", "U", "R", "S", "T4", "T5", "T6", "T7"]
B_NAMES = ["CC", "B1", "B2", "B3", "B4", "B5", "B6", "PF"]
SPECIAL_NAMES = {
    0o77770: "SL",
    0o77771: "IL",
    0o77772: "ML",
    0o77773: "TL",
    0o77774: "P2",
    0o77775: "X",
    0o77776: "TT",
    0o77777: "FT",
}
# BM bit order, most significant first.
BM_ORDER = ["PF", "B6", "B5", "B4", "B3", "B2", "B1", "CC"]
BM_REG = [7, 6, 5, 4, 3, 2, 1, 0]


@dataclass(frozen=True)
class Fields:
    """The fields of an order word (BMO VII-1), most significant first."""

    setu_if: int
    setu_f: int
    cls: int
    op1: int
    op2: int
    op3: int
    op4: int
    aux_of: int
    aux_f: int
    im: int
    ia: int
    bm: int
    m: int

    @property
    def op(self) -> int:
        return (
            (self.cls << 12)
            | (self.op1 << 9)
            | (self.op2 << 6)
            | (self.op3 << 3)
            | self.op4
        )

    @property
    def setu(self) -> int:
        return (self.setu_if << 3) | self.setu_f

    @property
    def aux(self) -> int:
        return (self.aux_of << 3) | self.aux_f


def decode(word: int) -> Fields:
    """Split an order word into its fields."""
    return Fields(
        setu_if=bits(word, 1, 3),
        setu_f=bits(word, 4, 6),
        cls=bits(word, 7, 9),
        op1=bits(word, 10, 12),
        op2=bits(word, 13, 15),
        op3=bits(word, 16, 18),
        op4=bits(word, 19, 21),
        aux_of=bits(word, 22, 24),
        aux_f=bits(word, 25, 27),
        im=bits(word, 28, 30),
        ia=bits(word, 31, 31),
        bm=bits(word, 32, 39),
        m=bits(word, 40, 54),
    )


def encode(
    *, setu: int, op: int, aux: int, im: int, ia: int, bm: int, m: int
) -> int:
    """Assemble an order word from its fields."""
    return (
        (setu & 0o77) << 48
        | (op & 0o77777) << 33
        | (aux & 0o77) << 27
        | (im & 7) << 24
        | (ia & 1) << 23
        | (bm & 0o377) << 15
        | (m & 0o77777)
    )


# ------------------------------------------------------------------ mnemonics
# From the 1968 "Assembly Language" summary of operation codes.  Codes that
# set IM bit 1 automatically ("@" in the summary) are in AT_OPS.

CLASS0_TRANSFER = {0: "HTR", 1: "TRA", 2: "SKP", 3: "JMP"}
CLASS0_G1 = {1: "PSN", 2: "MOV", 3: "EOV", 5: "NSN", 6: "NMO", 7: "NEO"}
CLASS0_G2 = {
    1: "ZER",
    2: "EVN",
    3: "SLN",
    4: "NUL",
    5: "NZE",
    6: "ODD",
    7: "SLF",
}
CLASS0_G3 = {
    1: "TG1",
    2: "TG2",
    3: "TG3",
    4: "NTG",
    5: "NT1",
    6: "NT2",
    7: "NT3",
}

SIMPLE_OPS = {
    # class 1
    0o10000: "ADD",
    0o10100: "SUB",
    0o14100: "BUS",
    0o10200: "MPY",
    0o10220: "IMP",
    0o10300: "DIV",
    0o16300: "VID",
    0o13300: "IDV",
    0o17300: "VDI",
    0o10400: "FAD",
    0o10500: "FSB",
    0o14500: "BSF",
    0o10600: "FMP",
    0o10700: "FDV",
    0o16700: "VDF",
    # class 2
    0o21700: "CLA",
    0o21000: "BEU",
    0o20700: "BMU",
    0o21400: "BLU",
    0o20300: "BRU",
    0o20200: "BIU",
    0o20100: "BAU",
    0o21600: "BNA",
    0o20701: "RPE",
    0o21001: "RPM",
    0o20301: "RPL",
    0o21401: "RPR",
    0o21601: "RPA",
    0o21501: "RPI",
    0o20001: "STO",
    0o20010: "ST1",
    0o20020: "ST2",
    0o20030: "ST3",
    0o20040: "WTG",
    0o20041: "FST",
    0o21641: "RWT",
    0o30000: "NOP",
    # class 4
    0o40000: "TSR",
    0o40001: "SB1",
    0o40002: "SB2",
    0o40003: "SB3",
    0o40004: "SB4",
    0o40005: "SB5",
    0o40006: "SB6",
    0o40007: "SPF",
    0o41000: "ACC",
    0o41001: "AB1",
    0o41002: "AB2",
    0o41003: "AB3",
    0o41004: "AB4",
    0o41005: "AB5",
    0o41006: "AB6",
    0o41007: "APF",
    0o42000: "SLN",
    0o42001: "ILN",
    0o42002: "MLN",
    0o42003: "TLN",
    0o42004: "SLF",
    0o42005: "ILF",
    0o42006: "MLF",
    0o42007: "TLF",
    0o43005: "STX",
    0o43006: "STT",
    0o43007: "SFT",
    0o44000: "DMR",
    0o44010: "DML",
    0o45010: "LUR",
    0o45020: "LUL",
    0o45001: "LRR",
    0o45002: "LRL",
    0o45015: "LRS",
    0o45062: "LLS",
    0o45055: "CRR",
    0o45066: "CRL",
    0o46000: "BCT",
    0o47000: "TFU",
    # class 5
    0o50100: "CPL",
    0o54000: "XUR",
    0o50410: "LDU",
    0o50400: "LDR",
    0o50440: "LT4",
    0o50450: "LT5",
    0o50460: "LT6",
    0o50470: "LT7",
    0o53000: "SUR",
    0o50010: "ORU",
    0o50314: "AND",
    0o50020: "XTR",
    0o53220: "SYD",
    0o53120: "SYS",
    # class 6
    0o60000: "RTR",
    0o60100: "RHX",
    0o60400: "PHX",
    0o60500: "PH7",
    0o60600: "PTR",
    0o60700: "TYP",
    0o61110: "PRN",
    0o61210: "PRA",
    0o61310: "PRO",
    0o61010: "SPA",
    0o61020: "SP2",
    0o61030: "SP3",
    0o61040: "SP4",
    0o61050: "SP5",
    0o61060: "SP6",
    0o61070: "PAG",
    0o61000: "DLY",
    0o67000: "PLT",
    0o67700: "ADV",
    # class 7
    0o71100: "WAT",
    0o72110: "MCN",
    0o72364: "ACN",
}

# Classes whose OP4 low bits are a store option ("+" / "+2" / "+3").
STORE_CLASSES = {1, 2, 5, 6, 7}

AUX_FORMS = {
    0: "U→{a}",
    1: "R→{a}",
    2: "{b}+1",
    3: "{b}+X",
    4: "U→{b}",
    5: "R→{b}",
    6: "{b}-1",
    7: "I→{b}",
}


def setu_text(f: Fields) -> str:
    """Return the SETU field in assembler notation."""
    if f.setu == 0o01:
        return ""
    if f.setu == 0o20:
        return "I"
    if f.setu == 0o30:
        return "-I"
    name = (B_NAMES if f.setu_if & 4 else A_NAMES)[f.setu_f]
    absval = f.setu_if & 2
    neg = f.setu_if & 1
    if absval:
        name = f"|{name}|"
    return f"-{name}" if neg else name


def aux_text(f: Fields) -> str:
    """Return the AUX field in assembler notation."""
    if f.aux == 0:
        return ""
    if f.aux == 0o10:
        return "R→Z"
    return AUX_FORMS[f.aux_of].format(a=A_NAMES[f.aux_f], b=B_NAMES[f.aux_f])


def class0_text(f: Fields) -> str:
    """Return a Class 0 (test and transfer) operation mnemonic."""
    transfer = CLASS0_TRANSFER[f.op1 & 3]
    tests = []
    if f.op2 not in (0, 4):
        tests.append(CLASS0_G1[f.op2])
    if f.op3:
        tests.append(CLASS0_G2[f.op3])
    if f.op4:
        tests.append(CLASS0_G3[f.op4])
    if not tests:
        return transfer if not f.op1 & 4 else f"IF(ALL){transfer}"
    all_ = bool(f.op1 & 4)
    # Compound mnemonics from group IV.
    joined = None
    if not all_ and f.op2 == 1 and f.op3 == 1:
        joined = ["POS", *tests[2:]]
    elif not all_ and f.op2 == 5 and f.op3 == 1:
        joined = ["NEG", *tests[2:]]
    elif all_ and f.op2 == 1 and f.op3 == 5:
        joined = ["PNZ", *tests[2:]]
    elif all_ and f.op2 == 5 and f.op3 == 5:
        joined = ["NNZ", *tests[2:]]
    if joined is not None:
        tests = joined
    sep = "×" if all_ and len(tests) > 1 else "+"
    return f"IF({sep.join(tests)}){transfer}"


def op_text(f: Fields) -> str:
    """Return the operation mnemonic, with store and other options."""
    if f.cls == 0:
        return class0_text(f)
    op = f.op
    if op in SIMPLE_OPS:
        return SIMPLE_OPS[op]
    if f.cls in STORE_CLASSES:
        store = f.op4 & 3
        base = op & ~3
        if f.cls == 5 and f.op4 & 4:
            base_c = op & ~7
            if base_c in SIMPLE_OPS:
                return "-" + SIMPLE_OPS[base_c] + _store_suffix(store)
        if base in SIMPLE_OPS and store:
            return SIMPLE_OPS[base] + _store_suffix(store)
    if f.cls == 4 and f.op3 & 2 and (op & ~0o20) in SIMPLE_OPS:
        return SIMPLE_OPS[op & ~0o20] + ",ERM"
    if (
        f.cls == 5
        and f.op1 == 0
        and f.op2 in (4, 5)
        and f.op3 in (0, 1, 4, 5, 6, 7)
    ):
        name = {0: "LDR", 1: "LDU"}.get(f.op3, f"LT{f.op3}")
        name += ",STF" if f.op2 & 1 else ""
        return name + (_store_suffix(f.op4 & 3) if f.op4 & 3 else "")
    return f"{op:05o}"


def _store_suffix(store: int) -> str:
    return {0: "", 1: "→", 2: "+2", 3: "+3"}[store]


def addr_text(f: Fields) -> str:
    """Return the address with its modifiers (``@`` immediate etc.)."""
    parts = []
    m = f.m
    immediate = bool(f.im & 4)
    if f.bm == 0 and not immediate and m in SPECIAL_NAMES:
        base = SPECIAL_NAMES[m]
    elif f.bm == 0 and not immediate and m < 8:
        base = A_NAMES[m]
    elif f.bm and m == 0:
        base = ""
    elif m >= 0o77000 and (f.bm or immediate):  # small negative offsets
        base = f"-{oc_to_int(m, 15) * -1:o}"
    else:
        base = f"{m:o}"
    if base:
        parts.append(base)
    for bit, name in zip(range(7, -1, -1), BM_ORDER, strict=True):
        if f.bm >> bit & 1:
            parts.append(name)
    text = "+".join(parts).replace("+-", "-")
    if f.ia:
        text = "*" + text
    if f.im & 4:
        text = "@" + text
    if f.im & 2:
        text = f"|{text}|"
    if f.im & 1:
        text = "-" + text
    return text


def disassemble(word: int) -> str:
    """Return one order word in assembler notation."""
    f = decode(word)
    setu = setu_text(f)
    op = op_text(f)
    addr = addr_text(f)
    aux = aux_text(f)
    operand = addr + (f", {aux}" if aux else "")
    return " ".join(p for p in (setu, op, operand) if p)

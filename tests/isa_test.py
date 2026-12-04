"""Disassembly of the examples in BMO section VIII and of listing words."""

import pytest

from r1_emulator.isa import decode, disassemble, encode
from r1_emulator.word import from_octal, to_octal

# (octal word, expected text).  The manual's own symbolic form is noted where
# it differs only in notation.
CASES = [
    ("01 03030 00 4000 30002", "IF(SLN)JMP @30002"),
    ("01 00000 00 4000 55555", "HTR @55555"),
    ("04 02110 21 0002 01000", "T4 IF(POS)SKP 1000+B1, B1+1"),
    ("01 05552 00 4000 00134", "IF(NNZ×TG2)TRA @134"),
    ("06 10401 00 0000 03742", "T6 FAD→ 3742"),
    ("41 13300 53 4004 00000", "B1 IDV @B2, R→B3"),
    ("01 21700 07 0040 00032", "CLA 32+B5, U→T7"),
    ("44 21641 00 0000 05120", "B4 RWT 5120"),  # manual: RPA,WTG
    ("46 40006 45 4000 00001", "B6 SB6 @1, U→B5"),
    ("15 42002 05 4000 20000", "-T5 MLN @20000, U→T5"),
    ("04 43005 02 4000 77774", "T4 STX @-3, U→R"),
    ("07 44000 07 4000 00001", "T7 DMR @1, U→T7"),
    ("04 45066 51 4000 00005", "T4 CRL @5, R→B1"),
    ("05 50314 00 0000 00061", "T5 AND 61"),
    ("00 60001 00 4002 00100", "Z RTR→ @100+B1"),
    # TREE listing, 12/09/66
    ("04 00000 07 4001 00000", "T4 HTR @CC, U→T7"),
    ("01 53221 61 0000 00002", "SYD→ R, B1-1"),
    ("41 05150 00 4001 77775", "B1 IF(PNZ)TRA @-2+CC"),
    # The listing writes "I LUL B3": LUL sets IM bit 1 itself, so the @ is
    # optional in source.  The disassembler always shows it.
    ("20 45020 00 4010 00000", "I LUL @B3"),
    ("01 50011 00 0000 00004", "ORU→ T4"),
    # Program 260 listing, 9/25/65
    ("00 50540 42 0000 00261", "Z LT4,STF 261, U→B2"),
    ("20 40022 41 4000 10000", "I SB2,ERM @10000, U→B1"),
    ("01 21701 61 4400 00261", "CLA→ @*261, B1-1"),
]


@pytest.mark.parametrize(("octal", "text"), CASES)
def test_disassemble(octal: str, text: str) -> None:
    assert disassemble(from_octal(octal)) == text


def test_octal_round_trip() -> None:
    for octal, _ in CASES:
        assert to_octal(from_octal(octal)) == octal


def test_encode_matches_decode() -> None:
    for octal, _ in CASES:
        w = from_octal(octal)
        f = decode(w)
        assert (
            encode(
                setu=f.setu,
                op=f.op,
                aux=f.aux,
                im=f.im,
                ia=f.ia,
                bm=f.bm,
                m=f.m,
            )
            == w
        )

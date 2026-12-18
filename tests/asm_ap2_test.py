"""Tests for AP2 mode of the assembler (AL p.5-9, SP64 p.65-70)."""

from __future__ import annotations

from pathlib import Path

import pytest

from r1_emulator.asm import (
    AssemblyError,
    ap2_line,
    ap2_name,
    assemble,
    is_operation,
    name_word,
)
from r1_emulator.cli import main
from r1_emulator.word import to_octal

# SP64 p.70: equivalent AP1 and AP2 ADDR+MOD fields
EQUIVALENT = [
    ("COMM+10", "COMM+8"),
    ("COMM+10", "COMM++10"),
    ("-|A+B1-d12|", "-|A+B1-12|"),
    ("-|A+B1-d12|", "-|A+B1-+14|"),
    ("@*ZETA", "#*ZETA"),
    ("d48", "48"),
    ("-@d122+B1", "-#122+B1"),
    ("B4+B5", "B4+B5"),
    ("00500", "+00500"),
    ("d2.009027", "2.009027"),
    ("777700000", "+777700000"),
    ("30", "24"),
]

TAIL = "COMM BSS 1\nA BSS 1\nZETA BSS 1\n"
# The same three labels as one-word AP2 orders.
AP2_TAIL = "COMM CLA Z\nA CLA Z\nZETA CLA Z\n"


@pytest.mark.parametrize(("ap1", "ap2"), EQUIVALENT)
def test_ap2_address_fields_match_ap1(ap1: str, ap2: str) -> None:
    want = assemble(f" ORG\n CLA {ap1}\n{TAIL} END\n").words[1]
    got = assemble(f" CLA {ap2}\n{AP2_TAIL}", ap2=True).words[1]
    assert to_octal(got) == to_octal(want)


@pytest.mark.parametrize(
    ("name", "ap1"),
    [
        ("m", ".M"),
        ("Man", "M.AN"),
        ("HALFPI", "HALFP"),
        ("VPRIME", "VPRIM"),
        ("DDxy", "DD.XY"),
        ("Dog3", "D.OG3"),
        ("Comm", "C.OMM"),
        ("P2", "P2."),
        ("COMM", "COMM"),
        ("ML", "ML."),
        ("FT", "FT."),
    ],
)
def test_ap2_name(name: str, ap1: str) -> None:
    assert ap2_name(name) == ap1


def test_ap2_line_sense_light_orders() -> None:
    line = ap2_line("ARND        SLN     +40000")
    prog = assemble(f" ORG\n{line}\n END\n")
    assert to_octal(prog.words[1]) == "01 42000 00 4000 40000"


def test_ap2_line_lower_case_names() -> None:
    assert ".J" in ap2_line(" CLA j")
    assert ap2_line(" CLA Z,U->T4") == " CLA Z,U->T4"


def test_ap2_line_keeps_label_in_column_one() -> None:
    assert ap2_line("Loop CLA j").startswith("L.OOP ")
    assert ap2_line(" CLA j").startswith(" ")


def test_is_operation() -> None:
    for token in ("CLA", "SLN", "IF(SL)TRA", "+45061"):
        assert is_operation(token)
    assert is_operation("QSR", {"QSR"})
    for token in ("REM", "PRINT", "DPROD", "QSR"):
        assert not is_operation(token)


def test_name_word_matches_ref() -> None:
    prog = assemble(" ORG\n REF INT\n END\n")
    assert name_word("INT") == prog.words[0]
    assert name_word("VV", star=True) & 1 << 23
    assert not name_word("VV") & 1 << 23


def test_ap2_opcode_from_let() -> None:
    prog = assemble(" LET QSR=+45061\n QSR #15\n", ap2=True)
    word = prog.words[1]
    assert to_octal(word).split()[1] == "45061"
    assert word & 0o77777 == 0o17


def test_ap2_rejects_pseudo_orders() -> None:
    with pytest.raises(AssemblyError, match="AP2"):
        assemble(" BSS 3\n", ap2=True)


def test_ap1_names_with_dot_and_arrow() -> None:
    prog = assemble(
        " ORG\n←FOR1 CLA .J\n TRA ←FOR1\n.J BSS 1\nP2. BSS 1\n END\n"
    )
    # Word 2 is TRA to word 1, CC-relative: 1 - (2 + 1) = -2.
    assert prog.words[2] & 0o77777 == 0o77775
    assert prog.words[1] & 0o77777 == 1  # .J at word 3: 3 - (1 + 1)


def test_cli_asm_ap2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    text = " LET QSR=+45061\n QSR #15\n CLA j\nj CLA Z\n"
    (tmp_path / "x.ap2").write_text(text)
    (tmp_path / "x.txt").write_text(text)
    assert main(["asm", str(tmp_path / "x.ap2")]) == 0
    first = capsys.readouterr().out
    assert main(["asm", "--ap2", str(tmp_path / "x.txt")]) == 0
    assert capsys.readouterr().out == first
    assert first


def test_ap2_let_name_with_lower_case_is_an_opcode() -> None:
    assert is_operation("Qsr", {"Qsr": 0o45061})
    assert ap2_line(" Qsr #15", opcodes={"Qsr": 0o45061}) == " Q.SR @d15"
    prog = assemble(" LET Qsr=+45061\n Qsr #15\n", ap2=True)
    assert to_octal(prog.words[1]).split()[1] == "45061"


def test_ap2_aux_numbers_are_decimal_unless_plus() -> None:
    assert ap2_line(" CLA Z,10") == " CLA Z,12"
    assert ap2_line(" CLA Z,+10") == " CLA Z,10"
    assert ap2_line(" CLA Z,B1+X") == " CLA Z,B1+X"

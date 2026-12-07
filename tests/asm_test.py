"""Tests for the AP1 assembler."""

from __future__ import annotations

from pathlib import Path

import pytest

from r1_emulator import octfile
from r1_emulator.asm import AssemblyError, assemble
from r1_emulator.cli import main
from r1_emulator.cpu import Halt, Machine
from r1_emulator.word import float_word, from_octal, int_to_word, to_octal

PROGRAMS = Path(__file__).parent.parent / "programs"
# Sources with a transcribed listing to compare against (*237 has none).
SOURCES = sorted(
    p for p in PROGRAMS.glob("*.ap1") if p.with_suffix(".oct").exists()
)


def word(text: str) -> int:
    return from_octal(text)


def one(line: str, *, org: str = "ORG 100") -> str:
    """Assemble one order in an absolute program; return its octal."""
    prog = assemble(f" {org}\n{line}\n END\n")
    return to_octal(prog.words[0o100])


def rel(source: str) -> dict[int, str]:
    """Assemble a relocatable program; return its words in octal."""
    prog = assemble(" ORG\n" + source + " END\n")
    return {a: to_octal(w) for a, w in prog.words.items()}


# --- the transcribed listings ------------------------------------------------


@pytest.mark.parametrize("path", SOURCES, ids=lambda p: p.stem)
def test_reassembles_listing(path: Path) -> None:
    """Each source reassembles to its transcribed octal, word for word."""
    want = octfile.load(path.with_suffix(".oct"))
    got = assemble(path.read_text()).words
    assert {a: to_octal(w) for a, w in got.items()} == {
        a: to_octal(w) for a, w in want.items()
    }


def test_corpus_size() -> None:
    assert len(SOURCES) >= 20


# --- fields ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("setu", "code"),
    [
        ("", "01"),
        ("Z", "00"),
        ("T7", "07"),
        ("-Z", "10"),
        ("-T6", "16"),
        ("|T5|", "25"),
        ("-|Z|", "30"),
        ("I", "20"),
        ("-I", "30"),
        ("B1", "41"),
        ("PF", "47"),
        ("-B5", "55"),
        ("|B2|", "62"),
        ("-|B3|", "73"),
        ("77", "77"),
        ("*T4", "04"),
    ],
)
def test_setu(setu: str, code: str) -> None:
    assert one(f"     {setu} CLA X").startswith(code + " ")


@pytest.mark.parametrize(
    ("aux", "code"),
    [
        ("U->T4", "04"),
        ("U→R", "02"),
        ("R->T5", "15"),
        ("R->Z", "10"),
        ("U->B3", "43"),
        ("R->B2", "52"),
        ("I->B5", "75"),
        ("B1+1", "21"),
        ("CC+1", "20"),
        ("B1-1", "61"),
        ("B4+X", "34"),
        ("37", "37"),
    ],
)
def test_aux(aux: str, code: str) -> None:
    assert one(f"     CLA 5,{aux}")[9:11] == code


@pytest.mark.parametrize(
    ("addr", "fields"),
    [
        ("5", "0000 00005"),
        ("@5", "4000 00005"),
        ("*5", "0400 00005"),
        ("@*5", "4400 00005"),
        ("-5", "1000 00005"),
        ("|5|", "2000 00005"),
        ("-|5|", "3000 00005"),
        ("-@B2", "5004 00000"),
        ("@Z-2", "4000 77775"),
        ("@B4+77760", "4020 77760"),
        ("B2+B3+1", "0014 00001"),
        ("@PF-1", "4200 77776"),
        ("CC+1", "0001 00001"),
        ("T6", "0000 00006"),
        ("X", "0000 77775"),
        ("SL", "0000 77770"),
        ("d15", "0000 00017"),
        ("d32767", "0000 77777"),
        ("(FWA)+B1+B2", "0006 00000"),
        ("Z", "0000 00000"),
        ("", "0000 00000"),
    ],
)
def test_address(addr: str, fields: str) -> None:
    assert one(f"     CLA {addr}")[12:] == fields


@pytest.mark.parametrize(
    ("op", "code", "im"),
    [
        ("CLA", "21700", "0"),
        ("STO", "20001", "4"),
        ("20001", "20001", "0"),
        ("FAD+60", "10460", "0"),
        ("IDV+20", "13320", "0"),
        ("ORU->", "50011", "0"),
        ("ORU→", "50011", "0"),
        ("ADD+2", "10002", "0"),
        ("-AND", "50314", "0"),
        ("-ORU->", "50015", "0"),
        ("CLA,ST1->", "21711", "0"),
        ("STO,ST3", "20031", "4"),
        ("SB1,ERM", "40021", "4"),
        ("ERM,SB6", "40026", "4"),
        ("LT5,STF", "50550", "0"),
        ("BAU,DBL", "20104", "0"),
        ("TSR", "40000", "4"),
        ("SLN", "42000", "4"),
        ("PRN", "61110", "4"),
        ("RD2", "65200", "4"),
        ("RWZ", "66001", "0"),
        ("IF(NEG)TRA", "01510", "4"),
        ("IF(NNZ)SKP", "06550", "0"),
        ("IF(NNZ)TRA", "05550", "4"),
        ("IF(POS)JMP", "03110", "0"),
        ("IF(PNZ)SKP", "06150", "0"),
        ("IF(SLN)SKP", "02030", "4"),
        ("IF(TG1)TRA", "01001", "4"),
        ("IF(NULxNTG)SKP", "06044", "0"),
        ("IF(ZER+TG2)HTR", "00012", "4"),
        ("IF(NUL,NTG)TRA", "01044", "4"),
    ],
)
def test_operation(op: str, code: str, im: str) -> None:
    octal = one(f"     {op} 5")
    assert octal[3:8] == code
    assert octal[12] == im


@pytest.mark.parametrize(
    ("op", "code"),
    [
        ("SMZ,MTU+40", "66340"),
        ("SMZ,MTU", "66300"),
        ("MTU,SMZ,BCK", "66340"),
        ("SMZ,BCK,MTU", "66340"),
        ("RDZ,MTU", "65300"),
    ],
)
def test_op_combined_with_equ_symbol(op: str, code: str) -> None:
    # The MT System programs name the tape unit with MTU EQU 300.
    octal = one(f"MTU EQU 300\n {op} @377")
    assert octal[3:8] == code


def test_op_symbol_must_be_combined_and_absolute() -> None:
    with pytest.raises(AssemblyError, match="unknown MTU"):
        one("MTU EQU 300\n MTU @377")
    with pytest.raises(AssemblyError, match="unknown L"):
        assemble(" ORG\nL    CLA  5\n     SMZ,L  @377\n END\n")


def test_tag() -> None:
    prog = assemble(" ORG 100\n CLA 5 TG2\n END\n")
    assert prog.tags == {0o100: 2}


# --- relocatable programs ----------------------------------------------------


def test_relocatable_references_are_cc_relative() -> None:
    words = rel(
        "A    CLA  B\n"  # 1: B is 3, so CC+1
        "     TRA  A\n"  # 2: A is 1, so CC-2
        "B    OCT  7\n"
        "     TSR  *136\n"  # numbers stay absolute
    )
    assert words[1] == "01 21700 00 0001 00001"
    assert words[2] == "01 01000 00 4001 77775"
    assert words[3] == "00 00000 00 0000 00007"
    assert words[4] == "01 40000 00 4400 00136"


def test_spirel_org_names_the_codeword() -> None:
    prog = assemble("236 ORG\n TRA @PF\n END\n")
    assert prog.relocatable
    assert prog.name == "236"
    assert prog.block() == [word("01 01000 00 4200 00000")]


def test_absolute_program() -> None:
    prog = assemble(" ORG 200\nA CLA B\n TRA A\nB OCT 1\n END\n")
    assert not prog.relocatable
    assert to_octal(prog.words[0o200]) == "01 21700 00 0000 00202"
    assert to_octal(prog.words[0o201]) == "01 01000 00 4000 00200"


def test_absolute_locn_sets_the_location() -> None:
    prog = assemble(" ORG 200\n CLA 1\n300 CLA 2\n END\n")
    assert sorted(prog.words) == [0o200, 0o300]


# --- literals and the pool ---------------------------------------------------


def test_literals_are_pooled_and_shared() -> None:
    words = rel(
        "     FAD  d1.0\n"
        "     FSB  d0.5\n"
        "     VDF  @d1.0\n"  # @ is ignored with a literal
        "     AND  777700000\n"
        "     ADD  d100000\n"
        "     CLA  -d0.5\n"
    )
    assert words[1] == "01 10400 00 0001 00005"  # 1.0 at 7
    assert words[2] == "01 10500 00 0001 00005"  # 0.5 at 10
    assert words[3] == "01 16700 00 0001 00003"
    assert words[4] == "01 50314 00 0001 00004"  # 777700000 at 11
    assert words[5] == "01 10000 00 0001 00004"  # 100000 at 12
    assert words[6] == "01 21700 00 1001 00001"  # -0.5: negated, at 10
    assert word(words[7]) == float_word(1.0)
    assert word(words[8]) == float_word(0.5)
    assert word(words[9]) == 0o777700000
    assert word(words[10]) == int_to_word(100000)
    assert len(words) == 10


def test_undefined_symbols_get_a_blank_word() -> None:
    prog = assemble(" ORG 100\n STO TEMP\n CLA TEMP\n END\n")
    assert to_octal(prog.words[0o100]) == "01 20001 00 4000 00102"
    assert to_octal(prog.words[0o101]) == "01 21700 00 0000 00102"
    assert prog.words[0o102] == 0
    assert "TEMP" in prog.pool[0o102]


# --- pseudo-orders -----------------------------------------------------------


def test_equ() -> None:
    prog = assemble(
        " ORG 100\n"
        "PM   EQU 300\n"
        "PM2  EQU PM+2\n"
        "MYOP EQU 61110\n"
        "     STO PM2\n"
        "     MYOP PM\n"
        " END\n"
    )
    assert to_octal(prog.words[0o100]) == "01 20001 00 4000 00302"
    assert to_octal(prog.words[0o101]) == "01 61110 00 0000 00300"


def test_bss_bes() -> None:
    prog = assemble(" ORG 100\nA BSS 3\nB BES 2\n CLA A\n CLA B\n END\n")
    assert to_octal(prog.words[0o105]) == "01 21700 00 0000 00100"
    assert to_octal(prog.words[0o106]) == "01 21700 00 0000 00104"
    assert all(prog.words[a] == 0 for a in range(0o100, 0o105))


def test_dec_and_oct() -> None:
    prog = assemble(
        " ORG 100\n"
        " DEC 5,-5,0.5,-2.0\n"
        " OCT 17,060000000000000000,-3\n"
        " HDC ff\n"
        " END\n"
    )
    w = [prog.words[a] for a in range(0o100, 0o110)]
    assert w[:4] == [
        int_to_word(5),
        int_to_word(-5),
        float_word(0.5),
        float_word(-2.0),
    ]
    assert w[4:] == [0o17, 0o060000000000000000, int_to_word(-3), 0xFF]


def test_oct_z_is_a_zero_word() -> None:
    # MT System MAIN begins with "OCT Z".
    prog = assemble(" ORG 100\n OCT Z\n OCT 7\n END\n")
    assert [prog.words[0o100], prog.words[0o101]] == [0, 7]


def test_bcd_and_rem() -> None:
    prog = assemble(" ORG 100\n REM ignored\n BCD AB 12\n END\n")
    assert list(prog.words) == [0o100]
    # A B blank 1 2, then blanks (code 25) to nine characters.
    assert f"{prog.words[0o100]:018o}" == "404125010225252525"


def test_ref_words_precede_the_program() -> None:
    prog = assemble(
        "SUB ORG\nSQ REF SQRT\nV REF *VEC\n TSR *SQ\n CLA *V\n END\n"
    )
    assert sorted(prog.words) == [-1, 0, 1, 2]
    assert f"{prog.words[-1]:018o}"[:10] == "6260616325"  # SQRT, blank
    assert prog.words[0] >> 23 & 1  # VEC is indirect
    assert to_octal(prog.words[1]) == "01 40000 00 4401 77774"  # -1 - 2
    assert to_octal(prog.words[2]) == "01 21700 00 0401 77774"  # 0 - 3


def test_macro() -> None:
    source = (
        " ORG 100\n"
        "SUM  MACRO ADONE+ADTWO->TOTAL,AUX\n"
        "     CLA   ADONE\n"
        "     FAD   ADTWO,AUX\n"
        "     STO   TOTAL\n"
        "     MEND\n"
        "FIRST SUM  ALPHA,B6+1,GAMMA,U->T4\n"
        "     SUM   ALPHA,BETA,GAMMA,U->R\n"
        "ALPHA OCT  1\n"
        "BETA  OCT  2\n"
        "GAMMA OCT  0\n"
        "     TRA   FIRST\n"
        " END\n"
    )
    prog = assemble(source)
    got = [to_octal(prog.words[a]) for a in range(0o100, 0o106)]
    assert got == [
        "01 21700 00 0000 00106",
        "01 10400 04 0100 00001",
        "01 20001 00 4000 00110",
        "01 21700 00 0000 00106",
        "01 10400 02 0000 00107",
        "01 20001 00 4000 00110",
    ]
    assert to_octal(prog.words[0o111]) == "01 01000 00 4000 00100"


def test_macro_local_labels_are_local() -> None:
    source = (
        " ORG 100\n"
        "WAIT MACRO N\n"
        "     SB1   N\n"
        "LOOP B1    IF(NZE)TRA LOOP,B1-1\n"
        "     MEND\n"
        "     WAIT  3\n"
        "     WAIT  5\n"
        " END\n"
    )
    prog = assemble(source)
    assert to_octal(prog.words[0o101]) == "41 01050 61 4000 00101"
    assert to_octal(prog.words[0o103]) == "41 01050 61 4000 00103"


# --- errors ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("source", "fld"),
    [
        (" ORG 100\n CLA 5,Q->T4\n", "AUX"),
        (" ORG 100\n XYZ 5\n", "OPN"),
        (" ORG 100\n IF(FOO)TRA 5\n", "OPN"),
        (" ORG 100\n -CLA 5\n", "OPN"),
        (" ORG 100\nA CLA 5\nA CLA 6\n", "LOCN"),
        (" ORG 100\n CLA 5+?\n", "ADDR"),
        (" ORG 100\n CLA 100000+B1\n", "ADDR"),
        (" ORG 100\nX EQU Y\n", "ADDR"),
        (" ORG\n CLA 5\n ORG 100\n", "OPN"),
        (" ORG\n100 CLA 5\n", "LOCN"),
        (" ORG 100\nM MACRO A\n CLA A\n", "OPN"),
        (" ORG 100\n FLX ABC\n", "OPN"),
    ],
)
def test_errors(source: str, fld: str) -> None:
    with pytest.raises(AssemblyError) as info:
        assemble(source)
    assert info.value.field == fld
    assert f"ERROR IN {fld} AT LINE" in str(info.value)


# --- running assembled code --------------------------------------------------


def test_assembled_program_runs() -> None:
    """Sum 1..10 in a loop and halt."""
    prog = assemble(
        " ORG 100\n"
        "START Z   SB1  d10\n"
        "     Z    CLA  Z,U->T4\n"
        "LOOP B1   ADD  T4,U->T4\n"
        "     B1   IF(NZE)TRA LOOP,B1-1\n"  # B1-1 runs after the test
        "     T4   HTR  START\n"
        " END\n"
    )
    m = Machine()
    for addr, w in prog.words.items():
        m.mem[addr] = w
    m.start(0o100)
    assert m.run(1000) is Halt.HTR
    assert m.a[4] == int_to_word(55)


# --- command line ------------------------------------------------------------


def test_cli_asm_writes_a_listing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "tree.oct"
    assert main(["asm", str(PROGRAMS / "tree.ap1"), "-o", str(out)]) == 0
    assert octfile.load(out) == octfile.load(PROGRAMS / "tree.oct")
    assert main(["asm", "--symbols", str(PROGRAMS / "tree.ap1")]) == 0
    text = capsys.readouterr().out
    assert "100  04 00000 07 4001 00000  ; START" in text
    assert "WMASK    00126  absolute" in text


def test_cli_asm_reports_errors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = tmp_path / "bad.ap1"
    src.write_text(" ORG 100\n XYZ 5\n END\n")
    assert main(["asm", str(src)]) == 1
    assert "ERROR IN OPN AT LINE 2" in capsys.readouterr().err

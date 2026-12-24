"""INVERT, the 1967 complex matrix inverse (1967 p.75-81).

`1967-invert.genie` is the program as printed (p.77-78) and
`1967-invert-driver.genie` our driver, RUNIN (`1967-drivers.md`).  The
manual gives no data or printout (planner's call 22): the reference is a
line-by-line Python replica of the program (`invert_reference`), and the
result is also checked as an inverse, M·MI = I.  The compiled program is
compared with the listing's reference words, frame and END (p.79-80);
its internal storage is not (planner's call 96).
"""

from __future__ import annotations

import math
import shutil
from pathlib import Path

import pytest

from r1_emulator.asm import name_word
from r1_emulator.cli import main
from r1_emulator.cpu import Halt
from r1_emulator.genie.complexes import complex_rows
from r1_emulator.genie.library import Shape
from r1_emulator.genie.run import RunResult, run_1967
from r1_emulator.genie.runtime67 import format_print_1967
from r1_emulator.spirel import Spirel1968
from r1_emulator.word import float_word

from .support.genie import (
    assert_printout,
    compile67,
    invert_reference,
    prefix_name,
    program,
)

PROGRAMS = Path(__file__).parents[1] / "programs" / "genie"
DITTO = "←←←←←"  # ditto as the printer spells it (1967 p.39)

# The data files' matrices (planner's call 99's form: the real part's
# matrix record, then the imaginary part's).
THREE = [
    [2 + 1j, 1 - 1j, 0.5j],
    [1 + 0j, 3 + 0j, 1 + 2j],
    [0.5 - 0.5j, 1j, 1 + 1j],
]
PIVOT = [[0j, 2 + 1j], [1 - 1j, 3 + 0j]]  # a zero first pivot


def run_invert(data: str) -> RunResult[Spirel1968]:
    """Compile INVERT and RUNIN and run RUNIN with DATA's file."""
    invert = compile67((PROGRAMS / "1967-invert.genie").read_text())
    driver = compile67((PROGRAMS / "1967-invert-driver.genie").read_text())
    return run_1967(
        [*invert.programs, *driver.programs],
        entry="RUNIN",
        data=(PROGRAMS / data).read_text(),
    )


def _part(values: list[list[complex]], *, imaginary: bool) -> list[list[int]]:
    # A part the replica leaves below 1e-11 is 0: the R1 gets the exact 0
    # of the pivot data's MI_(2,2), where Python's rounding leaves 6e-17.
    def word(z: complex) -> int:
        x = z.imag if imaginary else z.real
        return float_word(0.0 if abs(x) < 1e-11 else x)

    return [[word(z) for z in row] for row in values]


@pytest.mark.parametrize(
    ("data", "m"),
    [("1967-invert.data", THREE), ("1967-invert-pivot.data", PIVOT)],
)
def test_invert_runs(data: str, m: list[list[complex]]) -> None:
    result = run_invert(data)
    assert result.halt is Halt.HTR, result.detail
    assert result.detail == ""
    want = invert_reference(m)
    assert want is not None
    printout = format_print_1967(
        [
            ("MI", Shape.MATRIX, _part(want, imaginary=False)),
            (DITTO, Shape.MATRIX, _part(want, imaginary=True)),
        ]
    )
    # SL14 is off: DATA M monitors both of its items (1967 p.39; call 99).
    assert_printout(
        result.printer,
        ["DATA M", f"DATA {DITTO}", *printout],
        rel=1e-9,
        abs_tol=1e-11,
    )
    s = result.spirel
    vt = s.lookup("MI")
    assert vt is not None
    mi = complex_rows(s, vt)
    assert mi is not None
    n = len(m)
    for i in range(n):
        for j in range(n):
            z = sum(m[i][k] * mi[k][j] for k in range(n))
            assert abs(z - (i == j)) < 1e-9, (i, j, z)
    assert s.machine.b[6] == s.b6_start


def test_invert_singular() -> None:
    # Review Focus 5.  The second pivot's modulus is 0 (line 30), so
    # INVERT goes to BYE, prints MESS by SCRIBE (line 107) and ends with
    # no RESULT: CSTAR stays null.  RUNIN's `MI = INVERT(M)` is p.95's
    # complex store with the value already in CSTAR, so no CMCPY runs;
    # the template moves CSTAR's null codewords into MI, and the run goes
    # on to print MI's two empty items.  (Planner's call 107 expected
    # CMCPY's error line; p.95 calls CMCPY "only if A≠CSTAR".)
    assert invert_reference([[1 + 1j, 2 + 2j], [2 + 0j, 4 + 0j]]) is None
    result = run_invert("1967-invert-singular.data")
    assert result.halt is Halt.HTR, result.detail
    assert result.detail == ""
    assert result.printer == [
        "DATA M",
        f"DATA {DITTO}",
        "NO INVERSE DUE TO SINGULARITY",
        "MI",
        DITTO,
    ]
    s = result.spirel
    vt = s.lookup("MI")
    assert vt is not None
    assert (s.machine.mem[vt], s.machine.mem[vt + 1]) == (0, 0)
    assert s.machine.mem[0] == 0  # the template's RPAs through B2 = 0
    assert s.machine.b[6] == s.b6_start


# 1967 p.80's reference words, 77777 down to 77755: each name's word,
# with the * bit but for CMPLX and its ditto (planner's call 95: a
# complex external's ditto at its name's +1).
_P80_REFS = [  # (name, *)
    ("CROW", True),
    ("ROWW", True),
    ("VSPAC", True),
    ("COLL", True),
    (DITTO, True),  # 77773
    ("NEW", True),  # 77772
    ("CMSPA", True),
    ("CMCPY", True),
    (DITTO, True),
    ("A", True),
    (DITTO, True),
    ("CSTAR", True),
    ("MOD", True),
    (DITTO, False),
    ("CMPLX", False),
    ("CDIV", True),
    ("CMPY", True),
    ("CADD", True),
    ("SCRIB", True),
]


def test_invert_shape() -> None:
    cs = compile67((PROGRAMS / "1967-invert.genie").read_text())
    p = program(cs, "INVER")
    refs = list(reversed(p.prefix))
    assert [(prefix_name(w), w) for w in refs] == [
        (name, name_word(name, star=star)) for name, star in _P80_REFS
    ]
    assert len(p.prefix) == 0o77777 - 0o77755 + 1
    assert prefix_name(p.prefix[0o77772 - 0o77755]) == "NEW"
    assert prefix_name(p.prefix[0o77773 - 0o77755]) == DITTO
    # Word 1, the multi-parameter frame (p.79; Task 15): B is two words.
    assert p.words[0] == 0o10_01000_02_4400_00136
    lines = p.ap1.splitlines()
    # B at PF+0 and its ditto at PF+1 (p.80 "PARAMETERS AT PF +"):
    # ROW(B) pushes both (line 10), and A = B copies from PF (line 14).
    k = lines.index(" CLA+2 PF,B6+1  ; line 7")
    assert lines[k : k + 3] == [
        " CLA+2 PF,B6+1  ; line 7",
        " CLA+2 PF+d1,B6+1",
        " TSR *CROW",
    ]
    assert " CLA PF,U->B2  ; line 11" in lines
    # END (p.80 words 553-555; planner's call 108): SB6 @0.
    assert p.words[p.end - 1 : p.end + 2] == (
        0o01_01000_00_4400_00137,
        0o01_40006_00_4000_00000,
        0o07_01000_00_4200_00000,
    )


def test_invert_cli(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Copied, so that the .ap1 and .oct files land in TMP_PATH.
    invert, driver, data = (
        Path(shutil.copy(PROGRAMS / name, tmp_path))
        for name in (
            "1967-invert.genie",
            "1967-invert-driver.genie",
            "1967-invert.data",
        )
    )
    argv = ["genie", str(invert), str(driver), "--run", "--data", str(data)]
    assert main(argv) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[:3] == ["DATA M", f"DATA {DITTO}", "MI"]
    assert out[6] == DITTO
    assert len(out) == 10
    first = out[3].split()
    assert first[0] == "1,1"
    want = invert_reference(THREE)
    assert want is not None
    assert math.isclose(float(first[1]), want[0][0].real, rel_tol=1e-9)


def test_call_arguments_take_reference_words_first() -> None:
    # The rule that gives p.80's ROWW before VSPAC (line 11) gives
    # ADAMS's B before VSPAC (`EXECUTE VSPACE(B,7)`) and FIX after XE and
    # H (`R=FIX((XE-XX)/H)`), as p.73 lists them: B at 77777, VSPAC at
    # 77776, FIX at 77770.  (XE and H themselves come in the expression
    # walk's order, H first, where p.73 has XE at 77772 and H at 77771.)
    cs = compile67((PROGRAMS / "1967-example3.genie").read_text())
    refs = [prefix_name(w) for w in reversed(program(cs, "ADAMS").prefix)]
    assert refs[:3] == ["B", "VSPAC", "C"]
    assert refs[7] == "FIX"
    assert set(refs[5:7]) == {"XE", "H"}

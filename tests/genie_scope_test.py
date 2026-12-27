"""SCOPE, GENIE's oscilloscope plotter (102726235 p.48-62).

The transcription: ``programs/genie/scope.ap1`` assembles to the octal
that ships in ``r1_emulator/data``, word for word.  Loading: a run whose
programs call SCOPE gets it, with *120 and BINDC (planner's call 138).
"""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from r1_emulator import octfile
from r1_emulator.asm import assemble
from r1_emulator.cli import main
from r1_emulator.cpu import Halt
from r1_emulator.genie.bindc import BINDC
from r1_emulator.genie.run import RunResult, run_1964, run_1967
from r1_emulator.genie.scope import FIGDSP, GRAPH, calls_scope, load_scope
from r1_emulator.spirel import GenieSpirel1964, Spirel1968
from r1_emulator.word import to_octal

from .support.genie import compile64, compile67

if TYPE_CHECKING:
    from collections.abc import Callable

    from r1_emulator.genie.compiler import CompiledSet

SOURCE = Path(__file__).parent.parent / "programs" / "genie" / "scope.ap1"


def scope_octal() -> dict[int, int]:
    text = files("r1_emulator").joinpath("data/genie-scope.oct").read_text()
    return octfile.parse(text)


def figdsp_octal() -> dict[int, int]:
    data = files("r1_emulator").joinpath("data/spirel-120-figdsp.oct")
    return octfile.parse(data.read_text())


def test_source_reassembles_to_the_octal() -> None:
    want = scope_octal()
    got = assemble(SOURCE.read_text()).words
    assert {a: to_octal(w) for a, w in got.items()} == {
        a: to_octal(w) for a, w in want.items()
    }


def test_octal_is_the_listings_length() -> None:
    words = scope_octal()
    assert min(words) == 1
    assert max(words) == 0o575
    assert len(words) == 0o575


def test_known_words() -> None:
    """Words read from the octal pages (p.57-62)."""
    words = scope_octal()
    assert to_octal(words[1]) == "07 20001 10 4001 00021"  # T7 STO TSEV
    assert to_octal(words[0o24]) == "10 01000 02 4400 00136"  # GRAPH: SAVE
    assert to_octal(words[0o344]) == "00 00400 00 0000 00000"  # DELTA, 2**41
    assert to_octal(words[0o452]) == "77 37777 77 7777 77777"  # DONE
    assert to_octal(words[0o556]) == "45 01000 47 4200 00000"  # B5 TRA PF
    assert all(words[a] == 0 for a in range(0o557, 0o576))


# Loading (planner's call 138).  Y against its index, with axes and
# labels (A = Lx = Ly = 1, G = 1), so that *120 and BINDC run too.
CALLS_SCOPE = """\
    DEFINE
    VECTOR YV
    FUNCTION SCOPE
RUNSC(DUMMY).=SEQ
    DATA YV
    EXECUTE SCOPE(+1101,+1111,YV,3)
END
    DEFINE
LEAVE
"""
SCOPE_DATA = "5, -1.0, -0.5, 0.0, 0.5, 1.0\n"

# The same call, with the user's own SCOPE in the compile.
OWN_SCOPE = """\
    DEFINE
    FUNCTION SCOPE
SCOPE(W).=SEQ
    Q = W
END
RUNSC(DUMMY).=SEQ
    EXECUTE SCOPE(1.0)
END
    DEFINE
LEAVE
"""

NO_CALL = """\
    DEFINE
RUNSC(DUMMY).=SEQ
    Q = 1.0
END
    DEFINE
LEAVE
"""

COMPILERS = [
    pytest.param(compile64, id="1964"),
    pytest.param(compile67, id="1967"),
]


def run_genie(
    compile_text: Callable[[str], CompiledSet], text: str, data: str = ""
) -> RunResult[GenieSpirel1964] | RunResult[Spirel1968]:
    programs = compile_text(text).programs
    if compile_text is compile64:
        return run_1964(programs, data=data, entry="RUNSC")
    return run_1967(programs, data=data, entry="RUNSC")


@pytest.mark.parametrize("compile_text", COMPILERS)
def test_a_call_loads_scope_figdsp_and_bindc(
    compile_text: Callable[[str], CompiledSet],
) -> None:
    result = run_genie(compile_text, CALLS_SCOPE, SCOPE_DATA)
    assert result.halt is Halt.HTR, result.detail
    s = result.spirel
    mem = s.machine.mem
    vt = s.lookup("SCOPE")
    assert vt is not None
    assert mem[vt] == mem[GRAPH] != 0
    first, length = s.block(GRAPH)
    assert length == 0o575
    assert mem[first + 0o23] == scope_octal()[0o24]  # GRAPH: SAVE
    assert s.block(FIGDSP)[1] == max(figdsp_octal())
    assert BINDC in s.stand_ins
    assert {"scope-load", "bindc-form"} <= result.reconstructions
    points = [p for frame in s.machine.scope.frames() for p in frame]
    assert len(points) > 5  # the five data points, axes and labels


@pytest.mark.parametrize("layout", [GenieSpirel1964, Spirel1968])
def test_load_scope_places_the_blocks(
    layout: type[GenieSpirel1964 | Spirel1968],
) -> None:
    s = layout()
    programs = compile64(CALLS_SCOPE).programs
    assert load_scope(s, programs)
    mem = s.machine.mem
    for number, octal in ((GRAPH, scope_octal()), (FIGDSP, figdsp_octal())):
        first, length = s.block(number)
        assert length == max(octal)
        assert mem[first : first + length] == [
            octal.get(k, 0) for k in range(1, length + 1)
        ]
    vt = s.lookup("SCOPE")
    assert vt is not None
    assert mem[vt] == mem[GRAPH]
    assert s.reconstructions_used == {"scope-load"}
    assert not load_scope(layout(), compile64(NO_CALL).programs)


@pytest.mark.parametrize("compile_text", COMPILERS)
def test_no_call_loads_nothing(
    compile_text: Callable[[str], CompiledSet],
) -> None:
    result = run_genie(compile_text, NO_CALL)
    assert result.halt is Halt.HTR, result.detail
    s = result.spirel
    assert s.lookup("SCOPE") is None
    assert s.machine.mem[GRAPH] == s.machine.mem[FIGDSP] == 0
    assert BINDC not in s.stand_ins
    assert "scope-load" not in result.reconstructions


@pytest.mark.parametrize("compile_text", COMPILERS)
def test_the_users_scope_wins(
    compile_text: Callable[[str], CompiledSet],
) -> None:
    programs = compile_text(OWN_SCOPE).programs
    assert not calls_scope(programs)
    assert calls_scope([p for p in programs if p.name != "SCOPE"])
    result = run_genie(compile_text, OWN_SCOPE)
    assert result.halt is Halt.HTR, result.detail
    s = result.spirel
    assert s.machine.mem[GRAPH] == s.machine.mem[FIGDSP] == 0
    assert BINDC not in s.stand_ins
    assert "scope-load" not in result.reconstructions
    assert not any(s.machine.scope.frames())


def test_cli_notes_the_load(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "plot.genie"
    source.write_text(CALLS_SCOPE)
    data = tmp_path / "plot.data"
    data.write_text(SCOPE_DATA)
    args = ["genie", str(source), "--era", "1963", "--run", "--data"]
    assert main([*args, str(data)]) == 0
    err = capsys.readouterr().err.splitlines()
    assert "scope-load" in err[-1]
    assert "bindc-form" in err[-1]

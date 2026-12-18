"""Tests for the 1964 Genie SPIREL layout (`GenieSpirel1964`)."""

from __future__ import annotations

import importlib.resources
from pathlib import Path

import pytest

from r1_emulator.asm import assemble
from r1_emulator.cpu import Halt
from r1_emulator.devices import octal_word_frames
from r1_emulator.era import Era
from r1_emulator.spirel import (
    ACTIVATE_STEX,
    B6_LIST,
    EXECUTE_BY_NAME,
    GENIE_ACCUMULATOR,
    GENIE_FREE,
    SPIREL_ENTRY,
    STEX_PROGRAM,
    GenieSpirel1964,
    codeword,
    name_word,
    run_tape,
)

CR = 0o24


def program(source: str) -> list[int]:
    """Assemble a relocatable program; return its words from word 1."""
    return assemble(" ORG\n" + source + " END\n").block()


def test_layout() -> None:
    s = GenieSpirel1964()
    m = s.machine
    assert m.era == Era.Y1963
    assert s.block(0o113)[1] == s.block(0o122)[1] == 64
    assert m.mem[0o117] == 0
    assert m.b[6] == B6_LIST
    assert GENIE_ACCUMULATOR in range(0o200, 0o300)
    assert GENIE_FREE[0] == GENIE_ACCUMULATOR + 1
    assert STEX_PROGRAM == 0o154


def test_load_program_links_reference_words() -> None:
    s = GenieSpirel1964()
    m = s.machine
    words = [0, name_word("XS"), name_word("VV", star=True)]
    first = s.load_program("PA", words, refs=[(2, 2)])
    xs, vv = s.lookup("XS"), s.lookup("VV")
    assert xs is not None
    assert vv is not None
    assert m.mem[first + 1] == name_word("XS") | xs
    assert m.mem[first + 2] == name_word("VV", star=True) | vv
    assert m.mem[s.lookup("PA") or 0] == codeword(3, first)
    assert m.mem[0o117] == 3
    assert s.define("XS") == xs
    assert s.lookup("NOPE") is None


def test_fixed_codeword_address() -> None:
    s = GenieSpirel1964()
    first = s.load_program("PB", [0], fixed=0o265)
    assert s.machine.mem[0o265] == codeword(1, first)
    assert s.lookup("PB") is None
    assert s.machine.mem[0o117] == 0


def test_symbol_table_overflow() -> None:
    s = GenieSpirel1964()
    for k in range(64):
        s.define(f"N{k}")
    with pytest.raises(ValueError, match="more than 64 external names"):
        s.define("ONE MORE")


def test_stex_source_is_package_data() -> None:
    """The packaged STEX source is the transcription in programs/."""
    packaged = importlib.resources.files("r1_emulator") / "data"
    transcribed = Path(__file__).resolve().parents[1] / "programs"
    name = "spirel-154-stex.ap1"
    assert (packaged / name).read_bytes() == (transcribed / name).read_bytes()


def test_stex_is_loaded_from_the_package(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GenieSpirel1964 reads nothing from the repository's programs/."""
    real = Path.read_text

    def guarded(self: Path, *args: object, **kwargs: object) -> str:
        assert "programs" not in self.parts, f"read {self}"
        return real(self, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Path, "read_text", guarded)
    s = GenieSpirel1964()
    assert s.block(STEX_PROGRAM)[1] > 0


def test_execute_passes_parameters() -> None:
    s = GenieSpirel1964()
    m = s.machine
    cell = s.load_program(
        "ONE", program(" T7 STO CELL\n TRA @PF\nCELL OCT 0\n")
    )
    assert s.execute("ONE", [1234]) is Halt.HTR
    assert m.mem[cell + 2] == 1234
    s.load_program(
        "TWO",
        program(" CLA B6-2,U->T4\n CLA B6-1,U->T5\n SB6 B6-2\n TRA @PF\n"),
    )
    assert s.execute("TWO", [11, 22]) is Halt.HTR
    assert m.a[4:6] == [11, 22]
    assert m.b[6] == B6_LIST
    s.activate_stex()
    assert s.execute("TWO", [33, 44]) is Halt.HTR
    assert m.a[4:6] == [33, 44]
    assert m.b[6] == B6_LIST


def test_run_tape_frames() -> None:
    tape = run_tape("PA")
    assert tape[:19] == octal_word_frames(ACTIVATE_STEX)
    assert tape[19:38] == octal_word_frames(EXECUTE_BY_NAME)
    assert tape[38] == CR
    assert len(tape) == 44
    assert run_tape("PA", activate_stex=False) == tape[19:]


def test_run_tape_executes_by_name_and_stops() -> None:
    s = GenieSpirel1964()
    m = s.machine
    s.load_program("PA", program(" CLA @7,U->T5\n TRA @PF\n"))
    m.reader.mount(run_tape("PA"))
    m.start(SPIREL_ENTRY)
    assert m.run(100_000) is Halt.HTR
    assert m.a[5] == 7
    assert m.mem[0o135] == m.mem[0o154]
    assert m.halt_detail == ""


def test_run_tape_unknown_program() -> None:
    s = GenieSpirel1964()
    m = s.machine
    m.reader.mount(run_tape("NOPE"))
    m.start(SPIREL_ENTRY)
    assert m.run(100_000) is Halt.HANG
    assert "NOPE" in m.halt_detail


def test_take_after_stex_activation_raises() -> None:
    s = GenieSpirel1964()
    assert s.take(2) > 0
    s.activate_stex()
    with pytest.raises(RuntimeError):
        s.take(2)


def test_xcwd_prints_hexad_words() -> None:
    s = GenieSpirel1964()
    m = s.machine
    words = assemble(" ORG 1000\n BCD TEMPUS FUGIT\n END\n").words
    for addr, word in words.items():
        m.mem[addr] = word
    m.a[7] = 0o00002_4010_0000_01000
    assert s.call(0o126) is Halt.HTR
    assert m.printer.lines == ["TEMPUS FUGIT"]


def test_xcwd_other_control_words_still_raise() -> None:
    s = GenieSpirel1964()
    s.machine.a[7] = 0o00001_7777_0000_00000
    with pytest.raises(NotImplementedError):
        s.call(0o126)


def test_stex_reorganization_prints_through_xcwd() -> None:
    s = GenieSpirel1964()
    m = s.machine
    s.activate_stex()
    domain = m.mem[0o100] >> 39

    def stex(cw: int, length: int) -> int:
        m.b[1], m.b[2] = cw, length
        assert s.call(0o135) is Halt.HTR
        return m.b[1]

    n = domain - 200 - 1
    m.mem[0o241] = codeword(n, stex(0o241, n))
    m.mem[0o242] = codeword(99, stex(0o242, 99))
    stex(0o241, 0)
    assert "REORGANIZATION" not in m.printer.lines
    assert stex(0o243, 150) != 0
    assert "REORGANIZATION" in m.printer.lines


def test_stand_in_names() -> None:
    s = GenieSpirel1964()
    names = s.stand_in_names()
    assert set(names) == {"20", "*126", "*135", "*136", "*137", "loader"}
    assert all(names.values())
    names.clear()
    assert s.stand_in_names()

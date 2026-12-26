"""SPIREL's SAMPLE (*171) and TEXT (*174): typed input (planner's calls
127, 130, 131).
"""

from collections.abc import Callable
from pathlib import Path

import pytest

from r1_emulator.cli import main
from r1_emulator.cpu import Halt, Machine
from r1_emulator.era import Era
from r1_emulator.genie.run import run_1967
from r1_emulator.sample import BLANK, PAUSE, TEXT_CHARS, key_hexad, text_words
from r1_emulator.scope import PLOT_COLUMNS, Scope, character, glyph_rows
from r1_emulator.spirel import TEXT, Spirel1968

from .support.genie import compile67

PF = 0o4000


def sample(
    keys: str = "",
    *,
    s: Spirel1968 | None = None,
    prompt: Callable[[], str | None] | None = None,
) -> Spirel1968:
    """Enter SAMPLE once with KEYS typed, PF at `PF`."""
    s = Spirel1968() if s is None else s
    m = s.machine
    m.keys.extend(keys)
    m.typewriter_prompt = prompt
    m.b[7] = PF
    first, _ = s.block(0o171)
    m.b[0] = first
    m.native[first](m)
    return s


def text_of(s: Spirel1968) -> list[int]:
    first, length = s.block(TEXT)
    return [s.machine.mem[first + k] for k in range(length)]


def dot_count(text: str) -> int:
    return sum(
        row.bit_count() for c in text for row in glyph_rows(key_hexad(c) or 0)
    )


def test_text_is_a_vector_of_14_octal_words() -> None:
    s = Spirel1968()
    first, length = s.block(TEXT)
    assert length == 0o14
    assert first == s.text


def test_a_carriage_return_ends_the_line() -> None:
    s = sample("12.5\n")
    m = s.machine
    assert m.b[0] == PF
    assert m.b[5] == 4  # hexads in TEXT (pencil note, SP68 p.96)
    assert text_of(s) == text_words([0o01, 0o02, 0o23, 0o05])
    assert text_of(s)[0] == 0o010223052525252525
    assert all(w == 0o252525252525252525 for w in text_of(s)[1:])
    assert m.typed == [(0, "12.5")]
    assert not m.keys
    assert "sample-input" in s.reconstructions_used


def test_a_semicolon_ends_the_line_and_leaves_the_rest() -> None:
    s = sample("1;2\n")
    assert s.machine.typed == [(0, "1")]
    assert "".join(s.machine.keys) == "2\n"
    sample(s=s)
    assert s.machine.typed == [(0, "1"), (0, "2")]


def test_backspace_and_question_mark_edit() -> None:
    assert sample("AB\bC\n").machine.typed == [(0, "AC")]
    assert sample("XY?Z\n").machine.typed == [(0, "Z")]
    assert sample("\b\bA\n").machine.typed == [(0, "A")]


def test_typed_after_typewriter_output() -> None:
    s = Spirel1968()
    s.machine.typewriter.extend(["one", "two"])
    assert sample("A\n", s=s).machine.typed == [(2, "A")]


@pytest.mark.parametrize(
    ("key", "hexad"),
    [
        ("7", 0o07),
        ("a", 0o12),  # a-f are the hexadecimal digits
        ("g", 0o46),  # the rest of lower case is upper case
        ("Q", 0o60),
        (" ", BLANK),
        ("*", 0o31),
        ("x", 0o35),
        ("→", 0o76),
        ("←", 0o75),
        (",", 0o37),  # *120's; BMO's printer table has 32
        (":", None),
    ],
)
def test_key_hexads(key: str, hexad: int | None) -> None:
    assert key_hexad(key) == hexad


def test_a_key_with_no_hexad_is_dropped() -> None:
    s = sample("1%5\n")
    assert s.machine.typed == [(0, "15")]
    assert s.machine.b[5] == 2


def test_a_line_holds_108_characters() -> None:
    s = sample("7" * 120 + "\n")
    assert s.machine.b[5] == TEXT_CHARS == 108
    assert s.machine.typed == [(0, "7" * 108)]


@pytest.mark.parametrize(("command", "b1"), [("H", 0), ("F", 1), ("C", 2)])
def test_control_commands_return_to_pf_plus_1(command: str, b1: int) -> None:
    m = sample(f"{command}\n").machine
    assert m.b[0] == PF + 1
    assert m.b[1] == b1
    assert m.typed == [(0, command)]


def test_a_longer_line_is_not_a_command() -> None:
    m = sample("HALT\n").machine
    assert m.b[0] == PF


def test_no_keys_and_no_terminal_stops_the_run() -> None:
    s = sample("")
    m = s.machine
    assert m.halt is Halt.HANG
    assert m.halt_detail == "GENIE: SAMPLE: no typed line for SAMPLE"
    assert not m.blue_light
    s.sample_for = "ACCEPT X"
    sample("", s=s)
    assert m.halt_detail == "GENIE: SAMPLE: no typed line for ACCEPT X"


def test_the_prompt_is_asked_for_a_line() -> None:
    lit: list[bool] = []
    s = Spirel1968()

    def prompt() -> str | None:
        lit.append(s.machine.blue_light)
        return "42"

    sample("", s=s, prompt=prompt)
    assert lit == [True]  # the blue light is on while it asks
    assert s.machine.typed == [(0, "42")]
    assert not s.machine.blue_light
    assert s.machine.b[0] == PF


def test_the_prompt_ending_stops_the_run() -> None:
    m = sample("", prompt=lambda: None).machine
    assert m.halt is Halt.HANG


def test_waiting_for_keys_and_resuming() -> None:
    s = Spirel1968()
    m = s.machine
    m.typewriter_waits = True
    assert s.call(0o171) is Halt.TYPEWRITER_WAIT
    assert m.blue_light
    first, _ = s.block(0o171)
    assert m.cc == first  # SAMPLE runs again on resume
    assert len(m.scope.screen) == dot_count(PAUSE)
    m.type_keys("1")
    assert m.halt is Halt.RUNNING
    assert m.run(100) is Halt.TYPEWRITER_WAIT  # the line goes on
    assert len(m.scope.screen) == dot_count("1")  # *PAUSE* erased
    m.type_keys("2\n")
    assert m.run(100) is Halt.HTR
    assert m.typed == [(0, "12")]
    assert not s.machine.blue_light  # not m: mypy narrowed it above
    # The film keeps *PAUSE* as a frame of its own.
    assert len(m.scope.film[0]) == dot_count(PAUSE)


def test_the_echo_goes_below_what_is_on_the_scope() -> None:
    s = Spirel1968()
    m = s.machine
    for column, hexad in enumerate([0o40, 0o41]):
        character(m.scope, hexad, column)
    shown = list(m.scope.screen)
    sample("7\n", s=s)
    expected = Scope()
    character(expected, 0o07, PLOT_COLUMNS)  # line 1, column 0
    assert m.scope.screen == shown + expected.screen


def test_an_edit_draws_the_screen_again() -> None:
    s = Spirel1968()
    m = s.machine
    character(m.scope, 0o40, 0)
    shown = list(m.scope.screen)
    sample("78\b9\n", s=s)
    expected = Scope()
    character(expected, 0o07, PLOT_COLUMNS)
    character(expected, 0o11, PLOT_COLUMNS + 1)
    assert m.scope.screen == shown + expected.screen
    assert m.scope.erasures == 1


def test_a_full_scope_is_erased_for_the_echo() -> None:
    s = Spirel1968()
    m = s.machine
    character(m.scope, 0o40, 7 * PLOT_COLUMNS)  # the last line
    sample("5\n", s=s)
    expected = Scope()
    character(expected, 0o05, 0)
    assert m.scope.screen == expected.screen


def test_the_typed_line_is_a_text_echo() -> None:
    lines: list[str] = []
    s = Spirel1968()
    s.machine.scope.on_text = lines.append
    sample("A B\n", s=s)
    assert lines == ["typed: A B"]


def test_before_1963_nothing_is_drawn() -> None:
    s = sample("1\n", s=Spirel1968(Machine(era=Era.Y1962)))
    assert s.machine.typed == [(0, "1")]
    assert s.machine.scope.screen == []


SAMPLE_1967 = """    DEFINE
GET(Z).=SEQ
        TSR     *+171
        TSR     *+171
END
    DEFINE
LEAVE
"""


def test_genie_calls_sample() -> None:
    result = run_1967(compile67(SAMPLE_1967).programs, keys="1\nTWO;")
    assert result.halt is Halt.HTR, result.detail
    assert result.spirel.machine.typed == [(0, "1"), (0, "TWO")]
    assert {"sample-input", "plot-character"} <= result.reconstructions


def test_r1_genie_typewriter(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = tmp_path / "get.genie"
    src.write_text(SAMPLE_1967)
    keys = tmp_path / "keys.txt"
    keys.write_text("12\nAB\n")
    assert main(["genie", str(src), "--run", "--typewriter", str(keys)]) == 0
    out, err = capsys.readouterr()
    assert out == "typed: 12\ntyped: AB\n"
    assert "sample-input" in err


def test_r1_genie_typewriter_runs_out(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = tmp_path / "get.genie"
    src.write_text(SAMPLE_1967)
    keys = tmp_path / "keys.txt"
    keys.write_text("12\n")
    assert main(["genie", str(src), "--run", "--typewriter", str(keys)]) == 1
    err = capsys.readouterr().err
    assert "GENIE: SAMPLE: no typed line for SAMPLE" in err


def test_r1_genie_typewriter_needs_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit):
        main(["genie", str(tmp_path / "x.genie"), "--typewriter", "k"])
    assert "--typewriter needs --run" in capsys.readouterr().err


def test_r1_genie_typewriter_file_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = tmp_path / "get.genie"
    src.write_text(SAMPLE_1967)
    missing = tmp_path / "none.txt"
    assert (
        main(["genie", str(src), "--run", "--typewriter", str(missing)]) == 1
    )
    assert str(missing) in capsys.readouterr().err

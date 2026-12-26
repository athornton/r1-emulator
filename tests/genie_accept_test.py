"""Tests for 1967 GENIE's ACCEPT (1967 p.43; console devices, call 129)."""

from __future__ import annotations

from pathlib import Path

import pytest

from r1_emulator.cli import main
from r1_emulator.cpu import Halt
from r1_emulator.genie.analyse import FALSE_WORD, TRUE_WORD
from r1_emulator.genie.library import Shape
from r1_emulator.genie.run import RunResult, run_1967
from r1_emulator.genie.runtime import format_number
from r1_emulator.genie.runtime67 import format_print_1967
from r1_emulator.spirel import Spirel1968
from r1_emulator.word import float_word, int_to_word

from .support.genie import compile67

# 1967 p.43: "where A is a vector 3 long, B is Boolean, and C is scalar".
P43 = (
    "-234.0, 8.34*4, .62023, T, +0142000000",
    "(4), 8.0, 9.0, -10.0, 11.0, FALSE, 345",
    "→,   T, +002345",
)


def source(*body: str, define: tuple[str, ...] = ()) -> str:
    """Return a 1967 definition set with program TP(Z) holding BODY."""
    head = ["    DEFINE", *(f"    {d}" for d in define)]
    return "\n".join(
        [*head, "TP(Z).=SEQ", *body, "END", "    DEFINE", "LEAVE", ""]
    )


def accept(
    *body: str, lines: tuple[str, ...], define: tuple[str, ...] = ()
) -> RunResult[Spirel1968]:
    """Run BODY with LINES typed, each ended by a carriage return."""
    cs = compile67(source(*body, define=define))
    keys = "".join(f"{line}\n" for line in lines)
    return run_1967(cs.programs, keys=keys)


def ok(result: RunResult[Spirel1968]) -> None:
    assert result.halt is Halt.HTR, result.detail


def printed(result: RunResult[Spirel1968]) -> list[str]:
    """Return the printer's lines but ACCEPT's echo."""
    return [x for x in result.printer if not x.startswith("ACCEPT")]


def scalars(*items: tuple[str, int]) -> list[str]:
    return format_print_1967([(n, Shape.SCALAR, [[w]]) for n, w in items])


def vec(name: str, *words: int) -> list[str]:
    return format_print_1967([(name, Shape.VECTOR, [list(words)])])


def test_the_example_lines_of_p43() -> None:
    body = ["    ACCEPT A", "    ACCEPT A,B,C"]
    define = ("VECTOR A", "BOOLEAN B")
    make_a = "(3), 0, 0, 0"
    show = "    PRINT A,B,C"

    result = accept(*body, show, lines=(make_a, P43[0]), define=define)
    ok(result)
    assert printed(result) == [
        *vec("A", *(float_word(x) for x in (-234.0, 83400.0, 0.62023))),
        # C gets the octal word as typed, right-justified.
        *scalars(("B", TRUE_WORD), ("C", 0o142000000)),
    ]

    body.append("    ACCEPT A,B,C")
    result = accept(*body, show, lines=(make_a, *P43[:2]), define=define)
    ok(result)
    four = vec("A", *(float_word(x) for x in (8.0, 9.0, -10.0, 11.0)))
    assert printed(result) == [
        *four,
        *scalars(("B", FALSE_WORD), ("C", int_to_word(345))),
    ]

    body.append("    ACCEPT A,B,C")
    result = accept(*body, show, lines=(make_a, *P43), define=define)
    ok(result)
    assert printed(result) == [  # A left as it was
        *four,
        *scalars(("B", TRUE_WORD), ("C", 0o2345)),
    ]


def test_a_matrix_is_typed_by_rows() -> None:
    result = accept(
        "    ACCEPT M",
        "    ACCEPT M",
        "    PRINT M",
        lines=("(2,3), 1, 2, 3, 4, 5, 6", "7, 8, 9, 10, 11, 12"),
        define=("MATRIX M",),
    )
    ok(result)
    assert printed(result) == format_print_1967(
        [
            (
                "M",
                Shape.MATRIX,
                [
                    [int_to_word(n) for n in (7, 8, 9)],
                    [int_to_word(n) for n in (10, 11, 12)],
                ],
            )
        ]
    )


def test_sense_light_14_off_prints_each_item() -> None:
    result = accept("    ACCEPT X,K", lines=("1.5, 2",))
    ok(result)
    assert result.printer[:2] == ["ACCEPT X", "ACCEPT K"]
    result = accept("    SET SL^14", "    ACCEPT X,K", lines=("1.5, 2",))
    ok(result)
    assert not any(line.startswith("ACCEPT") for line in result.printer)


def test_a_complex_scalar_takes_two_values() -> None:
    result = accept(
        "    ACCEPT Z1,X",
        "    PRINT Z1",
        lines=("1.5, -2.0, 3",),
        define=("COMPLEX Z1",),
    )
    ok(result)
    assert result.printer[:3] == ["ACCEPT Z1", "ACCEPT ←←←←←", "ACCEPT X"]
    assert format_number(float_word(-2.0)) in result.printer[-1]


def test_f_is_false_not_a_command() -> None:
    result = accept(
        "    ACCEPT B", "    PRINT B", lines=("F",), define=("BOOLEAN B",)
    )
    ok(result)
    assert printed(result) == scalars(("B", FALSE_WORD))


def test_the_editing_keys_apply() -> None:
    result = accept("    ACCEPT X", "    PRINT X", lines=("9?1.\b25",))
    ok(result)
    assert printed(result) == scalars(("X", int_to_word(125)))


@pytest.mark.parametrize(
    ("lines", "message"),
    [
        (("1.0",), "ACCEPT K: no value typed, in the line '1.0'"),
        (("1.0, 2, 3",), "ACCEPT K: more values than the list takes"),
        (("1.0, Q",), "ACCEPT K: cannot read 'Q', in the line '1.0, Q'"),
        (("1.0, 16384",), "ACCEPT K: the integer 16384 is 2^14 or more"),
        (("(2), 1.0, 2",), "ACCEPT X: a size typed for a scalar"),
    ],
)
def test_lines_it_cannot_read_stop_the_run(
    lines: tuple[str, ...], message: str
) -> None:
    result = accept("    ACCEPT X,K", lines=lines, define=("INTEGER K",))
    assert result.halt is Halt.HANG
    assert result.detail.startswith(f"GENIE: {message}")
    assert "accept-errors" in result.reconstructions
    assert not any(line.startswith("ACCEPT") for line in result.printer)


def test_a_vector_wants_its_values() -> None:
    result = accept(
        "    ACCEPT V",
        "    ACCEPT V",
        lines=("(3), 1, 2, 3", "1, 2"),
        define=("VECTOR V",),
    )
    assert (
        result.detail == "GENIE: ACCEPT V: 3 values wanted, in the line '1, 2'"
    )
    result = accept("    ACCEPT V", lines=("1, 2",), define=("VECTOR V",))
    assert result.detail.startswith(
        "GENIE: ACCEPT V: a null vector or matrix; type its size first"
    )


def test_no_line_stops_the_run() -> None:
    result = accept("    ACCEPT X,K", lines=())
    assert result.halt is Halt.HANG
    assert result.detail == "GENIE: SAMPLE: no typed line for ACCEPT X"


def test_r1_genie_typewriter_accept_and_display(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = tmp_path / "ask.genie"
    src.write_text(
        source("    ACCEPT X,K", "    DISPLAY X,K", define=("INTEGER K",))
    )
    typed = tmp_path / "typed.txt"
    typed.write_text("46.9, -3\n")
    argv = ["genie", str(src), "--run", "--typewriter", str(typed)]
    assert main(argv) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[:3] == [
        "typed: 46.9, -3",
        "scope: X     +4.690000000000+01",
        "scope: K     -3",
    ]
    assert "ACCEPT X" in out

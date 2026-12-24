"""A 1967 register-named variable is labelled by its name (GENIE
milestone 4, Task 3; planner's call 117).

1967 p.39: PRINT's output is "labelled by the name given in the argument
list", and a complex item is two, the second under ditto.  1967 p.8 makes
B6, I, PF, R, S, U and X legal private names, which AP1 spells ``X.``
(call 42).  The I/O parameter word holds the name as given, ``X``, so
PRINT and DATA label it ``X``, and PUNCH writes ``X`` on tape, the
Symbol Table's name for it, which READ matches.  The AP1 label stays
``X.``.

The same holds in 1967 for TT, ML, TL, P2 and FT, which AP1 spells
``TT.`` ... (call 15; user's ruling 2026-12-23, 1967 only); 1964 keeps
``TT.``.
"""

from __future__ import annotations

from r1_emulator.asm import name_word
from r1_emulator.cpu import Halt
from r1_emulator.devices import FLEX_CR, octal_word_frames
from r1_emulator.genie.compiler import CompiledSet
from r1_emulator.genie.library import Shape
from r1_emulator.genie.run import RunResult, run_1964, run_1967
from r1_emulator.genie.runtime import tagged_frames
from r1_emulator.genie.runtime67 import format_print_1967
from r1_emulator.spirel import DITTO, Spirel1968
from r1_emulator.word import float_word, int_to_word

from .support.genie import compile64, compile67, program

_SCALAR = 0o00001_0040_0000_00000  # PUNCH's scalar control word (call 14)


def wrap(*lines: str, define: tuple[str, ...] = ()) -> str:
    """Return a 1967 definition set holding LINES."""
    head = ["    DEFINE", *(f"    {d}" for d in define)]
    return "\n".join([*head, *lines, "    DEFINE", "LEAVE", ""])


def run(
    *body: str,
    define: tuple[str, ...] = (),
    data: str = "",
    data_frames: tuple[int, ...] = (),
) -> tuple[CompiledSet, RunResult[Spirel1968]]:
    """Compile program TP(Z) with BODY and run it from the run tape."""
    cs = compile67(wrap("TP(Z).=SEQ", *body, "END", define=define))
    return cs, run_1967(cs.programs, data=data, data_frames=data_frames)


def ok(result: RunResult[Spirel1968]) -> None:
    assert result.halt is Halt.HTR, result.detail
    assert result.detail == ""


def scalars(*items: tuple[str, int]) -> list[str]:
    """Return format_print_1967's lines for scalar (name, word) ITEMS."""
    return format_print_1967([(n, Shape.SCALAR, [[w]]) for n, w in items])


def name_frames(name: str) -> list[int]:
    """Return the five hexad frames of NAME as PUNCH writes it."""
    bits = name_word(name) >> 24
    return [bits >> 6 * (4 - k) & 0o77 for k in range(5)]


def test_every_register_name_prints_by_its_name() -> None:
    # Internal, in PRINT and DATA; the AP1 label keeps its "." (call 42).
    cs, result = run(
        "    INTEGERS I,S",
        "    DATA X",
        "    I = 4, S = 5, PF = 1.5, R = 2.0, U = 3.0, B6 = 4.0",
        "    PRINT I,X,PF,R,S,U,B6",
        data="2.5\n",
    )
    ok(result)
    assert result.printer == [
        "DATA X",
        *scalars(
            ("I", int_to_word(4)),
            ("X", float_word(2.5)),
            ("PF", float_word(1.5)),
            ("R", float_word(2.0)),
            ("S", int_to_word(5)),
            ("U", float_word(3.0)),
            ("B6", float_word(4.0)),
        ),
    ]
    ap1 = program(cs, "TP").ap1
    assert "X. OCT 0" in ap1
    assert "@-X.," in ap1  # the parameter word addresses the label X.


def test_external_parameter_and_rseq_register_names() -> None:
    # An external's parameter word is matched to its reference word by
    # name (`decode_parameter`); a parameter's and an RSEQ private's are
    # addressed through PF.  Each prints X.
    cs = compile67(
        wrap(
            "TP(Z).=SEQ",
            "    X = 2.5",
            "    R = 1.0",
            "    PRINT X,R",
            "    EXECUTE F(X)",
            "    EXECUTE G(Z)",
            "END",
            "F(X).=SEQ",
            "    PRINT X",
            "END",
            "G(Z).=RSEQ",
            "    U = 6.0",
            "    FOR K = 1,1,2",
            "        U = U + 1.0",
            "        PRINT U",
            "    REPEAT",
            "END",
            define=("REAL X,R", "FUNCTIONS F,G", "INTEGER K"),
        )
    )
    result = run_1967(cs.programs, entry="TP")
    ok(result)
    assert result.printer == [
        *scalars(("X", float_word(2.5)), ("R", float_word(1.0))),
        *scalars(("X", float_word(2.5))),
        *scalars(("U", float_word(7.0))),
        *scalars(("U", float_word(8.0))),
    ]


def test_complex_register_name_prints_with_ditto() -> None:
    # 1967 p.39: a complex item is two, the imaginary part under ditto.
    for define in ((), ("COMPLEX X",)):
        _, result = run("    X = 2.5+/1.5", "    PRINT X", define=define)
        ok(result)
        assert result.printer == format_print_1967(
            [
                ("X", Shape.SCALAR, [[float_word(2.5)]]),
                (DITTO, Shape.SCALAR, [[float_word(1.5)]]),
            ]
        )


def test_punch_writes_the_name_and_read_matches_it() -> None:
    define = ("REAL X",)
    _, first = run("    X = 2.5", "    PUNCH X", define=define)
    ok(first)
    # The control word, then the name X, as SPIREL names the block: the
    # Symbol Table's name, not the AP1 label X.
    head = [*octal_word_frames(_SCALAR), FLEX_CR, *name_frames("X")]
    assert first.punch[: len(head)] == head
    _, second = run(
        "    X = 0.0",
        "    READ X",
        "    PRINT X",
        define=define,
        data_frames=tuple(first.punch),
    )
    ok(second)
    assert second.printer == scalars(("X", float_word(2.5)))


def test_punch_and_read_complex_and_vector_register_names() -> None:
    define = ("COMPLEX S", "VECTOR R")
    body = ("    S = 2.5-/1.5", "    EXECUTE VSPACE(R,2)", "    R_2 = 4.0")
    _, first = run(*body, "    PUNCH S,R", define=define)
    ok(first)
    _, second = run(
        "    READ S,R",
        "    PRINT S,R",
        define=define,
        data_frames=tuple(first.punch),
    )
    ok(second)
    assert second.printer == format_print_1967(
        [
            ("S", Shape.SCALAR, [[float_word(2.5)]]),
            (DITTO, Shape.SCALAR, [[float_word(-1.5)]]),
            ("R", Shape.VECTOR, [[float_word(0.0), float_word(4.0)]]),
        ]
    )


def test_read_does_not_take_the_old_label() -> None:
    # A tape named X. is another name's block.
    words = [(float_word(2.5), 0)]
    tape = [
        *octal_word_frames(_SCALAR),
        FLEX_CR,
        *name_frames("X."),
        FLEX_CR,
        *tagged_frames(words),
    ]
    _, result = run("    READ X", define=("REAL X",), data_frames=tuple(tape))
    assert result.halt is Halt.HANG
    assert result.detail == "GENIE: READ X: the tape holds another name"


def test_other_names_keep_their_ap1_spelling() -> None:
    # Only a register name's label "." is left out.  ABCDe is ABCD. in AP1
    # (`asm.ap2_name`: lower case after four capitals), a non-register
    # name ending in "."; it prints so, as h prints .H (call 8).
    _, result = run(
        "    ABCDe = 2.5",
        "    Ab = 1.5",
        "    XX = 0.5",
        "    PRINT ABCDe,Ab,XX",
    )
    ok(result)
    assert result.printer == scalars(
        ("ABCD.", float_word(2.5)),
        ("A.B", float_word(1.5)),
        ("XX", float_word(0.5)),
    )


# ----------------------------------- TT, ML, TL, P2, FT (call 15), 1967 only


def test_mnemonic_names_print_by_their_names() -> None:
    _, result = run(
        "    DATA TT,ML",
        "    P2 = 1.0, FT = 2.0, TL = 3.0",
        "    PRINT TT,ML,P2,FT,TL",
        define=("INTEGER ML",),
        data="2.5\n3\n",
    )
    ok(result)
    assert result.printer == [
        "DATA TT",
        "DATA ML",
        *scalars(
            ("TT", float_word(2.5)),
            ("ML", int_to_word(3)),
            ("P2", float_word(1.0)),
            ("FT", float_word(2.0)),
            ("TL", float_word(3.0)),
        ),
    ]


def test_mnemonic_names_punch_and_read() -> None:
    # External TT and ML: the parameter word holds TT, the reference
    # word the Symbol Table name TT. (call 15); `decode_parameter`
    # matches them.  PUNCH writes TT, which READ matches.
    define = ("REAL TT", "INTEGER ML")
    cs, first = run(
        "    TT = 2.5", "    ML = 4", "    PUNCH TT,ML", define=define
    )
    ok(first)
    assert "TT. REF TT." in program(cs, "TP").ap1
    head = [*octal_word_frames(_SCALAR), FLEX_CR, *name_frames("TT")]
    assert first.punch[: len(head)] == head
    _, second = run(
        "    READ TT,ML",
        "    PRINT TT,ML",
        define=define,
        data_frames=tuple(first.punch),
    )
    ok(second)
    assert second.printer == scalars(
        ("TT", float_word(2.5)), ("ML", int_to_word(4))
    )


def test_external_names_ending_in_a_dot_are_not_ditto() -> None:
    # An external whose AP1 name ends in "." (TT., ABCD. for ABCDe) has
    # its own reference word, not ditto's; a complex one has ditto's too.
    for define, want in (
        (("REAL TT",), [("TT", 2.5)]),
        (("COMPLEX TT",), [("TT", 2.5), (DITTO, 1.0)]),
        (("REAL ABCDe",), [("ABCD.", 2.5)]),
        (("COMPLEX ABCDe",), [("ABCD.", 2.5), (DITTO, 1.0)]),
    ):
        name = define[0].split()[1]
        value = "2.5+/1.0" if define[0].startswith("COMPLEX") else "2.5"
        _, first = run(
            f"    {name} = {value}", f"    PUNCH {name}", define=define
        )
        ok(first)
        _, second = run(
            f"    READ {name}",
            f"    PRINT {name}",
            define=define,
            data_frames=tuple(first.punch),
        )
        ok(second)
        assert second.printer == scalars(
            *((n, float_word(v)) for n, v in want)
        ), define


def test_1964_keeps_the_ap1_spelling() -> None:
    # 1964 output does not change: TT prints and punches as TT. (call 15).
    lines = ["    DEFINE", "    INTEGER TT", "TP(DUMMY).=SEQ", "    TT = 25"]
    lines += ["    PRINT TT", "    PUNCH TT", "END", "    DEFINE", "LEAVE"]
    text = "\n".join(lines) + "\n"
    result = run_1964(compile64(text).programs)
    assert result.halt is Halt.HTR, result.detail
    assert result.printer == ["TT.   +25"]
    head = [*octal_word_frames(_SCALAR), FLEX_CR, *name_frames("TT.")]
    assert result.punch[: len(head)] == head

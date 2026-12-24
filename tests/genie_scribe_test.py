"""Tests for FORMAT, SCRIBE, PRESCRIBE and TITLE (1967 GENIE).

The conversions are LIB67 p.142-143's examples, row by row; the rest run
compiled programs under `run_1967` and assert the printer exactly.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from r1_emulator.cpu import Halt
from r1_emulator.genie import GenieError
from r1_emulator.genie import scribe as scribe_module
from r1_emulator.genie.forms import standard
from r1_emulator.genie.run import RunResult, run_1967
from r1_emulator.genie.scribe import (
    LINE,
    Dummy,
    convert,
    format_words,
    parse_format,
    scribe_lines,
)
from r1_emulator.spirel import Spirel1968
from r1_emulator.word import float_word, int_to_word, mant_to_int

from .support.genie import compile67

if TYPE_CHECKING:
    from r1_emulator.cpu import Machine
    from r1_emulator.spirel import GenieSpirel

PROGRAMS = Path(__file__).parents[1] / "programs" / "genie"
_BLANK = 0o25


def hexads(text: str) -> int:
    """Return a word of nine printer characters (A-Z, blank)."""
    word = 0
    for ch in text.ljust(9):
        word = word << 6 | (_BLANK if ch == " " else 0o40 + ord(ch) - 65)
    return word


def wrap(*lines: str, define: tuple[str, ...] = ()) -> str:
    """Return a 1967 definition set holding program TP(Z) with LINES."""
    head = ["    DEFINE", *(f"    {d}" for d in define), "TP(Z).=SEQ"]
    return "\n".join([*head, *lines, "END", "    DEFINE", "LEAVE", ""])


def run(*lines: str, define: tuple[str, ...] = ()) -> RunResult[Spirel1968]:
    result = run_1967(compile67(wrap(*lines, define=define)).programs)
    assert result.halt is Halt.HTR, result.detail
    return result


# LIB67 p.142-143, "_ denotes space".  Values: a word (hexads or
# octal), an integer or a float.
_EXAMPLES = [
    ("aaa", ("word", hexads("ABCDEFGHI")), "ABC"),
    ("aacaa", ("word", hexads("ABCDEFGHI")), "AB_CD"),
    ("aaaaaaaaa", ("word", hexads("THE END")), "THE_END__"),
    ("bb", ("word", 0o461), "61"),
    ("bb", ("word", 0o1), "_1"),
    ("bbcb", ("word", 0o461), "46_1"),
    ("d.d", ("float", 3.59), "3.6"),
    ("dd.d", ("float", 3.51), "_3.5"),
    ("d", ("float", 3.5), "4"),
    ("dd", ("int", 3), "_3"),
    ("dd.d", ("int", 3), "_3.0"),
    ("-d.d", ("float", 3.52), "_3.5"),
    ("-dd.d", ("float", -0.52), "_-0.5"),
    ("+d.d", ("float", 3.52), "+3.5"),
    ("+d.d", ("float", -0.52), "-0.5"),
    ("d.d", ("float", -3.52), "3.5"),
    # p.143 prints "5.7 or X.7"; p.142's overflow rule decides.
    ("d.d", ("float", 35.67), "X.7"),
    ("ddcddd", ("int", 1024), "_1_024"),
    ("-dd.ddde+dd", ("float", 45784.734), "_45.785e_+3"),
    ("+dd.ddde-dd", ("float", 45.784834), "+45.785e__0"),
    ("+dd.dddce-dd", ("float", 45.784734), "+45.785_e__0"),
    ("-dd.ddd", ("float", 5763.4587), "X63.459"),  # p.142
]


@pytest.mark.parametrize(("dummy", "value", "output"), _EXAMPLES)
def test_lib67_examples(
    dummy: str, value: tuple[str, float], output: str
) -> None:
    (parsed,) = parse_format(dummy)
    assert isinstance(parsed, Dummy)
    assert parsed.text == dummy
    assert parsed.column == 1
    kind, x = value
    integer = kind == "int"
    if kind == "float":
        word = float_word(x)
    else:
        word = int_to_word(int(x)) if integer else int(x)
    assert convert(parsed, word, integer=integer) == output.replace("_", " ")


def test_parse_format() -> None:
    # LIB67 p.139: a dummy is a run of special characters; X0 and the
    # comma are text (1967 p.46's LINE example).
    assert parse_format("K=bb, T=-d.ddde+d X0 f20faa") == [
        "K=",
        Dummy("octal", "bb", 3),
        ", T=",
        Dummy("decimal", "-d.ddde+d", 9),
        " X0 ",
        Dummy("position", "f20f", 22),
        Dummy("hexad", "aa", 26),
    ]


def test_skel_example() -> None:
    # LIB67 p.143: SCRIBE(ALPHA,AONE,BTWO,A+B,SKEL).  The C dummy is read
    # -dd.dddce+d: the page prints "-dd.ddçe+d", a d and a c struck over
    # each other, and the output has three decimals and a space before e.
    skel = (
        "FIRST RESULTS     aaaacaaa     A=bbbcbbb     B=-d.dddd"
        "     C=-dd.dddce+d"
    )
    values = [
        (hexads("TRUEEND"), False),
        (0o147003, True),
        (float_word(4.5969), False),
        (float_word(-4.7594), False),
    ]
    assert scribe_lines(skel, values) == [
        (
            "FIRST RESULTS     TRUE END     A=147 003     B= 4.5969"
            "     C=-47.594 e-1"
        )
    ]


def test_reuse_and_shortfall() -> None:
    # LIB67 p.139-140, p.142.
    ints = [(int_to_word(n), True) for n in range(1, 6)]
    assert scribe_lines("X=dd Y=dd", ints) == [
        "X= 1 Y= 2",
        "X= 3 Y= 4",
        "X= 5 Y=",
    ]
    assert scribe_lines("X=dd Y=dd", ints[:1]) == ["X= 1 Y="]
    assert scribe_lines("A f20fB", []) == ["A" + " " * 18 + "B"]
    assert scribe_lines("A f0fB dd", ints[:1]) == ["A", "B  1"]
    # A format with no dummy that takes an argument prints once.
    assert scribe_lines("TEXT", ints) == ["TEXT"]
    # A line is 108 positions.
    assert scribe_lines("f107fABC", []) == [" " * 106 + "AB"]
    assert LINE == 108


def _format_text(label: str) -> str:
    """Return EXAMPLE3's FORMAT LABEL's text line (1967 p.68)."""
    lines = (PROGRAMS / "1967-example3.genie").read_text().splitlines()
    k = next(
        k
        for k, line in enumerate(lines)
        if line.split()[:2] == [label, "FORMAT"]
    )
    return lines[k + 1]


def test_format_words() -> None:
    # Planner's call 33; EXAMPLE3's headers, 1967 p.70.
    want = {
        "HEADER": 0o00_00000_00_0000_00007,
        "IN": 0o00_00500_00_0000_00010,
        "OUT": 0o00_00300_00_0000_00010,
    }
    for label, header in want.items():
        words = format_words(_format_text(label))
        assert words[0] == header, label
        assert len(words) == 1 + (header & 0o77777)
    # Nine printer hexads a word, blank-filled; d is code 15.
    assert format_words("AB d") == [
        0o100 << 33 | 1,
        0o40_41_25_15_25_25_25_25_25,
    ]
    with pytest.raises(ValueError, match="no printer code"):
        format_words("A;B")


def test_scribe_runs() -> None:
    # Values by address, an expression through ←P1, a vector by rows,
    # the format's address and the count on the B6-list (LIB67 p.139).
    result = run(
        "    K=7, A=1.25",
        "    EXECUTE VSPACE(V,3)",
        "    V_1=1.5, V_2=-2.5, V_3=10.0",
        "    EXECUTE SCRIBE(K,A,A+A,V,OUT)",
        "    EXECUTE SCRIBE(HEAD)",
        "    CC=#END",
        "OUT FORMAT",
        "K=dd A=+d.dd f20fB=dd.d",
        "HEAD FORMAT",
        "RESULTS",
        define=("INTEGER K", "VECTOR V"),
    )
    assert result.printer == [
        "K= 7 A=+1.25       B= 2.5",
        "K= 2 A=-2.50       B=10.0",
        "RESULTS",
    ]
    vt = result.spirel.lookup("LINCT")
    assert vt is not None
    assert mant_to_int(result.spirel.machine.mem[vt]) == 3


def test_scribe_of_a_computed_vector(monkeypatch: pytest.MonkeyPatch) -> None:
    # 1967 p.91: V+V goes on the B6-list as *←P1, so SCRIBE prints its
    # elements by rows and checks it is standard (call 93), as it does a
    # named vector.
    checked: list[str] = []

    def spy(s: GenieSpirel, m: Machine, name: str, at: int) -> bool:
        checked.append(name)
        return standard(s, m, name, at)

    monkeypatch.setattr(scribe_module, "standard", spy)
    result = run(
        "    EXECUTE VSPACE(V,2)",
        "    V_1=1.5, V_2=-2.5",
        "    EXECUTE SCRIBE(V+V,OUT)",
        "    CC=#END",
        "OUT FORMAT",
        "B=+dd.d",
        define=("VECTOR V",),
    )
    assert result.printer == ["B= +3.0", "B= -5.0"]
    assert checked == ["SCRIB"]


def test_scribe_complex_argument() -> None:
    # Planner's call 101: a complex argument fills two dummies, real then
    # imaginary (1967 p.91: "each part is treated like a non-complex
    # parameter").  G is a named pair, 1.0+/2.0 a constant ←Kn, G*G a
    # computed pair ←Qn, and the count is the words: -@d4 for (G, X, F)
    # with G two words.
    result = run(
        "    G = 1.5+/-2.0",
        "    X = 3.0",
        "    EXECUTE SCRIBE(G,X,OUT)",
        "    EXECUTE SCRIBE(1.0+/2.0,OUT)",
        "    EXECUTE SCRIBE(G*G,OUT)",
        "    CC=#END",
        "OUT FORMAT",
        "RE=+d.dd IM=+d.dd",
        define=("COMPLEX G",),
    )
    assert result.printer == [
        "RE=+1.50 IM=-2.00",
        "RE=+3.00 IM=",
        "RE=+1.00 IM=+2.00",
        "RE=-1.75 IM=-6.00",
    ]
    ap1 = compile67(
        wrap(
            "    G = 1.5+/-2.0",
            "    EXECUTE SCRIBE(G,OUT)",
            "    CC=#END",
            "OUT FORMAT",
            "dd",
            define=("COMPLEX G",),
        )
    ).ap1.splitlines()
    k = ap1.index(" TSR *SCRIB")
    assert ap1[k - 4 : k] == [
        " Z BAU+2 @*G,B6+1  ; line 5",
        " Z BAU+2 @*G.,B6+1",
        " CLA+2 @OUT,B6+1",
        " CLA+2 -@d3,B6+1",
    ]


def test_scribe_complex_matrix_argument() -> None:
    # A complex matrix is two codewords (1967 p.91): its real elements by
    # rows, then its imaginary ones; a computed one (←Qn, the * bit) is
    # freed after the call, so 300 passes of a FOR loop run.
    result = run(
        "    EXECUTE MSPACE(A,1,2)",
        "    A_(1,1) = 1.0+/2.0",
        "    A_(1,2) = 3.0+/4.0",
        "    EXECUTE SCRIBE(A,OUT)",
        "    FOR I = 1, 1, 300",
        "    EXECUTE SCRIBE(A+A,OUT) if I = 300",
        "    REPEAT",
        "    CC=#END",
        "OUT FORMAT",
        "dd.d dd.d",
        define=("COMPLEX MATRIX A", "INTEGER I"),
    )
    assert result.printer == [
        " 1.0  3.0",
        " 2.0  4.0",
        " 2.0  6.0",
        " 4.0  8.0",
    ]


def test_scribe_code() -> None:
    # 1967 p.70: EXAMP's SCRIBE(HEADER) is three words (LOOP at 15);
    # p.80's BYE is CLA+2 @MESS,B6+1.
    cs = compile67(
        wrap("    EXECUTE SCRIBE(HEAD)", "    CC=#END", "HEAD FORMAT", "X")
    )
    ap1 = cs.ap1.splitlines()
    k = ap1.index(" CLA+2 @HEAD,B6+1  ; line 3")
    assert ap1[k + 1 : k + 3] == [" CLA+2 -@d1,B6+1", " TSR *SCRIB"]


def test_title() -> None:
    # 1967 p.42; planner's call 35.
    result = run(
        "    TITLE PRINT ONE LINE HERE",
        "    TITLE",
        "PRINT ANOTHER LINE HERE ALSO",
    )
    assert result.printer == [
        "PRINT ONE LINE HERE",
        "PRINT ANOTHER LINE HERE ALSO",
    ]
    with pytest.raises(GenieError, match=r"line 3: TITLE text .* d would"):
        compile67(wrap("    TITLE dd"))


def test_prescribe_heading() -> None:
    # LIB67 p.132-133; planner's call 49.  LINCT is 0 at the first call,
    # which forces a heading; after it LINCT is 5 plus the title's one
    # line, so with LIMIT 10 the sixth call finds LINCT 11 > 10.
    result = run(
        "    FOR K=1,1,6",
        "    EXECUTE PRESCRIBE(K,LN,0,HEAD,10)",
        "    REPEAT",
        "    CC=#END",
        "LN FORMAT",
        "LINE dd",
        "HEAD FORMAT",
        "RESULTS",
        define=("INTEGER K",),
    )
    heading = ["", "", ""]
    assert result.printer == [
        *heading,
        "PAGE 1".rjust(108),
        "RESULTS",
        "",
        *(f"LINE  {k}" for k in range(1, 6)),
        *heading,
        "PAGE 2".rjust(108),
        "RESULTS",
        "",
        "LINE  6",
    ]
    s = result.spirel
    counts = {}
    for name in ("LINCT", "PAGCT"):
        vt = s.lookup(name)
        assert vt is not None
        counts[name] = mant_to_int(s.machine.mem[vt])
    assert counts == {"LINCT": 7, "PAGCT": 2}


def test_prescribe_spaces_and_vector_title() -> None:
    # N blank lines after the line; a title from a vector of hexads.
    result = run(
        "    EXECUTE VSPACE(T,2)",
        "    T_1=+635063534425565544, T_2=+636656252525252525",
        "    EXECUTE PRESCRIBE(LN,2,T,60)",
        "    CC=#END",
        "LN FORMAT",
        "LINE",
        define=("VECTOR T",),
    )
    assert result.printer == [
        "",
        "",
        "",
        "PAGE 1".rjust(108),
        "TITLE ONETWO",
        "",
        "LINE",
        "",
        "",
    ]

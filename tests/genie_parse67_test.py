"""Tests for reading 1967 GENIE: rules, source lines, parser, library."""

from __future__ import annotations

from pathlib import Path

import pytest

from r1_emulator.asm import ap2_name
from r1_emulator.genie import Dialect, GenieError, parse
from r1_emulator.genie.analyse import analyse_set
from r1_emulator.genie.dialect import not_yet, refused_1964
from r1_emulator.genie.library import (
    LIBRARY_1967,
    RECOGNISED_1967,
    SPECIAL_1967,
    VOCABULARY_1967,
    Shape,
    Type,
)
from r1_emulator.genie.nodes import (
    Abs,
    ArrayRef,
    Assign,
    BinOp,
    Call,
    Complex,
    CondAssign,
    Declare,
    Equation,
    Erase,
    Execute,
    Expr,
    Format,
    Infer,
    Io,
    Jump,
    Let,
    Name,
    Neg,
    Not,
    Num,
    Page,
    Power,
    Program,
    Rel,
    Rem,
    SetLights,
    Stmt,
    Sub,
    Title,
)
from r1_emulator.genie.rules import RULES_1964, RULES_1967, rules_for
from r1_emulator.genie.source import statements

PROGRAMS = Path(__file__).parents[1] / "programs" / "genie"
G64 = Dialect.GENIE_1964
G67 = Dialect.GENIE_1967


def source(name: str) -> str:
    return (PROGRAMS / name).read_text()


def wrap(*body: str, define: tuple[str, ...] = ()) -> str:
    """Return a definition set with one program F(D) holding BODY."""
    lines = ["    DEFINE", *(f"    {d}" for d in define), "F(D).=SEQ"]
    # A line starting ">" is typed at the margin.
    lines += [b[1:] if b.startswith(">") else f"    {b}" for b in body]
    lines += ["END", "    DEFINE", "LEAVE"]
    return "\n".join(lines) + "\n"


def body(text: str, dialect: Dialect = G67) -> tuple[Stmt, ...]:
    (dset,) = parse(text, dialect)
    return dset.programs[0].body


def stmt(
    *lines: str, define: tuple[str, ...] = (), dialect: Dialect = G67
) -> Stmt:
    """Parse one statement inside a program and return it."""
    (only,) = body(wrap(*lines, define=define), dialect)
    return only


def expr(
    text: str, *, define: tuple[str, ...] = (), dialect: Dialect = G67
) -> Expr:
    """Parse TEXT as the right side of ``RESULT = TEXT``."""
    s = stmt(f"RESULT = {text}", define=define, dialect=dialect)
    assert isinstance(s, Assign)
    return s.equations[0].value


def program(text: str, dialect: Dialect = G67) -> Program:
    (dset,) = parse(text, dialect)
    (prog,) = dset.programs
    return prog


def n(name: str) -> Name:
    return Name(name)


# ------------------------------------------------------------ dialect


def test_error_helpers() -> None:
    err = refused_1964(4, "IL^k")
    assert (err.line, err.message) == (4, "IL^k is 1964 GENIE")
    assert not_yet(2, "FFT").message == "not implemented yet: FFT"
    assert (
        not_yet(2, "+/", milestone=3).message
        == "not implemented yet: +/ (milestone 3)"
    )


# ------------------------------------------------------------ rules


def test_rules_for() -> None:
    assert rules_for(G64) is RULES_1964
    assert rules_for(G67) is RULES_1967
    assert RULES_1964.accumulator == 0o240
    assert RULES_1967.accumulator == 0o10
    assert RULES_1964.let_needs_declaration
    assert not RULES_1967.let_needs_declaration
    assert RULES_1967.relations_are_values
    assert not RULES_1964.relations_are_values
    assert RULES_1964.minus_before_power
    assert not RULES_1967.minus_before_power
    assert RULES_1967.several_elements
    assert not RULES_1964.several_elements
    assert RULES_1967.type_words["REAL"] is Type.FLOAT
    assert RULES_1967.shape_words["ARRAYS"] is Shape.ARRAY
    assert "REAL" not in RULES_1964.type_words
    assert "Z" in RULES_1967.fast_parameters
    assert "Z" not in RULES_1964.fast_parameters


def test_vocabulary_1967() -> None:
    # 1967 p.8: six columns, the last of 29 names.
    assert len(VOCABULARY_1967) == 179
    for name in ("B6", "I", "PF", "R", "S", "U", "X", "IL"):
        assert name not in VOCABULARY_1967
    for name in ("ACCEP", "DPUNC", "CATAK", "LOG10", "GO", "Z", "T7"):
        assert name in VOCABULARY_1967
    assert RULES_1967.vocabulary is VOCABULARY_1967


def test_library_1967() -> None:
    assert list(LIBRARY_1967) == [
        *("SIN", "COS", "SQR", "EXP", "LOG", "LOG10", "TAN", "COT"),
        *("ASIN", "ATAN", "SINH", "COSH", "TANH", "ASINH", "ACOSH"),
        *("ATANH", "GAMMA", "LGAMM", "FIX", "FLOAT", "EVEN", "ODD"),
        *("LENGT", "ROW", "COL", "TRAN", "INV", "DET", "SOLN"),
        *("VSPAC", "MSPAC", "SCRIB", "PRESC", "CONTR"),
        # milestone 3, Task 8 (planner's calls 79-84)
        *("MEAN", "STNDV", "MAX", "MIN", "CHISQ", "QCONF", "MODUL"),
        "RANDM",
        # milestone 3, Task 9 (planner's calls 85-90, 93)
        *("CONVL", "CRCOR", "ORTHO", "VREV", "DIAG", "TTAKE", "PLOT"),
        # milestone 3, Task 10 (planner's calls 93, 94)
        *("MINDE", "MINSE", "MPATC", "MTAKE", "ATAKE"),
        # milestone 3, Tasks 12-18: the complex functions (calls 110, 112)
        *("CSQR", "CEXP", "CLOG", "CSIN", "CCOS", "CTAN", "CCOT", "CASN"),
        *("CATN", "CSNH", "CCSH", "CTNH", "CASNH", "CACSH", "CATNH"),
        *("CLENG", "CROW", "CCOL", "CVSPA", "CMSPA", "CINV", "CTRAN"),
        *("CDET", "CSOLN", "RE", "IM", "MOD", "CONJ", "POLAR", "CARTN"),
        *("ITIME", "MRE", "MIM", "MCONJ", "MPOLA", "MCART", "MITIM"),
    ]
    assert all(f.codeword is None for f in LIBRARY_1967.values())
    assert LIBRARY_1967["SOLN"].args == (Shape.MATRIX, Shape.VECTOR)
    assert LIBRARY_1967["SOLN"].result is Shape.VECTOR
    assert LIBRARY_1967["DET"].result is Type.FLOAT
    assert LIBRARY_1967["ODD"].result is Type.BOOLEAN
    explicit = {k for k, f in LIBRARY_1967.items() if f.explicit_only}
    assert explicit == {
        *("VSPAC", "MSPAC", "SCRIB", "PRESC", "CONTR"),
        *("VREV", "DIAG", "TTAKE", "PLOT"),  # milestone 3's Task 9
        *("MINDE", "MINSE", "MPATC", "MTAKE", "ATAKE"),  # Task 10
        *("CVSPA", "CMSPA"),  # Task 14
    }
    # Every 1967 refusal names a milestone (final review ruling).
    assert RECOGNISED_1967["FFT"] == 3
    assert RECOGNISED_1967["CMTAK"] == 3  # MINDE until milestone 3's Task 10
    # Milestone 3's Task 18 implements CSQR and MOD, and makes the complex
    # special routines errors (call 79).
    assert "CSQR" in LIBRARY_1967
    assert "MOD" in LIBRARY_1967
    assert "CADD" in SPECIAL_1967
    assert not set(RECOGNISED_1967) & set(LIBRARY_1967)
    assert "PRINT" not in RECOGNISED_1967
    assert "LINCT" not in RECOGNISED_1967
    # The special routines and CALL are errors, not refusals (call 79).
    assert not set(RECOGNISED_1967) & (SPECIAL_1967 | {"CALL"})


# ------------------------------------------------------------ programs


def test_example_programs_parse() -> None:
    (pfit,) = parse(source("1967-pfit.genie"), G67)
    assert [ap2_name(p.name) for p in pfit.programs] == ["PFIT"]
    (ex3,) = parse(source("1967-example3.genie"), G67)
    assert [ap2_name(p.name) for p in ex3.programs] == ["EXAMP", "ADAMS"]
    assert [f.name for f in ex3.functions] == ["F"]
    examp, adams = ex3.programs
    (f,) = ex3.functions
    assert examp.line < f.line < adams.line


def test_unary_minus_after_power() -> None:
    a, b = n("A"), n("B")
    assert expr("-A^B") == Neg(Power(a, b))
    assert expr("-A^B", dialect=G64) == Power(Neg(a), b)
    assert expr("C*-A^B") == BinOp("*", n("C"), Neg(Power(a, b)))


def test_not_after_power() -> None:
    # 'not' complements after exponentiation, as unary - does (1967 p.27
    # rule 16), so not SL^3 is not (SL^3); 1964 GENIE is unchanged.
    a, b = n("A"), n("B")
    assert expr("not A^B") == Not(Power(a, b))
    assert expr("not A^B", dialect=G64) == Power(Not(a), b)
    assert expr("C*not A^B") == BinOp("*", n("C"), Not(Power(a, b)))
    assert expr("not A") == Not(a)


def test_relations_are_values() -> None:
    s = stmt("BETA=1*-7<|W_M-WE|")
    rel = Rel(
        "<", Num(1e-7, "float"), Abs(BinOp("-", Sub("W", (n("M"),)), n("WE")))
    )
    assert s == Assign((Equation(n("BETA"), rel),), line=3)
    assert expr("(A<B)*(B<C)") == BinOp(
        "*", Rel("<", n("A"), n("B")), Rel("<", n("B"), n("C"))
    )
    with pytest.raises(GenieError, match=r"1967 p\.26"):
        expr("A<B<C")


def test_go_to() -> None:
    assert stmt("GO TO L") == stmt("CC=#L")
    assert stmt("GO TO A if P, B") == stmt("CC=#A if P, #B")
    assert stmt("GO TO A if P, B") == Jump(
        (("A", n("P")), ("B", None)), line=3
    )
    with pytest.raises(GenieError, match=r"1967 p\.32"):
        stmt("GO TO #L")


def test_declarations_1967() -> None:
    assert stmt("REAL X") == Declare(("REAL",), ("X",), line=3)
    assert stmt("INTEGER VECTOR A,B") == Declare(
        ("INTEGER", "VECTOR"), ("A", "B"), line=3
    )
    assert stmt("MATRICES M,N") == Declare(("MATRIX",), ("M", "N"), line=3)
    assert stmt("BOOLEAN MATRIX FUNCTION F") == Declare(
        ("BOOLEAN", "MATRIX", "FUNCTION"), ("F",), line=3
    )
    assert stmt("ARRAY Q") == Declare(("ARRAY",), ("Q",), line=3)
    assert stmt("ARRAYS Q") == Declare(("ARRAY",), ("Q",), line=3)
    # p.14: "not more than one declaration in each group".
    with pytest.raises(GenieError, match=r"1967 p\.14"):
        stmt("INTEGER BOOLEAN B")
    with pytest.raises(GenieError, match=r"1967 p\.14"):
        stmt("VECTOR MATRIX B")


def test_infer() -> None:
    assert stmt("INFER INTEGER") == Infer(Type.INTEGER, None, line=3)
    assert stmt("INFER MATRIX") == Infer(None, Shape.MATRIX, line=3)
    assert stmt("INFER INTEGER VECTOR") == Infer(
        Type.INTEGER, Shape.VECTOR, line=3
    )
    assert stmt("INFER VECTOR REAL") == Infer(Type.FLOAT, Shape.VECTOR, line=3)
    (dset,) = parse(wrap(define=("INFER BOOLEAN",)), G67)
    assert dset.infers == (Infer(Type.BOOLEAN, None, line=2),)
    with pytest.raises(GenieError, match=r"1967 p\.14"):
        stmt("INFER INTEGER BOOLEAN")


def test_program_kinds() -> None:
    assert program(
        "    DEFINE\nF(K).=RSEQ\nEND\n    DEFINE\nLEAVE\n"
    ).kind == ("RSEQ")
    assert program("    DEFINE\nG(A).=ORG\nEND\n    DEFINE\nLEAVE\n").kind == (
        "ORG"
    )
    assert program("    DEFINE\nG(A).=SEQ\nEND\n    DEFINE\nLEAVE\n").kind == (
        "SEQ"
    )
    with pytest.raises(GenieError, match=r"1967 p\.6") as info:
        parse("    DEFINE\nH().=SEQ\nEND\n    DEFINE\nLEAVE\n", G67)
    assert info.value.line == 2


def test_io_and_page_commands() -> None:
    assert stmt("TITLE PRINT ONE LINE HERE") == Title(
        "PRINT ONE LINE HERE", line=3
    )
    # 1967 p.42: TITLE cr, then the text at the margin.
    assert stmt("TITLE", ">PRINT ANOTHER LINE HERE ALSO") == Title(
        "PRINT ANOTHER LINE HERE ALSO", line=3
    )
    assert stmt("PAGE 3") == Page((3,), line=3)
    assert stmt("PAGE") == Page((), line=3)
    assert stmt("PAGE 1,2") == Page((1, 2), line=3)
    with pytest.raises(GenieError, match=r"1967 p\.42"):
        stmt("PAGE 8")
    assert stmt("SET not SL^5, SL^9, SL^1, not SL^15") == SetLights(
        ((5, False), (9, True), (1, True), (15, False)), line=3
    )
    with pytest.raises(GenieError, match=r"1967 p\.44"):
        stmt("SET SL^16")
    with pytest.raises(GenieError, match=r"1967 p\.44"):
        stmt("SET SL^K")
    assert stmt("ERASE B,C,W") == Erase(("B", "C", "W"), line=3)
    assert stmt("DPUNCH A") == Io("DPUNCH", ("A",), line=3)
    for verb in ("INPUT", "OUTPUT", "ACCEPT", "DISPLAY"):
        assert stmt(f"{verb} A,B") == Io(verb, ("A", "B"), line=3)
    assert stmt("EXECUTE SCRIBE(A,L)") == Execute(
        ((Call("SCRIBE", (n("A"), n("L"))), None),), (), line=3
    )
    assert isinstance(stmt("EXECUTE PRESCRIBE(L)"), Execute)
    assert stmt(">L FORMAT dd") == Format("dd", line=3, label="L")


def test_format_text_line_is_not_a_label() -> None:
    (dset,) = parse(source("1967-example3.genie"), G67)
    examp = dset.programs[0]
    formats = {s.label: s for s in examp.body if isinstance(s, Format)}
    assert list(formats) == ["HEADER", "IN", "OUT"]
    assert formats["HEADER"].text.startswith("M        H")
    assert formats["OUT"].text.startswith(" " * 18 + "-ddddd.ddddd")
    assert not any(s.label == "M" for s in examp.body)
    # Call 33: 7, 8 and 8 text words of nine characters (1967 p.70).
    words = [-(-len(formats[k].text) // 9) for k in ("HEADER", "IN", "OUT")]
    assert words == [7, 8, 8]
    (rem,) = (s for s in examp.body if isinstance(s, Rem))
    assert rem.text.startswith("THIS IS THE DRIVER PROGRAM.")


def test_text_lines_are_1967_only() -> None:
    text = "    REM\nTHIS IS TEXT\n"
    (st,) = statements(text, dialect=G67)
    assert st.text == "REM\nTHIS IS TEXT"
    assert [s.text for s in statements(text)] == ["REM", "IS TEXT"]
    with pytest.raises(GenieError, match="tabs") as info:
        statements("    FORMAT\n\tdd\n", dialect=G67)
    assert info.value.line == 2
    with pytest.raises(GenieError, match="no text line"):
        statements("    TITLE\n", dialect=G67)


def test_several_elements_per_command() -> None:
    assert stmt("A_1 = 1, A_2 = 2") == Assign(
        (
            Equation(Sub("A", (Num(1),)), Num(1)),
            Equation(Sub("A", (Num(2),)), Num(2)),
        ),
        line=3,
    )
    with pytest.raises(GenieError, match=r"1964 p\.23"):
        stmt("A_1 = 1, A_2 = 2", dialect=G64)


def test_function_arguments() -> None:
    define = ("FUNCTIONS P,G",)
    want = Execute(((Call("P", (n("X"), n("G"))), None),), (), line=4)
    assert stmt("EXECUTE P(X,G)", define=define) == want
    assert stmt("EXECUTE P(X,(G))", define=define) == want
    assert stmt("EXECUTE P((G))", define=define) == Execute(
        ((Call("P", (n("G"),)), None),), (), line=4
    )
    # A function with arguments is still a call.
    assert stmt("EXECUTE P(G(X))", define=define) == Execute(
        ((Call("P", (Call("G", (n("X"),)),)), None),), (), line=4
    )
    with pytest.raises(GenieError, match=r"function G needs arguments"):
        stmt("A = G + 1", define=define)
    with pytest.raises(GenieError, match=r"1964 p\.12"):
        stmt("EXECUTE P(A,G)", define=define, dialect=G64)


def test_star_spacing_is_the_same_in_1967() -> None:
    # Review Focus 2 and planner's call 19: existing lexer behaviour.
    assert expr("3*8") == Num(3e8, "float")
    assert expr("3 *8") == BinOp("*", Num(3), Num(8))
    assert expr("3 * 8") == BinOp("*", Num(3), Num(8))
    s = stmt("WE=1*10")
    assert s == Assign((Equation(n("WE"), Num(1e10, "float")),), line=3)


def test_1967_names() -> None:
    assert stmt("I = 1") == Assign((Equation(n("I"), Num(1)),), line=3)
    assert stmt("PF = 2.0") == Assign(
        (Equation(n("PF"), Num(2.0, "float")),), line=3
    )
    assert stmt("X = 3.0") == Assign(
        (Equation(n("X"), Num(3.0, "float")),), line=3
    )
    assert stmt("P = Z") == Assign((Equation(n("P"), n("Z")),), line=3)
    for line in ("I = 1", "X = 3.0"):
        with pytest.raises(GenieError, match=r"1964 p\.7"):
            stmt(line, dialect=G64)
    # PF parses in 1964 and is refused by analysis (1964 p.34).
    (dset,) = parse(wrap("PF = 2.0"), G64)
    with pytest.raises(GenieError, match=r"1964 p\.34"):
        analyse_set(dset, G64)
    with pytest.raises(GenieError, match=r"1967 p\.47"):
        stmt("T7 = 1.0")
    with pytest.raises(GenieError, match=r"1967 p\.8"):
        stmt(">PRINT A = 1")
    # B6 and PF are private names in 1967 (p.8), parameters included.
    assert program(
        "    DEFINE\nF(PF,I).=SEQ\nEND\n    DEFINE\nLEAVE\n"
    ).params == ("PF", "I")


def test_il_parses_in_1967() -> None:
    # IL is not a 1967 name: IL^k parses, and analysis refuses it when IL
    # is not declared (planner's call 56).
    assert expr("IL^3") == Power(n("IL"), Num(3))


def test_complex_parses() -> None:
    # Milestone 3's Task 11: the complex constructs milestone 2 refused
    # parse (planner's calls 105, 106); code generation refuses them until
    # later tasks (tests/genie_complex_test.py).
    assert stmt("COMPLEX G") == Declare(("COMPLEX",), ("G",), line=3)
    assert stmt("INFER COMPLEX") == Infer(Type.COMPLEX, None, line=3)
    one, two = Num(1.0, "float"), Num(2.0, "float")
    assert expr("1.0+/2.0") == Complex(one, two)
    assert expr("1.0-/2.0") == Complex(one, Neg(two))
    let = stmt("LET CVAL=-3.2+/5.19")
    assert isinstance(let, Let)
    assert let.items[0].value == Complex(
        Num(-3.2, "float"), Num(5.19, "float")
    )
    with pytest.raises(GenieError, match=r"1967 p\.14"):
        stmt("INTEGER COMPLEX G")


def test_sixteen_equations_are_refused() -> None:
    eqs = ", ".join(f"A{k} = {k}" for k in range(1, 17))
    with pytest.raises(GenieError, match=r"1967 p\.76"):
        stmt(eqs)
    fifteen = ", ".join(f"A{k} = {k}" for k in range(1, 16))
    s = stmt(fifteen)
    assert isinstance(s, Assign)
    assert len(s.equations) == 15


def test_array_element_of_element() -> None:
    a_j = Sub("A", (n("J"),))
    assert expr("(A_J)_K") == ArrayRef(a_j, (n("K"),))
    assert expr("(A_J)_(K,L)") == ArrayRef(a_j, (n("K"), n("L")))


def test_conditional_stands_alone_in_1967() -> None:
    with pytest.raises(GenieError, match=r"1967 p\.31"):
        stmt("A = 1 if P, B = 2")
    assert isinstance(stmt("A = 1 if B=C, 2"), CondAssign)


def test_one_line_function_between_programs() -> None:
    text = (
        "    DEFINE\nF(A).=SEQ\nEND\nG(X)=X+1\nH(B).=SEQ\nEND\n"
        "    DEFINE\nLEAVE\n"
    )
    (dset,) = parse(text, G67)
    assert [f.name for f in dset.functions] == ["G"]
    assert [p.name for p in dset.programs] == ["F", "H"]

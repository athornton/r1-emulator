"""Tests for reading 1964 GENIE: dialects, source lines, lexer, parser."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from r1_emulator.asm import is_setu
from r1_emulator.era import Era
from r1_emulator.genie import Dialect, GenieError, dialect_for_era, parse
from r1_emulator.genie.dialect import ERA_REFUSED
from r1_emulator.genie.lexer import TokenKind, tokenize
from r1_emulator.genie.library import LIBRARY_1964, Shape, Type
from r1_emulator.genie.nodes import (
    Abs,
    And,
    Ap2,
    Assign,
    Bcd,
    BinOp,
    Call,
    CondAssign,
    Declare,
    DefinitionSet,
    Equation,
    Execute,
    Expr,
    Flag,
    For,
    Io,
    Jump,
    Let,
    Name,
    Neg,
    Num,
    Numbers,
    Or,
    Power,
    Program,
    Rel,
    Rem,
    Repeat,
    Stmt,
    Sub,
)
from r1_emulator.genie.source import Statement, statements

PROGRAMS = Path(__file__).parents[1] / "programs" / "genie"
G64 = Dialect.GENIE_1964


def source(name: str) -> str:
    return (PROGRAMS / name).read_text()


def wrap(*body: str, define: tuple[str, ...] = ()) -> str:
    """Return a definition set with one program F(D) holding BODY."""
    lines = ["    DEFINE", *(f"    {d}" for d in define), "F(D).=SEQ"]
    # A line starting ">" is typed at the margin.
    lines += [b[1:] if b.startswith(">") else f"    {b}" for b in body]
    lines += ["END", "    DEFINE", "LEAVE"]
    return "\n".join(lines) + "\n"


def body(text: str) -> tuple[Stmt, ...]:
    (dset,) = parse(text, G64)
    return dset.programs[0].body


def stmt(line: str, *, define: tuple[str, ...] = ()) -> Stmt:
    """Parse one statement inside a program and return it."""
    (only,) = body(wrap(line, define=define))
    return only


def expr(text: str, *, define: tuple[str, ...] = ()) -> Expr:
    """Parse TEXT as the right side of ``RESULT = TEXT``."""
    s = stmt(f"RESULT = {text}", define=define)
    assert isinstance(s, Assign)
    (eq,) = s.equations
    return eq.value


def at_line(stmts: tuple[Stmt, ...], line: int) -> Stmt:
    (found,) = [s for s in stmts if s.line == line]
    return found


def a(name: str) -> Name:
    return Name(name)


def test_dialect_for_era() -> None:
    assert dialect_for_era(None) is Dialect.GENIE_1967
    assert dialect_for_era(Era.Y1966) is Dialect.GENIE_1967
    assert dialect_for_era(Era.Y1968) is Dialect.GENIE_1967
    assert dialect_for_era(Era.Y1963) is Dialect.GENIE_1964
    for era in (Era.Y1961, Era.Y1962):
        with pytest.raises(GenieError) as info:
            dialect_for_era(era)
        assert info.value.message == ERA_REFUSED.format(year=int(era))
        assert info.value.line == 0
        assert str(info.value) == info.value.message


def test_genie_error_str() -> None:
    err = GenieError(7, "bad")
    assert (err.line, err.message, str(err)) == (7, "bad", "line 7: bad")


def test_statements_labels_and_continuations() -> None:
    stmts = statements(source("1964-poly.genie"))
    rem = next(s for s in stmts if s.text.startswith("REM"))
    assert rem.text.endswith(" OR 3 ON INDICATES J")
    assert rem.line == 3
    one = next(s for s in stmts if s.label == "ONE")
    assert one == Statement(6, "ONE", "P=Q+1.0", margin=True)
    head = next(s for s in stmts if "SEQ" in s.text)
    assert head == Statement(2, "", "POLY(P,Q).=SEQ", margin=True)
    slf = [s for s in stmts if s.text.startswith("SLF")]
    assert len(slf) == 3
    assert all(s.label == "" and not s.margin for s in slf)


def test_statements_tabs_count_four_columns() -> None:
    text = "\tDEFINE\nL\tA=1\n\t\t\tB\n  C\n"
    assert statements(text) == [
        Statement(1, "", "DEFINE", margin=False),
        Statement(2, "L", "A=1 B", margin=True),
        Statement(4, "", "C", margin=False),
    ]


def test_label_needs_a_statement() -> None:
    with pytest.raises(GenieError, match="LOOP has no statement"):
        body(wrap(">LOOP"))


def test_continuation_needs_a_statement() -> None:
    with pytest.raises(GenieError, match="line 1"):
        statements("            A=1\n")


def test_margin_label_rule() -> None:
    (result,) = statements("RESULT = A+B\n")
    assert (result.label, result.text) == ("", "RESULT = A+B")
    (one,) = statements("ONE P=Q+1.0\n")
    assert (one.label, one.text) == ("ONE", "P=Q+1.0")
    for text in ("END", "LEAVE", "DEFINE", "F(A,B) = A+B", "G.=SEQ"):
        (s,) = statements(text + "\n")
        assert (s.label, s.text, s.margin) == ("", text, True)


def test_unary_minus_binds_before_power() -> None:
    assert expr("-A^B") == Power(Neg(a("A")), a("B"))
    assert expr("-(A^B)") == Neg(Power(a("A"), a("B")))


def test_implied_multiplication() -> None:
    assert expr("ab") == BinOp("*", a("a"), a("b"))
    m5ef = BinOp("*", BinOp("*", a("M5"), a("e")), a("f"))
    assert expr("M5ef") == m5ef
    assert expr("w10") == BinOp("*", a("w"), Num(10))
    assert expr("1.001GA") == BinOp("*", Num(1.001, "float"), a("GA"))
    assert expr("SCLR V1") == BinOp("*", a("SCLR"), a("V1"))
    assert expr("Pt4p") == BinOp("*", a("Pt4"), a("p"))
    assert expr("AB") == a("AB")


def test_star_is_power_point_only_inside_a_number() -> None:
    assert expr("2*3") == Num(2000.0, "float")
    assert expr("3.0*-8") == Num(3e-8, "float")
    assert expr("2 * 3") == BinOp("*", Num(2), Num(3))
    assert expr("FN*GA") == BinOp("*", a("FN"), a("GA"))
    assert expr("2 *3") == BinOp("*", Num(2), Num(3))
    assert expr("2* 3") == BinOp("*", Num(2), Num(3))


def test_numbers() -> None:
    assert expr(".3") == Num(0.3, "float")
    assert expr("3.") == Num(3.0, "float")
    assert expr("+777") == Num(0o777, "octal")
    assert expr("A+777") == BinOp("+", a("A"), Num(777, "int"))
    assert expr("-3") == Neg(Num(3))
    assert expr("A*+17") == BinOp("*", a("A"), Num(0o17, "octal"))


def test_number_limits() -> None:
    with pytest.raises(GenieError, match=r"1964 p\.8"):
        expr("16384")
    assert expr("16383") == Num(16383)
    with pytest.raises(GenieError, match=r"1964 p\.8"):
        expr("1.0*71")
    with pytest.raises(GenieError, match=r"1964 p\.8"):
        expr("+18")
    with pytest.raises(GenieError, match=r"1964 p\.8"):
        expr("+1234567012345670123")


def test_tokens() -> None:
    kinds = [t.kind for t in tokenize("CC=#ONE if x !<= -.5, +12")]
    assert kinds == [
        TokenKind.NAME,
        TokenKind.OP,
        TokenKind.HASH_NAME,
        TokenKind.WORD,
        TokenKind.NAME,
        TokenKind.OP,
        TokenKind.OP,
        TokenKind.FLOAT,
        TokenKind.OP,
        TokenKind.OCTAL,
        TokenKind.END,
    ]
    hash_name = tokenize("# LOOP")[0]
    assert (hash_name.kind, hash_name.text) == (TokenKind.HASH_NAME, "LOOP")
    assert [t.text for t in tokenize("ifx")][:3] == ["i", "f", "x"]


def test_name_before_paren_multiplies_unless_function() -> None:
    newtn = body(source("1964-newtn.genie"))
    s = next(
        s
        for s in newtn
        if isinstance(s, Assign)
        and s.equations[0].target == a("GA")
        and isinstance(s.equations[0].value, BinOp)
        and s.equations[0].value.op == "-"
    )
    value = s.equations[0].value
    assert isinstance(value, BinOp)
    assert value.right == BinOp(
        "/",
        BinOp("*", a("FN"), BinOp("-", a("GA"), a("GO"))),
        a("DELF"),
    )
    (subr,) = parse(source("1964-subr.genie"), G64)
    (remnd,) = subr.functions
    assert remnd.value == BinOp(
        "-",
        BinOp("/", a("A"), a("B")),
        Call("INT", (BinOp("/", a("A"), a("B")),)),
    )
    secant = at_line(subr.programs[0].body, 18)
    assert isinstance(secant, Assign)
    assert secant.equations[0].value == BinOp(
        "/", Num(1.0, "float"), Call("COS", (Sub("V1", (a("j"),)),))
    )
    assert expr("SIN X2") == Call("SIN", (a("X2"),))
    assert expr("G(A)") == BinOp("*", a("G"), a("A"))
    assert expr("G(A)", define=("FUNCTION G",)) == Call("G", (a("A"),))


def test_subscripts_and_powers() -> None:
    assert expr("V1_j") == Sub("V1", (a("j"),))
    assert expr("COEF_(J,M)") == Sub("COEF", (a("J"), a("M")))
    assert expr("SL^1") == Power(a("SL"), Num(1))
    assert expr("Q^(K+1)") == Power(a("Q"), BinOp("+", a("K"), Num(1)))
    assert expr("Q^2+Q") == BinOp("+", Power(a("Q"), Num(2)), a("Q"))
    assert expr("a^2y") == BinOp("*", Power(a("a"), Num(2)), a("y"))
    assert expr("|A-B|") == Abs(BinOp("-", a("A"), a("B")))
    assert expr("A_1 B_2") == BinOp(
        "*", Sub("A", (Num(1),)), Sub("B", (Num(2),))
    )
    with pytest.raises(GenieError, match="five"):
        expr("A_(1,2,3,4,5,6)")


def test_vector_with_two_subscripts_parses() -> None:
    # 1964 p.22 rule 9: any operand may take up to five subscripts.
    s = stmt("A = V_(J,M)", define=("VECTOR V",))
    assert s == Assign((Equation(a("A"), Sub("V", (a("J"), a("M")))),), line=4)


def test_newtn_horner_step_has_one_subscript() -> None:
    newtn = body(source("1964-newtn.genie"))
    assert at_line(newtn, 12) == Assign(
        (
            Equation(
                a("FN"),
                BinOp(
                    "+",
                    Sub("COEF", (a("M"),)),
                    BinOp("*", a("FN"), a("GA")),
                ),
            ),
        ),
        line=12,
    )


def test_command_forms() -> None:
    (subr,) = parse(source("1964-subr.genie"), G64)
    stmts = subr.programs[0].body
    arnd = at_line(stmts, 10)
    assert isinstance(arnd, Jump)
    ((label, pred),) = arnd.cases
    assert label == "ARND"
    assert pred == Or(
        Rel("/=", a("LNG1"), a("LNG2")), Rel("<=", a("LNG1"), Num(0))
    )
    compa = at_line(stmts, 20)
    assert compa == Jump(
        (("COMPA", Rel("<=", a("j"), a("LNG1"))), ("COMPB", None)),
        line=20,
    )
    vprime = at_line(stmts, 29)
    assert isinstance(vprime, CondAssign)
    assert vprime.target == Sub("VPRIME", (a("j"),))
    assert [c[1] is None for c in vprime.cases] == [False, False, True]
    assert vprime.cases[1] == (
        Num(0),
        Rel("<", Abs(Sub("V2", (a("j"),))), Num(0.05, "float")),
    )
    lengths = at_line(stmts, 9)
    assert lengths == Assign(
        (
            Equation(a("LNG1"), Call("LENGTH", (a("V1"),))),
            Equation(a("LNG2"), Call("LENGTH", (a("V2"),))),
        ),
        line=9,
    )
    cond = stmt("EXECUTE A(P) if a<b+c, B(Q)")
    assert cond == Execute(
        (
            (
                Call("A", (a("P"),)),
                Rel("<", a("a"), BinOp("+", a("b"), a("c"))),
            ),
            (Call("B", (a("Q"),)), None),
        ),
        (),
        line=3,
    )
    compound = stmt("EXECUTE SUM(x,y), x=2a/b, y=ab, b=4")
    assert compound == Execute(
        ((Call("SUM", (a("x"), a("y"))), None),),
        (
            Equation(a("x"), BinOp("/", BinOp("*", Num(2), a("a")), a("b"))),
            Equation(a("y"), BinOp("*", a("a"), a("b"))),
            Equation(a("b"), Num(4)),
        ),
        line=3,
    )


def test_other_statements() -> None:
    (subr,) = parse(source("1964-subr.genie"), G64)
    stmts = subr.programs[0].body
    assert stmts[0] == Rem("THIS IS A SAMPLE PROGRAM", line=6)
    assert stmts[1] == Declare(("INTEGER",), ("LNG1", "LNG2", "j"), line=7)
    let = stmts[2]
    assert isinstance(let, Let)
    ((name, value, address),) = (
        (i.name, i.value, i.address) for i in let.items
    )
    assert (name, value, address) == ("HALFPI", Num(1.570796, "float"), False)
    assert at_line(stmts, 28) == For("j", Num(1), Num(1), a("LNG2"), line=28)
    assert at_line(stmts, 31) == Repeat(line=31)
    assert at_line(stmts, 33) == Io(
        "PRINT", ("SCLR", "DPROD", "V1", "SCNT", "VPRIME"), line=33
    )
    lets = stmt("LET A=3, z=5.41, #PROG=+247, MASK=+777777077, t=TRUE")
    assert isinstance(lets, Let)
    assert [(i.name, i.value, i.address) for i in lets.items] == [
        ("A", Num(3), False),
        ("z", Num(5.41, "float"), False),
        ("PROG", Num(0o247, "octal"), True),
        ("MASK", Num(0o777777077, "octal"), False),
        ("t", a("TRUE"), False),
    ]
    neg = stmt("LET C=-2.5, COUNT=B5")
    assert isinstance(neg, Let)
    assert [i.value for i in neg.items] == [Num(-2.5, "float"), a("B5")]
    assert stmt(">CONST NUMBERS 36.5, -2*8, 6, +774777") == Numbers(
        (
            Num(36.5, "float"),
            Num(-2e8, "float"),
            Num(6),
            Num(0o774777, "octal"),
        ),
        line=3,
        label="CONST",
    )
    for verb in ("DATA", "PRINT", "PUNCH", "READ"):
        assert stmt(f"{verb} A, b") == Io(verb, ("A", "b"), line=3)
    with pytest.raises(GenieError, match=r"1964 p\.31"):
        stmt("PRINT A_1")
    assert stmt(">MESS1 BCD TEMPUS FUGIT") == Bcd(
        "TEMPUS FUGIT", line=3, label="MESS1"
    )
    assert stmt("A = B if EOV") == CondAssign(
        a("A"), ((a("B"), Flag("EOV")),), line=3
    )


def test_predicates() -> None:
    s = stmt("A = 1.0 if (B <= C or |C+D| /= 3.72) and SL^5+not(SL^n), 3.0")
    assert isinstance(s, CondAssign)
    pred = s.cases[0][1]
    assert isinstance(pred, And)
    assert isinstance(pred.l, Or)
    assert isinstance(pred.r, BinOp)
    with pytest.raises(GenieError, match=r"1964 p\.25"):
        stmt("A = 1.0 if B < C < D")
    with pytest.raises(GenieError, match=r"1964 p\.26"):
        stmt("A = 1.0 if not EOV")
    with pytest.raises(GenieError, match=r"1964 p\.25"):
        stmt("A = 1.0 if B < C, 2.0, 3.0")
    with pytest.raises(GenieError, match=r"1964 p\.26"):
        stmt("A = 1.0 if B < C, D = 2.0")


def test_eov_and_neo_are_not_operands() -> None:
    for line in ("A = EOV", "A = NEO+1", "A = 1.0 if EOV+1 = 2"):
        with pytest.raises(GenieError, match=r"stand only as predicates"):
            stmt(line)


def test_not_of_a_relation_is_refused() -> None:
    # 1964 p.23 rule 12: not inflects a Boolean operand; p.25 joins
    # predicates only with and/or.
    with pytest.raises(GenieError, match=r"1964 p\.23, p\.25"):
        stmt("A = 1.0 if not (B<C)")
    assert isinstance(stmt("A = 1.0 if not(SL^2)"), CondAssign)


def test_ap2_lines_are_recognised() -> None:
    (subr,) = parse(source("1964-subr.genie"), G64)
    stmts = subr.programs[0].body
    arnd = at_line(stmts, 14)
    assert arnd == Ap2("SLN     +40000", line=14, label="ARND")
    assert isinstance(at_line(stmts, 26), Rem)
    assert isinstance(at_line(stmts, 31), Repeat)
    assert isinstance(at_line(stmts, 33), Io)
    assert isinstance(at_line(stmts, 13), Jump)
    assert isinstance(stmt("-Z TRA *+136,U->R"), Ap2)
    assert isinstance(stmt("+45061 #15"), Ap2)
    assert isinstance(stmt("IF(POS)SKP 2"), Ap2)
    # A LET of five octal digits makes an operation code for later lines.
    let_op = body(wrap("LET #QSR=+45061", "QSR 15"))
    assert isinstance(let_op[1], Ap2)
    # A register form first needs an operation code second.
    assert isinstance(stmt("T4 ADD X5"), Ap2)
    with pytest.raises(GenieError, match="cannot read 'FOO' here"):
        stmt("T4 FOO X5")


def test_historical_programs_parse() -> None:
    (poly,) = parse(source("1964-poly.genie"), G64)
    assert isinstance(poly, DefinitionSet)
    assert [p.name for p in poly.programs] == ["POLY"]
    assert poly.programs[0] == Program(
        "POLY", ("P", "Q"), poly.programs[0].body, 2
    )
    (subr,) = parse(source("1964-subr.genie"), G64)
    assert [f.name for f in subr.functions] == ["REMND"]
    assert subr.functions[0].params == ("A", "B")
    assert [p.name for p in subr.programs] == ["SUBR"]
    assert subr.programs[0].params == ("SCLR", "V1", "V2", "SCNT", "VPRIME")
    assert [d.words for d in subr.declarations] == [("VECTOR",), ("FUNCTION",)]
    (newtn,) = parse(source("1964-newtn.genie"), G64)
    assert [p.name for p in newtn.programs] == ["NEWTN"]


def test_several_sets_and_one_line_functions() -> None:
    text = """\
    DEFINE
    FUNCTION f
    f(x,y)=3ax+a^2y, a=2+x
    DEFINE
    DEFINE
G(D).=SEQ
END
    DEFINE
LEAVE
"""
    first, second = parse(text, G64)
    (f,) = first.functions
    assert f.equations == (Equation(a("a"), BinOp("+", Num(2), a("x"))),)
    assert [p.name for p in second.programs] == ["G"]
    with pytest.raises(GenieError, match="LEAVE"):
        parse("    DEFINE\n    DEFINE\n", G64)
    with pytest.raises(GenieError, match="DEFINE"):
        parse("A=1\n", G64)


def test_1967_dialect_parses() -> None:
    text = wrap("GO TO L", ">L I = 1", define=("REAL X",))
    (dset,) = parse(text, Dialect.GENIE_1967)
    assert dset.declarations == (Declare(("REAL",), ("X",), line=2),)
    jump, assign = dset.programs[0].body
    assert jump == Jump((("L", None),), line=4)
    assert assign == Assign((Equation(a("I"), Num(1)),), line=5, label="L")


@pytest.mark.parametrize(
    ("line", "construct"),
    [
        ("GO TO L", "GO TO"),
        ("A = 1.0+/2.0", "+/"),
        ("TITLE A", "TITLE"),
        ("PAGE 3", "PAGE"),
        ("SET SL^1", "SET"),
        ("ACCEPT A", "ACCEPT"),
        ("DISPLAY A", "DISPLAY"),
        ("DPUNCH A", "DPUNCH"),
        ("INPUT A", "INPUT"),
        ("OUTPUT A", "OUTPUT"),
        ("INFER REAL", "INFER"),
        ("COMPLEX A", "COMPLEX"),
        ("ARRAY A", "ARRAY"),
        ("INTEGER ARRAY A", "ARRAY"),
        ("ERASE A", "ERASE"),
        (">L FORMAT dd", "FORMAT"),
        ("EXECUTE SCRIBE(A,L)", "SCRIBE"),
    ],
)
def test_1967_constructs_are_refused(line: str, construct: str) -> None:
    with pytest.raises(GenieError) as info:
        stmt(line)
    assert info.value.message == f"{construct} is 1967 GENIE"
    assert info.value.line == 3


def test_1967_go_to_message_exactly() -> None:
    with pytest.raises(GenieError) as info:
        stmt("GO TO L")
    assert info.value.message == "GO TO is 1967 GENIE"


@pytest.mark.parametrize(
    ("kind", "construct"), [("RSEQ", ".=RSEQ"), ("ORG", ".=ORG")]
)
def test_1967_program_kinds_are_refused(kind: str, construct: str) -> None:
    text = f"    DEFINE\nF(A).={kind}\nEND\n    DEFINE\nLEAVE\n"
    with pytest.raises(GenieError) as info:
        parse(text, G64)
    assert info.value.message == f"{construct} is 1967 GENIE"
    assert info.value.line == 2


def test_names_that_are_1967_keywords_stay_names_in_1964() -> None:
    assert stmt("PAGE = 3") == Assign((Equation(a("PAGE"), Num(3)),), line=3)


def test_relation_outside_predicate_is_refused() -> None:
    message = "relations stand only in predicates in 1964 GENIE (1964 p.25)"
    with pytest.raises(GenieError, match=re.escape(message)):
        stmt("B = A < C")
    with pytest.raises(GenieError, match=r"1964 p\.25"):
        stmt("B = (A < C) + D")


def test_one_element_store_per_command() -> None:
    with pytest.raises(GenieError, match=r"1964 p\.23"):
        stmt("A_1 = 1, A_2 = 2")
    assert isinstance(stmt("A_1 = 1, B_2 = 2"), Assign)


def test_vocabulary_names_are_refused() -> None:
    for text in (
        wrap("X = 1.0"),
        wrap("INTEGER I"),
        wrap("A = U+1"),
        wrap("FOR R = 1,1,3", "REPEAT"),
        wrap(">Z A=1"),
        "    DEFINE\nF(S).=SEQ\nEND\n    DEFINE\nLEAVE\n",
        "    DEFINE\n    VECTOR SIN\n    DEFINE\nLEAVE\n",
    ):
        with pytest.raises(GenieError, match=r"1964 p\.7"):
            parse(text, G64)
    # Fast registers keep their manual uses (1964 p.34, p.29).
    assert isinstance(stmt("T6 = A+B"), Assign)
    assert isinstance(stmt("FOR B3 = 1,1,3"), For)


def test_library_1964() -> None:
    assert LIBRARY_1964["LENGT"].codeword == 0o210
    assert LIBRARY_1964["ROW"].codeword == 0o210
    assert LIBRARY_1964["VSPAC"].explicit_only
    assert LIBRARY_1964["VSPAC"].args == (Shape.VECTOR, Shape.SCALAR)
    assert LIBRARY_1964["SIN"].result is Type.FLOAT
    assert not LIBRARY_1964["SIN"].explicit_only
    assert sorted(f.codeword for f in LIBRARY_1964.values()) == [
        0o200,
        0o201,
        0o202,
        0o203,
        0o204,
        0o205,
        0o206,
        0o207,
        0o210,
        0o210,
        0o211,
        0o213,
        0o214,
        0o217,
        0o224,
        0o225,
        0o227,
        0o230,
    ]


def test_is_setu() -> None:
    assert all(is_setu(t) for t in ("T4", "-Z", "|U|", "B1", "CC", "12"))
    assert not any(is_setu(t) for t in ("", "SLN", "FOO", "REM", "A"))


def test_single_fast_parameter_is_accepted() -> None:
    # A single fast parameter is a register used as itself (1964 p.77).
    for reg in ("T5", "B4"):
        text = f"    DEFINE\nF({reg}).=SEQ\nEND\n    DEFINE\nLEAVE\n"
        (dset,) = parse(text, G64)
        assert dset.programs[0].params == (reg,)


def test_fast_parameter_refusals() -> None:
    for params in ("T7", "B1", "B6", "PF", "SL", "Z", "T5,A", "A,B4"):
        text = f"    DEFINE\nF({params}).=SEQ\nEND\n    DEFINE\nLEAVE\n"
        with pytest.raises(GenieError, match=r"1964 p\.7"):
            parse(text, G64)

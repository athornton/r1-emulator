"""Tests for 1967 GENIE complex numbers (milestone 3, Tasks 11-19)."""

from __future__ import annotations

import math
from typing import Any

import pytest

from r1_emulator.asm import assemble
from r1_emulator.cpu import Halt, Machine
from r1_emulator.genie import Dialect, GenieError, parse
from r1_emulator.genie.analyse import (
    ProgramInfo,
    Shape,
    Storage,
    Type,
    analyse_set,
)
from r1_emulator.genie.compiler import compile_source
from r1_emulator.genie.library import (
    COMPLEX_FORMS_1967,
    GENERIC_COMPLEX,
    GENERIC_NONSCALAR,
    VOCABULARY_1967,
)
from r1_emulator.genie.nodes import (
    Assign,
    BinOp,
    Call,
    Complex,
    Declare,
    Execute,
    Expr,
    Infer,
    Name,
    Neg,
    Num,
    Stmt,
    Sub,
)
from r1_emulator.genie.runtime67 import install67
from r1_emulator.spirel import Spirel1968
from r1_emulator.word import float_value, float_word, int_to_word

G67 = Dialect.GENIE_1967
NOT_YET = "not implemented yet: complex code generation (milestone 3)"


def wrap(*body: str, define: tuple[str, ...] = (), head: str = "F(D)") -> str:
    """Return a definition set with one program HEAD holding BODY.

    A body line starting with ``>`` is placed at the margin, without it.
    """
    lines = [
        "    DEFINE",
        *(f"    {d}" for d in define),
        f"{head}.=SEQ",
        *(b[1:] if b.startswith(">") else f"    {b}" for b in body),
        "END",
        "    DEFINE",
        "LEAVE",
    ]
    return "\n".join(lines) + "\n"


def stmt(line: str, define: tuple[str, ...] = ()) -> Stmt:
    (dset,) = parse(wrap(line, define=define), G67)
    (only,) = dset.programs[0].body
    return only


def value(line: str, define: tuple[str, ...] = ()) -> Expr:
    s = stmt(line, define)
    assert isinstance(s, Assign)
    return s.equations[0].value


def info(*body: str, define: tuple[str, ...] = ()) -> ProgramInfo:
    (dset,) = parse(wrap(*body, define=define), G67)
    (found,) = analyse_set(dset, G67)
    return found


def error(*body: str, define: tuple[str, ...] = ()) -> str:
    with pytest.raises(GenieError) as err:
        info(*body, define=define)
    return str(err.value)


def n(name: str) -> Name:
    return Name(name)


# ------------------------------------------------------------ parsing


def test_complex_declarations_parse() -> None:
    assert stmt("COMPLEX G") == Declare(("COMPLEX",), ("G",), line=3)
    assert stmt("COMPLEX VECTOR V") == Declare(
        ("COMPLEX", "VECTOR"), ("V",), line=3
    )
    assert stmt("COMPLEX MATRIX A,B") == Declare(
        ("COMPLEX", "MATRIX"), ("A", "B"), line=3
    )
    assert stmt("INFER COMPLEX") == Infer(Type.COMPLEX, None, line=3)
    assert stmt("INFER MATRIX COMPLEX") == Infer(
        Type.COMPLEX, Shape.MATRIX, line=3
    )
    # "Not more than one declaration in each group": the rule is printed
    # on 1967 p.14, after p.13's list of the type words.
    with pytest.raises(GenieError, match=r"1967 p\.14"):
        stmt("INTEGER COMPLEX X")
    p = info("H = 2.0", define=("COMPLEX G", "COMPLEX MATRIX M"))
    assert (p.symbols["G"].type, p.symbols["G"].storage) == (
        Type.COMPLEX,
        Storage.EXTERNAL,
    )
    assert (p.symbols["M"].type, p.symbols["M"].shape) == (
        Type.COMPLEX,
        Shape.MATRIX,
    )
    assert info("COMPLEX H", "H = 2.0").symbols["H"].type is Type.COMPLEX
    # INFER COMPLEX types a name first on the right (1967 p.14).
    p = info("INFER COMPLEX", "X = Y")
    assert p.symbols["Y"].type is Type.COMPLEX
    with pytest.raises(GenieError, match="COMPLEX is 1967 GENIE"):
        parse(wrap("COMPLEX G"), Dialect.GENIE_1964)


def test_complex_let() -> None:
    p = info("LET CVAL=-3.2+/5.19", "LET P=1-/2", "LET POLE=1+/0", "X = 1.0")
    cval = p.symbols["CVAL"]
    assert (cval.type, cval.shape, cval.storage) == (
        Type.COMPLEX,
        Shape.SCALAR,
        Storage.CONSTANT,
    )
    assert cval.pair == (-3.2, 5.19)
    assert p.symbols["P"].pair == (1.0, -2.0)
    assert p.symbols["POLE"].pair == (1.0, 0.0)
    assert info("LET P=1-/-2", "X = 1.0").symbols["P"].pair == (1.0, 2.0)
    assert info("COMPLEX G", "LET G=1+/2", "X = G").symbols["G"].pair
    assert "declared otherwise (1967 p.18)" in error("INTEGER K", "LET K=1+/2")
    assert "1967 p.18" in error("LET K=+777+/1")
    assert "G is complex (1967 p.96)" in error("COMPLEX G", "LET G=T4")
    with pytest.raises(GenieError, match=r"\+/ is 1967 GENIE"):
        parse(wrap("LET K=1+/2"), Dialect.GENIE_1964)


def test_plus_slash_grammar() -> None:
    # Planner's call 105 (1967 p.23).
    assert value("G = A+/B") == Complex(n("A"), n("B"))
    assert value("G = (A+B)+/C") == Complex(BinOp("+", n("A"), n("B")), n("C"))
    assert value("G = X + (A+/B)") == BinOp(
        "+", n("X"), Complex(n("A"), n("B"))
    )
    larger = r"x\+/y in a larger formula must be in parentheses \(1967 p\.23\)"
    for line in (
        "G = X + A+/B",
        "G = A+/B + X",
        "G = A+/B*C",
        "G = A*B+/C",
        "G = A+/B^2",
        "G = A+/-B",
        "G = A^2+/B",
    ):
        with pytest.raises(GenieError, match=larger):
            stmt(line)
    # A signed number is an operand, as LET's -3.2+/5.19 (p.18); so is a
    # primary: a call or an element.
    assert value("G = -3.2+/5.19") == Complex(
        Neg(Num(3.2, "float")), Num(5.19, "float")
    )
    assert value("G = 1+/-2") == Complex(Num(1), Neg(Num(2)))
    assert value("G = SIN(X)+/A_2", define=("VECTOR A",)) == Complex(
        Call("SIN", (n("X"),)), Sub("A", (Num(2),))
    )
    # -/ is x+/(-y); the parser joins - directly followed by /.
    assert value("G = A-/B") == Complex(n("A"), Neg(n("B")))
    minus = value("G = A-/B")
    assert isinstance(minus, Complex)
    assert minus.minus
    assert value("G = A - B") == BinOp("-", n("A"), n("B"))
    # x+/y alone is a whole argument.
    assert value("G = SQR(A+/B)") == Call("SQR", (Complex(n("A"), n("B")),))


def test_minus_slash_scalars_only() -> None:
    vectors = ("VECTOR V,U", "COMPLEX VECTOR W")
    assert "x-/y joins scalars only (1967 p.23)" in error(
        "W = V-/U", define=vectors
    )
    p = info("W = V+/U", define=vectors)
    assert p.symbols["W"].type is Type.COMPLEX
    assert "the parts of x+/y have the same shape" in error(
        "W = V+/X", define=vectors
    )
    assert "x+/y joins integer or floating point operands (1967 p.23)" in (
        error("COMPLEX G", "H = G+/1.0")
    )
    assert "x-/y joins integer or floating point" in error("H = TRUE-/1")
    # (A+/B)+/C parses, and its operand is complex.
    assert "x+/y joins integer or floating point" in error("G = (A+/B)+/C")
    p = info("H = 1-/X")
    assert (p.symbols["H"].type, p.symbols["H"].shape) == (
        Type.COMPLEX,
        Shape.SCALAR,
    )


def test_complex_types() -> None:
    p = info("COMPLEX G", "X = G*2", "Y = G+1.0", "Z1 = -G", "W = G^2")
    for name in ("X", "Y", "Z1", "W"):
        assert p.symbols[name].type is Type.COMPLEX
    assert info("COMPLEX G", "X = 2^G").symbols["X"].type is Type.COMPLEX
    assert "1967 p.26" in error("COMPLEX G", "T = G < 1.0")
    assert "1967 p.26" in error("COMPLEX G", "CC = #END if G = 1.0")
    abs_text = (
        "|...| applies to integer or floating point operands (1967 p.27)"
    )
    assert abs_text in error("COMPLEX G", "X = |G|")
    matrices = ("COMPLEX MATRIX A,C", "MATRIX B")
    p = info("C = A*B", "C = A + B", "C = B/(1.0+/1.0)", define=matrices)
    assert p.symbols["C"].type is Type.COMPLEX
    assert "1967 p.25" in error("C = A^2", define=matrices)
    assert "Boolean operands combine only with Boolean" in error(
        "T = TRUE + (1.0+/2.0)"
    )
    assert "subscripts are integer scalars" in error(
        "COMPLEX G", "X = B_G", define=("VECTOR B",)
    )


def test_complex_into_real_is_an_error() -> None:
    # Review Focus 1, planner's call 102: a two-word store over one word.
    assert error("COMPLEX G", "X = 1.0", "X = G") == (
        "line 5: X is floating point; a complex value cannot be stored in "
        "it (1967 p.96)"
    )
    assert error("COMPLEX G", "REAL X", "X = G").endswith(
        "X is floating point; a complex value cannot be stored in it "
        "(1967 p.96)"
    )
    for body, define, text in [
        (("COMPLEX G", "INTEGER K", "K = G"), (), "K is integer"),
        (("COMPLEX G", "B_1 = G"), ("VECTOR B",), "B is floating point"),
        (("COMPLEX G", "B = G*B"), ("VECTOR B",), "B is floating point"),
        (("COMPLEX G", "T4 = G"), (), "T4 is floating point"),
        (("COMPLEX G", "RESULT = G"), ("FUNCTION F",), "RESULT is floating"),
        (("COMPLEX G", "T = FALSE", "T = G"), (), "T is Boolean"),
        (("X = 1.0", "X = 1.0+/2.0"), (), "X is floating point"),
        (("X = 1.0", "X = 1.0 if D = 1.0, 1.0+/2.0"), (), "X is floating"),
        (
            ("X = 1.0", "EXECUTE MSPACE(M,2,2), X = 1+/2"),
            ("MATRIX M",),
            "X is floating point",
        ),
        (
            ("X = 1.0", "X = SQR(-1.0+/0.0)"),
            (),
            "X is floating point",
        ),
    ]:
        message = error(*body, define=define)
        assert text in message, (body, message)
        assert "a complex value cannot be stored in it (1967 p.96)" in message


def test_complex_for_elements() -> None:
    # "All elements must be scalars, either integer or floating point"
    # (1967 p.33).
    text = "the elements of FOR are integer or floating point (1967 p.33)"
    assert text in error("COMPLEX G", "FOR G = 1.0, 1.0, 2.0", "REPEAT")
    assert text in error("FOR P = 1.0+/1.0, 1.0, 2.0", "REPEAT")
    assert text in error("FOR P = 1.0, 1.0+/0.0, 2.0", "REPEAT")


def test_real_into_complex_is_commented() -> None:
    # Planner's call 102: the p.96 comment; the value is made complex.
    p = info("COMPLEX G", "G = 2.0")
    assert p.comments == [
        (
            "line 4: equating unlike types: G is complex, right side is "
            "floating point"
        )
    ]
    assert info("COMPLEX G", "G = 1.0+/2.0").comments == []
    # The code is Task 13's.
    with pytest.raises(GenieError) as err:
        compile_source(wrap("COMPLEX G", "G = 2.0"), G67)
    assert (err.value.line, err.value.message) == (4, NOT_YET)


def _call(p: ProgramInfo, k: int = 0) -> Call:
    """Return the call on the right of the Kth statement of P's body."""
    st = p.body[k]
    if isinstance(st, Execute):
        return st.cases[0][0]
    assert isinstance(st, Assign)
    found = st.equations[0].value
    assert isinstance(found, Call)
    return found


def test_generic_switching() -> None:
    # Planner's call 110 (LIB67 p.1-9).
    define = ("COMPLEX MATRIX B", "COMPLEX VECTOR V", "COMPLEX G")
    p = info("L = ROW(B)", define=define)
    assert _call(p).name == "CROW"
    assert p.symbols["L"].type is Type.INTEGER
    assert _call(info("EXECUTE MSPACE(B,2,2)", define=define)).name == "CMSPA"
    p = info("X = SQR(G)", define=define)
    assert _call(p).name == "CSQR"
    assert p.symbols["X"].type is Type.COMPLEX
    p = info("R = RE(V)", define=(*define, "VECTOR R"))
    assert _call(p).name == "MRE"
    assert (p.symbols["R"].type, p.symbols["R"].shape) == (
        Type.FLOAT,
        Shape.VECTOR,
    )
    assert error("X = FIX(G)", define=define).endswith(
        "FIX has no complex form (LIB67 p.8)"
    )
    # RE, IM and MOD of a scalar keep their names, with a real result.
    for name in ("RE", "IM", "MOD"):
        p = info(f"X = {name}(G)", define=define)
        assert _call(p).name == name
        assert p.symbols["X"].type is Type.FLOAT
    p = info(
        "H = CONJ(G)", "W = ITIMES(V)", define=(*define, "COMPLEX VECTOR W")
    )
    assert _call(p).name == "CONJ"
    assert _call(p, 1).name == "MITIM"
    assert p.symbols["H"].type is Type.COMPLEX
    assert "takes a complex argument (LIB67 p.3)" in error("X = RE(1.0)")
    assert "MOD takes a complex scalar" in error("X = MOD(V)", define=define)
    p = info(
        "A = INV(B)",
        "A = TRAN(B)",
        "W = SOLN(B,V)",
        "H = DET(B)",
        "K = LENGTH(V)",
        "EXECUTE VSPACE(V,3)",
        "EXECUTE MTAKE(B,2,3,2)",
        define=(*define, "COMPLEX MATRIX A", "COMPLEX VECTOR W"),
    )
    assert [_call(p, k).name for k in range(7)] == [
        *("CINV", "CTRAN", "CSOLN", "CDET", "CLENG", "CVSPA", "CMTAK"),
    ]
    assert p.symbols["H"].type is Type.COMPLEX
    assert p.symbols["K"].type is Type.INTEGER
    assert error("X = MEAN(V)", define=define).endswith(
        "MEAN has no complex form (LIB67 p.8)"
    )
    assert "MINDEX has no complex form" in error(
        "EXECUTE MINDEX(1,1,V)", define=define
    )
    # Every form named is in the 1967 vocabulary (p.8).
    for form in [*GENERIC_COMPLEX.values(), *GENERIC_NONSCALAR.values()]:
        assert form in VOCABULARY_1967
    assert set(GENERIC_COMPLEX.values()) <= set(COMPLEX_FORMS_1967)
    # A complex form named by the program is still not implemented.
    assert "not implemented yet: CSQR (milestone 3)" in error(
        "X = CSQR(G)", define=define
    )


def test_complex_function_declarations() -> None:
    # Planner's call 106; "BOOLEAN MATRIX FUNCTION F is a legal statement"
    # (1967 p.14), one word of each group, so the complex forms are too.
    assert stmt("COMPLEX FUNCTION F") == Declare(
        ("COMPLEX", "FUNCTION"), ("F",), line=3
    )
    assert stmt("COMPLEX MATRIX FUNCTION INVERT") == Declare(
        ("COMPLEX", "MATRIX", "FUNCTION"), ("INVERT",), line=3
    )
    (dset,) = parse(
        wrap(
            "X = 1.0",
            define=("COMPLEX FUNCTION G", "COMPLEX MATRIX FUNCTION INVERT"),
        ),
        G67,
    )
    (p,) = analyse_set(dset, G67)
    inv = p.symbols["INVER"]
    assert (inv.type, inv.shape, inv.function) == (
        Type.COMPLEX,
        Shape.MATRIX,
        True,
    )


# ------------------------------------------------------- code generation


@pytest.mark.parametrize(
    ("body", "define", "line"),
    [
        # A complex name declared, used or not.
        (("COMPLEX G", "X = 1.0"), (), 2),
        (("X = 1.0",), ("COMPLEX G",), 3),
        (("X = 1.0",), ("COMPLEX MATRIX M",), 3),
        # Stores, and values with no complex name.
        (("COMPLEX G", "X = 1.0", "G = X"), (), 5),
        (("X = RE(1.0+/2.0)",), (), 3),
        (("X = 1.0", "X = MOD(-1.0+/2.0) + 1.0"), (), 4),
        (("LET C=1+/2", "X = RE(C)"), (), 4),
        (("INFER COMPLEX", "X = Y"), (), 4),
        # Calls: switched, a program's argument, SCRIBE's argument.
        (("X = 1.0", "Y = SQR(X+/X)"), (), 4),
        (("X = 1.0", "Y = P(X+/X)"), ("FUNCTION P",), 5),
        ((">OUT FORMAT dd.dd", "EXECUTE SCRIBE(1.0+/2.0, OUT)"), (), 4),
        # I/O of a complex name.
        (("PRINT G",), ("COMPLEX G",), 3),
        # A complex function and its RESULT.
        (("RESULT = 1.0+/2.0",), ("COMPLEX FUNCTION F",), 4),
        # Non-scalars.
        (("W = V+/V",), ("VECTOR V", "COMPLEX VECTOR W"), 5),
        (("X = 1.0",), ("COMPLEX MATRIX FUNCTION INVERT",), 3),
    ],
)
def test_complex_is_refused_by_code_generation(
    body: tuple[str, ...], define: tuple[str, ...], line: int
) -> None:
    # Until Tasks 13-19 generate complex code, a program that needs a
    # complex value is refused before any code is written: never coded
    # as a real one.
    with pytest.raises(GenieError) as err:
        compile_source(wrap(*body, define=define), G67)
    assert err.value.message == NOT_YET
    assert err.value.line == line


def test_complex_is_refused_in_every_program_of_the_set() -> None:
    # A complex external is the set's: each of its programs is refused,
    # and so are RSEQ programs.
    text = (
        "    DEFINE\n    COMPLEX G\nP(D).=RSEQ\n    X = 1.0\nEND\n"
        "Q(D).=SEQ\n    G = 1.0\nEND\n    DEFINE\nLEAVE\n"
    )
    with pytest.raises(GenieError) as err:
        compile_source(text, G67)
    assert (err.value.line, err.value.message) == (3, NOT_YET)


def test_complex_in_a_loop_is_refused() -> None:
    text = wrap("FOR I = 1, 1, 300", "X = SQR(1.0+/2.0)", "REPEAT")
    with pytest.raises(GenieError) as err:
        compile_source(text, G67)
    assert (err.value.line, err.value.message) == (4, NOT_YET)


# ------------------------------- Task 12: the scalar complex routines


def _c_routine(
    name: str,
    *,
    b1: complex | None = None,
    b2: complex | None = None,
    u: complex | None = None,
    r: float = 0,
    power: complex | None = None,
    push: complex | None = None,
) -> tuple[Spirel1968, dict[str, int]]:
    """Call the stand-in NAME by ``TSR *NAME`` from an AP1 program (AP2
    has no REF, AL p.32), with each complex operand a pair in memory:
    B1 and B2 hold the real parts' addresses, U's address part a base's,
    R the integer or floating power R or the address of POWER, and PUSH's
    parts' addresses go on the B6-list (LIB67 p.17-19; planner's call
    98).  Return the layout and the registers on return.
    """
    s = Spirel1968()
    install67(s)
    m = s.machine

    def pair(z: complex) -> int:
        at = s.take(2)
        m.mem[at : at + 2] = [float_word(z.real), float_word(z.imag)]
        return at

    if b1 is not None:
        m.b[1] = pair(b1)
    if b2 is not None:
        m.b[2] = pair(b2)
    if u is not None:
        m.u = pair(u)
    if power is not None:
        m.r = pair(power)
    else:
        m.r = int_to_word(r) if isinstance(r, int) else float_word(r)
    if push is not None:
        at = pair(push)
        b6 = m.b[6]
        m.mem[b6 : b6 + 2] = [at, at + 1]
        m.b[6] = b6 + 2
    b6 = m.b[6]
    assembled = assemble(
        f" ORG\n{name} REF *{name}\n TSR *{name}\n OCT 0\n OCT 0\n END\n"
    )
    first = s.load_program(
        "TC", assembled.block(), prefix=[assembled.words[0]]
    )
    seen: dict[str, int] = {}

    def returned(mm: Machine) -> None:  # the word after the TSR
        seen.update(u=mm.u, r=mm.r, t7=mm.a[7], b6=mm.b[6] - b6)
        mm.b[0] = first + 2

    m.native[first + 1] = returned
    m.start(first)
    assert m.run(1000) is Halt.HTR, m.halt_detail
    return s, seen


def _cmplx(s: Spirel1968) -> complex:
    at = s.lookup("CMPLX")
    assert at is not None
    m = s.machine
    return complex(float_value(m.mem[at]), float_value(m.mem[at + 1]))


@pytest.mark.parametrize(
    ("name", "kwargs", "want"),
    [
        ("CADD", {"b1": 1 + 2j, "b2": 3 - 4j}, 4 - 2j),
        ("CSUB", {"b1": 1 + 2j, "b2": 3 - 4j}, -2 + 6j),
        ("CMPY", {"b1": 1 + 2j, "b2": 3 - 4j}, 11 + 2j),
        ("CDIV", {"b1": 1 + 2j, "b2": 3 - 4j}, -0.2 + 0.4j),
        ("CXEXP", {"u": 1 + 1j, "r": 3}, -2 + 2j),
        ("CFEXP", {"u": -4 + 0j, "r": 0.5}, 2j),
        ("CCEXP", {"u": 1j, "power": 1j}, complex(math.exp(-math.pi / 2))),
    ],
)
def test_scalar_c_routines(
    name: str, kwargs: dict[str, Any], want: complex
) -> None:
    # LIB67 p.30, p.74, p.55, p.44, p.79, p.46, p.37: the result in U
    # (real part), R (imaginary part) and CMPLX.
    s, seen = _c_routine(name, **kwargs)
    got = complex(float_value(seen["u"]), float_value(seen["r"]))
    assert got == pytest.approx(want, abs=1e-12)
    assert _cmplx(s) == pytest.approx(want, abs=1e-12)
    assert s.machine.printer.lines == []


def test_mod() -> None:
    # LIB67 p.117: MOD(3+4i) = 5.0 in U and T7; the two B6-list words
    # are dropped (LIB67 p.17-19).
    s, seen = _c_routine("MOD", push=3 + 4j)
    assert seen["u"] == seen["t7"] == float_word(5.0)
    assert seen["b6"] == -2
    assert s.machine.printer.lines == []


@pytest.mark.parametrize(
    ("name", "kwargs", "line"),
    [
        ("CXEXP", {"u": 0j, "r": 2}, None),  # "zero if base = 0 and (R) > 0"
        ("CXEXP", {"u": 0j, "r": 0}, "ERROR IN CXEXP ARGUMENT"),
        ("CFEXP", {"u": 0j, "r": 0.5}, "ERROR IN CFEXP ARGUMENT"),
        ("CCEXP", {"u": 0j, "power": 1j}, "ERROR IN CCEXP ARGUMENT"),
    ],
)
def test_zero_base(
    name: str, kwargs: dict[str, Any], line: str | None
) -> None:
    # LIB67 p.79, p.46, p.37: a zero base gives 0, with the error line
    # but for CXEXP to a positive power; the run goes on.
    s, seen = _c_routine(name, **kwargs)
    assert seen["u"] == seen["r"] == float_word(0.0)
    assert _cmplx(s) == 0
    lines = s.machine.printer.lines
    if line is None:
        assert lines == []
    else:
        assert len(lines) == 1
        assert lines[0].startswith(line)


def test_cdiv_by_zero_stops() -> None:
    # Planner's call 103 (reconstruction cdiv-zero).
    s = Spirel1968()
    install67(s)
    m = s.machine
    at = s.take(4)
    m.mem[at : at + 4] = [float_word(1.0), float_word(2.0), 0, 0]
    m.b[1], m.b[2] = at, at + 2
    assembled = assemble(" ORG\nCDIV REF *CDIV\n TSR *CDIV\n OCT 0\n END\n")
    first = s.load_program(
        "TC", assembled.block(), prefix=[assembled.words[0]]
    )
    m.start(first)
    assert m.run(1000) is Halt.HANG
    assert m.halt_detail == "GENIE: CDIV: division by zero"
    assert "cdiv-zero" in s.reconstructions_used


def test_a_part_out_of_range_stops() -> None:
    # Planner's call 13: a result no word holds stops the run.
    s = Spirel1968()
    install67(s)
    m = s.machine
    at = s.take(4)
    m.mem[at : at + 4] = [float_word(1e60), 0, float_word(1e60), 0]
    m.b[1], m.b[2] = at, at + 2
    assembled = assemble(" ORG\nCMPY REF *CMPY\n TSR *CMPY\n OCT 0\n END\n")
    first = s.load_program(
        "TC", assembled.block(), prefix=[assembled.words[0]]
    )
    m.start(first)
    assert m.run(1000) is Halt.HANG
    assert m.halt_detail == "GENIE: CMPY: the result is too large"

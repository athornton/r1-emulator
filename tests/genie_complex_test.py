"""Tests for 1967 GENIE complex numbers (milestone 3, Tasks 11-19)."""

from __future__ import annotations

import cmath
import math
from fractions import Fraction
from typing import Any

import pytest

from r1_emulator.asm import assemble, name_word
from r1_emulator.cpu import Halt, Machine
from r1_emulator.genie import Dialect, GenieError, parse
from r1_emulator.genie.analyse import (
    ProgramInfo,
    Shape,
    Storage,
    Type,
    analyse_set,
)
from r1_emulator.genie.compiler import CompiledSet, compile_source
from r1_emulator.genie.complexes import complex_rows, read_pair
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
from r1_emulator.genie.run import RunResult, run_1967
from r1_emulator.genie.runtime import STAR, format_number, rows
from r1_emulator.genie.runtime67 import (
    STAND_INS_67,
    format_print_1967,
    install67,
)
from r1_emulator.spirel import Spirel1968
from r1_emulator.word import float_value, float_word, int_to_word, mant_to_int

from .support.genie import active_words, call_targets, invert_reference

G67 = Dialect.GENIE_1967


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
    # The code is Task 13's: `test_real_into_complex_runs`.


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
    # A complex form named by the program is typed as the switched call
    # (Task 18), and a special one is an error (call 79).
    p = info("X = CSQR(G)", "W = MRE(B)", define=(*define, "MATRIX W"))
    assert p.symbols["X"].type is Type.COMPLEX
    assert (p.symbols["W"].type, p.symbols["W"].shape) == (
        Type.FLOAT,
        Shape.MATRIX,
    )
    assert error("X = CADD(G,G)", define=define).endswith(
        "CADD is a library routine for special execution, not a function "
        "(LIB67 p.18)"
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


# ------------------------------- Task 13: complex scalar code generation

LATER_NONSCALAR = "complex vectors and matrices"  # Task 14
ARRAYS = "complex ARRAYs"


def program_set(*lines: str, define: tuple[str, ...] = ()) -> str:
    """Return a definition set of LINES (whole programs) after DEFINE."""
    head = ["    DEFINE", *(f"    {d}" for d in define)]
    return "\n".join([*head, *lines, "    DEFINE", "LEAVE", ""])


def tp(*body: str) -> tuple[str, ...]:
    """Return the lines of the program TP(Z) holding BODY."""
    return ("TP(Z).=SEQ", *(f"    {b}" for b in body), "END")


def run13(
    *lines: str, define: tuple[str, ...] = ()
) -> tuple[CompiledSet, RunResult[Spirel1968]]:
    """Compile the programs LINES and run TP, which must end normally."""
    cs = compile_source(program_set(*lines, define=define), G67)
    result = run_1967(cs.programs, entry="TP")
    assert result.halt is Halt.HTR, result.detail
    assert result.detail == ""
    return cs, result


def pair(result: RunResult[Spirel1968], name: str) -> complex:
    """Return the complex external NAME: its entry and ditto's (call 95)."""
    s = result.spirel
    return read_pair(s.machine, s.define_pair(name))


def real(result: RunResult[Spirel1968], name: str) -> float:
    """Return the real external scalar NAME."""
    s = result.spirel
    at = s.lookup(name)
    assert at is not None
    return float_value(s.machine.mem[at])


def close(got: complex, want: complex) -> None:
    assert got == pytest.approx(want, rel=1e-10, abs=1e-12)


def test_complex_scalar_arithmetic() -> None:
    # Planner's call 98: CMPY, CDIV and MOD.  PRINT of a complex value is
    # Task 16's, so the parts are read from the externals' pairs.
    _, result = run13(
        *tp("G = (1.+/2.)*(3.-/4.)", "H = G/(3.-/4.)", "X1 = MOD(G)"),
        define=("COMPLEX G,H", "SCALAR X1"),
    )
    close(pair(result, "G"), 11 + 2j)
    close(pair(result, "H"), (11 + 2j) / (3 - 4j))
    close(real(result, "X1"), math.sqrt(125))
    assert result.printer == []


_SET_UP = ("A = 1.5-/2.0", "B = -0.5+/3.0", "X1 = 0.75", "K = 3")
_ENV = {"A": 1.5 - 2j, "B": -0.5 + 3j, "X1": 0.75, "K": 3}


@pytest.mark.parametrize(
    ("statement", "want"),
    [
        # The four operators, named operands (CADD, CSUB, CMPY, CDIV).
        ("G = A + B", "A + B"),
        ("G = A - B", "A - B"),
        ("G = A * B", "A * B"),
        ("G = A / B", "A / B"),
        ("G = B / A", "B / A"),
        # Computed operands: both kept, one in CMPLX.
        ("G = (A*B) - (A/B)", "A*B - A/B"),
        ("G = (A+B)*(A-B)/(B*B)", "(A+B)*(A-B)/(B*B)"),
        ("G = A - (B - A*B)", "A - (B - A*B)"),
        ("G = A/(B*A) - B", "A/(B*A) - B"),
        # Mixed real and integer operands (1967 p.25 rule 8).
        ("G = A*2", "A*2"),
        ("G = 2.5 - A", "2.5 - A"),
        ("G = X1/A", "X1/A"),
        ("G = A + K", "A + K"),
        ("G = (X1*K) - A*X1", "X1*K - A*X1"),
        ("G = K/(A - X1)", "K/(A - X1)"),
        # Unary minus (call 104).
        ("G = -A", "-A"),
        ("G = -(A*B) + A", "-(A*B) + A"),
        ("G = A - (-B)", "A + B"),
        ("G = -(-(A*B))", "A*B"),
        # x+/y and x-/y of computed parts (1967 p.23).
        ("G = (X1*2.0)+/(X1+K)", "complex(X1*2, X1+K)"),
        ("G = K+/X1", "complex(K, X1)"),
        ("G = X1-/K", "complex(X1, -K)"),
        ("G = RE(A*B)+/IM(B/A)", "complex((A*B).real, (B/A).imag)"),
        ("G = A*((X1+1.0)+/(X1-1.0))", "A*complex(X1+1, X1-1)"),
        ("G = 0.0+/X1", "complex(0, X1)"),
        # Powers: CXEXP, CFEXP and CCEXP (LIB67 p.79, p.46, p.37).
        ("G = A^3", "A**3"),
        ("G = A^K", "A**K"),
        ("G = A^(-2)", "A**-2"),
        ("G = A^(K-1)", "A**(K-1)"),
        ("G = A^X1", "A**X1"),
        ("G = A^(X1*2.0)", "A**(X1*2)"),
        ("G = A^B", "A**B"),
        ("G = X1^B", "X1**B"),
        ("G = (A*B)^(B/A)", "(A*B)**(B/A)"),
        ("G = (A+B)^K * A", "(A+B)**K * A"),
        ("G = A^(RE(B)+/1.0)", "A**complex(B.real, 1)"),
        # RE, IM and MOD of computed values, in real formulas.
        ("G = RE(A*B) + IM(A)*MOD(B - A)", "(A*B).real + A.imag*abs(B-A)"),
        ("G = MOD(A)*A + RE(-B)", "abs(A)*A + (-B).real"),
    ],
)
def test_complex_operations_run(statement: str, want: str) -> None:
    _, result = run13(
        *tp(*_SET_UP, statement),
        define=("COMPLEX A,B,G", "SCALAR X1", "INTEGER K"),
    )
    close(pair(result, "G"), eval(want, {"complex": complex}, dict(_ENV)))  # noqa: S307


def test_real_results_of_complex_values() -> None:
    # RE, IM and MOD give real values in real formulas and predicates.
    _, result = run13(
        *tp(
            *_SET_UP,
            "Y1 = RE(A) + IM(B)*2.0",
            "Y2 = MOD(A*B) - RE(B/A)",
            "Y3 = 1.0 if IM(A) < RE(A), 2.0",
            "Y4 = SQR(MOD(A))",
            "K = 1 if 2.0 < MOD(A), 0",
        ),
        define=("COMPLEX A,B", "SCALAR X1,Y1,Y2,Y3,Y4", "INTEGER K"),
    )
    a, b = 1.5 - 2j, -0.5 + 3j  # as _SET_UP
    close(real(result, "Y1"), a.real + b.imag * 2)
    close(real(result, "Y2"), abs(a * b) - (b / a).real)
    close(real(result, "Y3"), 1.0)
    close(real(result, "Y4"), math.sqrt(abs(a)))
    s = result.spirel
    k = s.lookup("K")
    assert k is not None
    assert s.machine.mem[k] == int_to_word(1)


def test_complex_unary_minus_and_re_im() -> None:
    # Planner's calls 104 and 110: inline, no call of RE or IM.
    cs, result = run13(
        *tp("G = -(1.+/2.)", "X1 = RE(G)", "Y1 = IM(G)"),
        define=("COMPLEX G", "SCALAR X1,Y1"),
    )
    close(pair(result, "G"), -1 - 2j)
    assert real(result, "X1") == -1.0
    assert real(result, "Y1") == -2.0
    (p,) = cs.programs
    assert not {"RE", "IM", "CSUB"} & set(call_targets(p))
    assert " CLA -←K1" in p.ap1
    assert " LDR -←K1+1" in p.ap1


def test_complex_powers() -> None:
    _, result = run13(
        *tp("G = (1.+/1.)^3", "H = (1.+/1.)^0.5", "P = (0.+/1.)^(0.+/1.)"),
        define=("COMPLEX G,H,P",),
    )
    close(pair(result, "G"), -2 + 2j)
    close(pair(result, "H"), cmath.sqrt(1 + 1j))
    close(pair(result, "P"), complex(math.exp(-math.pi / 2)))


def test_complex_constant_pair_layout() -> None:
    # Planner's call 98: a two-word constant ←Kn after END; STO,DBL.
    cs = compile_source(wrap("COMPLEX G", "G = 1.+/0."), G67)
    (p,) = cs.programs
    lines = p.ap1.splitlines()
    end = next(k for k, line in enumerate(lines) if line.startswith("END"))
    k1 = lines.index("←K1 DEC 1.0")
    assert k1 > end
    assert lines[k1 + 1] == " DEC 0.0"
    assert any(line.startswith(" STO,DBL G") for line in lines)
    # The internal G is two words after END.
    g = lines.index("G OCT 0")
    assert lines[g + 1] == " OCT 0"


def test_complex_externals_have_ditto_reference_words() -> None:
    # 1967 p.80; planner's call 95: each complex external's reference
    # word has ditto's after it, CMPLX's too, without the * bit.
    cs = compile_source(wrap("G = H*G + G", define=("COMPLEX G,H",)), G67)
    (p,) = cs.programs
    refs = [line for line in p.ap1.splitlines() if " REF " in line]
    for name in ("G", "H", "CMPLX"):
        k = refs.index(f"{name} REF {name}")
        assert refs[k + 1] == f"{name}. REF ←←←←←"
    assert "CMPY REF *CMPY" in refs


def test_complex_element_load_and_store() -> None:
    _, result = run13(
        *tp(
            "EXECUTE MSPACE(A,2,2)",
            "A_(1,2) = 1.+/1.",
            "G = A_(1,2)*A_(1,2)",
        ),
        define=("COMPLEX MATRIX A", "COMPLEX G"),
    )
    close(pair(result, "G"), 2j)


def test_complex_elements_run() -> None:
    # Planner's call 98: an element operand is copied to a ←Qn pair; an
    # element is stored through the name's reference word and ditto's.
    _, result = run13(
        *tp(
            "EXECUTE MSPACE(A,2,3)",
            "K = 2",
            "A_(1,2) = 1.+/1.",
            "A_(2,1) = 2.-/3.",
            "G = A_(1,2)*A_(K,K-1)",
            "A_(K,K+1) = A_(1,K)*G - A_(2,1)",
            "A_(1,1) = -A_(K,1)",
            "A_(1,3) = K",
            "A_(K-1,K) = A_(1,2)^2 + A_(K,3)/A_(1,1)",
            "H = A_(2,3) + A_(1,1)*A_(K-1,K)",
            "Y1 = RE(A_(K,1)) + IM(A_(1,K))",
        ),
        define=(
            "COMPLEX MATRIX A",
            "COMPLEX G,H",
            "SCALAR Y1",
            "INTEGER K",
        ),
    )
    want = [[0j] * 3 for _ in range(2)]
    want[0][1] = 1 + 1j
    want[1][0] = 2 - 3j
    g = want[0][1] * want[1][0]
    want[1][2] = want[0][1] * g - want[1][0]
    want[0][0] = -want[1][0]
    want[0][2] = 2 + 0j
    want[0][1] = want[0][1] ** 2 + want[1][2] / want[0][0]
    h = want[1][2] + want[0][0] * want[0][1]
    close(pair(result, "G"), g)
    close(pair(result, "H"), h)
    close(real(result, "Y1"), want[1][0].real + want[0][1].imag)
    s = result.spirel
    a = s.define_pair("A")
    re_rows, im_rows = rows(s, a), rows(s, a + 1)
    assert re_rows is not None
    assert im_rows is not None
    for i in range(2):
        for j in range(3):
            got = complex(
                float_value(re_rows[i][j]), float_value(im_rows[i][j])
            )
            close(got, want[i][j])


def test_real_into_complex_runs() -> None:
    # Planner's call 102: made complex, with a zero imaginary part.
    _, result = run13(
        *tp("G = 2.0", "K = 3", "H = K", "P = X1*K", "C1 = 2.5 if 2 < K, A"),
        define=("COMPLEX A,G,H,P,C1", "SCALAR X1", "INTEGER K"),
    )
    close(pair(result, "G"), 2 + 0j)
    close(pair(result, "H"), 3 + 0j)
    close(pair(result, "P"), 0j)
    close(pair(result, "C1"), 2.5 + 0j)


def test_conditional_complex_equations() -> None:
    # 1967 p.30's conditional equation, with complex values and a real
    # one made complex; and into an element.
    for k, want in (
        (1, 1.5 - 2j),
        (2, 4.0 + 0j),
        (3, (1.5 - 2j) * (-0.5 + 3j)),
    ):
        _, result = run13(
            *tp(
                *_SET_UP[:2],
                f"K = {k}",
                "G = A if K = 1, 4 if K = 2, A*B",
            ),
            define=("COMPLEX A,B,G", "INTEGER K"),
        )
        close(pair(result, "G"), want)


def test_complex_temporaries_in_a_loop() -> None:
    # 300 passes of every routine leave B6 and STEX as one pass does: MOD
    # drops its two B6-list words, and ←Qn and CMPLX are fixed words.
    results = []
    for passes in (1, 300):
        _, result = run13(
            *tp(
                "INTEGER N",
                "G = 0.0",
                "H = 1.0",
                "A = 0.5+/0.25",
                "B = 1.0-/0.5",
                f"FOR N = 1,1,{passes}",
                "G = G + A*B/(B - A) - MOD(A)*(A^2)",
                "H = H*(1.0+/0.001)^N - (A+B)*(A-B)/(B*B)*0.001",
                "REPEAT",
            ),
            define=("COMPLEX A,B,G,H",),
        )
        a, b, g, h = 0.5 + 0.25j, 1 - 0.5j, 0j, 1 + 0j
        for n in range(1, passes + 1):
            g = g + a * b / (b - a) - abs(a) * a**2
            h = h * (1 + 0.001j) ** n - (a + b) * (a - b) / (b * b) * 0.001
        # 300 passes of floating rounding: 1e-8.
        assert pair(result, "G") == pytest.approx(g, rel=1e-8)
        assert pair(result, "H") == pytest.approx(h, rel=1e-8)
        results.append(result)
    once, many = results
    assert active_words(many.spirel) == active_words(once.spirel)
    for result in results:
        assert result.spirel.machine.b[6] == result.spirel.b6_start


def test_complex_rseq_privates_in_recursion() -> None:
    # 1967 p.85: an RSEQ's complex internals and ←Qn pairs are two
    # private words each, so each execution keeps its own across the
    # recursive call.
    _, result = run13(
        "F(N).=RSEQ",
        "    COMPLEX G,P",
        "    P = N+/1",
        "    G = (N+/N)*(F(N-1)+/1.0) if 1 < N, N-/1",
        "    H = H + G*P",
        "    RESULT = RE(G) - IM(G)*0.5 + IM(P)",
        "END",
        *tp("H = 0.0", "Y1 = F(4)"),
        define=("COMPLEX H", "SCALAR Y1", "FUNCTION F", "INTEGER N"),
    )
    total = 0j

    def f(n: int) -> float:
        nonlocal total
        p = complex(n, 1)
        g = complex(n, n) * complex(f(n - 1), 1) if n > 1 else complex(n, -1)
        total += g * p
        return g.real - g.imag * 0.5 + p.imag

    y = f(4)
    close(pair(result, "H"), total)
    close(real(result, "Y1"), y)


def test_complex_rseq_layout() -> None:
    # An RSEQ's complex internal is PF+i and PF+i+1 (1967 p.85).
    cs = compile_source(
        program_set(
            "F(N).=RSEQ",
            "    COMPLEX G",
            "    G = N+/N",
            "    X = RE(G)",
            "END",
        ),
        G67,
    )
    (p,) = cs.programs
    assert " STO,DBL PF+d2" in p.ap1  # N is PF+1, G PF+2 and PF+3
    assert " CLA PF+d2" in p.ap1
    assert "G OCT" not in p.ap1


def test_internal_and_let_complex_scalars() -> None:
    # Internal complex scalars are two words after END (call 98), LET
    # constants two DEC words under their names (1967 p.18), in a SEQ
    # and an RSEQ.
    for kind in ("SEQ", "RSEQ"):
        _, result = run13(
            f"P(N).={kind}",
            "    COMPLEX C,D",
            "    LET E=1+/2",
            "    LET W=-0.5-/0.25",
            "    C = E*E",
            "    D = C - W",
            "    C = C/D + N",
            "    G = C",
            "    H = -D*E + W^N",
            "END",
            *tp("EXECUTE P(2)"),
            define=("COMPLEX G,H", "INTEGER N", "FUNCTION P"),
        )
        e, w = 1 + 2j, -0.5 - 0.25j
        c = e * e
        d = c - w
        c = c / d + 2
        close(pair(result, "G"), c)
        close(pair(result, "H"), -d * e + w**2)


def test_declared_complex_externals_alone_compile() -> None:
    # A complex external the program does not use needs no code.
    for define in (("COMPLEX MATRIX M",), ("COMPLEX MATRIX FUNCTION INVERT",)):
        compile_source(wrap("X = 1.0", define=define), G67)


@pytest.mark.parametrize(
    ("lines", "define", "line", "construct"),
    [
        # Complex ARRAYs (1967 p.13) wait for later work.
        (tp("V = A_(1)"), ("COMPLEX ARRAY A", "COMPLEX VECTOR V"), 5, ARRAYS),
        (tp("A_(1) = V"), ("COMPLEX ARRAY A", "COMPLEX VECTOR V"), 5, ARRAYS),
        (tp("ERASE A"), ("COMPLEX ARRAY A",), 4, ARRAYS),
        (tp("EXECUTE VSPACE(A,2)"), ("COMPLEX ARRAY A",), 4, ARRAYS),
        # Task 19: CMTAKE, CATAKE and CCONTROL.
        (
            tp("EXECUTE MTAKE(B,2,3,2)"),
            ("COMPLEX MATRIX B",),
            4,
            "the complex routine CMTAK",
        ),
    ],
)
def test_later_complex_forms_are_refused(
    lines: tuple[str, ...], define: tuple[str, ...], line: int, construct: str
) -> None:
    # Global Constraints: what a later task generates keeps a clear
    # refusal until then, never coded as something else.
    with pytest.raises(GenieError) as err:
        compile_source(program_set(*lines, define=define), G67)
    assert (
        err.value.message == f"not implemented yet: {construct} (milestone 3)"
    )
    assert err.value.line == line


def test_complex_externals_shared_by_programs() -> None:
    # A complex external is the set's, and an RSEQ may use it too.
    _, result = run13(
        "P(N).=RSEQ",
        "    G = G*(0.0+/1.0)",
        "END",
        *tp("G = 1.0+/2.0", "EXECUTE P(1)", "EXECUTE P(2)"),
        define=("COMPLEX G", "INTEGER N", "FUNCTION P"),
    )
    close(pair(result, "G"), (1 + 2j) * -1)


# ------------------------------- Task 14: complex vectors and matrices


class CM:
    """A complex vector or matrix in Python, for the expected values:
    LIB67's products (p.54, p.71), a vector by row.
    """

    def __init__(self, rows_: list[list[complex]], *, vector: bool) -> None:
        self.rows = [[complex(x) for x in r] for r in rows_]
        self.vector = vector

    def _map(self, f: Any) -> CM:
        return CM([[f(x) for x in r] for r in self.rows], vector=self.vector)

    def _zip(self, other: CM, f: Any) -> CM:
        return CM(
            [
                [f(x, y) for x, y in zip(a, b, strict=True)]
                for a, b in zip(self.rows, other.rows, strict=True)
            ],
            vector=self.vector,
        )

    def __add__(self, other: CM) -> CM:
        return self._zip(other, lambda x, y: x + y)

    def __sub__(self, other: CM) -> CM:
        return self._zip(other, lambda x, y: x - y)

    def __truediv__(self, k: complex) -> CM:
        return self._map(lambda x: x / k)

    def __rmul__(self, k: complex) -> CM:
        return self._map(lambda x: k * x)

    def __mul__(self, other: Any) -> Any:
        if not isinstance(other, CM):
            return self._map(lambda x: x * other)
        x, y = self.rows, other.rows
        if self.vector and other.vector:  # Σ a·conj(b) (LIB67 p.54)
            return sum(
                (a * b.conjugate() for a, b in zip(x[0], y[0], strict=True)),
                start=0j,
            )
        if other.vector:  # a column on the right
            col = y[0]
            return CM(
                [
                    [
                        sum((r[t] * col[t] for t in range(len(col))), start=0j)
                        for r in x
                    ]
                ],
                vector=True,
            )
        product = [
            [
                sum((r[t] * y[t][j] for t in range(len(y))), start=0j)
                for j in range(len(y[0]))
            ]
            for r in x
        ]
        return CM(product, vector=self.vector)


def cm(result: RunResult[Spirel1968], name: str) -> CM:
    """Return the complex external vector or matrix NAME: both halves."""
    s = result.spirel
    at = s.define_pair(name)
    got = complex_rows(s, at)
    assert got is not None, name
    return CM(got, vector=not s.machine.mem[at] & STAR)


def same(got: CM, want: CM) -> None:
    assert got.vector == want.vector
    assert len(got.rows) == len(want.rows)
    for g, w in zip(got.rows, want.rows, strict=True):
        assert len(g) == len(w)
        for x, y in zip(g, w, strict=True):
            close(x, y)


def mdata(rows_: list[list[float]]) -> str:
    """Return a matrix's DATA text: rows, columns, then the elements."""
    flat = [x for r in rows_ for x in r]
    return "".join(f"{x!r}\n" for x in [len(rows_), len(rows_[0]), *flat])


def vdata(values: list[float]) -> str:
    """Return a vector's DATA text: its length, then the elements."""
    return "".join(f"{x!r}\n" for x in [len(values), *values])


def run14(
    *lines: str, define: tuple[str, ...] = (), data: str = ""
) -> RunResult[Spirel1968]:
    """Compile the programs LINES and run TP, which must end normally."""
    cs = compile_source(program_set(*lines, define=define), G67)
    result = run_1967(cs.programs, entry="TP", data=data)
    assert result.halt is Halt.HTR, result.detail
    assert result.detail == ""
    return result


_MATS = mdata([[1.0, 2.0], [3.0, 4.0]]) + mdata([[0.5, -1.0], [2.0, 0.25]])


def test_complex_matrix_arithmetic() -> None:
    # CMCON, CMMPY, CSMMP and CMADD.  PRINT of a complex value is Task
    # 16's, so C is read from its two blocks.
    result = run14(
        *tp("DATA R,J", "A = R+/J", "B = A*A", "C = (2.+/1.)*A + B"),
        define=("COMPLEX MATRICES A,B,C", "MATRICES R,J"),
        data=mdata([[1.0, 0.0], [0.0, 1.0]]) + mdata([[0.0, 1.0], [1.0, 0.0]]),
    )
    a = CM([[1, 1j], [1j, 1]], vector=False)
    same(cm(result, "A"), a)
    same(cm(result, "B"), a * a)
    same(cm(result, "C"), (2 + 1j) * a + a * a)


def test_real_operand_made_complex() -> None:
    # MCMPL (LIB67 p.106): a real operand of a complex operation.
    result = run14(
        *tp("DATA R,J", "A = R+/J", "C = A + R", "D = R", "E = R*A - A*R"),
        define=("COMPLEX MATRICES A,C,D,E", "MATRICES R,J"),
        data=mdata([[1.0, 2.0], [3.0, 4.0]])
        + mdata([[0.5, -1.0], [2.0, 0.25]]),
    )
    r = CM([[1, 2], [3, 4]], vector=False)
    a = CM([[1 + 0.5j, 2 - 1j], [3 + 2j, 4 + 0.25j]], vector=False)
    same(cm(result, "C"), a + r)
    same(cm(result, "D"), r)
    same(cm(result, "E"), r * a - a * r)


def test_complex_vector_dot_product() -> None:
    # CMMPY of two vectors: Σ v·conj(w) in CMPLX (LIB67 p.54).
    result = run14(
        *tp("DATA P,Q", "V = P+/Q", "G = V*V", "H = V*(Q+/P)"),
        define=("COMPLEX VECTOR V", "VECTORS P,Q", "COMPLEX G,H"),
        data=vdata([1.0, 2.0]) + vdata([1.0, 0.0]),
    )
    close(pair(result, "G"), 6 + 0j)
    close(pair(result, "H"), (1 + 1j) * (1 - 1j) + 2 * (0 - 2j))


def test_complex_matrix_copy_keeps_each_imaginary_part() -> None:
    # Review Focus 2: B = A copies A's two halves into B's own (CMCPY and
    # p.95's template through B's and B's ditto's reference words); A's
    # change after leaves B as it was.
    result = run14(
        *tp(
            "DATA R,J,S",
            "A = R+/J",
            "B = S+/R",
            "B = A",
            "A = 2.0*A",
        ),
        define=("COMPLEX MATRICES A,B", "MATRICES R,J,S"),
        data=mdata([[1.0, 2.0], [3.0, 4.0]])
        + mdata([[5.0, 6.0], [7.0, 8.0]])
        + mdata([[-1.0, -2.0], [-3.0, -4.0]]),
    )
    old = CM([[1 + 5j, 2 + 6j], [3 + 7j, 4 + 8j]], vector=False)
    same(cm(result, "B"), old)
    same(cm(result, "A"), 2.0 * old)


def test_complex_temporaries_do_not_leak() -> None:
    # Review Focus 3: the complex temporary of (A+B) is two codewords on
    # the B6-list, freed on every pass; so are CSTAR, and the real U*
    # that CMCON and MCMPL use up.
    r = CM([[1, 2], [3, 4]], vector=False)
    j = CM([[0.5, -1], [2, 0.25]], vector=False)
    a, b = r + 1j * j, j + 1j * r
    results = []
    for passes in (1, 300):
        result = run14(
            *tp(
                "INTEGER N",
                "DATA R,J",
                "A = R+/J",
                "B = J+/R",
                "EXECUTE VSPACE(V,2)",
                "V_(1) = 1.0+/1.0",
                "V_(2) = 2.0-/1.0",
                f"FOR N = 1,1,{passes}",
                "C = (A+B)*(A-B)",
                "D = (R*2.0)+/(J-R)",
                "E = (A*R)*(R*A) + R*J",
                "G = ((A+B)*V)*(V*(A-B))",
                "V = (A*V)/MOD(A_(1,1)*V_(1))",
                "REPEAT",
            ),
            define=(
                "COMPLEX MATRICES A,B,C,D,E",
                "MATRICES R,J",
                "COMPLEX VECTOR V",
                "COMPLEX G",
            ),
            data=_MATS,
        )
        v = CM([[1 + 1j, 2 - 1j]], vector=True)
        g = 0j
        for _ in range(passes):
            g = ((a + b) * v) * (v * (a - b))
            v = (a * v) / abs(a.rows[0][0] * v.rows[0][0])
        same(cm(result, "C"), (a + b) * (a - b))
        same(cm(result, "D"), 2.0 * r + 1j * (j - r))
        same(cm(result, "E"), (a * r) * (r * a) + r * j)
        close(pair(result, "G"), g)
        same(cm(result, "V"), v)
        results.append(result)
    once, many = results
    assert active_words(many.spirel) == active_words(once.spirel)
    for result in results:
        assert result.spirel.machine.b[6] == result.spirel.b6_start


_SET_UP14 = (
    "DATA R,J,P,Q,M",
    "A = R+/J",
    "B = J+/R",
    "V = P+/Q",
    "W = Q+/P",
    "G = 1.5-/0.5",
    "H = -0.5+/2.0",
    "X1 = 0.75",
    "K = 3",
)
_DEFINE14 = (
    "COMPLEX MATRICES A,B,C",
    "COMPLEX VECTORS V,W,X",
    "MATRICES R,J",
    "VECTORS P,Q",
    "INTEGER MATRIX M",
    "COMPLEX G,H,F",
    "SCALAR X1,Y1",
    "INTEGER K",
)
_DATA14 = (
    _MATS
    + vdata([1.0, -2.0])
    + vdata([0.5, 3.0])
    + mdata([[2.0, 1.0], [-1.0, 3.0]])
)


def _env14() -> dict[str, Any]:
    r = CM([[1, 2], [3, 4]], vector=False)
    j = CM([[0.5, -1], [2, 0.25]], vector=False)
    p, q = CM([[1, -2]], vector=True), CM([[0.5, 3]], vector=True)
    return {
        "R": r,
        "J": j,
        "P": p,
        "Q": q,
        "M": CM([[2, 1], [-1, 3]], vector=False),
        "A": r + 1j * j,
        "B": j + 1j * r,
        "V": p + 1j * q,
        "W": q + 1j * p,
        "G": 1.5 - 0.5j,
        "H": -0.5 + 2j,
        "X1": 0.75,
        "K": 3,
        "CM": CM,
    }


@pytest.mark.parametrize(
    ("statement", "want"),
    [
        # CMADD, CMSUB, CMMPY of named, computed and both computed.
        ("C = A + B", "A + B"),
        ("C = A - B", "A - B"),
        ("C = A*B", "A * B"),
        ("C = B*A", "B * A"),
        ("C = (A+B)*(A-B)", "(A + B) * (A - B)"),
        ("C = A*B - B*A", "A * B - B * A"),
        ("C = A - (B - A*B)", "A - (B - A * B)"),
        ("C = (A*B)*A + B", "A * B * A + B"),
        # MCMPL: a real operand, named, integer or computed.
        ("C = A + R", "A + R"),
        ("C = R - A", "R - A"),
        ("C = R*A", "R * A"),
        ("C = A*(R*J)", "A * (R * J)"),
        ("C = M", "M"),
        ("C = A*M - M", "A * M - M"),
        ("C = (R+J)*(A-B)", "(R + J) * (A - B)"),
        # CMCON: x+/y of vectors and matrices (1967 p.23).
        ("C = J+/R", "J + 1j * R"),
        ("C = (R*2.0)+/(J-R)", "2.0 * R + 1j * (J - R)"),
        ("C = R+/(J*R)", "R + 1j * (J * R)"),
        ("C = (R*J)+/J", "R * J + 1j * J"),
        ("C = M+/R", "M + 1j * R"),
        ("C = A + (R+/R)", "A + (R + 1j * R)"),
        # CSMMP and CSMDV: scalars named, constant, real, integer and
        # computed, on either side.
        ("C = G*A", "G * A"),
        ("C = A*G", "A * G"),
        ("C = A/G", "A / G"),
        ("C = 2.0*A", "2.0 * A"),
        ("C = A*X1", "A * X1"),
        ("C = A/K", "A / K"),
        ("C = (G*H)*A", "(G * H) * A"),
        ("C = A*(G+1.0)", "A * (G + 1.0)"),
        ("C = (A+B)/(G-H)", "(A + B) / (G - H)"),
        ("C = (X1+/K)*(A*B)", "complex(X1, K) * (A * B)"),
        ("C = R*G", "R * G"),
        ("C = (R+J)/H", "(R + J) / H"),
        ("C = A*RE(G)", "A * G.real"),
        ("C = (V*W)*A", "(V * W) * A"),
        ("C = A*(V*W) + B*MOD(G)", "A * (V * W) + B * abs(G)"),
        ("C = A_(1,2)*B", "A.rows[0][1] * B"),
        ("C = A*(A_(K-1,1) + B_(2,2))", "A * (A.rows[1][0] + B.rows[1][1])"),
        # Vectors: CMMPY of a matrix and a vector, either way.
        ("X = A*V", "A * V"),
        (
            "X = V*A",
            "V * A",
        ),
        ("X = V + W", "V + W"),
        ("X = (V+W)*G", "(V + W) * G"),
        ("X = P+/Q", "P + 1j * Q"),
        ("X = V - P", "V - P"),
        ("X = (A+B)*(V-W)", "(A + B) * (V - W)"),
        ("X = R*V", "R * V"),
    ],
)
def test_complex_nonscalar_operations_run(statement: str, want: str) -> None:
    result = run14(*tp(*_SET_UP14, statement), define=_DEFINE14, data=_DATA14)
    target = statement.split(" ", 1)[0]
    want_value = eval(want, {"complex": complex, "abs": abs}, _env14())  # noqa: S307
    same(cm(result, target), want_value)


@pytest.mark.parametrize(
    ("statement", "want"),
    [
        # CMMPY of two vectors: Σ a·conj(b), in CMPLX (LIB67 p.54).
        ("F = V*W", "V * W"),
        ("F = W*V", "W * V"),
        ("F = V*P", "V * P"),
        ("F = P*V", "P * V"),
        ("F = (V+W)*(V-W)", "(V + W) * (V - W)"),
        ("F = (A*V)*W", "(A * V) * W"),
        ("F = V*V + G", "V * V + G"),
        ("F = (V*W)*(W*V) - G*(V*W)", "(V * W) * (W * V) - G * (V * W)"),
        ("F = (V*W)/((A*V)*(B*W))", "(V * W) / ((A * V) * (B * W))"),
        ("F = (V*(P+/P))^2", "(V * (P + 1j * P)) ** 2"),
        ("Y1 = MOD(V*W) + RE((V+W)*V)", "abs(V * W) + ((V + W) * V).real"),
    ],
)
def test_complex_dot_products_run(statement: str, want: str) -> None:
    result = run14(*tp(*_SET_UP14, statement), define=_DEFINE14, data=_DATA14)
    got = (
        real(result, "Y1") if statement.startswith("Y1") else pair(result, "F")
    )
    close(got, eval(want, {"abs": abs}, _env14()))  # noqa: S307


def test_complex_nonscalars_in_an_rseq() -> None:
    # In an RSEQ, p.95's template changes PF and restores it (SPF
    # *END+1), and ←Qn pairs are private words, kept across the
    # recursive call.
    result = run14(
        "FN(N).=RSEQ",
        "    COMPLEX S",
        "    S = N+/1.0",
        "    Y = FN(N-1) if 1 < N, 0.5",
        "    C = C*A + S*B",
        "    X = (C*V)/(S*S) - V",
        "    RESULT = RE(X*W) + Y",
        "END",
        *tp(*_SET_UP14, "C = A - B", "Y1 = FN(4)"),
        define=(*_DEFINE14, "FUNCTION FN", "INTEGER N"),
        data=_DATA14,
    )
    env = _env14()
    a, b, v, w = env["A"], env["B"], env["V"], env["W"]
    c = a - b
    x = v

    def f(n: int) -> float:
        nonlocal c, x
        s = complex(n, 1)
        y = f(n - 1) if n > 1 else 0.5
        c = c * a + s * b
        x = (c * v) / (s * s) - v
        return (x * w).real + y

    y1 = f(4)
    same(cm(result, "C"), c)
    same(cm(result, "X"), x)
    close(real(result, "Y1"), y1)
    assert result.spirel.machine.b[6] == result.spirel.b6_start


def test_conditional_complex_nonscalar_equations() -> None:
    # 1967 p.30: each case makes its value in CSTAR (a named one by
    # CMCPY, a real one by MCMPL), and the one store is p.95's template.
    env = _env14()
    a, b, r = env["A"], env["B"], env["R"]
    for k, want in ((1, a), (2, r), (3, a * b - b), (4, None)):
        result = run14(
            *tp(
                *_SET_UP14,
                "C = B",
                f"K = {k}",
                "C = A if K = 1, R if K = 2, A*B - B if K = 3",
            ),
            define=_DEFINE14,
            data=_DATA14,
        )
        same(cm(result, "C"), b if want is None else want)


def _integer(result: RunResult[Spirel1968], name: str) -> int:
    s = result.spirel
    at = s.lookup(name)
    assert at is not None
    return mant_to_int(s.machine.mem[at])


def test_complex_space_and_dimensions() -> None:
    # VSPACE, MSPACE, LENGTH, ROW and COL of a complex argument are
    # CVSPA, CMSPA, CLENG, CROW and CCOL (call 110), the argument two
    # words on the B6-list (LIB67 p.17), dropped.
    cs = compile_source(
        program_set(
            *tp(
                "K = 2",
                "EXECUTE VSPACE(V,K+2)",
                "EXECUTE MSPACE(A,3,K)",
                "N1 = LENGTH(V)",
                "N2 = ROW(A)",
                "N3 = COL(A) + ROW(A)*10",
                "V_(K+2) = 1.0+/2.0",
                "A_(3,K) = V_(K+2)*V_(K+2)",
                "EXECUTE VSPACE(U,0)",
                "N4 = LENGTH(U) + 7",
            ),
            define=(
                "COMPLEX VECTORS U,V",
                "COMPLEX MATRIX A",
                "INTEGERS K,N1,N2,N3,N4",
            ),
        ),
        G67,
    )
    (p,) = cs.programs
    assert {"CVSPA", "CMSPA", "CLENG", "CROW", "CCOL"} <= set(call_targets(p))
    assert " CLA+2 V,B6+1" in p.ap1
    assert " CLA+2 V.,B6+1" in p.ap1
    result = run_1967(cs.programs, entry="TP")
    assert result.halt is Halt.HTR, result.detail
    assert [_integer(result, n) for n in ("N1", "N2", "N3", "N4")] == [
        4,
        3,
        32,
        7,
    ]
    # LIB67 p.49: a missing A gives 0 and the error line.
    assert result.printer == ["ERROR IN CLENG OPERAND"]
    same(cm(result, "V"), CM([[0, 0, 0, 1 + 2j]], vector=True))
    want = [[0j, 0j], [0j, 0j], [0j, (1 + 2j) ** 2]]
    same(cm(result, "A"), CM(want, vector=False))
    s = result.spirel
    assert s.machine.mem[s.define_pair("U")] == 0
    assert s.machine.mem[s.define_pair("U") + 1] == 0
    assert s.machine.b[6] == s.b6_start


def test_erase_complex_frees_both_halves() -> None:
    # ERASE frees both codewords' storage, as p.95's template does.
    counts = []
    for erase in (False, True):
        result = run14(
            *tp(
                "EXECUTE MSPACE(A,3,4)",
                "EXECUTE VSPACE(V,5)",
                "EXECUTE MSPACE(R,2,2)",
                *(["ERASE A,R,V"] if erase else []),
            ),
            define=("COMPLEX MATRIX A", "COMPLEX VECTOR V", "MATRIX R"),
        )
        s = result.spirel
        for name in ("A", "V"):
            at = s.define_pair(name)
            assert (s.machine.mem[at] == 0) is erase
            assert (s.machine.mem[at + 1] == 0) is erase
        counts.append(active_words(s))
    # Each half of A is 3 row codewords and 3 rows of 4, and of V 5
    # words, and R is 2 and 2 of 2; each block has a header word.
    halves = 2 * ((3 + 1) + 3 * (4 + 1)) + 2 * (5 + 1)
    assert counts[0] - counts[1] == halves + (2 + 1) + 2 * (2 + 1)


def test_complex_store_template_as_printed() -> None:
    # Planner's call 109: 1967 p.95's complex template, inline.  Its two
    # STEX calls have no SPF *END+1 after them, as printed; the one at
    # its end restores PF in a program that addresses through PF.
    cs = compile_source(
        wrap("C = A", define=("COMPLEX MATRICES A,C",), head="F(D,E)"), G67
    )
    (p,) = cs.programs
    lines = [x.split(";")[0].rstrip() for x in p.ap1.splitlines()]
    k = lines.index(" CLA A,U->B2")
    assert lines[k : k + 15] == [
        " CLA A,U->B2",
        " Z TSR *CMCPY,U->B1",
        " SPF @*END+1",
        " CLA,DBL C,R->B1",
        " Z TSR @*135,U->B2",
        " NOP Z,B1-1",
        " Z TSR @*135,U->B2",
        " CLA CSTAR,U->PF",
        " CLA,DBL PF,U->B2",
        " STO,DBL @B1",
        " B1 RPA B2,R->B2",
        " NOP Z,B1+1",
        " B1 RPA B2,R->Z",
        " Z STO,DBL PF",
        " SPF @*END+1",
    ]


def test_complex_library_errors() -> None:
    # LIB67's error lines, and no operation (p.70, p.51, p.52, p.53).
    result = run14(
        *tp(
            *_SET_UP14,
            "C = A",
            "C = A/(0.0+/0.0)",
            "EXECUTE MSPACE(D,3,3)",
            "E = A + D",
            "EXECUTE VSPACE(S1,3)",
            "X = V + S1",
            "F = V*S1",
            "E = D",
        ),
        define=(
            *_DEFINE14,
            "COMPLEX MATRICES D,E",
            "COMPLEX VECTOR S1",
        ),
        data=_DATA14,
    )
    assert result.printer[-4:] == [
        "ERROR IN CSMDV ARGUMENT +0",
        "ERROR IN CMADD DIMENSIONS",
        "ERROR IN CMADD DIMENSIONS",
        "ERROR IN CMMPY DIMENSIONS",
    ]


def test_complex_nonscalar_sibling_forms() -> None:
    # In a program addressing through PF, with library and ARRAY results
    # as real operands, dot products into elements, and a name on both
    # sides.
    env = _env14()
    a, b, v, w, p = env["A"], env["B"], env["V"], env["W"], env["P"]
    result = run14(
        "PG(D1,E1).=SEQ",
        "    C = (A+B)*(A-B)",
        "    X = (A*V)*D1 + V/E1",
        "    F = (V+W)*(V-W)",
        "END",
        *tp(
            *_SET_UP14,
            "EXECUTE PG(2.0,4.0)",
            "Y = MOD(F)",
            "D = C - A*TRAN(R)",
            "S1 = X + INV(R)*V",
            "EXECUTE VSPACE(RA,2)",
            "RA_(2) = P",
            "T1 = V + RA_(2)*2.0",
            "H = (RA_(2)+P)*V",
            "E = A",
            "E_(1,1) = (V+W)*(V-W)",
            "E_(2,1) = V*W",
            "A = A + B",
            "B = B*B",
            "E = E + A",
            "E = E*E - E",
        ),
        define=(
            *_DEFINE14,
            "FUNCTION PG",
            "SCALARS D1,E1,Y",
            "COMPLEX MATRICES D,E",
            "COMPLEX VECTORS S1,T1",
            "ARRAY RA",
        ),
        data=_DATA14,
    )
    c = (a + b) * (a - b)
    x = (a * v) * 2.0 + v / 4.0
    same(cm(result, "C"), c)
    same(cm(result, "X"), x)
    close(pair(result, "F"), (v + w) * (v - w))
    rt = CM([[1, 3], [2, 4]], vector=False)
    same(cm(result, "D"), c - a * rt)
    same(cm(result, "S1"), x + CM([[-2, 1], [1.5, -0.5]], vector=False) * v)
    same(cm(result, "T1"), v + 2.0 * p)
    close(pair(result, "H"), (p + p) * v)
    e = CM([row[:] for row in a.rows], vector=False)
    e.rows[0][0] = (v + w) * (v - w)
    e.rows[1][0] = v * w
    e = e + (a + b)
    same(cm(result, "A"), a + b)
    same(cm(result, "B"), b * b)
    same(cm(result, "E"), e * e - e)


def test_complex_storage_across_reorganizations() -> None:
    # STEX moves blocks when it reorganizes (SP68 p.76-78): the
    # back-references p.95's template sets with RPA keep both halves of
    # each complex value found.
    result = run14(
        *tp(
            "INTEGER N",
            "EXECUTE MSPACE(A,2,2)",
            "A_(1,1) = 1.0+/2.0",
            "A_(1,2) = 0.5+/0.5",
            "A_(2,1) = 1.5+/0.25",
            "A_(2,2) = 3.0-/1.0",
            "FOR N = 1,1,45",
            "EXECUTE MSPACE(T,N,N)",
            "EXECUTE MSPACE(W,N,3)",
            "B = A*A - A",
            "C = B + (A*(2.0+/1.0))*B",
            "A = A + C*(0.001+/0.0)",
            "D = A",
            "REPEAT",
        ),
        define=("COMPLEX MATRICES A,B,C,D,W", "MATRIX T"),
    )
    assert result.printer.count("REORGANIZATION") >= 2
    a = CM([[1 + 2j, 0.5 + 0.5j], [1.5 + 0.25j, 3 - 1j]], vector=False)
    for _ in range(45):
        b = a * a - a
        c = b + ((2 + 1j) * a) * b
        a = a + c * 0.001
    # 45 passes of floating rounding.
    for name in ("A", "D"):
        for g, w in zip(cm(result, name).rows, a.rows, strict=True):
            assert g == pytest.approx(w, rel=1e-8)


# ------------------------------- Task 15: complex parameters and results


def _ap1(cs: CompiledSet, name: str) -> list[str]:
    """Return program NAME's AP1 lines, comments dropped."""
    p = next(p for p in cs.programs if p.name == name)
    return [x.split(";")[0].rstrip() for x in p.ap1.splitlines()]


def test_complex_scalar_function() -> None:
    # 1967 p.87: a complex scalar RESULT is left in CMPLX (planner's call
    # 106); the caller loads U and R from CMPLX, since END's T7 TRA PF
    # sets U.  A single complex argument is two words on the B6-list
    # (p.83: "Each complex parameter is counted as two parameters").
    sq = ("SQ(X).=SEQ", "    RESULT = X*X", "END")
    define = ("COMPLEX X,G,H", "COMPLEX FUNCTION SQ")
    cs, result = run13(
        *sq, *tp("G = SQ(1.+/2.)", "H = SQ(G) + SQ(G+G)"), define=define
    )
    close(pair(result, "G"), -3 + 4j)
    close(pair(result, "H"), 5 * (-3 + 4j) ** 2)
    sq_lines = _ap1(cs, "SQ")
    assert " STO,DBL *CMPLX" in sq_lines
    assert sq_lines[sq_lines.index("END TRA @*137") + 1] == " SB6 @Z"
    lines = _ap1(cs, "TP")
    k = lines.index(" CLA,DBL ←K1")
    assert lines[k : k + 7] == [
        " CLA,DBL ←K1",
        " STO,DBL ←Q1",  # "Complex quantities are stored as pairs" (p.91)
        " Z BAU+2 @←Q1,B6+1",
        " Z BAU+2 @←Q1+1,B6+1",
        " TSR *SQ",
        " CLA,DBL *CMPLX",
        " STO,DBL *G",
    ]
    # An external's two parts, through its and ditto's reference words.
    assert " Z BAU+2 @*G,B6+1" in lines
    assert " Z BAU+2 @*G.,B6+1" in lines
    # A complex function's reference word is one word, its program's.
    assert "SQ REF *SQ" in lines
    assert not any(x.startswith("SQ. REF") for x in lines)


def test_complex_matrix_function() -> None:
    # Planner's call 106: a complex non-scalar RESULT is left in CSTAR;
    # RESULT = A copies A there by CMCPY with B1 null (INVERT words
    # 515-527), and the caller stores CSTAR by p.95's template.
    cs = compile_source(
        program_set(
            "DBL(A).=SEQ",
            "    RESULT = A+A",
            "END",
            "CP(A).=SEQ",
            "    RESULT = A",
            "END",
            *tp("DATA R,J", "A = R+/J", "B = DBL(A)", "C = CP(A)"),
            define=(
                "COMPLEX MATRICES A,B,C",
                "MATRICES R,J",
                "COMPLEX MATRIX FUNCTION DBL,CP",
            ),
        ),
        G67,
    )
    result = run_1967(cs.programs, entry="TP", data=_MATS)
    assert result.halt is Halt.HTR, result.detail
    a = CM([[1 + 0.5j, 2 - 1j], [3 + 2j, 4 + 0.25j]], vector=False)
    same(cm(result, "B"), a + a)
    same(cm(result, "C"), a)
    cp = _ap1(cs, "CP")
    k = cp.index(" CLA PF,U->B2")
    assert cp[k : k + 2] == [" CLA PF,U->B2", " Z TSR *CMCPY,U->B1"]
    for name in ("CP", "DBL"):
        assert " CLA CSTAR,U->PF" not in _ap1(cs, name)  # no store
    assert " CLA PF,U->B1" in _ap1(cs, "DBL")
    tp_lines = _ap1(cs, "TP")
    k = tp_lines.index(" TSR *DBL")
    assert tp_lines[k - 2 : k + 2] == [
        " CLA+2 A,B6+1",
        " CLA+2 A.,B6+1",
        " TSR *DBL",
        " CLA,DBL B,R->B1",
    ]


def test_complex_parameter_frame() -> None:
    # 1967 p.83: a complex parameter counts two, so P(B) has the
    # multi-parameter frame (INVERT's, p.79 word 1), with B at PF+0 and
    # its ditto at PF+1 (INVERT's "PARAMETERS AT PF+").
    cs = compile_source(
        program_set(
            "P(B).=SEQ",
            "    B_(1,2) = 5.0+/6.0",
            "    G = B_(2,1)",
            "    C = B",
            "    B = C*(2.0+/0.0)",
            "END",
            *tp("DATA R,J", "A = R+/J", "EXECUTE P(A)"),
            define=(
                "COMPLEX MATRICES A,B,C",
                "MATRICES R,J",
                "COMPLEX G",
                "FUNCTION P",
            ),
        ),
        G67,
    )
    lines = _ap1(cs, "P")
    k = lines.index("←BGIN -Z TRA @*136,U->R")
    assert lines[k : k + 3] == [
        "←BGIN -Z TRA @*136,U->R",
        " SPF @B6-d12",
        " PF RPA,WTG END+1",
    ]
    assert " STO,DBL *PF" in lines  # B_(1,2) through PF, ditto PF+1
    assert " CLA,DBL *PF" in lines
    assert " CLA PF,U->B2" in lines  # C = B: CMCPY of B's codeword
    assert " CLA,DBL PF,R->B1" in lines  # B = ...: both of B's words
    assert lines[lines.index("END TRA @*137") + 1] == " SB6 @Z"
    result = run_1967(cs.programs, entry="TP", data=_MATS)
    assert result.halt is Halt.HTR, result.detail
    a = CM([[1 + 0.5j, 5 + 6j], [3 + 2j, 4 + 0.25j]], vector=False)
    same(cm(result, "C"), a)
    same(cm(result, "A"), a * 2)
    close(pair(result, "G"), 3 + 2j)
    assert result.spirel.machine.b[6] == result.spirel.b6_start


def test_mixed_parameters() -> None:
    # p.83: X, complex, is PF+0 and PF+1, so K is PF+2, and p is 3.
    cs, result = run13(
        "F(X,K).=SEQ",
        "    RESULT = X*K",
        "END",
        "R(K,X).=RSEQ",
        "    RESULT = X*K",
        "END",
        *tp("G = 1.0-/2.0", "H = F(G,3) + R(2,G)"),
        define=("COMPLEX X,G,H", "COMPLEX FUNCTION F,R", "INTEGER K"),
    )
    close(pair(result, "H"), 5 * (1 - 2j))
    f = _ap1(cs, "F")
    assert " SPF @B6-d13" in f
    assert " 53100 -*PF+d2" in f  # K
    assert " CLA @*PF,U->B1" in f  # X
    # In an RSEQ, parameters are at PF-p ... PF-1 (p.85): K at PF-3,
    # X at PF-2 and PF-1; B6 is backed up by p = 3.
    r = _ap1(cs, "R")
    assert " 53100 -*PF-d3" in r
    assert " CLA @*PF-d2,U->B1" in r
    assert " T7 AB6 @77774,R->CC" in r


_CALLS15 = (
    "PW(X,N).=RSEQ",
    "    RESULT = X*PW(X,N-1) if 0 < N, 1.0+/0.0",
    "END",
    "SC(M,S).=RSEQ",
    "    M = M*S",
    "END",
    "CP(A).=SEQ",
    "    RESULT = A",
    "END",
    "AD(X,A,Y,B).=SEQ",
    "    RESULT = A*X + B*Y",
    "END",
    "FW(X,N).=SEQ",
    "    RESULT = PW(X,N) - PW(X*(0.0+/1.0),N)",
    "END",
)
_DEFINE15 = (
    "COMPLEX MATRICES A,B,C,D,E",
    "MATRICES R,J",
    "COMPLEX G,H,X,Y,S,P1",
    "COMPLEX MATRIX FUNCTION CP,AD",
    "COMPLEX FUNCTION PW,FW",
    "FUNCTION SC",
    "INTEGER K,N,L",
    "COMPLEX MATRIX M",
    "COMPLEX VECTOR V",
)


def test_complex_calls_run() -> None:
    # Every form of complex argument, by name and computed, in each
    # position; recursion through an RSEQ's complex parameter (p.85);
    # a parameter passed on; computed vector and matrix arguments,
    # *←Qn and *←Qn+1 with the * bit (p.91), of programs and of ROW and
    # LENGTH (LIB67 p.17: "Two words are used on the B6-list for each
    # complex argument").
    result = run14(
        *_CALLS15,
        *tp(
            "COMPLEX Q",
            "LET Z1=0.5+/1.0",
            "DATA R,J",
            "A = R+/J",
            "B = J+/R",
            "EXECUTE VSPACE(V,3)",
            "H = 1.0+/0.5",
            "Q = 2.0-/1.0",
            "G = PW(H,3) + PW(Q,2) + PW(Z1,2) + PW(A_(1,2),2)",
            "P1 = FW(H*Q,2) + PW(PW(H,2),2)",
            "C = AD(H, A+B, Q*H, CP(B))",
            "D = AD(Z1, A, H, B-A) - CP(A*B)",
            "E = B",
            "EXECUTE SC(E, H*Q)",
            "K = ROW(A*B) + LENGTH(V+V) + COL(CP(A)+B)",
        ),
        define=_DEFINE15,
        data=_MATS,
    )
    a = CM([[1 + 0.5j, 2 - 1j], [3 + 2j, 4 + 0.25j]], vector=False)
    b = CM([[0.5 + 1j, -1 + 2j], [2 + 3j, 0.25 + 4j]], vector=False)
    h, q, z1 = 1 + 0.5j, 2 - 1j, 0.5 + 1j
    close(pair(result, "G"), h**3 + q**2 + z1**2 + (2 - 1j) ** 2)
    close(pair(result, "P1"), 2 * (h * q) ** 2 + (h * h) ** 2)
    same(cm(result, "C"), (a + b) * h + b * (q * h))
    same(cm(result, "D"), a * z1 + (b - a) * h - a * b)
    same(cm(result, "E"), b * (h * q))
    assert _integer(result, "K") == 2 + 3 + 2
    assert result.spirel.machine.b[6] == result.spirel.b6_start


def test_complex_calls_do_not_leak() -> None:
    # Review Focus 3 for calls: each computed complex vector or matrix
    # argument is a pair ←Qn freed by STEX after the call (1967 p.91), so
    # 300 passes leave STEX and B6 as one pass does.
    results = []
    for passes in (1, 300):
        result = run14(
            *_CALLS15,
            *tp(
                "DATA R,J",
                "A = R+/J",
                "B = A",
                "EXECUTE VSPACE(V,3)",
                "G = 0.0",
                "H = 1.0+/0.5",
                f"FOR L = 1,1,{passes}",
                "G = G + PW(H,3)",
                "EXECUTE SC(B, (1.0+/0.0)/PW(H,0))",
                "C = CP(A+B) + AD(H, A+B, H, B-A)",
                "K = ROW(A*B) + LENGTH(V+V)",
                "REPEAT",
            ),
            define=_DEFINE15,
            data=_MATS,
        )
        a = CM([[1 + 0.5j, 2 - 1j], [3 + 2j, 4 + 0.25j]], vector=False)
        h = 1 + 0.5j
        close(pair(result, "G"), passes * h**3)
        same(cm(result, "B"), a)
        same(cm(result, "C"), (a + a) + (a + a) * h)
        assert _integer(result, "K") == 5
        results.append(result)
    once, many = results
    assert active_words(many.spirel) == active_words(once.spirel)
    for result in results:
        assert result.spirel.machine.b[6] == result.spirel.b6_start


def test_computed_complex_argument_pushed_with_the_star_bit() -> None:
    cs = compile_source(
        program_set(
            *tp("K = ROW(A+A)"),
            define=("COMPLEX MATRIX A", "INTEGER K"),
        ),
        G67,
    )
    lines = _ap1(cs, "TP")
    k = lines.index(" TSR *CROW")
    assert lines[k - 4 : k + 7] == [
        " CLA @←Q1,U->B1",
        " B1 BNA+2 ←NUMB,B6+1",
        " CLA @←Q1+1,U->B1",
        " B1 BNA+2 ←NUMB,B6+1",
        " TSR *CROW",
        " STO B6,B6+1",
        " CLA @←Q1+1,U->B1",
        " Z TSR @*135,U->B2",
        " NOP Z,B1-1",
        " Z TSR @*135,U->B2",
        " CLA B6-1,B6-1",
    ]


@pytest.mark.parametrize(
    ("call", "k", "param", "what"),
    [
        ("G = SQ(1.0)", 1, "X", "complex"),
        ("Y = F2(G,1.0)", 1, "U1", "not complex"),
        ("Y = F2(1.0,G)", 2, "V1", "not complex"),
    ],
)
def test_complex_argument_must_match_its_parameter(
    call: str, k: int, param: str, what: str
) -> None:
    # Within one compile a complex argument, two words, must meet a
    # complex parameter (1967 p.91): a mismatch would shift the words
    # after it (our check; the manuals give none).
    with pytest.raises(GenieError) as err:
        compile_source(
            program_set(
                "SQ(X).=SEQ",
                "    RESULT = X*X",
                "END",
                "F2(U1,V1).=SEQ",
                "    RESULT = U1+V1",
                "END",
                *tp(call),
                define=(
                    "COMPLEX X,G",
                    "COMPLEX FUNCTION SQ",
                    "FUNCTION F2",
                ),
            ),
            G67,
        )
    name = call.split("= ")[1].split("(", maxsplit=1)[0]
    assert err.value.message == (
        f"argument {k} of {name}: its parameter {param} is {what}, and a "
        "complex value is two words (1967 p.91)"
    )


# ------------------------------------------------- Task 16: complex I/O

DITTO = "←←←←←"  # ditto as the printer spells it (1967 p.39)
_R = [[1.0, 2.0], [3.0, 4.0]]
_J = [[0.5, -1.0], [2.0, 0.25]]
_A16 = [
    [complex(x, y) for x, y in zip(r, j, strict=True)]
    for r, j in zip(_R, _J, strict=True)
]


def run16(
    *lines: str,
    define: tuple[str, ...] = (),
    data: str = "",
    data_frames: tuple[int, ...] = (),
) -> RunResult[Spirel1968]:
    """Compile the programs LINES and run TP, which must end normally."""
    cs = compile_source(program_set(*lines, define=define), G67)
    result = run_1967(
        cs.programs, entry="TP", data=data, data_frames=data_frames
    )
    assert result.halt is Halt.HTR, result.detail
    assert result.detail == ""
    return result


def _words(values: list[list[float]]) -> list[list[int]]:
    return [[float_word(x) for x in r] for r in values]


def test_print_complex_scalar() -> None:
    # Planner's call 100 (1967 p.39-40: "two items"): the real part under
    # the name, the imaginary part under ditto, in call 31's fields.
    result = run16(*tp("G = 1.5-/2.0", "PRINT G"), define=("COMPLEX G",))
    assert result.printer == [
        "G     +1.500000000000e+00  ←←←←← -2.000000000000e+00"
    ]
    # PRINT's two items are documented; the rest of the verbs' are not.
    assert "complex-data" not in result.reconstructions


def test_print_complex_matrix() -> None:
    # A's real block under its name, then the imaginary block under
    # ditto, each in call 9's layout; a complex vector likewise, and the
    # scalars of the list around them keep call 31's fields.
    result = run16(
        *tp(
            "SET SL^14",
            "DATA R,J",
            "A = R+/J",
            "EXECUTE VSPACE(V,2)",
            "V_1 = 1.0+/2.0",
            "V_2 = 3.0-/4.0",
            "X = 7.0",
            "G = 0.5+/0.25",
            "PRINT A,X,G,V",
        ),
        define=(
            "COMPLEX MATRIX A",
            "MATRIX R,J",
            "COMPLEX VECTOR V",
            "COMPLEX G",
        ),
        data=mdata(_R) + mdata(_J),
    )
    v_re = [[float_word(1.0), float_word(3.0)]]
    v_im = [[float_word(2.0), float_word(-4.0)]]
    assert result.printer == format_print_1967(
        [
            ("A", Shape.MATRIX, _words(_R)),
            (DITTO, Shape.MATRIX, _words(_J)),
            ("X.", Shape.SCALAR, [[float_word(7.0)]]),
            ("G", Shape.SCALAR, [[float_word(0.5)]]),
            (DITTO, Shape.SCALAR, [[float_word(0.25)]]),
            ("V", Shape.VECTOR, v_re),
            (DITTO, Shape.VECTOR, v_im),
        ]
    )
    assert result.printer[3] == DITTO  # the imaginary block's name line


def test_data_complex_scalar_and_matrix() -> None:
    # Planner's call 99: DATA G,A reads G's two numbers, then A's real
    # matrix record and its imaginary one; with SL14 off each item's
    # name is printed, ditto for the second.
    result = run16(
        *tp("DATA G,A"),
        define=("COMPLEX G", "COMPLEX MATRIX A"),
        data="1.5\n-2.0\n" + mdata(_R) + mdata(_J),
    )
    close(pair(result, "G"), 1.5 - 2j)
    same(cm(result, "A"), CM(_A16, vector=False))
    assert result.printer == [
        "DATA G",
        f"DATA {DITTO}",
        "DATA A",
        f"DATA {DITTO}",
    ]
    assert "complex-data" in result.reconstructions


_IO16 = ("COMPLEX G", "COMPLEX MATRIX A", "COMPLEX VECTOR V", "INTEGER K")
_DATA16 = (
    "1.5\n-2.0\n"
    + mdata(_R)
    + mdata(_J)
    + vdata([1.0, 2.0])
    + vdata([-3.0, 0.5])
    + "7\n"
)


def test_punch_read_complex_round_trip() -> None:
    # PUNCH G, A and V punch each half as a block, the second named ditto
    # (call 99); READ reads them back by those names, each half anew.
    first = run16(
        *tp("DATA G,A,V,K", "PUNCH G,A,K,V"), define=_IO16, data=_DATA16
    )
    second = run16(
        *tp("READ G,A,K,V"),
        define=_IO16,
        data_frames=tuple(first.punch),
    )
    close(pair(second, "G"), 1.5 - 2j)
    same(cm(second, "A"), CM(_A16, vector=False))
    same(cm(second, "V"), CM([[1 - 3j, 2 + 0.5j]], vector=True))
    assert _integer(second, "K") == 7
    assert "complex-data" in second.reconstructions
    # READ checks each block's name: a list in another order stops.
    swapped = compile_source(program_set(*tp("READ A,G"), define=_IO16), G67)
    result = run_1967(
        swapped.programs, entry="TP", data_frames=tuple(first.punch)
    )
    assert result.halt is Halt.HANG
    assert result.detail == "GENIE: READ A: the tape holds another name"


def test_dpunch_complex() -> None:
    # Planner's call 51 with call 99: DPUNCH punches what DATA reads
    # back, each half in turn.
    first = run16(
        *tp("DATA G,A,V,K", "DPUNCH G,A,K,V"), define=_IO16, data=_DATA16
    )
    second = run16(
        *tp("DATA G,A,K,V"),
        define=_IO16,
        data_frames=tuple(first.punch),
    )
    close(pair(second, "G"), 1.5 - 2j)
    same(cm(second, "A"), CM(_A16, vector=False))
    same(cm(second, "V"), CM([[1 - 3j, 2 + 0.5j]], vector=True))
    assert _integer(second, "K") == 7


def test_complex_io_parameter_words() -> None:
    # Each complex item is two parameter words, the second named ditto
    # (75 75757 ... 57): ditto's reference word for an external, the next
    # word for an internal or a constant, the next parameter word for a
    # parameter (1967 p.91).
    cs = compile_source(
        program_set(
            "P(H,B).=SEQ",
            "    PRINT H,B",
            "END",
            *tp("LET Z1=0.5+/1.0", "COMPLEX Q", "Q = Z1", "PRINT G,Q,Z1,A"),
            define=("COMPLEX G,H", "COMPLEX MATRIX A,B"),
        ),
        G67,
    )
    tp_lines = _ap1(cs, "TP")
    k = tp_lines.index(" SB1 @2")
    assert tp_lines[k + 2 : k + 11] == [
        " 46 25252 @-G,52",
        " 75 75757 @-G.,57",
        " 60 25252 @-Q,52",
        " 75 75757 @-Q+1,57",
        " 71 01252 @-Z1,52",
        " 75 75757 @-Z1+1,57",
        " 40 25252 @-A,52",
        " 75 75757 @-A.,57",
        " OCT 0",
    ]
    p_lines = _ap1(cs, "P")
    k = p_lines.index(" SB1 @2")
    assert p_lines[k + 2 : k + 7] == [
        " 47 25252 @-*PF,52",
        " 75 75757 @-*PF+d1,57",
        " 41 25252 @-PF+d2,52",
        " 75 75757 @-PF+d3,57",
        " OCT 0",
    ]


def test_complex_io_of_parameters() -> None:
    # A complex scalar and a complex matrix parameter in DATA and PRINT:
    # the parameter words reach the caller's pair and both codewords.
    result = run16(
        "P(H,B).=SEQ",
        "    DATA H,B",
        "    PRINT H",
        "END",
        *tp("EXECUTE P(G,A)", "PRINT G"),
        define=("COMPLEX G,H", "COMPLEX MATRIX A,B", "FUNCTION P"),
        data="1.5\n-2.0\n" + mdata(_R) + mdata(_J),
    )
    close(pair(result, "G"), 1.5 - 2j)
    same(cm(result, "A"), CM(_A16, vector=False))
    fields = "+1.500000000000e+00  ←←←←← -2.000000000000e+00"
    assert result.printer[-2:] == [f"H     {fields}", f"G     {fields}"]


def test_complex_io_in_an_rseq() -> None:
    # An RSEQ's complex private is copied, both words, to a two-word
    # ←IOn around the ←INOU call, and back after DATA (reconstruction
    # rseq-io-copy): each level of the recursion reads and prints its
    # own pair.
    result = run16(
        "F(N).=RSEQ",
        "    COMPLEX G",
        "    DATA G",
        "    Y = F(N-1) if 1 < N, 0.0",
        "    PRINT G",
        "    RESULT = RE(G) + 10.0*IM(G) + Y",
        "END",
        *tp("SET SL^14", "Y1 = F(3)"),
        define=("FUNCTION F", "INTEGER N", "SCALAR Y1"),
        data="1.0\n2.0\n3.0\n4.0\n5.0\n6.0\n",
    )
    assert real(result, "Y1") == pytest.approx(1 + 20 + 3 + 40 + 5 + 60)
    assert result.printer == [
        f"G     {format_number(float_word(x))}  {DITTO} "
        f"{format_number(float_word(y))}"
        for x, y in ((5.0, 6.0), (3.0, 4.0), (1.0, 2.0))
    ]
    f_lines = _ap1(
        compile_source(
            program_set(
                "F(N).=RSEQ",
                "    COMPLEX G",
                "    DATA G",
                "    RESULT = RE(G)",
                "END",
                define=("FUNCTION F", "INTEGER N"),
            ),
            G67,
        ),
        "F",
    )
    assert "←IO1 OCT 0" in f_lines
    assert f_lines[f_lines.index("←IO1 OCT 0") + 1] == " OCT 0"


def test_complex_data_in_a_loop() -> None:
    # 300 passes of DATA and PRINT of a complex matrix leave STEX and B6
    # as one pass does: each DATA makes both halves anew through STEX.
    results = []
    for passes in (1, 300):
        result = run16(
            *tp(
                "SET SL^14",
                f"FOR L = 1,1,{passes}",
                "DATA A,G",
                "PRINT G",
                "REPEAT",
            ),
            define=("COMPLEX MATRIX A", "COMPLEX G", "INTEGER L"),
            data=(mdata(_R) + mdata(_J) + "1.0\n2.0\n") * passes,
        )
        same(cm(result, "A"), CM(_A16, vector=False))
        close(pair(result, "G"), 1 + 2j)
        assert len(result.printer) == passes
        results.append(result)
    once, many = results
    assert active_words(many.spirel) == active_words(once.spirel)
    for result in results:
        assert result.spirel.machine.b[6] == result.spirel.b6_start


def test_complex_input_and_output() -> None:
    # The user's OUTPUT program is entered once per item (LIB67 p.95),
    # a complex item's two: G, then ditto with the imaginary part's
    # address, and A's two codewords in their own call (call 30).
    cs = compile_source(
        program_set(
            *tp("G = 1.5-/2.0", "OUTPUT G,A"),
            define=("COMPLEX G", "COMPLEX MATRIX A"),
        ),
        G67,
    )
    s = Spirel1968()
    install67(s)
    for p in cs.programs:
        s.load_program(p.name, list(p.words), fixed=p.fixed, prefix=p.prefix)
    words = assemble(
        " ORG\n T7 STO *CELL\n CLA CELL\n ADD @1\n STO CELL\n TRA PF\n"
        "CELL OCT 0\n END\n"
    ).block()
    log = s.load_program("OUTPUT", words) + 5
    m = s.machine
    m.mem[log] = log + 1
    assert s.execute("TP", [0]) is Halt.HTR, m.halt_detail
    assert m.mem[log] == log + 5
    t7 = [m.mem[log + 1 + k] for k in range(4)]
    names = [w >> 24 for w in t7]
    assert names == [name_word(n) >> 24 for n in ("G", DITTO, "A", DITTO)]
    assert [w >> 18 & 0o7 for w in t7] == [0, 0, 4, 4]
    g = s.define_pair("G")
    a = s.define_pair("A")
    assert [w & 0o77777 for w in t7] == [g, g + 1, a, a + 1]
    assert float_value(m.mem[g + 1]) == -2.0


# ------------------------------- Task 18: the rest of the complex vocabulary


def _pair_words(z: complex) -> tuple[int, int]:
    return float_word(z.real), float_word(z.imag)


def _reals(result: RunResult[Spirel1968], name: str) -> list[list[float]]:
    """Return the real external vector or matrix NAME, by row."""
    s = result.spirel
    at = s.lookup(name)
    assert at is not None
    got = rows(s, at)
    assert got is not None
    return [[float_value(w) for w in row] for row in got]


def _det2(m: list[list[complex]]) -> complex:
    return m[0][0] * m[1][1] - m[0][1] * m[1][0]


def _inverse2(m: list[list[complex]]) -> list[list[complex]]:
    d = _det2(m)
    return [[m[1][1] / d, -m[0][1] / d], [-m[1][0] / d, m[0][0] / d]]


@pytest.mark.parametrize(
    ("name", "z", "want"),
    [
        # Checked by hand from each page (LIB67 p.60, p.97, p.131, p.31).
        ("CONJ", 1 + 2j, 1 - 2j),
        ("ITIME", 1 + 2j, -2 + 1j),  # "-y+ix"
        ("POLAR", 2j, complex(2, math.pi / 2)),
        ("POLAR", 3 + 4j, complex(5, math.atan2(4, 3))),
        ("POLAR", -1 + 0j, complex(1, math.pi)),
        ("POLAR", -1j, complex(1, 3 * math.pi / 2)),  # 0 <= θ < 2π
        ("POLAR", 0j, 0j),  # "if x = y = 0, then r = θ = 0"
        ("CARTN", complex(2, 0), 2 + 0j),
        ("CARTN", complex(3, math.pi), -3 + 0j),
        # The elementary functions where a value is known exactly, and
        # the branches LIB67 gives CSQR and CLOG (p.73, p.50: "imaginary
        # part >= 0").
        ("CSQR", 3 + 4j, 2 + 1j),
        ("CSQR", 3 - 4j, -2 + 1j),
        ("CSQR", -4 + 0j, 2j),
        ("CEXP", 0j, 1 + 0j),
        ("CLOG", 1 + 0j, 0j),
        ("CLOG", -1 + 0j, complex(0, math.pi)),
        ("CLOG", -1j, complex(0, 3 * math.pi / 2)),
        ("CSIN", 0j, 0j),
        ("CCOS", 0j, 1 + 0j),
        ("CTAN", 0j, 0j),
        ("CSNH", 0j, 0j),
        ("CCSH", 0j, 1 + 0j),
        ("CTNH", 0j, 0j),
        ("CASN", 0j, 0j),
        ("CATN", 0j, 0j),
        ("CASNH", 0j, 0j),
        ("CACSH", 1 + 0j, 0j),
        ("CATNH", 0j, 0j),
    ],
)
def test_complex_scalar_functions_exact(
    name: str, z: complex, want: complex
) -> None:
    # LIB67 p.17: the argument's two parts' addresses on the B6-list,
    # dropped; the result in CMPLX (and U and R).  The words are the
    # value's own: CARTN(3, π) is -3 to within the word's last bits.
    s, seen = _c_routine(name, push=z)
    assert seen["b6"] == -2
    got = complex(float_value(seen["u"]), float_value(seen["r"]))
    if name == "CARTN":
        assert got == pytest.approx(want, abs=1e-11)
    else:
        assert (seen["u"], seen["r"]) == _pair_words(want)
    assert _cmplx(s) == got
    assert s.machine.printer.lines == []


def test_real_and_imaginary_part_stand_ins() -> None:
    # LIB67 p.136, p.94: RE and IM in U and T7, for assembly coding.
    for name, want in (("RE", 1.5), ("IM", -2.0)):
        _, seen = _c_routine(name, push=1.5 - 2j)
        assert seen["u"] == seen["t7"] == float_word(want)
        assert seen["b6"] == -2


_ELEMENTARY = {
    "SQR": cmath.sqrt,
    "EXP": cmath.exp,
    "LOG": cmath.log,
    "SIN": cmath.sin,
    "COS": cmath.cos,
    "TAN": cmath.tan,
    "COT": lambda z: 1 / cmath.tan(z),
    "ASIN": cmath.asin,
    "ATAN": cmath.atan,
    "SINH": cmath.sinh,
    "COSH": cmath.cosh,
    "TANH": cmath.tanh,
    "ASINH": cmath.asinh,
    "ACOSH": cmath.acosh,
    "ATANH": cmath.atanh,
}


@pytest.mark.parametrize("generic", list(_ELEMENTARY))
def test_complex_elementary_functions(generic: str) -> None:
    # Planner's call 112: at z = 0.5+0.25i each is cmath's (CCOT as
    # 1/tan), by the generic name and by the complex name, alone, in a
    # formula and of a computed argument.
    form = GENERIC_COMPLEX[generic[:5]]
    cs, result = run13(
        *tp(
            "G = 0.5+/0.25",
            f"H = {generic}(G)",
            f"K = {form}(G)",
            f"P1 = 2.0*{generic}(G*(1.0+/0.0)) - {form}(G+0.0)",
            f"X1 = RE({generic}(G)) + IM({form}(G))",
        ),
        define=("COMPLEX G,H,K,P1", "SCALAR X1"),
    )
    want = _ELEMENTARY[generic](0.5 + 0.25j)
    for name in ("H", "K", "P1"):
        close(pair(result, name), want)
    close(real(result, "X1"), want.real + want.imag)
    assert f" TSR *{form}" in cs.ap1
    inverse = form in ("CASN", "CATN", "CASNH", "CACSH", "CATNH")
    assert ("complex-inverse-branches" in result.reconstructions) == inverse


@pytest.mark.parametrize(
    ("name", "z", "want", "part"),
    [
        # LIB67 p.45, p.68, p.40, p.75, p.41, p.69, p.42, p.76, p.50,
        # p.35, p.36: the result for the limit, or 0, and the error line
        # with the part the limit is on.
        ("CEXP", 171 + 1j, cmath.exp(170 + 1j), "+1.710000000000e+02"),
        ("CEXP", -171 + 1j, 0j, None),  # 0, with no line (p.45)
        ("CSIN", 1 + 171j, cmath.sin(1 + 170j), "+1.710000000000e+02"),
        ("CCOS", 1 - 171j, cmath.cos(1 - 170j), "-1.710000000000e+02"),
        ("CTAN", 1 + 86j, cmath.tan(1 + 85j), "+8.600000000000e+01"),
        ("CCOT", 1 + 86j, 1 / cmath.tan(1 + 85j), "+8.600000000000e+01"),
        ("CCOT", 0j, 0j, "+0"),  # a pole, as COT's (p.65; our choice)
        ("CSNH", -171 + 1j, cmath.sinh(-170 + 1j), "-1.710000000000e+02"),
        ("CCSH", 171 + 1j, cmath.cosh(170 + 1j), "+1.710000000000e+02"),
        ("CTNH", 86 + 1j, cmath.tanh(85 + 1j), "+8.600000000000e+01"),
        ("CLOG", 0j, 0j, "+0"),
        ("CATN", 1j, 0j, "+1.000000000000e+00"),
        ("CATN", -1j, 0j, "-1.000000000000e+00"),
        ("CATNH", 1 + 0j, 0j, "+1.000000000000e+00"),
        ("CATNH", -1 + 0j, 0j, "-1.000000000000e+00"),
    ],
)
def test_complex_function_error_limits(
    name: str, z: complex, want: complex, part: str | None
) -> None:
    # Planner's call 112 has CEXP, CSNH and CCSH beyond 170 give 0; the
    # pages give "result for RE(A) = 170.0" (LIB67 p.3, p.45, p.69, p.42),
    # as EXP's does (p.4), and the pages are followed.
    s, seen = _c_routine(name, push=z)
    got = complex(float_value(seen["u"]), float_value(seen["r"]))
    assert got == pytest.approx(want, rel=1e-10, abs=1e-12)
    lines = s.machine.printer.lines
    if part is None:
        assert lines == []
    else:
        assert lines == [f"ERROR IN {name} ARGUMENT {part}"]


def test_complex_function_error_goes_on() -> None:
    # A library error prints its line and the run goes on (LIB67 p.4-5).
    _, result = run13(
        *tp("H = LOG(0.0+/0.0)", "G = EXP(171.0+/0.0) + SQR(-4.0+/0.0)"),
        define=("COMPLEX G,H",),
    )
    assert result.printer == [
        "ERROR IN CLOG ARGUMENT +0",
        "ERROR IN CEXP ARGUMENT +1.710000000000e+02",
    ]
    close(pair(result, "H"), 0j)
    close(pair(result, "G"), cmath.exp(170) + 2j)


def test_complex_maps() -> None:
    # LIB67 p.60, p.97, p.131, p.31, and the matrix forms p.107, p.115,
    # p.120, p.105, p.122, p.111, by the generic names (call 110) and
    # the complex names.
    result = run14(
        *tp(
            "DATA R,J,P,Q",
            "G = 1.0+/2.0",
            "H = CONJ(G)",
            "K = ITIMES(G)",
            "F = POLAR(0.0+/2.0)",
            "S = CARTN(F)",
            "A = R+/J",
            "V = P+/Q",
            "B = CONJ(A)",
            "C = ITIMES(A) - MITIM(A)",
            "E = POLAR(A)",
            "D = CARTN(MPOLA(A))",
            "X = MCONJ(V)",
            "W = RE(V)",
            "U = IM(V) + MIM(V)",
            "M = RE(A)",
            "N = MRE(A) + IM(A)",
        ),
        define=(
            "COMPLEX G,H,K,F,S",
            "COMPLEX MATRICES A,B,C,D,E",
            "COMPLEX VECTORS V,X",
            "MATRICES R,J,M,N",
            "VECTORS P,Q,W,U",
        ),
        data=_MATS + vdata([1.0, -2.0]) + vdata([0.5, 3.0]),
    )
    s = result.spirel
    m = s.machine
    assert m.mem[s.define_pair("H")] == float_word(1.0)
    assert m.mem[s.define_pair("H") + 1] == float_word(-2.0)
    close(pair(result, "K"), -2 + 1j)
    f = s.define_pair("F")
    assert (m.mem[f], m.mem[f + 1]) == _pair_words(complex(2, math.pi / 2))
    close(pair(result, "S"), 2j)
    a = CM([[1 + 0.5j, 2 - 1j], [3 + 2j, 4 + 0.25j]], vector=False)
    v = CM([[1 + 0.5j, -2 + 3j]], vector=True)
    same(cm(result, "B"), a._map(lambda z: z.conjugate()))
    same(cm(result, "C"), a._map(lambda z: 0j))
    # POLAR's angle is in [0, 2π) (p.120): A_(1,2) = 2-1i's is 2π - 0.46.
    same(
        cm(result, "E"),
        a._map(lambda z: complex(abs(z), cmath.phase(z) % (2 * math.pi))),
    )
    same(cm(result, "D"), a)
    same(cm(result, "X"), v._map(lambda z: z.conjugate()))

    assert _reals(result, "W") == [[1.0, -2.0]]
    assert _reals(result, "U") == [[1.0, 6.0]]
    assert _reals(result, "M") == [[1.0, 2.0], [3.0, 4.0]]
    assert _reals(result, "N") == [[1.5, 1.0], [5.0, 4.25]]
    assert result.printer == ["DATA R.", "DATA J", "DATA P", "DATA Q"]


def _matrix_data(values: list[list[complex]]) -> str:
    return mdata([[z.real for z in r] for r in values]) + mdata(
        [[z.imag for z in r] for r in values]
    )


def _vector_data(values: list[complex]) -> str:
    return vdata([z.real for z in values]) + vdata([z.imag for z in values])


# INVERT's 3x3 data (tests/genie_invert_test.py), dyadic.
_THREE = [
    [2 + 1j, 1 - 1j, 0.5j],
    [1 + 0j, 3 + 0j, 1 + 2j],
    [0.5 - 0.5j, 1j, 1 + 1j],
]


def _exact_det(m: list[list[complex]]) -> complex:
    """Return M's determinant in Fractions, its parts dyadic."""
    type Pair = tuple[Fraction, Fraction]

    def mul(x: Pair, y: Pair) -> Pair:
        return x[0] * y[0] - x[1] * y[1], x[0] * y[1] + x[1] * y[0]

    def det(rows_: list[list[Pair]]) -> Pair:
        if len(rows_) == 1:
            return rows_[0][0]
        total = (Fraction(0), Fraction(0))
        for j, x in enumerate(rows_[0]):
            minor = [r[:j] + r[j + 1 :] for r in rows_[1:]]
            term = mul(x, det(minor))
            sign = -1 if j % 2 else 1
            total = (total[0] + sign * term[0], total[1] + sign * term[1])
        return total

    exact = det([[(Fraction(z.real), Fraction(z.imag)) for z in r] for r in m])
    return complex(float(exact[0]), float(exact[1]))


def test_cinv_matches_invert() -> None:
    # LIB67 p.48, p.43, p.72: CINV of INVERT's data is INVERT's result;
    # CDET is the exact determinant; CSOLN with b = (1, 0, 0) is the
    # inverse's first column.
    result = run14(
        *tp(
            "DATA R,J,P,Q",
            "A = R+/J",
            "V = P+/Q",
            "B = INV(A)",
            "C = CINV(A)",
            "G = DET(A)",
            "W = SOLN(A,V)",
            "X = CSOLN(A,V)",
        ),
        define=(
            "COMPLEX MATRICES A,B,C",
            "COMPLEX VECTORS V,W,X",
            "MATRICES R,J",
            "VECTORS P,Q",
            "COMPLEX G",
        ),
        data=_matrix_data(_THREE) + _vector_data([1, 0, 0]),
    )
    want = invert_reference(_THREE)
    assert want is not None
    inverse = CM(want, vector=False)
    same(cm(result, "B"), inverse)
    same(cm(result, "C"), inverse)
    det = _exact_det(_THREE)
    assert det == 6.75 + 7.25j  # by hand: Laplace along the first row
    close(pair(result, "G"), det)
    first = CM([[r[0] for r in want]], vector=True)
    same(cm(result, "W"), first)
    same(cm(result, "X"), first)
    assert "singular-stops" in result.reconstructions


def test_cinv_forms_and_errors() -> None:
    # LIB67 p.48: more columns than rows gives the left square's inverse
    # and the systems' solutions; more rows than columns, and a singular
    # matrix, are the error line, with no operation and no result.
    # p.43: CDET of a matrix not square is 0 and the line.  p.72: CSOLN
    # of improper dimensions or a singular A is the line and no operation.
    wide = [[1 + 1j, 1 + 0j, 2 + 0j], [0j, 2 + 0j, 1j]]
    tall = [[1 + 0j, 0j], [0j, 1 + 0j], [1 + 0j, 1 + 0j]]
    singular = [[1 + 1j, 2 + 2j], [2 + 0j, 4 + 0j]]
    result = run14(
        *tp(
            "DATA R,J,P,Q,S,T",
            "A = R+/J",
            "B = INV(A)",
            "C = P+/Q",
            "D = INV(C)",
            "G = DET(C)",
            "E = S+/T",
            "F = INV(E)",
            "H = DET(E)",
            "EXECUTE VSPACE(V,2)",
            "V_(1) = 1.0",
            "W = SOLN(E,V)",
            "X = SOLN(C,V)",
        ),
        define=(
            "COMPLEX MATRICES A,B,C,D,E,F",
            "MATRICES R,J,P,Q,S,T",
            "COMPLEX G,H",
            "COMPLEX VECTORS V,W,X",
        ),
        data=_matrix_data(wide) + _matrix_data(tall) + _matrix_data(singular),
    )
    left = [[1 + 1j, 1 + 0j], [0j, 2 + 0j]]
    inv = [[0.5 - 0.5j, -0.25 + 0.25j], [0j, 0.5 + 0j]]
    solution = [
        sum(inv[i][k] * wide[k][2] for k in range(2)) for i in range(2)
    ]
    assert [
        [sum(left[i][k] * inv[k][j] for k in range(2)) for j in range(2)]
        for i in range(2)
    ] == [[1, 0], [0, 1]]
    same(
        cm(result, "B"),
        CM([[*inv[i], solution[i]] for i in range(2)], vector=False),
    )
    close(pair(result, "G"), 0j)
    close(pair(result, "H"), 0j)
    s = result.spirel
    for name in ("D", "F", "W", "X"):
        at = s.define_pair(name)
        assert s.machine.mem[at] == s.machine.mem[at + 1] == 0, name
    assert [x for x in result.printer if x.startswith("ERROR")] == [
        "ERROR IN CINV DIMENSIONS",
        "ERROR IN CDET DIMENSIONS",
        "ERROR IN CINV SINGULAR",
        "ERROR IN CSOLN SINGULAR",
        "ERROR IN CSOLN DIMENSIONS",
    ]


def test_ctran() -> None:
    # LIB67 p.77: "B_i,j = A_j,i", not conjugated.
    m = [[1 + 2j, 3 - 1j, 0.5j], [2 + 0j, -1 - 1j, 4 + 0.25j]]
    result = run14(
        *tp("DATA R,J", "A = R+/J", "B = TRAN(A)", "C = CTRAN(A+A)"),
        define=("COMPLEX MATRICES A,B,C", "MATRICES R,J"),
        data=_matrix_data(m),
    )
    t = [[m[j][i] for j in range(2)] for i in range(3)]
    same(cm(result, "B"), CM(t, vector=False))
    same(cm(result, "C"), CM([[2 * z for z in r] for r in t], vector=False))


def test_missing_complex_operands() -> None:
    # LIB67 p.6: "A complex matrix routine prints an error message if a
    # non-scalar operand does not exist and then performs no operation."
    result = run14(
        *tp("B = INV(A)", "C = TRAN(A)", "W = RE(A)", "V = CONJ(A)"),
        define=("COMPLEX MATRICES A,B,C,V", "MATRIX W"),
    )
    assert result.printer == [
        "ERROR IN CINV OPERAND",
        "ERROR IN CTRAN OPERAND",
        "ERROR IN MRE OPERAND",
        "ERROR IN MCONJ OPERAND",
    ]


@pytest.mark.parametrize(
    ("statement", "define", "form"),
    [
        # Each generic name, by its argument's shape (planner's call 110).
        *(
            (f"H = {g}(G)", ("COMPLEX G,H",), GENERIC_COMPLEX[g[:5]])
            for g in _ELEMENTARY
        ),
        ("X1 = RE(G)", ("COMPLEX G", "SCALAR X1"), None),  # inline
        ("X1 = IM(G)", ("COMPLEX G", "SCALAR X1"), None),
        ("X1 = MOD(G)", ("COMPLEX G", "SCALAR X1"), "MOD"),
        ("H = CONJ(G)", ("COMPLEX G,H",), "CONJ"),
        ("H = POLAR(G)", ("COMPLEX G,H",), "POLAR"),
        ("H = CARTN(G)", ("COMPLEX G,H",), "CARTN"),
        ("H = ITIMES(G)", ("COMPLEX G,H",), "ITIME"),
        *(
            (f"W = {g}(A)", (f"COMPLEX {shape} A", f"{shape} W"), m)
            for shape in ("VECTOR", "MATRIX")
            for g, m in (("RE", "MRE"), ("IM", "MIM"))
        ),
        *(
            (f"B = {g}(A)", (f"COMPLEX {shape} A,B",), m)
            for shape in ("VECTOR", "MATRIX")
            for g, m in (
                ("CONJ", "MCONJ"),
                ("POLAR", "MPOLA"),
                ("CARTN", "MCART"),
                ("ITIMES", "MITIM"),
            )
        ),
        ("B = INV(A)", ("COMPLEX MATRICES A,B",), "CINV"),
        ("B = TRAN(A)", ("COMPLEX MATRICES A,B",), "CTRAN"),
        ("H = DET(A)", ("COMPLEX MATRIX A", "COMPLEX H"), "CDET"),
        (
            "V = SOLN(A,V)",
            ("COMPLEX MATRIX A", "COMPLEX VECTOR V"),
            "CSOLN",
        ),
        ("K = LENGTH(V)", ("COMPLEX VECTOR V", "INTEGER K"), "CLENG"),
        ("K = ROW(A)", ("COMPLEX MATRIX A", "INTEGER K"), "CROW"),
        ("K = COL(A)", ("COMPLEX MATRIX A", "INTEGER K"), "CCOL"),
    ],
)
def test_generic_names_reach_their_stand_ins(
    statement: str, define: tuple[str, ...], form: str | None
) -> None:
    # Each call is the one TSR of its line, to the complex form, which is
    # a stand-in; RE and IM of a scalar call nothing (LIB67 p.136, p.94).
    cs = compile_source(program_set(*tp(statement), define=define), G67)
    (program,) = cs.programs
    targets = [t for t in call_targets(program) if not t.startswith("*")]
    assert targets == ([] if form is None else [form])
    if form is not None:
        assert form in STAND_INS_67


@pytest.mark.parametrize(
    ("statement", "define", "message"),
    [
        # A shape the complex form does not take, or a real argument where
        # it takes a complex one.
        ("H = SQR(V)", ("COMPLEX VECTOR V", "COMPLEX H"), "argument 1 of SQR"),
        ("H = DET(V)", ("COMPLEX VECTOR V", "COMPLEX H"), "argument 1 of DET"),
        (
            "V = SOLN(A,W)",
            ("COMPLEX MATRIX A", "COMPLEX VECTOR V", "VECTOR W"),
            "argument 2 of SOLN must be complex, as CSOLN's is (LIB67 p.72)",
        ),
        (
            "H = CSQR(2.0)",
            ("COMPLEX H",),
            "argument 1 of CSQR must be complex, as CSQR's is (LIB67 p.73)",
        ),
        (
            "W = MRE(G)",
            ("COMPLEX G", "VECTOR W"),
            "MRE takes a complex vector or matrix (LIB67 p.122)",
        ),
        ("H = CEXP(G,G)", ("COMPLEX G,H",), "CEXP takes 1 argument (LIB67"),
        (
            "B = CINV(V)",
            ("COMPLEX VECTOR V", "COMPLEX MATRIX B"),
            "argument 1 of CINV must be a matrix (LIB67 p.48)",
        ),
        (
            "H = CMPY(G,G)",
            ("COMPLEX G,H",),
            "CMPY is a library routine for special execution",
        ),
    ],
)
def test_complex_function_arguments_checked(
    statement: str, define: tuple[str, ...], message: str
) -> None:
    assert message in error(statement, define=define)


def test_complex_functions_do_not_leak() -> None:
    # Review Focus 3: every Task 18 routine, with computed arguments and
    # inside formulas, 300 passes as one.
    a = CM([[1 + 0.5j, 2 - 1j], [3 + 2j, 4 + 0.25j]], vector=False)
    v = CM([[1 + 0.5j, -2 + 3j]], vector=True)
    results = []
    for passes in (1, 300):
        result = run14(
            *tp(
                "INTEGER L",
                "DATA R,J,P,Q",
                "A = R+/J",
                "V = P+/Q",
                "G = 0.5+/0.25",
                f"FOR L = 1,1,{passes}",
                "H = SQR(G*G) + EXP(LOG(G+G))*CONJ(G) - ITIMES(POLAR(G))",
                "K = ATANH(TANH(G)) + ASIN(SIN(G))/ACOSH(COSH(G+1.0))",
                "B = INV(A+A) + TRAN(CONJ(A*A)) - ITIMES(CARTN(POLAR(A)))",
                "F = DET(A*A) + DET(INV(A))",
                "W = SOLN(A+A, CONJ(V+V)) + CONJ(V)*2.0",
                "M = RE(A*A) + IM(A+A)",
                "X1 = MOD(LOG(G)) + RE(TAN(G)) + IM(COT(G))",
                "REPEAT",
            ),
            define=(
                "COMPLEX G,H,K,F",
                "COMPLEX MATRICES A,B",
                "COMPLEX VECTORS V,W",
                "MATRICES R,J,M",
                "VECTORS P,Q",
                "SCALAR X1",
            ),
            data=_MATS + vdata([1.0, -2.0]) + vdata([0.5, 3.0]),
        )
        g = 0.5 + 0.25j
        close(
            pair(result, "H"),
            cmath.sqrt(g * g)
            + cmath.exp(cmath.log(g + g)) * g.conjugate()
            - 1j * complex(abs(g), cmath.phase(g)),
        )
        close(
            pair(result, "K"),
            cmath.atanh(cmath.tanh(g))
            + cmath.asin(cmath.sin(g)) / cmath.acosh(cmath.cosh(g + 1)),
        )
        aa = a * a
        same(
            cm(result, "B"),
            CM(_inverse2((a + a).rows), vector=False)
            + CM(
                [
                    [aa.rows[j][i].conjugate() for j in range(2)]
                    for i in range(2)
                ],
                vector=False,
            )
            - a._map(lambda z: 1j * z),
        )
        close(pair(result, "F"), _det2(aa.rows) + _det2(_inverse2(a.rows)))
        inv = _inverse2(a.rows)
        cv = [z.conjugate() for z in v.rows[0]]
        w = [sum(inv[i][k] * cv[k] for k in range(2)) for i in range(2)]
        same(
            cm(result, "W"),
            CM([[x + 2 * y for x, y in zip(w, cv, strict=True)]], vector=True),
        )
        want_m = [
            [aa.rows[i][j].real + 2 * a.rows[i][j].imag for j in range(2)]
            for i in range(2)
        ]
        for got, want in zip(_reals(result, "M"), want_m, strict=True):
            assert got == pytest.approx(want)
        close(
            real(result, "X1"),
            abs(cmath.log(g)) + cmath.tan(g).real + (1 / cmath.tan(g)).imag,
        )
        results.append(result)
        assert not [x for x in result.printer if x.startswith("ERROR")]
    once, many = results
    assert active_words(many.spirel) == active_words(once.spirel)
    for result in results:
        assert result.spirel.machine.b[6] == result.spirel.b6_start


def test_complex_functions_in_programs() -> None:
    # An RSEQ's private complex scalar, recursion, and complex parameters
    # of a SEQ, as arguments of the complex functions (1967 p.83-91);
    # conditional equations (1967 p.30).
    a = CM([[1 + 0.5j, 2 - 1j], [3 + 2j, 4 + 0.25j]], vector=False)
    result = run14(
        "RS(N).=RSEQ",
        "    COMPLEX S",
        "    S = SQR(N+/1.0)",
        "    RESULT = CONJ(S)*RS(N-1) if 1 < N, LOG(S)",
        "END",
        "PM(X,M).=SEQ",
        "    RESULT = ITIMES(INV(M))*SQR(X) + TRAN(CONJ(M))",
        "END",
        "PD(X,M).=SEQ",
        "    RESULT = DET(M)*EXP(X) - MOD(X)",
        "END",
        *tp(
            "DATA R,J",
            "A = R+/J",
            "G = RS(3)",
            "B = PM(1.0+/0.5, A)",
            "H = PD(G, A*A)",
            "X1 = 0.5",
            "F = SQR(G) if X1 < 1.0, EXP(G)",
            "K = SQR(G) if 1.0 < X1, EXP(G)",
            "C = INV(A) if X1 < 1.0, TRAN(A)",
            "D = INV(A) if 1.0 < X1, TRAN(A)",
        ),
        define=(
            "COMPLEX G,H,F,K",
            "COMPLEX MATRICES A,B,C,D",
            "MATRICES R,J",
            "SCALAR X1",
            "COMPLEX FUNCTION RS,PD",
            "COMPLEX MATRIX FUNCTION PM",
            "INTEGER N",
            "COMPLEX X",
            "COMPLEX MATRIX M",
        ),
        data=_MATS,
    )

    def rs(n: int) -> complex:
        s = cmath.sqrt(complex(n, 1))
        return s.conjugate() * rs(n - 1) if n > 1 else cmath.log(s)

    g = rs(3)
    close(pair(result, "G"), g)
    inv = CM(_inverse2(a.rows), vector=False)
    transposed = CM(
        [[a.rows[j][i].conjugate() for j in range(2)] for i in range(2)],
        vector=False,
    )
    same(
        cm(result, "B"),
        inv._map(lambda z: 1j * z * cmath.sqrt(1 + 0.5j)) + transposed,
    )
    close(pair(result, "H"), _det2((a * a).rows) * cmath.exp(g) - abs(g))
    close(pair(result, "F"), cmath.sqrt(g))
    close(pair(result, "K"), cmath.exp(g))
    same(cm(result, "C"), inv)
    same(
        cm(result, "D"),
        CM([[a.rows[j][i] for j in range(2)] for i in range(2)], vector=False),
    )
    assert result.spirel.machine.b[6] == result.spirel.b6_start

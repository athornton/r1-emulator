"""Tests for 1967 GENIE complex numbers (milestone 3, Tasks 11-19)."""

from __future__ import annotations

import cmath
import math
from typing import Any

import pytest

from r1_emulator.asm import assemble
from r1_emulator.cpu import Halt, Machine
from r1_emulator.genie import Dialect, GenieError, parse
from r1_emulator.genie import run as run_module
from r1_emulator.genie.analyse import (
    ProgramInfo,
    Shape,
    Storage,
    Type,
    analyse_set,
)
from r1_emulator.genie.compiler import CompiledSet, compile_source
from r1_emulator.genie.complexes import read_pair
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
from r1_emulator.genie.runtime import create, return_via_pf, rows
from r1_emulator.genie.runtime67 import install67
from r1_emulator.spirel import Spirel1968
from r1_emulator.word import float_value, float_word, int_to_word

from .support.genie import active_words, call_targets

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
LATER_CALLS = "complex parameters, results and calls"  # Task 15
LATER_IO = "complex input and output"  # Task 16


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


@pytest.mark.xfail(strict=True, reason="CMSPA is Task 14")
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


def _with_complex_matrix(
    monkeypatch: pytest.MonkeyPatch, rows_: int, cols: int
) -> None:
    """Install a test routine MKCX that makes the complex external matrix
    A, ROWS_ x COLS of zeros in both halves, through STEX, until Task 14
    brings CMSPA.
    """

    def installed(s: Spirel1968) -> None:
        install67(s)
        a = s.define_pair("A")

        def mkcx(m: Machine) -> None:
            create(
                s,
                m,
                a,
                (rows_, cols),
                lambda m: create(s, m, a + 1, (rows_, cols), return_via_pf),
            )

        s.native(s.define("MKCX"), mkcx)

    monkeypatch.setattr(run_module, "install67", installed)


def test_complex_elements_run(monkeypatch: pytest.MonkeyPatch) -> None:
    # Planner's call 98: an element operand is copied to a ←Qn pair; an
    # element is stored through the name's reference word and ditto's.
    _with_complex_matrix(monkeypatch, 2, 3)
    _, result = run13(
        *tp(
            "X1 = MKCX(0.0)",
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
            "FUNCTION MKCX",
            "SCALAR X1,Y1",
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
        # Task 14: complex vectors and matrices.
        (tp("W = V+/V"), ("VECTOR V", "COMPLEX VECTOR W"), 5, LATER_NONSCALAR),
        (tp("B = A"), ("COMPLEX MATRICES A,B",), 4, LATER_NONSCALAR),
        (tp("ERASE A"), ("COMPLEX MATRIX A",), 4, LATER_NONSCALAR),
        (
            tp("G = (V+/V)*(V+/V)"),
            ("VECTOR V", "COMPLEX G"),
            5,
            LATER_NONSCALAR,
        ),
        (
            tp("EXECUTE MSPACE(A,2,2)"),
            ("COMPLEX MATRIX A",),
            4,
            "the complex routine CMSPA",
        ),
        (
            tp("K = LENGTH(V)"),
            ("COMPLEX VECTOR V",),
            4,
            "the complex routine CLENG",
        ),
        (
            tp("W = RE(V)"),
            ("COMPLEX VECTOR V", "VECTOR W"),
            5,
            "the complex routine MRE",
        ),
        # Task 15: complex parameters, results and calls.
        (
            ("F(D).=SEQ", "    X = 1.0", "END"),
            ("COMPLEX D",),
            3,
            LATER_CALLS,
        ),
        (
            ("F(D).=SEQ", "    RESULT = 1.0+/2.0", "END"),
            ("COMPLEX FUNCTION F",),
            4,
            LATER_CALLS,
        ),
        (tp("Y = P(X+/X)"), ("FUNCTION P",), 4, LATER_CALLS),
        (tp("EXECUTE P(G)"), ("FUNCTION P", "COMPLEX G"), 5, LATER_CALLS),
        (
            tp("G = Q(1.0)"),
            ("COMPLEX FUNCTION Q", "COMPLEX G"),
            5,
            LATER_CALLS,
        ),
        # Task 16: complex input and output.
        (tp("PRINT G"), ("COMPLEX G",), 4, LATER_IO),
        (tp("DATA G"), ("COMPLEX G",), 4, LATER_IO),
        (
            (
                "TP(Z).=SEQ",
                "OUT FORMAT dd.dd",
                "    EXECUTE SCRIBE(1.0+/2.0, OUT)",
                "END",
            ),
            (),
            4,
            LATER_IO,
        ),
        # Tasks 18-19: the rest of the complex vocabulary.
        (tp("Y = SQR(X+/X)"), (), 3, "the complex routine CSQR"),
        (tp("G = CONJ(G)"), ("COMPLEX G",), 4, "the complex routine CONJ"),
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

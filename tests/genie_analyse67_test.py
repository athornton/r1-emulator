"""Tests for analysing 1967 GENIE: types, shapes, LET, INFER, comments."""

from __future__ import annotations

from pathlib import Path

import pytest

from r1_emulator.genie import Dialect, GenieError, parse
from r1_emulator.genie.analyse import (
    ProgramInfo,
    Shape,
    Storage,
    Type,
    analyse_set,
)
from r1_emulator.spirel import ACCUMULATOR_1968
from r1_emulator.word import float_word, int_to_word

PROGRAMS = Path(__file__).parents[1] / "programs" / "genie"
G64 = Dialect.GENIE_1964
G67 = Dialect.GENIE_1967


def wrap(
    *body: str,
    define: tuple[str, ...] = (),
    name: str = "F",
    params: str = "D",
    kind: str = "SEQ",
) -> str:
    """Return a definition set with one program NAME(PARAMS) holding BODY.

    A body line starting with ``>`` is placed at the margin, without it.
    """
    lines = [
        "    DEFINE",
        *(f"    {d}" for d in define),
        f"{name}({params}).={kind}",
    ]
    lines += [b[1:] if b.startswith(">") else f"    {b}" for b in body]
    lines += ["END", "    DEFINE", "LEAVE"]
    return "\n".join(lines) + "\n"


def infos(text: str, dialect: Dialect = G67) -> list[ProgramInfo]:
    (dset,) = parse(text, dialect)
    return analyse_set(dset, dialect)


def info(text: str, name: str = "F", dialect: Dialect = G67) -> ProgramInfo:
    (found,) = [i for i in infos(text, dialect) if i.name == name]
    return found


def program_file(name: str) -> str:
    return (PROGRAMS / name).read_text()


def test_program_info_1967() -> None:
    p = info(wrap("A = 1.0", kind="RSEQ"))
    assert p.kind == "RSEQ"
    assert p.dialect is G67
    assert info(wrap("A = 1.0"), dialect=G64).dialect is G64


def test_pfit_symbols() -> None:
    p = info(program_file("1967-pfit.genie"), "PFIT")
    xdata = p.symbols["XDATA"]
    assert (xdata.storage, xdata.param_index, xdata.shape) == (
        Storage.PARAMETER,
        1,
        Shape.MATRIX,
    )
    sqsum = p.symbols["SQSUM"]
    assert (sqsum.storage, sqsum.param_index) == (Storage.PARAMETER, 7)
    assert (sqsum.type, sqsum.shape) == (Type.FLOAT, Shape.SCALAR)
    for key in (".N", ".M", ".H", ".J", ".I"):
        sym = p.symbols[key]
        assert (sym.storage, sym.type) == (Storage.INTERNAL, Type.INTEGER)
    assert p.declared_order == [".N", ".M", ".H", ".J", ".I"]
    assert p.comments == []


def test_adams_inference() -> None:
    # 1967 p.66: DECIDE and BETA are inferred Boolean; R, J and V integer.
    p = info(program_file("1967-example3.genie"), "ADAMS")
    for key in ("DECID", "BETA"):
        assert p.symbols[key].type is Type.BOOLEAN
    for key in ("R", "J", "V"):
        assert p.symbols[key].type is Type.INTEGER
        assert p.symbols[key].storage is Storage.INTERNAL
    for key in ("M", "H", "XE", "X"):
        assert p.symbols[key].storage is Storage.EXTERNAL
    for key in ("B", "C", "W"):
        sym = p.symbols[key]
        assert (sym.storage, sym.shape) == (Storage.EXTERNAL, Shape.VECTOR)
    assert p.symbols["Z"].storage is Storage.REGISTER


def test_example3_analyses() -> None:
    names = [i.name for i in infos(program_file("1967-example3.genie"))]
    assert names == ["EXAMP", "F", "ADAMS"]
    driver = infos(program_file("1967-example3.genie"))[0]
    assert driver.params[0].register == "Z"


def test_adams_line_105_comment() -> None:
    # ADAMS line 105 (1967 p.69) is line 68 of the transcription
    # (planner's call 23).
    p = info(program_file("1967-example3.genie"), "ADAMS")
    assert p.comments == [
        (
            "line 68: comparing unlike shapes: J is a scalar, C is a vector; "
            "the relation is FALSE"
        )
    ]


def test_unlike_shapes_not_equal_is_true() -> None:
    p = info(wrap("J = 1", "T = J /= V", define=("VECTOR V",)))
    assert p.comments == [
        (
            "line 5: comparing unlike shapes: J is a scalar, V is a vector; "
            "the relation is TRUE"
        )
    ]
    assert p.symbols["T"].type is Type.BOOLEAN


def test_let_1967() -> None:
    p = info(
        wrap(
            "LET K=3, t=TRUE, PI=3.14159, #TIME=+200",
            "A = K + PI",
            "B = t",
            define=("SCALAR TIME",),
        )
    )
    k, t, pi = p.symbols["K"], p.symbols[".T"], p.symbols["PI"]
    assert (k.storage, k.type, k.constant) == (
        Storage.CONSTANT,
        Type.INTEGER,
        int_to_word(3),
    )
    assert (t.type, t.storage) == (Type.BOOLEAN, Storage.CONSTANT)
    assert (pi.type, pi.constant) == (Type.FLOAT, float_word(3.14159))
    assert p.symbols["TIME"].fixed == 0o200
    # 1964 still needs the declaration (1964 p.15).
    with pytest.raises(GenieError, match=r"1964 p\.15"):
        infos(wrap("LET K=3"), G64)


def test_let_register_1967() -> None:
    p = info(wrap("LET COUNT=B5", "COUNT = 2"))
    assert p.symbols["COUNT"].register == "B5"
    with pytest.raises(GenieError, match=r"1967 p\.19"):
        infos(wrap("LET X=SIN"))


def test_infer() -> None:
    p = info(wrap("INFER INTEGER", "A = K"))
    assert p.symbols["K"].type is Type.INTEGER
    assert p.symbols["A"].type is Type.INTEGER
    # The INFER holds in the next program of the set (1967 p.14).
    text = (
        "    DEFINE\nF(D).=SEQ\n    INFER BOOLEAN\nEND\n"
        "G(D).=SEQ\n    A = K\nEND\n    DEFINE\nLEAVE\n"
    )
    assert info(text, "G").symbols["K"].type is Type.BOOLEAN
    # In the DEFINE section: an undeclared parameter first seen on the
    # right takes the inferred shape; first seen on the left of a
    # non-scalar store, the right side's.
    p = info(
        wrap(
            "N = LENGTH(V)",
            "U = W",
            define=("INFER VECTOR", "VECTOR W"),
            params="V, U",
        )
    )
    assert (p.symbols["V"].shape, p.symbols["V"].storage) == (
        Shape.VECTOR,
        Storage.PARAMETER,
    )
    assert p.symbols["U"].shape is Shape.VECTOR
    # U, declared after INFER VECTOR and first seen in an I/O list, takes
    # the inferred shape; without the INFER it is a scalar.
    p = info(wrap("PRINT U", define=("INFER VECTOR",), params="V, U"))
    assert p.symbols["U"].shape is Shape.VECTOR
    p = info(wrap("PRINT U", params="V, U"))
    assert p.symbols["U"].shape is Shape.SCALAR
    # Internals are scalars: only the inferred type applies to them.
    p = info(wrap("A = K", define=("INFER INTEGER MATRIX",)))
    assert (p.symbols["K"].type, p.symbols["K"].shape) == (
        Type.INTEGER,
        Shape.SCALAR,
    )


def test_integer_powers_analyse() -> None:
    p = info(
        wrap(
            "K = 2^(-1)",
            "A = 2.0^K",
            "T = SL^5",
            "Q = P^3",
            define=("BOOLEAN P",),
            params="P",
        )
    )
    assert p.symbols["K"].type is Type.INTEGER
    assert p.symbols["A"].type is Type.FLOAT
    assert p.symbols["T"].type is Type.BOOLEAN
    assert p.symbols["Q"].type is Type.BOOLEAN
    with pytest.raises(GenieError, match=r"1967 p\.97"):
        infos(wrap("A = P + 1.0", define=("BOOLEAN P",), params="P"))
    with pytest.raises(GenieError, match=r"1967 p\.25"):
        infos(wrap("T = SL^16"))
    with pytest.raises(GenieError, match=r"1967 p\.25"):
        infos(wrap("Q = P^1.5", define=("BOOLEAN P",), params="P"))


def test_matrix_power_and_shapes() -> None:
    p = info(
        wrap(
            "M = A^(-1)",
            "V = W/2.0",
            "U = W*A",
            "V = A*W",
            "S = W*W",
            define=("MATRIX A, M", "VECTOR V, W, U"),
            params="A, M, V, W, U",
        )
    )
    assert p.symbols["S"].shape is Shape.SCALAR
    with pytest.raises(GenieError, match=r"1967 p\.25"):
        infos(wrap("A = W^2", define=("VECTOR W",), params="W"))
    with pytest.raises(GenieError, match=r"1967 p\.23-24"):
        infos(wrap("V = 2.0/W", define=("VECTOR V, W",), params="V, W"))


def test_il_is_1964_genie() -> None:
    with pytest.raises(GenieError) as err:
        infos(wrap("T = IL^3"))
    assert err.value.message == "IL^k is 1964 GENIE"
    # Declared, IL is a private Boolean name.
    p = info(wrap("BOOLEAN IL", "T = IL^3"))
    assert p.symbols["T"].type is Type.BOOLEAN
    # Only assigned, IL is still undeclared: 1964 read IL^3 as a bit of
    # the IL register, so this is refused too (planner's call 56).
    with pytest.raises(GenieError) as err:
        infos(wrap("IL = 5", "K = IL^3"))
    assert err.value.message == "IL^k is 1964 GENIE"
    # Declared INTEGER, IL^3 is an integer power.
    p = info(wrap("INTEGER IL", "IL = 5", "K = IL^3"))
    assert p.symbols["K"].type is Type.INTEGER
    # Declared outside the program, or a parameter, IL is declared too.
    infos(wrap("K = IL^3", define=("INTEGER IL",), params="IL"))
    infos(wrap("K = IL^3", params="IL, D"))


def test_relation_errors() -> None:
    with pytest.raises(GenieError, match=r"1967 p\.26"):
        infos(wrap("T = A < B < C"))
    with pytest.raises(
        GenieError, match=r"J is a scalar, C is a vector.*1967 p\.26"
    ):
        infos(wrap("J = 1", "T = J < C", define=("VECTOR C",)))
    p = info(wrap("T = 1 < 2.0", "U = T"))
    assert p.symbols["T"].type is Type.BOOLEAN


def test_unary_minus_power_comment_in_1967() -> None:
    comment = "line 3: -A^B is -(A^B) in 1967 GENIE; 1964 GENIE read (-A)^B"
    assert info(wrap("A = -B^2")).comments == [comment]
    assert info(wrap("A = -(B^2)")).comments == []
    assert info(wrap("A = (-B)^2")).comments == []
    assert info(wrap("A = -B^2"), dialect=G64).comments == []


def test_not_yet_library() -> None:
    # MEAN compiles from milestone 3's Task 8 (planner's call 79's tests).
    p = info(wrap("A = MEAN(V)", define=("VECTOR V",)))
    assert p.symbols["A"].type is Type.FLOAT
    # CSQR, named by the program, compiles from milestone 3's Task 18.
    p = info(wrap("H = CSQR(G)", define=("COMPLEX G,H",)))
    assert p.symbols["H"].type is Type.COMPLEX
    with pytest.raises(GenieError) as err:
        infos(wrap("EXECUTE FFT(V,1.0,T)", define=("VECTOR V",)))
    assert err.value.message == "not implemented yet: FFT (milestone 3)"


def test_library_1967() -> None:
    p = info(
        wrap(
            "A = DET(M) + GAMMA(2.0)",
            "V = SOLN(M, V)",
            "T = ODD(3)",
            define=("MATRIX M", "VECTOR V"),
        )
    )
    assert p.symbols["T"].type is Type.BOOLEAN
    with pytest.raises(GenieError, match=r"argument 2 of SOLN"):
        infos(wrap("V = SOLN(M, M)", define=("MATRIX M", "VECTOR V")))


def test_scribe() -> None:
    text = wrap(
        "EXECUTE SCRIBE(A, A+1.0, OUT)",
        "CC = #END",
        ">OUT FORMAT dd.dd  dd.dd",
    )
    assert infos(text)
    with pytest.raises(GenieError, match=r"FORMAT .*1967 p\.41"):
        infos(wrap("EXECUTE SCRIBE(A, B)"))


def test_array_shapes() -> None:
    p = info(
        wrap(
            "V = Q_2",
            "Q_3 = V",
            "A = (Q_2)_3",
            define=("ARRAY Q", "VECTOR V"),
        )
    )
    assert (p.symbols["A"].type, p.symbols["A"].shape) == (
        Type.FLOAT,
        Shape.SCALAR,
    )
    with pytest.raises(GenieError, match=r"1967 p\.38"):
        infos(wrap("PRINT Q", define=("ARRAY Q",)))
    with pytest.raises(GenieError, match=r"1967 p\.26"):
        infos(wrap("A = (V_2)_3", define=("VECTOR V",)))


def test_result_1967() -> None:
    p = info(wrap("RESULT = V", define=("VECTOR V", "VECTOR FUNCTION F")))
    assert p.symbols["RESUL"].fixed == ACCUMULATOR_1968
    p = info(wrap("RESULT = 2.0"))
    assert p.symbols["RESUL"].register == "T7"


def test_function_arguments() -> None:
    # A FUNCTION passed by name (planner's call 46).
    p = info(
        wrap(
            "A = G(2.0)",
            define=("FUNCTIONS G, P",),
            params="G",
        )
    )
    g = p.symbols["G"]
    assert (g.storage, g.function) == (Storage.PARAMETER, True)
    text = (
        "    DEFINE\n    FUNCTIONS G, P, H\nH(X)=X+1.0\n"
        "P(G).=SEQ\n    RESULT = G(2.0)\nEND\n"
        "Q(D).=SEQ\n    A = P(H)\n    B = P((H))\n    C = P(SIN)\nEND\n"
        "    DEFINE\nLEAVE\n"
    )
    assert [i.name for i in infos(text)] == ["H", "P", "Q"]


def test_recursion_needs_rseq() -> None:
    body = ("RESULT = K F(K-1)",)
    with pytest.raises(GenieError, match=r"1967 p\.16"):
        infos(wrap(*body, define=("FUNCTION F",), params="K"))
    infos(wrap(*body, define=("FUNCTION F",), params="K", kind="RSEQ"))


def test_externals_before_any_program() -> None:
    text = (
        "    DEFINE\nF(D).=SEQ\nEND\n    VECTOR V\n"
        "G(D).=SEQ\nEND\n    DEFINE\nLEAVE\n"
    )
    with pytest.raises(GenieError, match=r"1967 p\.14"):
        infos(text)


def test_registers_1967() -> None:
    # B6, I, PF, R, S, U and X are private names (1967 p.8).
    p = info(wrap("PF = 2.0", "I = 1", "B6 = PF"))
    assert p.symbols["PF"].storage is Storage.INTERNAL
    assert p.symbols["I"].type is Type.INTEGER
    with pytest.raises(GenieError, match="zero register"):
        infos(wrap("Z = 1.0"))


def test_boolean_minus_and_erase() -> None:
    # Unary - complements a Boolean (1967 p.27 rule 16).
    p = info(wrap("BOOLEAN U", "T = -U"))
    assert p.symbols["T"].type is Type.BOOLEAN
    infos(wrap("ERASE V, M", define=("VECTOR V", "MATRIX M")))
    with pytest.raises(GenieError, match=r"1967 p\.35"):
        infos(wrap("A = 1.0", "ERASE A"))


@pytest.mark.parametrize(
    ("verb", "cite"),
    [
        ("PRINT", "1967 p.39"),
        ("DATA", "1967 p.38"),
        ("DPUNCH", "1967 p.41"),
        ("INPUT", "LIB67 p.95"),
        ("OUTPUT", "LIB67 p.95"),
    ],
)
def test_function_in_io_list(verb: str, cite: str) -> None:
    # Rewritten in Task 7 (planner's call 78): p.38 allows a function in
    # a list, PUNCH and READ take its program block, and the others take
    # scalars, vectors and matrices only.
    with pytest.raises(GenieError) as err:
        infos(wrap(f"{verb} H", define=("FUNCTION H",)))
    assert err.value.message == (
        f"{verb} H: H is a function; {verb} takes scalars, vectors and "
        f"matrices ({cite})"
    )
    for allowed in ("PUNCH", "READ"):
        infos(wrap(f"{allowed} H", define=("FUNCTION H",)))
    with pytest.raises(GenieError) as err:
        infos(wrap("PUNCH H", define=("FUNCTION H",)), G64)
    assert err.value.message == (
        "PUNCH of a function is not 1964 GENIE (1964 p.31)"
    )

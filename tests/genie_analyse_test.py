"""Tests for analysing 1964 GENIE: symbols, storage, LET, reordering."""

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
    rearrange,
    rearrange_in,
    reorder,
    temporaries,
)
from r1_emulator.genie.nodes import (
    Assign,
    BinOp,
    Call,
    Equation,
    Execute,
    Expr,
    Name,
    Neg,
    Num,
    Power,
)
from r1_emulator.word import float_word, int_to_word

PROGRAMS = Path(__file__).parents[1] / "programs" / "genie"
G64 = Dialect.GENIE_1964


def wrap(*body: str, define: tuple[str, ...] = (), name: str = "F") -> str:
    """Return a definition set with one program NAME(D) holding BODY."""
    lines = ["    DEFINE", *(f"    {d}" for d in define), f"{name}(D).=SEQ"]
    lines += [b[1:] if b.startswith(">") else f"    {b}" for b in body]
    lines += ["END", "    DEFINE", "LEAVE"]
    return "\n".join(lines) + "\n"


def infos(text: str) -> list[ProgramInfo]:
    (dset,) = parse(text, G64)
    return analyse_set(dset, G64)


def info(text: str, name: str) -> ProgramInfo:
    (found,) = [i for i in infos(text) if i.name == name]
    return found


def program_file(name: str) -> str:
    return (PROGRAMS / name).read_text()


def equations(text: str) -> tuple[Equation, ...]:
    """Parse TEXT as one compound command in a program."""
    (dset,) = parse(wrap(text), G64)
    (cmd,) = dset.programs[0].body
    assert isinstance(cmd, Assign)
    return cmd.equations


def rhs(text: str, *, define: tuple[str, ...] = ()) -> Expr:
    (dset,) = parse(wrap(f"RESULT = {text}", define=define), G64)
    (cmd,) = dset.programs[0].body
    assert isinstance(cmd, Assign)
    return cmd.equations[0].value


def terms(e: Expr) -> list[Expr]:
    """Flatten a +/- string, each term carrying its sign as Neg."""
    if isinstance(e, BinOp) and e.op in "+-":
        right = e.right if e.op == "+" else Neg(e.right)
        return [*terms(e.left), right]
    return [e]


def targets(eqs: list[Equation]) -> list[str]:
    out = []
    for eq in eqs:
        assert isinstance(eq.target, Name)
        out.append(eq.target.name)
    return out


def test_reorder_example() -> None:
    eqs = equations("y=a+b, a=5c/d, b=6, c=b+4")
    assert targets(reorder(eqs)) == ["b", "c", "a", "y"]


def test_reorder_independent() -> None:
    eqs = equations("M=P+Q, a=3, i=j+1")
    assert targets(reorder(eqs)) == ["M", "a", "i"]


def test_rearrange_poly() -> None:
    q = Name("Q")
    one = Num(1.0, "float")
    assert terms(rearrange(rhs("Q^2+Q+1.0"))) == [one, Power(q, Num(2)), q]
    assert terms(rearrange(rhs("Q^3+Q^2+Q+1.0"))) == [
        one,
        Power(q, Num(3)),
        Power(q, Num(2)),
        q,
    ]
    a_b = BinOp("/", Name("A"), Name("B"))
    got = rearrange(rhs("A/B - INT(A/B)", define=("FUNCTION INT",)))
    assert terms(got) == [Neg(Call("INT", (a_b,))), a_b]


def test_temporaries() -> None:
    assert temporaries(Name("A")) == 0
    assert temporaries(rhs("A+B")) == 1
    assert temporaries(rhs("(A+B)*(C+D)")) == 2
    assert temporaries(rhs("(A+B)*C")) == 1
    assert temporaries(rhs("-(A+B)")) == 1
    assert temporaries(rhs("SIN(A)")) == 9


def test_rearrange_keeps_a_numerator_first() -> None:
    # A divisor cannot lead a string: the first multiplied term does.
    got = rearrange(rhs("A/2.0"))
    assert got == BinOp("/", Name("A"), Num(2.0, "float"))
    got = rearrange(rhs("A/2.0*(B+C)"))
    b_c = BinOp("+", Name("B"), Name("C"))
    assert got == BinOp("*", BinOp("/", b_c, Num(2.0, "float")), Name("A"))


def test_storage_classes_subr() -> None:
    subr = info(program_file("1964-subr.genie"), "SUBR")
    s = subr.symbols
    assert subr.params[0] is s["SCLR"]
    assert (s["SCLR"].storage, s["SCLR"].param_index) == (
        Storage.PARAMETER,
        1,
    )
    assert (s["SCLR"].type, s["SCLR"].shape) == (Type.FLOAT, Shape.SCALAR)
    assert (s["V1"].storage, s["V1"].param_index, s["V1"].shape) == (
        Storage.PARAMETER,
        2,
        Shape.VECTOR,
    )
    for name in ("REMND", "INT"):
        assert s[name].storage is Storage.EXTERNAL
        assert s[name].function
    for name in ("LNG1", ".J"):
        assert (s[name].storage, s[name].type) == (
            Storage.INTERNAL,
            Type.INTEGER,
        )
    assert (s["DPROD"].storage, s["DPROD"].type) == (
        Storage.INTERNAL,
        Type.FLOAT,
    )
    assert s["HALFP"].storage is Storage.CONSTANT
    assert s["HALFP"].constant == float_word(1.570796)
    assert s["ARND"].storage is Storage.LABEL
    assert not subr.is_function_def


def test_one_line_function_info() -> None:
    sets = infos(program_file("1964-subr.genie"))
    assert [i.name for i in sets] == ["REMND", "SUBR"]
    remnd = sets[0]
    assert remnd.is_function_def
    assert [p.name for p in remnd.params] == ["A", "B"]
    assert remnd.symbols["INT"].storage is Storage.EXTERNAL
    (cmd,) = remnd.body
    assert isinstance(cmd, Assign)
    assert cmd.equations[-1].target == Name("RESULT")
    assert remnd.symbols["RESUL"].register == "T7"


def test_name_retention() -> None:
    p = info(wrap("LET HALFPI=1.5", "A = HALFPX"), "F")
    assert p.symbols["A"].type is Type.FLOAT
    assert "HALFP" in p.symbols
    assert len([k for k in p.symbols if k.startswith("HALF")]) == 1


def test_let_forms() -> None:
    text = wrap(
        "INTEGER A",
        "BOOLEAN t",
        "LET A=3, z=5.41, #PROG=+247",
        "LET MASK=+777777077",
        "LET t=TRUE",
        "LET ALPHA=BETA",
        "LET COUNT=B5",
        "LET #QSR=+45061",
        "BETA = 1.0",
        "QSR 15",
        name="PROG",
    )
    p = info(text, "PROG")
    s = p.symbols
    assert (s["A"].storage, s["A"].type) == (Storage.CONSTANT, Type.INTEGER)
    assert s["A"].constant == int_to_word(3)
    assert (s[".Z"].storage, s[".Z"].type) == (Storage.CONSTANT, Type.FLOAT)
    assert s[".Z"].constant == float_word(5.41)
    assert s["PROG"].fixed == 0o247
    assert s["MASK"].constant == 0o777777077
    assert (s[".T"].type, s[".T"].constant) == (
        Type.BOOLEAN,
        0o007777777777777777,
    )
    assert s["ALPHA"] is s["BETA"]
    assert (s["COUNT"].storage, s["COUNT"].register) == (
        Storage.REGISTER,
        "B5",
    )
    assert p.opcodes == {"QSR": 0o45061}
    assert "QSR" not in s


def test_let_must_come_before_use() -> None:
    with pytest.raises(GenieError, match=r"1964 p\.15"):
        infos(wrap("A = K + 1.0", "LET K=2.0"))


def test_let_integer_needs_integer_declaration() -> None:
    with pytest.raises(GenieError, match=r"1964 p\.15"):
        infos(wrap("LET K=3"))


def test_type_inference_and_comment() -> None:
    text = "    DEFINE\nF(D).=SEQ\n    INTEGER K\n    K = 2.5\n"
    text += "    N = K + 1\n    Y = N\nEND\n    DEFINE\nLEAVE\n"
    p = info(text, "F")
    assert p.comments == [
        (
            "line 4: equating unlike types: K is integer, right side is "
            "floating point"
        )
    ]
    assert p.symbols["K"].type is Type.INTEGER
    assert p.symbols["N"].type is Type.INTEGER
    assert p.symbols["Y"].type is Type.INTEGER
    q = info(wrap("Y = W + 1"), "F")
    assert q.symbols["W"].type is Type.FLOAT
    assert q.symbols["Y"].type is Type.FLOAT


def test_compound_command_types_follow_coded_order() -> None:
    p = info(wrap("d = 2.0", "y=a+b, a=5c/d, b=6, c=b+4"), "F")
    assert [p.symbols[n].type for n in (".B", ".C", ".A", ".Y")] == [
        Type.INTEGER,
        Type.INTEGER,
        Type.FLOAT,
        Type.FLOAT,
    ]
    cmd = p.body[1]
    assert isinstance(cmd, Assign)
    assert targets(list(cmd.equations)) == ["b", "c", "a", "y"]


def test_vector_parameter_with_two_subscripts_is_allowed() -> None:
    # 1964 p.22 rule 9: any operand may take up to five subscripts.
    p = info(
        wrap(
            "INTEGER J,M",
            "J = 1, M = 2",
            "A = V_(J,M)",
            define=("VECTOR V",),
            name="G",
        ).replace("G(D)", "G(V)"),
        "G",
    )
    assert (p.symbols["V"].storage, p.symbols["V"].shape) == (
        Storage.PARAMETER,
        Shape.VECTOR,
    )
    newtn = info(program_file("1964-newtn.genie"), "NEWTN")
    assert newtn.symbols["COEF"].shape is Shape.VECTOR
    assert newtn.symbols["COEF"].storage is Storage.PARAMETER


def test_parameter_declared_before_seq() -> None:
    subr = info(program_file("1964-subr.genie"), "SUBR")
    assert subr.symbols["V1"].storage is Storage.PARAMETER
    assert subr.symbols["V1"].param_index == 2


def test_externals_and_poly() -> None:
    newtn = info(program_file("1964-newtn.genie"), "NEWTN")
    assert newtn.symbols["POFR"].storage is Storage.EXTERNAL
    assert newtn.symbols["GA"].storage is Storage.INTERNAL
    poly = info(program_file("1964-poly.genie"), "POLY")
    assert poly.symbols["P"].storage is Storage.PARAMETER
    assert poly.symbols["SL"].storage is Storage.REGISTER
    assert poly.symbols["ONE"].storage is Storage.LABEL


def test_undeclared_function_is_an_error() -> None:
    p = info(wrap("A = FOO(1)"), "F")
    assert p.symbols["FOO"].storage is Storage.INTERNAL
    with pytest.raises(
        GenieError, match=r"FOO is not declared FUNCTION \(1964 p\.30\)"
    ):
        infos(wrap("EXECUTE FOO(1)"))


def test_distinct_left_sides() -> None:
    with pytest.raises(GenieError, match=r"1964 p\.23"):
        infos(wrap("A = 1, A = 2"))


def test_execute_compound_is_split_in_coded_order() -> None:
    p = info(
        wrap(
            "EXECUTE SUM(x,y), x = 2a/b, y = ab, b = 4",
            define=("FUNCTION SUM",),
        ),
        "F",
    )
    first, second = p.body
    assert isinstance(first, Assign)
    assert targets(list(first.equations)) == ["b", "y", "x"]
    assert isinstance(second, Execute)
    assert second.equations == ()


def test_vocabulary_names_are_refused() -> None:
    with pytest.raises(GenieError, match=r"1964 p\.7"):
        infos(wrap("SIN = 1.0"))
    with pytest.raises(GenieError, match=r"1964 p\.34"):
        infos(wrap("PF = 1"))


def test_ap2_names_become_internal() -> None:
    p = info(wrap("CLA COUNT", "STO T4"), "F")
    assert p.symbols["COUNT"].storage is Storage.INTERNAL
    assert p.symbols["COUNT"].type is Type.FLOAT
    assert "T4" not in p.symbols


def test_jump_to_missing_label_is_an_error() -> None:
    with pytest.raises(GenieError, match=r"1964 p\.27"):
        infos(wrap("CC = #NOWHERE"))


def test_result_and_library_shapes() -> None:
    p = info(wrap("RESULT = 2.0"), "F")
    assert p.symbols["RESUL"].register == "T7"
    with pytest.raises(GenieError, match=r"1964 p\.14"):
        infos(wrap("A = VSPACE(V, 3)", define=("VECTOR V",)))
    with pytest.raises(GenieError, match=r"1964 p\.14"):
        infos(wrap("A = LENGTH(B)"))


def test_1967_analyses() -> None:
    (dset,) = parse(wrap("A = 1"), Dialect.GENIE_1967)
    (p,) = analyse_set(dset, Dialect.GENIE_1967)
    assert p.dialect is Dialect.GENIE_1967
    assert p.symbols["A"].type is Type.INTEGER


def test_library_shapes_are_exact() -> None:
    # 1964 p.14 types each argument position.
    with pytest.raises(GenieError, match=r"argument 1 of COL .*1964 p\.14"):
        infos(wrap("K = COL(V)", define=("VECTOR V",)))
    with pytest.raises(GenieError, match=r"argument 1 of VSPACE .*p\.14"):
        infos(wrap("EXECUTE VSPACE(M, 3)", define=("MATRIX M",)))
    with pytest.raises(GenieError, match=r"1964 p\.14"):
        infos(wrap("K = LENGTH(M)", define=("MATRIX M",)))
    # ROW of a vector is attested in NEWTN (1964 p.72); of a matrix, p.14.
    infos(wrap("K = ROW(V)", define=("VECTOR V",)))
    infos(wrap("K = ROW(M)", define=("MATRIX M",)))


def test_reorder_follows_let_aliases() -> None:
    # LET ALPHA=BETA substitutes BETA "throughout the program" (p.16), so
    # Y = ALPHA+1.0 depends on BETA = 2.0, which is coded first.
    p = info(wrap("LET ALPHA=BETA", "Y = ALPHA + 1.0, BETA = 2.0"), "F")
    cmd = p.body[1]
    assert isinstance(cmd, Assign)
    assert targets(list(cmd.equations)) == ["BETA", "Y"]


def test_boolean_strings_are_not_rearranged() -> None:
    text = wrap(
        "BOOLEAN P,Q,W",
        "Q = TRUE, W = FALSE",
        "P = TRUE",
        "P = P - (Q*W)",
        "A = 2.0",
        "B = A - (A*A)",
    )
    p = info(text, "F")
    boolean, numeric = p.body[3], p.body[5]
    assert isinstance(boolean, Assign)
    assert isinstance(numeric, Assign)
    b_value = boolean.equations[0].value
    assert rearrange_in(p, b_value) == b_value
    assert rearrange(b_value) != b_value  # what the plain form would do
    n_value = numeric.equations[0].value
    a_a = BinOp("*", Name("A"), Name("A"))
    assert terms(rearrange_in(p, n_value)) == [Neg(a_a), Name("A")]


def test_nonscalar_strings_are_not_rearranged() -> None:
    p = info(
        wrap("C = M*(N+P)", define=("MATRIX M,N,P,C",)),
        "F",
    )
    cmd = p.body[0]
    assert isinstance(cmd, Assign)
    value = cmd.equations[0].value
    assert rearrange_in(p, value) == value
    assert rearrange(value) != value


def test_single_fast_parameter_is_its_register() -> None:
    for reg, type_ in (("T5", Type.FLOAT), ("B4", Type.INTEGER)):
        text = wrap(f"{reg} = {reg}+1").replace("F(D)", f"F({reg})")
        (p,) = infos(text)
        (sym,) = p.params
        assert sym.name == reg
        assert sym.storage is Storage.PARAMETER
        assert sym.register == reg
        assert sym.type is type_


def test_register_among_several_parameters_is_refused() -> None:
    with pytest.raises(GenieError, match=r"1964 p\.7"):
        infos(wrap("A = 1.0").replace("F(D)", "F(T5,D)"))
    with pytest.raises(GenieError, match=r"1964 p\.7"):
        infos(wrap("A = 1.0").replace("F(D)", "F(T7)"))


@pytest.mark.parametrize("light", ["SL", "IL"])
def test_light_bit_must_be_1_to_15(light: str) -> None:
    for k in (1, 15):
        infos(wrap(f"T4 = 1 if {light}^{k}, 0"))
    for k in (0, 16, 20, 29):
        with pytest.raises(GenieError, match=r"bits 1-15 .*1964 p\.21"):
            infos(wrap(f"T4 = 1 if {light}^{k}, 0"))


def test_light_power_constant_expression_is_range_checked() -> None:
    for k in ("(10+6)", "(2-2)"):
        with pytest.raises(GenieError, match="bits 1-15"):
            infos(wrap(f"T = SL^{k}"))
    infos(wrap("T = SL^(2+3)"))

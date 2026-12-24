"""The last refusals of milestone 3, settled by the user's rulings
(2026-12-23): a store into SL or IL sets the lights exactly, and a 1964
scalar may be subscripted, and ``LET #G=+n`` puts a complex external's
imaginary part at n+1.
"""

from __future__ import annotations

import pytest

from r1_emulator.cpu import IL, SL, Halt
from r1_emulator.genie import GenieError
from r1_emulator.genie.run import RunResult, run_1964, run_1967
from r1_emulator.spirel import GenieSpirel, GenieSpirel1964, Spirel1968
from r1_emulator.word import float_word

from .support.genie import compile64, compile67


def _set(*lines: str) -> str:
    return "\n".join([*lines, "    DEFINE", "LEAVE", ""])


def _ok[S: GenieSpirel](result: RunResult[S]) -> RunResult[S]:
    assert result.halt is Halt.HTR, result.detail
    assert result.detail == ""
    return result


def _run(
    dialect: int, *body: str
) -> RunResult[Spirel1968] | RunResult[GenieSpirel1964]:
    """Run the program TP holding BODY, with K, J and N integers."""
    head = "TP(Z).=SEQ" if dialect == 1967 else "TP(DUMMY).=SEQ"
    text = _set("    DEFINE", "    INTEGERS K,J,N", head, *body, "END")
    if dialect == 1967:
        return _ok(run_1967(compile67(text).programs, entry="TP"))
    return _ok(run_1964(compile64(text).programs, entry="TP"))


# ------------------------------------------------------- SL and IL

BOTH = pytest.mark.parametrize("dialect", [1964, 1967])


@BOTH
def test_a_light_store_sets_the_lights_exactly(dialect: int) -> None:
    # The user's ruling: SL = X leaves exactly X's low 15 bits lit, where
    # the R1's store alone would OR them in (BMO IX-6).
    result = _run(
        dialect,
        "    SL = 30",  # lights 11-14
        "    SL = 5",
        "    N = SL",
        "    PRINT N",
    )
    assert result.printer == ["N     +5"]
    assert result.spirel.machine.lights(SL) == 5


@BOTH
def test_a_light_store_of_zero_clears_them(dialect: int) -> None:
    result = _run(dialect, "    SL = 7", "    K = 0", "    SL = K")
    assert result.spirel.machine.lights(SL) == 0


def test_a_light_store_after_set_1967() -> None:
    # SET turns lights on one by one (1967 p.44); a store replaces them.
    result = _run(1967, "    SET SL^1, SL^2", "    SL = 5")
    assert result.spirel.machine.lights(SL) == 5


@BOTH
def test_a_computed_light_store_reads_the_old_lights(dialect: int) -> None:
    # The value is made before the lights are turned off.
    result = _run(dialect, "    SL = 6", "    SL = SL + 1", "    SL = SL*2")
    assert result.spirel.machine.lights(SL) == 14


def test_a_let_name_for_sl_1967() -> None:
    result = _run(
        1967, "    LET LT=SL", "    LT = 12", "    LT = 1", "    N = LT",
        "    PRINT N",
    )  # fmt: skip
    assert result.printer == ["N     +1"]
    assert result.spirel.machine.lights(SL) == 1


def test_a_conditional_light_store_1967() -> None:
    result = _run(1967, "    SL = 7", "    J = 2", "    SL = 3 if 1 < J, 4")
    assert result.spirel.machine.lights(SL) == 3


@BOTH
def test_sl_as_a_for_parameter(dialect: int) -> None:
    # The increment goes through the same store: no AUX reaches SL.
    result = _run(
        dialect,
        "    N = 0",
        "    FOR SL = 1,1,3",
        "    N = N + SL",
        "    REPEAT",
        "    PRINT N",
    )
    assert result.printer == ["N     +6"]
    assert result.spirel.machine.lights(SL) == 4


@BOTH
def test_a_light_store_in_300_passes(dialect: int) -> None:
    result = _run(
        dialect,
        "    FOR J = 1,1,300",
        "    SL = J",
        "    REPEAT",
    )
    m = result.spirel.machine
    assert m.lights(SL) == 300
    assert m.b[6] == result.spirel.b6_start


def test_a_light_store_in_an_rseq_1967() -> None:
    cs = compile67(
        _set(
            "    DEFINE",
            "    INTEGERS K,N",
            "    INTEGER FUNCTION F",
            "F(K).=RSEQ",
            "    SL = SL + K",
            "    RESULT = 1 if K <= 1, F(K-1)+1",
            "END",
            "TP(Z).=SEQ",
            "    SL = 0",
            "    N = F(4)",
            "    PRINT N",
            "END",
        )
    )
    result = _ok(run_1967(cs.programs, entry="TP"))
    assert result.printer == ["N     +4"]
    assert result.spirel.machine.lights(SL) == 10  # 4+3+2+1


def test_il_store_and_for_1964() -> None:
    result = _run(
        1964,
        "    IL = 3",
        "    K = IL",
        "    N = 0",
        "    FOR IL = 1,2,7",
        "    N = N + IL",
        "    REPEAT",
        "    PRINT K,N",
    )
    assert result.printer == ["K     +3", "N     +16"]
    assert result.spirel.machine.lights(IL) == 9


@BOTH
def test_false_into_sl_is_its_word(dialect: int) -> None:
    # FALSE is ...7776 (1964 p.20; 1967 p.98), an unlike type stored
    # unconverted (1964 p.83; 1967 p.96): lights 1-14 are left on.
    result = _run(dialect, "    SL = 7", "    SL = FALSE")
    assert result.spirel.machine.lights(SL) == 0o77776


def test_the_light_store_orders() -> None:
    cs = compile67(_set("    DEFINE", "TP(Z).=SEQ", "    SL = 5", "END"))
    assert " SLF @77777\n STO SL\n" in cs.programs[0].ap1
    cs = compile64(_set("    DEFINE", "TP(DUMMY).=SEQ", "    IL = 5", "END"))
    assert " ILF @77777\n STO IL\n" in cs.programs[0].ap1


# ------------------------------------------------------- 1964 S_i

# P's word is the indirect word (1964 p.22 rule 9): B1's bit (1 << 16)
# and the address 17000, words the run leaves free (STEX takes words
# from the bottom of free storage up).
_BASE = 0o17000
_SETUP = (
    "    P = 0.0",  # P is floating: its first value's type (p.34)
    "    P = +217000",  # an unlike type, stored unconverted (p.83)
    "    P_1 = 2.5",
    "    P_2 = 3.5",
)


def _run64(*lines: str) -> RunResult[GenieSpirel1964]:
    cs = compile64(_set(*lines))
    return _ok(run_1964(cs.programs, entry="TP"))


def test_an_internal_scalar_with_subscripts_1964() -> None:
    result = _run64(
        "    DEFINE",
        "    INTEGER J",
        "TP(DUMMY).=SEQ",
        *_SETUP,
        "    XX = P_1 + P_2",
        "    J = 2",
        "    P_(J+1) = XX*2.0",
        "    Y = P_(J+1) - P_1",
        "    PRINT XX,Y",
        "END",
    )
    assert result.printer == [
        "XX    +6.000000000000e+00",
        "Y     +9.500000000000e+00",
    ]
    mem = result.spirel.machine.mem
    assert mem[_BASE + 3] == float_word(12.0)
    assert mem[_BASE] == 0


def test_each_kind_of_scalar_with_subscripts_1964() -> None:
    # A parameter (several, and the single stored one), a fast T4 or B3
    # parameter, an external and a T register.
    result = _run64(
        "    DEFINE",
        "    INTEGERS J,B",
        "    SCALAR Q",
        "    FUNCTIONS G,H,K,L,M",
        "G(A,B).=SEQ",
        "    RESULT = A_(B)",
        "END",
        "H(A).=SEQ",
        "    RESULT = A_2",
        "END",
        "K(T4).=SEQ",
        "    RESULT = T4_1",
        "END",
        "L(B3).=SEQ",
        "    RESULT = B3_1",  # B3 holds an address: no B1 bit
        "END",
        "M(DUMMY).=SEQ",
        "    RR = Q_2",
        "    Q_3 = RR + 1.0",
        "END",
        "TP(DUMMY).=SEQ",
        *_SETUP,
        "    Q = 0.0",
        "    Q = +217000",
        "    J = 2",
        "    G1 = G(P,J)",
        "    H1 = H(P)",
        "    T4 = P",
        "    K1 = K(T4)",
        "    B3 = +17001",
        "    L1 = L(B3)",
        "    EXECUTE M(0)",
        "    Q4 = Q_3",
        "    T5 = 0.0",
        "    T5 = +217000",
        "    T51 = T5_1",
        "    PRINT G1,H1,K1,L1,Q4,T51",
        "END",
    )
    assert result.printer == [
        "G1    +3.500000000000e+00",
        "H1    +3.500000000000e+00",
        "K1    +2.500000000000e+00",
        "L1    +2.500000000000e+00",
        "Q4    +4.500000000000e+00",
        "T51   +2.500000000000e+00",
    ]


def test_a_parameter_with_subscripts_stored_1964() -> None:
    result = _run64(
        "    DEFINE",
        "    INTEGERS J,B",
        "    FUNCTION G",
        "G(A,B).=SEQ",
        "    A_(B) = 7.0",
        "    A_(B+1) = A_(B) + 1.0",
        "    RESULT = A_(B+1)",
        "END",
        "TP(DUMMY).=SEQ",
        *_SETUP,
        "    J = 1",
        "    G1 = G(P,J)",
        "    PRINT G1",
        "END",
    )
    assert result.printer == ["G1    +8.000000000000e+00"]
    assert result.spirel.machine.mem[_BASE + 1] == float_word(7.0)


@pytest.mark.parametrize("passes", [1, 300])
def test_a_scalar_with_subscripts_in_a_loop_1964(passes: int) -> None:
    result = _run64(
        "    DEFINE",
        "    INTEGERS J,K",
        "TP(DUMMY).=SEQ",
        *_SETUP,
        "    SS = 0.0",
        f"    FOR J = 1,1,{passes}",
        "    FOR K = 1,1,3",
        "    P_(K+1) = 1.0 J",
        "    SS = SS + P_(K+1) + P_K",
        "    REPEAT",
        "    REPEAT",
        "    PRINT SS",
        "END",
    )
    # Each pass adds J + 2.5, J + J and J + J.
    total = 5 * passes * (passes + 1) // 2 + 2.5 * passes
    assert result.printer == [f"SS    {total:+.12e}"]
    assert result.spirel.machine.b[6] == result.spirel.b6_start


def test_subscripts_of_subscripts_1964() -> None:
    # An index is itself an element; ←SUB is used and done with before
    # the next copy, the target's last.
    result = _run64(
        "    DEFINE",
        "    INTEGERS J,N",
        "TP(DUMMY).=SEQ",
        "    N = +217000",
        "    N_1 = 3",
        "    N_2 = 1",
        "    N_3 = 9",
        "    J = N_(N_(N_2) - 1)",
        "    N_(N_2) = N_(N_1) + 1",
        "    PRINT J",
        "END",
    )
    assert result.printer == ["J     +1"]
    assert result.spirel.machine.mem[_BASE + 1] == 10


def test_scalar_elements_as_arguments_and_cases_1964() -> None:
    result = _run64(
        "    DEFINE",
        "    INTEGER J",
        "    FUNCTION G",
        "G(A,B).=SEQ",
        "    RESULT = A*B",
        "END",
        "TP(DUMMY).=SEQ",
        *_SETUP,
        "    J = 2",
        "    P_3 = 1.0 if 1 < J, 2.0",
        "    G1 = G(P_1, P_(J))",
        "    E3 = P_3",
        "    PRINT E3,G1",
        "END",
    )
    assert result.printer == [
        "E3    +1.000000000000e+00",
        "G1    +8.750000000000e+00",
    ]


def test_a_subscripted_scalar_in_t6_is_not_preloaded_over_1964() -> None:
    # AA, used twice, would be preloaded into T6, the base of T6_2.
    result = _run64(
        "    DEFINE",
        "TP(DUMMY).=SEQ",
        *_SETUP,
        "    AA = 1.0",
        "    BB = 2.0",
        "    CC1 = 3.0",
        "    DD = 4.0",
        "    T6 = P",
        "    YY = (AA*BB + CC1*DD) / (AA + T6_2)",
        "    PRINT YY",
        "END",
    )
    assert result.printer == ["YY    +3.111111111109e+00"]


def test_a_function_name_with_subscripts_is_refused_1964() -> None:
    text = _set(
        "    DEFINE",
        "    FUNCTION F",
        "F(A).=SEQ",
        "    RESULT = A",
        "END",
        "TP(DUMMY).=SEQ",
        "    F_(2) = 1.0",
        "END",
    )
    with pytest.raises(GenieError, match="F is a function, not a variable"):
        compile64(text)


@pytest.mark.parametrize(
    "body",
    [
        "    RESULT = RESULT + H(A)",
        "    RESULT_4 = H(A)",
        "    RESULT_4 = 1.0",
        "    XX = RESULT_3",
    ],
)
@BOTH
def test_result_only_on_the_left(dialect: int, body: str) -> None:
    # 1964 p.78; 1967 p.87 (user's ruling, 2026-12-23): RESULT is not
    # read or subscripted; a call in the formula would replace T7 first.
    text = _set(
        "    DEFINE",
        "    FUNCTIONS H,N",
        "H(A).=SEQ",
        "    RESULT = 2.0*A",
        "END",
        "N(A).=SEQ",
        "    RESULT = A",
        body,
        "END",
    )
    compile_ = compile64 if dialect == 1964 else compile67
    with pytest.raises(GenieError, match="RESULT may appear only on the left"):
        compile_(text)


@pytest.mark.parametrize(
    "lines",
    [
        ("    LET KK = CC", "    YY = KK_(1)"),
        ("    LET KK = CC", "    KK_(1) = 1.0"),
    ],
)
def test_cc_with_subscripts_is_refused_1964(lines: tuple[str, ...]) -> None:
    text = _set("    DEFINE", "TP(DUMMY).=SEQ", *lines, "END")
    with pytest.raises(GenieError, match="KK is CC, which is set by CC"):
        compile64(text)


def test_a_function_parameter_with_subscripts_is_refused_1964() -> None:
    text = _set(
        "    DEFINE",
        "    FUNCTIONS GG,FF",
        "GG(FF,XX).=SEQ",
        "    YY = FF(XX)",
        "    FF_(1) = 1.0",
        "    RESULT = YY",
        "END",
    )
    with pytest.raises(GenieError, match="FF is a function, not a variable"):
        compile64(text)


def test_the_scalar_subscript_orders_1964() -> None:
    cs = compile64(
        _set(
            "    DEFINE",
            "    SCALAR Q",
            "TP(DUMMY).=SEQ",
            "    P = 1.0",
            "    Y = P_1",
            "    Y = Q_2",
            "END",
        )
    )
    ap1 = cs.programs[0].ap1
    assert " CLA+40 @d1,U->B1  ; line 5\n CLA+40 *P\n" in ap1
    assert " CLA+40 @d2,U->B1  ; line 6\n CLA *Q\n STO ←SUB\n" in ap1
    assert " STO ←SUB\n CLA+40 *←SUB\n" in ap1


# ------------------------------------------------------- fixed complex


def _run67(*lines: str, data: str = "") -> RunResult[Spirel1968]:
    cs = compile67(_set(*lines))
    return _ok(run_1967(cs.programs, entry="TP", data=data))


def test_a_fixed_complex_scalar_is_n_and_n_plus_1() -> None:
    # The user's ruling: G's real part at 200, ditto's at 201.  AR and AI
    # are fixed real scalars at the same words, so each part is read and
    # written both ways.
    result = _run67(
        "    DEFINE",
        "    COMPLEX G,H,C",
        "    REAL AR,AI",
        "    FUNCTION F",
        "    INTEGER J",
        "    LET #G=+200, #AR=+200, #AI=+201",
        "F(C).=SEQ",
        "    RESULT = RE(C) + IM(C)",
        "END",
        "TP(Z).=SEQ",
        "    G = 1.0+/2.0",
        "    BB = AI",
        "    CC1 = AR",
        "    AR = 3.0",
        "    AI = 7.0",
        "    H = G",
        "    DD = F(G)",
        "    J = 2",
        "    G = (0.0+/1.0)*G if 1 < J, G",
        "    EE = F(G+G)",
        "    PRINT BB,CC1,H,DD,G,EE",
        "    DATA G",
        "    PRINT G",
        "END",
        data="1.5, 2.5\n",
    )
    assert result.printer == [
        (
            "BB    +2.000000000000e+00  CC1   +1.000000000000e+00  "
            "H     +3.000000000000e+00  ←←←←← +7.000000000000e+00"
        ),
        (
            "DD    +1.000000000000e+01  G     -7.000000000000e+00  "
            "←←←←← +3.000000000000e+00  EE    -8.000000000000e+00"
        ),
        "DATA G",
        "DATA ←←←←←",
        "G     +1.500000000000e+00  ←←←←← +2.500000000000e+00",
    ]
    mem = result.spirel.machine.mem
    assert mem[0o200] == float_word(1.5)
    assert mem[0o201] == float_word(2.5)


@pytest.mark.parametrize("passes", [3, 300])
def test_a_fixed_complex_scalar_in_loops_and_rseq(passes: int) -> None:
    result = _run67(
        "    DEFINE",
        "    COMPLEX G,H",
        "    FUNCTIONS F,S",
        "    INTEGER J",
        "    LET #G=+200",
        "F(Z).=SEQ",
        "    H = G*G",
        "END",
        "S(J).=RSEQ",
        "    G = G + (1.0+/0.5) if J <= 1, G",
        "    EXECUTE S(J-1) if 1 < J",
        "END",
        "TP(Z).=SEQ",
        "    G = 1.0+/2.0",
        "    EXECUTE F(0)",
        f"    FOR J = 1,1,{passes}",
        "    G = G + (1.0+/1.0)",
        "    REPEAT",
        "    EXECUTE S(3)",
        "    PRINT H",
        "END",
    )
    assert result.printer == [
        "H     -3.000000000000e+00  ←←←←← +4.000000000000e+00"
    ]
    mem = result.spirel.machine.mem
    assert mem[0o200] == float_word(2.0 + passes)
    assert mem[0o201] == float_word(2.5 + passes)
    assert result.spirel.machine.b[6] == result.spirel.b6_start


def test_a_fixed_complex_vector_has_its_codewords_at_n_and_n_plus_1() -> None:
    result = _run67(
        "    DEFINE",
        "    COMPLEX VECTORS V,W",
        "    LET #V=+200",
        "TP(Z).=SEQ",
        "    EXECUTE CVSPACE(V,2)",
        "    V_1 = 1.0+/2.0",
        "    V_2 = 3.0+/4.0",
        "    W = V+V",
        "    PRINT W",
        "END",
    )
    assert result.printer == [
        "W",
        "    1 +2.000000000000e+00 +6.000000000000e+00",
        "←←←←←",
        "    1 +4.000000000000e+00 +8.000000000000e+00",
    ]
    mem = result.spirel.machine.mem
    assert mem[(mem[0o200] & 0o77777) + 1] == float_word(1.0)
    assert mem[(mem[0o201] & 0o77777) + 2] == float_word(4.0)


def test_the_fixed_pair_words() -> None:
    cs = compile67(
        _set(
            "    DEFINE",
            "    COMPLEX G",
            "    LET #G=+200",
            "TP(Z).=SEQ",
            "    G = 1.0+/2.0",
            "END",
        )
    )
    ap1 = cs.programs[0].ap1
    assert "\nG OCT 462525252500000200\nG. OCT 757575757500000201\n" in ap1
    assert " REF G" not in ap1

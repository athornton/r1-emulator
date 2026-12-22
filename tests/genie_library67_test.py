"""Tests for the 1967 library's naming rules, Z arguments and the
statistics routines (LIB67; planner's calls 79-84, 89, 92).

Expected values are worked by hand from LIB67's descriptions, in the
comments beside each.
"""

from __future__ import annotations

import math
import re

import pytest

from r1_emulator.cpu import Halt
from r1_emulator.genie.compiler import CompiledSet
from r1_emulator.genie.dialect import GenieError
from r1_emulator.genie.library import Shape
from r1_emulator.genie.run import RunResult, run_1967
from r1_emulator.genie.runtime67 import format_print_1967
from r1_emulator.spirel import Spirel1968
from r1_emulator.word import float_word, int_to_word

from .support.genie import active_words, assert_printout, compile67

_SPECIAL = "is a library routine for special execution, not a function"
_CALL = (
    "CALL is the Magnetic Tape System's resident program (MT p.8), "
    "not a library function (LIB67 p.18)"
)


def wrap(*lines: str, define: tuple[str, ...] = ()) -> str:
    """Return a 1967 definition set holding LINES."""
    head = ["    DEFINE", *(f"    {d}" for d in define)]
    return "\n".join([*head, *lines, "    DEFINE", "LEAVE", ""])


def run(
    *body: str, data: str = "", define: tuple[str, ...] = ()
) -> tuple[CompiledSet, RunResult[Spirel1968]]:
    """Compile program TP(Z) with BODY and run it from the run tape."""
    cs = compile67(wrap("TP(Z).=SEQ", *body, "END", define=define))
    return cs, run_1967(cs.programs, data=data)


def ok(result: RunResult[Spirel1968]) -> None:
    assert result.halt is Halt.HTR, result.detail
    assert result.detail == ""


def vdata(values: list[float]) -> str:
    """Return a vector's DATA text: its length, then its elements."""
    return "".join(f"{x!r}\n" for x in [len(values), *values])


def scalars(*items: tuple[str, float | int]) -> list[str]:
    """Return PRINT's lines for scalar ITEMS (planner's call 31).  The
    private names X and I print as ``X.`` and ``I.`` (planner's call 42).
    """
    return format_print_1967(
        [
            (
                name,
                Shape.SCALAR,
                [[int_to_word(x) if isinstance(x, int) else float_word(x)]],
            )
            for name, x in items
        ]
    )


def error(source: str) -> str:
    with pytest.raises(GenieError) as err:
        compile67(source)
    return err.value.message


# ---------------------------------------------------------------- MEAN


def test_mean() -> None:
    # (1+2+3+4)/4 = 2.5 (LIB67 p.109).
    _, result = run(
        "    DATA V",
        "    X = MEAN(V)",
        "    PRINT X",
        define=("VECTOR V",),
        data=vdata([1.0, 2.0, 3.0, 4.0]),
    )
    ok(result)
    assert_printout(result.printer, ["DATA V", *scalars(("X.", 2.5))])


def test_mean_of_null_vector() -> None:
    # "If A does not exist, MEAN gives result = 0 and prints an error
    # message" (LIB67 p.109); the run goes on.
    _, result = run(
        "    X = 5.0",
        "    X = MEAN(V)",
        "    PRINT X",
        define=("VECTOR V",),
    )
    ok(result)
    assert_printout(
        result.printer, ["ERROR IN MEAN OPERAND", *scalars(("X.", 0.0))]
    )


def test_mean_of_integer_and_computed_vectors() -> None:
    # Call 89: an integer vector is floated first, (1+2+4)/3; a computed
    # argument, K+K, gives twice that.
    _, result = run(
        "    DATA K",
        "    X = MEAN(K)",
        "    Y = MEAN(K+K)",
        "    PRINT X,Y",
        define=("INTEGER VECTOR K",),
        data="3\n1\n2\n4\n",
    )
    ok(result)
    assert_printout(
        result.printer, ["DATA K", *scalars(("X.", 7 / 3), ("Y", 14 / 3))]
    )


# --------------------------------------------------------------- STNDV


def test_stndv() -> None:
    # Mean 5; squared deviations 9,1,1,1,0,0,4,16 sum to 32; 32/8 = 4,
    # whose root is 2 (call 81: the divisor is n).
    _, result = run(
        "    DATA V",
        "    X = STNDV(V)",
        "    PRINT X",
        define=("VECTOR V",),
        data=vdata([2.0, 4.0, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0]),
    )
    ok(result)
    assert_printout(result.printer, ["DATA V", *scalars(("X.", 2.0))])
    assert "stndv-divisor" in result.reconstructions


def test_stndv_of_null_vector_does_nothing() -> None:
    # "prints an error message and performs no operation" (LIB67 p.150).
    _, result = run(
        "    X = STNDV(V)",
        "    PRINT X",
        define=("VECTOR V",),
    )
    ok(result)
    assert result.printer[0] == "ERROR IN STNDV OPERAND"


# ------------------------------------------------------------ MAX, MIN


def test_max_min_signed() -> None:
    # Signed: the largest is 5 at index 3, the smallest -7 at index 2
    # (call 80).
    _, result = run(
        "    INTEGERS I,J",
        "    DATA V",
        "    I = MAX(V)",
        "    J = MIN(V)",
        "    PRINT I,J",
        define=("VECTOR V",),
        data=vdata([3.0, -7.0, 5.0, 1.0]),
    )
    ok(result)
    assert_printout(result.printer, ["DATA V", *scalars(("I.", 3), ("J", 2))])


def test_max_min_ties_and_null() -> None:
    # A tie gives the first index (call 80); a null vector gives 0 and
    # the error line (LIB67 p.104, p.112).
    _, result = run(
        "    INTEGERS I,J,K,L",
        "    DATA V",
        "    I = MAX(V)",
        "    J = MIN(V)",
        "    K = MAX(W)",
        "    L = MIN(W)",
        "    PRINT I,J,K,L",
        define=("VECTORS V,W",),
        data=vdata([2.0, 9.0, 1.0, 9.0, 1.0]),
    )
    ok(result)
    assert_printout(
        result.printer,
        [
            "DATA V",
            "ERROR IN MAX OPERAND",
            "ERROR IN MIN OPERAND",
            *scalars(("I.", 2), ("J", 3), ("K", 0), ("L", 0)),
        ],
    )


# -------------------------------------------------------- CHISQ, QCONF


def test_chisq() -> None:
    # ((12-10)^2 + (8-10)^2 + 0)/10 = 0.8 (LIB67 p.47).
    _, result = run(
        "    DATA A,B",
        "    X = CHISQ(A,B)",
        "    PRINT X",
        define=("VECTORS A,B",),
        data=vdata([10.0, 10.0, 10.0]) + vdata([12.0, 8.0, 10.0]),
    )
    ok(result)
    assert_printout(
        result.printer, ["DATA A", "DATA B", *scalars(("X.", 0.8))]
    )


def test_chisq_errors() -> None:
    # Unequal lengths or a null operand: the error line and 0 (p.47).
    _, result = run(
        "    DATA A,B",
        "    X = CHISQ(A,B)",
        "    Y = CHISQ(A,C)",
        "    PRINT X,Y",
        define=("VECTORS A,B,C",),
        data=vdata([10.0, 10.0, 10.0]) + vdata([12.0, 8.0]),
    )
    ok(result)
    assert_printout(
        result.printer,
        [
            "DATA A",
            "DATA B",
            "ERROR IN CHISQ DIMENSIONS",
            "ERROR IN CHISQ OPERAND",
            *scalars(("X.", 0.0), ("Y", 0.0)),
        ],
    )


def test_qconf() -> None:
    # chi^2 = 0.8 with nu = 2: Q = exp(-0.4).  chi^2 = (4+4+9+9)/10 = 2.6
    # with nu = 3: Q = erfc(sqrt 1.3) + sqrt(5.2/pi) exp(-1.3) (A&S
    # 26.4.4), 0.4574895468782.
    _, result = run(
        "    DATA A,B,C,D",
        "    X = QCONF(A,B)",
        "    Y = QCONF(C,D)",
        "    PRINT X,Y",
        define=("VECTORS A,B,C,D",),
        data=vdata([10.0, 10.0, 10.0])
        + vdata([12.0, 8.0, 10.0])
        + vdata([10.0, 10.0, 10.0, 10.0])
        + vdata([12.0, 8.0, 13.0, 7.0]),
    )
    ok(result)
    y = math.erfc(math.sqrt(1.3)) + math.sqrt(5.2 / math.pi) * math.exp(-1.3)
    assert math.isclose(y, 0.4574895468782, rel_tol=1e-12)
    assert_printout(
        result.printer,
        [
            *(f"DATA {n}" for n in "ABCD"),
            *scalars(("X.", 6.703200460356e-01), ("Y", y)),
        ],
    )
    assert "qconf-normalised" in result.reconstructions


def test_qconf_short_and_unequal() -> None:
    # Length < 2 gives 0 and unequal lengths 1.0, each with the error
    # line (LIB67 p.134).
    _, result = run(
        "    DATA A,B,C",
        "    X = QCONF(A,A)",
        "    Y = QCONF(B,C)",
        "    PRINT X,Y",
        define=("VECTORS A,B,C",),
        data=vdata([10.0]) + vdata([1.0, 2.0]) + vdata([1.0, 2.0, 3.0]),
    )
    ok(result)
    assert_printout(
        result.printer,
        [
            "DATA A",
            "DATA B",
            "DATA C",
            "ERROR IN QCONF DIMENSIONS",
            "ERROR IN QCONF DIMENSIONS",
            *scalars(("X.", 0.0), ("Y", 1.0)),
        ],
    )


# --------------------------------------------------------------- MODUL


def test_modul() -> None:
    # The remainder takes A's sign (call 84).
    _, result = run(
        "    INTEGERS I,J,K",
        "    K = -17",
        "    I = MODUL(17,5)",
        "    J = MODUL(K,5)",
        "    PRINT I,J",
        "    I = MODUL(1,0)",
    )
    assert result.halt is Halt.HANG
    assert result.detail == "GENIE: MODUL: division by zero"
    assert_printout(result.printer, scalars(("I.", 2), ("J", -2)))
    assert "modul-sign" in result.reconstructions


def test_modul_takes_integers() -> None:
    message = error(wrap("TP(Z).=SEQ", "    I = MODUL(X,5)", "END"))
    assert message == "argument 1 of MODUL must be an integer (LIB67 p.118)"


# --------------------------------------------------------------- RANDM


def _floats(line: str) -> list[float]:
    return [float(t) for t in re.findall(r"[+-]\d\.\d+e[+-]\d+", line)]


def test_randm() -> None:
    # A nonzero argument restarts from the seed; Z continues (LIB67
    # p.135).  The first number is 5^17 mod 2^47 / 2^47 (call 83).
    _, result = run(
        "    X = RANDM(1.0)",
        "    Y = RANDM(Z)",
        "    U2 = RANDM(1.0)",
        "    PRINT X,Y,U2",
    )
    ok(result)
    x, y, u2 = _floats(result.printer[0])
    assert u2 == x
    assert y != x
    assert all(0.0 <= v < 1.0 for v in (x, y, u2))
    assert math.isclose(x, 5**17 % 2**47 / 2**47, rel_tol=1e-11)
    assert math.isclose(y, 5**34 % 2**47 / 2**47, rel_tol=1e-11)
    assert "randm-generator" in result.reconstructions


def test_randm_z_first_starts_the_sequence() -> None:
    _, result = run("    X = RANDM(Z)", "    PRINT X")
    ok(result)
    (x,) = _floats(result.printer[0])
    assert math.isclose(x, 5**17 % 2**47 / 2**47, rel_tol=1e-11)


# ------------------------------------------------------- naming rules


def test_special_routine_named_is_an_error() -> None:
    message = error(
        wrap(
            "TP(Z).=SEQ",
            "    EXECUTE MADD(V,W)",
            "END",
            define=("VECTORS V,W",),
        )
    )
    assert message == f"MADD {_SPECIAL} (LIB67 p.18)"
    message = error(wrap("TP(Z).=SEQ", "    X = FXEXP(Y)", "END"))
    assert message == f"FXEXP {_SPECIAL} (LIB67 p.18)"


def test_special_routine_passed_is_an_error() -> None:
    message = error(
        wrap(
            "TP(Z).=SEQ",
            "    EXECUTE P(SMMPY)",
            "END",
            define=("FUNCTION P",),
        )
    )
    assert message == f"SMMPY {_SPECIAL} (LIB67 p.18)"


def test_call_is_not_a_function() -> None:
    assert error(wrap("TP(Z).=SEQ", "    EXECUTE CALL(X)", "END")) == _CALL


# ---------------------------------------------------------- Z argument


def test_z_argument_is_zero_on_the_b6_list() -> None:
    # Call 92: Z pushes the Z register's address, 0, not a <-Pn of 0.
    cs = compile67(
        wrap(
            "TP(Z).=SEQ",
            "    INTEGERS I,K",
            "    K = 7",
            "    I = MODUL(K,Z)",
            "END",
        )
    )
    ap1 = cs.programs[0].ap1
    assert " CLA+2 @Z,B6+1" in ap1
    assert "←P" not in ap1


def test_z_argument_reaches_callee() -> None:
    # The callee reads its parameter through the pushed address, 0.
    cs = compile67(
        wrap(
            "F(A,B)=A+B+1.0",
            "TP(Z).=SEQ",
            "    X = F(2.5,Z)",
            "    PRINT X",
            "END",
        )
    )
    result = run_1967(cs.programs, entry="TP")
    ok(result)
    assert_printout(result.printer, scalars(("X.", 3.5)))


# ------------------------------------------------------ sibling forms


def test_statistics_in_a_loop_do_not_leak() -> None:
    # Review Focus 3: a computed argument's <-Pn is freed on every pass.
    results = []
    for passes in (1, 300):
        _, result = run(
            "    INTEGER N",
            "    DATA A,B",
            f"    FOR N = 1,1,{passes}",
            "    X = MEAN(A+B) + CHISQ(A+B,B)",
            "    REPEAT",
            "    PRINT X",
            define=("VECTORS A,B",),
            data=vdata([1.0, 2.0]) + vdata([1.0, 2.0]),
        )
        ok(result)
        # MEAN = 3; CHISQ = (1-2)^2/2 + (2-4)^2/4 = 1.5.
        assert_printout(result.printer[-1:], scalars(("X.", 4.5)))
        results.append(result)
    once, many = results
    assert active_words(many.spirel) == active_words(once.spirel)
    for result in results:
        assert result.spirel.machine.b[6] == result.spirel.b6_start


def test_statistics_of_parameters_in_an_rseq() -> None:
    cs = compile67(
        wrap(
            "S(V,K).=RSEQ",
            "    RESULT = MEAN(V) + STNDV(V) + MODUL(K,3) + MAX(V)",
            "END",
            "TP(Z).=SEQ",
            "    INTEGER M",
            "    DATA W",
            "    M = 7",
            "    X = S(W,M)",
            "    PRINT X",
            "END",
            define=("VECTORS V,W", "INTEGER K", "FUNCTIONS S"),
        )
    )
    result = run_1967(cs.programs, entry="TP", data=vdata([1.0, 3.0]))
    ok(result)
    # 2 + 1 + 1 + 2 = 6.
    assert_printout(result.printer, ["DATA W", *scalars(("X.", 6.0))])

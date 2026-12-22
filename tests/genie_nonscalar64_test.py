"""1964 GENIE vector and matrix arithmetic: *221, *222, *223 and *231
(1964 p.21, p.55-56, p.82-83; planner's calls 67-70).
"""

from __future__ import annotations

import pytest

from r1_emulator.cpu import Halt
from r1_emulator.genie.library import Shape
from r1_emulator.genie.run import RunResult, run_1964
from r1_emulator.genie.runtime64 import format_lines
from r1_emulator.word import float_word, int_to_word

from .support.genie import active_words, assert_printout, compile64

MATRICES = "2, 2, 1.0, 2.0, 3.0, 4.0\n2, 2, 0.0, 1.0, 1.0, 0.0\n"
VECTORS = "3, 1.0, 2.0, 3.0\n3, 0.5, 0.25, 4.0\n"


def wrap(*lines: str, define: tuple[str, ...] = ()) -> str:
    """Return a definition set holding LINES."""
    head = ["    DEFINE", *(f"    {d}" for d in define)]
    return "\n".join([*head, *lines, "    DEFINE", "LEAVE", ""])


def run(
    *body: str, data: str = "", define: tuple[str, ...] = ()
) -> tuple[str, RunResult]:
    """Compile TP(DUMMY) with BODY, run it; return its AP1 and the run."""
    cs = compile64(wrap("TP(DUMMY).=SEQ", *body, "END", define=define))
    return cs.programs[0].ap1, run_1964(cs.programs, data=data)


def ok(result: RunResult) -> None:
    assert result.halt is Halt.HTR, result.detail
    assert result.detail == ""


def vector(name: str, *xs: float) -> list[str]:
    return format_lines(name, Shape.VECTOR, [[float_word(x) for x in xs]])


def matrix(name: str, rows: list[list[float]]) -> list[str]:
    words = [[float_word(x) for x in row] for row in rows]
    return format_lines(name, Shape.MATRIX, words)


def test_vector_add_and_subtract() -> None:
    ap1, result = run(
        "    DATA V,W",
        "    P = V + W",
        "    Q = V - W",
        "    PRINT P,Q",
        define=("VECTORS V,W,P,Q",),
        data=VECTORS,
    )
    ok(result)
    assert "TSR @*221" in ap1
    assert "TSR @*222" in ap1
    assert_printout(
        result.printer,
        [
            "DATA V",
            "DATA W",
            *vector("P", 1.5, 2.25, 7.0),
            *vector("Q", 0.5, 1.75, -1.0),
        ],
    )


def test_matrix_add_and_subtract() -> None:
    _, result = run(
        "    DATA A,B",
        "    C = A + B",
        "    D = A - B",
        "    PRINT C,D",
        define=("MATRICES A,B,C,D",),
        data=MATRICES,
    )
    ok(result)
    assert_printout(
        result.printer,
        [
            "DATA A",
            "DATA B",
            *matrix("C", [[1.0, 3.0], [4.0, 4.0]]),
            *matrix("D", [[1.0, 1.0], [2.0, 4.0]]),
        ],
    )


def test_matrix_products() -> None:
    _, result = run(
        "    DATA A,B",
        "    C = A * B",
        "    D = B * A",
        "    PRINT C,D",
        define=("MATRICES A,B,C,D",),
        data=MATRICES,
    )
    ok(result)
    assert_printout(
        result.printer,
        [
            "DATA A",
            "DATA B",
            *matrix("C", [[2.0, 1.0], [4.0, 3.0]]),
            *matrix("D", [[3.0, 4.0], [1.0, 2.0]]),
        ],
    )


def test_vector_times_matrix_and_matrix_times_vector() -> None:
    _, result = run(
        "    DATA A,V",
        "    W = V * A",
        "    P = A * V",
        "    PRINT W,P",
        define=("MATRIX A", "VECTORS V,W,P"),
        data="2, 2, 1.0, 2.0, 3.0, 4.0\n2, 1.0, 1.0\n",
    )
    ok(result)
    assert_printout(
        result.printer,
        [
            "DATA A",
            "DATA V",
            *vector("W", 4.0, 6.0),
            *vector("P", 3.0, 7.0),
        ],
    )


def test_integer_operand_is_not_floated_in_place() -> None:
    # Review Focus 4: *231 floats in place, so it is aimed only at U*,
    # after a *220 copy of the integer vector (planner's call 68).
    ap1, result = run(
        "    DATA K,V",
        "    W = K + V",
        "    P = V - K",
        "    PRINT K,W,P",
        define=("INTEGER VECTOR K", "VECTORS V,W,P"),
        data="3, 1, 2, 3\n3, 0.5, 0.5, 0.5\n",
    )
    ok(result)
    assert_printout(
        result.printer,
        [
            "DATA K",
            "DATA V",
            *format_lines(
                "K", Shape.VECTOR, [[int_to_word(k) for k in (1, 2, 3)]]
            ),
            *vector("W", 1.5, 2.5, 3.5),
            *vector("P", -0.5, -1.5, -2.5),
        ],
    )
    lines = [line.split(";")[0].strip() for line in ap1.splitlines()]
    floats = [k for k, line in enumerate(lines) if "@*231" in line]
    assert len(floats) == 2
    for k in floats:
        # B1 is null at the TSR (U->B1 with SETU Z): U*, never K.
        assert lines[k] == "Z TSR @*231,U->B1"
        assert lines[k - 1] == "Z TSR @*220,U->B1"
        assert lines[k - 2] == "CLA K,U->B2"


def test_nonscalar_temporaries() -> None:
    _, result = run(
        "    DATA A,B,V,W",
        "    G = (A+B)*(A-B)",
        "    C = A*B + A",
        "    H = (V+W)*V + 1.0",
        "    P = 2.0 (V+W)",
        "    PRINT G,C,H,P",
        define=("MATRICES A,B,C,G", "VECTORS V,W,P"),
        data=MATRICES + VECTORS,
    )
    ok(result)
    assert_printout(
        result.printer,
        [
            "DATA A",
            "DATA B",
            "DATA V",
            "DATA W",
            *matrix("G", [[7.0, 13.0], [12.0, 20.0]]),
            *matrix("C", [[3.0, 3.0], [7.0, 7.0]]),
            "H     +2.800000000000e+01",
            *vector("P", 3.0, 4.5, 14.0),
        ],
    )


def test_nonscalar_temporaries_do_not_leak() -> None:
    # Review Focus 3: the temporary of (A+B) is freed on every pass.
    results = []
    for passes in (1, 300):
        _, result = run(
            "    INTEGER N",  # I is 1964 vocabulary (p.7)
            "    DATA A,B",
            f"    FOR N = 1,1,{passes}",
            "    G = (A+B)*(A-B)",
            "    REPEAT",
            "    PRINT G",
            define=("MATRICES A,B,G",),
            data=MATRICES,
        )
        ok(result)
        assert result.printer[-3:] == matrix("G", [[7.0, 13.0], [12.0, 20.0]])
        results.append(result)
    once, many = results
    assert active_words(many.spirel) == active_words(once.spirel)
    for result in results:
        assert result.spirel.machine.b[6] == result.spirel.b6_start


ADDV = wrap(
    "ADDV(F,G,H).=SEQ",
    "    H = F + G",
    "END",
    "TP(DUMMY).=SEQ",
    "    EXECUTE MSPACE(A,2,2)",
    "    DATA W",
    "    EXECUTE ADDV(A,W,P)",
    "END",
    define=("VECTORS F,G,H,W,P", "MATRIX A", "FUNCTION ADDV"),
)


@pytest.mark.parametrize(
    ("body", "define", "data", "message"),
    [
        (
            ("    DATA V,W", "    P = V + W"),
            ("VECTORS V,W,P",),
            "2, 1.0, 2.0\n3, 1.0, 2.0, 3.0\n",
            "*221: vectors of lengths 2 and 3",
        ),
        (
            ("    DATA A,B", "    C = A + B"),
            ("MATRICES A,B,C",),
            "2, 2, 1.0, 2.0, 3.0, 4.0\n2, 3, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0\n",
            "*221: a 2 by 2 matrix and a 2 by 3 matrix",
        ),
        (
            ("    DATA A,B", "    C = A * B"),
            ("MATRICES A,B,C",),
            "2, 3, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0\n2, 2, 1.0, 2.0, 3.0, 4.0\n",
            "*223: a 2 by 3 matrix times a 2 by 2 matrix",
        ),
        (
            ("    DATA W", "    P = V + W"),
            ("VECTORS V,W,P",),
            "3, 1.0, 2.0, 3.0\n",
            "*221: a null vector or matrix",
        ),
        (None, (), "2, 1.0, 2.0\n", "*221: a vector and a matrix"),
    ],
)
def test_nonscalar_errors_stop_the_run(
    body: tuple[str, ...] | None,
    define: tuple[str, ...],
    data: str,
    message: str,
) -> None:
    if body is None:  # a matrix passed for a vector parameter
        cs = compile64(ADDV)
        result = run_1964(cs.programs, data=data, entry="TP")
    else:
        _, result = run(*body, define=define, data=data)
    assert result.halt is Halt.HANG
    assert result.detail == "GENIE: " + message


def test_vector_times_mismatched_matrix_stops_the_run() -> None:
    for body, message in (
        ("    P = V * A", "*223: a vector of length 3 times a 2 by 2 matrix"),
        ("    P = A * V", "*223: a 2 by 2 matrix times a vector of length 3"),
    ):
        _, result = run(
            "    DATA A,V",
            body,
            define=("MATRIX A", "VECTORS V,P"),
            data="2, 2, 1.0, 2.0, 3.0, 4.0\n3, 1.0, 2.0, 3.0\n",
        )
        assert result.halt is Halt.HANG
        assert result.detail == "GENIE: " + message


# The milestone-2 AP1 of the forms milestone 1 compiled: a named copy, a
# named vector times a scalar, and the scalar product of two named
# vectors (pasted from the Task 1 baseline's compiler).
EXISTING_FORMS_AP1 = """\
TP ORG
←BGIN -Z TRA @*136,U->R
 T7 STO ←T7ST
 CLA V,U->B2  ; line 4
 Z TSR @*220,U->B1
 CLA W,U->B1
 Z TSR @*135,U->B2
 Z LDR-> 240,R->B2
 R STO @B1
 B1 RPA,WTG B2
 CLA V,U->B2  ; line 5
 Z TSR @*220,U->B1
 LDR ←NUMB
 R TSR @*226
 CLA W,U->B1
 Z TSR @*135,U->B2
 Z LDR-> 240,R->B2
 R STO @B1
 B1 RPA,WTG B2
 CLA V,U->B1  ; line 6
 CLA W,U->B2
 TSR @*223
 STO D
END TRA @*137
 T7 TRA @PF
←T7ST OCT 0
←NUMB DEC 2.0
D OCT 0
V BCD V    A000
W BCD W    A000
 END
"""


def test_existing_forms_keep_their_code() -> None:
    cs = compile64(
        wrap(
            "TP(DUMMY).=SEQ",
            "    W = V",
            "    W = 2.0 V",
            "    D = V * W",
            "END",
            define=("VECTORS V,W",),
        )
    )
    assert cs.programs[0].ap1 == EXISTING_FORMS_AP1

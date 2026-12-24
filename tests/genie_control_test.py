"""CONTROL composes its whole SPIREL control word (planner's call 115).

1964 p.14 and LIB67 p.61 (CONTROL), p.39 (CCONTROL); the print and
punch forms of SP64 p.20-21 and SP68 p.13-16, and x = 4's recursion
through an array, SP68 p.32.
"""

from __future__ import annotations

from r1_emulator.cpu import Halt
from r1_emulator.devices import FLEX_CR
from r1_emulator.genie.run import RunResult, run_1964, run_1967
from r1_emulator.spirel import GenieSpirel1964, Spirel1968
from r1_emulator.word import float_word, int_to_word

from .support.genie import compile64, compile67

type Result = RunResult[GenieSpirel1964] | RunResult[Spirel1968]


def _wrap(*body: str, define: tuple[str, ...], arg: str) -> str:
    head = ["    DEFINE", *(f"    {d}" for d in define)]
    lines = [*head, f"TP({arg}).=SEQ", *body, "END", "    DEFINE", "LEAVE"]
    return "\n".join([*lines, ""])


def run64(*body: str, data: str = "", define: tuple[str, ...] = ()) -> Result:
    cs = compile64(_wrap(*body, define=define, arg="DUMMY"))
    return run_1964(cs.programs, data=data)


def run67(*body: str, data: str = "", define: tuple[str, ...] = ()) -> Result:
    cs = compile67(_wrap(*body, define=define, arg="Z"))
    return run_1967(cs.programs, data=data)


RUNS = {"1964": run64, "1967": run67}


def ok(result: Result) -> None:
    assert result.halt is Halt.HTR, result.detail
    assert result.detail == ""


def octal(word: int) -> str:
    return f"{word:018o}"


def decimal(*numbers: str) -> str:
    return " ".join(f"{x:>19}" for x in numbers)


def hexads(word: int) -> list[int]:
    return [word >> k & 0o77 for k in range(48, -1, -6)]


def checksum(words: list[int]) -> list[int]:
    total = 0
    for word in words:
        total += (word >> 27) + (word & (1 << 27) - 1) + 4
    return hexads(total)


VDATA = "4, 1.0, 2.0, 3.0, 4.0\n"
MDATA = "2, 3, 1, 2, 3, 4, 5, 6\n"
VECTOR = [float_word(x) for x in (1.0, 2.0, 3.0, 4.0)]


def test_scalar_decimal() -> None:
    # LIB67 p.61: CONTROL(1,+4030,0,RATE) prints the scalar in decimal,
    # its absolute address at the left in octal (SP64 p.20).
    for dialect, run in RUNS.items():
        result = run(
            "    K = 5",
            "    EXECUTE CONTROL(1,+4030,0,K)",
            define=("INTEGER K",),
        )
        ok(result)
        [line] = result.printer
        where, value = line.split()
        assert value == "+5", dialect
        assert result.spirel.machine.mem[int(where, 8)] == int_to_word(5)
        assert line == f"{where:>5} {decimal('+5')}"


def test_vector_octal_from_the_kth() -> None:
    # LIB67 p.61: CONTROL(n,+4400,k,BLOCK) prints n words of BLOCK in
    # octal from the kth; the location is relative (SP64 p.20).
    for dialect, run in RUNS.items():
        result = run(
            "    DATA V",
            "    EXECUTE CONTROL(2,+4400,3,V)",
            "    EXECUTE CONTROL(0,+4400,0,V)",
            data=VDATA,
            define=("VECTOR V",),
        )
        ok(result)
        assert result.printer == [
            "DATA V",
            f"    3 {octal(VECTOR[2])} {octal(VECTOR[3])}",
            f"    1 {' '.join(octal(w) for w in VECTOR)}",
        ], dialect


def test_matrix_decimal_through_the_rows() -> None:
    # SP68 p.32: x = 4 on a matrix applies the word to its first N rows
    # (0: all), each with N' = R words (0: all) from its first.
    for dialect, run in RUNS.items():
        result = run(
            "    DATA M",
            "    EXECUTE CONTROL(0,+4430,0,M)",
            "    EXECUTE CONTROL(1,+4430,2,M)",
            data=MDATA,
            define=("INTEGER MATRIX M",),
        )
        ok(result)
        assert result.printer == [
            "DATA M",
            f"    1 {decimal('+1', '+2', '+3')}",
            f"    1 {decimal('+4', '+5', '+6')}",
            f"    1 {decimal('+1', '+2')}",
        ], dialect


def test_hexad_print_of_a_label() -> None:
    # 1964 p.36's example, the form milestone 2 did.
    result = run64(
        "    EXECUTE CONTROL(2,+4010,0,MESS1)",
        "    CC = #END",
        "MESS1 BCD TEMPUS FUGIT",
    )
    ok(result)
    assert result.printer == ["TEMPUS FUGIT"]


def _vector_tape(at: int, *, monitor: bool) -> list[int]:
    read = 4 << 39 | 0o0240 << 27 | at
    head = [FLEX_CR, *(int(d) for d in octal(read))] if monitor else []
    body = [f for w in VECTOR for f in [*hexads(w), 4]]
    return [*head, FLEX_CR, *body, *checksum(VECTOR)]


def test_punch_array_with_tag_and_checksum() -> None:
    # LIB67 p.61: CONTROL(0,+5440,0,DATA) punches all of DATA in hexad
    # with tag and checksum; monitoring (SL14 off in 1964, z even in
    # 1967) puts the read control word first (reconstruction
    # control-punch-form).
    for dialect, run in RUNS.items():
        result = run(
            "    DATA V",
            "    EXECUTE CONTROL(0,+5440,0,V)",
            data=VDATA,
            define=("VECTOR V",),
        )
        ok(result)
        at = int("".join(str(d) for d in result.punch[1:19]), 8) & 0o77777
        assert result.spirel.block(at)[1] == 4, dialect
        assert result.punch == _vector_tape(at, monitor=True), dialect
        assert "control-punch-form" in result.reconstructions
    quiet = {
        "1964": run64(
            "        SLN     +00002",
            "    DATA V",
            "    EXECUTE CONTROL(0,+5440,0,V)",
            data=VDATA,
            define=("VECTOR V",),
        ),
        "1967": run67(
            "    DATA V",
            "    EXECUTE CONTROL(0,+5441,0,V)",
            data=VDATA,
            define=("VECTOR V",),
        ),
    }
    for dialect, result in quiet.items():
        ok(result)
        assert result.punch == _vector_tape(0, monitor=False), dialect


def test_punch_matrix_and_scalar() -> None:
    for dialect, run in RUNS.items():
        result = run(
            "    K = 7",
            "    DATA M",
            "    EXECUTE CONTROL(0,+5440,0,M)",
            "    EXECUTE CONTROL(1,+5040,0,K)",
            data=MDATA,
            define=("INTEGER K", "INTEGER MATRIX M"),
        )
        ok(result)
        tape = result.punch
        matrix = int("".join(str(d) for d in tape[1:19]), 8)
        assert matrix >> 15 == 2 << 24 | 0o0440 << 12 | 3, dialect
        words = [int_to_word(k) for k in range(1, 7)]
        n = 19 + 1 + 60 + 9
        assert tape[19:n] == [
            FLEX_CR,
            *(f for w in words for f in [*hexads(w), 4]),
            *checksum(words),
        ], dialect
        scalar = int("".join(str(d) for d in tape[n + 1 : n + 19]), 8)
        assert scalar >> 15 == 1 << 24 | 0o0040 << 12, dialect
        assert result.spirel.machine.mem[scalar & 0o77777] == int_to_word(7)


def test_complex_control_each_part() -> None:
    # LIB67 p.39: CCONTROL, and CONTROL of a complex name, do the real
    # part, then the imaginary part.
    result = run67(
        "    G = 1.0 +/ 2.0",
        "    DATA X,Y",
        "    H = X +/ Y",
        "    EXECUTE CONTROL(1,+4032,0,G)",
        "    EXECUTE CCONTROL(0,+4432,0,H)",
        data="2, 1.0, 2.0\n2, 3.0, 4.0\n",
        define=("COMPLEX G", "COMPLEX VECTOR H", "VECTORS X,Y"),
    )
    ok(result)
    floats = [f"{x:+.12e}" for x in (1.0, 2.0, 3.0, 4.0)]
    assert result.printer[-4:] == [
        decimal(floats[0]),
        decimal(floats[1]),
        decimal(floats[0], floats[1]),
        decimal(floats[2], floats[3]),
    ]


def test_control_in_a_loop_does_not_leak() -> None:
    # Review Focus 3: 300 passes drop CONTROL's parameters each time,
    # and 1967's error line goes on, also dropping them.
    for dialect, run in RUNS.items():
        result = run(
            "    INTEGERS K,N",
            "    FOR N = 1,1,300",
            "    K = N",
            "    EXECUTE CONTROL(N-N+1,+4030,0,K)",
            "    REPEAT",
        )
        ok(result)
        assert len(result.printer) == 300, dialect
        assert result.printer[-1].split()[1] == "+300"
        assert result.spirel.machine.b[6] == result.spirel.b6_start
    result = run67(
        "    INTEGERS K,N",
        "    FOR N = 1,1,300",
        "    EXECUTE CONTROL(0,+4030,0,K)",
        "    REPEAT",
    )
    ok(result)
    assert result.printer == ["ERROR IN CONTROL PARAMETERS"] * 300
    assert result.spirel.machine.b[6] == result.spirel.b6_start


def test_bad_forms() -> None:
    # LIB67 p.61: a scalar's N is 1 and x 0, a non-scalar's x 4.  F is
    # only an address, so a 1967 run checks x and that x = 0 has an N,
    # and prints the library's error line and goes on (LIB67 p.4-5).
    # 1964 has no such rule (1964 p.14; user's ruling, 2026-12-23): x = 0
    # with N = 0 does nothing, and x = 1, which the stand-in does not do,
    # stops the run.
    for word in ("CONTROL(0,+4030,0,K)", "CONTROL(1,+4130,0,K)"):
        result = run67(
            "    K = 5",
            f"    EXECUTE {word}",
            "    PRINT K",
            define=("INTEGER K",),
        )
        ok(result)
        assert result.printer == ["ERROR IN CONTROL PARAMETERS", "K     +5"]
    result = run64(
        "    K = 5", "    EXECUTE CONTROL(0,+4030,0,K)", "    PRINT K"
    )
    ok(result)
    assert result.printer == ["K     +5"]
    result = run64("    K = 5", "    EXECUTE CONTROL(1,+4130,0,K)")
    assert result.halt is Halt.HANG
    assert result.detail.startswith(
        "GENIE: XCWD: the stand-in does not do control word 000014130000"
    )
    assert result.printer == []
    result = run67(
        "    G = 1.0 +/ 2.0",
        "    EXECUTE CCONTROL(0,+4010,0,G)",
        define=("COMPLEX G",),
    )
    ok(result)
    assert result.printer == ["ERROR IN CCONTROL PARAMETERS"]
    # A form the stand-in does not do (octal with tag, y = 5) stops the
    # run in both dialects.
    for run in RUNS.values():
        result = run("    K = 5", "    EXECUTE CONTROL(1,+4050,0,K)")
        assert result.halt is Halt.HANG
        assert result.detail == (
            "GENIE: XCWD: the stand-in does not do control word "
            f"{1 << 39 | 0o4050 << 27 | int(result.detail[-5:], 8):018o}"
        )

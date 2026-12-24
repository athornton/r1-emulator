"""``LET #NAME=+n`` is range-checked (planner's call 120, the user's
ruling of 2026-12-23): n past 77777, or n+1 for a complex name, whose
ditto is at n+1, is a compile error naming the address.  Nothing below
the top is refused, since no page sets a lower bound.

Five octal digits are an operation code (planner's call 16), so an
address of 10000 or more is written with six digits: ``+077777``; five
digits for a declared name get a comment (user's ruling, 2026-12-24).
"""

from __future__ import annotations

import pytest

from r1_emulator.cpu import FT, SPECIAL_BASE, TT, Halt
from r1_emulator.genie import GenieError
from r1_emulator.genie.run import run_1967
from r1_emulator.word import float_word

from .support.genie import compile64, compile67


def _set(*lines: str) -> str:
    return "\n".join([*lines, "    DEFINE", "LEAVE", ""])


def _vector_set(dialect: int, *, at: str, in_program: bool) -> str:
    """Return a set fixing V's codeword at AT, in its DEFINE or in TP."""
    head = "TP(Z).=SEQ" if dialect == 1967 else "TP(DUMMY).=SEQ"
    let = f"    LET #V=+{at}"
    return _set(
        "    DEFINE",
        "    VECTORS V,W",
        *([] if in_program else [let]),
        head,
        *([let] if in_program else []),
        "    W = V+V",
        "END",
    )


def _compile(dialect: int, text: str) -> None:
    (compile67 if dialect == 1967 else compile64)(text)


BOTH = pytest.mark.parametrize("dialect", [1964, 1967])
LEVELS = pytest.mark.parametrize("in_program", [False, True])


@BOTH
@LEVELS
def test_an_address_past_77777_is_refused(
    dialect: int, *, in_program: bool
) -> None:
    page = "1964 p.15" if dialect == 1964 else "1967 p.18-19"
    with pytest.raises(GenieError) as err:
        _compile(
            dialect, _vector_set(dialect, at="100000", in_program=in_program)
        )
    assert str(err.value) == (
        f"line {4 if in_program else 3}: LET #V: address 100000 is past "
        f"77777, the last address ({page})"
    )


@BOTH
@LEVELS
def test_a_codeword_at_77777_is_accepted(
    dialect: int, *, in_program: bool
) -> None:
    _compile(dialect, _vector_set(dialect, at="077777", in_program=in_program))


def test_a_1967_scalar_past_77777_is_refused() -> None:
    with pytest.raises(GenieError, match=r"LET #AA: address 100000 is past"):
        compile67(
            _set(
                "    DEFINE",
                "    REAL AA",
                "    LET #AA=+100000",
                "TP(Z).=SEQ",
                "    AA = 2.0",
                "END",
            )
        )


def _complex(at: str, *, in_program: bool) -> str:
    let = f"    LET #G=+{at}"
    return _set(
        "    DEFINE",
        "    COMPLEX G",
        *([] if in_program else [let]),
        "TP(Z).=SEQ",
        *([let] if in_program else []),
        "    G = 1.0+/2.0",
        "END",
    )


@LEVELS
def test_a_complex_name_at_77777_is_refused(*, in_program: bool) -> None:
    # Ditto, the imaginary part, would be at 100000.
    with pytest.raises(GenieError) as err:
        compile67(_complex("077777", in_program=in_program))
    assert str(err.value) == (
        f"line {4 if in_program else 3}: LET #G: address 77777 is too high "
        "for a complex name: ditto, its imaginary part, would be at 100000, "
        "past 77777, the last address (1967 p.18-19)"
    )


@LEVELS
def test_a_complex_vector_at_77777_is_refused(*, in_program: bool) -> None:
    # A complex vector's ditto codeword is at n+1 too.
    let = "    LET #V=+077777"
    with pytest.raises(GenieError, match=r"too high for a complex name"):
        compile67(
            _set(
                "    DEFINE",
                "    COMPLEX VECTORS V,W",
                *([] if in_program else [let]),
                "TP(Z).=SEQ",
                *([let] if in_program else []),
                "    W = V+V",
                "END",
            )
        )


def test_a_complex_function_at_77777_is_accepted() -> None:
    # A complex function has one reference word (1967 p.91).
    compile67(
        _set(
            "    DEFINE",
            "    COMPLEX FUNCTION G",
            "    LET #G=+077777",
            "TP(Z).=SEQ",
            "    X = 1.0",
            "END",
        )
    )


def _low(x: float) -> int:
    """Return the 15 bits of X's word that a special register keeps."""
    return float_word(x) & 0o77777


@LEVELS
def test_a_complex_name_at_77776_runs(*, in_program: bool) -> None:
    # 77776 and 77777 are TT and FT, 15-bit registers: the store keeps
    # each part's low 15 bits, as the machine does.
    cs = compile67(
        _set(
            "    DEFINE",
            "    COMPLEX G",
            *([] if in_program else ["    LET #G=+077776"]),
            "TP(Z).=SEQ",
            *(["    LET #G=+077776"] if in_program else []),
            "    G = 0.1+/0.3",
            "END",
        )
    )
    result = run_1967(cs.programs, entry="TP")
    assert result.halt is Halt.HTR, result.detail
    special = result.spirel.machine.special
    assert special[TT - SPECIAL_BASE] == _low(0.1)
    assert special[FT - SPECIAL_BASE] == _low(0.3)


def test_a_real_scalar_at_77777_runs() -> None:
    # FT keeps the low 15 bits of the stored word.
    cs = compile67(
        _set(
            "    DEFINE",
            "    REAL AA",
            "    LET #AA=+077777",
            "TP(Z).=SEQ",
            "    AA = 0.1",
            "END",
        )
    )
    result = run_1967(cs.programs, entry="TP")
    assert result.halt is Halt.HTR, result.detail
    assert result.spirel.machine.special[FT - SPECIAL_BASE] == _low(0.1)


def test_an_integer_scalar_at_77777_runs() -> None:
    # A 1967 external scalar may be fixed at 77777 (1967 p.19), FT: a
    # small integer fits its 15 bits and reads back.
    cs = compile67(
        _set(
            "    DEFINE",
            "    INTEGERS KK,J",
            "    LET #KK=+077777",
            "TP(Z).=SEQ",
            "    KK = 5",
            "    J = KK+1",
            "    PRINT J",
            "END",
        )
    )
    result = run_1967(cs.programs, entry="TP")
    assert result.halt is Halt.HTR, result.detail
    assert result.printer == ["J     +6"]
    assert result.spirel.machine.special[FT - SPECIAL_BASE] == 5


@pytest.mark.parametrize("dialect", [1964, 1967])
@pytest.mark.parametrize("in_program", [False, True])
def test_five_digits_for_a_declared_name_get_a_comment(
    dialect: int, *, in_program: bool
) -> None:
    # Five digits are an operation code (call 16), so V stays the vector
    # it is declared; the compiler says so and goes on (user's ruling,
    # 2026-12-24).
    compile_ = compile64 if dialect == 1964 else compile67
    cs = compile_(_vector_set(dialect, at="12345", in_program=in_program))
    page = "1964 p.15-16" if dialect == 1964 else "1967 p.18-19"
    assert len(cs.comments) == 1
    assert cs.comments[0].endswith(
        f"LET #V=+12345 defines an operation code, five digits ({page}), "
        "not an address for the declared V; an address is written +012345"
    )
    # Six digits fix the address, with no comment; an undeclared name
    # takes five digits as the operation code it is, with none either.
    assert (
        compile_(
            _vector_set(dialect, at="012345", in_program=in_program)
        ).comments
        == []
    )
    head = "TP(Z).=SEQ" if dialect == 1967 else "TP(DUMMY).=SEQ"
    opcode = _set("    DEFINE", "    LET #XYZ=+12345", head, "END")
    assert compile_(opcode).comments == []

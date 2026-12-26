"""Python stand-ins for the 1967 GENIE library, registered by name.

The 1967 library routines are documented in the library manual (LIB67)
but no listing of them survives.  The ones the 1967 examples need are
written here in Python from what LIB67 and the GENIE manual say of
them, and registered in `STAND_INS_67` by their Symbol Table name (AP1
spelling).  `install67` enters each in a `Spirel1968`'s ST and VT, as
the library was (LIB67 p.3, p.20; planner's call 29), and names it in
``stand_ins_named``.  None of this is the original code.

Conventions (LIB67 p.17-19, p.164):

- A function is called ``TSR *NAME`` with its argument in T7, and
  returns through PF with its result in U and T7.  SIN and COS also
  leave the other function in R, and SINH leaves COSH there (LIB67
  p.63, p.144, p.145; planner's call 24).
- FXEXP and FLEXP take the base in U and the power in R (LIB67 p.89,
  p.92; planner's call 40).
- CONTROL takes its four arguments on the B6-list (LIB67 p.61), as
  1964's did.
- ←INOU is entered by ``TRA`` with the operation in B1, then a
  parameter word per item and a null word, and returns after the null
  word (LIB67 p.164; planner's calls 8 and 30).
- A library error does not stop the run: the routine gives the result
  LIB67's tables give (LIB67 p.4-5 and each routine's page) and prints
  ``ERROR IN NAME ARGUMENT x`` (planner's call 32; ←ERPR's text is
  lost).  What the manual does not cover, such as a result too large
  for a word, stops the run as in 1964 (planner's call 13).
"""

from __future__ import annotations

import functools
import math
import weakref
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ..asm import printer_char
from ..cpu import SL, Halt, Machine
from ..devices import flex_frames
from ..sample import BLANK, key_hexad
from ..scope import PLOT_COLUMNS, PLOT_LINES, Scope, character
from ..spirel import DITTO_BITS
from ..word import float_value, int_to_word, mant_to_int
from .accept67 import accept
from .analyse import FALSE_WORD, TRUE_WORD
from .blocks import punch_program, read_program
from .complexes import (
    cadd,
    ccexp,
    ccol,
    cdiv,
    cfexp,
    cleng,
    cmadd,
    cmcon,
    cmcpy,
    cmmpy,
    cmpy,
    cmspa,
    cmsub,
    crow,
    csmdv,
    csmmp,
    csub,
    cvspa,
    cxexp,
    mcmpl,
    mod,
)
from .complexlib import (
    INVERSE_BRANCHES,
    RULES,
    cartesian,
    cdet,
    cinv,
    csoln,
    ctran,
    elementary,
    map_matrix,
    map_scalar,
    part_matrix,
    polar,
    real_part,
)
from .control import ccontrol, control67
from .forms import (
    atake,
    catake,
    cmtake,
    mindex,
    minsert,
    mpatch,
    mtake,
    standard,
    ttake,
)
from .library import Shape
from .matrices import (
    col,
    convl,
    crcor,
    det,
    diag,
    error_line,
    inv,
    length,
    madd,
    mcopy,
    mflt,
    mmpy,
    mpowe,
    mspace,
    msub,
    ortho,
    smdiv,
    smmpy,
    soln,
    tran,
    vrev,
    vspace,
)
from .plot import plot
from .reconstruction import used
from .runtime import (
    INTEGER_RANGE,
    NAME_BITS,
    SL14,
    STAR,
    Operand,
    data_array,
    decimal_word,
    decode_parameter,
    dimensions,
    fail,
    format_lines,
    format_number,
    number,
    punch_array,
    punch_scalar,
    read_array,
    read_decimal,
    read_scalar,
    result,
    result_word,
    rows,
)
from .scribe import prescribe, scribe
from .statistics import chisq, max_, mean, min_, modul, qconf, randm, stndv
from .transforms import fft_routine, fftc, ftran, itran, rtran_routine

if TYPE_CHECKING:
    from collections.abc import Sequence

    from ..spirel import Spirel1968

__all__ = [
    "STAND_INS_67",
    "NamedStandIn",
    "format_print_1967",
    "install67",
]

_INTEGER_LIMIT = 1 << 14  # DATA integers, 1967 p.38
_EXPONENTS = "*"  # DATA exponents, 1967 p.38 (planner's call 56)
_LIMIT_170 = 170.0  # EXP, SINH, COSH, TANH (LIB67 p.4)
_TRIG_LIMIT = float(1 << 47)  # SIN, COS, TAN (LIB67 p.144, p.151)
_FIX_LIMIT = 16383.5  # LIB67 p.88

# (B1) for ←INOU (LIB67 p.164; planner's call 30), and 14 for DATA of a
# matrix, our extension (call 30).
_DPUNCH, _READ, _PRINT, _PUNCH, _DATA = 0, 1, 2, 3, 4
_INPUT, _OUTPUT, _DISPLAY, _ACCEPT = 5, 6, 7, 0o10
# RECONSTRUCTION inou-matrix-op: how ←INOU is told that DATA, INPUT or
# OUTPUT names a matrix. Evidence: LIB67 p.164 gives the operations in
# (B1) as 0-7 and 10 octal, DPUNCH to ACCEPT, and says only that each
# parameter word holds "name in BCD and addressing information"; the
# parameter word (planner's call 8) has no room for a shape, a null
# codeword does not tell a matrix, and DATA of a matrix reads two
# dimensions (1967 p.39) where a vector's reads one. Ours: a declared
# matrix's DATA, INPUT and OUTPUT are calls of their own, with (B1) = 14,
# 15 and 16 octal (planner's call 30).
_DATA_MATRICES, _INPUT_MATRICES, _OUTPUT_MATRICES = 0o14, 0o15, 0o16
# PUNCH and READ of a function's program block, our extension in call
# 30's manner (planner's call 78; reconstruction function-punch).
_PUNCH_PROGRAM, _READ_PROGRAM = 0o17, 0o20
_RECONSTRUCTED = {  # what an operation's run uses (planner's call 114)
    _PRINT: "print-layout-1967",
    _DISPLAY: "display-layout",
    _DATA_MATRICES: "inou-matrix-op",
    _INPUT_MATRICES: "inou-matrix-op",
    _OUTPUT_MATRICES: "inou-matrix-op",
}
_USERS = {  # INPUT and OUTPUT: op -> T7's shape (LIB67 p.95; call 48)
    _INPUT: 2,
    _OUTPUT: 2,
    _INPUT_MATRICES: 4,
    _OUTPUT_MATRICES: 4,
}
_SHAPE_SHIFT = 18  # T7 bits 34-36 (LIB67 p.95)
_VERBS = {
    _DPUNCH: "DPUNCH",
    _READ: "READ",
    _PRINT: "PRINT",
    _PUNCH: "PUNCH",
    _DATA: "DATA",
    _INPUT: "INPUT",
    _OUTPUT: "OUTPUT",
    _DISPLAY: "DISPLAY",
    _ACCEPT: "ACCEPT",
    _DATA_MATRICES: "DATA",
    _INPUT_MATRICES: "INPUT",
    _OUTPUT_MATRICES: "OUTPUT",
    _PUNCH_PROGRAM: "PUNCH",
    _READ_PROGRAM: "READ",
}
_DITTO = DITTO_BITS & NAME_BITS
"""A complex item's second parameter word's name (`complex67.io_words`;
reconstruction complex-data)."""
_LIBRARY_CONSTANTS = ("LINCT", "PAGCT")  # LIB67 p.16 (planner's call 29)
# The complex accumulators, each a name and its ditto (LIB67 p.16; 1967
# p.80, p.87; planner's call 95): CMPLX a scalar pair, CSTAR two codewords.
_LIBRARY_PAIRS = ("CMPLX", "CSTAR")


@dataclass(frozen=True)
class NamedStandIn:
    """A 1967 library routine provided in Python, entered in ST by name."""

    name: str  # ST name, AP1 spelling, e.g. "SQR", "←INOU"
    routine: Callable[[Spirel1968, Machine], None]
    source: str  # e.g. "LIB67 p.149"
    registers: str  # one line for docs/genie/stand-ins.md
    reconstruction: str | None = None
    """The id of the reconstruction the routine is as a whole, if it is
    one (planner's call 114); running it records the id.
    """

    def run(self, s: Spirel1968, m: Machine) -> None:
        """Run the routine on S, recording its reconstruction if any."""
        if self.reconstruction is not None:
            used(s, self.reconstruction)
        self.routine(s, m)


# ------------------------------------------------ elementary functions

# Each returns (result, error): the result LIB67 gives, and whether it
# prints the error line.  x is the argument as a float.
_Rule = Callable[[float], tuple[float, bool]]


def _sqr(x: float) -> tuple[float, bool]:
    return (0.0, True) if x < 0 else (math.sqrt(x), False)


def _exp(x: float) -> tuple[float, bool]:
    # "if argument < -170.0, gives result = 0; if argument > 170.0, gives
    # result for argument = 170.0 and prints error message" (LIB67 p.4):
    # the message is only for the second.
    if x < -_LIMIT_170:
        return 0.0, False
    if x > _LIMIT_170:
        return math.exp(_LIMIT_170), True
    return math.exp(x), False


def _log(x: float) -> tuple[float, bool]:
    return (x, True) if x <= 0 else (math.log(x), False)


def _log10(x: float) -> tuple[float, bool]:
    return (0.0, True) if x <= 0 else (math.log10(x), False)


def _sin(x: float) -> tuple[float, bool]:
    return (0.0, True) if abs(x) >= _TRIG_LIMIT else (math.sin(x), False)


def _cos(x: float) -> tuple[float, bool]:
    return (0.0, True) if abs(x) >= _TRIG_LIMIT else (math.cos(x), False)


def _tan(x: float) -> tuple[float, bool]:
    # LIB67 p.151: |A| >= 2^47, or a multiple of pi/2, gives 0 and the
    # error; cos x is never exactly 0 for a float x but is tested anyway.
    if abs(x) >= _TRIG_LIMIT or math.cos(x) == 0:
        return 0.0, True
    return math.tan(x), False


def _cot(x: float) -> tuple[float, bool]:
    # LIB67 p.65: a multiple of pi gives 0 and the error; sin x is 0 only
    # at x = 0 for a float x.
    if math.sin(x) == 0:
        return 0.0, True
    return math.cos(x) / math.sin(x), False


def _asin(x: float) -> tuple[float, bool]:
    return (0.0, True) if abs(x) > 1 else (math.asin(x), False)


def _atan(x: float) -> tuple[float, bool]:
    return math.atan(x), False


def _sinh(x: float) -> tuple[float, bool]:
    if abs(x) > _LIMIT_170:
        return math.copysign(math.sinh(_LIMIT_170), x), True
    return math.sinh(x), False


def _cosh(x: float) -> tuple[float, bool]:
    if abs(x) > _LIMIT_170:
        return math.cosh(_LIMIT_170), True
    return math.cosh(x), False


def _tanh(x: float) -> tuple[float, bool]:
    # LIB67 p.4: beyond 170.0 |result| = 1.0, with no error message.
    if abs(x) > _LIMIT_170:
        return math.copysign(1.0, x), False
    return math.tanh(x), False


def _asinh(x: float) -> tuple[float, bool]:
    return math.asinh(x), False


def _acosh(x: float) -> tuple[float, bool]:
    return (0.0, True) if x < 1 else (math.acosh(x), False)


def _atanh(x: float) -> tuple[float, bool]:
    return (0.0, True) if abs(x) >= 1 else (math.atanh(x), False)


def _gamma(x: float) -> tuple[float, bool]:
    # LIB67 p.5: -27.0 < x < 55.0 and x not a negative integer; 0, where
    # gamma has a pole, is taken as one too (our reading).
    if not -27.0 < x < 55.0 or (x <= 0 and x.is_integer()):
        return 0.0, True
    return math.gamma(x), False


def _lgamma(x: float) -> tuple[float, bool]:
    # LIB67 p.5: x >= 0; at 0, where log gamma is infinite, the error too
    # (our reading).
    if x <= 0:
        return 0.0, True
    return math.lgamma(x), False


def _elementary(
    name: str, rule: _Rule, other: _Rule | None = None
) -> Callable[[Spirel1968, Machine], None]:
    """Return the stand-in of an elementary function NAME.

    The argument is in T7 (an integer is taken at its value); the result
    goes to U and T7, and OTHER's to R (SIN, COS, SINH).  An argument
    outside the domain gets RULE's result and the error line.
    """

    def routine(s: Spirel1968, m: Machine) -> None:
        argument = m.a[7]
        x = float(number(argument))
        value, error = rule(x)
        if error:
            error_line(m, name, f"ARGUMENT {format_number(argument)}")
        word = result_word(m, name, value)
        if word is None:
            return
        if other is not None:
            r = 0 if error else result_word(m, name, other(x)[0])
            if r is None:
                return
            m.r = r
        result(m, word)

    return routine


# ------------------------------------------ conversions, tests, powers


def _fix(s: Spirel1968, m: Machine) -> None:
    """FIX: the integer closest to T7, halves rounded up in absolute value
    (LIB67 p.88; planner's call 62); |x| >= 16383.5 gives 0 and the
    error line.

    RECONSTRUCTION fix-1967-range: how 1967's FIX rounds, and what its
    range error gives. Evidence: LIB67 p.88: "result is integer closest
    to A, rounded up in absolute value"; "If |A| >= 16383.5, FIX gives
    result = 0 and prints error message"; A is a floating point scalar.
    Ours: "rounded up in absolute value" is read as the rule for halves,
    which go away from zero, as 1964's FIX does here; an argument of
    16383.5 or more in size gives the integer 0 and the error line of
    reconstruction library-error-line; an integer argument is taken at
    its value.
    """
    used(s, "fix-1967-range")
    argument = m.a[7]
    x = float(number(argument))
    if abs(x) >= _FIX_LIMIT:
        error_line(m, "FIX", f"ARGUMENT {format_number(argument)}")
        result(m, int_to_word(0))
        return
    n = math.floor(abs(x) + 0.5)
    result(m, int_to_word(-n if x < 0 else n))


def _float(s: Spirel1968, m: Machine) -> None:
    """FLOAT: an integer's floating equivalent; a float is kept (LIB67
    p.90).
    """
    argument = m.a[7]
    if argument >> 48 != 0:
        result(m, argument)
        return
    word = result_word(m, "FLOAT", float(mant_to_int(argument)))
    if word is not None:
        result(m, word)


def _parity(
    name: str, page: str, *, even: bool
) -> Callable[[Spirel1968, Machine], None]:
    """EVEN and ODD: TRUE (-0) or FALSE (-1) for the integer in T7 (LIB67
    p.83, p.126).  LIB67 does not say what a float gives; it stops the
    run, as 1964's EVEN did.
    """

    def routine(s: Spirel1968, m: Machine) -> None:
        word = m.a[7]
        if word >> 48 != 0:
            fail(m, f"{name} of a number that is not an integer ({page})")
            return
        is_even = mant_to_int(word) % 2 == 0
        result(m, TRUE_WORD if is_even == even else FALSE_WORD)

    return routine


def _fxexp(s: Spirel1968, m: Machine) -> None:
    """FXEXP: (U) to the integer power (R), of (U)'s type (LIB67 p.92).

    An integer base with a negative power gives 0 when |base| > 1, and 1
    or -1 for a base of 1 or -1 (1967 p.25; planner's call 40).  A zero
    base with a power <= 0 gives 0 and the error line.  A result too
    large for a word stops the run.
    """
    base_word, power = m.a[1], mant_to_int(m.a[2])
    base = number(base_word)
    if base == 0 and power <= 0:
        error_line(m, "FXEXP", f"ARGUMENT {format_number(base_word)}")
        result(m, 0)
        return
    if isinstance(base, float):
        try:
            value = base**power
        except OverflowError:
            value = math.inf
        word = result_word(m, "FXEXP", value)
        if word is not None:
            result(m, word)
        return
    if power < 0:
        n = 0 if abs(base) > 1 else base ** (-power)
    elif abs(base) > 1 and power >= 47:
        n = INTEGER_RANGE  # too large; not computed
    else:
        n = base**power
    if abs(n) >= INTEGER_RANGE:
        fail(m, "FXEXP: the result is too large")
        return
    result(m, int_to_word(n))


def _flexp(s: Spirel1968, m: Machine) -> None:
    """FLEXP: the float (U) to the float power (R), by LOG and EXP (LIB67
    p.89); (U) <= 0 gives 0 and the error line.
    """
    base_word = m.a[1]
    base, power = float(number(base_word)), float(number(m.a[2]))
    if base <= 0:
        error_line(m, "FLEXP", f"ARGUMENT {format_number(base_word)}")
        result(m, 0)
        return
    try:
        value = math.exp(power * math.log(base))
    except OverflowError:
        value = math.inf
    word = result_word(m, "FLEXP", value)
    if word is not None:
        result(m, word)


# --------------------------------------------------------------- PRINT


def format_print_1967(
    items: Sequence[tuple[str, Shape, Sequence[Sequence[int]] | None]],
) -> list[str]:
    """Return the printer lines of a 1967 PRINT (planner's call 31).

    ITEMS are (name, shape, rows) as `runtime.format_lines` takes them.
    Scalars print four to a line (1967 p.39), each field
    ``f"{name:<6}{format_number(w):<19}"``, the fields joined by two
    spaces and the line right-stripped.  A vector or matrix breaks the
    run of scalars and prints as in 1964 GENIE (planner's call 9).

    RECONSTRUCTION print-layout-1967: the lines PRINT makes in 1967
    GENIE. Evidence: 1967 p.39: PRINT labels each item by its name;
    "Scalars are printed four per line. Vectors are printed five
    elements per line, the leading element index in octal at the left
    of each line. Matrices are printed by row, five elements per line,
    the leading column index in octal at the left of each line"; no
    printout survives. Ours: each scalar is a field of its name in six
    columns and its number in 19, as the 1964 layout prints them
    (reconstruction print-layout-1964), four fields to a line joined by
    two spaces, the line right-stripped; a vector or matrix ends the
    line of scalars and prints as in 1964, a matrix's lines led by
    ``i,j`` in octal, read as holding p.39's leading column index; names
    in their AP1 spelling.  ←INOU records the id when it runs a PRINT,
    so that this stays a pure function.
    """
    lines: list[str] = []
    fields: list[str] = []

    def flush() -> None:
        lines.extend(
            "  ".join(fields[k : k + 4]).rstrip()
            for k in range(0, len(fields), 4)
        )
        fields.clear()

    for name, shape, words in items:
        if shape is Shape.SCALAR:
            if words is None:
                msg = "a scalar has a value"
                raise ValueError(msg)
            fields.append(f"{name:<6}{format_number(words[0][0]):<19}")
            continue
        flush()
        lines.extend(format_lines(name, shape, words))
    flush()
    return lines


# ------------------------------------------------------------- ←INOU


@dataclass
class _Inou:
    """What ←INOU keeps of a Spirel1968 while a user's INPUT or OUTPUT
    program runs: where it returns to, and the operations it interrupted.
    """

    resume: int
    pending: list[tuple[int, int, int]] = field(default_factory=list)


_INOU: weakref.WeakKeyDictionary[Spirel1968, _Inou] = (
    weakref.WeakKeyDictionary()
)


def _inou(s: Spirel1968, m: Machine) -> None:
    """←INOU: the I/O program (LIB67 p.164; planner's call 30).

    (B1) is 0 DPUNCH, 1 READ, 2 PRINT, 3 PUNCH, 4 DATA, 5 INPUT, 6
    OUTPUT, 7 DISPLAY, 10 ACCEPT, 14, 15 and 16 DATA, INPUT and OUTPUT of
    matrices (our extension, call 30), or 17 and 20 PUNCH and READ of a
    function's program block (`blocks`; call 78); the parameter words
    follow the TRA (P2), and it returns after the null word.

    DATA, READ, PUNCH and DPUNCH of a vector or matrix (1967 p.38-41):
    DATA reads ``n`` and the elements, or ``m, n`` and the rows, and READ
    a block PUNCH wrote (SP68's tagged form, control word ``02yz`` or
    ``04yz`` with y = 4, SP68 p.20-21), each making it anew through STEX;
    DPUNCH punches what DATA reads (planner's call 51).  PUNCH or DPUNCH
    of a null vector or matrix stops the run (the manual is silent).

    A complex item is two parameter words, the second named ditto
    (``←←←←←``; `complex67.Complex1967.io_words`), and each is an item as
    any other: PRINT's two fields or blocks (planner's call 100), and
    for the other verbs reconstruction complex-data (call 99).
    """
    op = m.b[1]
    if op in _RECONSTRUCTED:
        used(s, _RECONSTRUCTED[op])
    if op not in _VERBS:
        fail(m, f"←INOU: operation {op:o} unknown (LIB67 p.164)")
        return
    if op in (_PUNCH_PROGRAM, _READ_PROGRAM):
        _programs(s, m, op, m.special[4])
        return
    if op == _DISPLAY:
        _display(s, m, m.special[4])
        return
    if op == _ACCEPT:
        accept(s, m, m.special[4], number=_accept_number)
        return
    _inou_from(s, m, op, m.special[4])  # P2: the word after the TRA


def _inou_from(s: Spirel1968, m: Machine, op: int, at: int) -> None:
    """Do operation OP on the parameter words from AT on, then return.

    DATA and READ of a vector or matrix make it anew through STEX, and go
    on with the next word when STEX has returned.
    """
    printed: list[tuple[str, Shape, Sequence[Sequence[int]] | None]] = []
    while (word := m.mem[at]) != 0:
        operand = decode_parameter(m, at)
        at += 1
        name_bits = word & NAME_BITS
        if name_bits == _DITTO and op != _PRINT:
            used(s, "complex-data")  # reconstruction complex-data (call 99)
        if op in _USERS:
            if operand.kind == "scalar" and op not in (_INPUT, _OUTPUT):
                what = f"{_VERBS[op]} {operand.name}"
                fail(m, f"{what}: a scalar in a list of matrices")
                return
            shape = 0 if operand.kind == "scalar" else _USERS[op]
            t7 = name_bits | shape << _SHAPE_SHIFT | operand.address
            _call_user_program(s, m, op, at, t7)
            return
        if operand.kind == "array":
            then = functools.partial(_resume_inou, s, op=op, at=at)
            error = _array(
                s, m, op, operand, name_bits, then=then, printed=printed
            )
            if error is None:
                continue
            if error:
                fail(m, error)
            return
        error = _scalar(s, m, op, operand, name_bits)
        if error is not None:
            fail(m, error)
            return
        if op == _PRINT:
            printed.append(
                (operand.name, Shape.SCALAR, [[m.mem[operand.address]]])
            )
    m.printer.lines.extend(format_print_1967(printed))
    m.b[0] = at + 1


def display_line(parameter: int, word: int) -> tuple[str, list[int]]:
    """Return DISPLAY's line for the scalar named in the parameter word
    PARAMETER and holding WORD: its text and its printer hexads
    (reconstruction display-layout).
    """
    name = [parameter >> 24 + 6 * (4 - k) & 0o77 for k in range(5)]
    while name and name[-1] == BLANK:
        name.pop()
    value = format_number(word).replace("e", "")
    hexads = [*name, *[BLANK] * (6 - len(name))]
    for c in value:
        hexad = key_hexad(c)
        if hexad is None:  # pragma: no cover - digits, sign, point
            msg = f"no hexad for {c!r}"
            raise ValueError(msg)
        hexads.append(hexad)
    text = "".join(printer_char(h) for h in name).ljust(6) + value
    return text, hexads


def _display(s: Spirel1968, m: Machine, at: int) -> None:
    """DISPLAY the scalars whose parameter words are at AT on, then
    return (1967 p.40; planner's call 128).

    RECONSTRUCTION display-layout: DISPLAY's lines on the scope.
    Evidence: 1967 p.40: DISPLAY gives a "decimal display of named
    scalars on the storage scope at the console", "labelled by the name
    given in the argument list"; "As many as eight lines will be
    displayed by a single command"; a real scalar takes a line, a
    complex one two, the imaginary part named ditto; "Non-scalars may
    not be displayed"; LIB67 p.164 makes it ←INOU's operation 7, and
    says no more. 102726235 p.16: *120's 18-character decimal field is
    ``±X.XXXXXXXXXXXX±XX`` for a float. SP68 p.95: PLOT's 8 lines of 27
    characters. Ours: the screen is erased, then each item is a line of
    PLOT's from the top: the name in six columns, as PRINT's field has
    it, then a float in *120's form and an integer as PRINT prints it
    (``±d...``, a Boolean ``-0`` or ``-1``); the ditto line is named
    ``←←←←←``; each line also goes to the text echo; a list needing
    more than eight lines, or a non-scalar, is refused when compiled.
    """
    used(s, "plot-character")  # its grid and font
    scope = m.scope if m.rules.has_scope else Scope()
    scope.erase()
    line = 0
    while (word := m.mem[at]) != 0:
        operand = decode_parameter(m, at)
        at += 1
        if operand.kind != "scalar" or line >= PLOT_LINES:
            why = (
                "non-scalars may not be displayed"
                if operand.kind != "scalar"
                else f"as many as {PLOT_LINES} lines are displayed"
            )
            fail(m, f"DISPLAY {operand.name}: {why} (1967 p.40)")
            return
        text, hexads = display_line(word, m.mem[operand.address])
        for k, hexad in enumerate(hexads):
            character(scope, hexad, line * PLOT_COLUMNS + k)
        scope.text(f"scope: {text}")
        line += 1
    m.b[0] = at + 1


def _programs(s: Spirel1968, m: Machine, op: int, at: int) -> None:
    """PUNCH or READ the program blocks of the functions whose parameter
    words are at AT on (`blocks`; planner's call 78), then return.  READ
    goes on with the next word when STEX has made the block.
    """
    while m.mem[at] != 0:
        operand = decode_parameter(m, at)
        at += 1
        if op == _READ_PROGRAM:
            then = functools.partial(_programs, s, m, op, at)
            read_program(s, m, operand, then)
            return
        punch_program(s, m, operand)
        if m.halt is Halt.HANG:
            return
    m.b[0] = at + 1


def _resume_inou(s: Spirel1968, m: Machine, *, op: int, at: int) -> None:
    _inou_from(s, m, op, at)


def _print_item(
    s: Spirel1968, operand: Operand
) -> tuple[str, Shape, Sequence[Sequence[int]] | None]:
    """Return PRINT's item for a vector or matrix (planner's call 31).

    Its codeword's ``*`` bit tells a matrix; a null one prints its name.
    """
    words = rows(s, operand.address)
    matrix = s.machine.mem[operand.address] & STAR
    return operand.name, Shape.MATRIX if matrix else Shape.VECTOR, words


def _array(
    s: Spirel1968,
    m: Machine,
    op: int,
    operand: Operand,
    name_bits: int,
    *,
    then: Callable[[Machine], None],
    printed: list[tuple[str, Shape, Sequence[Sequence[int]] | None]],
) -> str | None:
    """Do DPUNCH, PUNCH, PRINT, DATA or READ of one vector or matrix;
    PRINT's item goes on PRINTED.

    Return None when done, an error message, or "" when STEX was called
    and THEN goes on, or the run has stopped.
    """
    verb = _VERBS[op]
    if op in (_PRINT, _PUNCH, _DPUNCH) and not standard(
        s, m, verb, operand.address
    ):
        return ""  # stopped: planner's call 93
    if op == _PRINT:
        printed.append(_print_item(s, operand))
        return None
    if op in (_DATA, _DATA_MATRICES):
        if not m.light_on(SL, SL14):
            m.printer.lines.append(f"DATA {operand.name}")
        data_array(
            s,
            m,
            operand,
            then,
            matrix=op == _DATA_MATRICES,
            read=lambda: _read_data(s, m),
        )
        return ""
    if op == _READ:
        read_array(s, m, operand, name_bits, then)
        return ""
    words = rows(s, operand.address)
    if words is None:
        return f"{verb} {operand.name}: a null vector or matrix"
    dims = dimensions(s, operand.address)
    if op == _PUNCH:
        punch_array(s, m, name_bits, operand.address)
    else:
        lengths = [n for n in dims if n is not None]
        return _dpunch(
            s, m, [*map(int_to_word, lengths), *(w for r in words for w in r)]
        )
    return None


def _accept_number(text: str) -> int | str:
    """Read one typed ACCEPT number as DATA reads one (1967 p.43)."""
    return decimal_word(
        text, integer_limit=_INTEGER_LIMIT, exponents=_EXPONENTS
    )


def _read_data(s: Spirel1968, m: Machine) -> int | str:
    """Read one DATA number as 1967 GENIE does (1967 p.38)."""
    return read_decimal(
        s, m, integer_limit=_INTEGER_LIMIT, exponents=_EXPONENTS
    )


def _scalar(
    s: Spirel1968, m: Machine, op: int, operand: Operand, name_bits: int
) -> str | None:
    """Do one scalar's DPUNCH, READ, PUNCH or DATA; return an error.

    PRINT is done by the caller, for the whole list (call 31).
    """
    if op == _DPUNCH:
        return _dpunch(s, m, [m.mem[operand.address]])
    if op == _READ:
        return read_scalar(m, operand, name_bits)
    elif op == _PUNCH:
        punch_scalar(m, operand, name_bits)
    elif op in (_DATA, _DATA_MATRICES):
        if not m.light_on(SL, SL14):
            m.printer.lines.append(f"DATA {operand.name}")
        if op == _DATA_MATRICES:
            return f"DATA {operand.name}: a scalar in a list of matrices"
        value = _read_data(s, m)
        if isinstance(value, str):
            return value
        m.mem[operand.address] = value
    return None


def _dpunch(s: Spirel1968, m: Machine, words: Sequence[int]) -> str | None:
    """Punch numbers as DATA reads them, each then a CR (planner's call
    51): an integer ``f"{n:+d}"``, a float ``f"{x:+.13e}"`` with ``*``
    for ``e`` (1967 p.38, p.41), typed as Flexowriter frames.

    An integer DATA cannot read, 2^14 or more in size (1967 p.38), stops
    the run before anything is punched: return the error.

    RECONSTRUCTION dpunch-format: the characters DPUNCH punches.
    Evidence: 1967 p.41: DPUNCH "provides standard decimally formatted
    punched tape to be later read by a DATA command only"; p.39 gives
    the numbers a vector or matrix is punched as, and p.38 the forms
    DATA reads (a number ends at a CR, tab or comma, ``*`` starts an
    exponent, integers of 2^14 or more are "meaningless"); no page gives
    the digits. Ours: each number then a CR; an integer as
    ``f"{n:+d}"``, a float as ``f"{x:+.13e}"`` with ``*`` for ``e``; a
    vector its length then its elements, a matrix its rows and columns
    then the rows; an integer of 2^14 or more in size stops the run
    before anything is punched.
    """
    used(s, "dpunch-format")
    texts = []
    for word in words:
        if word >> 48 == 0:
            n = mant_to_int(word)
            if abs(n) >= _INTEGER_LIMIT:
                return (
                    f"DPUNCH: the integer {n} is out of DATA's range "
                    "(1967 p.38)"
                )
            texts.append(f"{n:+d}")
        else:
            texts.append(f"{float_value(word):+.13e}".replace("e", "*"))
    for text in texts:
        for frame in flex_frames(text + "\n"):
            m.punch.punch(frame)
    return None


def _call_user_program(
    s: Spirel1968, m: Machine, op: int, at: int, t7: int
) -> None:
    """Enter the user's program named INPUT or OUTPUT for one item, with
    T7 as LIB67 p.95 gives it (planner's call 48); it returns to
    ←INOU's resume word, which goes on from AT.

    T7 holds the name in bits 1-30, the shape in bits 34-36 (0 for a
    scalar, 2 for a vector, 4 for a matrix) and the address, a
    non-scalar's codeword address, in bits 40-54.  A null vector or
    matrix is passed as it is: an INPUT program may make it.

    RECONSTRUCTION input-output-word: how ←INOU runs the user's INPUT
    and OUTPUT programs. Evidence: LIB67 p.95 (the manual's p.54.1): the
    user's program INPUT "is entered once for each named variable in
    the list", with T7 holding the name in BCD in bits 1-30, octal 0, 2
    or 4 for a scalar, vector or matrix in bits 34-36, and the address
    or codeword address in bits 40-54 (its "39-41 not used" overlaps
    them); LIB67 p.164 names INPUT and OUTPUT as ←INOU's support; no
    page says how ←INOU finds the program or what happens when there is
    none. Ours: ←INOU enters the program named INPUT or OUTPUT through
    its Value Table entry, once per item, with T7 as p.95 gives it and
    PF set to a resume word of ours; a missing program stops the run
    with ``GENIE: INPUT: no program named INPUT``; a null vector or
    matrix is passed as it is.
    """
    used(s, "input-output-word")
    verb = _VERBS[op]
    vt = s.lookup(verb)
    if vt is None or m.mem[vt] == 0:
        fail(m, f"{verb}: no program named {verb}")
        return
    state = _INOU[s]
    state.pending.append((op, at, m.b[7]))
    m.a[7] = t7
    m.b[7] = state.resume
    m.b[0] = s.word_one(vt)


def _resume(s: Spirel1968, m: Machine) -> None:
    """Where a user's INPUT or OUTPUT program returns to ←INOU."""
    state = _INOU[s]
    if not state.pending:
        fail(m, "←INOU: a return with no INPUT or OUTPUT waiting")
        return
    op, at, pf = state.pending.pop()
    m.b[7] = pf
    _inou_from(s, m, op, at)


# ------------------------------------------------------------ registry


# The complex vector and matrix routines: B1 and B2 hold the address of
# the real part's codeword, a null one meaning CSTAR (LIB67 p.51); a
# complex argument on the B6-list is two words (LIB67 p.17).
_CSTAR = "-> CSTAR"
_COMPLEX_NONSCALAR = (
    NamedStandIn(
        "CMCPY",
        cmcpy,
        "LIB67 p.53; 1967 p.95",
        "B1 copy (null: CSTAR), B2 original",
    ),
    NamedStandIn(
        "CMSPA",
        cmspa,
        "LIB67 p.56, p.17",
        "B6-list A, A ditto, R, C (dropped); A of R x C zeros",
    ),
    NamedStandIn(
        "CVSPA",
        cvspa,
        "LIB67 p.78, p.17",
        "B6-list A, A ditto, N (dropped); A of N zeros",
    ),
    NamedStandIn(
        "CLENG",
        cleng,
        "LIB67 p.49, p.17",
        "B6-list A, A ditto (dropped) -> U, T7 (integer)",
    ),
    NamedStandIn(
        "CROW",
        crow,
        "LIB67 p.67, p.17",
        "B6-list A, A ditto (dropped) -> U, T7 (integer)",
    ),
    NamedStandIn(
        "CCOL",
        ccol,
        "LIB67 p.38, p.17",
        "B6-list A, A ditto (dropped) -> U, T7 (integer)",
    ),
    NamedStandIn(
        "CMADD", cmadd, "LIB67 p.51", "B1 + B2 (null: CSTAR) " + _CSTAR
    ),
    NamedStandIn(
        "CMSUB", cmsub, "LIB67 p.57", "B1 - B2 (null: CSTAR) " + _CSTAR
    ),
    NamedStandIn(
        "CMMPY",
        cmmpy,
        "LIB67 p.54",
        "B1 x B2 (null: CSTAR) "
        + _CSTAR
        + "; two vectors: sum of B1 x conj(B2) -> U, R, CMPLX",
    ),
    NamedStandIn(
        "CSMMP",
        csmmp,
        "LIB67 p.71",
        "B1 (null: CSTAR) x the pair at U " + _CSTAR,
    ),
    NamedStandIn(
        "CSMDV",
        csmdv,
        "LIB67 p.70",
        "B1 (null: CSTAR) / the pair at U " + _CSTAR,
    ),
    NamedStandIn(
        "MCMPL",
        mcmpl,
        "LIB67 p.106",
        "B1 (null: U*) " + _CSTAR + ", zero imaginary parts",
    ),
    NamedStandIn(
        "CMCON",
        cmcon,
        "LIB67 p.52",
        "B1 real part, B2 imaginary part (null: U*) " + _CSTAR,
    ),
)


_ONE = "B6-list A, A ditto (dropped)"
_PAGE = {
    # LIB67's page of each complex function (planner's call 112).
    "CSQR": 73,
    "CEXP": 45,
    "CLOG": 50,
    "CSIN": 68,
    "CCOS": 40,
    "CTAN": 75,
    "CCOT": 41,
    "CSNH": 69,
    "CCSH": 42,
    "CTNH": 76,
    "CASN": 32,
    "CATN": 35,
    "CASNH": 33,
    "CACSH": 29,
    "CATNH": 36,
}
_COMPLEX_FUNCTIONS = (
    NamedStandIn(
        "RE", real_part("RE", 0), "LIB67 p.136, p.17", _ONE + " -> U, T7"
    ),
    NamedStandIn(
        "IM", real_part("IM", 1), "LIB67 p.94, p.17", _ONE + " -> U, T7"
    ),
    NamedStandIn(
        "CONJ",
        map_scalar("CONJ", lambda z: z.conjugate()),
        "LIB67 p.60",
        _ONE + " -> U, R, CMPLX",
    ),
    NamedStandIn(
        "ITIME",
        map_scalar("ITIME", lambda z: 1j * z),
        "LIB67 p.97",
        _ONE + " -> U, R, CMPLX: -y+/x",
    ),
    NamedStandIn(
        "POLAR",
        map_scalar("POLAR", polar),
        "LIB67 p.131",
        _ONE + " -> U, R, CMPLX: r+/θ, 0 <= θ < 2π",
    ),
    NamedStandIn(
        "CARTN",
        map_scalar("CARTN", cartesian),
        "LIB67 p.31",
        "B6-list r, θ (dropped) -> U, R, CMPLX: x+/y",
    ),
    *(
        NamedStandIn(
            name,
            elementary(name),
            f"LIB67 p.{_PAGE[name]}; planner's call 112",
            _ONE + " -> U, R, CMPLX; out of range: the page's result and "
            "error line",
            reconstruction=(
                "complex-inverse-branches"
                if name in INVERSE_BRANCHES
                else None
            ),
        )
        for name in RULES
    ),
    NamedStandIn("MRE", part_matrix("MRE", 0), "LIB67 p.122", _ONE + " -> U*"),
    NamedStandIn("MIM", part_matrix("MIM", 1), "LIB67 p.111", _ONE + " -> U*"),
    NamedStandIn(
        "MCONJ",
        map_matrix("MCONJ", lambda z: z.conjugate()),
        "LIB67 p.107",
        _ONE + " " + _CSTAR,
    ),
    NamedStandIn(
        "MITIM",
        map_matrix("MITIM", lambda z: 1j * z),
        "LIB67 p.115",
        _ONE + " " + _CSTAR,
    ),
    NamedStandIn(
        "MPOLA",
        map_matrix("MPOLA", polar),
        "LIB67 p.120",
        _ONE + " " + _CSTAR + ", polar",
    ),
    NamedStandIn(
        "MCART",
        map_matrix("MCART", cartesian),
        "LIB67 p.105",
        _ONE + " (polar) " + _CSTAR,
    ),
    NamedStandIn(
        "CINV",
        cinv,
        "LIB67 p.48",
        _ONE + " " + _CSTAR + "; singular: null CSTAR",
    ),
    NamedStandIn("CTRAN", ctran, "LIB67 p.77", _ONE + " " + _CSTAR),
    NamedStandIn("CDET", cdet, "LIB67 p.43", _ONE + " -> U, R, CMPLX"),
    NamedStandIn(
        "CSOLN",
        csoln,
        "LIB67 p.72",
        "B6-list A, A ditto, B, B ditto (dropped) " + _CSTAR,
    ),
)


_TRANSFORMS = (
    # The transforms (`transforms`; planner's call 91) and the complex
    # storage routines (`forms`, `runtime`).
    NamedStandIn(
        "FFT",
        fft_routine,
        "LIB67 p.85; planner's call 91",
        "B6-list A, A ditto, B, C (dropped); A transformed in place",
    ),
    NamedStandIn(
        "FFTC",
        fftc,
        "LIB67 p.86-87; planner's call 91",
        "B6-list A (and ditto), B (and ditto), C, D, E (dropped); B made",
        reconstruction="fftc-arguments",
    ),
    NamedStandIn(
        "RTRAN",
        rtran_routine,
        "LIB67 p.138; planner's call 91",
        "B6-list A, A ditto, B, C (dropped); A in place",
        reconstruction="rtran-formula",
    ),
    NamedStandIn(
        "FTRAN",
        ftran,
        "LIB67 p.91; planner's call 91",
        "B6-list A, B, C, D, E, F (dropped) " + _CSTAR,
        reconstruction="ftran-rules",
    ),
    NamedStandIn(
        "ITRAN",
        itran,
        "LIB67 p.98; planner's call 91",
        "B6-list A, A ditto, B, C, D, E, F (dropped) -> U*",
        reconstruction="ftran-rules",
    ),
    NamedStandIn(
        "CMTAK",
        cmtake,
        "LIB67 p.58, p.125",
        "B6-list A, A ditto, D1 ... DN, N (dropped); both halves made",
    ),
    NamedStandIn(
        "CATAK",
        catake,
        "LIB67 p.34, p.26",
        "B6-list A, A ditto, D1 ... Dm, Z, D1 ... Dn, N (dropped); both "
        "halves made",
    ),
    NamedStandIn(
        "CCONT",
        ccontrol,
        "LIB67 p.39, p.61",
        "B6-list N, WXYZ, R, CNAME, CNAME ditto; CONTROL on each part",
    ),
)


def _registry() -> dict[str, NamedStandIn]:
    t7 = "T7 -> U, T7"
    table = "LIB67 p.4-5"
    # The complex scalar routines: B1 and B2, or U and R, hold the
    # address of an operand's real part (planner's call 98).
    pair = "U, R, CMPLX"
    entries = [
        NamedStandIn(
            "SIN",
            _elementary("SIN", _sin, _cos),
            "LIB67 p.4, p.144",
            "T7 -> U, T7; COS in R",
        ),
        NamedStandIn(
            "COS",
            _elementary("COS", _cos, _sin),
            "LIB67 p.4, p.63",
            "T7 -> U, T7; SIN in R",
        ),
        NamedStandIn("SQR", _elementary("SQR", _sqr), table, t7),
        NamedStandIn("EXP", _elementary("EXP", _exp), table, t7),
        NamedStandIn("LOG", _elementary("LOG", _log), table, t7),
        NamedStandIn("LOG10", _elementary("LOG10", _log10), table, t7),
        NamedStandIn("TAN", _elementary("TAN", _tan), "LIB67 p.4, p.151", t7),
        NamedStandIn("COT", _elementary("COT", _cot), "LIB67 p.4, p.65", t7),
        NamedStandIn("ASIN", _elementary("ASIN", _asin), table, t7),
        NamedStandIn("ATAN", _elementary("ATAN", _atan), table, t7),
        NamedStandIn(
            "SINH",
            _elementary("SINH", _sinh, _cosh),
            "LIB67 p.4, p.145",
            "T7 -> U, T7; COSH in R",
        ),
        NamedStandIn("COSH", _elementary("COSH", _cosh), table, t7),
        NamedStandIn("TANH", _elementary("TANH", _tanh), table, t7),
        NamedStandIn("ASINH", _elementary("ASINH", _asinh), table, t7),
        NamedStandIn("ACOSH", _elementary("ACOSH", _acosh), table, t7),
        NamedStandIn("ATANH", _elementary("ATANH", _atanh), table, t7),
        NamedStandIn("GAMMA", _elementary("GAMMA", _gamma), table, t7),
        NamedStandIn("LGAMM", _elementary("LGAMM", _lgamma), table, t7),
        NamedStandIn("FIX", _fix, "LIB67 p.88", "T7 -> U, T7 (integer)"),
        NamedStandIn("FLOAT", _float, "LIB67 p.90", "T7 -> U, T7 (float)"),
        NamedStandIn(
            "EVEN",
            _parity("EVEN", "LIB67 p.83", even=True),
            "LIB67 p.83",
            t7 + " (TRUE -0)",
        ),
        NamedStandIn(
            "ODD",
            _parity("ODD", "LIB67 p.126", even=False),
            "LIB67 p.126",
            t7 + " (TRUE -0)",
        ),
        NamedStandIn(
            "FXEXP",
            _fxexp,
            "LIB67 p.92; 1967 p.25",
            "U base, R integer power -> U, T7",
        ),
        NamedStandIn(
            "FLEXP", _flexp, "LIB67 p.89", "U base, R float power -> U, T7"
        ),
        NamedStandIn(
            "CONTR",
            control67,
            "LIB67 p.61; 1964 p.80",
            "B6-list N, WXYZ, R, NAME; print and punch forms",
        ),
        NamedStandIn(
            "VSPAC",
            vspace,
            "LIB67 p.156; planner's call 47",
            "B6-list A, N (dropped); A of N zeros",
        ),
        NamedStandIn(
            "MSPAC",
            mspace,
            "LIB67 p.123; planner's call 47",
            "B6-list A, R, C (dropped); A of R x C zeros",
        ),
        NamedStandIn(
            "MCOPY",
            mcopy,
            "LIB67 p.108; 1967 p.95",
            "B1 copy (null: U*), B2 original",
        ),
        NamedStandIn("MFLT", mflt, "LIB67 p.110", "B1 (null: U*) -> U*"),
        NamedStandIn(
            "LENGT",
            length("LENGT"),
            "LIB67 p.99; 1967 p.61",
            "T7 -> U, T7 (integer); rows of a matrix, for ROW",
        ),
        NamedStandIn(
            "ROW", length("ROW"), "LIB67 p.137", "T7 -> U, T7 (integer)"
        ),
        NamedStandIn("COL", col, "LIB67 p.59", "T7 -> U, T7 (integer)"),
        NamedStandIn("MADD", madd, "LIB67 p.103", "B1 + B2 (null: U*) -> U*"),
        NamedStandIn("MSUB", msub, "LIB67 p.124", "B1 - B2 (null: U*) -> U*"),
        NamedStandIn("SMMPY", smmpy, "LIB67 p.147", "U x B1 (null: U*) -> U*"),
        NamedStandIn("SMDIV", smdiv, "LIB67 p.146", "B1 (null: U*) / U -> U*"),
        NamedStandIn(
            "MMPY",
            mmpy,
            "LIB67 p.116",
            "B1 x B2 (null: U*) -> U* (vectors: U, T7)",
        ),
        NamedStandIn("TRAN", tran, "LIB67 p.153", "T7 -> U*"),
        NamedStandIn(
            "INV",
            inv,
            "LIB67 p.96; planner's call 60",
            "T7 -> U*; determinant in T7",
        ),
        NamedStandIn(
            "DET",
            det,
            "LIB67 p.80; planner's call 60",
            "T7 -> U, T7 (float); U* freed",
        ),
        NamedStandIn(
            "SOLN",
            soln,
            "LIB67 p.148; planner's call 60",
            "B6-list A, B (dropped) -> U*",
        ),
        NamedStandIn(
            "MPOWE",
            mpowe,
            "LIB67 p.121; 1967 p.64; planner's call 60",
            "U codeword address (null: U*), R integer power -> U*",
        ),
        NamedStandIn(
            "SCRIB",
            scribe,
            "LIB67 p.139-143; 1967 p.41, p.81",
            "B6-list A1..AK, F, -(K+1) (dropped); LINCT",
        ),
        NamedStandIn(
            "PRESC",
            prescribe,
            "LIB67 p.132-133; planner's call 49",
            "B6-list A1..AK, F, N, TITLE, LIMIT, -(K+4) (dropped); "
            "LINCT, PAGCT",
        ),
        NamedStandIn("MEAN", mean, "LIB67 p.109", "T7 -> U, T7 (float)"),
        NamedStandIn(
            "STNDV",
            stndv,
            "LIB67 p.150; planner's call 81",
            "T7 -> U, T7 (float)",
            reconstruction="stndv-divisor",
        ),
        NamedStandIn(
            "MAX", max_, "LIB67 p.104; planner's call 80", t7 + " (integer)"
        ),
        NamedStandIn(
            "MIN", min_, "LIB67 p.112; planner's call 80", t7 + " (integer)"
        ),
        NamedStandIn(
            "CHISQ",
            chisq,
            "LIB67 p.47",
            "B6-list A, B (dropped) -> U, T7 (float)",
        ),
        NamedStandIn(
            "QCONF",
            qconf,
            "LIB67 p.134; planner's call 82",
            "B6-list A, B (dropped) -> U, T7 (float)",
            reconstruction="qconf-normalised",
        ),
        NamedStandIn(
            "MODUL",
            modul,
            "LIB67 p.118; planner's call 84",
            "B6-list A, B (dropped) -> U, T7 (integer)",
            reconstruction="modul-sign",
        ),
        NamedStandIn(
            "RANDM",
            randm,
            "LIB67 p.135; planner's call 83",
            "T7 -> U, T7 (float); not 1967's numbers",
            reconstruction="randm-generator",
        ),
        NamedStandIn(
            "CONVL",
            convl,
            "LIB67 p.62; planner's call 86",
            "B6-list A, B (dropped) -> U*",
            reconstruction="convl-direction",
        ),
        NamedStandIn(
            "CRCOR",
            crcor,
            "LIB67 p.66; planner's call 85",
            "B6-list A, B, C (dropped) -> U*",
            reconstruction="crcor-lags",
        ),
        NamedStandIn(
            "ORTHO",
            ortho,
            "LIB67 p.127; planner's call 88",
            "T7 -> U*",
            reconstruction="orthog-threshold",
        ),
        NamedStandIn("VREV", vrev, "LIB67 p.155", "T7; A reversed in place"),
        NamedStandIn(
            "DIAG",
            diag,
            "LIB67 p.81; planner's call 87",
            "B6-list A, B (Z: none), C (dropped); A in place, B made",
            reconstruction="diag-order",
        ),
        NamedStandIn(
            "TTAKE",
            ttake,
            "LIB67 p.154; planner's call 93",
            "B6-list A, N (dropped); A made upper triangular",
        ),
        NamedStandIn(
            "MINDE",
            mindex,
            "LIB67 p.113",
            "B6-list i, b, V or ir, br, ic, bc, M (dropped); codewords "
            "changed in place",
        ),
        NamedStandIn(
            "MINSE",
            minsert,
            "LIB67 p.114",
            "B6-list n, r (Z: after the last), V or n, r, k, M (dropped); "
            "V or M made anew",
        ),
        NamedStandIn(
            "MPATC",
            mpatch,
            "LIB67 p.119",
            "B6-list [what], [from], [to] (dropped); words copied into TV "
            "or TM",
        ),
        NamedStandIn(
            "MTAKE",
            mtake,
            "LIB67 p.125; planner's call 94",
            "B6-list A, D1 ... DN, N (dropped); A made",
        ),
        NamedStandIn(
            "ATAKE",
            atake,
            "LIB67 p.26; planner's call 94",
            "B6-list A, D1 ... Dm, Z, D1 ... Dn, N (dropped); A made",
        ),
        NamedStandIn(
            "PLOT",
            plot,
            "LIB67 p.129-130; planner's call 90",
            "B6-list A, B (Z: indices) (dropped); printer lines",
            reconstruction="plot-layout",
        ),
        NamedStandIn("CADD", cadd, "LIB67 p.30", "B1 + B2 -> " + pair),
        NamedStandIn("CSUB", csub, "LIB67 p.74", "B1 - B2 -> " + pair),
        NamedStandIn("CMPY", cmpy, "LIB67 p.55", "B1 x B2 -> " + pair),
        NamedStandIn(
            "CDIV",
            cdiv,
            "LIB67 p.44; planner's call 103",
            "B1 / B2 -> " + pair + "; a zero divisor stops",
        ),
        NamedStandIn(
            "CXEXP",
            cxexp,
            "LIB67 p.79",
            "U base's address, R integer power -> " + pair,
        ),
        NamedStandIn(
            "CFEXP",
            cfexp,
            "LIB67 p.46",
            "U base's address, R floating power -> " + pair,
        ),
        NamedStandIn(
            "CCEXP",
            ccexp,
            "LIB67 p.37",
            "U base's address, R power's address -> " + pair,
        ),
        NamedStandIn(
            "MOD",
            mod,
            "LIB67 p.117, p.17-19",
            "B6-list real and imaginary parts (dropped) -> U, T7 (float)",
        ),
        *_COMPLEX_NONSCALAR,
        *_COMPLEX_FUNCTIONS,
        *_TRANSFORMS,
        NamedStandIn(
            "←INOU",
            _inou,
            "LIB67 p.164, p.95; 1967 p.38-41",
            "TRA; B1 operation; parameter words, null word; returns after",
        ),
    ]
    return {e.name: e for e in entries}


STAND_INS_67: dict[str, NamedStandIn] = _registry()
"""Every 1967 library routine run as Python, by its ST name."""


def install67(s: Spirel1968) -> None:
    """Enter every stand-in in S's ST and VT by name, and name it.

    Each is a one-word native block whose codeword is the VT entry, as a
    library program's is (LIB67 p.3, p.20; planner's call 29).  The
    library constants LINCT and PAGCT are VT scalars, 0 at start (LIB67
    p.16, p.79).  The complex accumulators CMPLX and CSTAR are pairs,
    each name with its ditto after it, 0 at start (LIB67 p.16; planner's
    call 95).  It also takes the word INPUT and OUTPUT programs
    return to, which must be done before STEX is activated.
    """
    for name, stand_in in STAND_INS_67.items():
        s.native(s.define(name), functools.partial(stand_in.run, s))
        s.stand_ins_named[name] = f"{stand_in.registers} ({stand_in.source})"
    for name in _LIBRARY_CONSTANTS:
        s.define(name)
    for name in _LIBRARY_PAIRS:
        s.define_pair(name)
    resume = s.take(1)
    s.machine.native[resume] = functools.partial(_resume, s)
    _INOU[s] = _Inou(resume)
    s.stand_ins_named["←INOU return"] = (
        "where a user's INPUT or OUTPUT program returns to ←INOU"
        " (planner's call 48)"
    )

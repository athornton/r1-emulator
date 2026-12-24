"""The GENIE vocabularies: library functions and reserved names.

A leaf module: `parser`, `analyse` and `rules` import it.  Library entries
are keyed by AP1 spelling (`asm.ap2_name` of the source name), since the
compiler keeps only five characters (1964 p.6; 1967 p.7).  `Storage`,
where a name lives, is here beside `Type` and `Shape` so that `analyse`
and its mixin `analyse_expr` share it without an import cycle; so is
`ARRAY_MARK`, which the compiler and the runtime share.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

__all__ = [
    "ARRAY_MARK",
    "COMPLEX_FORMS_1967",
    "COMPLEX_PARTS_1967",
    "COMPLEX_RESULT_1967",
    "FAST_PARAMETERS_1964",
    "FAST_PARAMETERS_1967",
    "FLOATING_RESULT_1967",
    "GENERIC_COMPLEX",
    "GENERIC_NONSCALAR",
    "LIBRARY_1964",
    "LIBRARY_1967",
    "PRIVATE_REFUSED",
    "SPECIAL_1967",
    "TRANSFORM_OUTPUTS_1967",
    "TRANSFORM_TYPES_1967",
    "VARIABLE_ARGS_1967",
    "VOCABULARY_1964",
    "VOCABULARY_1967",
    "Z_ARGUMENTS_1967",
    "LibraryFunction",
    "LibraryFunction1964",
    "Shape",
    "Storage",
    "Type",
]


ARRAY_MARK = 1 << 26
"""The a-bit (bit 28): a codeword's block holds codewords (SP68 p.7).

The compiler ORs it into an ARRAY's codeword before VSPACE or MSPACE,
and `matrices` reads it (planner's call 47).
"""


class Type(Enum):
    """The type of a GENIE value (1964 p.10-11; 1967 p.13).

    COMPLEX is 1967's only: a pair of real floating point words, in
    Cartesian form (1967 p.13).
    """

    INTEGER = "integer"
    FLOAT = "floating point"
    BOOLEAN = "Boolean"
    COMPLEX = "complex"


class Shape(Enum):
    """The shape of a GENIE value (1964 p.10; 1967 p.13)."""

    SCALAR = "scalar"
    VECTOR = "vector"
    MATRIX = "matrix"
    ARRAY = "array"
    """1967 only: a non-scalar whose elements are non-scalars (1967 p.13)."""


class Storage(Enum):
    """Where a name lives (1964 p.9, p.78-79)."""

    INTERNAL = "internal"
    """An internal scalar, stored in the program."""
    EXTERNAL = "external"
    """Declared before SEQ: reached through a reference word."""
    PARAMETER = "parameter"
    """A parameter, the kth at (PF)+k-1 (or T7 for one scalar)."""
    REGISTER = "register"
    """A fast or index register, or RESULT."""
    CONSTANT = "constant"
    """A LET constant: its word is used wherever the name appears."""
    LABEL = "label"
    """A statement label (labels are internal variables, p.9)."""


@dataclass(frozen=True)
class LibraryFunction:
    """A library function known to GENIE (1964 p.14; LIB67).

    Parameters
    ----------
    name
        The AP1 spelling, five characters at most.
    codeword
        The codeword address in Genie SPIREL (1964 p.54), or None in 1967
        GENIE, which links library programs by name (LIB67 p.3, p.20).
    args
        The shape of each argument.
    result
        The result's type for a scalar result, or the result's shape for a
        non-scalar one.  For an explicit-only routine it is the shape of
        what it creates (VSPACE, MSPACE), or SCALAR for CONTROL.
    explicit_only
        True if it may be used only with EXECUTE.
    """

    name: str
    codeword: int | None
    args: tuple[Shape, ...]
    result: Type | Shape
    explicit_only: bool = False


@dataclass(frozen=True)
class LibraryFunction1964(LibraryFunction):
    """A 1964 library function, always at a fixed codeword (1964 p.54)."""

    codeword: int


def _entries() -> dict[str, LibraryFunction1964]:
    s, v, m = Shape.SCALAR, Shape.VECTOR, Shape.MATRIX
    entries = [
        LibraryFunction1964(name, 0o200 + k, (s,), Type.FLOAT)
        for k, name in enumerate(
            ["SIN", "COS", "SQR", "EXP", "LOG", "ATAN", "TAN", "COT"]
        )
    ]
    entries += [
        # LENGTH and ROW are the same routine (1964 p.14, p.54).
        LibraryFunction1964("LENGT", 0o210, (v,), Type.INTEGER),
        LibraryFunction1964("ROW", 0o210, (m,), Type.INTEGER),
        LibraryFunction1964("COL", 0o211, (m,), Type.INTEGER),
        LibraryFunction1964("FIX", 0o217, (s,), Type.INTEGER),
        LibraryFunction1964("INV", 0o224, (m,), m),
        LibraryFunction1964("TRAN", 0o225, (m,), m),
        LibraryFunction1964("EVEN", 0o227, (s,), Type.BOOLEAN),
        LibraryFunction1964("VSPAC", 0o213, (v, s), v, explicit_only=True),
        LibraryFunction1964("MSPAC", 0o214, (m, s, s), m, explicit_only=True),
        LibraryFunction1964(
            "CONTR", 0o230, (s, s, s, s), s, explicit_only=True
        ),
    ]
    return {e.name: e for e in entries}


LIBRARY_1964: dict[str, LibraryFunction1964] = _entries()
"""The functions on 1964 p.14, keyed by AP1 spelling."""

VOCABULARY_1964 = frozenset(
    [
        "and",
        "ATAN",
        "B1",
        "B2",
        "B3",
        "B4",
        "B5",
        "B6",
        "BCD",
        "BOOLE",
        "CC",
        "COL",
        "CONTR",
        "COS",
        "COT",
        "DATA",
        "DEFIN",
        "END",
        "EOV",
        "EVEN",
        "EXECU",
        "EXP",
        "FALSE",
        "FIX",
        "FOR",
        "FUNCT",
        "I",
        "if",
        "IL",
        "INTEG",
        "INV",
        "LENGT",
        "LET",
        "LOG",
        "MATRI",
        "MSPAC",
        "not",
        "NEO",
        "NUMBE",
        "or",
        "PF",
        "PRINT",
        "PUNCH",
        "R",
        "READ",
        "REM",
        "REPEA",
        "RESUL",
        "ROW",
        "S",
        "SCALA",
        "SIN",
        "SL",
        "SQR",
        "T4",
        "T5",
        "T6",
        "T7",
        "TAN",
        "TRAN",
        "TRUE",
        "U",
        "VECTO",
        "VSPAC",
        "WAIT",
        "X",
        "Z",
    ]
)
"""The names on 1964 p.7, which "may not be used by the coder as private
names", in their retained (five-character) spelling."""

PRIVATE_REFUSED = frozenset("IRSUXZ")
"""Vocabulary names refused wherever they appear as a GENIE name: the
registers that have no use in the GENIE language (planner's call 15).  The
other register names keep the uses the manual gives them (T4-T7, B3-B5:
1964 p.34; SL, IL: p.21; CC: p.27)."""

FAST_PARAMETERS_1964 = frozenset({"T4", "T5", "T6", "B3", "B4", "B5"})
"""The registers a program's single "fast" parameter may be (1964 p.77).

It is the register used as itself, not a private name, so p.7 does not
refuse it.  T7 is never usable (p.47, p.102); B1 and B2 are the
compiler's (p.34).  A register among two or more parameters is refused
by p.7."""


def _entries_1967() -> dict[str, LibraryFunction]:
    s, v, m = Shape.SCALAR, Shape.VECTOR, Shape.MATRIX
    entries = [
        LibraryFunction(name, None, (s,), Type.FLOAT)
        for name in [
            *("SIN", "COS", "SQR", "EXP", "LOG", "LOG10", "TAN", "COT"),
            *("ASIN", "ATAN", "SINH", "COSH", "TANH", "ASINH", "ACOSH"),
            *("ATANH", "GAMMA", "LGAMM"),
        ]
    ]
    entries += [
        LibraryFunction("FIX", None, (s,), Type.INTEGER),
        LibraryFunction("FLOAT", None, (s,), Type.FLOAT),
        LibraryFunction("EVEN", None, (s,), Type.BOOLEAN),
        LibraryFunction("ODD", None, (s,), Type.BOOLEAN),
        LibraryFunction("LENGT", None, (v,), Type.INTEGER),
        LibraryFunction("ROW", None, (m,), Type.INTEGER),
        LibraryFunction("COL", None, (m,), Type.INTEGER),
        LibraryFunction("TRAN", None, (m,), m),
        LibraryFunction("INV", None, (m,), m),
        LibraryFunction("DET", None, (m,), Type.FLOAT),
        LibraryFunction("SOLN", None, (m, v), v),
        LibraryFunction("VSPAC", None, (v, s), v, explicit_only=True),
        LibraryFunction("MSPAC", None, (m, s, s), m, explicit_only=True),
        # SCRIBE and PRESCRIBE take any number of arguments, the last a
        # FORMAT (1967 p.41, p.46); their args are left empty here.
        LibraryFunction("SCRIB", None, (), s, explicit_only=True),
        LibraryFunction("PRESC", None, (), s, explicit_only=True),
        # CONTROL is in the 1967 vocabulary (p.8) but not described;
        # 1964's arguments (1964 p.14) are kept.
        LibraryFunction("CONTR", None, (s, s, s, s), s, explicit_only=True),
        # The statistics routines (`statistics`; LIB67 p.109, p.150,
        # p.104, p.112, p.47, p.134, p.118, p.135).
        LibraryFunction("MEAN", None, (v,), Type.FLOAT),
        LibraryFunction("STNDV", None, (v,), Type.FLOAT),
        LibraryFunction("MAX", None, (v,), Type.INTEGER),
        LibraryFunction("MIN", None, (v,), Type.INTEGER),
        LibraryFunction("CHISQ", None, (v, v), Type.FLOAT),
        LibraryFunction("QCONF", None, (v, v), Type.FLOAT),
        LibraryFunction("MODUL", None, (s, s), Type.INTEGER),
        LibraryFunction("RANDM", None, (s,), Type.FLOAT),
        # The vector and matrix routines of Task 9 (`matrices`, `forms`,
        # `plot`; LIB67 p.62, p.66, p.127, p.155, p.81, p.154, p.129).
        # ORTHOG's AP1 spelling is ORTHO.  The result of CONVL, CRCOR and
        # ORTHOG is floating (planner's call 89).
        LibraryFunction("CONVL", None, (v, v), v),
        LibraryFunction("CRCOR", None, (v, v, s), v),
        LibraryFunction("ORTHO", None, (m,), m),
        LibraryFunction("VREV", None, (v,), v, explicit_only=True),
        LibraryFunction("DIAG", None, (m, m, s), m, explicit_only=True),
        LibraryFunction("TTAKE", None, (m, s), m, explicit_only=True),
        LibraryFunction("PLOT", None, (v, v), s, explicit_only=True),
        # The routines of Task 10 (`forms`; LIB67 p.113, p.114, p.119,
        # p.125, p.26) take a variable number of arguments, checked by
        # `VARIABLE_ARGS_1967`; their args are left empty here.
        *(
            LibraryFunction(name, None, (), s, explicit_only=True)
            for name in ("MINDE", "MINSE", "MPATC", "MTAKE", "ATAKE")
        ),
        # The transforms of Task 19 (`transforms`; LIB67 p.85, p.86-87,
        # p.138, p.91, p.98; planner's call 91), whose arguments' types
        # `TRANSFORM_TYPES_1967` gives.
        LibraryFunction("FFT", None, (v, s, s), s, explicit_only=True),
        LibraryFunction("FFTC", None, (v, v, s, s, s), s, explicit_only=True),
        LibraryFunction("RTRAN", None, (v, s, s), s, explicit_only=True),
        LibraryFunction("FTRAN", None, (v, s, s, s, s, s), v),
        LibraryFunction("ITRAN", None, (v, s, s, s, s, s), v),
    ]
    return {e.name: e for e in entries}


VOCABULARY_1967 = frozenset(
    [
        # Transcribed from the image of 1967 p.8 (July 1968), column by
        # column.  ACCEPT, CATAKE and DPUNCH are printed with six letters;
        # the compiler keeps five (p.7), so they are ACCEP, CATAK and
        # DPUNC here.  FLEX is as printed (LIB67's routine is FLEXP).
        *("ACOSH", "ACCEP", "ARRAY", "ASIN", "ASINH", "ATAKE", "ATAN"),
        *("ATANH", "B1", "B2", "B3", "B4", "B5", "BCD", "BOOLE", "CADD"),
        *("CARTN", "CACSH", "CALL", "CASN", "CASNH", "CATAK", "CATN"),
        *("CATNH", "CC", "CCEXP", "CCOL", "CCONT", "CCOS", "CCOT"),
        *("CCSH", "CDET", "CDIV", "CEXP", "CFEXP", "CHISQ", "CINV"),
        *("CLENG", "CLOG", "CMADD", "CMCON", "CMCPY", "CMMPY", "CMPY"),
        *("CMSPA", "CMSUB", "CMTAK", "COL", "COMPL", "CONJ", "CONTR"),
        *("CONVL", "COS", "COSH", "COT", "CRCOR", "CROW", "CSIN"),
        *("CSMDV", "CSMMP"),
        *("CSOLN", "CSNH", "CSQR", "CSUB", "CTAN", "CTNH", "CTRAN"),
        *("CVSPA", "CXEXP", "DATA", "DEFIN", "DET", "DIAG", "DISPL"),
        *("DPUNC", "END", "EOV", "ERASE", "EVEN", "EXECU", "EXP"),
        *("FALSE", "FFT", "FFTC", "FIX", "FLEX", "FLOAT", "FOR", "FORMA"),
        "FTRAN",
        *("FUNCT", "FXEXP", "GAMMA", "GO", "IM", "INFER", "INPUT"),
        *("INTEG", "INV", "ITIME", "ITRAN", "LEAVE", "LENGT", "LET"),
        *("LGAMM", "LINCT", "LOG", "LOG10", "MADD", "MATRI", "MAX"),
        *("MCART", "MCMPL", "MCONJ", "MCOPY", "MEAN", "MFLT", "MIM"),
        *("MIN", "MINDE"),
        *("MINSE", "MITIM", "MMPY", "MOD", "MODUL", "MPATC", "MPOLA"),
        *("MPOWE", "MRE", "MSPAC", "MSUB", "MTAKE", "NEO", "NUMBE"),
        *("ODD", "ORTHO", "OUTPU", "PAGCT", "PAGE", "PLOT", "POLAR"),
        *("PRESC", "PRINT", "PUNCH", "QCONF", "RANDM", "RE", "READ"),
        *("REAL", "REM"),
        *("REPEA", "RESUL", "ROW", "RTRAN", "SCALA", "SCRIB", "SET"),
        *("SIN", "SINH", "SL", "SMDIV", "SMMPY", "SOLN", "SQR", "STNDV"),
        *("T4", "T5", "T6", "T7", "TAN", "TANH", "TITLE", "TRAN", "TRUE"),
        *("TTAKE", "VECTO", "VREV", "VSPAC", "Z"),
    ]
)
"""The names on 1967 p.8, which "may not be used by the coder as private
names", in their retained (five-character) spelling.  B6, I, PF, R, S, U
and X "may be used as private symbols in Genie language" (p.8), and IL is
not a 1967 name (planner's call 42)."""

_COMPLEX_1967 = frozenset(
    [
        # Complex scalar routines (LIB67 p.3-3.1) and complex matrix
        # routines (LIB67 p.6-7), as p.8 spells them, and the complex
        # forms p.8 lists that LIB67's index does not.
        *("RE", "IM", "CARTN", "POLAR", "MOD", "CONJ", "ITIME", "CSQR"),
        *("CEXP", "CLOG", "CSIN", "CCOS", "CTAN", "CCOT", "CASN", "CATN"),
        *("CSNH", "CCSH", "CTNH", "CASNH", "CACSH", "CATNH", "MCMPL"),
        *("CMCON", "ITRAN", "CMCPY", "CMADD", "CMSUB", "CMMPY", "CINV"),
        *("CTRAN", "CDET", "CSOLN", "CSMMP", "CSMDV", "MRE", "MIM"),
        *("MCART", "MPOLA", "MCONJ", "MITIM", "CADD", "CDIV", "CMPY"),
        *("CSUB", "CFEXP", "CXEXP", "CCEXP", "CCOL", "CROW", "CLENG"),
        *("CMSPA", "CMTAK", "CATAK", "CCONT", "CVSPA", "FFTC"),
    ]
)

# Names on p.8 that are not library routines: the language's words, its
# registers, and the library constants LINCT and PAGCT (LIB67 p.16),
# which are scalars, not routines (planner's call 29).
_NOT_ROUTINES_1967 = frozenset(
    [
        *("ACCEP", "ARRAY", "B1", "B2", "B3", "B4", "B5", "BCD", "BOOLE"),
        *("CC", "COMPL", "DATA", "DEFIN", "DISPL", "DPUNC", "END", "EOV"),
        *("ERASE", "EXECU", "FALSE", "FOR", "FORMA", "FUNCT", "GO"),
        *("INFER", "INPUT", "INTEG", "LEAVE", "LET", "LINCT", "MATRI"),
        *("NEO", "NUMBE", "OUTPU", "PAGCT", "PAGE", "PRINT", "PUNCH"),
        *("READ", "REAL", "REM", "REPEA", "RESUL", "SCALA", "SET", "SL"),
        *("T4", "T5", "T6", "T7", "TITLE", "TRUE", "VECTO", "Z"),
    ]
)

Z_ARGUMENTS_1967: dict[str, frozenset[int]] = {
    "PLOT": frozenset({1, 2}),
    "DIAG": frozenset({2}),
}
"""The vector or matrix arguments, counted from 1, that may be ``Z``,
"actually zero on the B6-list" (LIB67 p.129-130; planner's call 92):
PLOT's x or y values, and DIAG's B, "null if no eigenvectors desired"
(p.81).  A scalar argument may be ``Z`` anywhere."""

FLOATING_RESULT_1967 = frozenset({"CONVL", "CRCOR", "ORTHO"})
"""The 1967 routines whose vector or matrix result is floating whatever
their arguments' type: they float an integer operand first (LIB67 p.62,
p.66, p.127; planner's call 89)."""


_NUMBER = frozenset({Type.INTEGER, Type.FLOAT})
_COMPLEX = frozenset({Type.COMPLEX})
_BOOLEAN = frozenset({Type.BOOLEAN})

TRANSFORM_TYPES_1967: dict[str, tuple[frozenset[Type], ...]] = {
    # FFT(A,B,C): A the complex vector, in place; B the scale; C TRUE for
    # a negative exponent (LIB67 p.85).
    "FFT": (_COMPLEX, _NUMBER, _BOOLEAN),
    # FFTC(A,B,C,D,E): A the input vector, real or complex; B the output
    # vector, real or complex; C the scale; D TRUE for a transform; E
    # TRUE for a conjugate symmetric vector (LIB67 p.86-87).  An integer
    # A is read at its value; B takes floating words, so it may not be
    # integer.
    "FFTC": (
        _NUMBER | _COMPLEX,
        frozenset({Type.FLOAT, Type.COMPLEX}),
        _NUMBER,
        _BOOLEAN,
        _BOOLEAN,
    ),
    # RTRAN(A,B,C): A the complex vector, in place; B TRUE for a negative
    # exponent; C TRUE for a transform (LIB67 p.138).
    "RTRAN": (_COMPLEX, _BOOLEAN, _BOOLEAN),
    # FTRAN(A,B,C,D,E,F) and ITRAN(A,B,C,D,E,F): A the real time series
    # or the complex spectrum, then five "floating point scalar" limits
    # and the increment (LIB67 p.91, p.98), an integer read at its value.
    "FTRAN": (_NUMBER, *(_NUMBER,) * 5),
    "ITRAN": (_COMPLEX, *(_NUMBER,) * 5),
}
"""The type each argument of a transform may have (LIB67 p.85-87, p.91,
p.98, p.138; planner's call 91), keyed by AP1 spelling.  Their shapes are
their `LIBRARY_1967` entries'.  A transform has no complex form: its
complex arguments are its own, two words each on the B6-list (LIB67
p.17)."""

TRANSFORM_OUTPUTS_1967: dict[str, int] = {"FFT": 1, "RTRAN": 1, "FFTC": 2}
"""The argument, counted from 1, that each explicit transform writes: a
simple name (LIB67 p.18)."""

COMPLEX_RESULT_1967 = frozenset({"FTRAN"})
"""The real routines whose result is complex: FTRAN's complex vector, in
CSTAR (LIB67 p.91)."""


def _one_of(
    name: str, text: str, *forms: tuple[Shape, ...]
) -> Callable[[Sequence[Shape]], str | None]:
    """Return a checker that takes the argument shapes FORMS and refuses
    any other with ``NAME takes TEXT``.
    """

    def check(shapes: Sequence[Shape]) -> str | None:
        return None if tuple(shapes) in forms else f"{name} takes {text}"

    return check


def _take(
    name: str, page: str, most: int
) -> Callable[[Sequence[Shape]], str | None]:
    """Return MTAKE's or ATAKE's checker: A, then at most MOST scalars
    before the scalar N (LIB67 p.125, p.26).  MTAKE's A is a VECTOR with
    one dimension, a MATRIX with two or more, or an ARRAY; ATAKE's is an
    ARRAY, with at least three arguments between A and N (D1, Z, D1).
    """
    scalar = Shape.SCALAR
    fewest = 3 if name == "ATAKE" else 1

    def check(shapes: Sequence[Shape]) -> str | None:
        between = len(shapes) - 2
        allowed = (
            {Shape.ARRAY}
            if name == "ATAKE"
            else {Shape.VECTOR, Shape.MATRIX, Shape.ARRAY}
        )
        if (
            len(shapes) < 2
            or shapes[0] not in allowed
            or any(x is not scalar for x in shapes[1:])
            or not fewest <= between <= most
        ):
            what = (
                "an ARRAY" if name == "ATAKE" else "a vector, matrix or ARRAY"
            )
            return (
                f"{name} takes A, {what}, then {fewest} to {most} scalars "
                f"and N ({page})"
            )
        if shapes[0] is Shape.VECTOR and between != 1:
            return f"{name}: a vector has one dimension ({page})"
        if shapes[0] is Shape.MATRIX and between < 2:
            return f"{name}: a matrix has two or more dimensions ({page})"
        return None

    return check


def _variable_args() -> dict[str, Callable[[Sequence[Shape]], str | None]]:
    s, v, m = Shape.SCALAR, Shape.VECTOR, Shape.MATRIX
    return {
        "MINDE": _one_of(
            "MINDEX",
            "(i,b,V) for a vector or (ir,br,ic,bc,M) for a matrix "
            "(LIB67 p.113)",
            (s, s, v),
            (s, s, s, s, m),
        ),
        "MINSE": _one_of(
            "MINSERT",
            "(n,r,V) for a vector or (n,r,k,M) for a matrix (LIB67 p.114)",
            (s, s, v),
            (s, s, s, m),
        ),
        # [what], [from], [to]: m, i, FV, k, TV; 1,m or n,1, i, FV, k, l,
        # TM; 1,m or n,1, i, j, FM, k, TV; n,m, i, j, FM, k, l, TM.
        "MPATC": _one_of(
            "MPATCH",
            "([what],[from],[to]): from i,FV or i,j,FM, to k,TV or "
            "k,l,TM, and [what] m for a vector to a vector, else two "
            "numbers (LIB67 p.119)",
            (s, s, v, s, v),
            (s, s, s, v, s, s, m),
            (s, s, s, s, m, s, v),
            (s, s, s, s, m, s, s, m),
        ),
        "MTAKE": _take("MTAKE", "LIB67 p.125", 5),
        "ATAKE": _take("ATAKE", "LIB67 p.26", 6),
    }


VARIABLE_ARGS_1967: dict[str, Callable[[Sequence[Shape]], str | None]] = (
    _variable_args()
)
"""The 1967 routines whose number of arguments varies, each with the
checker of its arguments' shapes, which returns an error text or None
(LIB67 p.113, p.114, p.119, p.125, p.26; planner's call 94).  The
stand-ins read the B6-list backward from the last argument (`forms`),
so no count word is pushed, as LIB67 p.17 has none."""


GENERIC_COMPLEX: dict[str, str] = {
    # The software routines (LIB67 p.8-9) and the matrix routines (p.4-5)
    # marked with a dagger, "if argument is complex, corresponding complex
    # routine will be used", and CCONTROL, "application of SPIREL to
    # complex item" (p.9).
    "LENGT": "CLENG",
    "ROW": "CROW",
    "COL": "CCOL",
    "VSPAC": "CVSPA",
    "MSPAC": "CMSPA",
    "MTAKE": "CMTAK",
    "ATAKE": "CATAK",
    "CONTR": "CCONT",
    "INV": "CINV",
    "TRAN": "CTRAN",
    "DET": "CDET",
    "SOLN": "CSOLN",
    # The scalar routines with a complex routine (LIB67 p.1-3.1).
    "SQR": "CSQR",
    "EXP": "CEXP",
    "LOG": "CLOG",
    "SIN": "CSIN",
    "COS": "CCOS",
    "TAN": "CTAN",
    "COT": "CCOT",
    "ASIN": "CASN",
    "ATAN": "CATN",
    "SINH": "CSNH",
    "COSH": "CCSH",
    "TANH": "CTNH",
    "ASINH": "CASNH",
    "ACOSH": "CACSH",
    "ATANH": "CATNH",
}
"""The generic library names a complex argument switches to their complex
form, in AP1 spelling (planner's call 110; LIB67 p.1-9).  Analysis
rewrites the call; a complex argument to any other library routine but
SCRIBE and PRESCRIBE is an error."""

GENERIC_NONSCALAR: dict[str, str] = {
    "RE": "MRE",
    "IM": "MIM",
    "CONJ": "MCONJ",
    "POLAR": "MPOLA",
    "CARTN": "MCART",
    "ITIME": "MITIM",
}
"""The complex scalar routines a vector or matrix argument switches to
their complex matrix form: "if argument is vector or matrix,
corresponding complex matrix routine will be used" (LIB67 p.3.1, p.7;
planner's call 110).  MOD has none."""


def _complex_forms() -> dict[str, LibraryFunction]:
    s, v, m = Shape.SCALAR, Shape.VECTOR, Shape.MATRIX
    c, f = Type.COMPLEX, Type.FLOAT
    entries = [
        LibraryFunction(GENERIC_COMPLEX[name], None, (s,), c)
        for name in [
            *("SQR", "EXP", "LOG", "SIN", "COS", "TAN", "COT", "ASIN"),
            *("ATAN", "SINH", "COSH", "TANH", "ASINH", "ACOSH", "ATANH"),
        ]
    ]
    entries += [
        LibraryFunction("CLENG", None, (v,), Type.INTEGER),
        LibraryFunction("CROW", None, (m,), Type.INTEGER),
        LibraryFunction("CCOL", None, (m,), Type.INTEGER),
        LibraryFunction("CVSPA", None, (v, s), v, explicit_only=True),
        LibraryFunction("CMSPA", None, (m, s, s), m, explicit_only=True),
        LibraryFunction("CCONT", None, (s, s, s, s), s, explicit_only=True),
        LibraryFunction("CINV", None, (m,), m),
        LibraryFunction("CTRAN", None, (m,), m),
        LibraryFunction("CDET", None, (m,), c),
        LibraryFunction("CSOLN", None, (m, v), v),
        # CMTAKE and CATAKE take MTAKE's and ATAKE's arguments, checked by
        # `VARIABLE_ARGS_1967`.
        LibraryFunction("CMTAK", None, (), s, explicit_only=True),
        LibraryFunction("CATAK", None, (), s, explicit_only=True),
        # The complex scalar routines (LIB67 p.3), whose result is real for
        # RE, IM and MOD, and their matrix forms (p.7).
        *(LibraryFunction(n, None, (s,), f) for n in ("RE", "IM", "MOD")),
        *(
            LibraryFunction(n, None, (s,), c)
            for n in ("CONJ", "POLAR", "CARTN", "ITIME")
        ),
        # The complex matrix routines of GENERIC_NONSCALAR (LIB67 p.7),
        # which take a vector or a matrix and give one of its shape, real
        # for MRE and MIM (p.122, p.111): `analyse_complex` checks them.
        *(
            LibraryFunction(n, None, (m,), m)
            for n in ("MRE", "MIM", "MCONJ", "MPOLA", "MCART", "MITIM")
        ),
    ]
    return {e.name: e for e in entries}


COMPLEX_FORMS_1967: dict[str, LibraryFunction] = _complex_forms()
"""The complex routines analysis switches a generic call to, and the
complex scalar routines RE, IM, MOD, CONJ, POLAR, CARTN and ITIMES (LIB67
p.3-9), keyed by AP1 spelling.  A non-scalar result is complex; a scalar
result has its entry's type.  The matrix forms of `GENERIC_NONSCALAR`
keep their argument's shape, real for MRE and MIM and complex for the
others, whatever their entry says."""

COMPLEX_PARTS_1967 = frozenset(
    {"RE", "IM", "MOD", "CONJ", "POLAR", "CARTN", "ITIME"}
)
"""The complex scalar routines, "functions of a single complex argument"
(LIB67 p.3), which a program names itself."""

SPECIAL_1967 = frozenset(
    {"MADD", "MSUB", "MMPY", "MCOPY", "MFLT", "SMMPY", "SMDIV", "MPOWE"}
    | {"FXEXP", "FLEX"}
    # The complex ones (LIB67 p.3.1, p.4, p.6: "special").
    | {"CADD", "CSUB", "CMPY", "CDIV", "CXEXP", "CFEXP", "CCEXP", "MCMPL"}
    | {"CMCPY", "CMADD", "CMSUB", "CMMPY", "CSMMP", "CSMDV", "CMCON"}
)
"""LIB67's routines for special execution, which the compiler calls and a
user may not name: "In the Genie language only function execution may be
specified" (LIB67 p.18; planner's call 79).  FLEX is p.8's spelling of
LIB67's FLEXP.  The complex special routines (LIB67 p.3.1, p.4 MCMPL,
p.5 CMCON, p.6) are the compiler's too."""

LIBRARY_1967: dict[str, LibraryFunction] = _entries_1967() | COMPLEX_FORMS_1967
"""The 1967 library functions this milestone implements, keyed by AP1
spelling: the real ones, then the complex functions of `COMPLEX_FORMS_1967`
(LIB67 p.3-9).  Each is called by name (``codeword`` None)."""

FAST_PARAMETERS_1967 = frozenset({"T4", "T5", "T6", "B3", "B4", "B5", "Z"})
"""The registers a 1967 program's single "fast" parameter may be
(planner's call 41): 1964's, and Z, which EXAMPLE3(Z) uses (1967 p.68,
p.70 word 1)."""

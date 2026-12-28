"""SCOPE, GENIE's oscilloscope plotter (102726235 p.48-62).

The transcription: ``programs/genie/scope.ap1`` assembles to the octal
that ships in ``r1_emulator/data``, word for word.  Loading: a run whose
programs call SCOPE gets it, with *120 and BINDC (planner's call 138).
Behaviour: compiled calls of SCOPE are checked against a model of the
write-ups, p.30-31 and p.48-49 (call 141); where the code differs, the
tests follow the code, and ``programs/genie/scope.md`` says how.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field
from importlib.resources import files
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from r1_emulator import octfile
from r1_emulator.asm import assemble
from r1_emulator.cli import main
from r1_emulator.cpu import Halt, Machine
from r1_emulator.genie import run as genie_run
from r1_emulator.genie.bindc import BINDC, bindc_text
from r1_emulator.genie.run import RunResult, run_1964, run_1967
from r1_emulator.genie.scope import FIGDSP, GRAPH, calls_scope, load_scope
from r1_emulator.scope import Point, Scope, coordinate
from r1_emulator.spirel import GenieSpirel1964, Spirel1968
from r1_emulator.word import float_value, oc_to_int, to_octal

from .support.genie import compile64, compile67

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from r1_emulator.genie.compiler import CompiledSet
    from r1_emulator.genie.objfile import CompiledProgram
    from r1_emulator.spirel import GenieSpirel

SOURCE = Path(__file__).parent.parent / "programs" / "genie" / "scope.ap1"


def scope_octal() -> dict[int, int]:
    text = files("r1_emulator").joinpath("data/genie-scope.oct").read_text()
    return octfile.parse(text)


def figdsp_octal() -> dict[int, int]:
    data = files("r1_emulator").joinpath("data/spirel-120-figdsp.oct")
    return octfile.parse(data.read_text())


def test_source_reassembles_to_the_octal() -> None:
    want = scope_octal()
    got = assemble(SOURCE.read_text()).words
    assert {a: to_octal(w) for a, w in got.items()} == {
        a: to_octal(w) for a, w in want.items()
    }


def test_octal_is_the_listings_length() -> None:
    words = scope_octal()
    assert min(words) == 1
    assert max(words) == 0o575
    assert len(words) == 0o575


def test_known_words() -> None:
    """Words read from the octal pages (p.57-62)."""
    words = scope_octal()
    assert to_octal(words[1]) == "07 20001 10 4001 00021"  # T7 STO TSEV
    assert to_octal(words[0o24]) == "10 01000 02 4400 00136"  # GRAPH: SAVE
    assert to_octal(words[0o344]) == "00 00400 00 0000 00000"  # DELTA, 2**41
    assert to_octal(words[0o452]) == "77 37777 77 7777 77777"  # DONE
    assert to_octal(words[0o556]) == "45 01000 47 4200 00000"  # B5 TRA PF
    assert all(words[a] == 0 for a in range(0o557, 0o576))


# Loading (planner's call 138).  Y against its index, with axes and
# labels (A = Lx = Ly = 1, G = 1), so that *120 and BINDC run too.
CALLS_SCOPE = """\
    DEFINE
    VECTOR YV
    FUNCTION SCOPE
RUNSC(DUMMY).=SEQ
    DATA YV
    EXECUTE SCOPE(+1101,+1111,YV,3)
END
    DEFINE
LEAVE
"""
SCOPE_DATA = "5, -1.0, -0.5, 0.0, 0.5, 1.0\n"

# The same call, with the user's own SCOPE in the compile.
OWN_SCOPE = """\
    DEFINE
    FUNCTION SCOPE
SCOPE(W).=SEQ
    Q = W
END
RUNSC(DUMMY).=SEQ
    EXECUTE SCOPE(1.0)
END
    DEFINE
LEAVE
"""

NO_CALL = """\
    DEFINE
RUNSC(DUMMY).=SEQ
    Q = 1.0
END
    DEFINE
LEAVE
"""

COMPILERS = [
    pytest.param(compile64, id="1964"),
    pytest.param(compile67, id="1967"),
]


def run_genie(
    compile_text: Callable[[str], CompiledSet], text: str, data: str = ""
) -> RunResult[GenieSpirel1964] | RunResult[Spirel1968]:
    programs = compile_text(text).programs
    if compile_text is compile64:
        return run_1964(programs, data=data, entry="RUNSC")
    return run_1967(programs, data=data, entry="RUNSC")


@pytest.mark.parametrize("compile_text", COMPILERS)
def test_a_call_loads_scope_figdsp_and_bindc(
    compile_text: Callable[[str], CompiledSet],
) -> None:
    result = run_genie(compile_text, CALLS_SCOPE, SCOPE_DATA)
    assert result.halt is Halt.HTR, result.detail
    s = result.spirel
    mem = s.machine.mem
    vt = s.lookup("SCOPE")
    assert vt is not None
    assert mem[vt] == mem[GRAPH] != 0
    first, length = s.block(GRAPH)
    assert length == 0o575
    assert mem[first + 0o23] == scope_octal()[0o24]  # GRAPH: SAVE
    assert s.block(FIGDSP)[1] == max(figdsp_octal())
    assert BINDC in s.stand_ins
    assert {"scope-load", "bindc-form"} <= result.reconstructions
    points = [p for frame in s.machine.scope.frames() for p in frame]
    assert len(points) > 5  # the five data points, axes and labels


@pytest.mark.parametrize("layout", [GenieSpirel1964, Spirel1968])
def test_load_scope_places_the_blocks(
    layout: type[GenieSpirel1964 | Spirel1968],
) -> None:
    s = layout()
    programs = compile64(CALLS_SCOPE).programs
    assert load_scope(s, programs)
    mem = s.machine.mem
    for number, octal in ((GRAPH, scope_octal()), (FIGDSP, figdsp_octal())):
        first, length = s.block(number)
        assert length == max(octal)
        assert mem[first : first + length] == [
            octal.get(k, 0) for k in range(1, length + 1)
        ]
    vt = s.lookup("SCOPE")
    assert vt is not None
    assert mem[vt] == mem[GRAPH]
    assert s.reconstructions_used == {"scope-load"}
    assert not load_scope(layout(), compile64(NO_CALL).programs)


@pytest.mark.parametrize("compile_text", COMPILERS)
def test_no_call_loads_nothing(
    compile_text: Callable[[str], CompiledSet],
) -> None:
    result = run_genie(compile_text, NO_CALL)
    assert result.halt is Halt.HTR, result.detail
    s = result.spirel
    assert s.lookup("SCOPE") is None
    assert s.machine.mem[GRAPH] == s.machine.mem[FIGDSP] == 0
    assert BINDC not in s.stand_ins
    assert "scope-load" not in result.reconstructions


@pytest.mark.parametrize("compile_text", COMPILERS)
def test_the_users_scope_wins(
    compile_text: Callable[[str], CompiledSet],
) -> None:
    programs = compile_text(OWN_SCOPE).programs
    assert not calls_scope(programs)
    assert calls_scope([p for p in programs if p.name != "SCOPE"])
    result = run_genie(compile_text, OWN_SCOPE)
    assert result.halt is Halt.HTR, result.detail
    s = result.spirel
    assert s.machine.mem[GRAPH] == s.machine.mem[FIGDSP] == 0
    assert BINDC not in s.stand_ins
    assert "scope-load" not in result.reconstructions
    assert not any(s.machine.scope.frames())


def test_cli_notes_the_load(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = tmp_path / "plot.genie"
    source.write_text(CALLS_SCOPE)
    data = tmp_path / "plot.data"
    data.write_text(SCOPE_DATA)
    args = ["genie", str(source), "--era", "1963", "--run", "--data"]
    assert main([*args, str(data)]) == 0
    err = capsys.readouterr().err.splitlines()
    assert "scope-load" in err[-1]
    assert "bindc-form" in err[-1]


# ------------------------------------------------- the write-up's model
#
# Planner's call 141: SCOPE is checked against *123's write-up (p.30-31)
# and SCOPE's own (p.48-49), not against its code.  The model below is
# written from those pages.  Where they leave something open, the
# model's reading is said at the place; where the code differs from the
# write-up, the test follows the code and says so, and the difference is
# in ``programs/genie/scope.md``.

#: The screen is the -1 to +1 square (reconstruction scope-coordinates).
#: A range maps onto it edge to edge: p.31 has the labels "centered at
#: edges of screen", at the range's ends, and eleven grid rows "from one
#: edge of the screen to the other".
POINT_TOLERANCE = 1e-9
#: The grid steps 0.2 a row; the code's sums are good to about 1e-6.
GRID_TOLERANCE = 1e-5
#: The axes are lines; the write-up does not say how close their dots
#: are.  The model asks for no gap wider than this.
AXIS_GAP = 1 / 32
#: *120's grid of (lines, positions) for each size (p.16).
FIGDSP_SIZES = [(6, 9), (12, 18), (18, 27), (24, 36), (30, 45)]
#: A short decimal field is nine characters (p.15).
SHORT = 9
#: What T7 holds as SCOPE is entered (`run_scope`).
T7_MARK = 0o12345670123456701


@dataclass(frozen=True)
class Options:
    """The digits of +RxRyPD and +AGLxLy (p.48; their meanings p.30-31)."""

    rx: int
    ry: int
    p: int
    d: int
    a: int
    g: int
    lx: int
    ly: int

    @classmethod
    def of(cls, first: int, second: int) -> Options:
        """Return the options of the two 4-digit octal numbers."""
        return cls(
            *(first >> k & 7 for k in (9, 6, 3, 0)),
            *(second >> k & 7 for k in (9, 6, 3, 0)),
        )


@dataclass(frozen=True)
class Label:
    """One label: which axis and end, and the value it shows."""

    axis: str
    end: str
    value: float
    #: Whether the write-up makes it short octal: X's labels against an
    #: index, and the minimum, zero, of a range of positive values.
    octal: bool = False


@dataclass
class Picture:
    """What the write-up says SCOPE draws."""

    xrange: tuple[float, float]
    yrange: tuple[float, float]
    data: list[tuple[float, float]]
    projections: list[tuple[float, float]]
    grid: list[tuple[float, float]]
    #: Each axis drawn: ("x", Y) for the X axis along y = Y, ("y", X) for
    #: the Y axis along x = X.
    axes: list[tuple[str, float]]
    labels: list[Label]


def rounded_span(span: float) -> float:
    """Return 1, 2 or 5 times a power of ten, just >= SPAN (p.30)."""
    k = math.floor(math.log10(span))
    for power in (k - 1, k, k + 1):
        for step in (1, 2, 5):
            if step * 10.0**power >= span * (1 - 1e-12):
                return step * 10.0**power
    raise AssertionError(span)  # pragma: no cover


def model_range(
    r: int,
    values: Sequence[float],
    given: tuple[float, float] | None,
    *,
    integer: bool = False,
) -> tuple[float, float]:
    """Return the range R gives VALUES (p.30, Rx and Ry 0-7).

    INTEGER is for the index, whose range is integers (p.30).
    """
    match r & 3:
        case 0:
            lo, hi = 0.0, max(values)
        case 1:
            hi = max(abs(v) for v in values)
            lo = -hi
        case 2:
            lo, hi = min(values), max(values)
        case _:
            assert given is not None
            lo, hi = given
    if r & 4:
        span = rounded_span(hi - lo)
        if r & 3 == 0:  # positive values: the minimum stays zero (p.31)
            hi = span
        else:
            # The write-up says only that the "total range" grows.  The
            # model grows it about its middle, which keeps 1's range
            # symmetric.
            middle = (lo + hi) / 2
            lo, hi = middle - span / 2, middle + span / 2
            if integer:
                # CODE (scope.md, "ranges"): the write-up does not say
                # how an index's range grows.  SCOPE moves a half-integer
                # minimum up to a whole number (FIXRD).
                lo = math.floor(lo + 0.5)
                hi = lo + span
    return lo, hi


def place(v: float, lo: float, hi: float) -> float:
    """Return where V falls on the screen, -1 to +1, for the range."""
    return 2 * (v - lo) / (hi - lo) - 1


def grid_rows(axis: float | None) -> list[float]:
    """Return the rows of grid points parallel to an axis (p.31).

    With the axis on the screen, one row lies along it and the rest
    follow at the same spacing, ten in all as a rule; with it off, eleven
    go from edge to edge.  Eleven rows edge to edge are 0.2 apart, and
    the model keeps that spacing for ten.  A row that falls on an edge is
    kept, so the "usual maximum" of ten becomes eleven when the axis is
    a whole number of rows from both edges.
    """
    if axis is None:
        return [-1 + 0.2 * k for k in range(11)]
    rows = [axis + 0.2 * k for k in range(-10, 11)]
    return [r for r in rows if -1 - GRID_TOLERANCE <= r <= 1 + GRID_TOLERANCE]


def model(
    opts: Options,
    xs: Sequence[float] | None,
    ys: Sequence[float],
    xgiven: tuple[float, float] | None = None,
    ygiven: tuple[float, float] | None = None,
) -> Picture:
    """Return what the write-up says SCOPE draws.

    XS is None for Y against its index, which runs 1 to n.
    """
    xvalues = (
        list(xs)
        if xs is not None
        else [float(k) for k in range(1, len(ys) + 1)]
    )
    xlo, xhi = model_range(opts.rx, xvalues, xgiven, integer=xs is None)
    ylo, yhi = model_range(opts.ry, ys, ygiven)
    # "If any data points lie outside the range specified, they (and
    # their projections) are omitted" (p.31).
    kept = [
        (place(x, xlo, xhi), place(y, ylo, yhi))
        for x, y in zip(xvalues, ys, strict=True)
        if xlo <= x <= xhi and ylo <= y <= yhi
    ]
    # The X axis is the line y = 0; it is on the screen if 0 is in Y's
    # range.  An axis off the screen is not drawn, nor are projections
    # along it (p.30).
    x_axis = place(0.0, ylo, yhi) if ylo <= 0 <= yhi else None
    y_axis = place(0.0, xlo, xhi) if xlo <= 0 <= xhi else None
    projections = []
    if opts.p & 1 and x_axis is not None:
        projections += [(x, x_axis) for x, _ in kept]
    if opts.p & 2 and y_axis is not None:
        projections += [(y_axis, y) for _, y in kept]
    axes = []
    if opts.a & 1 and x_axis is not None:
        axes.append(("x", x_axis))
    if opts.a & 2 and y_axis is not None:
        axes.append(("y", y_axis))
    grid = (
        [(x, y) for x in grid_rows(y_axis) for y in grid_rows(x_axis)]
        if opts.g
        else []
    )
    labels = []
    for axis, digit, r, lo, hi in (
        ("x", opts.lx, opts.rx, xlo, xhi),
        ("y", opts.ly, opts.ry, ylo, yhi),
    ):
        octal = axis == "x" and xs is None
        if digit & 1:
            labels.append(Label(axis, "min", lo, octal or r & 3 == 0))
        if digit & 2:
            labels.append(Label(axis, "max", hi, octal))
    return Picture(
        (xlo, xhi),
        (ylo, yhi),
        kept if opts.d else [],
        projections,
        grid,
        axes,
        labels,
    )


# ------------------------------------------------------ running SCOPE


@dataclass(frozen=True)
class LabelCall:
    """One call of *120: (T7) and (B1)-(B4) (p.15-16)."""

    t7: int
    mode: int
    line: int
    position: int
    size: int

    def field(self) -> str:
        """Return the nine characters of mode 4's field (p.15)."""
        text = bindc_text(self.t7)
        return text[:6] + text[-3:] if "." in text else text[-SHORT:]

    def cells(self) -> dict[int, str]:
        """Return the field's characters that are not blank, by the
        position *120 draws them at, on the screen or off it.
        """
        start = oc_to_int(self.position, 15)
        return {start + k: c for k, c in enumerate(self.field()) if c != " "}


@dataclass
class Run:
    """A GENIE program run that calls SCOPE once, and what SCOPE did."""

    result: RunResult[GenieSpirel1964] | RunResult[Spirel1968] | None = None
    points: list[tuple[float, float]] = field(default_factory=list)
    label_dots: int = 0
    labels: list[LabelCall] = field(default_factory=list)
    #: (T7, B6) as SCOPE was entered and as it returned.
    entered: tuple[int, int] | None = None
    returned: tuple[int, int] | None = None


def run_scope(
    monkeypatch: pytest.MonkeyPatch,
    compile_text: Callable[[str], CompiledSet],
    text: str,
    data: str,
) -> Run:
    """Run TEXT and record SCOPE's points, its calls of *120 and the
    registers it leaves.

    A point plotted by an order in *120's block is a label's; the rest
    are SCOPE's own.
    """
    blocks: dict[int, tuple[int, int]] = {}
    state = {"last": -1, "return": -1}
    run = Run()

    real_load = load_scope

    def load(s: GenieSpirel, programs: Sequence[CompiledProgram]) -> bool:
        loaded = real_load(s, programs)
        if loaded:
            blocks[GRAPH] = s.block(GRAPH)
            blocks[FIGDSP] = s.block(FIGDSP)
        return loaded

    real_fetch = Machine._fetch_field

    def fetch(m: Machine) -> bool:
        cc = m.cc
        if blocks:
            if cc == blocks[GRAPH][0] and run.entered is None:
                # Compiled code calls with T7 zero; plant a value that
                # SCOPE must give back (p.48, *123 takes T7).
                m.a[7] = T7_MARK
                run.entered = (m.a[7], m.b[6])
                state["return"] = state["last"] + 1
            elif cc == state["return"] and run.returned is None:
                run.returned = (m.a[7], m.b[6])
            elif cc == blocks[FIGDSP][0]:
                mode, line, position, size = m.b[1:5]
                run.labels.append(
                    LabelCall(m.a[7], mode, line, position, size)
                )
        state["last"] = cc
        return real_fetch(m)

    real_plot = Scope.plot

    def plot(scope: Scope, u: int, s: int) -> None:
        first, length = blocks[FIGDSP]
        if first <= state["last"] < first + length:
            run.label_dots += 1
        else:
            point = Point(coordinate(u), coordinate(s)).unit()
            run.points.append(point)
        real_plot(scope, u, s)

    monkeypatch.setattr(genie_run, "load_scope", load)
    monkeypatch.setattr(Machine, "_fetch_field", fetch)
    monkeypatch.setattr(Scope, "plot", plot)
    result = run_genie(compile_text, text, data)
    monkeypatch.undo()
    assert result.halt is Halt.HTR, result.detail
    run.result = result
    return run


def scope_program(args: str, *, let: str = "") -> str:
    """Return a program that reads XVEC and YVEC and calls SCOPE(ARGS)."""
    return f"""\
    DEFINE
    VECTOR XVEC
    VECTOR YVEC
    FUNCTION SCOPE
RUNSC(DUMMY).=SEQ
    DATA XVEC
    DATA YVEC
{let}    EXECUTE SCOPE({args})
END
    DEFINE
LEAVE
"""


def vector_data(values: Sequence[float]) -> str:
    """Return DATA's line for a vector of VALUES."""
    return f"{len(values)}, " + ", ".join(f"{v:.6f}" for v in values) + "\n"


def take(
    points: list[tuple[float, float]],
    want: Sequence[tuple[float, float]],
    tolerance: float,
    what: str,
    avoid: Callable[[tuple[float, float]], bool] = lambda _: False,
) -> None:
    """Remove a point of POINTS near each of WANT, or fail.

    A point for which AVOID is true is taken only if no other will do.
    """
    for wx, wy in want:
        near = [
            k
            for k, (x, y) in enumerate(points)
            if abs(x - wx) <= tolerance and abs(y - wy) <= tolerance
        ]
        if not near:
            pytest.fail(f"no {what} point near ({wx:.6f}, {wy:.6f})")
        del points[min(near, key=lambda k: avoid(points[k]))]


def check_axis(points: Sequence[float], name: str) -> None:
    """Check that POINTS, the dots along one axis, run edge to edge."""
    along = sorted(points)
    assert along, f"no {name} axis"
    assert along[0] <= -1 + AXIS_GAP, name
    assert along[-1] >= 1 - AXIS_GAP, name
    gaps = [b - a for a, b in itertools.pairwise(along)]
    assert max(gaps) <= AXIS_GAP, name


def check_points(run: Run, picture: Picture) -> None:
    """Check SCOPE's own points against the model: data, projections and
    grid where the model puts them, and nothing else but the axes.
    """
    points = list(run.points)
    take(points, picture.data, POINT_TOLERANCE, "data")
    take(points, picture.projections, POINT_TOLERANCE, "projection")

    def on_axis(p: tuple[float, float]) -> bool:
        return any(
            abs(p[1 if name == "x" else 0] - at) <= POINT_TOLERANCE
            for name, at in picture.axes
        )

    # A grid row along an axis is the code's sum, off it by about 1e-6:
    # the axis's own dots are left for the axis.
    take(points, picture.grid, GRID_TOLERANCE, "grid", on_axis)
    for name, at in picture.axes:
        index = 1 if name == "x" else 0
        on = [p for p in points if abs(p[index] - at) <= POINT_TOLERANCE]
        check_axis([p[1 - index] for p in on], name)
        points = [p for p in points if p not in on]
    extra = ", ".join(f"({x:.7f}, {y:.7f})" for x, y in points[:10])
    assert not points, (
        f"{len(points)} points the write-up does not draw: {extra}"
    )


def check_labels(run: Run, picture: Picture) -> None:
    """Check SCOPE's calls of *120 against the model's labels (p.31).

    The write-up's labels are short decimal, "centered at edges of
    screen": X's at the left and right, Y's at the bottom and top.
    """
    assert len(run.labels) == len(picture.labels)
    if not picture.labels:
        assert run.label_dots == 0
        return
    for call in run.labels:
        lines, positions = FIGDSP_SIZES[call.size]
        cells = call.cells()
        assert cells, call
        first, last = min(cells), max(cells)
        assert first >= 1, call  # nothing cut off
        assert last <= positions, call
        # DIFFERENCE (scope.md, "labels"): every label is mode 4, short
        # decimal.  The write-up has short octal for X against an index,
        # and for the minimum of a range of positive values.
        assert call.mode == 4
        if call.line in (lines // 2, lines // 2 + 1):
            axis = "x"
            start = oc_to_int(call.position, 15)
            if start <= positions // 2:
                end = "min"
                # DIFFERENCE (scope.md, "labels"): the field of an
                # integer of up to two digits is moved left, so that its
                # sign and digits start at the edge; a larger one's is
                # not, and its digits stand off the edge.
                if "." in call.field():
                    assert first == 1, call
                elif abs(int(call.field())) <= 99:
                    assert first <= 2, call
                else:
                    assert start == 1, call
            else:
                assert last == positions, call
                end = "max"
        else:
            axis = "y"
            end = "min" if call.line == lines else "max"
            if end == "max":
                assert call.line == 1, call
            # The field is centred.  DIFFERENCE (scope.md, "labels"): an
            # integer's digits are at the field's right, so the zero of a
            # positive Y range shows right of centre.
            middle = oc_to_int(call.position, 15) + (SHORT - 1) / 2
            assert abs(middle - (positions + 1) / 2) <= 1, call
        want = next(
            (
                lab
                for lab in picture.labels
                if (lab.axis, lab.end) == (axis, end)
            ),
            None,
        )
        assert want is not None, call
        text = bindc_text(call.t7)
        got = float_value(call.t7) if "." in text else int(text)
        assert math.isclose(got, want.value, rel_tol=1e-9, abs_tol=1e-9), (
            call,
            want,
        )
        # DIFFERENCE (scope.md, "labels"): where the write-up has a
        # short octal label, the code passes an integer, which mode 4
        # shows in decimal.
        assert ("." not in bindc_text(call.t7)) == want.octal, call


# ------------------------------------------------- SCOPE against the model

XS = [-2.0, -1.0, 0.5, 1.0, 2.0]
YS = [-1.0, -0.5, 0.25, 0.5, 1.0]
#: Positive values, away from zero, so that the ranges 2 and 6 differ
#: from 0 and 4.
XP = [0.3, 1.0, 2.5, 3.0, 4.7]
YP = [0.1, 0.5, 0.25, 0.5, 1.3]
#: Given ranges for Rx, Ry = 3 or 7, which leave points out (p.31's
#: "blown up").
XGIVEN = (-1.5, 1.5)
YGIVEN = (-0.6, 0.8)


def check(
    monkeypatch: pytest.MonkeyPatch,
    compile_text: Callable[[str], CompiledSet],
    args: str,
    picture: Picture,
    *,
    xs: Sequence[float] | None,
    ys: Sequence[float],
) -> Run:
    """Run SCOPE(ARGS) on XS (if any) and YS, and check it against
    PICTURE.
    """
    data = (
        vector_data(xs) if xs is not None else vector_data([0.0])
    ) + vector_data(ys)
    run = run_scope(monkeypatch, compile_text, scope_program(args), data)
    check_points(run, picture)
    check_labels(run, picture)
    return run


def given_args(r: int, given: tuple[float, float]) -> list[str]:
    """Return the range values SCOPE takes for R, if any (p.48)."""
    return [f"{v:.1f}" for v in given] if r & 3 == 3 else []


def call_args(
    first: int,
    second: int,
    *,
    xvec: bool,
    xgiven: list[str],
    ygiven: list[str],
) -> str:
    """Return SCOPE's arguments, with i."""
    args = [
        *(["XVEC"] if xvec else []),
        f"+{first:04o}",
        f"+{second:04o}",
        "YVEC",
        *xgiven,
        *ygiven,
    ]
    return ", ".join([*args, str(len(args))])


@pytest.mark.parametrize("compile_text", COMPILERS)
def test_y_against_its_index(
    monkeypatch: pytest.MonkeyPatch, compile_text: Callable[[str], CompiledSet]
) -> None:
    opts = Options.of(0o1101, 0o3000)
    check(
        monkeypatch,
        compile_text,
        "+1101, +3000, YVEC, 3",
        model(opts, None, YS),
        xs=None,
        ys=YS,
    )


@pytest.mark.parametrize("compile_text", COMPILERS)
def test_x_against_y(
    monkeypatch: pytest.MonkeyPatch, compile_text: Callable[[str], CompiledSet]
) -> None:
    args = "XVEC, +3301, +3000, YVEC, -2.0, 2.0, -1.0, 1.0, 8"
    picture = model(
        Options.of(0o3301, 0o3000), XS, YS, (-2.0, 2.0), (-1.0, 1.0)
    )
    check(monkeypatch, compile_text, args, picture, xs=XS, ys=YS)


@pytest.mark.parametrize("compile_text", COMPILERS)
@pytest.mark.parametrize("r", range(8))
@pytest.mark.parametrize(
    ("xs", "ys"), [(XS, YS), (XP, YP)], ids=["signed", "positive"]
)
def test_ranges(
    monkeypatch: pytest.MonkeyPatch,
    compile_text: Callable[[str], CompiledSet],
    r: int,
    xs: list[float],
    ys: list[float],
) -> None:
    """Rx and Ry 0-7, with axes and both labels of each (p.30-31)."""
    first, second = r << 9 | r << 6 | 1, 0o3033
    xgiven, ygiven = given_args(r, XGIVEN), given_args(r, YGIVEN)
    args = call_args(first, second, xvec=True, xgiven=xgiven, ygiven=ygiven)
    known = r & 3 == 3
    picture = model(
        Options.of(first, second),
        xs,
        ys,
        XGIVEN if known else None,
        YGIVEN if known else None,
    )
    check(monkeypatch, compile_text, args, picture, xs=xs, ys=ys)


@pytest.mark.parametrize("compile_text", COMPILERS)
@pytest.mark.parametrize("rx", range(8))
def test_index_ranges(
    monkeypatch: pytest.MonkeyPatch,
    compile_text: Callable[[str], CompiledSet],
    rx: int,
) -> None:
    """Rx 0-7 against the index, whose given range is integers (p.30)."""
    first, second = rx << 9 | 0o101, 0o3033
    xgiven = ["2", "4"] if rx & 3 == 3 else []
    args = call_args(first, second, xvec=False, xgiven=xgiven, ygiven=[])
    picture = model(
        Options.of(first, second),
        None,
        YS,
        (2.0, 4.0) if xgiven else None,
    )
    check(monkeypatch, compile_text, args, picture, xs=None, ys=YS)


@pytest.mark.parametrize("compile_text", COMPILERS)
@pytest.mark.parametrize("p", range(4))
@pytest.mark.parametrize("d", range(2))
def test_projections_and_data(
    monkeypatch: pytest.MonkeyPatch,
    compile_text: Callable[[str], CompiledSet],
    p: int,
    d: int,
) -> None:
    """P 0-3 and D 0-1, with the given ranges leaving points out."""
    first = 0o3300 | p << 3 | d
    args = call_args(
        first,
        0,
        xvec=True,
        xgiven=given_args(3, XGIVEN),
        ygiven=given_args(3, YGIVEN),
    )
    picture = model(Options.of(first, 0), XS, YS, XGIVEN, YGIVEN)
    check(monkeypatch, compile_text, args, picture, xs=XS, ys=YS)


#: Given ranges that put the axes at the centre, off centre and off the
#: screen.
AXIS_RANGES = {
    "centre": ((-2.0, 2.0), (-1.0, 1.0)),
    "off-centre": ((-1.0, 3.0), (-3.0, 1.0)),
    "off-screen": ((0.5, 3.0), (-3.0, -0.1)),
}


@pytest.mark.parametrize("compile_text", COMPILERS)
@pytest.mark.parametrize("a", range(4))
@pytest.mark.parametrize("where", AXIS_RANGES)
def test_axes_and_projections_off_the_screen(
    monkeypatch: pytest.MonkeyPatch,
    compile_text: Callable[[str], CompiledSet],
    a: int,
    where: str,
) -> None:
    """A 0-3, with projections along both axes: an axis off the screen
    is not drawn, nor are projections along it (p.30).
    """
    xgiven, ygiven = AXIS_RANGES[where]
    first, second = 0o3331, a << 9
    args = call_args(
        first,
        second,
        xvec=True,
        xgiven=given_args(3, xgiven),
        ygiven=given_args(3, ygiven),
    )
    picture = model(Options.of(first, second), XS, YS, xgiven, ygiven)
    check(monkeypatch, compile_text, args, picture, xs=XS, ys=YS)


@pytest.mark.parametrize("compile_text", COMPILERS)
@pytest.mark.parametrize("where", AXIS_RANGES)
def test_grid(
    monkeypatch: pytest.MonkeyPatch,
    compile_text: Callable[[str], CompiledSet],
    where: str,
) -> None:
    """G = 1: ten rows with one along an axis on the screen, eleven from
    edge to edge with it off (p.31).
    """
    xgiven, ygiven = AXIS_RANGES[where]
    first, second = 0o3301, 0o3100
    args = call_args(
        first,
        second,
        xvec=True,
        xgiven=given_args(3, xgiven),
        ygiven=given_args(3, ygiven),
    )
    picture = model(Options.of(first, second), XS, YS, xgiven, ygiven)
    rows = {"centre": 11, "off-centre": 10, "off-screen": 11}[where]
    assert len(picture.grid) == rows * rows
    check(monkeypatch, compile_text, args, picture, xs=XS, ys=YS)


@pytest.mark.parametrize("compile_text", COMPILERS)
@pytest.mark.parametrize("lx", range(4))
@pytest.mark.parametrize("ly", range(4))
@pytest.mark.parametrize("xvec", [True, False], ids=["decimal", "index"])
def test_labels(
    monkeypatch: pytest.MonkeyPatch,
    compile_text: Callable[[str], CompiledSet],
    lx: int,
    ly: int,
    xvec: bool,  # noqa: FBT001
) -> None:
    """Lx and Ly 0-3: short decimal labels, and X's against the index."""
    first, second = 0o2201, lx << 3 | ly
    args = call_args(first, second, xvec=xvec, xgiven=[], ygiven=[])
    xs = XS if xvec else None
    picture = model(Options.of(first, second), xs, YS)
    check(monkeypatch, compile_text, args, picture, xs=xs, ys=YS)


#: p.49's options: L = +3201, M = +3301, N = +3133.
L, M, N = 0o3201, 0o3301, 0o3133
X12 = [-6.0, -5.0, -4.0, -3.0, -2.0, -1.0, -0.5, 0.0, 1.0, 1.5, 2.5, 3.0]
Y12 = [-4.0, -3.5, -3.0, -2.0, -1.0, 0.0, 0.5, 2.0, 3.0, 4.5, 5.0, 6.0]

#: p.49's six calls, on its lines 1 and 3-7 (line 2 is the LET):
#: (arguments, first and second options, X's given
#: range, Y's given range, whether XVEC is given).
type Example = tuple[
    str, int, int, tuple[float, float] | None, tuple[float, float] | None, bool
]
EXAMPLES: list[Example] = [
    ("+1101, +3033, YVEC, 3", 0o1101, 0o3033, None, None, False),
    (
        "XVEC, M, N, YVEC, -5.5, 2.5, -3.0, 5.0, 8",
        M,
        N,
        (-5.5, 2.5),
        (-3.0, 5.0),
        True,
    ),
    (
        "M, N, YVEC, 2, 9, -10.0, 10.0, 7",
        M,
        N,
        (2.0, 9.0),
        (-10.0, 10.0),
        False,
    ),
    ("XVEC, +2201, N, YVEC, 4", 0o2201, N, None, None, True),
    ("L, N, YVEC, 1, 15, 5", L, N, (1.0, 15.0), None, False),
    ("XVEC, L, N, YVEC, -1.0, 1.0, 6", L, N, (-1.0, 1.0), None, True),
]


@pytest.mark.parametrize("compile_text", COMPILERS)
@pytest.mark.parametrize(
    "example", EXAMPLES, ids=[f"line-{k}" for k in (1, 3, 4, 5, 6, 7)]
)
def test_the_write_ups_examples(
    monkeypatch: pytest.MonkeyPatch,
    compile_text: Callable[[str], CompiledSet],
    example: Example,
) -> None:
    """p.49's calls run, draw what the write-up says, and give back B6
    and T7: B6 as it was before the i + 1 arguments were pushed.
    """
    args, first, second, xgiven, ygiven, xvec = example
    text = scope_program(args, let="    LET L=+3201, M=+3301, N=+3133\n")
    run = run_scope(
        monkeypatch, compile_text, text, vector_data(X12) + vector_data(Y12)
    )
    xs = X12 if xvec else None
    picture = model(Options.of(first, second), xs, Y12, xgiven, ygiven)
    check_points(run, picture)
    check_labels(run, picture)
    i = int(args.rsplit(",", 1)[1])
    assert run.entered is not None
    assert run.returned is not None
    assert run.returned == (T7_MARK, run.entered[1] - i - 1)


@pytest.mark.parametrize("compile_text", COMPILERS)
@pytest.mark.parametrize("xgiven", [(5, 60), (-50, 60), (-200, 300)])
def test_index_labels_by_size(
    monkeypatch: pytest.MonkeyPatch,
    compile_text: Callable[[str], CompiledSet],
    xgiven: tuple[int, int],
) -> None:
    """An index's labels of one, two and three digits (scope.md)."""
    first, second = 0o3101, 0o0030
    args = call_args(
        first, second, xvec=False, xgiven=[str(v) for v in xgiven], ygiven=[]
    )
    picture = model(
        Options.of(first, second),
        None,
        YS,
        (float(xgiven[0]), float(xgiven[1])),
    )
    check(monkeypatch, compile_text, args, picture, xs=None, ys=YS)

"""The display scope at the console: PLT and ADV (Class 6, OP1 = 7).

From January 1963 an oscilloscope with a 16 mm movie camera was attached
to the R1 (102726235 p.15, *120 dated January 29 1963). By 1967 the
manuals call it the storage scope (GENIE 1967 p.40). Two orders drive it
(AL68 p.26; SP64 p.83):

- PLT 67000 plots one point, X from U (the prefix register, at SETU) and
  Y from S (the operand), as every listing that plots has it (102726235
  *120 p.22, *123 p.53, *224 p.67, *245 p.6);
- ADV 67700 advances the movie film one frame.

No order erases the screen, and there is no character generator:
characters are drawn dot by dot from a font (*120 p.18).

The scope keeps two records (planner's call 123):

- the **screen**, every point since the last erase, as a storage tube
  holds it;
- the **film**, a list of frames. ADV closes the frame open on the film,
  since the camera's shutter is open except while the film advances
  (102726235 p.16); an empty frame is a blank frame of film. An erase
  closes the open frame too, if it has points, so that a picture erased
  and drawn again is two frames.

RECONSTRUCTION scope-frames: how the scope's pictures are divided and
erased. Evidence: 102726235 p.16 ("The shutter on the 16mm movie camera
is open except when the film is being advanced"); AL68 p.26 (ADV
"Advance movie film"); GENIE 1967 p.40 (a "storage scope"); no source
names an erase, by order or by hand. Ours: the screen holds every point
until erased, by the panel's erase button or by DISPLAY; ADV ends a frame
of film, and an erase also ends one that has points.

RECONSTRUCTION scope-coordinates: which bits of U and S PLT uses, and
where they put the point. Evidence: 102726235 p.22, *120's constants:
ONE = 003777777777777777, and for its five sizes XINCR = 2/XLIM, YINCR =
2/YLIM and a dot step DINCR = 2/(6 XLIM) = 2/(9 YLIM), so that XLIM
columns and YLIM lines each span two units (the handwritten "1/27" and
so on beside them are not what the octal says); p.21 its code puts
column c at X = c XINCR - ONE and line l at Y = ONE - l YINCR, from -1
at the left to +1 at the right and from +1 at the top to -1 at the
bottom; *224 p.67 plots a picture reversed by negating X (``-T7 PLT
T4``); *123 p.53 draws an axis from -1 to +1 in steps of 1/64. Ours: PLT
takes each mantissa (bits 7-54) as a signed ones'-complement fraction,
-1 < f < +1, and ignores the exponent; (0, 0) is the centre of the
screen, X runs right and Y up, and minus zero is zero. Every word is on
the screen. The digital-to-analogue converters' resolution is not
known, so points keep all 47 bits.
"""

from __future__ import annotations

import functools
import importlib.resources
import struct
import zlib
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from .word import MAG_BITS, MAG_MASK, int_to_word, mant_to_int

__all__ = [
    "DOT_RADIUS",
    "FORMATS",
    "FULL_SCALE",
    "IMAGE_SIZE",
    "PLOT_CELLS",
    "PLOT_COLUMNS",
    "PLOT_LINES",
    "Point",
    "Scope",
    "character",
    "coordinate",
    "glyph_rows",
    "png",
    "svg",
    "write_frames",
]

FULL_SCALE = 1 << MAG_BITS
"""Half the width or height of the screen, in coordinate units: from the
centre to an edge.
"""


def coordinate(word: int) -> int:
    """Return where a word puts a point along one axis: its mantissa as a
    signed ones'-complement number, a fraction of `FULL_SCALE` from the
    centre (reconstruction scope-coordinates).
    """
    return mant_to_int(word)


@dataclass(frozen=True)
class Point:
    """A point plotted on the scope, in coordinate units from the
    centre, x right and y up: -`FULL_SCALE` < x, y < `FULL_SCALE`.
    """

    x: int
    y: int

    def unit(self) -> tuple[float, float]:
        """Return the point as fractions from the centre to the edges,
        -1 to +1, y up.
        """
        return self.x / FULL_SCALE, self.y / FULL_SCALE


@dataclass
class Scope:
    """The display scope and its camera (planner's call 123).

    ``screen`` holds every point plotted since the last erase (what the
    611 storage scope shows), and ``steps`` the order
    count (from ``clock``, `Machine.steps`) at which each of its points
    was plotted, for the lab scope's fading; ``film`` holds the frames
    the camera has finished. ``erasures`` counts erases, so that a viewer
    that has seen the screen can tell it was cleared. ``on_text``, if
    set, is called with each line of text a stand-in shows on the scope
    (the CLI's text echo).
    """

    screen: list[Point] = field(default_factory=list)
    steps: list[int] = field(default_factory=list)
    film: list[list[Point]] = field(default_factory=list)
    erasures: int = 0
    on_text: Callable[[str], None] | None = None
    clock: Callable[[], int] | None = field(
        default=None, repr=False, compare=False
    )
    _open: list[Point] = field(default_factory=list)

    def plot(self, u: int, s: int) -> None:
        """PLT: plot the point X = U, Y = S."""
        point = Point(coordinate(u), coordinate(s))
        self.screen.append(point)
        self.steps.append(self._step())
        self._open.append(point)

    def _step(self) -> int:
        """Return the machine's order count, from `clock`, or 0."""
        return self.clock() if self.clock is not None else 0

    def advance(self) -> None:
        """ADV: advance the film, closing the open frame."""
        self.film.append(self._open)
        self._open = []

    def erase(self) -> None:
        """Erase the screen, closing the open frame if it has points."""
        self.screen = []
        self.steps = []
        self.erasures += 1
        if self._open:
            self.film.append(self._open)
            self._open = []

    def replot(self, points: Iterable[Point]) -> None:
        """Plot POINTS again, as a program that drew them would."""
        step = self._step()
        for point in points:
            self.screen.append(point)
            self.steps.append(step)
            self._open.append(point)

    def drop_film(self) -> None:
        """Throw the film away, the open frame too, for a viewer that
        takes no pictures (the panel), so that it does not grow.
        """
        self.film = []
        self._open = []

    def frames(self) -> list[list[Point]]:
        """Return the film's frames, the open one too if it has points."""
        return [*self.film, self._open] if self._open else list(self.film)

    def text(self, line: str) -> None:
        """Pass a line shown on the scope to `on_text`, if set."""
        if self.on_text is not None:
            self.on_text(line)


# ---------------------------------------------------------- characters

PLOT_COLUMNS = 27
"""Characters to a line for SPIREL's PLOT (SP68 p.95)."""

PLOT_LINES = 8
"""Lines PLOT draws on (SP68 p.95)."""

PLOT_CELLS = PLOT_COLUMNS * PLOT_LINES
"""Positions 0-215 that PLOT accepts in B5 (SP68 p.95)."""

_ONE = MAG_MASK
"""*120's ONE, 003777777777777777 (102726235 p.22)."""

# *120's size 2 (XLIM = 27, YLIM = 18) steps, from its constants
# (102726235 p.22): 2/27 across a column, 2/18 down a line, 2/162 from
# dot to dot.
_XINCR = 0o000227550227550227 & MAG_MASK
_YINCR = 0o000343434343434343 & MAG_MASK
_DINCR = 0o000031221303746556 & MAG_MASK

_GLYPH_ROWS = 9
_GLYPH_DOTS = 6


@functools.cache
def _font() -> dict[int, int]:
    """Return *120's character table: printer code -> glyph word."""
    text = (
        importlib.resources.files(__package__) / "data" / "scope-font-120.txt"
    ).read_text(encoding="utf-8")
    table: dict[int, int] = {}
    for line in text.splitlines():
        if line and not line.startswith("#"):
            code, _, word = line.split()
            table[int(code, 8)] = int(word, 8)
    return table


def glyph_rows(hexad: int) -> list[int]:
    """Return the nine 6-bit rows, top first, that *120's font draws for
    printer code HEXAD; all zero for a code with no glyph (77).
    """
    word = _font().get(hexad & 0o77, 0)
    return [
        word >> (_GLYPH_DOTS * (_GLYPH_ROWS - 1 - r)) & 0o77
        for r in range(_GLYPH_ROWS)
    ]


def character(scope: Scope, hexad: int, position: int) -> None:
    """Draw printer code HEXAD at POSITION (0-215) dot by dot through PLT.

    RECONSTRUCTION plot-character: where and how SPIREL's PLOT (*170)
    draws a character. Evidence: SP68 p.95-96: PLOT takes a printer hexad
    in B2 and a position 0 <= (B5) < 216 "for maximum of eight lines, 27
    characters per line", and adds 1 to B5; its code is lost (p.101
    gives only its length). 102726235 p.16-22: *120 (January 1963) draws
    characters with PLT, dot by dot, from a table of 6 x 9-dot glyphs
    (p.18); its size 2 has 27 columns and 18 lines, column c at X = c
    XINCR - ONE and line l at Y = ONE - l YINCR, and its loop steps Y down
    one dot before each row and X right one dot after each dot. Ours:
    *120's size 2 grid, font and loop; position p is line p // 27 (the
    top eight of the 18) and column p % 27; a dot is plotted for each 1
    bit, top row first, left to right; a position outside 0-215, or a
    code with no glyph, plots nothing.
    """
    if not 0 <= position < PLOT_CELLS:
        return
    line, column = divmod(position, PLOT_COLUMNS)
    left = column * _XINCR - _ONE
    top = _ONE - line * _YINCR
    for r, row in enumerate(glyph_rows(hexad)):
        y = top - (r + 1) * _DINCR
        for c in range(_GLYPH_DOTS):
            if row >> (_GLYPH_DOTS - 1 - c) & 1:
                scope.plot(int_to_word(left + c * _DINCR), int_to_word(y))


# ------------------------------------------------------------ pictures

IMAGE_SIZE = 648
"""Default width and height of a frame's picture, in pixels.

SPIREL's PLOT steps 1/162 of the screen's width from dot to dot
(planner's call 126), so 648 pixels put four pixels between dots.
"""

DOT_RADIUS = 1.5
"""Default radius of a plotted dot, in pixels: dots one step apart stay
apart.
"""

FORMATS = ("svg", "png")
"""The picture formats `write_frames` can write."""

_GLASS = (0, 0, 0)
_PHOSPHOR = (0x33, 0xFF, 0x66)
_PHOSPHOR_SVG = "#33ff66"


def _pixel_centre(point: Point, size: int) -> tuple[float, float]:
    """Return where POINT falls in a SIZE-pixel picture, y down."""
    x, y = point.unit()
    return (1 + x) * size / 2, (1 - y) * size / 2


def svg(
    frame: Sequence[Point],
    *,
    size: int = IMAGE_SIZE,
    radius: float = DOT_RADIUS,
) -> str:
    """Return a frame as an SVG picture: green dots on black."""
    dots = "".join(
        f'<circle cx="{cx:.3f}" cy="{cy:.3f}" r="{radius:g}"/>'
        for cx, cy in (_pixel_centre(p, size) for p in frame)
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg"'
        f' width="{size}" height="{size}" viewBox="0 0 {size} {size}">'
        f'<rect width="{size}" height="{size}" fill="black"/>'
        f'<g fill="{_PHOSPHOR_SVG}">{dots}</g></svg>\n'
    )


def _raster(frame: Iterable[Point], size: int, radius: float) -> bytearray:
    """Return SIZE x SIZE pixels, row by row from the top: 1 where a dot
    of RADIUS covers the pixel's centre, else 0.
    """
    pixels = bytearray(size * size)
    reach = int(radius) + 1
    for point in frame:
        cx, cy = _pixel_centre(point, size)
        for row in range(
            max(0, int(cy) - reach), min(size, int(cy) + reach + 1)
        ):
            for col in range(
                max(0, int(cx) - reach), min(size, int(cx) + reach + 1)
            ):
                if (col + 0.5 - cx) ** 2 + (row + 0.5 - cy) ** 2 <= radius**2:
                    pixels[row * size + col] = 1
    return pixels


def _chunk(kind: bytes, data: bytes) -> bytes:
    """Return a PNG chunk: length, type, data and the CRC of type+data."""
    crc = zlib.crc32(kind + data)
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)


def png(
    frame: Sequence[Point],
    *,
    size: int = IMAGE_SIZE,
    radius: float = DOT_RADIUS,
) -> bytes:
    """Return a frame as a PNG picture: green dots on black.

    An 8-bit image with a two-colour palette, each row behind filter
    byte 0, compressed in one IDAT chunk (PNG specification, ISO/IEC
    15948), written with `zlib` and `struct` alone.
    """
    pixels = _raster(frame, size, radius)
    rows = b"".join(
        b"\x00" + bytes(pixels[r * size : (r + 1) * size]) for r in range(size)
    )
    header = struct.pack(">IIBBBBB", size, size, 8, 3, 0, 0, 0)
    palette = bytes(_GLASS + _PHOSPHOR)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", header)
        + _chunk(b"PLTE", palette)
        + _chunk(b"IDAT", zlib.compress(rows, 9))
        + _chunk(b"IEND", b"")
    )


def write_frames(
    scope: Scope,
    directory: str | Path,
    formats: Sequence[str] = ("svg",),
    *,
    size: int = IMAGE_SIZE,
    radius: float = DOT_RADIUS,
) -> list[Path]:
    """Write each of SCOPE's frames as ``frame-0001.svg`` and so on in
    DIRECTORY, made if need be, in each of FORMATS; return the paths.
    """
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    for n, frame in enumerate(scope.frames(), 1):
        for kind in formats:
            path = out / f"frame-{n:04d}.{kind}"
            if kind == "svg":
                path.write_text(svg(frame, size=size, radius=radius))
            elif kind == "png":
                path.write_bytes(png(frame, size=size, radius=radius))
            else:
                msg = f"unknown picture format {kind!r}"
                raise ValueError(msg)
            paths.append(path)
    return paths

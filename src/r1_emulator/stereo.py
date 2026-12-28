"""*224 STEREO PLOT: load it, run it, and look at its pictures.

*224 (Gary Sitton, September 1964; CHM 102726235 p.64-72) plots a
function of two variables, a standard SPIREL matrix of floats, as two
perspective views on the scope. It draws the view from the right, halts
for "the camera to be changed", and then draws the view from the left.
The transcription is ``programs/spirel-224-stereo-plot.ap1``, shipped as
``data/spirel-224-stereo-plot.oct`` (planner's calls 152-157).
"""

from __future__ import annotations

import importlib.resources
import math
import struct
import zlib
from collections.abc import Sequence

from . import octfile
from .cpu import SL, Halt
from .scope import IMAGE_SIZE, Point, _chunk, _raster
from .spirel import Spirel
from .word import SHORT_MASK, float_word

__all__ = [
    "DEMO_INCLINATION",
    "DEMO_MATRIX",
    "DEMO_REFINEMENT",
    "REVERSE_LIGHT",
    "SIN_COS",
    "STEREO",
    "anaglyph_png",
    "demo_rows",
    "load_stereo",
    "pair_png",
    "prepare_demo",
    "stereo_plot",
    "viewing",
]

STEREO = 0o224
"""*224's codeword."""

SIN_COS = 0o230
"""The sine-cosine routine *224 calls (p.64)."""

REVERSE_LIGHT = 0o4
"""SL13, which reverses the plot (p.64; ``IF(SLF)SKP @4``, line 244)."""

_SINE_CALL = 7
"""The word of *224 that calls the sine-cosine routine (line 15)."""

DEMO_MATRIX = 0o277
"""Where the demo's matrix's codeword is, in the user's codeword region
(SP64 III.1: 200-277).
"""

DEMO_REFINEMENT = 16
"""The demo's B2: 8 x 16 + 1 = 129 points each way (planner's call 157)."""

DEMO_INCLINATION = 30
"""The demo's B3, in degrees (planner's call 157)."""


def load_stereo(s: Spirel) -> int:
    """Load *224 into S, with the sine-cosine stand-in; return word 1.

    RECONSTRUCTION stereo-sine-call: where *224 calls the sine-cosine
    routine. Evidence: 102726235 p.65, line 15: ``TSR *230``; p.64: "The
    library sine-cosine routine, *230, must be loaded too"; p.69, word 7:
    the octal has codeword 330 (``01 40000 00 4400 00330``), while
    ``@*126``, ``@*136`` and ``@*137`` assemble as written, as ``@*230``
    does in the Bessel listings (102726230); SP64 III.1: in the 1964
    SPIREL, 300 and up is block storage, not codewords. Ours (the user's
    ruling, 2026-12-28; planner's call 154): the loader changes word 7's
    address to 230, as the source and the write-up say. The ``.oct``
    keeps the scan's 330.
    """
    data = importlib.resources.files(__package__) / "data"
    words = octfile.parse(
        (data / "spirel-224-stereo-plot.oct").read_text(encoding="utf-8")
    )
    block = [words.get(k, 0) for k in range(1, max(words) + 1)]
    block[_SINE_CALL - 1] = block[_SINE_CALL - 1] & ~SHORT_MASK | SIN_COS
    first = s.load_words(STEREO, block)
    if SIN_COS not in s.stand_ins:
        s.use_math_stand_ins()
    s.reconstructions_used.add("stereo-sine-call")
    return first


def _set_up(
    s: Spirel,
    matrix: int,
    refinement: int,
    inclination: int,
    *,
    reverse: bool,
) -> None:
    """Set *224's registers and SL13 (p.64)."""
    m = s.machine
    m.b[1] = matrix
    m.b[2] = refinement & SHORT_MASK
    m.b[3] = inclination & SHORT_MASK
    lights = m.lights(SL) & ~REVERSE_LIGHT
    m.set_lights(SL, lights | (REVERSE_LIGHT if reverse else 0))


def stereo_plot(
    s: Spirel,
    matrix: int,
    refinement: int,
    inclination: int,
    *,
    reverse: bool = False,
    steps: int = 50_000_000,
) -> Halt:
    """Run *224 (loaded) on the matrix labelled at MATRIX.

    The view from the right and the view from the left each end up in a
    film frame of their own: at *224's HTR the film is advanced, as the
    camera was changed, and the run continues (planner's call 155).

    Returns
    -------
    Halt
        `Halt.HTR` when *224 returned.
    """
    m = s.machine
    _set_up(s, matrix, refinement, inclination, reverse=reverse)
    halt = s.call(STEREO, steps)
    if halt is Halt.HANG and m.halt_detail.startswith("HTR at"):
        m.scope.advance()  # the camera is changed
        m.halt_detail = ""
        m.halt = Halt.HTR
        m.press_continue()
        halt = m.run(steps)
    m.scope.advance()
    return halt


def viewing(frame: Sequence[Point]) -> list[Point]:
    """Return FRAME as it is to be viewed: turned a quarter turn
    clockwise and mirrored left to right.

    RECONSTRUCTION stereo-viewing: how *224's pictures were looked at.
    Evidence: 102726235 p.67, lines 173-246: T7 is the projected height
    and T4 the projected column, and *224 plots ``-T7 PLT T4``. Under
    `scope-coordinates` (X from U, Y from S), the surface on the scope
    lies on its side. Turned a quarter turn clockwise, it stands up, but
    a spike at each corner of the matrix (tests/stereo_plot_test.py)
    shows the columns running right to left, a mirror image. It also puts
    the first view at the left eye, though p.64 says "The first is the
    surface viewed from the right". Mirrored as well, the columns run left
    to right, rows run from near to far and height is up, and the first
    view is the right eye's. 102726235 p.1-3: *244 has a separate
    "reversed for poloroid display", which fits a normal plot meant for
    film seen from its back. Ours (planner's call 156): the pictures are
    turned and mirrored so, for the pair and the anaglyph. The scope and
    the film's frames stay as plotted.
    """
    return [Point(-p.y, -p.x) for p in frame]


def _rgb_png(width: int, height: int, rgb: bytes) -> bytes:
    """Return an 8-bit RGB PNG of WIDTH x HEIGHT pixels, row by row."""
    stride = 3 * width
    rows = b"".join(
        b"\x00" + rgb[r * stride : (r + 1) * stride] for r in range(height)
    )
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", zlib.compress(rows, 9))
        + _chunk(b"IEND", b"")
    )


_GREEN = (0x33, 0xFF, 0x66)
_RED = (0xFF, 0x00, 0x00)
_CYAN = (0x00, 0xFF, 0xFF)


def pair_png(
    right: Sequence[Point],
    left: Sequence[Point],
    *,
    size: int = IMAGE_SIZE // 2,
    radius: float = 1.0,
    gap: int = 16,
) -> bytes:
    """Return the two views side by side for free (parallel) viewing:
    the left eye's on the left. Each is turned by `viewing`.
    """
    width = 2 * size + gap
    rgb = bytearray(3 * width * size)
    for offset, frame in ((0, left), (size + gap, right)):
        dots = _raster(viewing(frame), size, radius)
        for row in range(size):
            for col in range(size):
                if dots[row * size + col]:
                    at = 3 * (row * width + offset + col)
                    rgb[at : at + 3] = bytes(_GREEN)
    return _rgb_png(width, size, bytes(rgb))


def anaglyph_png(
    right: Sequence[Point],
    left: Sequence[Point],
    *,
    size: int = IMAGE_SIZE,
    radius: float = 1.5,
) -> bytes:
    """Return a red-cyan anaglyph of the two views, for glasses with the
    red filter over the left eye: the left view in red, the right in cyan.
    Each is turned by `viewing`. Ours, not Rice's (planner's call 152).
    """
    red = _raster(viewing(left), size, radius)
    cyan = _raster(viewing(right), size, radius)
    rgb = bytearray(3 * size * size)
    for k in range(size * size):
        rgb[3 * k : 3 * k + 3] = bytes(
            max(a * red[k], b * cyan[k])
            for a, b in zip(_RED, _CYAN, strict=True)
        )
    return _rgb_png(size, size, bytes(rgb))


def demo_rows(n: int = 9) -> list[list[int]]:
    """Return the demo's surface: an n x n Gaussian bump, as floats."""
    c = (n - 1) / 2
    return [
        [
            float_word(math.exp(-((i - c) ** 2 + (j - c) ** 2) / 6))
            for j in range(n)
        ]
        for i in range(n)
    ]


def prepare_demo(s: Spirel) -> int:
    """Set S up to run *224 on the demo surface; return the driver.

    *224, the sine-cosine stand-in and the matrix are loaded, and B1-B3
    and SL13 are set for `DEMO_REFINEMENT` and `DEMO_INCLINATION`. The
    driver is ``TSR *224`` and an HTR to itself, so starting it plots the
    view from the right, stops at *224's HTR for the camera, and on
    CONTINUE plots the view from the left and stops (planner's call 157).
    """
    load_stereo(s)
    s.matrix(DEMO_MATRIX, demo_rows())
    _set_up(s, DEMO_MATRIX, DEMO_REFINEMENT, DEMO_INCLINATION, reverse=False)
    return s.driver(STEREO)

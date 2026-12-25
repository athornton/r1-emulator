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
where they put the point. Evidence: 102726235 p.22, *120's constants (ONE
= 003777777777777777, and steps 1/XLIM across and 1/YLIM down that make
XLIM columns and YLIM lines exactly one unit), and p.21-22 its code: a
column c is at X = c/XLIM but column 0 at X = -ONE, line 0 at Y = +ONE but
a line l at Y = -l/YLIM; *224 p.67 plots a picture reversed by negating
X (``-T7 PLT T4``); *123 p.53 draws an axis from -1 to +1 in steps of
1/64. Ours: PLT uses the 47 magnitude bits of each mantissa (bits 8-54)
as an unsigned fraction of the screen, 0 at the left and bottom, and
ignores the sign bit and the exponent. In ones' complement -f then lands
at 1 - f, so *120's lines and columns fall in order down and across the
screen, *224's negated X is a mirror image, and *123's axis is drawn
twice over the same unit. Every word is on the screen. The digital-to-
analogue converters' resolution is not known, so points keep all 47
bits.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from .word import MAG_BITS, MAG_MASK

__all__ = ["FULL_SCALE", "Point", "Scope", "coordinate"]

FULL_SCALE = 1 << MAG_BITS
"""One whole width or height of the screen, in coordinate units."""


def coordinate(word: int) -> int:
    """Return where a word puts a point along one axis: its mantissa's
    47 magnitude bits, an unsigned fraction of `FULL_SCALE`
    (reconstruction scope-coordinates).
    """
    return word & MAG_MASK


@dataclass(frozen=True)
class Point:
    """A point plotted on the scope, in coordinate units from the
    bottom left: 0 <= x, y < `FULL_SCALE`.
    """

    x: int
    y: int

    def unit(self) -> tuple[float, float]:
        """Return the point as fractions of the screen, y up."""
        return self.x / FULL_SCALE, self.y / FULL_SCALE


@dataclass
class Scope:
    """The display scope and its camera (planner's call 123).

    ``screen`` is what the storage tube shows; ``film`` holds the frames
    the camera has finished. ``erasures`` counts erases, so that a viewer
    that has seen the screen can tell it was cleared. ``on_text``, if
    set, is called with each line of text a stand-in shows on the scope
    (the CLI's text echo).
    """

    screen: list[Point] = field(default_factory=list)
    film: list[list[Point]] = field(default_factory=list)
    erasures: int = 0
    on_text: Callable[[str], None] | None = None
    _open: list[Point] = field(default_factory=list)

    def plot(self, u: int, s: int) -> None:
        """PLT: plot the point X = U, Y = S."""
        point = Point(coordinate(u), coordinate(s))
        self.screen.append(point)
        self._open.append(point)

    def advance(self) -> None:
        """ADV: advance the film, closing the open frame."""
        self.film.append(self._open)
        self._open = []

    def erase(self) -> None:
        """Erase the screen, closing the open frame if it has points."""
        self.screen = []
        self.erasures += 1
        if self._open:
            self.film.append(self._open)
            self._open = []

    def frames(self) -> list[list[Point]]:
        """Return the film's frames, the open one too if it has points."""
        return [*self.film, self._open] if self._open else list(self.film)

    def text(self, line: str) -> None:
        """Pass a line shown on the scope to `on_text`, if set."""
        if self.on_text is not None:
            self.on_text(line)

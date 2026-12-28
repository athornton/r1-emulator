"""The machine as it was at a given date.

The R1 was a research machine. Orders, registers, devices and memory were
added and removed over its life, so manuals and programs from different
years disagree. `Era` names the years the sources describe, and
`EraRules` gathers every rule that depends on the date, each with its
source, so a `r1_emulator.cpu.Machine` can be "the R1 of year N".

With no year the machine is the most compatible superset: BMO (January
1962) plus everything added later, with all of memory. Where two eras
disagree, the superset follows BMO, since nearly all surviving software is
from 1962 or later. See ``docs/isa.md``, "Machine era".
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum

__all__ = ["Era", "EraRules"]


class Era(IntEnum):
    """The years for which the sources say what the machine was like.

    Each value is the calendar year, so eras compare and print as years.
    """

    Y1961 = 1961
    """The 1961 hardware tests in the *Operating notes*, before BMO."""
    Y1962 = 1962
    """BMO, *Basic Machine Operation*, January 1962: 8K words, no tape."""
    Y1963 = 1963
    """BMO Class 6 supplement, July 1963: magnetic tape added."""
    Y1966 = 1966
    """Core memory, 24K words (Iliffe 2017); AL68, November 1966."""
    Y1968 = 1968
    """The Magnetic Tape System listings and SPIREL manual of 1967-68."""


#: BMO, *Basic Machine Operation*, January 1962: the first manual.
BMO_YEAR = Era.Y1962
#: BMO supplement to Class 6, July 10, 1963: the magnetic tape orders.
MAG_TAPE_YEAR = Era.Y1963
#: Iliffe 2017: "In 1966 the memory was extended to 24K words".
CORE_MEMORY_YEAR = Era.Y1966
#: *120, Figurative Display, January 29 1963: the oscilloscope and its
#: camera (CHM 102726235 p.15).
SCOPE_YEAR = Era.Y1963
#: The Tektronix 611 storage scope, added in the contract year October 1967
#: to September 1968 (CHM 102726204, the project's final report, p.12).
STORAGE_SCOPE_YEAR = Era.Y1968

_TOP_8K = 0o17777
_TOP_24K = 0o57777
_TOP_ALL = 0o77767  # the special registers start at 77770


@dataclass(frozen=True)
class EraRules:
    """Rules for the R1 of an era, or the superset if ``era`` is None.

    Parameters
    ----------
    era
        The machine's era; `None` for the superset.
    """

    era: Era | None = None

    def _before(self, year: Era) -> bool:
        return self.era is not None and self.era < year

    @property
    def x_p2_swapped(self) -> bool:
        """X is at 77774 and P2 at 77775 (BMO has P2 = 77774, X = 77775).

        Before 1962: the 1961 A-gating tests "COUNT X" and "COUNT P2" use
        these addresses (*Operating notes*, CHM 102726208, pp. 95-103).
        """
        return self._before(BMO_YEAR)

    @property
    def ft_is_memory(self) -> bool:
        """77777 is an ordinary memory word, not the 15-bit FT register.

        Before 1962: 1961 A-gating test 20 stores a full order at 77777 and
        obeys it from there. BMO (1962) has FT there.
        """
        return self._before(BMO_YEAR)

    @property
    def class5_immediate_reads_memory(self) -> bool:
        """Class 5 orders with the immediate bit take (M), not M.

        Before 1962: the 11-27-61 adder test ORs (242) into U with
        ``ORU→ @242`` to build its ERROR print matrix.
        """
        return self._before(BMO_YEAR)

    @property
    def memory_top(self) -> int:
        """Highest memory address the machine has.

        8K words (to 17777) from 1960, 24K (to 57777) from 1966, when core
        storage replaced the electrostatic store (Iliffe 2017; the 1967-68
        SPIREL manual gives E = 17777, 37777 and 57777 for 8K, 16K and
        24K). The superset has every address below the special registers.
        """
        if self.era is None:
            return _TOP_ALL
        return _TOP_8K if self.era < CORE_MEMORY_YEAR else _TOP_24K

    @property
    def has_mag_tape(self) -> bool:
        """Whether the magnetic tape orders (Class 6, OP1 4-6) exist.

        From 1963: BMO supplement to Class 6, July 10, 1963.
        """
        return not self._before(MAG_TAPE_YEAR)

    @property
    def has_scope(self) -> bool:
        """Whether the display scope's orders PLT and ADV (Class 6, OP1 7)
        do anything.

        From 1963: *120, the first program for the oscilloscope, is dated
        January 29 1963 (CHM 102726235 p.15). Before then the orders are
        obeyed and nothing happens, as before the scope was modelled.
        """
        return not self._before(SCOPE_YEAR)

    @property
    def storage_scope(self) -> bool:
        """Whether the display scope is the Tektronix 611 storage scope.

        From 1968, and in the superset: the project's final report (CHM
        102726204, p.12) has "Tektronix 611 display storage scope" added
        in the contract year October 1967 to September 1968.  Before
        then, from 1963, it was "an ordinary laboratory oscilloscope"
        (p.3-4), whose picture fades (planner's calls 146-147).
        """
        return self.era is None or self.era >= STORAGE_SCOPE_YEAR

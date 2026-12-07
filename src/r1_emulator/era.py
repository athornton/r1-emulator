"""The machine as it was at a given date.

The R1 was a research machine. Orders, registers, devices and memory were
added and removed over its life, so manuals and programs from different
years disagree. `Era` gathers every rule that depends on the date, each with
its source, so a `r1_emulator.cpu.Machine` can be "the R1 of year N".

With no year the machine is the most compatible superset: BMO (January
1962) plus everything added later, with all of memory. Where two eras
disagree, the superset follows BMO, since nearly all surviving software is
from 1962 or later. See ``docs/isa.md``, "Machine era".
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["Era"]

#: BMO, *Basic Machine Operation*, January 1962: the first manual.
BMO_YEAR = 1962
#: BMO supplement to Class 6, July 10, 1963: the magnetic tape orders.
MAG_TAPE_YEAR = 1963
#: Iliffe 2017: "In 1966 the memory was extended to 24K words".
CORE_MEMORY_YEAR = 1966

_TOP_8K = 0o17777
_TOP_24K = 0o57777
_TOP_ALL = 0o77767  # the special registers start at 77770


@dataclass(frozen=True)
class Era:
    """Rules for the R1 of a given year, or the superset if ``year`` is None.

    Parameters
    ----------
    year
        Calendar year, e.g. 1961; `None` for the superset.
    """

    year: int | None = None

    def _before(self, year: int) -> bool:
        return self.year is not None and self.year < year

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
        obeys it from there. FT came with the magnetic tape orders.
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
        if self.year is None:
            return _TOP_ALL
        return _TOP_8K if self.year < CORE_MEMORY_YEAR else _TOP_24K

    @property
    def has_mag_tape(self) -> bool:
        """Whether the magnetic tape orders (Class 6, OP1 4-6) exist.

        From 1963: BMO supplement to Class 6, July 10, 1963.
        """
        return not self._before(MAG_TAPE_YEAR)

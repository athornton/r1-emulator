"""GENIE dialects, the era that selects each, and GENIE's error type.

Two dialects exist: 1964 GENIE (*Notes on the Genie compiler*, January
1964, with the 1964 "Genie SPIREL") and 1967 GENIE (the 1967 manual, with
the 1968 SPIREL).  A construct from the other dialect is an error that
names the dialect it belongs to; see `refused_1967` and `refused_1964`.
"""

from __future__ import annotations

from enum import Enum

from ..era import Era

__all__ = [
    "ERA_REFUSED",
    "Dialect",
    "GenieError",
    "dialect_for_era",
    "not_yet",
    "refused_1964",
    "refused_1967",
]

ERA_REFUSED = (
    "GENIE before 1963 is not available: no description of "
    "a compiler survives for the {year} machine"
)


class Dialect(Enum):
    """A GENIE dialect, named by the year of its manual."""

    GENIE_1964 = "1964"
    """*Notes on the Genie compiler*, January 1964 (CHM 102726212)."""
    GENIE_1967 = "1967"
    """The GENIE section of the 1966-68 programming binder."""


class GenieError(ValueError):
    """An error in GENIE source, with the source line it was found on.

    Parameters
    ----------
    line
        The line number in the source file, or 0 when there is none.
    message
        What is wrong, citing the manual page where there is one.
    """

    def __init__(self, line: int, message: str) -> None:
        self.line = line
        self.message = message
        super().__init__(f"line {line}: {message}" if line else message)


def refused_1967(line: int, construct: str) -> GenieError:
    """Return the error for a 1967 construct found in 1964 GENIE."""
    return GenieError(line, f"{construct} is 1967 GENIE")


def refused_1964(line: int, construct: str) -> GenieError:
    """Return the error for a 1964 construct found in 1967 GENIE."""
    return GenieError(line, f"{construct} is 1964 GENIE")


def not_yet(
    line: int,
    construct: str,
    *,
    milestone: int | None = None,
    needs: str | None = None,
) -> GenieError:
    """Return the error for a construct that is not implemented yet.

    MILESTONE, when given, names the milestone that will implement it.
    NEEDS, when given, names the work outside GENIE it waits for, as
    ``not implemented yet: ACCEPT (needs the console typewriter model)``;
    a run-time halt uses the same wording after ``GENIE:`` (planner's
    call 64).

    Raises
    ------
    ValueError
        If both MILESTONE and NEEDS are given: they are exclusive.
    """
    if milestone is not None and needs is not None:
        msg = "not_yet: milestone and needs are exclusive (planner's call 64)"
        raise ValueError(msg)
    message = f"not implemented yet: {construct}"
    if milestone is not None:
        message += f" (milestone {milestone})"
    if needs is not None:
        message += f" (needs {needs})"
    return GenieError(line, message)


def dialect_for_era(era: Era | None) -> Dialect:
    """Return the GENIE dialect of a machine era.

    ``--era 1963`` selects 1964 GENIE: the 1964 notes date from 1963-64.
    ``--era 1966``, ``--era 1968`` and the superset (`None`) select 1967
    GENIE.

    Raises
    ------
    GenieError
        For 1961 and 1962, for which no compiler description survives.
    """
    if era is None or era >= Era.Y1966:
        return Dialect.GENIE_1967
    if era == Era.Y1963:
        return Dialect.GENIE_1964
    raise GenieError(0, ERA_REFUSED.format(year=int(era)))

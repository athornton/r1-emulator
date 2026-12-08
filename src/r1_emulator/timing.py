"""How long the real R1 took for each operation, for running at real speed.

This is the first, replaceable timing model. It is deliberately coarse: it
charges each order a fixed cost from its memory and register accesses, and
gives peripherals a fixed cost per line, character or frame. It does not
model overlap, instruction fetch pipelining or the arithmetic unit.

Sources:

- Thornton's R1 report, *A Brief History of the Rice Computer*, Physical
  Configuration: memory read about 10 us and write about 20 us before 1966
  (electrostatic store); register access 1 us; 1966 RCA core memory 1 us
  access and 2 us cycle; 1967 Ampex memory 1 us cycle; printer 300 lines a
  minute.
- An order costs two memory reads and five register accesses. Only read
  time is charged, per the brief; write time is not modelled.
- Memory by era: electrostatic before 1966 (1961-1963), RCA core in 1966,
  and Ampex from 1968 and for the superset (`None`). The 1966 core read uses
  the 2 us cycle time, per the controller's ruling.

Values marked ESTIMATE are not from a source; they are placeholders for the
typewriter, paper tape reader and punch.
"""

from __future__ import annotations

from dataclasses import dataclass

from r1_emulator.era import CORE_MEMORY_YEAR, Era

__all__ = ["Timing", "timing_for"]

#: Register access, Thornton's R1 report (physical configuration).
REGISTER_SECONDS = 1e-6
#: Electrostatic memory read, Thornton's R1 report (eras before 1966).
ELECTROSTATIC_READ_SECONDS = 10e-6
#: RCA core memory read in 1966: the 2 us cycle time from Thornton's report
#: (1 us access), per the controller's ruling.
CORE_READ_SECONDS = 2e-6
#: Ampex memory read, Thornton's R1 report (1967, 1 us cycle).
AMPEX_READ_SECONDS = 1e-6
#: The first era with Ampex memory (1968; also the superset).
AMPEX_ERA = Era.Y1968
#: Reads and register accesses in one order.
READS_PER_ORDER = 2
REGISTERS_PER_ORDER = 5
#: Printer, Thornton's R1 report: 300 lines a minute.
PRINTER_LINE_SECONDS = 60 / 300


@dataclass(frozen=True)
class Timing:
    """The real machine's time for each operation, in seconds.

    Parameters
    ----------
    order_seconds
        One order: two memory reads and five register accesses.
    printer_line_seconds
        One printed line.
    typewriter_char_seconds
        One character on the typewriter. ESTIMATE.
    reader_frame_seconds
        One frame read from paper tape. ESTIMATE.
    punch_frame_seconds
        One frame punched to paper tape. ESTIMATE.
    """

    order_seconds: float
    printer_line_seconds: float
    typewriter_char_seconds: float
    reader_frame_seconds: float
    punch_frame_seconds: float


def _read_seconds(era: Era | None) -> float:
    """Memory read time for the store of ``era``; superset uses Ampex."""
    if era is None or era >= AMPEX_ERA:
        return AMPEX_READ_SECONDS
    if era >= CORE_MEMORY_YEAR:
        return CORE_READ_SECONDS
    return ELECTROSTATIC_READ_SECONDS


def timing_for(era: Era | None) -> Timing:
    """Return the timing model for the R1 of ``era``.

    Parameters
    ----------
    era
        The machine's era; `None` for the most compatible superset, which
        uses the Ampex store.

    Returns
    -------
    Timing
        The per-operation times for that era.
    """
    order = (
        READS_PER_ORDER * _read_seconds(era)
        + REGISTERS_PER_ORDER * REGISTER_SECONDS
    )
    return Timing(
        order_seconds=order,
        printer_line_seconds=PRINTER_LINE_SECONDS,
        typewriter_char_seconds=0.1,  # ESTIMATE
        reader_frame_seconds=1 / 200,  # ESTIMATE
        punch_frame_seconds=1 / 60,  # ESTIMATE
    )

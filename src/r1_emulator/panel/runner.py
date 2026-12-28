"""The thread that owns the machine behind the front panel.

The runner is the only thread that touches the `Machine`.  It applies the
operator's actions, runs the machine, samples the lamps and publishes a
snapshot to the `PanelState` about 30 times a second.  Other threads submit
actions to its queue and read snapshots from the state.

Lamps glow with the fraction of samples in which they were lit.  Samples
are taken only between orders (or fields), never inside the CPU.
"""

from __future__ import annotations

import bisect
import math
import random
import sys
import threading
import time
import traceback
from collections import Counter, deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, override

from .. import console
from ..cpu import SPECIAL_BASE, Field, Halt, Machine, Switch
from ..devices import FLEX_FEED
from ..timing import timing_for
from .state import (
    CRANK_NOTCHES,
    LAMPS,
    LIGHT_REGISTERS,
    LIMIT_HEADROOM,
    TAPE_BACKLOG_LIMIT,
    Action,
    AdvancePrinter,
    Clear,
    ContinueButton,
    ContinueSwitch,
    Crank,
    EraseScope,
    FeedTape,
    FieldButton,
    FieldSwitch,
    Key,
    Keyboard,
    Load,
    ManyOne,
    PanelState,
    Power,
    ReadIn,
    ReadOut,
    Reset,
    Select,
    Snapshot,
    TearPunch,
    Throttle,
    Toggle,
    TrapButton,
    TrapSwitch,
    TypeKey,
)

__all__ = [
    "ACTION_QUEUE_LIMIT",
    "FRAME_SECONDS",
    "HISTORY",
    "LIMIT_HEADROOM",
    "MAG_TAPE_LIMIT",
    "PAPER_LIMIT",
    "POWER_ON_SECONDS",
    "SAMPLE_EVERY",
    "SCOPE_FADE_SECONDS",
    "SCOPE_GLOW_SECONDS",
    "SCOPE_GRID",
    "SCOPE_POINT_LIMIT",
    "TAPE_BACKLOG_LIMIT",
    "QueueFull",
    "Runner",
]

#: Most actions waiting for the runner thread.
ACTION_QUEUE_LIMIT = 1000


class QueueFull(Exception):  # noqa: N818 reads better as a condition
    """The runner has too much waiting; try again later."""


#: Orders run between lamp samples, on average (see `Runner`).
SAMPLE_EVERY = 64
#: A snapshot is published once a frame.
FRAME_SECONDS = 1 / 30
#: The lamp sequence at power-on.  BMO says the real machine took about
#: four minutes to come up; a short show of lamps stands in for it.
POWER_ON_SECONDS = 2.0
#: Lines of typewriter paper and printer paper in a snapshot.
HISTORY = 200
#: Lines of printer and typewriter paper the panel keeps; older paper falls
#: off the back, as a real printer's stack was taken away.
PAPER_LIMIT = 10_000
#: Most items on a magnetic tape in the panel.  INFERRED: an estimate of a
#: reel; a program that writes past it stops at the end of the tape.  A tape
#: mounted longer than this keeps its length as its own limit.
MAG_TAPE_LIMIT = 2**21
#: Most points the scope face keeps; past it the oldest fade (emulator
#: only: a storage tube kept everything until erased).
SCOPE_POINT_LIMIT = 50_000
#: The scope face's dots are sent on a grid this many steps across.
SCOPE_GRID = 4096
# RECONSTRUCTION scope-phosphor: how each scope's picture lasts.
# Evidence: 102726204 p.3-4 (a lab scope, photographed); HP Application
# Note 25 (P11 is the blue phosphor for photographing); phosphor tables
# (P11 falls fast, then a long low tail, about 1% at 50 ms); Service Scope
# 47 (the 611 stores "without flicker or fade", erased in 0.5 s). Ours
# (the user's ruling, 2026-12-27; planner's calls 147, 149-151): the lab
# scope is P11, each dot at exp(-age / SCOPE_FADE_SECONDS), dropped after
# SCOPE_GLOW_SECONDS, its age on a fade clock that runs in machine time
# while orders run and in wall time otherwise; the 611 keeps its dots, and
# its erase flashes (the page's).
#: The lab scope's P11 glow falls as exp(-age / SCOPE_FADE_SECONDS): to 1% in
#: 50 ms.
SCOPE_FADE_SECONDS = 0.05 / math.log(100)
#: Dots older than this on the fade clock are dark and dropped (planner's
#: call 150).
SCOPE_GLOW_SECONDS = 5 * SCOPE_FADE_SECONDS
# RECONSTRUCTION scope-face: the shape of each scope's face, where PLT's
# square of -1 to +1 sits on it, and the spot. Evidence: 102726204 p.3-4
# (from mid-1963 "An ordinary laboratory oscilloscope" with a "small
# screen", photographed by a 16 mm camera) and p.12 (a "Tektronix 611
# display storage scope" added in 1967-68, "writing the 1024 x 1024 dot
# raster"); Service Scope 47 (December 1967) p.6 (the 611's "21-cm x
# 16.3-cm display screen", gains set to 1 volt full screen, with
# "provision for other less-sensitive deflection factors"); the T5360 data
# sheet (a 5-inch tube, 4.5-inch useful screen, 10 x 10 divisions of 8 mm);
# 102726235 p.67 (*225: "The boundary of plots ... are square"). Ours (the
# user's rulings, 2026-12-26 and 2026-12-27; planner's calls 146-148): in
# 1963 and 1966 a round lab scope, the square inscribed, a faint 10 x 10
# graticule, a spot with a bright core 1/220 of the square across, and no
# ERASE button; from 1968 and in the superset the 611, its square filling
# the screen's height, centred, dots about 1/600 of the height across. The
# film's pictures (`scope.write_frames`) are the square alone.
#: Desk notes for the panel's own stops and refusals (emulator-only).
PUNCH_FULL = "the punch is full: tear off the tape"
READER_FULL = "the reader is full: the tape stays on the punch"
#: Stops the real machine never made: shown as a note on the desk.
EMULATOR_STOPS = frozenset({Halt.HANG, Halt.INDIRECT_LOOP, Halt.UNIMPLEMENTED})
# Stops that do not end a run, for `Runner.stop_note`.
_NOT_ENDS = frozenset(
    {
        Halt.RUNNING,
        Halt.READER_WAIT,
        Halt.TYPEWRITER_WAIT,
        Halt.FIELD_STOP,
    }
)
#: At real speed, forget a lag behind the real machine longer than this
#: rather than run flat out to catch up.
MAX_LAG_SECONDS = 0.1
#: At real speed, a lead over the clock shorter than this is not waited for.
PACE_RESOLUTION = 1e-6
#: Printer paper: a page break in a snapshot's ``printer`` lines.
PAGE_BREAK = "\f"

# Lamp groups sampled from the machine, in the order of a sample tuple.
_SAMPLED = (
    "U",
    "I",
    "CTR",
    "CC",
    "SL",
    "IL",
    "ML",
    "TL",
    "primed",
    "executing",
    "continue",
    "trapping",
    "trap_points",
    "low_paper_tape",
    "read_in",
    "carriage",
    "blue_light",
)
_EXECUTING = _SAMPLED.index("executing")
# An `executing` sample while whole orders run: each field lit 1/5.
_ALL_FIELDS = -1
# Lamps swept through at power-on.
_SWEEP = [
    (name, k) for name, n in LAMPS.items() if name != "off" for k in range(n)
]


def _one_hot(index: int, width: int) -> int:
    """Return the sample bits that light lamp ``index`` (0 is leftmost)."""
    return 1 << (width - 1 - index) if 0 <= index < width else 0


def _carriage_lamp(tw: console.Typewriter) -> int:
    """Return the carriage lamp to light (0-18), or -1 for none.

    Lamps 0-17 are the digit positions over the register (BMO XII-8).
    INFERRED: the nineteenth lamp shows the carriage tabbed past a
    register that is complete, while notes may be typed (BMO XII-2).
    """
    if tw.carriage >= 0:
        return tw.carriage
    if tw.read_in and tw.selected is not None:
        return LAMPS["carriage"] - 1
    return -1


@dataclass(frozen=True)
class _PlaceTape:
    """Put tape in the reader behind what is left."""

    frames: tuple[int, ...]


class Runner(threading.Thread):
    """Run a machine for the front panel.

    Parameters
    ----------
    machine
        The machine; from now on only this thread may touch it.  Its
        reader is set to wait for tape (`Machine.reader_waits`).
    state
        Where snapshots are published.
    clock
        Seconds, for frames and real-speed pacing (tests pass a fake).
    sleep
        Sleeps for the given seconds (tests pass a fake).  By default the
        runner waits on its stop event, so `stop` ends a wait at once.
    stop_note
        Returns a line for the desk's note when a run halts, or ``""``
        for none: the GENIE reconstruction note (planner's call 133).  It
        is kept as `stop_note`, so whatever it holds lives as long as the
        runner (the GENIE stand-ins hold their layout weakly).

    Notes
    -----
    With every field switch down whole orders run in batches, a lamp
    sample after each.  A batch is a random length averaging
    `SAMPLE_EVERY` orders, so that a light that changes in step with the
    batch length is not always sampled in the same state.  Otherwise one
    field runs per pass, with a sample after it.  When stopped the lamps
    are sampled once a frame.  Actions are applied between passes.

    At real speed the time each batch would have taken on the real machine
    is owed to the clock.  While the machine is ahead of the clock no batch
    runs; the runner waits, never past the next frame, so actions are still
    applied and snapshots published.  A batch ends early after any printer,
    typewriter or punch output, so one batch owes little more than one
    order's time.
    """

    def __init__(
        self,
        machine: Machine,
        state: PanelState,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], object] | None = None,
        stop_note: Callable[[], str] | None = None,
    ) -> None:
        super().__init__(name="r1-panel-runner", daemon=True)
        self.machine = machine
        self.state = state
        self.stop_note = stop_note
        machine.reader_waits = True
        machine.typewriter_waits = True
        self.timing = timing_for(machine.era)
        self._clock = clock
        self._actions: deque[Action | _PlaceTape] = deque()
        self._stopping = threading.Event()
        self._sleep = self._stopping.wait if sleep is None else sleep
        self._samples: list[tuple[int, ...]] = []
        self._rng = random.Random(SAMPLE_EVERY)  # noqa: S311 not a secret
        self._powering_from: float | None = None
        self._next_frame = clock()
        self._was_running = False
        # Crank notches not yet turned into button presses, and whether a
        # crank press has left the machine running on to its next stop.
        self._crank_owed = 0
        self._cranking = False
        self._pace_start = 0.0
        self._owed = 0.0
        self._typed = len(machine.typewriter)
        self._seen = self._devices()
        self._queued_frames = 0
        self._queued_lock = threading.Lock()
        self._punched_lock = threading.Lock()
        # Output lengths at the last pass, to see what grew past a limit;
        # a tape mounted already longer than the limit keeps its length.
        self._punch_len = len(machine.punch.frames)
        self._tape_lens = {
            unit: len(tape.items) for unit, tape in machine.mag_tapes.items()
        }
        self._tape_limits = {
            unit: max(MAG_TAPE_LIMIT, n) for unit, n in self._tape_lens.items()
        }
        # The scope face's dots, kept for `scope_dots`: a generation that
        # changes when the screen is erased or trimmed, and the dots as
        # flat x, y pairs on `SCOPE_GRID`.
        self._scope_lock = threading.Lock()
        self._scope_generation = 0
        self._scope_dots: list[int] = []
        self._scope_erasures = machine.scope.erasures
        self._scope_taken = 0
        # The lab scope's glow (planner's calls 149-150): the fade clock's
        # wall seconds spent stopped, the wall time of the last pass, and
        # the glowing dots' stamps on the fade clock, oldest first.
        self._fade_stopped = 0.0
        self._fade_wall = clock()
        self._scope_stamps: list[float] = []
        self._follow_scope()
        self.publish()

    # ------------------------------------------------ other threads

    def scope_dots(
        self, generation: int, start: int
    ) -> tuple[int, int, list[int], list[float] | None]:
        """Return the scope face's dots from dot START on, as flat x, y
        pairs on `SCOPE_GRID` from the top left; any thread.

        If GENERATION is not the current one (the screen was erased or
        trimmed since, or on the lab scope the glow changed), the dots
        are all of them, from 0.  Returns the current generation, the
        first dot returned, the dots and, for the lab scope, each dot's
        stamp on the fade clock (else None).
        """
        with self._scope_lock:
            if generation != self._scope_generation:
                start = 0
            start = max(0, min(start, len(self._scope_dots) // 2))
            stamps = (
                None
                if self.machine.rules.storage_scope
                else self._scope_stamps[start:]
            )
            return (
                self._scope_generation,
                start,
                self._scope_dots[2 * start :],
                stamps,
            )

    def submit(self, action: Action) -> None:
        """Queue an operator action; safe from any thread."""
        if len(self._actions) >= ACTION_QUEUE_LIMIT:
            raise QueueFull("too many actions waiting")
        self._actions.append(action)

    def tape_backlog(self) -> int:
        """Return the frames queued for, or not yet read from, the reader.

        Safe from any thread (the reader part is a benign race).
        """
        reader = self.machine.reader
        return self._queued_frames + max(0, len(reader.frames) - reader.pos)

    def place_tape(self, frames: list[int]) -> None:
        """Queue tape for the reader, behind what is left; any thread.

        Like loading the reader by hand, this works with the power off.

        Raises
        ------
        QueueFull
            If the reader would hold more than `TAPE_BACKLOG_LIMIT` frames.
        """
        with self._queued_lock:
            if self.tape_backlog() + len(frames) > TAPE_BACKLOG_LIMIT:
                raise QueueFull("too much tape waiting in the reader")
            self._queued_frames += len(frames)
        self._actions.append(_PlaceTape(tuple(frames)))

    def punched(self) -> bytes:
        """Return the punched tape not yet torn off, as raw frames.

        Built when asked; safe from any thread.  The runner replaces or
        shortens the punch's list only under the lock, and ``bytes`` of a
        list of small ints runs without releasing the GIL, so a frame
        punched meanwhile is either in or out, never half.
        """
        with self._punched_lock:
            return bytes(self.machine.punch.frames)

    def stop(self) -> None:
        """Ask the thread to finish; join it to wait."""
        self._stopping.set()

    @override
    def run(self) -> None:
        while not self._stopping.is_set():
            try:
                self._pass()
            except Exception as exc:
                self._failed(exc)

    def _failed(self, exc: Exception) -> None:
        """Stop the machine after an emulator bug, and say so on the desk.

        The lamps freeze; RESET, CLEAR or the power switch recover.
        """
        traceback.print_exception(exc, file=sys.stderr)
        self.machine.halt = Halt.HANG
        self._was_running = False
        self.state.note = f"the emulator failed: {type(exc).__name__}"
        self._sleep(FRAME_SECONDS)  # a failure every pass must not spin

    # ------------------------------------------------ the loop

    def pump(self, passes: int = 1) -> None:
        """Make ``passes`` passes of the run loop, on the calling thread.

        Each pass applies queued actions, then runs one batch of orders or
        one field if the machine is running (and, at real speed, not ahead
        of the clock), or else waits, at most until the next frame.  A
        snapshot is published when a frame has passed.  The thread calls
        this; tests call it directly.
        """
        for _ in range(passes):
            self._pass()

    def _pass(self) -> None:
        m = self.machine
        st = self.state
        while self._actions:
            before = m.halt
            self._apply(self._actions.popleft())
            self._note_stop(before)
        self._turn_crank()
        ahead = self._ahead() if st.real_speed and self._was_running else 0.0
        running = self._advance(ahead)
        self._tick_fade()
        self._settle_crank()
        self._account(pace=running and st.real_speed)
        now = self._clock()
        if now >= self._next_frame:
            self.publish()
            self._next_frame = now + FRAME_SECONDS
        if not running:
            wait = self._next_frame - self._clock()
            if ahead > 0:
                wait = min(wait, ahead)
            self._sleep(max(0.0, wait))

    def _crank_can_press(self) -> bool:
        """Whether a crank notch could press the primed field's button now:
        the button's rule (BMO XII-6) with the power on, at a stop.
        """
        m = self.machine
        return (
            self.state.power
            and self._powering_from is None
            and self._stopped()
            and m.field_switches[m.primed] is Switch.NEUTRAL
            and not m.continue_light
        )

    def _turn_crank(self) -> None:
        """Spend owed notches, one per stop the button could press.

        INFERRED: a press can leave the machine running on through fields
        switched down; the later passes run it to its next stop, where the
        next notch is spent.
        """
        m = self.machine
        while self._crank_owed and self._crank_can_press():
            self._crank_owed -= 1
            self._cranking = True
            before = m.halt
            self._press_field()
            self._note_stop(before)
            if m.halt is Halt.RUNNING:
                return
        self._settle_crank()

    def _settle_crank(self) -> None:
        """Drop owed notches once the machine stops where the crank cannot
        go on (an HTR, a trap halt, a reader wait, an emulator stop, or a
        field whose switch is not neutral).
        """
        m = self.machine
        if m.halt is Halt.RUNNING:
            if all(sw is Switch.DOWN for sw in m.field_switches):
                # The press runs freely and will never reach a field stop.
                self._crank_owed = 0
                self._cranking = False
            return
        if not self._crank_can_press():
            self._crank_owed = 0
        if not self._crank_owed:
            self._cranking = False

    def _advance(self, ahead: float) -> bool:
        """Finish powering on, keep pace, or run a batch; True if it ran."""
        m = self.machine
        st = self.state
        if self._powering_from is not None:
            if self._clock() - self._powering_from >= POWER_ON_SECONDS:
                self._power_on()
            return False
        if ahead > 0:
            # Keeping pace: the real machine is still busy with what ran.
            whole = all(s is Switch.DOWN for s in m.field_switches)
            busy = m.halt is Halt.RUNNING and whole
            self._sample(_ALL_FIELDS if busy else 0)
            return False
        if st.power and m.halt is Halt.RUNNING:
            self._run_batch()
            self._note_stop(Halt.RUNNING)
            self._note_end()
            return True
        self._was_running = False
        if st.power:
            self._sample(0)
        return False

    def _ahead(self) -> float:
        """Seconds the machine is ahead of the clock at real speed.

        A lag behind the clock longer than `MAX_LAG_SECONDS` is forgiven
        rather than caught up.
        """
        ahead = self._owed - (self._clock() - self._pace_start)
        if ahead < -MAX_LAG_SECONDS:
            self._pace_start = self._clock() - self._owed
        # Below a microsecond is rounding, too short to wait for.
        return ahead if ahead >= PACE_RESOLUTION else 0.0

    @property
    def pacing_seconds(self) -> float:
        """Seconds still to wait at real speed for the clock to catch up
        with the orders already run (0 when it has).
        """
        if not (self.state.real_speed and self._was_running):
            return 0.0
        ahead = self._owed - (self._clock() - self._pace_start)
        return ahead if ahead >= PACE_RESOLUTION else 0.0

    def _run_batch(self) -> None:
        m = self.machine
        if not self._was_running:
            self._was_running = True
            self._pace_start = self._clock()
            self._owed = 0.0
        if all(s is Switch.DOWN for s in m.field_switches):
            step = m.step
            n = self._rng.randint(SAMPLE_EVERY // 2, SAMPLE_EVERY * 3 // 2)
            if self.state.real_speed:
                # End the batch at the first device output, so that one
                # batch never owes the clock much more than one order.
                out = self._outputs()
                for _ in range(n):
                    step()
                    if m.halt is not Halt.RUNNING or self._outputs() != out:
                        break
            else:
                for _ in range(n):
                    step()
                    if m.halt is not Halt.RUNNING:
                        break
            self._sample(_ALL_FIELDS)
            return
        # Field by field, stopping at a field whose switch is not down
        # (BMO XII-7), as `Machine.run` does.
        primed = m.primed
        if m.field_switches[primed] is not Switch.DOWN:
            m.halt = Halt.FIELD_STOP
            self._sample(0)
            return
        m.step_field()
        self._sample(_one_hot(primed, len(Field)))

    def _note_stop(self, before: Halt) -> None:
        m = self.machine
        if m.halt is not before and m.halt in EMULATOR_STOPS:
            detail = f": {m.halt_detail}" if m.halt_detail else ""
            self.state.note = f"{m.halt.value}{detail}"

    def _note_end(self) -> None:
        """Add `stop_note`'s line to the desk's note when a run halts.

        Waits for tape or a typed line, and field stops, are not ends.  A
        line already on the note is not added again.
        """
        if self.stop_note is None or self.machine.halt in _NOT_ENDS:
            return
        line = self.stop_note()
        if line and line not in self.state.note.split("\n"):
            st = self.state
            st.note = f"{st.note}\n{line}" if st.note else line

    # ------------------------------------------------ real speed

    def _outputs(self) -> tuple[int, int, int]:
        m = self.machine
        return len(m.printer.lines), len(m.typewriter), len(m.punch.frames)

    def _devices(self) -> tuple[int, int, int, int]:
        m = self.machine
        return (
            m.steps,
            len(m.printer.lines),
            m.reader.pos,
            len(m.punch.frames),
        )

    def _account(self, *, pace: bool) -> None:
        """Pass program typewriter output to the paper and, at real speed,
        add what was run to the time owed to the clock.
        """
        m = self.machine
        t = self.timing
        chars = 0
        tw = self.state.typewriter
        typed = m.typed
        k = 0
        for at, text in enumerate(m.typewriter[self._typed :], self._typed):
            # Lines typed for SAMPLE go on the paper where they were typed
            # (planner's call 131).
            while k < len(typed) and typed[k][0] <= at:
                tw.typed_line(typed[k][1])
                k += 1
            tw.program_output(text)
            chars += len(text)
        for _, text in typed[k:]:
            tw.typed_line(text)
        typed.clear()
        self._follow_scope()
        seen = self._devices()
        orders, lines, read, punched = (
            max(0, new - old)
            for new, old in zip(seen, self._seen, strict=True)
        )
        self._limit()
        self._typed = len(m.typewriter)
        self._seen = self._devices()
        if not pace:
            return
        self._owed += (
            orders * t.order_seconds
            + lines * t.printer_line_seconds
            + chars * t.typewriter_char_seconds
            + read * t.reader_frame_seconds
            + punched * t.punch_frame_seconds
        )

    def _tick_fade(self) -> None:
        """Add the wall time since the last pass to the fade clock if the
        machine was not running orders: stopped, waiting or off
        (planner's call 149).
        """
        wall = self._clock()
        if self.machine.halt is not Halt.RUNNING or not self.state.power:
            self._fade_stopped += wall - self._fade_wall
        self._fade_wall = wall

    def _fade_now(self, steps: int | None = None) -> float:
        """Return the fade clock at order count STEPS (default now): the
        machine time of the orders run, plus the wall time stopped.
        """
        if steps is None:
            steps = self.machine.steps
        return steps * self.timing.order_seconds + self._fade_stopped

    def _follow_scope(self) -> None:
        """Bring the scope face's dots up to the machine's screen.

        The panel takes no pictures, so the film is thrown away; a screen
        past `SCOPE_POINT_LIMIT` points loses its oldest.  The lab scope
        (before 1968) keeps only its glowing dots (`_follow_glow`).
        """
        scope = self.machine.scope
        scope.drop_film()
        if not self.machine.rules.storage_scope:
            self._follow_glow()
            return
        screen = scope.screen
        fresh = (
            scope.erasures != self._scope_erasures
            or len(screen) < self._scope_taken
        )
        if len(screen) > SCOPE_POINT_LIMIT:
            del screen[: len(screen) - SCOPE_POINT_LIMIT]
            del scope.steps[: len(scope.steps) - SCOPE_POINT_LIMIT]
            fresh = True
        if not fresh and len(screen) == self._scope_taken:
            return
        start = 0 if fresh else self._scope_taken
        dots: list[int] = []
        half = SCOPE_GRID / 2
        for point in screen[start:]:
            x, y = point.unit()
            dots.append(round((1 + x) * half))
            dots.append(round((1 - y) * half))
        with self._scope_lock:
            if fresh:
                self._scope_generation += 1
                self._scope_dots = dots
            else:
                self._scope_dots.extend(dots)
        self._scope_erasures = scope.erasures
        self._scope_taken = len(screen)

    def _follow_glow(self) -> None:
        """Bring the lab scope's glow up to date (planner's call 150).

        Each new point is stamped on the fade clock; dots older than
        `SCOPE_GLOW_SECONDS` are dropped, and at most `SCOPE_POINT_LIMIT`
        kept.  Any change is a new generation, sent whole.  An erase
        clears the machine's screen but not the glow, which fades.
        """
        scope = self.machine.scope
        screen = scope.screen
        if scope.erasures != self._scope_erasures or len(screen) < (
            self._scope_taken
        ):
            self._scope_taken = 0
        new = screen[self._scope_taken :]
        dots: list[int] = []
        stamps: list[float] = []
        half = SCOPE_GRID / 2
        for point, step in zip(
            new, scope.steps[self._scope_taken :], strict=True
        ):
            x, y = point.unit()
            dots.append(round((1 + x) * half))
            dots.append(round((1 - y) * half))
            stamps.append(self._fade_now(step))
        # The screen is only a feed here: keep it short.
        del screen[:]
        del scope.steps[:]
        self._scope_erasures = scope.erasures
        self._scope_taken = 0
        with self._scope_lock:
            old = self._scope_stamps
            keep = bisect.bisect_left(
                old, self._fade_now() - SCOPE_GLOW_SECONDS
            )
            if not new and keep == 0:
                return
            all_dots = self._scope_dots[2 * keep :] + dots
            all_stamps = old[keep:] + stamps
            if len(all_stamps) > SCOPE_POINT_LIMIT:
                cut = len(all_stamps) - SCOPE_POINT_LIMIT
                all_dots = all_dots[2 * cut :]
                all_stamps = all_stamps[cut:]
            self._scope_generation += 1
            self._scope_dots = all_dots
            self._scope_stamps = all_stamps

    def _limit(self) -> None:
        """Keep device output bounded (the panel only; ``r1 run`` has its
        step limit).

        Paper keeps its last `PAPER_LIMIT` lines.  Punching to
        `TAPE_BACKLOG_LIMIT` frames, or writing a magnetic tape past
        `MAG_TAPE_LIMIT` items (or past its length when mounted, if that is
        longer), stops the machine with a note.  What the last batch wrote
        past the limit is kept; output more than `LIMIT_HEADROOM` past it
        (only by pressing CONTINUE again and again) is dropped.
        """
        m = self.machine
        st = self.state
        lines = m.printer.lines
        if len(lines) > PAPER_LIMIT:
            gone = len(lines) - PAPER_LIMIT
            del lines[:gone]
            # Page breaks count lines from the top of the paper kept.
            st.page_breaks[:] = [b - gone for b in st.page_breaks if b >= gone]
        for paper in (m.typewriter, st.typewriter.paper):
            if len(paper) > PAPER_LIMIT:
                del paper[: len(paper) - PAPER_LIMIT]
        frames = m.punch.frames
        if len(frames) > TAPE_BACKLOG_LIMIT + LIMIT_HEADROOM:
            with self._punched_lock:
                del frames[TAPE_BACKLOG_LIMIT + LIMIT_HEADROOM :]
        if len(frames) >= TAPE_BACKLOG_LIMIT and len(frames) > self._punch_len:
            self._stop(PUNCH_FULL)
        self._punch_len = len(frames)
        for unit, tape in m.mag_tapes.items():
            limit = self._tape_limits.get(unit, MAG_TAPE_LIMIT)
            if len(tape.items) > limit + LIMIT_HEADROOM:
                del tape.items[limit + LIMIT_HEADROOM :]
                tape.position = min(tape.position, len(tape.items))
            n = len(tape.items)
            if n > limit and n > self._tape_lens.get(unit, 0):
                self._stop(f"end of tape on unit {unit}")
            self._tape_lens[unit] = n

    def _stop(self, note: str) -> None:
        """Stop the machine for a reason of the panel's own, with a note.

        A machine already stopped (at a field, when stepping) stays as it
        is; the note still says why it must not go on.
        """
        m = self.machine
        if m.halt is Halt.RUNNING:
            # INFERRED: stopped as by RESET's halt, so CONTINUE resumes.
            m.halt = Halt.HTR
        self.state.note = note

    # ------------------------------------------------ actions

    def _apply(self, action: Action | _PlaceTape) -> None:
        m = self.machine
        st = self.state
        # Things done outside the machine work with the power off.
        if isinstance(action, _PlaceTape):
            m.place_tape(list(action.frames))
            with self._queued_lock:
                self._queued_frames -= len(action.frames)
            self._seen = self._devices()
            return
        if isinstance(action, Power):
            self._power()
            return
        if isinstance(action, Throttle):
            st.real_speed = action.real
            self._was_running = False
            return
        if isinstance(action, TearPunch):
            self._tear(action)
            return
        # Switches are physical: they keep their place with the power off
        # and take effect when it comes on.
        if isinstance(
            action,
            Toggle | FieldSwitch | ContinueSwitch | TrapSwitch | ManyOne,
        ):
            self._apply_switch(action)
            return
        if not st.power or self._powering_from is not None:
            return
        if isinstance(action, TypeKey):
            m.type_keys(action.key)  # resumes SAMPLE if it waits
        elif isinstance(action, EraseScope):
            m.scope.erase()
        else:
            self._apply_powered(action)

    def _tear(self, action: TearPunch) -> None:
        """Tear off the punched tape; into the reader only if it fits."""
        m = self.machine
        st = self.state
        n = len(m.punch.frames) if action.frames is None else action.frames
        with self._queued_lock:
            torn = m.punch.frames[:n]
            if action.to == "reader":
                if self.tape_backlog() + len(torn) > TAPE_BACKLOG_LIMIT:
                    st.note = READER_FULL
                    return
                m.place_tape(torn)
            with self._punched_lock:
                m.punch.frames = m.punch.frames[n:]
        if st.note in (PUNCH_FULL, READER_FULL):
            st.note = ""
        self._seen = self._devices()

    def _apply_switch(
        self,
        action: Toggle | FieldSwitch | ContinueSwitch | TrapSwitch | ManyOne,
    ) -> None:
        m = self.machine
        match action:
            case Toggle(reg, n, pos):
                m.set_toggle(SPECIAL_BASE + LIGHT_REGISTERS.index(reg), n, pos)
            case FieldSwitch(f, pos):
                was = m.field_switches[f]
                m.field_switches[f] = pos
                if not self.state.power or self._powering_from is not None:
                    return
                if was is Switch.UP and pos is Switch.NEUTRAL:
                    # BMO XII-6: raised and then lowered to neutral primes.
                    m.prime(f)
                elif pos is Switch.DOWN and m.primed is f and self._stopped():
                    # Depressed: execute the primed field, and carry on
                    # through the fields whose switches are down.
                    m.halt = Halt.RUNNING
            case ContinueSwitch(pos):
                m.continue_switch = pos
            case TrapSwitch(pos):
                m.trap_switch = pos
            case ManyOne(pos):
                self.state.many_one = pos

    def _apply_powered(self, action: Action) -> None:  # noqa: C901, PLR0912
        m = self.machine
        st = self.state
        tw = st.typewriter
        match action:
            case FieldButton(f):
                # BMO XII-6: the button works when the field's switch is
                # neutral, and executes the field if it is primed.
                if m.primed is f and m.field_switches[f] is Switch.NEUTRAL:
                    self._press_field()
            case Crank(n):
                if self._crank_can_press() or self._cranking:
                    self._crank_owed = min(CRANK_NOTCHES, self._crank_owed + n)
            case ContinueButton():
                m.press_continue()
            case TrapButton():
                m.press_trap()
            case Clear(group, _):
                console.clear(m, group)
                st.note = ""
            case Reset():
                m.reset()
                st.note = ""
                self._crank_owed = 0
                self._cranking = False
                self._was_running = False  # stopped: nothing left to pace
            case Load():
                m.load_paper_tape()
            case FeedTape(held_ms):
                # INFERRED: feed punches at the punch rate while held.
                # A full punch takes no more (see `_limit`).
                n = int(held_ms / 1000 / self.timing.punch_frame_seconds)
                room = TAPE_BACKLOG_LIMIT - len(m.punch.frames)
                m.punch.frames.extend([FLEX_FEED] * min(max(1, n), room))
                if room <= max(1, n):
                    st.note = PUNCH_FULL
                self._seen = self._devices()
            case AdvancePrinter():
                printer = m.printer
                if printer.current is not None:
                    printer.lines.append("".join(printer.current).rstrip())
                    printer.current = None
                st.page_breaks.append(len(printer.lines))
            case ReadIn():
                tw.press_read_in()
            case ReadOut():
                tw.press_read_out()
            case Select(reg):
                tw.select(m, reg)
            case Keyboard(reg):
                tw.keyboard(m, reg)
            case Key(digit):
                tw.key(m, digit)
            case (
                Power()
                | Throttle()
                | TearPunch()
                | Toggle()
                | FieldSwitch()
                | ContinueSwitch()
                | TrapSwitch()
                | ManyOne()
                | TypeKey()
                | EraseScope()
            ):
                pass  # applied in `_apply`

    def _stopped(self) -> bool:
        """Whether the machine stands at a primed field, free to go on:
        a field stop, or a halt (RESET's included) with the continue
        light off.
        """
        m = self.machine
        return m.halt is Halt.FIELD_STOP or (
            m.halt is Halt.HTR and not m.continue_light
        )

    def _press_field(self) -> None:
        """Execute the primed field, then carry on as the switches say.

        BMO XII-6/7 has all switches down for "fully automatic execution
        once the cycle has been entered".  INFERRED: after a button
        executes a field the cycle carries on through the fields whose
        switches are down and stops at the next primed field whose switch
        is up or neutral (`Halt.FIELD_STOP`).  A stop the field itself
        makes (an HTR, a trap, a reader wait...) stands.  From any other
        stop (a trap halt, an emulator stop) the field runs alone.
        """
        m = self.machine
        go_on = self._stopped()
        m.halt = Halt.FIELD_STOP if go_on else m.halt
        before = m.halt
        m.step_field()
        if go_on and m.halt is before and not m.continue_light:
            down = m.field_switches[m.primed] is Switch.DOWN
            m.halt = Halt.RUNNING if down else Halt.FIELD_STOP

    def _power(self) -> None:
        """Turn the power on, starting the lamp sequence, or off.

        INFERRED: switching off stops the machine as RESET does; power-on
        clears it again in any case (`console.power_on`).
        """
        st = self.state
        self._samples = []
        self._was_running = False
        self._crank_owed = 0
        self._cranking = False
        if st.power:
            st.power = False
            self._powering_from = None
            self.machine.reset()
        else:
            st.power = True
            self._powering_from = self._clock()

    def _power_on(self) -> None:
        self._powering_from = None
        self._samples = []
        console.power_on(self.machine)
        self.state.note = ""

    # ------------------------------------------------ lamps

    def _sample(self, executing: int) -> None:
        m = self.machine
        tw = self.state.typewriter
        sp = m.special
        self._samples.append(
            (
                m.a[1],
                m.i,
                m.ctr,
                m.b[0],
                sp[0],
                sp[1],
                sp[2],
                sp[3],
                _one_hot(m.primed, len(Field)),
                executing,
                int(m.continue_light),
                int(m.halt is Halt.TRAP_HALT),
                _one_hot(m.trap_point - 1, LAMPS["trap_points"]),
                int(m.low_paper_tape),
                int(tw.read_in),
                _one_hot(_carriage_lamp(tw), LAMPS["carriage"]),
                int(m.blue_light),
            )
        )

    def _lamps(self) -> dict[str, list[float]]:
        """Brightness of every lamp over the frame; starts a new frame."""
        out = {name: [0.0] * n for name, n in LAMPS.items()}
        if not self.state.power:
            out["off"] = [1.0]
            return out
        out["on"] = [1.0]
        if self._powering_from is not None:
            # Light the lamps one by one across the panel, then hold.
            done = (self._clock() - self._powering_from) / (
                POWER_ON_SECONDS * 0.75
            )
            for name, k in _SWEEP[: int(min(1.0, done) * len(_SWEEP))]:
                out[name][k] = 1.0
            return out
        if not self._samples:
            self._sample(0)
        samples, self._samples = self._samples, []
        total = len(samples)
        for j, name in enumerate(_SAMPLED):
            width = LAMPS[name]
            counts = [0.0] * width
            for value, c in Counter(s[j] for s in samples).items():
                if j == _EXECUTING and value == _ALL_FIELDS:
                    counts = [x + c / width for x in counts]
                    continue
                v = value
                while v:
                    low = v & -v
                    counts[width - low.bit_length()] += c
                    v ^= low
            out[name] = [x / total for x in counts]
        return out

    # ------------------------------------------------ snapshot

    def publish(self) -> None:
        """Publish a snapshot of the frame so far and start a new frame."""
        m = self.machine
        st = self.state
        snapshot: Snapshot = {
            "lamps": self._lamps(),
            "switches": self._switches(),
            "power": st.power,
            "real_speed": st.real_speed,
            "typewriter": [
                {"text": line.text, "red": line.red}
                for line in st.typewriter.paper[-HISTORY:]
            ],
            "printer": self._printer(),
            "reader_frames_left": len(m.reader.frames) - m.reader.pos,
            "punch_frames": len(m.punch.frames),
            "mag_tapes": {
                str(unit): {
                    "items": len(tape.items),
                    "position": tape.position,
                }
                for unit, tape in sorted(m.mag_tapes.items())
            },
            "note": st.note,
            "bell": m.bell,
            "blue_light": m.blue_light,
            "scope": (
                {
                    "tube": "611" if m.rules.storage_scope else "lab",
                    "generation": self._scope_generation,
                    "dots": len(self._scope_dots) // 2,
                    "erasures": m.scope.erasures,
                    "now": (
                        round(self._fade_now(), 6)
                        if self._scope_stamps and not m.rules.storage_scope
                        else None
                    ),
                }
                if m.rules.has_scope
                else None
            ),
        }
        st.publish(snapshot)

    def _switches(self) -> dict[str, Any]:
        m = self.machine
        return {
            "toggles": {
                reg: [
                    m.toggle(SPECIAL_BASE + idx, n).value for n in range(1, 16)
                ]
                for idx, reg in enumerate(LIGHT_REGISTERS)
            },
            "fields": {f.name: m.field_switches[f].value for f in Field},
            "continue": m.continue_switch.value,
            "trap": m.trap_switch.value,
            "many_one": self.state.many_one.value,
        }

    def _printer(self) -> list[str]:
        """Return the last printer lines, `PAGE_BREAK` where pages end."""
        lines = self.machine.printer.lines
        breaks = self.state.page_breaks
        start = max(0, len(lines) - HISTORY)
        out: list[str] = []
        b = 0
        while b < len(breaks) and breaks[b] < start:
            b += 1
        for k in range(start, len(lines) + 1):
            while b < len(breaks) and breaks[b] == k:
                out.append(PAGE_BREAK)
                b += 1
            if k < len(lines):
                out.append(lines[k])
        return out[-HISTORY:]

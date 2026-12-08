# Front Panel Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `r1 panel` serves a virtual R1 operator's station (console, typewriter, reader, punch, printer, mag tapes) to a browser, driven by the emulator running in the same process.

**Architecture:** The CPU gains the console's switch semantics (forced toggles, field-by-field execution, trap and continue switches, a reader that waits). Pure-Python console functions (typewriter read-in/out, clear switches) and a timing model sit beside it. A `Runner` thread owns the `Machine`, applies operator actions between orders, samples lamps into a `PanelState`, and throttles; a standard-library HTTP server streams `PanelState` snapshots to browsers with Server-Sent Events and takes actions as JSON POSTs.

**Tech Stack:** Python 3.13+ standard library only (`http.server`, `ssl`, `threading`, `json`, `importlib.resources`); static HTML/CSS/JS, no frameworks or build step; pytest.

**Spec:** `docs/superpowers/specs/2026-12-07-front-panel-design.md`. Console source: BMO XII and Fig. 5, `sources/102726213.txt` lines 1935-2260.

## Global Constraints

- No new runtime dependencies. Dev dependencies only if unavoidable (none expected).
- Anti-goal: with every toggle neutral, every field switch down, continue neutral and trap down, `Machine.run` behaves and performs as today. The existing suite must pass unchanged at every task, and `step()` must not get slower than a few per cent (check with `tests/programs_test.py` wall time before and after Task 4).
- `r1 run` behaviour is unchanged (it never sets `reader_waits`, never touches switches).
- Behaviour not settled by a source is marked `INFERRED` in code and listed in `docs/isa.md`, as the project already does.
- Lamp groups: 54-bit registers in listing groups 2 5 2 4 5 octal digits; 15-bit registers in five triads. Light #1 is the high-order bit (`cpu.light(n)`).
- `--listen` default `127.0.0.1` and a free port; `--tls-cert`/`--tls-key` both or neither; access open unless `--access-key`.
- One operator; watchers' inputs are inert in the page *and* refused by the server; a watcher is told someone else is operating. Control is free when the operator disconnects or has been idle 10 minutes.
- Public-server limits: reader uploads capped at 4 MiB, at most 32 concurrent event streams; nothing written to disk except the `--mag-tape` files named on the command line.
- Run `nox -s lint` as the last step before every commit.

## Review Focus

1. An operator flips a toggle on a light the running program is also changing: the light must show the switch's value at every sample, never the program's (Task 1 test `test_forced_bit_survives_program_turn_on_and_store`).
2. LOAD PAPER TAPE with an empty reader in the panel: the machine waits with LOW PAPER TAPE lit, and placing a tape finishes the load exactly as if the tape had been there (Task 3 test `test_load_waits_then_boots_when_tape_placed`).
3. Field stepping through an order that traps, halts on HTR, or repeats must end in the same state as `step()` (Task 4 test `test_field_stepping_matches_step` over the program corpus, including a repeat-mode and a trapping program).
4. A watcher (second browser) POSTs an action anyway: refused with 403 and no effect (Task 8 test `test_watcher_action_refused`).
5. Malformed or oversized uploads and actions (bad `.oct`, 5 MiB body, unknown action type, light 16): a 400/413 with a message, the machine untouched, the server still serving (Task 8 tests `test_bad_upload_rejected`, `test_bad_action_rejected`).

---

### Task 1: Switches and forced light toggles

**Files:**
- Modify: `src/r1_emulator/cpu.py` (new `Switch`; `Machine` fields; `set_lights`; the light-register branch of `write`)
- Test: `tests/console_test.py` (new)

**Interfaces:**
- Produces: `class Switch(Enum)` in `cpu.py` with members `UP`, `NEUTRAL`, `DOWN` (values `"up"`, `"neutral"`, `"down"`). `Machine.forced_on: list[int]` and `Machine.forced_off: list[int]` (4 entries each, SL IL ML TL, default zeros). `Machine.set_toggle(reg: int, n: int, pos: Switch) -> None` for `reg` in `SL..TL`, `n` 1-15; it updates the masks and immediately applies them to the light. `Machine.toggle(reg: int, n: int) -> Switch`.
- `continue_switch` becomes `Switch` (default `Switch.NEUTRAL`); existing `== "down"` comparison updated.

- [ ] **Step 1: Write the failing tests** in `tests/console_test.py`:
  - `test_toggle_up_lights_and_holds`: `set_toggle(SL, 3, Switch.UP)` → `light_on(SL, light(3))`; then `turn_off(SL, light(3))` and `set_lights(SL, 0)` leave it on.
  - `test_toggle_down_holds_off`: `set_toggle(ML, 2, Switch.DOWN)`; `turn_on(ML, ML_REPEAT)` leaves it off.
  - `test_forced_bit_survives_program_turn_on_and_store`: program storing all-ones into 77772 (ML, the OR path in `write`) and a class 4 OP1=2 turn-off of TL with toggles forcing ML#1 down and TL#5 up; after `run`, ML#1 off and TL#5 on, other bits as the program left them.
  - `test_neutral_returns_control`: up then neutral; the light keeps its value until the program changes it.
  - `test_all_neutral_is_unchanged`: masks zero, `set_lights(IL, 0o12345)` gives `0o12345`.
- [ ] **Step 2: Run** `uv run pytest tests/console_test.py -n 0 -q`. Expected: FAIL (no `Switch`).
- [ ] **Step 3: Implement.** Forced value is `(value & ~(on | off)) | on`, applied in `set_lights` and in `write`'s `idx < 4` branch (OR, then force). Nothing else writes `special[0..3]` directly (class 4 OP1=3 hangs for OP4<4; verify with grep).
- [ ] **Step 4: Run** the new tests and the full suite: `uv run pytest -q`. Expected: all pass.
- [ ] **Step 5: Commit** `Add console toggles that force SL, IL, ML and TL lights`.

### Task 2: Continue and trap switches, RESET

**Files:**
- Modify: `src/r1_emulator/cpu.py`
- Test: `tests/console_test.py`

**Interfaces:**
- Consumes: `Switch` (Task 1).
- Produces: `Machine.trap_switch: Switch = Switch.DOWN`; `Machine.trap_point: int` (0 none, 1-4 as BMO XII-8); `Machine.bell: int` (count of rings, for the page to play a bell when it rises); `Machine.press_trap() -> None`; `Machine.reset() -> None`.

- [ ] **Step 1: Write the failing tests:**
  - `test_continue_up_halts_and_rings`: HTR with `continue_switch=Switch.UP` → `Halt.HTR`, `bell == 1`; neutral → `bell == 0`; down → no halt (as today).
  - `test_trap_switch_neutral_halts_with_trap_point` (parametrised over the four trap points; reuse a control-tag and an arithmetic-tag program from `tests/cpu_test.py`/`programs_test.py`): `halt is Halt.TRAP_HALT`, `trap_point` as BMO lists; `press_trap()` then `run()` transfers to the trap address exactly as with the switch down.
  - `test_trap_switch_up_behaves_like_neutral` (INFERRED).
  - `test_reset_stops_and_clears_control_state`: after `reset()` the machine is halted (`Halt.HTR`), `_pending_target`, `_pending_trap`, `repeat_active`, `_next_from_u` cleared; registers and memory untouched.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Implement.** In `_trap`, when `trap_switch` is not `DOWN`, set `halt = TRAP_HALT` and `trap_point`; the pending trap is still taken at the next fetch after `press_trap`. Pass the trap point into `_trap` from its four call sites (1: after loading I; 2: after S; 3: control tag after AUX; 4: status after AUX). `reset` is BMO XII-5 "turns off all control flip-flops". (Task 4 adds re-priming FETCH to it.)
- [ ] **Step 4: Run** the full suite. Expected: pass.
- [ ] **Step 5: Commit** `Model the console continue and trap switches and RESET`.

### Task 3: A reader that waits for tape

**Files:**
- Modify: `src/r1_emulator/cpu.py` (`Halt`, `_read_tape`, new resume), `src/r1_emulator/devices.py` (`TapeReader.append`)
- Test: `tests/console_test.py`

**Interfaces:**
- Produces: `Halt.READER_WAIT = "waiting for paper tape"`; `Machine.reader_waits: bool = False`; `TapeReader.append(frames: list[int]) -> None` (adds behind what is left, discarding what has been read); `Machine.place_tape(frames: list[int]) -> None` (appends; if `halt is READER_WAIT`, resumes the waiting order from OPN through AUX, as `press_continue` finishes an order); `Machine.low_paper_tape` property (`halt is READER_WAIT`).

- [ ] **Step 1: Write the failing tests:**
  - `test_load_waits_then_boots_when_tape_placed`: `Machine(reader_waits=True)`, `load_paper_tape()` with an empty reader → `READER_WAIT`, `low_paper_tape`; `place_tape(self_loading_tape(...))` of `programs/tree.oct` (as `tests/programs_test.py::boot` builds it); `run()` ends in the same state (registers, memory, printer lines) as `boot("tree")` + `run()`.
  - `test_wait_mid_tape`: split a tape in two at an arbitrary frame inside a word; placing the second half resumes and gives the same memory as the whole tape.
  - `test_reader_test_waits_at_121`: as `test_reader_test_reads_its_own_tape` but `reader_waits=True`: halts `READER_WAIT`; `place_tape(punch frames)` continues without `start(0o120)`, and the result matches the existing test's.
  - `test_run_still_reports_empty`: default `Machine()` still gives `Halt.TAPE_EMPTY`.
  - `test_append_keeps_unread`: `TapeReader` with 3 frames, 1 read; `append([9])` → remaining `[f2, f3, 9]`.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Implement.** Mark the wait `INFERRED` (spec: no source says) in code and `docs/isa.md`. Resuming re-enters `_opn` for the order in `I`; the partial word already shifted into U/R is kept, so the read loop simply carries on.
- [ ] **Step 4: Run** the full suite. Expected: pass.
- [ ] **Step 5: Commit** `Let the paper-tape reader wait for tape at the console`.

### Task 4: Field-by-field execution

**Files:**
- Modify: `src/r1_emulator/cpu.py` (split `step`/`_execute` into per-field methods; `run`)
- Test: `tests/fields_test.py` (new)

**Interfaces:**
- Produces: `class Field(IntEnum)`: `FETCH=0, SETU=1, SETS=2, OPN=3, AUX=4` (execution order; BMO labels them F0 F1 F4 F2 F3). `Machine.field_switches: list[Switch]` (5, default all `DOWN`). `Machine.primed: Field` (default `FETCH`). `Machine.executing: Field | None` (set only while a field runs). `Machine.step_field() -> None` executes the primed field and primes the next. `Halt.FIELD_STOP = "stopped at field switch"`. `Machine.prime(field: Field) -> None` (abandons the rest of the cycle in progress; INFERRED, spec "Priming mid-cycle").
- `step()` keeps its signature and semantics: it runs FETCH..AUX by calling the same five per-field methods directly (no dispatch table), so whole-order and field-by-field execution share one implementation.
- `run()`: if every field switch is `DOWN`, the existing loop over `step()`; otherwise a loop over `step_field()` that, before executing a field whose switch is not `DOWN`, stops with `halt = FIELD_STOP` and that field primed.
- Next field after AUX: `SETU` when repeat mode carries on (no fetch), else `FETCH`. After an abandoned order (`_AbortError`: trap point 2, hang, HTR handled as below), `FETCH`. HTR halts with `OPN` executed and `AUX` primed; `press_continue` executes AUX. LOAD PAPER TAPE enters at `OPN` (BMO XII-5: "An execution sequence is started in OPN"). Native stand-ins run as the FETCH field.

- [ ] **Step 1: Write the failing tests** in `tests/fields_test.py`:
  - `test_field_stepping_matches_step`, parametrised over a corpus: every `LOOPING` program for a fixed 2,000 orders, `tree`, `reader-test-1964`, the tag-test and float-range programs from `tests/programs_test.py`, and an MT-system boot from `tests/mt_system_test.py`. Run one machine with `step()` and a twin with `step_field()` until both have completed the same number of orders (`steps`); compare `a`, `b`, `special`, `mem`, `tags`, `i`, `halt`, printer lines, punch frames.
  - `test_fields_prime_in_order`: from `FETCH`, five `step_field()` calls prime SETU, SETS, OPN, AUX, FETCH in turn; `executing` is `None` between calls.
  - `test_neutral_field_switch_stops_there`: OPN switch `NEUTRAL`; `run()` → `FIELD_STOP` with `primed is Field.OPN`; `step_field()` (the push button) executes OPN only.
  - `test_repeat_mode_skips_fetch`: a repeat-mode order primes `SETU` after AUX while repeating.
  - `test_htr_primes_aux`, `test_load_enters_at_opn`, `test_prime_abandons_cycle`.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Implement.** Keep `_AbortError` handling inside each field method so every exit leaves `primed` consistent. Add the FETCH re-prime to `reset()` (Task 2).
- [ ] **Step 4: Run** the full suite and compare `uv run pytest tests/programs_test.py -n 0 -q` wall time with the time on `main`: within a few per cent.
- [ ] **Step 5: Commit** `Execute the instruction cycle field by field`.

### Task 5: Console functions: typewriter, keyboard, clear switches, power

**Files:**
- Create: `src/r1_emulator/console.py`
- Test: `tests/console_test.py`

**Interfaces:**
- Consumes: `Machine`, `Switch`, `Field`.
- Produces:
  - `REGISTERS: dict[str, tuple[str, int]]` mnemonic → (kind, index) for U R S T4 T5 T6 T7 CC B1-B6 PF SL IL ML TL P2 X TT FT I (all 1-2 letters, as BMO XII-2 types them).
  - `@dataclass class Line: text: str; red: bool` and `class Typewriter` holding `paper: list[Line]`, `read_in: bool` (the red light), `selected: str | None`, `carriage: int` (0-18, or -1 when not over a register; drives the 19 lights). Methods: `press_read_in()`, `press_read_out()`, `select(machine, mnemonic)`, `key(machine, digit: int)`, `program_output(text: str)` (black lines from `Machine.typewriter`).
  - Read-in (BMO XII-1/2): `select` returns the carriage, types the mnemonic (red), clears the register, tabs 13 for a short register; each `key` shifts the octal digit into the register so the lamps fill as typed; after 5 (short) or 18 (long) digits the carriage tabs 5 and further keys only type (notes). Read-out: `select` types mnemonic and value in black.
  - Portable keyboard: `Typewriter.keyboard(machine, mnemonic)` for U, I, CC = read-in plus select.
  - `clear(machine, group: str)` for `"URS"`, `"T"`, `"B"`, `"SPECIAL"` (special registers, I, ATR, CTR) and `"MEMORY"` (with tags) per BMO XII-4. Forced toggles still apply after a clear.
  - `power_on(machine)`: registers, I, ATR, CTR cleared, memory kept, halted with FETCH primed (plan's call: the spec leaves the power-up sequence to the builder).
- [ ] **Step 1: Write the failing tests:** `test_read_in_short_register`, `test_read_in_long_register_fills_as_typed`, `test_read_in_then_notes_do_not_change_register`, `test_read_out_types_value_black`, `test_keyboard_selects_u`, `test_clear_groups` (one assertion block per group), `test_clear_respects_forced_toggle`, `test_power_on_keeps_memory`.
- [ ] **Step 2: Run** them. Expected: FAIL.
- [ ] **Step 3: Implement** in `console.py`.
- [ ] **Step 4: Run** the full suite. Expected: pass.
- [ ] **Step 5: Commit** `Add console typewriter, keyboard and clear switches`.

### Task 6: Timing model

**Files:**
- Create: `src/r1_emulator/timing.py`
- Test: `tests/timing_test.py`

**Interfaces:**
- Produces: `@dataclass(frozen=True) class Timing` with `order_seconds: float`, `printer_line_seconds: float`, `typewriter_char_seconds: float`, `reader_frame_seconds: float`, `punch_frame_seconds: float`; `timing_for(era: Era | None) -> Timing`.
- Values: an order costs 2 memory reads + 5 register accesses (1 us each, Thornton). Memory read: electrostatic 10 us (eras before 1966), RCA core 2 us (1966), Ampex 1 us (1968 and the superset). Printer 0.2 s a line (300 lines a minute, Thornton). ESTIMATE, marked in code: typewriter 0.1 s a character, reader 1/200 s a frame, punch 1/60 s a frame. The model is deliberately coarse; the docstring says it is the first, replaceable model (spec).
- [ ] **Step 1: Write the failing tests:** `test_electrostatic_order_is_25_us` (`timing_for(Era.Y1962).order_seconds == pytest.approx(25e-6)`), `test_superset_uses_ampex` (7 us), `test_printer_is_300_lines_a_minute`.
- [ ] **Step 2-4:** run (FAIL), implement, run (PASS).
- [ ] **Step 5: Commit** `Add a timing model for real-speed running`.

### Task 7: Panel state and runner

**Files:**
- Create: `src/r1_emulator/panel/__init__.py`, `src/r1_emulator/panel/state.py`, `src/r1_emulator/panel/runner.py`
- Test: `tests/panel_runner_test.py`

**Interfaces:**
- Consumes: Tasks 1-6.
- Produces:
  - `state.py`: `parse_action(data: dict) -> Action` raising `ValueError` with a message for anything malformed. `Action` is a small frozen dataclass per type. The action vocabulary (JSON objects, `"type"` plus fields), shared by runner, server and page:
    `power` · `toggle {reg: SL|IL|ML|TL, light: 1-15, pos: up|neutral|down}` · `field_switch {field: FETCH|SETU|SETS|OPN|AUX, pos}` · `field_button {field}` · `continue_switch {pos}` · `continue_button` · `trap_switch {pos}` · `trap_button` · `clear {group: URS|T|B|SPECIAL|MEMORY, held_ms: int}` (MEMORY needs `held_ms >= 1000`, BMO XII-4) · `reset` · `load` · `feed_tape {held_ms}` · `advance_printer` · `many_one {pos}` (drawn, no effect) · `read_in` · `read_out` · `select {reg}` · `keyboard {reg: U|I|CC}` · `key {digit: 0-7}` · `tear_punch {to: reader|discard}` · `throttle {real: bool}`.
  - `Snapshot` (JSON-serialisable dict built by `PanelState.snapshot()`): `lamps` mapping name → list of brightness floats 0-1, names `U`(54) `I`(54) `CTR`(2) `CC`(15) `SL` `IL` `ML` `TL`(15 each) `primed`(5) `executing`(5) `continue`(1) `trapping`(1) `trap_points`(4) `on`(1) `off`(1) `memory_error`(1, always 0) `low_paper_tape`(1) `read_in`(1) `carriage`(19); `switches` (every switch position); `power`; `real_speed`; `typewriter` (last 200 `Line`s); `printer` (last 200 lines); `reader_frames_left`; `punch_frames`; `mag_tapes` (unit → item count, position); `note` (emulator-only stop text or `""`); `bell` (count).
  - `runner.py`: `class Runner(threading.Thread)` with `Runner(machine: Machine, state: PanelState)`, `submit(action: Action) -> None` (thread-safe queue), `place_tape(frames: list[int]) -> None`, `punched() -> bytes` (raw frames for download), `stop() -> None`. Between batches of `SAMPLE_EVERY = 64` orders (or after each field when field stepping, or every frame when halted) it applies queued actions, samples every lamp register into on-counts, and every 1/30 s publishes a snapshot (brightness = on-count / samples in the frame; while running at full speed each field's executing lamp is lit 1/5 of the time). Sets `machine.reader_waits = True`. Throttle: when `real_speed`, add `order_seconds` per order plus device costs (from growth of printer lines, typewriter output, reader position and punch frames since the last batch) to a clock and sleep to keep pace. Emulator-only stops (`HANG`, `INDIRECT_LOOP`, `UNIMPLEMENTED`) set `note` to `halt.value` and `halt_detail`; RESET or a clear clears it.
  - `feed_tape` punches `FLEX_FEED` frames for as long as it was held (`held_ms / 1000 / punch_frame_seconds` frames, at least 1). `advance_printer` emits the current line, if any, and marks a page break (the page draws a perforation).
  - Power off: inputs other than `power` are ignored, lamps dark except `off`; power on lights lamps in a short (2 s) sequence, then `console.power_on`.
- [ ] **Step 1: Write the failing tests** (drive the runner synchronously through a `run_for(seconds)` / `pump()` test hook rather than sleeping): `test_power_on_then_load_runs_tree` (place tree tape, `power`, `load`, pump until halted, printer lines match `boot("tree")`), `test_toggle_action_forces_light`, `test_brightness_is_fraction_lit` (a program alternating a light every order gives about 0.5), `test_actions_ignored_when_off`, `test_tear_punch_to_reader`, `test_note_for_unimplemented_order`, `test_real_speed_paces_orders` (inject a fake clock; 1,000 orders at Y1962 take 25 ms of fake time), `test_parse_action_rejects` (parametrised: unknown type, light 16, bad pos, MEMORY clear with `held_ms` 10).
- [ ] **Step 2-4:** run (FAIL), implement, run the full suite (PASS).
- [ ] **Step 5: Commit** `Add the panel state and the runner thread`.

### Task 8: HTTP server

**Files:**
- Create: `src/r1_emulator/panel/server.py`
- Test: `tests/panel_server_test.py`

**Interfaces:**
- Consumes: `Runner`, `PanelState`, `parse_action`, `octfile.parse(text)` and `octfile.contiguous` + `self_loading_tape` exactly as `cli.run` builds a tape.
- Produces: `serve(runner: Runner, host: str, port: int, *, certfile: str | None, keyfile: str | None, access_key: str | None) -> PanelServer` (a `ThreadingHTTPServer` subclass; `.url` gives the URL to print, with `?key=` when `access_key`). Routes:
  - `GET /` → `index.html`; `GET /static/<name>` from `importlib.resources.files("r1_emulator.panel") / "static"` (no path traversal: names only from that directory listing).
  - `GET /events` → `text/event-stream`, one `state` event per published snapshot, with `"you": "operator" | "watcher"` and `"control_free": bool` added per client. Each stream gets a client id cookie.
  - `POST /action` (JSON) → 204; 400 with a text message on `ValueError`; 403 from a watcher.
  - `POST /take-control` → 204 if control is free, else 409.
  - `POST /reader` (body: `.oct` text, max 4 MiB) → 204 and tape placed behind; 400 on a bad listing; 413 if too big; 403 from a watcher.
  - `GET /punch` → `application/octet-stream` download of punched frames.
  - Access key: when set, every request needs `?key=` or the `r1key` cookie (set on first good request); else 403.
  - Operator: `class Control` tracks the operator's client id and last action time; free when the operator's stream has closed or idle ≥ 600 s. First client to connect when free becomes operator.
  - More than 32 open event streams → 503.
  - TLS: wrap the socket with `ssl.SSLContext(PROTOCOL_TLS_SERVER)` loading the given cert/key.
- [ ] **Step 1: Write the failing tests** (start on port 0 in a thread, `urllib.request`/`http.client`): `test_index_and_static_served`, `test_static_traversal_refused`, `test_events_stream_snapshot`, `test_first_client_operates_second_watches`, `test_watcher_action_refused`, `test_take_control_after_operator_leaves`, `test_idle_operator_loses_control` (inject clock), `test_bad_action_rejected`, `test_bad_upload_rejected` (bad listing → 400; 5 MiB → 413), `test_access_key_required`, `test_tls_serves_https` (generate a throwaway self-signed cert in the test with the `openssl` CLI if present, else skip), `test_too_many_streams_503`.
- [ ] **Step 2-4:** run (FAIL), implement, run the full suite (PASS).
- [ ] **Step 5: Commit** `Serve the panel over HTTP with Server-Sent Events`.

### Task 9: The page

**Files:**
- Create: `src/r1_emulator/panel/static/index.html`, `panel.css`, `panel.js`
- Modify: `pyproject.toml` only if the wheel misses the static files (setuptools-scm includes tracked files; verify)
- Test: `tests/panel_page_test.py`

**Interfaces:**
- Consumes: the routes, action vocabulary and snapshot of Tasks 7-8.
- Produces: the station as decided in the spec (Look and layout): period console style (mockup `.superpowers/brainstorm/*/content/panel-style-v2.html`, option A) and the desk layout (`station-layout.html`, option A) with the tabbed-drawer fallback below 1100 px wide. Lamp brightness drawn as opacity/glow from the snapshot floats. Toggles: click top half → up, middle → neutral, bottom → down. Push buttons send on press; clear and feed send `held_ms` on release. Typewriter paper in a typewriter font, red input, black output; keys 0-7 type when read-in is selected. Reader: a file picker that POSTs the `.oct`. Punch: "tear off" (to reader / download via `GET /punch`). Printer on green-bar paper. Throttle switch on the desk labelled "real speed". A rising `bell` plays a short bell (Web Audio, no asset). Emulator `note` shown as a small card on the desk.
- Watcher: every control disabled (`pointer-events: none`, keyboard handler off) and a banner: "Someone else is operating this R1, so you can watch but not give it any input." plus a "Take control" button shown when `control_free`.
- [ ] **Step 1: Write the failing tests** (no browser automation; this is a smoke test): `test_page_has_every_lamp_group` (each snapshot lamp name appears as a `data-lamps` attribute in `index.html`), `test_page_uses_only_known_actions` (every `type:` string in `panel.js` is in the action vocabulary), `test_static_files_in_package` (`importlib.resources` finds all three).
- [ ] **Step 2-4:** run (FAIL), implement, run (PASS). Then check it by eye: `uv run r1 panel programs/tree.oct`, power on, CLEAR, LOAD, watch it print; open a second browser and confirm the watcher banner and inert controls; flip an ML toggle while it runs.
- [ ] **Step 5: Commit** `Draw the operator's station in the browser`.

### Task 10: `r1 panel`, docs and changelog

**Files:**
- Modify: `src/r1_emulator/cli.py`, `README.md`, `docs/user-guide/index.rst`, `docs/isa.md` (INFERRED list: reader wait, trap switch up, priming mid-cycle, power-on), `.gitignore` (add `.superpowers/`)
- Create: `changelog.d/20261208_120000_front_panel.md`
- Test: `tests/cli_test.py`

**Interfaces:**
- Consumes: `serve`, `Runner`, `parse_mag_tape`, `TapeMount`.
- Produces: `r1 panel [FILE] [--era YEAR] [--mag-tape UNIT=PATH[:ro]]... [--listen HOST:PORT] [--tls-cert PEM --tls-key PEM] [--access-key] [--no-browser]`. FILE is placed in the reader (not loaded). Prints the URL; opens it with `webbrowser` unless `--no-browser`; Ctrl-C stops the runner, saves writable mag tapes (as `r1 run` does) and exits 0.
- [ ] **Step 1: Write the failing tests:** `test_panel_parses_listen` (`HOST:PORT`, `:PORT`, bad → usage error), `test_panel_tls_needs_both`, `test_panel_saves_mag_tape_on_exit` (call the panel entry point with a stop event set after start; tape file written), `test_panel_file_placed_not_loaded` (reader holds the tape, machine not running).
- [ ] **Step 2-4:** run (FAIL), implement, run the full suite (PASS); `nox -s docs` builds.
- [ ] **Step 5: Commit** `Add r1 panel`.

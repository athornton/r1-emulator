# The two display scopes: plan

Spec: `docs/superpowers/specs/2026-12-27-scope-tubes-design.md`.
Branch `tickets/scope-tubes`, from main.

## Global constraints

- The film's pictures and every program's output are unchanged: output
  check against the baseline after each task.
- Gate (`uvx --with nox-uv nox`) before each commit; commits signed; no
  push or PR unless asked.

## Planner's calls

146-148 are the user's decisions in the spec (the 611 from 1968, square
in its height; the round P11 scope in 1963 and 1966; the faint graticule).

149. **The fade clock.** The runner stamps each dot with the machine time
     at which it was plotted (its step × the era's order time) plus the
     wall time the machine has spent stopped so far; "now" is the same
     sum for the current step. So the glow fades in machine time while
     the machine runs, at any speed, and in wall time while it is
     stopped.
150. **The lab scope's feed.** The runner keeps only the dots younger
     than five time constants (110 ms on the fade clock) and sends them
     whole, with their stamps and "now"; the page redraws the face on
     each snapshot. The 611 keeps the incremental feed it has now.
151. **The 611's erase flash** is the page's: when the snapshot's erase
     count goes up, the face flashes and clears over 0.5 s.

## Tasks

### Task 1: era and stamps

- [ ] `era.py`: `STORAGE_SCOPE_YEAR = Era.Y1968` with its source, and
      `EraRules.storage_scope`.
- [ ] `Scope.plot` takes the step; `Scope.steps` parallels `screen`;
      `cpu.py` passes `self.steps`.
- [ ] Tests in `tests/era_test.py` and `tests/scope_test.py`.

### Task 2: the runner and server

- [ ] The fade clock (call 149) and the lab feed (call 150); the
      snapshot's `scope` gains `tube` ("611" or "lab"), `erasures` and,
      for the lab scope, `now`.
- [ ] `/scope` returns stamps for the lab scope.
- [ ] Tests in `tests/panel_console_devices_test.py`.

### Task 3: the page

- [ ] The 611 face: shape, glow, dot size, erase flash.
- [ ] The lab face: round, graticule, P11 fading, no ERASE.
- [ ] Look at both in a browser.

### Task 4: docs and record

- [ ] Reconstructions `scope-face`, `scope-frames`, new `scope-phosphor`;
      `docs/isa.md` questions 23-24, the era table and the sources; the
      README if it describes the scope; a changelog fragment.
- [ ] Output check, gate, commit "Draw the two display scopes"; memory.

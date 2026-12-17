# Task 7 report: scalar runtime stand-ins, scalar I/O, run tape

Status: DONE_WITH_CONCERNS. All work is staged on `tickets/genie`, but
**I could not create the commit**. `git commit` fails three times with
`error: 1Password: failed to fill whole buffer / fatal: failed to write
commit object`. Commit signing through 1Password isn't available to me,
and I did not turn signing off. The user needs to unlock 1Password and run:

    git commit -m "Run 1964 GENIE programs with scalar runtime stand-ins" \
      -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"

The pre-commit hooks (ruff check, ruff format and the rest) pass on the
staged tree.

## What was implemented

- **`devices.py`**
  - `FLEX_LOWER` and `FLEX_UPPER`, with the brief's codes.
  - The case-free constants `FLEX_BACKSPACE` (026), `FLEX_UPPER_CASE`
    (074) and `FLEX_LOWER_CASE` (076), alongside the existing
    `FLEX_SPACE`, `FLEX_CR` and `FLEX_TAB`.
  - `flex_frames(text)`. It starts with a lower-case shift, shifts case
    only when needed, and turns a newline into CR. A character with no
    code raises `ValueError("no Flexowriter code for ...")`.
- **`asm.py`:** docstring only. It now says the FLX table survives as
  BMO Table 1.
- **`spirel.py` (the Task 2 deferred finding)**
  - The private `_FLEX_*_CASE` copies are gone. It uses
    `devices.FLEX_LOWER_CASE` and `FLEX_UPPER_CASE`.
  - The run-tape reader reads the 5 name hexads raw, skipping only feeds,
    so printer codes 74 and 76 in a name are no longer dropped as case
    shifts.
  - Only `GenieSpirel1964` changed. `Spirel()` is untouched, and
    `library_test.py` passes unedited.
- **`genie/runtime64.py`**
  - The registry: `StandIn`, `STAND_INS` (the 16 numbers the brief
    lists), `install`, which registers each as a native and adds
    `"*nnn"` entries to `stand_ins_named`, and `fail`.
  - Output and parameter words: `format_number`, `format_lines` (pure:
    scalar, vector, matrix, and null), `print_lines`, `Operand` and
    `decode_parameter` (planner's call 8).
  - The routines:
    - SIN to COT (*200-*207), *215, *216, FIX, EVEN, and CONTROL (4010
      print form only).
    - SMBLZ and CNTXT, which halt with "GENIE: SMBLZ not implemented"
      (resp. CNTXT).
    - The I/O program *212: DATA, PRINT, and PUNCH/READ in SPIREL's
      tagged-hexad form with checksum (planner's call 14, SP64 p.31-32).
      It handles scalars only, and DATA prints `DATA NAME` with SL14
      off.
- **`genie/run.py`:** `RunResult` and `run_1964`, as the brief gives
  them. `flex_frames(data)` runs before the machine is built, so a bad
  character raises `ValueError` before the run starts.
- **`codegen64.py`**
  - An `Io` statement becomes `SB1 @op`, `TRA @*212`, one parameter word
    per name, then `OCT 0`.
  - Each parameter word is an AP1 order line, built from
    `name_order_fields`: octal SETU, OPN and AUX, with `@`, `-` and
    `|..|` inflections for the IM bits.
  - Its address is `*PF+d(k-1)` for a scalar parameter, `←T7ST` for a
    single scalar parameter, the label of an internal or LET constant,
    or the reference word of an external.
  - Vectors and matrices, fast parameters, registers and fixed externals
    raise "not implemented yet".
  - I removed `_NOT_YET`, which was left empty. Unlisted statements still
    fail naming their type.
  - `statement()` has a line-level `noqa: C901`, since it now has one
    case per command (parser.py already ignores C901 for the whole
    file).
- **`analyse.py`:** CONTROL's 4th argument may be a label (new
  `control_f`). Without this, the brief's p.36 example
  `CONTROL(2,+4010,0,MESS1)` was refused with "MESS1 is a label".
- **Programs**
  - `1964-poly-driver.genie` and `1964-poly.data`, verbatim from the
    brief.
  - `1964-remnd-driver.genie`, with INT and RUNRE as the brief gives
    them.
  - `1964-drivers.md`.

## Tests

- `uvx --with nox-uv nox -s lint typing test`: lint and typing clean;
  **1211 passed, 2 xfailed** (the 2 xfails were already there).
- `tests/genie_runtime_test.py` has 19 tests:
  - every test the brief names;
  - `test_format_lines`, `test_read_refuses_a_bad_checksum`,
    `test_io_reaches_parameters_and_constants` (PF parameters, ←T7ST
    and a LET constant), and `test_parameter_words_carry_every_inflection`
    (IM = 2, 6 and 5);
  - `test_run_tape_name_hexads_may_be_case_codes` (the spirel fix) and
    `test_overflows_stop_the_run` (EXP overflow and 2^60).
- `tests/genie_programs_test.py`: `test_poly_driver` gives the brief's
  printout exactly and leaves SL at 0. `test_remnd_driver` prints RX and
  RY as 0.5, using an inline REMND copy marked as a copy.
- `tests/genie_codegen_test.py::test_not_implemented_yet_is_reported`
  now uses `PRINT V` of a vector, because scalar PRINT is implemented.

## TDD evidence

- **RED:** `uv run pytest tests/genie_runtime_test.py
  tests/genie_programs_test.py` gave 2 collection errors,
  `ModuleNotFoundError: No module named 'r1_emulator.genie.run'`.
- **First GREEN run:** 15 passed and 2 failed.
  - `test_control_prints_bcd` failed with "MESS1 is a label", which led
    to the analyser change above.
  - `test_powers` failed because √2 matched only to about 1.1e-12. Near
    1.4 a base-256 mantissa keeps about 40 bits, so I set the tolerance
    to 1e-11; the brief gives no number here.
- **Then:** 17/17 passed.
- **Spirel hexad fix:** I wrote the test after the fix, then reverted
  spirel.py to check it. The test fails on the old code (RED) and passes
  on the new (GREEN).

## Flexowriter Table 1 check

I rendered BMO PDF p.48-49 (VII-22/23) with
`scripts/render_pdf_pages.swift` and read the codes from the image.

- Every code in the brief agrees: a-z and A-Z 040-071, 0-9 000-011, `+`
  020, `-` 021, `<` 072, `.` 037, `=` 036, `×` 035; upper case `(` 000,
  `)` 001, `*` 002, `#` 003, `/` 020, `→` 021, `≤` 072, `,` 037, `|`
  036.
- The case-free codes agree too: CR 024, upper case 074, lower case 076,
  tab 025, feed 130, backspace 026, space 014, stop 127, delete 177.
- There are no disagreements.
- The table also has π (012), Σ (035, upper case), Π (012, upper case),
  and Greek letters on upper-case 4-9. I left them out, as the brief's
  lists do, and say so in a comment.

## Choices marked as ours in the code

- Domain-error messages other than SQR's: "LOG of a number not
  positive", "COT of a multiple of pi", and the overflow messages.
  1964 p.14 isn't on this machine.
- *216 gives 0 for a zero base with a positive power, and fails for a
  negative base or for 0 to a power ≤ 0.
- FIX rounds halves away from zero, as the brief says. EVEN fails if its
  argument is not an integer word.
- DATA reading:
  - Each item starts in lower case: SP64 p.32 says decimal tapes begin
    with a lower-case punch, and `flex_frames` always shifts back to
    lower case before a digit.
  - Ends (CR, tab, comma) before the first character are skipped.
  - `e` or `*` marks an exponent (SP64 p.32 says the two are
    interchangeable). A `.` or an exponent makes the number floating.
- READ checks the control word, the name and the checksum. It accepts
  only the no-tag triad 4.
- The checksum is the ones'-complement sum of the 27-bit left half, the
  27-bit right half and the tag triad. This follows SP64 p.32's "fixed
  point sum of right half-word plus left half-word plus tag
  representation".
- `decode_parameter` tells a reference word from an internal scalar by
  its name bits (call 8). An internal value whose bits 1-30 happen to
  equal its own name in hexads would be misread; the docstring says so.

## Files changed

- Created:
  - `src/r1_emulator/genie/runtime64.py`
  - `src/r1_emulator/genie/run.py`
  - `tests/genie_runtime_test.py`
  - `tests/genie_programs_test.py`
  - `programs/genie/1964-poly-driver.genie`, `1964-poly.data`,
    `1964-remnd-driver.genie`, `1964-drivers.md`
- Modified:
  - `src/r1_emulator/devices.py`
  - `src/r1_emulator/asm.py` (docstring only)
  - `src/r1_emulator/spirel.py`
  - `src/r1_emulator/genie/codegen64.py`
  - `src/r1_emulator/genie/analyse.py`
  - `tests/genie_codegen_test.py`

## Self-review

- **Completeness:** everything in the brief is in, and the tests run
  real compiled code on the emulator through `run_1964`. Every stand-in
  is in `STAND_INS` and is named in `stand_in_names()` after `install`.
- **`print_lines`:** it raises `NotImplementedError` for a non-null
  vector or matrix. That case can't arise at run time, because codegen
  refuses non-scalar I/O and *212 fails cleanly on an array operand.
  Task 8 replaces it.
- **`_Tape`:** a small reader wrapper of the I/O program's own. Its
  feed and case skipping repeats spirel's `_next_frame`, which is
  private to `GenieSpirel1964`.

## Concerns

1. **No commit was made**, because 1Password commit signing failed (see
   the top). All work is staged.
2. **`analyse.py` changed.** The brief doesn't list it, but its own p.36
   example needs a label accepted as CONTROL's f.
3. **`docs/genie.md` doesn't exist yet** (Task 10), so the choices above
   are recorded only in the code.
4. **The *216 zero-base rule, FIX/EVEN edge cases and the DATA details
   are our choices,** and can't be checked against the 1964 notes
   (102726212), which aren't on this machine.

## Fix round 1

Finding 1 (IMPORTANT): a DATA number beyond a Python float, such as
`1e400`, became `inf`, and `float_word(inf)` looped for ever.

- **Change.** In `runtime64._decimal_word`, a number that `float()`
  reads as infinite now raises `OverflowError` before `float_word` is
  called. That goes to the existing handler, which stops the run with
  `GENIE: DATA: 1e400 is too large`.
- **Covering test.** `tests/genie_runtime_test.py::test_data_tape_errors_stop_the_run`
  has a new case: `DATA A` with data `"1e400\n"` must end with
  `Halt.HANG` and the detail `"GENIE: DATA: 1e400 is too large"`.
- **RED.** `timeout 30 uv run pytest tests/genie_runtime_test.py -q -k
  data_tape_errors` hung, and the guard killed it with exit 124.
- **GREEN.** `timeout 30 uv run pytest tests/genie_runtime_test.py -q`
  gave 19 passed in 0.16s.
- **Full check.** `uvx --with nox-uv nox -s lint typing test` gave lint
  successful, typing successful, and `1211 passed, 2 xfailed in 38.62s`.
- **State.** The change is staged on top of the Task 7 work. Nothing is
  committed, because commit signing still fails. The reviewer's Minor
  findings are untouched (deferred).

# Task 2 report: the 1964 Genie SPIREL layout

Commit: see `git log` on tickets/genie ("Add the 1964 Genie SPIREL layout" subject begins "Add the 1964 Genie SPIREL layout").

## Implemented
- spirel.py: constants (with pages), `name_word` re-export, `run_tape`, `GenieSpirel1964`
  (ST/VT, `define`, `lookup`, `load_program`, `link`, `activate_stex`, `execute`,
  `stand_in_names`, native reader at 20, HTR @20 at 21), `Spirel.print_hexads`,
  `_xcwd` 4010 form.
- asm.py: public `printer_char(code)` (blank 25 -> space), the one shared helper.
- Small hook in `Spirel`: `call` gets its two words from `_call_stub()` (default `take(2)`,
  unchanged behaviour); `GenieSpirel1964` overrides it to reuse a stub allocated at init,
  so `call`/`execute` work after STEX activation. `take` is overridden to raise RuntimeError after activation.
- Choices: `link(first, count)` takes absolute addresses (`load_program` converts its 1-based refs);
  a second `activate_stex` is a no-op; `execute` of an unknown name raises KeyError; ST overflow (>64) raises MemoryError;
  run-tape errors set HANG with "GENIE: ..." (bad/unknown control word, name not loaded, truncated name).
  `_PROGRAMS` is found relative to the source tree (`parents[2]/programs`), as the package is not installed with programs.

## TDD
RED: `uv run pytest tests/genie_spirel_test.py -q` -> ImportError: cannot import name 'ACTIVATE_STEX' from 'r1_emulator.spirel'.
GREEN: after implementing, 13 tests in tests/genie_spirel_test.py pass (one test of mine had a wrong `@` in its own assembly; fixed).
Extra tests beyond the brief: run_tape frames, ST overflow, other XCWD control words still raise.

## Verification
`uvx --with nox-uv nox -s lint typing test`: lint pass, mypy no issues, 1070 passed, 2 xfailed.
tests/library_test.py untouched and passing.

## Concerns
None blocking. Frames in a control word other than digits 0-7 fail rather than being skipped (feed and case shifts 074/076 are skipped only between control words and before name frames).

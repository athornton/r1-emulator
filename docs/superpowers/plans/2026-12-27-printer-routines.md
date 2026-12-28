# The SPIREL library's printer routines

> **For agentic workers:** execute task by task; steps use checkbox
> (`- [ ]`) syntax for tracking.

**Goal:** *231 EXACT INTEGER PRINT, *211 DEC PRINT and *252 PRINTER
GENERAL PLOT run as transcribed R1 code under the `Spirel` harness and
print what their write-ups say. *230 FX PRINT and *216 PRINTER BAR GRAPH
are recorded as lost.

**Spec:** `docs/superpowers/specs/2026-12-27-printer-routines-design.md`
(questions answered by the user, 2026-12-27; binding). This plan's calls
start at 142. Page references are PDF pages of 102726235 unless another
source is named.

## Global Constraints

- **No change to the routines' code.** If a routine does not run as
  written under the harness, the harness is what changes, and only as
  far as SPIREL's documents allow.
- **No change to existing output.**
  - Baseline: `S=/private/tmp/claude-501/s/463383602812/scratchpad; uv
    run python $S/baseline.py $S/base`, built from `main` (4a10f27).
  - Each task ends with `rm -rf $S/X && uv run python $S/baseline.py $S/X
    && diff -r $S/base $S/X`, which must show no difference.
- **Transcriptions** are read from renders of the page images
  (`pdftoppm -r 200 -png -f N -l N sources/102726235.pdf
  sources/pages/p`, as `docs/transcribing.md` describes), not from the
  OCR. Every word's fields are checked against the assembly listing with
  `r1 disasm`, and every uncertain digit is noted in the `.md`.
- **Reconstructions** are marked as in the earlier projects: a
  `RECONSTRUCTION <id>:` marker at the code, page cites, and a row in
  the routine's `.md`. None is expected; a need for one is put to the
  user first.
- Do not edit `tests/library_test.py`. The new tests go in
  `tests/printer_library_test.py`.
- **Gate** after every task: `uvx --with nox-uv nox`.
- **Commits:**
  - on `tickets/printer-routines` only, signed. If signing fails, leave
    the work staged and ask the user to unlock 1Password; never disable
    signing. Check with `git cat-file -p HEAD | grep -c "BEGIN SSH
    SIGNATURE"`.
  - Each message ends with a blank line and `Co-Authored-By: Claude Opus
    5.5 <noreply@anthropic.com>`.
  - No push and no PR unless the user asks.

## Planner's calls

142. **Where the files go.** The routines are loaded only by the tests,
     so they sit with the other library programs:
     `programs/spirel-231-exint.oct`, `programs/spirel-211-decprn.oct` and
     `programs/spirel-252-plotter.oct`, each with its `.md`.
143. **The print matrix is memory.** `Spirel` gains `print_matrix()`. It
     takes a cleared block of 200 (octal) words and puts its codeword at
     116, as SP68 p.80 and SP64 p.44 describe. It is called by the tests
     that need it, not by `Spirel()`, so the existing library tests see
     the same memory as before.
144. **What the tests check.** Each routine is checked against its
     write-up, with a Python model of the write-up for the decimal
     conversions:
     - *231 against the exponent table on p.143;
     - *211 against p.133-134's formats and the worked calling
       sequences;
     - *252 against p.94's options.
     Where the code and the write-up differ, the code is kept and the
     difference is recorded in the routine's `.md`, as SCOPE's were.
145. **\*252's SPIREL routines** (user's answers, 2026-12-27). *252 calls
     *127 SETPM, *152 PWRTN, *155 BINDC and XCWD's matrix form. The
     1965 assembler linked its names (SAVE 136, XCWD 126, UNSAVE 137) to
     absolute numbers, so nothing is linked at load time.
     - SETPM and PWRTN get Python stand-ins in `Spirel`, from SP68
       p.84-87 and p.93. SETPM does only the modes *252 uses, B1 = 1
       (hexads at position B3) and B1 = 2 (print and clear); any other
       mode raises.
     - BINDC is the GENIE stand-in (`genie.bindc`), installed in the
       harness for *252. Its output form is reconstruction `bindc-form`,
       and *252's `.md` says so. The tests check the scale factors'
       values, not their text.
     - XCWD's stand-in gains `nnnnn 04yz rrrr fffff` with y = 2: a
       zero-filled standard matrix of N rows and R columns, primary
       codeword at F (SP68 p.21). Other y still raise.

## Tasks

### Task 1: *231 EXACT INTEGER PRINT

- [x] Render p.143-146 and transcribe the octal (p.145-146) into
      `programs/spirel-231-exint.oct`, checked against the listing
      (p.144).
- [x] `Spirel.print_matrix()` (call 143), with a test.
- [x] `tests/printer_library_test.py`: integers and fractions in each
      exponent band, both signs, positions 1-6 and 94-108 untouched, zero,
      and the Class 5 hang on a negative exponent.
- [x] `programs/spirel-231-exint.md`: sources, calling, how it works,
      transcription notes, a sample printout.
- [x] Output check, gate, commit "Transcribe *231 EXACT INTEGER PRINT".

### Task 2: *211 DEC PRINT

- [x] Render p.133-139 and transcribe the octal into
      `programs/spirel-211-decprn.oct`, checked against the listing
      (p.135-136).
- [x] Tests:
      - the two calling sequences on p.134;
      - spacing and decimal places from 0 to 7, with rounding;
      - floats against integers;
      - SL13 (no point on a float with no places), SL14 (set up one line,
        no print) and SL15 (page restored);
      - a vector given as a count and an address.
- [x] `programs/spirel-211-decprn.md`, with a sample printout.
- [x] Output check, gate, commit "Transcribe *211 DEC PRINT".

### Task 3: *252 PRINTER GENERAL PLOT

- [x] Render p.94-107 and transcribe the octal into
      `programs/spirel-252-plotter.oct`, checked against the listing
      (p.95-100).
- [x] Settle how `*SAVE` and `*XCWD` are linked, from the octal. If the
      harness has to link them, or XCWD's stand-in needs another control
      word, put it to the user before going on.
- [x] Tests:
      - a vector against its index;
      - a two-row matrix;
      - each option, SL1-SL7;
      - the 100 × 100 field, and the scale lines and factors.
- [x] `programs/spirel-252-plotter.md`, with a sample plot.
- [x] Output check, gate, commit "Transcribe *252 PRINTER GENERAL PLOT".

### Task 4: Docs and record

- [x] Record *230 and *216 as lost: say what survives (p.108, p.140-141)
      in a `programs/` note that the README links to.
- [x] README: the library list and the programs paragraph.
      `docs/isa.md`: the library paragraph. A changelog fragment.
- [x] Output check, gate, commit "Record the printer routines".
- [x] Update memory.

# GENIE's SCOPE: the oscilloscope plotter

> **For agentic workers:** execute task by task; steps use checkbox
> (`- [ ]`) syntax for tracking.

**Goal:** GENIE programs call `EXECUTE SCOPE(...)` and get *123 GRAPH's
plot on the display scope. Both SCOPE and *120 FIGDSP run as transcribed
R1 code, BINDC (*155) runs as a stand-in, and both are loaded
automatically.

**Spec:** `docs/superpowers/specs/2026-12-26-genie-scope-design.md`
(questions answered by the user, 2026-12-26; binding). The calls of the
earlier plans still hold. This plan's calls start at 135. Page references
are PDF pages, keyed as in the spec: SP64, SP68, 1964 and 1967 (the GENIE
manuals), LIB67, and 102726235 (the scope library listings).

## Global Constraints

- **No extensions** to the language, no blending of dialects, and no
  change to SCOPE's or *120's code beyond *120's handwritten corrections
  (spec, decision 1). If a program does not run as written under a
  SPIREL, it is not offered there (decision 3).
- **No change to existing output.** A program that does not call SCOPE
  gives byte-identical stdout, stderr, `.ap1` and `.oct`.
  - Before Task 1, rebuild the baseline into `rul3`:
    `S=/private/tmp/claude-501/s/384690249324/scratchpad; uv run python
    $S/baseline.py $S/rul3`. The branch differs from `main` (dea363d)
    only in the spec and this plan, so it gives `main`'s output. The old
    `rul2` predates the console devices.
  - Each task ends with the output check: `rm -rf $S/X && uv run python
    $S/baseline.py $S/X && diff -r $S/rul3 $S/X`, which must show no
    difference until a task adds a demo. The demo's job is then the only
    difference.
- **The reconstruction convention** (call 113): a `RECONSTRUCTION <id>:`
  marker at the code, a row in `docs/genie/reconstructions.md`, and the
  note after `r1 genie --run` where the behaviour runs. This plan's ids
  are `scope-load` (call 138) and `bindc-form` (call 137).
- **Stand-ins** are named, with their source pages, in
  `stand_in_names()`, and listed in `docs/genie/stand-ins.md`.
- **Transcriptions** are read from renders of the page images
  (`pdftoppm -r 200 -png -f N -l N sources/102726235.pdf
  sources/pages/scope`, as `docs/transcribing.md` describes), not from
  the OCR. Every word's fields are checked against the assembly
  listing, and every uncertain digit is noted in the `.md`.
- Do not edit `tests/library_test.py`. Milestone-1 tests may only gain the
  trailing reconstruction-note line.
- **Gate** after every task: `uvx --with nox-uv nox` (lint, typing, test,
  coverage-report, docs, docs-linkcheck).
- **Commits:**
  - on `tickets/genie-scope` only, signed. If signing fails, leave the
    work staged and ask the user to unlock 1Password; never disable
    signing. Check with `git cat-file -p HEAD | grep -c "BEGIN SSH
    SIGNATURE"`.
  - Each message ends with a blank line and `Co-Authored-By: Claude Opus
    5.5 <noreply@anthropic.com>`.
  - No push and no PR unless the user asks.

## Planner's calls

135. **The transcriptions ship with the package.** They are loaded at run
     time, so the `.oct` files live in `src/r1_emulator/data/`, as
     `scope-font-120.txt` does: `genie-scope.oct` and
     `spirel-120-figdsp.oct`. Their notes are in `programs/genie/scope.md`
     and `programs/spirel-120-figdsp.md`, with the other transcriptions.
     (Departs from the spec's `programs/genie/scope.oct`: a file outside
     the package would not be found in an installed `r1`.)
136. **What a word of the listing is.** The octal pages give each word
     as 17 octal digits plus a one-digit column (0-3) at the right, as
     *225's do. The `.oct` keeps the 17 digits, and the column's meaning
     is settled as it was for *225 (`programs/spirel-225-histogram.md`)
     and recorded in the `.md`. SCOPE's working storage (MY ... TEMP,
     557-575, not printed) is loaded as zeros, so the block is 575
     words.
137. **BINDC's form** (reconstruction `bindc-form`). SP64 p.53 and SP68
     p.94 give 18 hexads: floating `±d.ddddddddddd±dd` with "12 decimal
     digits" and a 2-digit exponent, and a fixed-point integer as blanks,
     a sign and 1-15 digits. The scan does not settle the floating
     form's character count. It is settled by *120's code, which
     consumes BINDC's T4/T5 (its SDEC and LDEC paths shift by fixed hexad
     counts), and checked against *120's own description, `±X.XXXX...±XX`
     of 18 characters (p.15). The existing `display-layout` form
     `+4.690000000000+01` is the same 18 characters; if *120's shifts
     disagree with it, stop and ask.
138. **Loading** (reconstruction `scope-load`). Before the run, if any
     compiled program refers to SCOPE (1964: a name in its SXREF block;
     1967: a reference word in its prefix) and no program given is named
     SCOPE:
     - SCOPE is loaded with `load_program("SCOPE", words)`: no reference
       words, since it calls only by number;
     - *120 is loaded at codeword 120 with `load_words`, before SCOPE.

     A program the user names SCOPE is theirs, and nothing is loaded.
     No source says how a library program reached the machine with a
     GENIE run: from the library tape, by the operator. Loading
     automatically is the user's decision (spec, decision 2).
139. **The dialect check** (Task 1). A SCOPE call compiled by each
     dialect is run with known ranges (Rx = Ry = 3), so that GRAPH reads
     XMIN, XMAX, YMIN and YMAX through `*B6-13` and the like. The check
     looks at what GRAPH stores in MX, NX, MY and NY, and at the plotted
     points. "Runs as written" means those four are the values passed,
     the points are where *123's write-up puts them, and B6 is back
     where it was after the call. Task 1 also records why, from the SAVE
     frames (1964: the selected registers plus (R); 1968: a fixed 12
     octal words, call 27).
140. **The refusal** in a dialect SCOPE does not run in is a compile
     error at the call, worded like the dialect errors (call 56):
     `SCOPE runs under the 1964 Genie SPIREL only: its GRAPH reaches the
     B6-list past a SAVE frame of the 1964 length (102726235 p.50-55)`,
     or the reverse. The exact words follow Task 1's finding. A program
     the user names SCOPE is not refused.
141. **The test oracle is *123's write-up, not SCOPE's code.**
     `tests/genie_scope_test.py` has a small Python model, written from
     p.29-31 only, of:
     - the ranges (0-7, with rounding to 1, 2 or 5 times a power of ten
       for 4-7);
     - where a data point falls;
     - omission outside the range;
     - the axes, the grid of ten or eleven rows, and the projections;
     - which labels are drawn, and their text.

     The model predicts the points SCOPE plots. Where the model and the
     code disagree, the code is not changed: the disagreement is read
     against the listing and either the model is fixed (if the model
     misread the write-up) or the difference is recorded in
     `programs/genie/scope.md` as the code's behaviour.

## Tasks

### Task 1: Transcribe SCOPE and find its dialect (calls 135, 136, 139)

- [x] Rebuild the baseline `rul3` on `main` (see Global Constraints).
- [x] Render 102726235 p.50-62. Transcribe the octal (p.57-62, relative
      1-561) into `src/r1_emulator/data/genie-scope.oct`. Check each
      word against p.50-55 with `r1 disasm`: the order, the AUX, and the
      symbol's address from the table on p.56-57.
- [x] `programs/genie/scope.md`:
      - the sources;
      - how the entry (words 1-23) takes the parameters, what i's parity
        selects, and the control word it builds;
      - what GRAPH calls;
      - uncertain digits;
      - the word count.
- [x] Run the dialect check (call 139) under `GenieSpirel1964` (era 1963)
      and `Spirel1968`. Load SCOPE by hand in a scratch test, with no
      loader yet, and run it with `labels = 0`, so that *120 is not
      needed. Record what each SPIREL gives, and why.
- [x] **Stop and report to the user**: the dialects SCOPE runs in, with
      the evidence. Do not go on to Task 2 until they have seen it. If
      it runs in neither, the cause goes to the user too.
- [x] A test that loads the transcription and checks its length, entry
      and a few known words. No dialect test yet.
- [x] Output check, gate, commit "Transcribe GENIE's SCOPE".
- Note: SCOPE runs as written under both SPIRELs. GRAPH enters SAVE with
  SETU −Z, so (R) selects all nine registers, and a full 1964 frame is
  12 octal words, as the 1968 frame always is (`programs/genie/scope.md`).
  So call 140's refusal is not needed. The `.ap1` lives in
  `programs/genie/` (not globbed by `tests/asm_test.py`), and
  `tests/genie_scope_test.py` reassembles it. SCOPE's ORG is `123 ORG`:
  it was assembled to load at codeword 123, which bears on call 138.
  SCOPE's DELTA is 2^41, axis dots 1/64 of the half-width apart, as in
  *123's own octal; the `scope-face` row's "1/512" is a miscount, raised
  with the user.

### Task 2: BINDC, *155 (call 137)

- [x] A stand-in at *155 in both `GenieSpirel1964` and `Spirel1968`,
      unless one already has it. (T4) is converted to 18 printer hexads
      in T4, T5. T6, T7 and B1-B3 may change, and the others are kept.
      Fixed point (empty exponent) is blank-filled, a sign, then the
      digits; floating point is call 137's form. Share the decimal
      formatting with PRINT's where the forms agree, and do not change
      PRINT.
- [x] Settle call 137 from *120's code (Task 3's reading of SDEC and
      LDEC can come first). Add the `bindc-form` marker and its row.
- [x] `stand-ins.md`: a row in each table. `stand_in_names()` too.
- [x] Tests: integers (0, -0, ±1, 15 digits), floats (±, exponents ±,
      rounding of the 12th digit) and registers kept.
- [x] Output check, gate, commit "Stand in for BINDC (*155)".
- Note: BINDC is `genie/bindc.py`'s `install`, for Task 4's loader to
  call: a stand-in takes a word of storage, so providing it in every run
  would move every later block. Call 137 is settled without asking:
  *120's corrections replace its old SFLPT and LDEC code, which put in
  the decimal point itself, by code that passes BINDC's T4 and T5 through
  as they stand (the short form takes T4's first six hexads and T5's last
  three), and its write-up's field is `±X.XXXXXXXXXXXX±XX`, the
  `display-layout` form. *120's printed octal (p.23) is of the code
  before the corrections, and its line numbers differ from the listing's:
  a matter for Task 3.

### Task 3: Transcribe *120 FIGDSP (calls 135, 136)

- [x] Render p.14-28. Transcribe the octal (p.23-26) and apply the
      handwritten corrections from p.20-22. Each corrected word is
      listed in `programs/spirel-120-figdsp.md`, with the struck line,
      the margin text and the word that results. A struck line with no
      replacement becomes the margin's order (for example `NOP`), as
      written. Where a margin note is illegible or ambiguous, stop and
      ask.
- [x] `src/r1_emulator/data/spirel-120-figdsp.oct`. It calls *SAVE (*136)
      and *BINDEC (*155) by number.
- [x] Tests (`tests/figdsp_test.py`), each one *120 call under each SPIREL
      that SCOPE runs in, compared with p.15-16's rules:
      - each mode (<0, 0, 1, 3, 4) and mode 2 (an ADV);
      - each size 0-4 (YLIM, XLIM);
      - truncation at the right edge, and suppression off the area;
      - B1, B2 and B4 unchanged and B3 advanced.

      A drawn character is compared with `scope-font-120.txt`'s glyph, at
      the cell the description gives.
- [x] If *120 does not run as written under a SPIREL where SCOPE runs,
      stop and report.
- [x] Output check, gate, commit "Transcribe *120 FIGDSP".
- Note: the printed octal is of the code before the corrections, so the
  printed listing and octal go in `programs/` as a pair that
  `tests/asm_test.py` checks, and `spirel-120-figdsp-corrected.ap1`
  assembles, with the character table in TABLE, to the shipped
  `data/spirel-120-figdsp.oct`. Struck lines with no margin order of
  their own are NOPs; none can change what is displayed. *120 runs as
  written under both SPIRELs. The fifth DINCR is 1/288 where the pencil
  says 1/270, and is run as printed. With line 0 *120 leaves B2 and B3
  minus zero. All in `programs/spirel-120-figdsp.md`.

### Task 4: Loading and the refusal (calls 138, 140)

- [x] In `genie/run.py` (`run_1964` and `prepare_1967`, so `run_1967`
      and the panel too), load SCOPE and *120 as call 138 says, in each
      dialect where SCOPE runs.
      Add the `scope-load` marker and its row, plus `used_by` so that the
      run's note names it.
- [x] ~~In the compiler of each dialect where SCOPE does not run, refuse
      the call with call 140's error.~~ Not needed: SCOPE runs in both
      (Task 1).
- [x] Tests:
      - a call loads SCOPE and *120; no call loads nothing;
      - a user's SCOPE wins;
      - ~~the refusal~~ (none);
      - the reconstruction note after `--run`.
- [x] Output check, gate, commit "Load SCOPE when a GENIE program calls
      it".
- Note: `genie/scope.py`'s `load_scope` runs after the user's programs
  are loaded, so their layout is the same as in a run without SCOPE. It
  installs BINDC, loads *120 at codeword 120 and SCOPE at codeword 123
  (its ORG, GRAPH's), and puts that codeword in the VT entry of the name
  SCOPE, which a 1964 SXREF word or a 1967 prefix word links to. A call
  is found by the name SCOPE in a program's reference words. The marker
  is in `load_scope`'s docstring; `used(s, "scope-load")` records it.

### Task 5: SCOPE against *123's write-up (call 141)

- [x] The model of call 141 in `tests/genie_scope_test.py`.
- [x] Tests, each a compiled GENIE program run with `--scope`, its
      points compared with the model's:
      - Y against its index, and X against Y;
      - Rx and Ry 0-7, including a "blow-up" with 3 or 7 and points out
        of range;
      - P = 0-3, D = 0 and 1;
      - A = 0-3 with an axis on and off the screen;
      - G = 1 with ten and with eleven rows;
      - Lx and Ly 0-3, with short decimal labels and with short octal
        labels (Y against its index);
      - each of p.49's ~~seven~~ six example calls (its seven lines
        include a LET), with data, checked to run and to restore B6 and
        T7.
- [x] Record each place where the code differs from the model in
      `programs/genie/scope.md` (call 141).
- [x] Output check, gate, commit "Check SCOPE against GRAPH's write-up".

- Note: the tests record SCOPE's points and its calls of *120 by
  wrapping the machine's fetch and the scope's PLT; a point plotted by
  an order in *120's block is a label's. Labels are checked at the call
  (value, mode, line, position), since *120's drawing has its own tests.
  T7 is zero at every compiled call, so the test plants a value at
  SCOPE's entry. The code agrees with the model except for the labels'
  mode and place, and two choices where the write-up is silent (range
  growth, and an index's range kept whole); `scope.md` records them.

### Task 6: Demo, docs and record

- [ ] A demo in each dialect SCOPE runs in (for 1964,
      `programs/genie/demo-1964-scope.genie`): a sine curve against X
      with axes, grid and labels, and a vector against its index. It
      gets an `.expected.txt` if it prints anything, an entry in the
      demos page, and a check in the demo tests of its frames' point
      counts.
- [ ] Docs:
      - `docs/genie/index.md`: SCOPE, the call, the options in a table
        from p.29-31, and that it is loaded automatically;
      - the user guide: `--scope` with SCOPE;
      - `stand-ins.md` and `reconstructions.md` final;
      - the two transcription `.md`s linked from wherever the other
        transcriptions are listed.
- [ ] Review the panel's spot size (reconstruction `scope-face`) with
      SCOPE's axes and grid on the panel, and show the user (user's
      request, 2026-12-26): its axis dots are 1/128 of the square apart,
      not the 1/512 the console-devices work assumed.
- [ ] README feature line; changelog fragment (`uv run scriv create`):
      SCOPE in GENIE, *120 FIGDSP, BINDC.
- [ ] Final output check against `rul3`: only the new demo differs. Full
      gate. Commit "Record GENIE's SCOPE".
- [ ] Update memory (`genie-scope.md`).

# Console devices: the display scope and typewriter input

> **For agentic workers:** execute task by task; steps use checkbox
> (`- [ ]`) syntax for tracking.

**Goal:** a display scope at the machine level (PLT 67000, ADV 67700),
SPIREL's PLOT, SAMPLE and TEXT as stand-ins, 1967 GENIE's DISPLAY and
ACCEPT, typed input from a file, the terminal and the web panel, and the
scope shown as image files, a text echo and a panel face.

**Spec:** `docs/superpowers/specs/2026-12-24-console-devices-design.md`
(approved by the user, 2026-12-24; binding). The research behind it, with
quotations, is summarised in the spec's "Sources". The GENIE plans'
planner's calls still hold; this plan's calls go on from milestone 4's
and start at 122. Page references are PDF pages, keyed as in the spec:
BMO, AL68, SP64, SP68, LIB67, 1967 (GENIE 1967) and 102726235 (the I/O
library listings).

## Global Constraints

- No extensions to the language, and no blending of dialects. 1964 GENIE
  gets neither ACCEPT nor DISPLAY.
- No new runtime dependencies (`pyproject.toml` keeps `dependencies =
  []`): SVG is written as text, PNG by a standard-library encoder, and
  the panel draws on a canvas.
- No change to existing output. A program that uses neither the scope
  nor the typewriter gives byte-identical stdout, stderr, `.ap1` and
  `.oct`. Each task ends with the output check:
  `S=/private/tmp/claude-501/s/384690249324/scratchpad; rm -rf $S/X && uv
  run python $S/baseline.py $S/X && diff -r $S/rul2 $S/X`, which must
  show no difference. If the scratchpad has gone, rebuild the baseline
  on `main` before Task 1 (the script runs every GENIE example and
  `.oct` test program and saves the outputs).
- The reconstruction convention (call 113): a `RECONSTRUCTION <id>:`
  marker at the code, a row on `docs/genie/reconstructions.md`, `used` or
  `used_by` where the reconstructed behaviour runs, and the note after
  `r1 genie --run`. The six ids are the spec's: `scope-coordinates`,
  `scope-frames`, `plot-character`, `sample-input`, `display-layout`,
  `accept-errors`. The machine-level two also get an open question in
  `docs/isa.md` (the machine's convention), and `INFERRED` at the code.
- The stand-ins are marked as stand-ins, with their source pages, in
  `stand_ins_named` (as `Spirel1968` does now).
- Do not edit `tests/library_test.py`. Milestone-1 tests may only gain the
  trailing reconstruction-note line.
- Gate after every task: `uvx --with nox-uv nox` (lint, typing, test,
  coverage-report, docs, docs-linkcheck).
- Commit on `tickets/console-devices` only, signed. If signing fails,
  leave the work staged and ask the user to unlock 1Password. Never
  disable signing. Check with `git cat-file -p HEAD | grep -c "BEGIN SSH
  SIGNATURE"`. Each message ends with a blank line and
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. No push and
  no PR unless the user asks.

## Planner's calls

122. **`--typewriter` is on `r1 genie --run` and `r1 panel`, not on
     `r1 run`.** The spec lists `r1 run --typewriter` in passing, but
     only SPIREL's SAMPLE reads typed input (no order reads a key: spec,
     decision 2), and `r1 run` loads a bare `.oct` with no SPIREL. A
     `.oct` program can still plot, so `r1 run` gets `--scope` and
     `--scope-format`. (Departs from one line of the spec; confirmed by
     the user, 2026-12-24.)
123. **The scope keeps two things** (reconstruction `scope-frames`):
     - the **screen**, every point since the last erase, as a storage
       tube keeps it;
     - the **film**, a list of frames. A frame is the points since the
       last ADV or erase. ADV closes the frame, since the shutter is open
       except while the film advances (102726235 p.16). An erase also
       closes it, so a picture erased and redrawn is two frames.
     No order erases. The panel's button erases, and so does DISPLAY
     (call 128). `--scope DIR` writes the film, the last open frame
     included if it has points.
124. **Points are kept as exact values, not quantised.** A point is the
     pair of signed 47-bit fractions PLT takes from U and S (their
     mantissas; ONE = `003777777777777777`, 102726235 p.22). Raster size
     and dot radius are matters of drawing only.
125. **The screen's extent** (reconstruction `scope-coordinates`), as
     settled from *120, *123 and *224 (102726235 p.21-22, p.53, p.67):
     PLT ignores the exponent and takes each mantissa as a signed
     ones'-complement fraction, -1 to +1, (0, 0) at the centre, x right
     and y up. *120's steps are 2/XLIM and 2/YLIM (the octal; the
     handwritten "1/27" notes are wrong), so its grid runs from -ONE to
     +ONE each way, and *224's negated X is a mirror image. Every word
     is on the screen. `docs/isa.md` question 23 gives the reasoning.
     (Task 1 first read the notes, took the steps as 1/N and the sign as
     ignored; Task 3's reading of the octal corrected it.)
126. **PLOT is *120's size 2** (reconstruction `plot-character`). SP68
     p.95 gives 8 lines of 27 characters. *120's size 2 is XLIM = 27,
     YLIM = 18, a dot step of 1/162 across and lines 1/18 apart, with
     6 × 9-dot cells (102726235 p.16, p.22). PLOT uses that grid and its
     top eight lines, drawing *120's font (p.18) dot by dot through the
     scope device. Position (B5) = 27 × line + column; (B2) is a printer
     hexad.
127. **Typed input is one queue of characters, `Machine.keys`.** The
     queue is filled by:
     - `--typewriter PATH`: each line of PATH, then a carriage return;
     - the terminal: one `input()` line, then a carriage return, asked
       for when SAMPLE finds the queue empty and the blue light comes on;
     - the panel: one key at a time.
     SAMPLE alone applies the editing keys (backspace, `?`, carriage
     return, `;`; SP68 p.50). So a `?` or `;` in a `--typewriter` file
     edits, as it would have at the console. `→` is typed as itself; on
     the panel the right-arrow key types it.
128. **DISPLAY erases the scope first, then writes its lines from the
     top** (reconstruction `display-layout`). The name goes in six
     columns, as PRINT's line does, then the value:
     - a float in *120's decimal form `±X.XXXXXXXXXXXX±XX` (18
       characters; 102726235 p.16), so a line is at most 24 of PLOT's 27
       columns;
     - an integer as PRINT prints it, `±d...`;
     - a complex value on two lines, the second named ditto `←←←←←`.
     Each line also goes to the text echo. More than eight lines is
     refused at compile time when the list is known to need them (1967
     p.40: "As many as eight lines"), as non-scalars are.
129. **ACCEPT reads one SAMPLE line per command** (1967 p.43: "each line
     is processed before another may be typed"):
     - values are separated by commas, with blanks around them ignored;
     - decimal numbers are read by DATA's rules (`read_decimal`'s range
       and `*` exponents), but from the line's text;
     - octal follows `+`;
     - a value starting with `T` or `F` is TRUE (-Z) or FALSE (-1);
     - `→` leaves a whole item as it is;
     - `(n)` or `(n,m)` remakes a non-scalar through STEX, as DATA's
       `create` does;
     - with SL14 off, `ACCEPT NAME` goes to the printer for each item, as
       DATA's echo does.
     A line ACCEPT cannot read, or with too few or too many values, stops
     the run with a `GENIE:` message naming the item and the line
     (reconstruction `accept-errors`), as DATA's errors do.
130. **The blue light is `Machine.blue_light`.** It is on while SAMPLE
     waits for a key, which is a new halt, `Halt.TYPEWRITER_WAIT`. SAMPLE
     leaves CC at its own entry, so a key placed by `Machine.type_keys`
     resumes the run and SAMPLE runs again, as `place_tape` resumes
     READER_WAIT. With no terminal and no keys left, SAMPLE stops the run
     with `GENIE: SAMPLE: no typed line for ACCEPT <NAME>` (or "for
     SAMPLE" when no ACCEPT called it), as DATA stops at the end of its
     tape.
131. **What SAMPLE echoes** (reconstruction `sample-input`): the line as
     it is typed, on the scope, at the line after the last one in use, so
     DISPLAY's lines stay. The finished line goes on the typewriter paper
     in red, since typing puts it there (BMO XII-1), and not on the line
     printer, so the printer output stays the program's own. In the CLI
     it is a `typed: <line>` text-echo line.
132. **The text echo is live.** `Scope.on_text` is called with each line
     as DISPLAY or SAMPLE makes it. The CLI prints `scope: <line>` and
     `typed: <line>` on standard output at once. The printer's lines come
     after the run, as now, so a terminal user sees DISPLAY's lines
     before the prompt.
133. **GENIE on the panel** reuses `run_1967`'s set-up, split out as
     `genie.run.prepare_1967`. `r1 panel FILE.genie ...` compiles the
     files, writes the `.ap1` and `.oct` as `r1 genie` does, and puts the
     run tape and `--data` in the reader with CC at SPIREL's reader (21),
     halted. START runs it. The reconstruction note shows on the panel
     when the run halts, and goes to stderr on exit.
134. **The scope's face is round** (the user's ruling, 2026-12-26, after
     Task 9): PLT is "Plot on oscilloscope or strip chart" (AL68 p.26),
     and no source gives the tube's shape, so the panel draws a round
     tube with PLT's square inscribed, its corners just inside the rim
     (reconstruction `scope-face`). The film's pictures stay square.

## Tasks

### Task 1: The scope device: PLT and ADV (calls 123-125)

- [x] Read AL68 p.26, SP64 p.83, BMO pp.43-45 and 102726235 p.15-16,
      p.22 (*120), p.53 (*123), p.63-67 (*224) and p.3-6 (*245) in the
      PDFs. Settle call 125 from how the listings place points: the
      extent, the origin, and how *224's reversal stays on screen.
      Record the reasoning for `scope-coordinates`.
- [x] New `src/r1_emulator/scope.py`:
      - `Point(x, y)`, with signed 47-bit fractions;
      - `Scope`, holding `screen: list[Point]`, `film: list[list[Point]]`
        and the open frame;
      - `plot(u, s)`, `advance()` and `erase()`;
      - `frames()`, the film plus the open frame if it has points;
      - `visible(p)` and `to_unit(p) -> (float, float)`;
      - `on_text: Callable[[str], None] | None`, and
        `text(line)`, which calls it;
      - both markers, `scope-coordinates` and `scope-frames`.
- [x] `Machine.scope: Scope`. In `cpu.py` `_class6`, OP1 = 7: from era
      1963, PLT is `OP2..OP4 = 000` and ADV is `700` (decode the two
      from AL68's codes; any other OP1 = 7 code hangs, as an unknown
      Class 6 code does). Before 1963, keep today's `pass`. Check
      `era.py` for where "from 1963" lives (as `has_mag_tape` does) and
      add a `has_scope` rule.
- [x] `docs/isa.md`:
      - the Class 6 row names PLT and ADV;
      - a "Machine era" row, "Scope orders | from 1963 | 102726235 *120,
        Jan 1963";
      - open question 23 (PLT's coordinates, call 125) and 24 (frames
        and erase, call 123), both INFERRED.
- [x] Tests (`tests/scope_test.py`):
      - PLT records U's and S's fractions, and ADV closes a frame;
      - erase empties the screen and closes the frame;
      - `frames()` with and without an open frame;
      - 1962 era: OP1 = 7 does nothing;
      - a small `.oct` program that plots a square and advances, run
        through `Machine`.
- [x] Output check, gate, commit "Model the display scope's PLT and ADV".

### Task 2: Scope images and `--scope` (call 124)

- [x] `scope.py`:
      - `svg(frame, *, size, radius) -> str`: black square, green round
        dots, visible points only, y flipped for SVG;
      - `png(frame, *, size, radius) -> bytes`, rasterising filled discs
        into a bytearray, 8-bit, palette or greyscale with a green tint.
        The encoder is a small `_png(width, height, rows)` on `zlib` and
        `struct`: the signature, IHDR, one IDAT of filter-0 rows, IEND,
        each chunk's CRC from `zlib.crc32`;
      - `write_frames(scope, directory, formats)`, writing
        `frame-0001.svg` and so on, and returning the paths.
      Pick the default size and radius so that PLOT's dot step of 1/162
      (call 126) gives separate dots; record them in the docstring.
- [x] CLI: `--scope DIR` and `--scope-format` (`svg`, `png` or
      `svg,png`; default `svg`) on `r1 run` and on `r1 genie` (with
      `--run`; without it, refuse with a usage error). After the run,
      write the frames. With no `--scope`, nothing is written and the
      output is as before.
- [x] Tests:
      - the SVG of a two-point frame;
      - the PNG decompressed with `zlib`, its chunks parsed and each CRC
        checked, and a dot's pixel lit and a far pixel dark;
      - `r1 run --scope` on Task 1's program writes the files;
      - `--scope-format png` and `svg,png`;
      - an unknown format is a usage error.
- [x] Output check, gate, commit "Write scope frames as SVG and PNG".

### Task 3: PLOT (*170) and the text echo (calls 126, 132)

- [x] Transcribe *120's font from 102726235 p.18 (and check it against
      *245's copy, p.7): codes 00-76, each a word of nine 6-bit rows. Put
      it in `src/r1_emulator/data/scope-font-120.txt` as octal words,
      one per line, with a header citing the pages. Check every glyph
      against the page image, not the OCR. Unknown codes plot nothing.
- [x] `scope.py`: `character(scope, hexad, position)` draws one cell at
      position 0-215 by call 126's grid through `Scope.plot`, with the
      marker `plot-character`. `glyph_rows(hexad)` is for tests.
- [x] `spirel.py` `Spirel1968`: PLOT at *170 as a native stand-in. It
      takes (B2) and (B5), increments B5, returns via PF and clobbers B2
      and T4-T7 as SP68 p.96 lists (leave them alone, since nothing can
      rely on them). Name it in `stand_ins_named`. Call `used_by(m,
      "plot-character")`.
- [x] Tests:
      - PLOT of `A` and `0` gives the dots of the p.18 words at the right
        cell;
      - (B5) advances, and position 215 is the last cell;
      - a 1967 GENIE program that calls *170 by LET and TSR plots, and
        the run's note lists `plot-character`.
- [x] Output check, gate, commit "Add SPIREL's PLOT with *120's font".
      (Reading *120's constants for this task showed its steps are
      2/N, not 1/N, which corrected call 125 in its own commit first.
      The `scope:` echo is wired with SAMPLE in Task 4, the first
      stand-in with text to show.)

### Task 4: Typed input: SAMPLE (*171), TEXT (*174), `--typewriter` (calls 127, 130, 131)

- [x] `cpu.py`:
      - `Machine.keys: deque[str]`;
      - `Halt.TYPEWRITER_WAIT` ("waiting for the typewriter");
      - `blue_light`;
      - `type_keys(text)`, which appends and, if waiting, sets RUNNING
        so the next fetch re-enters the native routine (check `_fetch_
        field` re-runs a native at CC);
      - `Machine.typewriter_prompt: Callable[[], str | None] | None`,
        the terminal hook.
- [x] `Spirel1968`:
      - TEXT at *174, a 12-word vector (SP68 p.81);
      - SAMPLE at *171, a native stand-in, marker `sample-input`. It
        takes keys until a carriage return or `;`, applying backspace and
        `?`, and keeps the line in TEXT as printer hexads, 4 lines of 27
        (`PRINTER_CHARS`; record how `→` and lower case map, and add a
        row to the reconstruction if a character has no hexad). It
        echoes the line on the scope through `character` and calls
        `Scope.text("typed: ...")`. It puts the line on the typewriter
        paper in red: today `Machine.typewriter` is `list[str]`, so add
        `Machine.typed: list[tuple[int, str]]` (the index in
        `typewriter` it follows) rather than changing the type. It
        returns to PF on a carriage return. For a typed `H`, `F` or `C`
        command it returns to PF+1 with (B1) = 0, 1 or 2 (SP68 p.96);
        only CONSOL would use that, and it is tested but unused.
      - On an empty queue, in order: call `typewriter_prompt` if set;
        else, if the machine waits for keys (the panel), set
        TYPEWRITER_WAIT and leave CC; else stop with call 130's message.
        Partial-line state is kept on the `Spirel1968`, not in Python
        locals.
- [x] CLI `r1 genie --run`:
      - `--typewriter PATH` fills `keys` (call 127);
      - with no `--typewriter` and `sys.stdin.isatty()`, set
        `typewriter_prompt` to print the blue-light prompt (wording is
        the builder's, on stderr) and read one line; EOF stops the run as
        an empty queue does;
      - set `Scope.on_text` to print each line at once.
      `genie.run.run`/`run_1967` gain `keys`, `prompt` and `on_text`
      parameters.
- [x] Tests:
      - the editing keys (backspace, `?`, `;`, CR);
      - TEXT's hexads after a line;
      - SAMPLE's (B1) codes for H, F and C;
      - an empty queue with no prompt stops the run with call 130's
        message;
      - the prompt hook is called and its line is used;
      - TYPEWRITER_WAIT and `type_keys` resume;
      - `--typewriter` from the CLI.
- [x] Output check, gate, commit "Add SPIREL's SAMPLE and typed input".
      (SP68 p.96 adds what the plan had not: *PAUSE* on the scope while
      SAMPLE waits, and a pencil note that B5 returns the number of
      hexads in TEXT; both are in `sample-input`. A storage scope cannot
      take back a character, so an edit erases the screen and draws
      again what was there before SAMPLE began. The editing and echo are
      in `src/r1_emulator/sample.py`.)

### Task 5: GENIE DISPLAY (call 128)

- [x] Read 1967 p.38-40 and LIB67 p.164 again. Remove `_DISPLAY` from
      `runtime67._DEFERRED` and the matching compile-time refusal
      (planner's calls 52 and 64; find them with `grep -n "DISPLAY"
      src/r1_emulator/genie`).
- [x] Compiler: DISPLAY of a non-scalar is refused (1967 p.40: "may not
      be displayed"), and so is a list needing more than eight lines
      (complex counts two). Use the message style of the existing
      refusals, citing p.40, in both list paths, as call-16-type checks
      are.
- [x] `runtime67`: DISPLAY in `_inou_from`: erase, then for each item a
      line in call 128's form, through `character` on lines 0-7, and
      `Scope.text("scope: ...")`. Put the marker `display-layout` and
      `used(s, "display-layout")` here. A register-named variable is
      labelled by its name (call 117).
- [x] `docs/genie/choices.md`: DISPLAY's section.
- [x] Tests:
      - a program displaying a real, an integer, a Boolean and a complex
        scalar gives the expected `scope:` lines and the right dots on
        lines 0-4;
      - a second DISPLAY erases the first and makes a second frame;
      - a vector and a nine-line list are refused at compile time;
      - the 1964 dialect still refuses DISPLAY as before.
- [x] Output check (only programs using DISPLAY may change: list them),
      gate, commit "Implement 1967 GENIE's DISPLAY".
      (No program in `programs/` uses DISPLAY, so the output check shows
      no difference. There was no compile-time refusal to remove:
      DISPLAY compiled already and halted in ←INOU. DISPLAY also records
      `plot-character`, since it draws through PLOT's grid. The 1964
      refusal is `tests/genie_parse_test.py`'s, unchanged.)

### Task 6: GENIE ACCEPT (call 129)

- [x] Remove `_ACCEPT` from `_DEFERRED` and its compile-time refusal.
      `_DEFERRED` is then empty: remove it and its use, and update the
      milestone-3 plan's note in `docs/genie/choices.md` so that nothing
      still calls them deferred.
- [x] `runtime67`: ACCEPT calls SAMPLE (the stand-in's Python core, not
      by TSR), then parses the line by call 129, with the marker
      `accept-errors` at the error path. Number parsing reuses
      `read_decimal`'s rules on text: factor `runtime.read_decimal`
      into a part that reads frames and a part that converts a string,
      without changing DATA's behaviour (the output check covers it).
      Remaking a non-scalar uses `create`, as `data_array` does.
- [x] Tests:
      - the three example lines of 1967 p.43, in sequence, against
        `ACCEPT A,B,C` (A a vector 3 long, B Boolean, C scalar): the
        stored words, A remade as 4 long, and `→` leaving A;
      - `(n,m)` for a matrix, typed by rows;
      - SL14 off prints `ACCEPT A` and so on, and on prints nothing;
      - too few and too many values, and a bad number, stop with
        `accept-errors`' message;
      - a complex item takes two values;
      - `--typewriter` end-to-end through the CLI, with DISPLAY of the
        accepted values.
- [x] Docs:
      - `docs/genie/choices.md`: ACCEPT's section;
      - the GENIE design spec's non-goals no longer list ACCEPT and
        DISPLAY;
      - the GENIE user docs (find where `--data` is documented) gain
        `--typewriter`, `--scope` and the terminal prompt.
- [x] Output check, gate, commit "Implement 1967 GENIE's ACCEPT".
      (ACCEPT is in `genie/accept67.py`; SAMPLE's loop became
      `Spirel1968.take_line`, which leaves the registers alone, so only
      SAMPLE sets B5. `read_decimal` already had its string half,
      now public as `decimal_word`. A typed comma is *120's hexad 37,
      since ACCEPT needs commas; BMO's 32 sits in the range our
      `PRINTER_CHARS` marks uncertain (sample-input amended). ACCEPT
      reads the line's text, so `F` is FALSE although SAMPLE takes it
      as a command. A wait for keys in the middle of ACCEPT is left to
      Task 8's test, where `prepare_1967` lets a test set
      `typewriter_waits`; the mechanism is SAMPLE's, tested in Task 4.
      The user guide's tape example, split from its section by Task 2,
      is back in place.)

### Task 7: The panel: scope face, keyboard and blue light (calls 127, 130)

- [x] Read the front-panel spec and plan (`docs/superpowers/specs/
      2026-12-07-front-panel-design.md`, `plans/2026-12-08-front-
      panel.md`) and `panel/state.py`, `runner.py`, `server.py` and
      `static/panel.js`.
- [x] State and runner:
      - the snapshot carries `blue_light` and the screen's points since
        the last snapshot (new points only, plus an erase count so the
        page knows to clear), capped as paper is (`PAPER_LIMIT`
        thinking: name a `SCOPE_POINT_LIMIT`);
      - new actions `TypeKey(char)` and `EraseScope`, parsed and
        validated in `_parse` as the others are;
      - the runner puts the machine in wait-for-keys mode
        (`Machine.typewriter_waits = True`, as `reader_waits` is), and
        applies `TypeKey` with `type_keys`;
      - typed characters appear on the paper in red, from
        `Machine.typed`.
- [x] Page:
      - a scope face, a canvas of black glass that draws green dots and
        keeps them until erased, with an erase button;
      - the blue light by the typewriter;
      - while it is on, key presses on the typewriter go to `TypeKey`
        (printable keys, Backspace, Enter as CR, the right arrow as `→`),
        and the octal read-in keys work as before when it is off;
      - lay the face out where the panel spec left room for the scope.
- [x] Tests:
      - request-level tests for the new POSTs;
      - runner tests: a key resumes TYPEWRITER_WAIT, erase clears, and
        new points reach the snapshot;
      - the page smoke test sees the canvas, the blue light and the
        erase button.
- [x] Output check, gate, commit "Show the scope and typewriter input on
      the panel".
      (The snapshot carries the dots' count and a generation, not the
      dots: a stream sends only the latest snapshot, so new points in it
      would be lost by a slow page, and the whole screen 30 times a second
      is too much. The page fetches new dots from `GET /scope?generation=
      G&from=N` (`Runner.scope_dots`); an erase, or the screen trimmed to
      `SCOPE_POINT_LIMIT`, starts a new generation. The panel throws the
      film away (`Scope.drop_film`). The blue light is a sampled lamp
      like the others, so it glows by the fraction of the frame it was
      on, and the page sends keys while it was lit in the last 1.5 s, as
      it may go out for a frame between two keys of a line. The scope is
      on the desk above the reader, or a tab on narrow screens. The docs
      failures put down to chance in Tasks 4-6 were one warning, an
      unescaped `*171` in the user guide, fixed here.)

### Task 8: GENIE on the panel (call 133)

- [x] `genie/run.py`: split `run_1967` into `prepare_1967(programs, *,
      entry, data, data_frames, era) -> (Spirel1968, frames)` and the
      run. `run_1967` calls it, with output unchanged.
- [x] CLI: `r1 panel` takes `.genie` files (one or more), with
      `--entry`, `--data` and `--typewriter`. It compiles as `r1 genie`
      does (writing `.ap1` and `.oct`, comments to stderr), refuses
      `--era 1963` (1964 GENIE has no ACCEPT or DISPLAY; the spec's
      non-goals), and builds the panel on `prepare_1967`'s machine with
      the frames in the reader and CC at 21, halted. A `.oct` file works
      as now. Mixing kinds is a usage error.
- [x] The panel keeps the `Spirel1968` alive for the runner's life (the
      stand-ins hold weak references). When the run halts, the page
      shows the reconstruction note; on exit it goes to stderr.
- [x] Tests:
      - `build_panel` with a `.genie` file puts the run tape in the
        reader;
      - a runner test runs a DISPLAY-then-ACCEPT program, types a line
        with `TypeKey`, and sees the stored value and the scope lines;
      - `--era 1963` is refused.
- [x] Output check, gate, commit "Run 1967 GENIE programs on the panel".
- Note: the machine starts on, not off, since switching on clears B6,
  which SPIREL's set-up holds; CONTINUE starts it at 21. `prepare_1967`
  returns a `Prepared` (layout, run tape, text, data frames) and raises
  `LoadError`, which `run_1967` turns into its usual hang. The runner
  takes a `stop_note` callable, which keeps the layout alive. The
  deferred ACCEPT wait/resume test is `tests/panel_genie_test.py`.

### Task 9: Record and wrap up

- [x] `docs/genie/reconstructions.md`: six rows, matched to the markers
      (`tests/genie_reconstruction_test.py` checks the page and the
      markers agree).
- [x] `docs/isa.md`: open questions 23 and 24 final. README feature list:
      the scope, PLOT/SAMPLE, ACCEPT and DISPLAY, `--scope`,
      `--typewriter`, GENIE on the panel.
- [x] Changelog fragments (`uv run scriv create`): new features for the
      scope, the two GENIE commands, and the panel.
- [x] A short example in `examples/` (or wherever the GENIE examples
      live): DISPLAY then ACCEPT then DISPLAY, with a `--typewriter`
      file, run in the docs build if examples are.
- [x] Final output check against `rul2`: only the new example differs.
      Full gate. Commit "Record the console devices".
- [x] Update memory (`genie-m4-scope.md` or a new `console-devices.md`)
      with the state and the rulings.
- Note: the six rows and isa.md questions 23 and 24 were already final
  from Tasks 1-6. The example is `programs/genie/demo-1967-console.genie`
  with a `.typed` file, one of the 1967 demos (`demos-1967.md`, checked by
  `tests/genie_demo67_test.py`, echo lines too); examples are not run in
  the docs build. The output check differs from `rul2` only in that demo,
  which the baseline script runs without `--typewriter`.

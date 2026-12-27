# Console devices: the display scope and typewriter input: design

Date: 2026-12-24. Status: approved by the user.

## Intent

The emulator has no display scope (Class 6 OP1 = 7 does nothing, `cpu.py`
`_class6`) and no way for a program to read the console typewriter. So
1967 GENIE's DISPLAY and ACCEPT stop at run time as not implemented
(`runtime67.py` `_DEFERRED`; planner's calls 52, 64 and 65). This project
adds both devices, the SPIREL routines that drove them, and the two GENIE
commands, and shows the scope and the typewriter in the CLI and on the web
panel.

The research, with quotations and PDF pages, is summarised under
"Sources"; anything the sources do not settle is marked as a
reconstruction, as GENIE's stand-ins are (`docs/genie/reconstructions.md`).

## Decided by the user (2026-12-24)

1. **The scope is modelled at the machine level.** PLT (67000) plots a
   point and ADV (67700) advances the film, so transcribed scope programs
   can run. SP68's PLOT (*170) and GENIE's DISPLAY are stand-ins that plot
   through PLT.
2. **Typewriter input is modelled at the SPIREL level only.** No source
   has an order that reads a key, so none is invented. SAMPLE (*171) is a
   stand-in that takes typed lines; ACCEPT is built on it.
3. **Typed input comes from all three places:** a CLI option giving the
   lines up front, the interactive terminal, and the web panel's keyboard.
4. **The scope is shown in all three ways:** image files from the CLI, a
   text echo in the CLI, and a scope face on the web panel (which the panel
   design had left as a later stage).

## Goals

- **The scope device.** `Machine.scope` records the points PLT plots, in
  frames: ADV ends a frame and starts the next. PLT takes X from U (the
  prefix register at SETU) and Y from S (the operand), as every listing in
  102726235 has it (*120 p.22, *123 p.53, *224 p.67, *245 p.6). From era
  1963 (*120 is dated January 29 1963); in 1961-62 eras OP1 = 7 keeps its
  present behaviour.
- **SPIREL stand-ins, 1968 SPIREL (SP68):**
  - PLOT (*170, SP68 p.95-96): one character, in printer code, at position
    0-215 of an 8-line, 27-character grid, drawn dot by dot through PLT
    with the 5x7-in-6x9 font of *120 (102726235 p.18).
  - SAMPLE (*171, SP68 p.96) and TEXT (*174, SP68 p.81): typed lines, with
    backspace, `?` to erase the line, and carriage return or `;` to end it
    (SP68 p.50); the text is kept in TEXT as printer hexads and shown on the
    scope through PLOT; the blue "ready" light is on while SAMPLE waits.
  - CONSOL (*173), the console command language of SP68 p.52-58, is not in
    this project (see Non-goals).
- **GENIE 1967 DISPLAY** (1967 p.40; ←INOU op 7, LIB67 p.164): up to eight
  lines on the scope, one real scalar a line labelled by its name, a
  complex scalar on two lines, the second labelled ditto (`←←←←←`).
  Non-scalars are refused, as the page says.
- **GENIE 1967 ACCEPT** (1967 p.43; ←INOU op 10): one typed line for the
  list, decimal numbers as in DATA, octal after `+`, `T...` and `F...` for
  Boolean (TRUE stored as -Z, FALSE as -1), values separated by commas;
  `(n)` or `(n,m)` before a non-scalar's values gives it a new size; `→`
  leaves an item as it is; with SL14 off each quantity is echoed `ACCEPT
  NAME` as DATA does. The page's three example lines are tests.
- **Input of typed lines**, one queue that SAMPLE reads:
  - `r1 genie --run --typewriter PATH` (and `r1 run --typewriter PATH`):
    the lines of PATH, in order;
  - with no `--typewriter` and standard input a terminal, the CLI prompts
    for a line each time the blue light comes on;
  - on the web panel, keys typed at the typewriter go to the queue while
    the blue light is on, and appear on the paper in red, as read-in does
    (BMO XII-1).
  - In a run with no input left and no terminal, SAMPLE stops the run with
    a message naming the missing line, as DATA does when its tape runs out.
- **Showing the scope:**
  - `--scope DIR` on `r1 run` and `r1 genie --run` writes each frame as an
    image file (`frame-0001.svg`, ...), points as small round dots, green on
    black. `--scope-format` picks `svg` (the default), `png`, or `svg,png`
    for both. PNG frames are rasterized by the emulator and written by a
    small encoder on the standard library (`zlib`, `struct`), so the
    project keeps no runtime dependencies (decided by the user,
    2026-12-24);
  - DISPLAY's and SAMPLE's text is also written to standard output as
    plain lines (`scope: ...`), as the typewriter's output is now;
  - the web panel gets a scope face: the current frame, kept on screen as a
    storage tube keeps it, with an erase button; ADV starts a new frame.
- **Docs:** `docs/isa.md` (the Class 6 row, OP1 = 7, and a new open
  question for each inference), `docs/genie/reconstructions.md` and
  `choices.md`, the GENIE design's non-goals updated, the README feature
  list, and a changelog fragment.

## Non-goals

- **A machine order that reads a key** (decided, item 2). No source has
  one: BMO's Class 6 OP2 codes 2 and 3 are "not used" and AL68 (Nov 1966)
  lists only TYP.
- **CONSOL and the console command language** (SP68 p.50-58: PAUSE, the
  SPIREL, register and magnetic-tape commands). It is a large program whose
  code is lost; it can be a later project on top of SAMPLE.
- **←IFE**, the console arithmetic of LIB67 p.166-169, which needs CONSOL.
- **The strip-chart recorder** that AL68 p.26 also drives with PLT, and
  the camera's film beyond a frame boundary.
- **Intensity, blanking, beam motion and timing.** A point is a point;
  nothing in the sources gives more.
- **1964 GENIE.** The January 1964 notes have no ACCEPT or DISPLAY.
- **Transcribing the 1963-68 scope library** (*120, *123, *224, *245 in
  102726235). The device makes it possible; transcribing one is a natural
  follow-on, but not part of this project.

## Anti-goals

- No extensions to the language, and no blending of dialects.
- No silent stand-ins: PLOT, SAMPLE, DISPLAY and ACCEPT are marked stand-ins
  and their reconstructions are listed and reported after a run, as GENIE's
  are.
- No new runtime dependencies: SVG is written as text, and the panel draws
  the scope with a canvas.
- No change to existing output: programs that do not use the scope or
  ACCEPT run exactly as before, byte for byte.

## Sources

Page numbers are PDF pages.

- **BMO** (102726213), January 1962: the octal console typewriter used for
  register read-in (XII-1 to XII-2, pp.75-77); Class 6 with no OP1 = 7 and
  no typewriter read (pp.43-45).
- **AL68** (102726215-05-04), Nov 1966: TYP 60700 (p.24); PLT 67000 "Plot on
  oscilloscope or strip chart" and ADV 67700 "Advance movie film" (p.26).
  For plotting details it refers to the "Rice Computer Manual", which we do
  not have. SP64 p.81-83 lists the same orders in 1964.
- **SP68** (102726215-05-06): PLOT, SAMPLE, ERPR and CONSOL (p.14,
  pp.95-97); TEXT (*174, p.81); the console loop, the blue light and the
  editing keys (p.50-51); data formats typed at the console (p.57); the
  routines' lengths only (p.101).
- **LIB67** (102726215-05-07): ←INOU's operation codes, DISPLAY 7 and
  ACCEPT 10 (p.164); four lines of display for a console statement (p.168).
- **GENIE 1967** (102726215-05-05): DISPLAY (p.40), ACCEPT (p.43, dated
  July 1968).
- **102726235**, the I/O library write-ups and listings, 1963-68: the
  oscilloscope and 16 mm camera (*120, p.15-16), the font table (p.18),
  the coordinate constants (*120, p.22), and the uses of PLT and ADV in
  *120, *123, *224 and *245.

## Reconstructions (to be marked and listed)

Each of these is ours; the builder records evidence and choice in the
usual form.

- **`scope-coordinates`:** which bits of U and S PLT uses, their range and
  resolution, the origin and the axis directions. Evidence: *120's
  constants (`ONE OCT 003777777777777777`, character steps of 1/9 to 1/45
  across and 1/6 to 1/30 down, line 1 at the top); *224's mirror-reversed
  plot with a negated X. The builder settles the screen's extent from the
  listings and records the reasoning.
- **`scope-frames`:** ADV ends a frame; a storage tube keeps every point
  until erased; erase is the panel's button (no order erases).
- **`plot-character`:** SP68 PLOT's geometry for 8 lines of 27 characters
  (dot pitch, margins), drawing *120's font through PLT.
- **`sample-input`:** how SAMPLE waits and takes a line (a queue the CLI or
  panel fills), what it echoes and where (SP68 p.96: "displayed on the scope
  and printed"), and the characters it understands.
- **`display-layout`:** DISPLAY's line form: the name, then the value in
  *120's decimal form `±X.XXXXXXXXXXXX±XX` or GENIE PRINT's; whether the
  scope is cleared first; what a ninth line does.
- **`accept-errors`:** what ACCEPT does with a line it cannot read or with
  the wrong number of values (the page says nothing); our proposal: stop the
  run with a `GENIE:` message naming the item, as DATA does.

## Approaches considered

1. **Machine-level scope, SPIREL-level typewriter (chosen, items 1-2).**
   Real scope programs can run; nothing is invented for the keyboard.
2. **Stand-ins only.** Less to reconstruct, but no machine-level program
   could draw.
3. **Invent a key-read order.** SAMPLE could then be written in R1 code
   later, but the order would be guessed entirely.

## Stages

1. The scope device, PLT and ADV, `--scope DIR` SVG and PNG frames,
   `docs/isa.md`.
2. PLOT (*170) with *120's font; the `scope:` text echo.
3. The typed-line queue, SAMPLE (*171) and TEXT (*174), `--typewriter` and
   the terminal prompt.
4. GENIE DISPLAY and ACCEPT through ←INOU; their refusals removed.
5. The panel: the scope face and erase button, the typewriter keyboard and
   blue light, and GENIE source run on the panel (decided by the user,
   2026-12-24), so ACCEPT reads the panel's keyboard and DISPLAY draws on
   its scope.

Each stage ends with the full gate and a check that every existing
program's output is unchanged.

## Left to the builder

- Module layout (a `scope.py` beside `devices.py` is the obvious home) and
  the frame data structure.
- The SVG's size, the PNG's raster size, and the dot radius; defaults
  follow the PLT resolution settled in `scope-coordinates`.
- The terminal prompt's wording.
- Tests: unit tests for PLT and ADV; PLOT's dots for a few characters
  against *120's table; SAMPLE's editing keys; DISPLAY and ACCEPT runs,
  including the 1967 p.43 examples; request-level tests for the panel's new
  POSTs and a smoke test for the page.

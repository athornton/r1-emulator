# *244 and *245, SCOPE FORMAT READ and PLOT: plan

Spec: `docs/superpowers/specs/2026-12-29-scope-format-design.md`.
Branch `tickets/scope-read-plot`. Planner's calls 164-168; the next is 169.

## Tasks

- [x] 0. A stop code outside repeat mode ends RTR and RHX (`docs/isa.md`
  question 25), with the READER TEST's tests and notes.
- [x] 1. Transcribe: `programs/spirel-244-scope-format-read.{ap1,oct}` and
  `programs/spirel-245-scope-format-plot.{ap1,oct}`, checked word for word
  against the scan. Copy the `.oct` files to `data/`.
- [x] 2. `r1_emulator/scope_format.py` (calls 165-167). Tests in
  `tests/scope_format_test.py`:
  - blocks, counts and tags, with a full last word, an empty block and a
    block under a codeword of the caller's;
  - 27 characters, 18 lines, case shifts, and the case at a block's start;
  - SL9, SL12, SL13, SL14 and SL15;
  - X and the lights restored, and not restored with the printed words;
  - every glyph against the font table and BMO Table 1.
- [x] 3. `r1 panel --demo text`. Tests.
- [x] 4. `programs/spirel-245-scope-format-plot.md` for the pair, with a
  sample picture and the pencilled changes. Check finding 10 against the
  machine's order times. Docs: README, `docs/isa.md`, reconstructions'
  `scope-coordinates` and `stereo-viewing` evidence, and the changelog
  entry already on this branch.
- [x] 5. Output check, the gate, a look at the panel, commits, memory.

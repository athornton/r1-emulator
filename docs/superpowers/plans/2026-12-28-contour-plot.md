# *225 and *226, the contour plotters: plan

Spec: `docs/superpowers/specs/2026-12-28-contour-plot-design.md`.
Branch `tickets/contour-plot`. Planner's calls 158-163; the next is 164.

## Tasks

- [x] 1. Transcribe: `programs/spirel-22{5,6}-contour-plot.{ap1,oct}`,
  checked word for word against the scan. Copy the `.oct` files to
  `data/`.
- [x] 2. Make the comma code 37 (`devices.PRINTER_COMMA`), in the
  assembler and GENIE's scribe. Check that the output is unchanged.
- [x] 3. Stand-ins: SETPM mode 3 (call 159) and XCWD 4410 (call 160).
- [x] 4. `r1_emulator/contour.py` (call 163) and `r1 panel --demo contour`
  (call 162). Tests in `tests/contour_plot_test.py`.
- [x] 5. `programs/spirel-225-contour-plot.md` with the samples. Docs:
  reconstructions, stand-ins, README, `docs/isa.md` and a changelog.
- [x] 6. Output check, the gate, a look at the panel, commits, memory.

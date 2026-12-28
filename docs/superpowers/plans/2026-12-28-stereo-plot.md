# *224 STEREO PLOT: plan

Spec: `docs/superpowers/specs/2026-12-28-stereo-plot-design.md`.
Branch `tickets/stereo-plot`. Planner's calls 152-157; the next is 158.

## Tasks

- [x] 1. Transcribe: `programs/spirel-224-stereo-plot.{ap1,oct}`, checked
  word for word against the scan. Copy the `.oct` to `data/`.
- [x] 2. `r1_emulator/stereo.py`:
  - load *224 with word 7 changed (`stereo-sine-call`);
  - run it, closing a frame at the HTR (call 155);
  - turn frames for viewing (`stereo-viewing`);
  - make the pair and the anaglyph PNGs;
  - prepare the demo (call 157).

  Tests in `tests/stereo_plot_test.py`.
- [x] 3. `r1 panel --demo stereo` (call 153). Tests.
- [x] 4. `programs/spirel-224-stereo-plot.md` with the sample pictures, and
  docs: reconstructions, README, `docs/isa.md`'s library paragraph and a
  changelog.
- [x] 5. Output check, the gate, a look at the panel, commits, memory.

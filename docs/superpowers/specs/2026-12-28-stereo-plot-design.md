# *224 STEREO PLOT: design

## Intent

Transcribe *224 STEREO PLOT (Gary Sitton, September 1964) from CHM
102726235. Run it under the library harness, show a sample stereo pair in
its notes, and make it runnable on the panel.

## Source

- p.64: the write-up. *224 plots "stereoscopic projections with
  perspective of any function of two variables in matrix form".
  - B1 is the codeword address of a standard B1 × B2 matrix of floats.
  - B2 is the refinement, a power of two; it is set to 2 if it is less.
  - B3 is the inclination in degrees.
  - SL13 reverses the plot.
  - It plots the surface viewed from the right. "A HTR occurs after the
    first plot to allow the camera to be changed", and then it plots the
    view from the left.
  - It uses *126, *136 and *137, and "The library sine-cosine routine,
    *230, must be loaded too."
- p.65-68: the listing, lines 1-321, 9/18/64.
- p.69-72: the symbol table and the octal, words 1-316. Words 132 and 234
  are cut at page tops, and the listing gives them.

## Findings

1. **Word 7.** Line 15 reads `TSR *230`, but the octal has codeword 330.
   - Every other call comes out as written: `@*126`, `@*136` and
     `@*137` here, and `@*230` in the Bessel listings.
   - In the 1964 SPIREL, 300 and up is block storage (SP64 III.1), so 330
     can't be *230's codeword.
2. **Orientation.** *224 plots `-T7 PLT T4`: T7 is the projected height
   (vertical) and T4 the projected column (horizontal).
   - Under `scope-coordinates` (X from U, Y from S), the surface on the
     scope lies on its side.
   - Turned a quarter turn clockwise, it stands up. But a spike at each
     matrix corner shows the columns running right to left, a mirror
     image, with the first view at the left eye.
   - Mirrored as well, the view is right-handed, and the first view is
     the right eye's, as p.64 says. That matches film seen from its back,
     which fits *244's separate "reversed for poloroid" display.

## Decided by the user (2026-12-28)

These are binding, and the planner's calls start at 152.

152. The sample shows each view as a film frame, the pair side by side for
     free viewing, and a red-cyan anaglyph made from them. The anaglyph is
     marked as ours.
153. *224 runs on the panel. A tape can't be punched, because the
     harness's stand-ins are Python, so `r1 panel --demo stereo` starts a
     prepared machine, as the GENIE panel does: SPIREL, *224, a sample
     matrix and a driver are loaded, and the machine is stopped, ready for
     CONTINUE.
154. Word 7 runs as `*230`. The loader changes it, the change is marked as
     reconstruction `stereo-sine-call`, and the `.oct` keeps the scan's
     330.

## Planner's calls

155. **The camera change.** The harness's run, and so the sample, closes a
     film frame at *224's HTR and continues. On the panel the HTR is a
     real stop, and the operator presses CONTINUE.
156. **Viewing.** The sample turns each frame a quarter turn clockwise
     and mirrors it left to right before pairing it. This is
     reconstruction `stereo-viewing`. The scope and the film's pictures
     stay as plotted.
157. **The demo.** A 9 × 9 Gaussian bump, B2 = 16 (129 points each way, in
     the write-up's advised 50-200) and B3 = 30. The era is the panel's
     `--era`, which must have a scope: 1963 and 1966 show the fading lab
     scope, and 1968 and the superset show the 611, which keeps the
     picture.

## Non-goals

- Explaining the assembler's 330.
- A punched tape of SPIREL.

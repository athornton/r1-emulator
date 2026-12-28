# *224 STEREO PLOT (SPIREL library)

- Source: `sources/102726235.pdf`.
  - PDF page 64: the write-up, "STEREO PLOT (*224)", by Gary Sitton,
    September 1964.
  - Pages 65-68: the assembler listing, "STEREOSCOPIC PROJECTION SURFACE
    PLOT OF *B1", lines 1-321, dated 9/18/64 12.20.
  - Pages 69-72: the symbol table and the octal, relative addresses
    1-316.
- Files:
  - `spirel-224-stereo-plot.ap1` is the source.
  - `spirel-224-stereo-plot.oct` is the octal, 316 words. It is shipped as
    `src/r1_emulator/data/spirel-224-stereo-plot.oct`.

  `r1 asm` turns the source into the octal word for word, and
  `tests/stereo_plot_test.py` checks this.
- Running it: `r1_emulator.stereo` loads and runs it under the library
  harness. `r1 panel --demo stereo` runs it on the panel.

## Calling

```
SB1   codeword address of a standard B1 x B2 matrix of floats
SB2   the refinement, a power of two (2, 4, 16, ...)
SB3   the inclination of the viewing plane, in degrees
TSR   *224
```

Each element of the matrix is the height of the surface over one point of
the grid (p.64).

- **Inclination.** At B3 = 0 the view is from the front; at 90 it is
  from the top.
- **Refinement.** Between each four neighbouring elements, *224
  interpolates F = ax + by + cxy + d on a (B2 + 1) × (B2 + 1) grid. If B2
  is less than 2 it is set to 2. The write-up advises "between 50 and 200
  points total, after interpolation, ... in each direction". A 9 × 9
  matrix refined by 16 gives 129.
- **SL13** reverses the plot: it plots `T7 PLT T4` for `-T7 PLT T4`, so X
  is negated.

*224 plots the surface "viewed from the right". "A HTR occurs after the
first plot to allow the camera to be changed", and on CONTINUE it plots
the view from the left. The HTR transfers back into *224, so the second
view follows at once. *224 then returns through PF with every register
restored by *136 SAVE and *137 UNSAVE. It takes its working storage, a
(B2 + 1) × (B2 + 1) matrix, through *126 XCWD, and gives it back.

## The sample

`r1_emulator.stereo` gives the demo surface: a 9 × 9 Gaussian bump,
exp(−(i² + j²)/6) about the centre, with B2 = 16 (129 × 129 points a
view) and B3 = 30. *224 draws each view in about 835,000 orders. Under the
harness's run, each view is a film frame of its own: the film is advanced
at the HTR, where the camera was changed (planner's call 155).

On the scope, and on the film, the surface lies on its side. This is the
view from the right, as plotted:

![The view from the right, as plotted](spirel-224-stereo-plot-film.png)

Turned and mirrored for viewing (reconstruction `stereo-viewing`, below),
the left eye's view is on the left. Look at the pair with your eyes
parallel to see it in depth:

![The two views, turned for viewing](spirel-224-stereo-plot-pair.png)

The two views also make a red-cyan anaglyph, for glasses with the red
filter over the left eye. **This anaglyph is ours, not Rice's:** Rice
photographed the two views on film (planner's call 152).

![A red-cyan anaglyph of the two views (ours)](spirel-224-stereo-plot-anaglyph.png)

## On the panel

`r1 panel --demo stereo` starts the machine on and stopped, with the
demo's matrix, *224 and a driver (`TSR *224`, then an HTR to itself)
loaded (planner's calls 153 and 157).
- The first CONTINUE draws the view from the right and stops at *224's
  HTR.
- The second CONTINUE draws the view from the left and stops at the
  driver.

`--era` must have a scope, so 1963 or later.
- In 1963 and 1966 the lab scope's P11 glow fades as the beam moves on, so
  only the stretch just drawn is lit. That's why Rice photographed it.
- From 1968, and in the superset, the 611 keeps each view until it is
  erased.

At real speed each view takes about 20 seconds on the 1966 machine.

## Reconstructions

- **`stereo-sine-call`.** Line 15 reads `TSR *230`, and the write-up says
  "The library sine-cosine routine, *230, must be loaded too". But the
  octal (word 7) calls codeword 330: `01 40000 00 4400 00330`.
  - The listing's other calls (`@*126`, `@*136`, `@*137`) assemble as
    written, as `@*230` does in the Bessel listings.
  - In the 1964 SPIREL, 300 and up is block storage, not codewords (SP64
    III.1).
  - The `.oct` keeps the scan's 330. The loader runs word 7 as `*230`, by
    the user's ruling (planner's call 154). Why the assembler gave 330 is
    not known.
- **`stereo-viewing`.** *224 plots `-T7 PLT T4`. T7 is the projected
  height and T4 the projected column (lines 173-246). Under
  `scope-coordinates` (X from U, Y from S), the surface on the scope lies
  on its side.
  - A quarter turn clockwise stands it up. A spike at each corner of the
    matrix then shows its columns running right to left, a mirror image,
    with the first view at the left eye.
  - Mirrored as well, the columns run left to right, rows run from near to
    far, height is up, and the first view is the right eye's, as p.64
    says.
  - *244 offers a separate display "reversed for poloroid" (p.1-3), which
    fits a normal plot meant for film seen from its back.

  The pair and the anaglyph are turned and mirrored this way (planner's
  call 156). The scope and the film's frames stay as plotted.

## Transcription notes

- The octal was typed from the scan separately from the source and
  compared word by word with our assembly. The only differences were in
  my own reading of the scan: words 17, 21, 30 and 32's raised final `5`
  and `2`, which a 400 dpi render settles.
- Words 132 and 234 are cut at the tops of PDF pages 71 and 72. Word 132's
  upper half (`01 4400? 07 4010`) agrees with the listing, and word 234 is
  the listing's alone.
- The listing's "a" is AP1's @, and "(DEREES)" in line 6 is the listing's
  spelling.
- Lines 201 and 215 write an order as its octal code, `12300`, because
  no mnemonic covers it. It is DIV (`10300`) with class 1's OP1 bit 2,
  which first fills R with U's sign. So it divides the grid index in U,
  as a double-length dividend, by YMAX or XMAX, giving the point's place
  across the grid.

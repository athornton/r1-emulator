# *225 and *226, the contour plotters (SPIREL library)

- Source: `sources/102726235.pdf`.
  - PDF page 74: the write-up, "CONTOUR PLOTTERS *225 and *226", by Gary
    Sitton, August 1964, with pencilled changes.
  - Pages 75-79: *226's assembler listing, dated 01/03/68 11.57, lines
    1-364; pages 80-84: its octal, relative addresses 1-361, and symbol
    table.
  - Pages 85-88: *225's assembler listing, dated 8/17/64 13.52, lines
    2-310; pages 89-92: its symbol table and octal, relative addresses
    1-306.
- Files:
  - `spirel-225-contour-plot.ap1` and `spirel-226-contour-plot.ap1` are
    the sources.
  - `spirel-225-contour-plot.oct` and `spirel-226-contour-plot.oct` are
    the octal, shipped as `src/r1_emulator/data/spirel-22N-contour-plot.oct`.

  `r1 asm` turns each source into its octal word for word, and
  `tests/contour_plot_test.py` checks this.
- Running them: `r1_emulator.contour` loads and runs them under the
  library harness. `r1 panel --demo contour` runs *225 on the panel.

## Calling

```
SB1   codeword address of a standard B1 x B2 matrix of floats
SB2   the refinement (at least 2)
SB3   the number of contour levels
SB4   the plotting tolerance, a percent of the level spacing
TSR   *225 (the scope) or *226 (the printer)
```

The levels "start at the minimum of the function and end at its
maximum", B3 of them, spaced (max - min)/(B3 - 1). Between each four
neighbouring elements both programs interpolate F = ax + by + cxy + d on
a grid refined by B2, and plot a grid point if it is within B4 percent
of a level's spacing of that level (p.74). First they print a line:

```
 LOWER LIMIT = +4.827949993825-03, UPPER LIMIT = +1.000000000000+00, LEVEL SPACING = +1.105746722230-01
```

- **SL12.** For *225 it reverses the scope plot (X negated). The 1968
  *226 tests the same light at its start (lines 10-15): with SL12 on it
  takes the lower and then the upper limit off the B6 list instead of
  the matrix's minimum and maximum. That is the pencilled "(B6 list input
  option.)" beside the write-up's sense-light sentence.
- **The scope** has "256 x 256" points and the printer "100 x 100"
  (p.74). *226 prints its map as 100 lines of 108 characters, level k as
  the k-th letter, A the lowest.

Both return through PF with every register restored by *136 SAVE and *137
UNSAVE. They take their working storage through *126 XCWD and give it
back, and print through *127 SETPM.

## The samples

The surface is *224's demo, a 9 x 9 Gaussian bump (`stereo.demo_rows`),
with B2 = 16, B3 = 10 levels and B4 = 10 percent. *225 draws 1433 dots in
about 270,000 orders:

![*225's level curves, as plotted](spirel-225-contour-plot.png)

The corners are the lowest level, A, and the single dot at the centre is
the top, J. *226 prints the same levels on paper, in about 260,000
orders:

```
 LOWER LIMIT = +4.827949993825-03, UPPER LIMIT = +1.000000000000+00, LEVEL SPACING = +1.105746722230-01

  AAAAAAA                                                                                     AAAAAAAA
  AAAA                                                                                           AAAAA
  AAA                                                                                             AAAA
  AA                                          BBBBBBBBBBB                                          AAA
  A                                     BBBBBBB         BBBBBBB                                     AA
  A                                  BBBBB                   BBBBB                                   A
  A                               BBBBB                         BBBBB                                A
                                BBB                                 BBB
                               BB                                     BB
                             BBB                                       BBB
                            BBB                                         BBB
                           BB                                             BB
                         BBB                      CCC                      BBB
                       BBB             CCCC  CCC       CCC  CCCC             BBB
                      B              CC                         CC              B
                     BB             C                             C             BB
                   BB             C                                 C             BB
                  BB           CC              DDD D DDD              CC           BB
                  B           C            DDD           DDD            C           B
                 B           C          DDD                 DDD          C           B
                BB         CC       DDD                         DDD       CC         BB
               B          C         D                             D         C          B
               B         C        DD             E   E             DD        C         B
              BB        CC      DD        EEE E         E EEE        DD      CC        BB
              B        C        D       EE                   EE       D        C        B
             BB       C        D       E                       E       D        C       BB
            BB        C      D       E             F             E       D      C        BB
           BB        C      DD     EE         F FF   FF F         EE     DD      C        BB
           BB       C             E       FF               FF       E             C       BB
          BB       C       D     E      FF                   FF      E     D       C       BB
         BB        C     DD     E     FF         GG GG         FF     E     DD     C        BB
         B               D     E               G       G               E     D               B
        BB        C     D     E              GG         GG              E     D     C        BB
        B               D    E            GG               GG            E    D               B
        B        C    DD     E         G G        HHH        G G         E     DD    C        B
       BB       C     D     E         G         HH   HH         G         E     D     C       BB
       BB       C     D         F    G        H         H        G    F         D     C       BB
       B       C           E    F   G      HHH           HHH      G   F    E           C       B
      BB       C     D    E    F          HH               HH          F    E    D     C       BB
      BB       C     D    E    F    G     H                 H     G    F    E    D     C       BB
      B        C     D   E    F    G    HHH       III       HHH    G    F    E   D     C        B
      B             D    E    F    G   HH        I   I        HH   G    F    E    D             B
      B             D    E             H         I   I         H             E    D             B
      B        C    D             G    H        I     I        H    G             D    C        B
     BB        C         E   F    G   H       II       II       H   G    F   E         C        BB
     B         C   D             G            I         I            G             D   C         B
     B             D         F       H       I           I       H       F         D             B
     B             D    E    F  G    H     II             II     H    G  F    E    D             B
     B        C                 G   H     I                 I     H   G                 C        B
     B        C    D        F       H     I        J        I     H       F        D    C        B
     B        C                 G   H     I                 I     H   G                 C        B
     B             D    E    F  G    H     II             II     H    G  F    E    D             B
     B             D         F       H       I           I       H       F         D             B
     B         C   D             G            I         I            G             D   C         B
     BB        C         E   F    G   H       II       II       H   G    F   E         C        BB
      B        C    D             G    H        I     I        H    G             D    C        B
      B             D    E             H         I   I         H             E    D             B
      B             D    E    F    G   HH        I   I        HH   G    F    E    D             B
      B        C     D   E    F    G    HHH       III       HHH    G    F    E   D     C        B
      BB       C     D    E    F    G     H                 H     G    F    E    D     C       BB
      BB       C     D    E    F          HH               HH          F    E    D     C       BB
       B                   E    F   G       HH           HH       G   F    E                   B
       BB       C     D         F    G        H         H        G    F         D     C       BB
       BB       C     D     E         G         HH   HH         G         E     D     C       BB
        B        C    DD     E         G G        HHH        G G         E     DD    C        B
        B               D    E            GG               GG            E    D               B
        BB        C     D     E              GG         GG              E     D     C        BB
         B               D     E               G       G               E     D               B
         BB        C     DD     E     FF         GG GG         FF     E     DD     C        BB
          BB       C       D     E      FF                   FF      E     D       C       BB
           BB       C             E       FF               FF       E             C       BB
           BB        C      DD     EE         F FF   FF F         EE     DD      C        BB
            BB        C      D       E             F             E       D      C        BB
             BB       C        D       E                       E       D        C       BB
              B        C        D       EE                   EE       D        C        B
              BB        CC      DD        EEE E         E EEE        DD      CC        BB
               B         C        DD             E   E             DD        C         B
               B          C         D                             D         C          B
                BB         CC       DDD                         DDD       CC         BB
                 B           C          DDD                 DDD          C           B
                  B           C            DDD           DDD            C           B
                  BB           CC              DDD D DDD              CC           BB
                   BB             C                                 C             BB
                     BB             C                             C             BB
                      B              CC                         CC              B
                       BBB             CCCC  CCC       CCC  CCCC             BBB
                         BBB                      CCC                      BBB
                           BB                                             BB
                            BBB                                         BBB
                             BBB                                       BBB
                               BB                                     BB
                                BBB                                 BBB
  A                               BBBBB                         BBBBB                                A
  A                                  BBBBB                   BBBBB                                   A
  A                                     BBBBBBB         BBBBBBB                                     AA
  AA                                          BBBBBBBBBBB                                          AAA
  AAA                                                                                             AAAA
  AAAA                                                                                           AAAAA
  AAAAA                                                                                         AAAAAA
  AAAAAAA                                                                                     AAAAAAAA
```

## Where the picture lies

*226 prints the matrix as it is written: row 0 at the top, column 0 at the
left. *225 does not draw it that way on the scope. With a spike or a
lopsided ramp in the matrix (`tests/contour_plot_test.py`), row 0 is at
the right and the rows run right to left in X, while column 0 is at the
bottom and the columns run up in Y. That is *226's map reflected in a
diagonal: a mirror image, under `scope-coordinates` (X from U, Y from S),
which *120's characters settle. The pictures here show it as plotted.
SL12's "reversal of the scope plot" mirrors it again; Rice photographed
scope plots on film, and *224 STEREO PLOT and *244 have the same kind of
mirroring (`spirel-224-stereo-plot.md`).

## Differences from the write-up

- The *226 listing is the 1968 version: 361 (octal) words, where the
  write-up gives *226 as 406. The pencilled changes on p.74 match it: B2
  "must be an INTEGER, i.e., 2, 4, 16, 21 etc.", no longer a power of
  two, and the B6-list option.
- *225's listing is from August 1964, 306 words, as the write-up says.

## Things the harness gives them

- **SETPM mode 3.** Both print their limits with (B1) = 3, "general long
  decimal format of (T7) in 18-position field" through *155 BINDC (SP68
  p.III-6). The SETPM stand-in does it with BINDC's stand-in, whose
  characters are reconstruction `bindc-form`.
- **XCWD's print of an array.** *226 prints each band of its map through
  XCWD's `nnnnn 4410 rrrr fffff`, "all of the lowest level blocks in the
  array labelled by codeword at F" as hexads (SP64 p.III-7, SP68 p.14).
  The manuals give the form with n zero; *226 puts the band's row count
  there, and the counts for the sample add up to its 100 lines.
  Reconstruction `xcwd-print-rows`: a nonzero n prints the first n
  blocks.

## The comma

Both assemblers coded the comma in BCD as 37: ", UPPER LIMIT =" begins
with 37 in *225's word 273 and *226's word 342. *120's scope font draws 37
as a comma too. BMO's printer table, partly illegible, has 32. Following
the user's ruling (2026-12-28), 37 prints as a comma and the assembler
codes the comma as 37 (`devices.PRINTER_COMMA`).

## On the panel

`r1 panel --demo contour` starts the machine on and stopped, with the
demo's matrix, *225 and a driver (`TSR *225`, then an HTR to itself)
loaded (planner's call 162). CONTINUE prints the limits on the panel's
printer, draws the level curves and stops at the driver. `--era` must
have a scope, so 1963 or later: on the 1963 and 1966 lab scope only the
stretch just drawn glows, and from 1968 the 611 keeps the rings.

## Transcription notes

- Each program's octal was typed from the scan separately from its source
  and compared word by word with our assembly. Every difference was a
  reading of a badly printed digit, settled by the source and by the same
  digits elsewhere on the page.
  - *226's octal pages print the 4th digit of the second field badly
    throughout, so 0, 5 and 6 look alike there.
  - *225's octal pages print the 5th digit of the second field and the 3rd
    of the fifth faintly throughout.
  - *225's word 221 settles a faint reading in the source: `SPA
    @WORD,I->B2`, as *226 has it.
- Words cut at page edges: *226's 101, 203 and 305 (bottoms of pages
  80-82) come from the listing, and 101's tops agree; *225's 34, 136 and
  240 (tops of pages 90-92) agree with the listing.
- Line 347 of *226 and line 277 of *225, `WORD BCD  LOWER LIMIT =`, begin
  their text with a blank, which our assembler would drop, so they are
  written as the two OCT words the octal shows.
- `53100` (*225 lines 12 and 51, *226 lines 45, 53 and 106), `12460`
  (*225 line 173) and `12300` (*225 lines 203 and 210) are orders written
  as octal codes, as *224 writes `12300`.
- *226 line 260 reads `@R` or `@2`; R is register 2, so both make word 251
  as the octal has it.

# *252 PRINTER GENERAL PLOT (SPIREL library)

- Source: `sources/102726235.pdf`.
  - PDF page 94: the write-up, "Plotter *252".
  - Pages 95-100: the assembler listing, "OPTION PLOTER", lines 1-511,
    dated 4/15/65 13.22. "Modified E.S." is written on it by hand.
  - Pages 101-107: the symbol table and the octal, relative addresses
    1-535.
- Files:
  - `spirel-252-plotter.ap1` is the source;
  - `spirel-252-plotter.oct` is the octal, 535 words. The write-up gives
    "(500)₈ orders", which is about right for the 456 (octal) words
    before the constants.
  `r1 asm` turns the source into the octal word for word, and
  `tests/printer_library_test.py` checks this.

## Calling

```
SB1   codeword address of the vector or two-rowed matrix
TSR   *252
```

The data is an ordinary vector, or a standard two-rowed matrix, with
initial index 1 (p.94). A vector is plotted against its index; a matrix's
second row is plotted against its first. Y runs up the page and X across
it. The plot is 101 lines of 101 columns, from print position 8: "the
resolution is 2 and the plotter is 100 × 100". Each value is scaled to
1-201 and halved, the fraction dropped.

The sense lights are options (p.94):

| Light | Effect |
|---|---|
| SL1 | the axes, X = 0 and Y = 0, where they are within the range of the data |
| SL2 | an open grid: `+` every ten lines and columns |
| SL3 | a closed grid: rules every ten lines and columns |
| SL4 | a border |
| SL5 | no title: the caller has restored the page and printed one line |
| SL6 | Y's range from T4 (maximum) and T5 (minimum), not from the data |
| SL7 | X's range from T6 (maximum) and T7 (minimum) |

With SL5 off, it restores the page (PAG) and prints the title `Y VS X`
at print position 55. Every tenth line has a label at the left, and a
line below the plot has eleven labels across it. The labels are the
values at those places, divided by a power of ten that brings the
largest one into 1-9.9995 (TENSCL), and printed `±d.ddd`. The last line
prints the two powers of ten:

```
         MULTIPLY VERTICAL SCALE BY +1.000000000000+01       MULTIPLY HORIZONTAL SCALE BY +1.000000000000+00
```

It makes a copy of the data, a two-rowed matrix, through XCWD (p.94:
"requires space to make a copy of the matrix or two copies of the
vector"). It restores T7, X, the sense lights and, through *136 SAVE and
*137 UNSAVE, every other register.

It uses, from SPIREL:
- *126 XCWD, to make the copy (`00002 0420 nnnn fffff`, a matrix of two
  rows of n) and to print the last line as hexads (`00014 4010`);
- *127 SETPM, to set up the title and labels and to print the X labels;
- *135 TAKE (STEX when it is active), at the end, with (B2) = 0: STEX
  then frees the copy (p.94: "will inactivate extra space taken if STEX
  is activated"), and TAKE takes nothing;
- *136 SAVE and *137 UNSAVE;
- *152 PWRTN, for the powers of ten;
- *155 BINDC, for the last line's digits;
- the print matrix *116.

## Stand-ins

SETPM, PWRTN and BINDC are lost in both SPIRELs: SP68 gives only their
write-ups. `Spirel.use_printer_stand_ins()` provides them in Python
(planner's call 145).
- **SETPM** (SP68 p.84-87) does the two modes *252 uses. (B1) = 1 sets
  (T7) up as 9 hexads at print position (B3) and adds 9 to (B3);
  positions below 1, which SP68 allows, and above 108 are lost. (B1) = 2
  prints and clears the matrix and sets (B3) to 1. Hexads are ORed into
  the matrix, and the blank (code 25) sets no bit. Other modes raise.
- **PWRTN** (SP68 p.93): (T5) × 10^(B2), (B2) in ones' complement, PF 0,
  or (T5) = 0 and PF 1 when |(B2)| ≥ 75.
- **BINDC** is GENIE's stand-in. The form of its digits is a
  reconstruction, `bindc-form` (`docs/genie/reconstructions.md`): the
  tests check the scale factors' values, not their text. 0.1 prints as
  `+9.999999999999-02`, because the nearest R1 float to 0.1 is a little
  under it.

XCWD's matrix form `nnnnn 04yz irrr fffff` (SP68 p.21) is in the
harness's XCWD for y = 2: n rows of r zeros, laid out as SPIREL's
"Codewords" p.3 shows a standard matrix.

## Against the write-up

The tests model p.94 in Python and compare every point plotted. These
agree:
- a vector against its index, and a matrix's rows;
- the 100 × 100 field at a resolution of 2;
- the labels every tenth line and across the bottom, and the scale
  factors;
- SL1's axes, only within the range of the data;
- SL2's and SL3's grids and SL4's border;
- SL5's title left to the caller;
- SL6's and SL7's ranges from T4-T7;
- the registers and lights restored.

Things the write-up doesn't say:

- **Labels are scaled into 1-9.9995.** The largest |value| is divided
  by a power of ten until it is at least 1 and under 9.9995. So a sine
  wave is labelled from +9.996 to -9.993, with the factor 10⁻¹.
- **A label can be `-0.000`.** The bottom labels are made by adding the
  step to the first, so a label that should be 0 can come out a little
  under it, as in the X labels of a range from -5 to 5.
- **A point on a vertical rule is struck over.** SETUP clears the `+`
  and `-` under each point but not the vertical rules, so the printer
  strikes both the point and the rule. Our printer shows one character
  at a position, the higher code, so the rule shows.
- The vertical rules are code 32, which BMO's printer table, uncertain
  in that range, prints as `,`. The `+` and `-` are codes 20 and 21, and
  the points code 31, `*`.

## Sample printout

`sin x` for x = 0.1, 0.25, … 6.25, as a two-rowed matrix, with SL1 (axes)
and SL4 (border). There is no vertical axis (X = 0), as 0 is not in X's
range.

```
                                                      Y VS X
+9.996 +---------+---------+-*-*-----+---------+---------+---------+---------+---------+---------+---------+
       ,                          *                                                                        ,
       ,                   *                                                                               ,
       ,                            *                                                                      ,
       ,                *                                                                                  ,
       ,                                                                                                   ,
       ,                               *                                                                   ,
       ,                                                                                                   ,
       ,              *                                                                                    ,
       ,                                                                                                   ,
+7.997 ,                                 *                                                                 ,
       ,                                                                                                   ,
       ,           *                                                                                       ,
       ,                                                                                                   ,
       ,                                    *                                                              ,
       ,                                                                                                   ,
       ,                                                                                                   ,
       ,                                                                                                   ,
       ,         *                                                                                         ,
       ,                                                                                                   ,
+5.998 ,                                      *                                                            ,
       ,                                                                                                   ,
       ,                                                                                                   ,
       ,                                                                                                   ,
       ,      *                                                                                            ,
       ,                                                                                                   ,
       ,                                        *                                                          ,
       ,                                                                                                   ,
       ,                                                                                                   ,
       ,                                                                                                   ,
+3.999 ,                                                                                                   ,
       ,    *                                                                                              ,
       ,                                                                                                   ,
       ,                                           *                                                       ,
       ,                                                                                                   ,
       ,                                                                                                   ,
       ,                                                                                                   ,
       ,                                                                                                   ,
       , *                                                                                                 ,
       ,                                                                                                   ,
+2.000 ,                                             *                                                     ,
       ,                                                                                                   ,
       ,                                                                                                   ,
       ,                                                                                                   ,
       ,                                                                                                   ,
       ,                                                                                                   ,
       ,                                                                                                   ,
       ,                                                                                                   ,
       ,                                                *                                                  ,
       ,                                                                                                   ,
+0.001 +---------+---------+---------+---------+---------+---------+---------+---------+---------+---------+
       ,                                                                                                   ,
       ,                                                                                                   ,
       ,                                                                                                   ,
       ,                                                                                                   ,
       ,                                                  *                                                ,
       ,                                                                                                   ,
       ,                                                                                                   ,
       ,                                                                                                   ,
       ,                                                                                                 * ,
-1.997 ,                                                                                                   ,
       ,                                                                                                   ,
       ,                                                                                                   ,
       ,                                                     *                                             ,
       ,                                                                                                   ,
       ,                                                                                                   ,
       ,                                                                                              *    ,
       ,                                                                                                   ,
       ,                                                                                                   ,
       ,                                                                                                   ,
-3.996 ,                                                       *                                           ,
       ,                                                                                                   ,
       ,                                                                                                   ,
       ,                                                                                            *      ,
       ,                                                                                                   ,
       ,                                                                                                   ,
       ,                                                                                                   ,
       ,                                                          *                                        ,
       ,                                                                                                   ,
       ,                                                                                                   ,
-5.995 ,                                                                                         *         ,
       ,                                                                                                   ,
       ,                                                                                                   ,
       ,                                                            *                                      ,
       ,                                                                                                   ,
       ,                                                                                       *           ,
       ,                                                                                                   ,
       ,                                                                                                   ,
       ,                                                              *                                    ,
       ,                                                                                                   ,
-7.994 ,                                                                                    *              ,
       ,                                                                                                   ,
       ,                                                                 *                                 ,
       ,                                                                                                   ,
       ,                                                                                  *                ,
       ,                                                                                                   ,
       ,                                                                   *                               ,
       ,                                                                               *                   ,
       ,                                                                      *                            ,
       ,                                                                             *                     ,
-9.993 +---------+---------+---------+---------+---------+---------+---------+--*--*---+---------+---------+

  +0.100    +0.715    +1.330    +1.945    +2.560    +3.175    +3.790    +4.405    +5.020    +5.635    +6.250

         MULTIPLY VERTICAL SCALE BY +9.999999999999-02       MULTIPLY HORIZONTAL SCALE BY +1.000000000000+00
```

## Transcription notes

- The listing and the octal were read from 200 dpi renders, not from
  the OCR. The source was assembled, and every word was compared with
  the printed octal, twice. The printer drops leading zeros. All 535
  words agree, and so do the symbols' values in the table (p.101-102).
- **Lines 431 and 433** print `FMP→ T5` and `VDF→ T5`, but the octal has
  address 6, and TENSCL scales T6. The listing's 6 is faint and looks
  like a 5. The source has T6.
- **Lines 332 and 361** write `(M)+B1` and `(Z)+B2` where
  `RPA,WTG MTEST` and `RPA,WTG CLEAR` set the address at run time. The
  octal has address 0 with B1 (word 325) and B2 (word 354), and the
  source writes them so.
- The listing writes long octal constants with blanks between triads.
  The source writes them as one string of digits.
- The two BCD lines of the last line's text keep their blanks
  (`         MULTIPLY VERTICAL SCALE BY `). `r1 asm`'s BCD drops leading
  and trailing blanks, so the source gives those eight words in octal,
  with the text in comments.
- The source defines `UNSAVE`, `SAVE` and `XCWD` with EQU, as the listing
  does. The symbol table marks them external (2): the 1965 assembler took
  them as SPIREL's fixed numbers, so nothing is linked at load time.
- `LOOP10`'s value in the symbol table (260) has a faint 6.

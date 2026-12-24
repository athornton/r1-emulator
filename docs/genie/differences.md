# Differences

## Differences from the surviving code and the spec

- **POLY's prologue word.**
  POLY's March 1964 listing has `77764` in word 2 (SP64 p.99), B6-k-9 for k=2, as the OCR of 1964 p.77 reads.
  The compiler follows REMND and SUBR, B6-(k+10) (call 2), so its POLY has `77763`.
- **SUBR is 7 words longer.**
  The compiler codes relations as the difference of the two sides; SUBR's listing tests with `IF(...)SKP` against the other side.
  The compiled SUBR's END is word 217, where the listing's is 210.
- **`←INC` and `←FIN`** are stored after END, not inline as p.86 has them.
- **Storage order after the code.**
  Constants and internals come in order of first use, then one block of reference words (call 3).
  SUBR's symbol tables (1964 p.65-66) put LNG1, LNG2, DPROD, `.J` and ←P1 at 213-217 and the constant HALFP at 220, then REMND's reference word at 221 (p.66), among the constants: ←NUMB at 222 and 224, and ←ONEF at 223 (from the back-translation, p.68-70).
- **Reference words come after END in 1964,** as the 1964 listings show them (1964 p.62: INT's at 16).
  The design's sentence on the `.oct` file puts them before word 1, which is the 1967 and SP68 form, and 1967 programs have them so (call 43).
- **SXREF** is done by the loader, and SMBLZ and CNTXT are Python stand-ins; see [What runs as a stand-in](stand-ins.md#what-runs-as-a-stand-in).
- **PFIT against its listing and back-translation** (1967 p.59-64; `programs/genie/1967-pfit-backtranslation.ap1`).
  Words 1-3, the END sequence, the eight reference words, the call targets, the store template after every `TSR @*135`, the storage after END (`.N .M .H .J .I ←TW47`) and the AP2 block are the listing's (`tests/genie_shape_test.py`).
  Three things differ:
  - END is word 315, where the listing's is 306: 7 words longer.
    One is in line 13's relation `j = 0`, which our code tests as the difference of the two sides (as in 1964, above) where the listing has `IF(ZER)SKP @Z`.
    Five are in the subscripted stores of lines 51 and 53: our code keeps the product on the B6-list while it reloads the subscripts, where the listing keeps it in R (`FMP T4,U->R`, then `R STO`), and line 51 moves its subscript through T6 where the listing loads it into B1 directly.
    One is in line 65, where the listing adds into SQSUM in memory with `FAD->` and our code adds and stores.
    So the sequence starts from LOOP on are 1 to 7 words later than page 59's, and the shape test compares them by their fields and the internal they address.
  - Line 27's `BNA` assembles to 21600 in our instruction set; the back-translator, whose table lacks BNA, printed `00204` for it (p.61).
  - Line 26 is read `←B4+B3+1, U→B3`, which compiles to the back-translation's word 42, `@B3+B4+1`, though both pages print the first `B` like a `3`.
    The printer drops left strokes in that column (on the same line ADD's second D prints `Ɔ`); the back-translator prints addresses in octal and last, after the B registers, so `?3+B4+1` is two registers and the address 1; and B4 + B3 + 1 − B2 is the address of the new row's codeword that lines 35-40 fill. Read as the constant 34, the codeword went outside XDATA's block and the run stopped at TRAN.
    `programs/genie/1967-pfit.md` gives the evidence.
- **ADAMS compiles 42 words longer than its listing:** END is word 421 octal, the listing's 347 (1967 p.72-74), 52 octal words apart.
  23 of them come before LOOP, in the VSPACE calls and the stores into B and C of lines 47-60; the rest are 1 to 3 words on each subscripted store.
  EXAMPLE3 and F compile to their listings' lengths and reference words (END 103 and 25, p.70-71).
  ADAMS's code is not compared word by word.
- **The STEX version** (call 21): the transcribed April 1966 STEX runs under the 1968 layout, not SP68's own, which is longer and messages under another light.
- **SPIREL's monitoring with SL14 off is not done.**
  LIB67 p.103 and other pages have SPIREL monitor results while SL14 is off; no run here does, and VSPACE and MSPACE's "fast space" with SL14 on is the same space as without.
  1964 and 1967 DATA still print `DATA NAME` with SL14 off (1964 p.32; 1967 p.38).
- **The store template is inline** (call 57), as the 1966 listings have it, not the ←RSWP helpers of LIB67's July 1968 pages.
- **TITLE and PAGE are not ←INOU operations.**
  The design lists them with ←INOU's (DATA, PRINT, PUNCH, DPUNCH, READ, TITLE, PAGE); LIB67 p.164 numbers ←INOU's operations and has neither.
  TITLE is "like SCRIBE only with greater ease" (1967 p.42), so it compiles as a FORMAT of its text and a SCRIBE call (call 35); a dummy character `a`-`f` in its text is an error.
  PAGE is the printer's own spacing order (call 36), as EXAMPLE3 spaces the printer with `PAG` and `SPA` in AP2 (1967 p.68 lines 13 and 25).

- **An integer scalar times an integer vector or matrix is floating in 1964** (call 69).
  1964 p.21 rule 4 makes `2 K` integer when K is, but p.55 calls \*226 the "multiplication of floating point scalar and vector or matrix", and milestone 1 compiled `W = 2 K` to floats.
  The compiler keeps milestone 1's code, so 1964 output stays as it was; `W = 2 K` of an integer K gives floating elements.
- **INVERT's internal storage is not p.80's order** (call 96).
  INVERT's table (1967 p.80) puts its internals in order of first use; the compiler keeps call 44's order, declared internals first, which PFIT's listing shows and the milestone-2 tests pin.
  INVERT's reference words are p.80's, all 19 in order; its internal addresses differ.
- **RANDM's numbers are not 1967's** (call 83, [`randm-generator`](reconstructions.md)).
  LIB67 p.135 gives RANDM's use, not its generator: ours is x ← x · 5<sup>17</sup> mod 2<sup>47</sup> from the seed 1, so a program that prints random numbers prints other numbers than it did.
- **PLOT's layout and the printer's page are ours** (call 90, [`plot-layout`](reconstructions.md), [`printer-page`](reconstructions.md)).
  LIB67 p.129-130 give PLOT's forms and the directions of its axes, not its characters or scaling: a plot here is `*`s on a page of 60 lines of 108 positions, with no axes or labels, and the page skip before it is not recorded.

## The examples as printed

The manual's programs run as printed, bugs and all (call 39); the files in `programs/genie/` keep the printed text, and each `.md` records any respelling.

- **PFIT line 65** (1967 p.58) adds the weight where it surely meant to multiply: SQSUM sums WGHTS<sub>i</sub> + RESID<sub>i</sub><sup>2</sup>, not WGHTS<sub>i</sub> × RESID<sub>i</sub><sup>2</sup>.
  The back-translation confirms `FAD` (p.64, words 252-261).
  So PFIT's SQSUM, and SIGMA, which is scaled by it, are not the weighted figures; the coefficients are the weighted least-squares fit, which the tests check against the normal equations.
- **ADAMS lines 65-67 and 105-107** do not compute back differences (1967 p.69).
  Line 105, `CC=#NSHIFT if J=C`, compares the scalar J with the vector C of Störmer coefficients, which is never equal (call 23), so its jump is never taken and lines 106-110 always run.
  As printed, ADAMS does not integrate y'' = F: a Python replica of it diverges from an RK4 solution at the planner's trial data.
  It runs, and gives finite values for the data in `1967-example3.data`: X, Y and ZED after R + 1 = 51 steps of 0.01 in the first set.
  The test's reference is a line-by-line replica of ADAMS (`adams_reference` in `tests/genie_programs67_test.py`), and the printed fields agree with it exactly.
- **ADAMS line 107's last store,** W<sub>M+2</sub>, is one word past W's block of M + 1 words (subscripts are not checked, as in 1964).
  The program never reads it; in these runs W is the last block STEX has made, so the word is free storage (`programs/genie/1967-example3.md`).

## Differences between the dialects

Both dialects are implemented, 1967 GENIE without ACCEPT and DISPLAY ([Deferred](stand-ins.md#deferred)).
These are the differences that matter (1964 notes against the 1967 manual):

- 1964 has integer, floating point and Boolean types.
  1967 adds complex numbers, REAL, ARRAY and INFER, function parameters, and RSEQ recursion.
- The accumulator codeword U\* is at 240 in 1964 and at 10 in 1967.
- The 1964 library is at fixed codewords \*200-\*231; 1967 loads named routines through the Symbol and Value Tables, from a much larger vocabulary.
- 1964 programs have their reference words after END; 1967 programs before word 1.
- 1964 I/O is DATA, PRINT, PUNCH and READ; alphabetic output is BCD and CONTROL.
  1967 adds INPUT, OUTPUT, DISPLAY, ACCEPT, DPUNCH, TITLE, PAGE, SET, FORMAT, SCRIBE and PRESCRIBE.
- 1964 PRINT puts one scalar on a line; 1967 puts four.
- DATA integers are below 2<sup>15</sup> in 1964 and 2<sup>14</sup> in 1967, and a 1967 exponent is written `*` only.
- Relations appear only in predicates in 1964; in 1967 they yield Booleans, and `GO TO` exists.
- 1964 has `IL^k` as well as `SL^k`; its `SL^k` shifts with LRS, 1967's with LUR.
- In 1964 `-A^B` is (-A)<sup>B</sup> (1964 p.22); in 1967 the minus applies after the power, and so does `not`.
- An integer to a negative power is 0 in 1964; in 1967 a base of 1 or −1 gives 1 or ±1.
- An integer to a constant power 1-7 calls \*215 in 1964 (its p.84 and B1 list name only the float case); 1967 multiplies it out (1967 p.102).
- A domain error in a library function stops a 1964 run; in 1967 the routine prints an error line and the run goes on (LIB67 p.4-5).
- 1964 stores one element of a non-scalar per command; 1967 allows several.
- A single scalar parameter is kept in `←T7ST` in 1964 and under its own name in 1967.
- 1964 gives size limits for the 8K machine (1964 p.38).

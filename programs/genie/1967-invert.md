# INVERT, the 1967 GENIE complex matrix inverse

- Source: `sources/102726215-05-05.pdf` (the GENIE section of the 1966-68
  binder), PDF pages 77-78: the source listing, dated 9/23/66 13.02.
  The commentary is on pages 75-76.
- The program listing (sequence table, reference words, internal
  storage, parameters) is on PDF pages 79-80, and the subroutines
  referenced on page 81.
- `1967-invert.genie` is the source in the ASCII spelling of
  `docs/genie/index.md`, read from renders of the page images at 4x,
  not the OCR: `#` for the `←` the lister prints, `if` and `or` for
  `.IF` and `.OR`, `<=` for `≤`, `_` for subscripts. Line numbers below
  are the listing's octal carriage-return numbers.

## What it does

`INVERT(B)` returns the inverse of the n × n complex matrix B (1967
p.75): "essentially inplace Gaussian reduction", after Stiefel's
*Introduction to Numerical Mathematics* (1963, p.3). It copies B into A
(line 14), so B is kept. For each C it finds the remaining element of
largest modulus (lines 20-27; its indices in GG and HH, its modulus in
GMOD), swaps it into place by rows and columns (lines 31-44, recording
the swaps in COLL and ROWW), and makes the exchange step into NEW
(lines 45-63), which then replaces A (line 64). Lines 65-103 undo the
swaps from the last pivot back, and line 104 leaves the inverse in
RESULT, that is in CSTAR (1967 p.87). Working storage is freed (line
105).

If a pivot's modulus is at most 10^-12 (line 30), the matrix is
numerically singular: BYE prints `NO INVERSE DUE TO SINGULARITY` by
SCRIBE (lines 107-112) and the program ends with no RESULT (planner's
call 107).

B is a parameter, so INVERT's own name is declared only by its caller
(`COMPLEX MATRIX FUNCTION INVERT`; planner's call 106): within its set,
RESULT is complex because the right side of line 104 is (1967 p.15,
p.87).

The manual gives no data or printed output. The driver, data and
expected results are ours (planner's call 22; `1967-drivers.md`).

## Transcription notes

- Lines 1 and 116 are empty carriage returns. The file starts at line
  2's DEFINE and ends after line 115's LEAVE, as `1967-example3.genie`
  does.
- Line 5 is `INVERT(B).=SEQ`; the `.` before `=` prints like `,`.
- Line 6's second name prints with a broken second H; the symbol table
  on p.80 lists `HH`.
- Lines 23 and 30: the relation is `≤`, printed as a filled glyph that
  could be `<`; it is read `<=` (planner's call 97). With `<=`, line 23
  keeps the first of equal moduli, and line 30 sends a zero pivot to
  BYE.
- Line 30's constant `1.0*-12` is kept: `*` is the power point, written
  with no spaces (1967 p.76: "Specification of a constant using power
  point"). The internal storage on p.80 has it as ←NUMB.
- Line 24 is `GG=D,HH=E`, two equations on one line (1967 p.76).
- Line 45 is `NEW_(C,C)=(1.+/0.)/A_(C,C)` (p.76: "Use of '+/' to create
  complex variable out of two real variables").
- Line 54 is `NEW_(C,D)=-(A_(C,D)/A_(C,C))`.
- Line 60 is `CC=#VOME if D=C or E=C`. The `O` of `.OR` prints like `0`
  with a stray mark before the `R`.
- Line 61 is printed `NEW_(D,E)=A_(D,E)+(NEW_(C,F))(A_(D,C))`. F is
  not a name of the program and the exchange step needs E, so it is read
  `NEW_(C,E)`: the printer's E lost its bottom bar (planner's call 97).
  The product of the two parenthesised terms is implied, as typed.
- Line 66 is `FOR C=L,-1,1`.
- Line 112 is MESS's text, `NO INVERSE DUE TO SINGULARITY`, typed from
  the margin with one space between words, as measured on the image
  (the second word ends one character before `DUE` at the first tab).
  Unlike EXAMPLE3's FORMAT text lines, it has a carriage-return number.
- Line 4 declares ROWW and COLL `INTEGER VECTOR`; p.76's note on lines
  11-12 calls them "declared real". The listing is kept.
- Underlines under some letters (`DEF_INE`, `REP_EAT`, `RES_ULT`) are
  printer artefacts and are not transcribed.

## Our code against the listing

`tests/genie_invert_test.py::test_invert_shape` compares our compile
with p.79-80:

- the 19 reference words, 77755-77777, word for word with their `*`
  bits: SCRIB, CADD, CMPY, CDIV, CMPLX and ditto (no `*`), MOD, CSTAR
  and ditto, A and ditto, CMCPY, CMSPA, NEW and ditto (77772, 77773),
  COLL, VSPAC, ROWW, CROW. A call's arguments take their reference
  words before the routine's, and a complex operation takes CMPLX's
  before its routine's (`docs/genie/notes.md`);
- word 1, `10 01000 02 4400 00136`, the multi-parameter frame, as the
  one complex parameter B counts as two (1967 p.83);
- B at PF+0 and ditto at PF+1 ("PARAMETERS AT PF +", p.80);
- the END sequence, `01 01000 00 4400 00137`, `01 40006 00 4000
  00000`, `07 01000 00 4200 00000` (words 553-555; planner's call 108).

Our code is longer (END at 561, the listing's 553): an element operand
goes to a fresh ←Qn pair (planner's call 98), where INVERT has a single
←Q1. The internal storage is in call 44's order, not p.80's first-use
order, and is not compared (planner's call 96).

## Checks

`tests/genie_invert_test.py` runs INVERT under its driver on the three
data files and compares the printout with a line-by-line replica of the
program (`tests/support/genie.py: invert_reference`), and checks M·MI = I.

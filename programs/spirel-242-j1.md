# *242 J1(X) (SPIREL library)

- Source: `sources/102726230.pdf` ("Elementary Functions"). PDF page 55 is
  the section title, pages 56-57 a back-translation dated 9/8/63 (labels
  `Ln` = word n, source line n = word n-3), pages 58-60 a later
  back-translation "PROGRAM 242" numbering words 1-114, page 61 the dump
  "242 PRINT" in octal and decimal. Formulas with error bounds: pages
  16-17. Author not given.
- Library directory (page 1): 242 J1. Function table (page 9): argument
  T6, result T6, registers T4-T7 and B6, sub-subroutines x^(1/2), sin x,
  cos x.
- File: `spirel-242-j1.oct`, 114 words with relative addresses 1-114.

## Calling

`TSR *242` with x in T6; J1(x) is returned in T6. T4, T5, T7, R, B5 and
PF are changed. For |x| > 4 it calls `TSR @*202` (square root: x in T6,
sqrt in T6, x copied to T7, page 9) and `TSR @*230` (sin in T6, cos in
T7), exactly as *240 does; see `spirel-240-j0.md` for the stand-ins.

Usable range: x >= -4 (see "x < -4" below).

## How it works

Same structure as *240:

- |x| <= 4: J1 = x * poly(x^2), constants 50-61 = page 16's coefficients
  of (x/4)^2k divided by 16^k; word 11 multiplies by x, so negative x
  gives -J1(|x|) correctly.
- |x| > 4: word 14 plants the return in the TRA at 44; P1 (62-74) and Q1
  (75-107) in 1/x^2, saved at 110 and 111 (Q1 times 1/x), then
  J1 = (P1 cos(x - 3pi/4) - (Q1/x) sin(x - 3pi/4)) / sqrt(x), with 3pi/4
  at word 47 (page 17).
- Words 112-114 are meant for x < -4: plant the return in word 114, call
  the body, and return the negated result (`-T6 TRA`, J1 is odd).

## x < -4

As printed, the negative branch cannot work. Word 13 is
`T6 IF(NNZ)TRA @76+PF+CC` (`06 05550 00 4201 00076`): the BM field has
the PF bit as well as CC, so it jumps to (caller's return address) + 112,
not to word 112. Word 113 is `Z TSR @-10+CC`, which calls word 104, a
constant of Q1. All three listings agree on both words (the 1963
back-translation shows `aPF+L112` and `aL104`, the later one
`00076+PF+CC` and `77767+CC`, the dump `60555000420100076` and
`4000000400177767`). In the emulator, x = -5 runs into empty memory and
halts at an HTR outside the program.

Experiment (not in the .oct): with word 13 BM = 0001 and word 113
M = 77677 (target word 14, a 6/7 transposition) and a *202 that returns
sqrt|x| and puts |x| in T7, x = -5, -10, -37.3 give -J1(|x|) correct to
1e-12. That is a guess at the intent; it needs two changes to the listing
and an assumption about *202.

## Transcription notes

- The words were read from the dump on page 61 and checked field by field
  against both back-translations (`r1 disasm`). Constants agree in all
  three listings.
- Constants checked against pages 16-17's decimal coefficients scaled by
  16^k: all agree to the precision printed (1e-14 to 5e-8 relative,
  limited by the digits printed). Word 47 is 3pi/4 to 9e-14.
- Word 35, `T6 20001 4`, has no immediate bit (dump `62000100000000004`).
- The p57 back-translation shows words 104-107 as orders
  (`77632 |*B1+B5+B6+L247571|,R->PF`, ...) because word 113 refers to 104;
  pages 59 and 61 give them as constants, which agree with page 17.

## Emulator run

With the stand-ins, against mpmath `besselj(1, x)`:

| range | points | worst abs error |
|---|---|---|
| 0..4 | 201 | 3.4e-12 (x = 3.5) |
| -4..0 | 100 | 3.1e-12 |
| 4..50 | 400 | 8.9e-13 |
| 50..10000 | 100 random | 7.5e-12 |

Page 16 gives |e|max = 0.02e-12 for the approximation; the excess is the
machine's base-256 arithmetic, as for *240. Page 17: 1.5e-12 (P1) and
1.3e-12 (Q1).

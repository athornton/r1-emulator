# *243 J1(X) AND Y1(X) (SPIREL library)

- Source: `sources/102726230.pdf` ("Elementary Functions"). PDF page 62 is
  the section title, pages 63-64 a back-translation dated 9/8/63 by hand
  (`ORG 00243`; labels Ln are relative addresses, source line n is word
  n-3), pages 65-68 a second back-translation ("PROGRAM 243") with
  CC-relative offsets, and page 69 the octal dump "243 PRINT" (163 words)
  with a decimal printout. Page 69 is a small page holding a 600-ppi
  image; it was rendered at 1200 dpi.
- Formulas and error bounds: pages 16 (x <= 4) and 17 (x >= 4). Page 9
  gives the conventions (x > 0 in T6, J1 to T4, Y1 to T6; uses T4-T7;
  calls x^(1/2), ln x, sin x, cos x).
- File: `spirel-243-j1-y1.oct`, 163 words with relative addresses 1-163.
  Author not given.

## Calling

`TSR *243` with x > 0 in T6. Returns Y1(x) in T6 and J1(x) in T4. Word 1
(`PF RPA L23`) stores the return address in word 23, which is the exit.
T5, T7, R and B5 are also used; words 46, 47, 157, 160 are work cells.

Word 50 is an internal entry (called from word 3): J1(x) in T5, returning
by `TRA @PF` for |x| <= 4, or via word 113 (address planted by
`PF RPA L113`) for x > 4.

It calls `*204` (ln, word 16, x <= 4), `*202` (sqrt, word 103) and `*230`
(word 106) for x > 4, with the same conventions as *241: ln x and sqrt x
in T6 -> T6; *202 also leaves x in T7 (page 9, and word 105 forms
`T7 - 3pi/4` straight after it); *230 leaves sin in T6 and cos in T7
(J1 = (T7 P1 - T6 Q1)/sqrt x at words 107-112, against page 17). T4
must survive *204 and *230, T5 must survive *230.

## How it works

x <= 4 (page 16): J1 = x times 10 terms in x^2 (words 117-130); Y1 =
(2/pi) ln x J1 + (1/x) times 11 terms in x^2 (words 31-43). The division
by x is word 15, `T4 12710 T5,U->T4`: FDV with OP1 = 2, which sign-fills
R before the divide.

x > 4 (page 17): t = 1/x^2; P1 = 11 terms in t (words 131-143), Q1 =
(1/x) times 11 terms (words 144-156); J1, Y1 from sqrt x and sin, cos of
x - 3pi/4 (word 116 = 3pi/4).

Words 161-163 are an error exit. Word 62, reached when |x| > 4, is
`T6 IF(NNZ)TRA @76+PF+CC`: if x is negative it transfers to
(PF) + 76 + CC. Word 161 is `PF RPA L163`, word 162 is
`Z TSR 5052+B1+B2+B3+B4+B5+B6+CC,U->CC` and word 163 a parameter word;
the second back-translation lists all three as OCT. With the PF bit the
target is not word 161 (CC + 76 = word 161 alone would be): in the
emulator x = -5 transfers to an empty word outside the block and halts.
This only matters for x < -4, outside the documented range x > 0; it is
transcribed as printed (the dump has BM 0201 there) and not tested.

## Transcription notes

- As for *241: the words were assembled from the two back-translations,
  which agree, and checked row by row against the octal dump on page 69.
  No digit is uncertain; all three copies agree on every word, and the
  disassembly matches every field of the back-translations.
- Same notation: 10410/10510/10610/10710/16710 are FAD/FSB/FMP/FDV/VDF
  with rounding (OP3 = 1); 12710 is FDV with OP1 = 2; 05550 is
  IF(NNZ)TRA. Word 104, `T6 20001 4`, is a store without the immediate
  bit. Word 105, `-L116`, has IM = 1.
- Constants agree with pages 16-17 to the precision printed, with one
  effect of storage: several constants are stored unnormalised with
  exponent 77 (-0), so their absolute precision is 2^-47 = 7e-15, and
  they are truncated rather than rounded. Word 126, the (x/4)^4
  coefficient of J1 scaled by 1/256, is 0.0026041666665080 against
  0.0026041666665144 from page 16 (0.9 of a unit low). Multiplied by
  4 x 256 at x = 4 this is the largest part of the J1 error for x <= 4
  (5.9e-12 in exact arithmetic, page 16 says 0.02e-12). The three copies
  agree on the word (`...252477`), so it is the program's value.

## Emulator run

With the Python stand-ins, against scipy.special for about 1400 arguments
(18 chosen including 1000, about 300 random in each of (0, 4] and (4, 60], plus a second run of 400 in each of [0.1, 4] and [4, 60]):

| | x <= 4 | x > 4 |
|---|---|---|
| J1 max abs error | 5.0e-12 | 1.1e-12 (2.3e-12 at x = 1000) |
| Y1 max abs error | 5.6e-10 at x = 0.001, where Y1 = -637 (relative 9e-13); 7.0e-12 for x >= 0.1 | 9.0e-13 |

Exact-arithmetic evaluation of the transcribed constants gives 5.9e-12
(J1) and 5.0e-12 (Y1) for x <= 4 and 9e-13 for Y1, x > 4; page 16-17
bounds are 0.02e-12 (J1), 0.5e-12 (Y1), 1.5e-12 (P1), 1.3e-12 (Q1).

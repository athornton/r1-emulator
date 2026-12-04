# *241 J0(X) AND Y0(X) (SPIREL library)

- Source: `sources/102726230.pdf` ("Elementary Functions"). PDF page 48 is
  the section title, pages 49-50 a back-translation dated 9/8/63 by hand
  (`ORG 00241`, `REM BACK-TRANSLATION`; labels Ln are relative addresses,
  source line n is word n-3), pages 51-53 a second back-translation
  ("PROGRAM 241") giving every address as a CC-relative offset, and page 54
  the octal dump "241 PRINT" (153 words, 5 per row, leading zeros
  suppressed) with a decimal printout of the same words below it. Page 54
  is a small page holding a 600-ppi image; it was rendered at 1200 dpi.
- Formulas and error bounds: pages 14 (x <= 4) and 15 (x >= 4). The
  subroutine table on page 9 gives the conventions (argument x > 0 in T6,
  J0 to T4, Y0 to T6; uses T4-T7; calls x^(1/2), ln x, sin x, cos x).
- File: `spirel-241-j0-y0.oct`, 153 words with relative addresses 1-153.
  Author not given.

## Calling

`TSR *241` with x > 0 in T6. Returns Y0(x) in T6 and J0(x) in T4. Word 1
(`PF RPA L22`) stores the return address in word 22 (`TRA @0`), which is
the exit. T5, T7, R and B5 are also used, and words 43, 44, 112, 113 are
work cells.

Word 45 is an internal entry, called by `Z TSR @L45` from word 3: J0(x)
in T5. For |x| <= 4 it returns by `R TRA @PF`; for x > 4 it plants PF in
word 106 and returns there.

It calls:

- `*204` (ln x) at word 15, for x <= 4: x in T6, ln x in T6. T4 (the
  polynomial part of Y0) must survive the call; page 9 lists ln x as using
  T5, T6, T7 only.
- `*202` (x^(1/2)) at word 76, for x > 4: x in T6, sqrt(x) in T6, and x
  in T7. Page 9 gives "x -> T7" in the function column, and the program
  relies on it: word 100 forms `T7 - pi/4` straight after the call.
- `*230` at word 101, for x > 4: argument in T6. The program then uses
  T6 and T7 as sin and cos of the argument: J0 = (T7 P0 - T6 Q0)/sqrt x
  (words 102-105) and Y0 = (T6 P0 + T7 Q0)/sqrt x (words 23-26).
  Comparing with the formulas on page 15 gives sin -> T6 and cos -> T7.
  T4 and T5 must survive the call.

None of these is in the scans; the tests use Python stand-ins.

## How it works

For x <= 4 (pages 14):
J0 = sum of 10 terms in x^2 (words 114-125, Horner from word 114), and
Y0 = (2/pi) ln x J0 + a second 10-term polynomial in x^2 (words 30-41).
The constants are the page 14 coefficients times 4^(-2k).

For x > 4 (page 15): t = 1/x^2 (`|T6| VDF 1.0`), P0 = 11 terms in t
(words 126-140), Q0 = (1/x) times 11 terms in t (words 141-153), both
scaled by 4^(2k). Then the formulas of page 15 with sqrt x from *202
and sin/cos of x - pi/4 from *230. Page 15 writes x^(-1/2) P0; the
constant term of P0 is sqrt(2/pi), so no further factor is needed.

The loops count B5 up from -9 (`SB5 @77766`) or -10 (`@77765`) to 0,
and use `FMP R/T4,B5+1` (aux B5+1) followed by `FAD L+B5`.

## Transcription notes

- The words were assembled from the two back-translations, which agree
  completely, and then checked row by row against the octal dump on page
  54. No digit is uncertain: every order and every constant agrees across
  all three copies. The decimal printout on page 54 also agrees with the
  constants (to its 13 digits; the decimal conversion is off by 1-3 in the
  last digit, e.g. word 30 prints 4.411781711858-17, exactly
  4.4117817118612e-17).
- The 1963 back-translator writes arithmetic orders by number: 10410 FAD,
  10510 FSB, 10610 FMP, 10710 FDV, 16710 VDF, all with OP3 = 1 (round).
  The second back-translation drops the rounding bit in its mnemonics.
  `@` is printed as `a`; `|T6|` (SETU 26) as `IT6I` or `/T6/`;
  `-L111` (word 100) is IM = 1 (negate), which the second back-translation
  prints as `/00010+CC/`. The dump settles each of these.
- Store orders carry the immediate bit (`STO @L43`), except word 77,
  `T6 20001 4` (store T6 in T4), which has none and which the
  back-translator therefore shows by number.
- Constants against the formula sheet: all agree to the precision of the
  printed coefficients, except words 35 and 36 (coefficients of
  (x/4)^10 and (x/4)^6 in Y0, x <= 4): -9.495003120476e-6 and
  5.386026617090e-4 against -9.495003121808e-6 and 5.386026617513e-4 from
  page 14. Both differ in the last 4-5 octal digits, not by a misread
  digit, and the two back-translations, the octal dump and the decimal
  printout all agree on the program's values. They are the program's own
  constants. With them, Y0 near x = 4 is off by 8.5e-11 even in exact
  arithmetic; putting both page 14 values in reduces that to 8e-12.
- Several constants are stored unnormalised with exponent 77 (-0),
  e.g. word 123, as the 1963 program had them.

## Emulator run

Run with Python stand-ins for *202, *204 and *230 (conventions above),
compared with scipy.special for about 1400 arguments
(18 chosen including 1000, about 300 random in each of (0, 4] and (4, 60], plus a second run of 400 in each of [0.1, 4] and [4, 60]):

| | x <= 4 | x > 4 |
|---|---|---|
| J0 max abs error | 4.4e-12 | 1.4e-12 |
| Y0 max abs error | 8.5e-11 (at x = 4) | 1.3e-12 |

Page 14-15 bounds are 0.16e-12 (J0), 0.24e-12 (Y0), 1.5e-12 (P0) and
1.3e-12 (Q0). Evaluated in exact arithmetic, the transcribed constants
give 3.8e-13 for J0 (x <= 4) and 6.7e-13 for J0 (x > 4); the rest of the
emulator's J0 error is R1 rounding (base-256 floating point, so as few as
40 significant bits) in a polynomial whose terms reach 4. The Y0 excess
for x <= 4 comes from words 35-36 (above). At x = 1000 J0 and Y0 are
within 8e-13.

x must be positive. The program does not check; for x <= 0 the result
depends on what *204 (x <= 4) or *202 (x < -4) does.

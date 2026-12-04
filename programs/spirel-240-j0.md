# *240 J0(X) (SPIREL library)

- Source: `sources/102726230.pdf` ("Elementary Functions"). PDF page 42 is
  the section title, pages 43-44 a back-translation dated 9/8/63 (labels
  `Ln` = word n, source line n = word n-3), pages 45-46 a later
  back-translation "PROGRAM 240" numbering words 1-107, page 47 the dump
  "240 PRINT 4273 107 12734" (load address 4273, length 107 octal) in
  octal and in decimal. Formulas with error bounds: pages 14-15. Author
  not given.
- The library directory (page 1) lists 240 as J0; the function table
  (page 9) gives argument T6, result T6, registers T4-T7 and B6, and
  sub-subroutines x^(1/2), sin x, cos x.
- File: `spirel-240-j0.oct`, 107 words with relative addresses 1-107.

## Calling

`TSR *240` with x in T6; J0(x) is returned in T6. T4, T5, T7, R, B5 and
PF are changed. For |x| > 4 it calls `TSR @*202` (square root) and
`TSR @*230` (sine and cosine); they are not transcribed, so the tests use
Python stand-ins:

- *202 SQRT: x in T6, sqrt(x) in T6, x copied to T7 (page 9: "X^1/2,
  argument T6, x >= 0, function T6, x -> T7"). J0 depends on the copy: it
  forms x - pi/4 from T7 right after the call.
- *230 SIN,COS: x in T6, sin x in T6 and cos x in T7. Not stated in the
  tables; it follows from J0 (and J1), which multiply T7 by P and -T6 by
  Q in P cos - Q sin (page 15).

Both return by `TRA @PF`.

For -4 <= x <= 4 the even polynomial works for negative x. For x < -4
the program passes the negative x to *202, so only x >= -4 is usable
(the J0 entry on page 9 gives no range; *202 requires x >= 0).

## How it works

- |x| <= 4 (words 1-11): Horner's rule in x^2 on the ten constants
  50-61 (B5 counts from -9 by `B5+1` in the AUX of the multiply).
  These are page 14's coefficients of (x/4)^2k divided by 16^k.
- |x| > 4 (words 12-42): word 12 stores the return address (PF) into
  the TRA at word 42 (`RPA`). 1/|x| goes to T5 and 1/x^2 to T7; P0 (words
  62-74) and Q0 (75-107) are evaluated by the same loop and saved at 46
  and 47 (Q0 already multiplied by 1/x). Then
  J0 = (P0 cos(x - pi/4) - (Q0/x) sin(x - pi/4)) / sqrt(x)
  (page 15; the constant sqrt(2/pi) is inside P0 and Q0).

## Transcription notes

- The words were read from the dump on page 47 and checked field by field
  against both back-translations; every order agrees with `r1 disasm`.
  Constants 43-107 agree digit for digit in all three listings (pages 43-44,
  46, 47).
- Constants were checked against page 14-15's decimal coefficients scaled
  by 16^k: all agree to the precision printed (1e-14 to 1e-9 relative,
  limited by the number of digits on the page). Word 45 is pi/4 to 6e-14.
  The decimal printout on page 47 is too blurred to settle digits; where
  my reading of it disagreed with the octal (words 52, 53, 55, 57, 63, 64,
  70-77, 101-107) the octal value agrees with page 14-15 and the
  disagreement is my misreading of the decimal (9/3/5/0 shapes).
- The ops are written as raw octal in the source (`10510`, `10610`,
  `10410`, `16710`, `10710`): FSB, FMP, FAD, VDF, FDV with OP3 = 1
  (rounding).
- Word 33, `T6 20001 4`, is a raw octal order in the source and has no
  immediate bit (digit 10 of the dump is a faint 0; J1's identical order
  is plainly `62000100000000004`). Stored to address 4, i.e. T4.
- `TSR` to *202 and *230 is `@*` (IM 4, indirect): `00 40000 00 4400 00202`.
- Word 34 FAD has IM = 1 (negated operand), `-L45` in the 1963 listing;
  the later printout shows it as `/00010+CC/`.

## Emulator run

With the stand-ins above, against mpmath `besselj(0, x)`:

| range | points | worst abs error |
|---|---|---|
| 0..4 | 201 | 3.5e-12 (x = 3.52) |
| -4..0 | 100 | 3.5e-12 |
| 4..50 | 400 | 1.3e-12 |
| 50..10000 | 100 random | 9.8e-12 |

Page 14 gives |e|max = 0.16e-12 for the approximation itself; evaluating
the transcribed polynomial in exact arithmetic gives 3.8e-13. The rest
is the machine's arithmetic: intermediate terms near 3 have base-256
exponents and an absolute resolution of about 2e-12. Page 15 gives
1.5e-12 for P0, 1.3e-12 for Q0.

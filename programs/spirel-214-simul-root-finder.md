# *214 SIMULTANEOUS ROOT FINDER (SPIREL library)

- Source: `sources/102726230.pdf` ("Elementary Functions"). PDF page 26 is
  the section title; pages 27-28 a back-translation dated 9/8/63 (labels
  `L<n>` are relative octal addresses); pages 29-30 a second
  back-translation ("PROGRAM 214") with CC-relative addresses and opcode
  numbers; page 31 the octal dump "214 PRINT" (`3142  105 12734`: 105
  words) and the same words as decimals. No description page. Author not
  given.
- File: `spirel-214-simul-root-finder.oct`, 105 (octal) = 69 words,
  relative addresses 1-105.

## Calling

Same scheme as *213 (see `spirel-213-root-finder.md`):

```
      TSR  *214          first guess x in T6, y in T7
      ...                code: x in T6, y in T7 -> f(x,y) in T6, g(x,y) in T7
      TSR  @PF           back to *214
      ...                *214 exits here: x in T6, y in T7
```

Words 3 and 4 plant the caller's PF (the start of the function code) in
the `TSR @Z` orders at words 17 and 31; word 10 (`TSR @PF+Z`) makes the
first call; word 11 plants the PF left by the function's `TSR @PF` in
the exit order at word 64.

On exit: T6 = x, T7 = y, T4 and T5 the last corrections H, K (not yet
added to x, y). The function may use T4, T5, U, R, S.

## How it works

Newton's method with a difference-quotient Jacobian. X, Y := guess;
H, K := 0.01; F, G := f, g at (X, Y). Repeat:

1. X := X + H; evaluate; A := f1 - F, C := g1 - G; F, G := f1, g1.
2. Y := Y + K; evaluate; B := f2 - F, D := g2 - G.
3. DET := AD - BC; if DET = 0 exit (word 101: T4..T7 := H, K, X, Y).
4. H := H (g2 B - f2 D)/DET, K := K (f2 C - g2 A)/DET (the Newton step
   for the last point, with the Jacobian columns A/H, C/H and B/K, D/K);
   F, G := f2, g2.
5. Exit if |H/X| < 2^-33 and |K/Y| < 2^-33, else repeat (the step is
   added to X, Y at the top of the loop).

There is no iteration limit.

## Transcription notes

- Every word was read from the octal dump (page 31, 600 dpi) and checked
  with `r1 disasm` against both back-translations; every CC-relative
  address lands on the labelled word of pages 27-28.
- Word 5: page 29 prints `T7 10600 00060+CC` (T7 FMP L66), but page 27
  has `CLA L66` and the dump has `01 21700 00 0001 00060` (CLA), whose
  decimal value on page 31 (+1430000000596+02) is also that of a CLA
  with this address. Transcribed as CLA. With FMP, H and K would start at
  0.01 x, which is zero for x = 0.
- Words 57 and 62 `|T4| FDV |6|`, `|T5| FDV |7|` carry IM = 2 (absolute),
  printed on page 30 as `-00006`, `-00007`.
- Word 60 `IF(NNZ)SKP L67` (`06550`): SKP forms U - (L67) first, so it
  skips the `TRA L14` when |H/X| - 2^-33 is negative and nonzero.
- Constants 0.01 and 2^-33 as in *213. All 69 words agree with the
  decimal printout on page 31.
- No digits were uncertain.

## Emulator run

Functions written as inline R1 code (see `tests/library_test.py`):

- x^2 + y^2 - 4 = 0, x - y = 0 from (1, 1), (3, 2), (-1, -2), (0.5, 0.7):
  (±sqrt 2, ±sqrt 2) to a relative error of at most 2e-11.
- xy - 2 = 0, x + y - 3 = 0 from (0.5, 2.5), (2.5, 0.5), (1.2, 1.9):
  (1, 2) or (2, 1) to within 1e-10.

The returned point is the one before the last correction, so its error
is about the tolerance, 2^-33.

# *213 ROOT FINDER (SPIREL library)

- Source: `sources/102726230.pdf` ("Elementary Functions"). PDF page 22 is
  the section title "213 Root Finder"; page 23 a back-translation dated
  9/8/63 (labels `L<n>` are relative octal addresses); page 24 a second
  back-translation ("PROGRAM 213") with CC-relative addresses and opcode
  numbers, annotated by hand ("EXIT" at word 24, arrows from the RPA
  orders to the words they patch); page 25 the octal dump "213 PRINT"
  (`3105  35 12734`: 35 words) and the same words printed as decimals.
  There is no description page. Author not given.
- A different program, Fourier waveform synthesis, also carries the
  number 213 later in the PDF.
- File: `spirel-213-root-finder.oct`, 35 (octal) = 29 words, relative
  addresses 1-35.

## Calling

Worked out from the code (there is no write-up):

```
      TSR  *213          first guess x0 in T7
      ...                code for f: x in T7, f(x) -> T6
      TSR  @PF           back to *213
      ...                *213 exits here: root in T7
```

*213 calls the code after its own `TSR` (word 5, `TSR @PF+Z`, and word 12,
whose address word 2 sets to the caller's PF). The function code returns
with `TSR @PF`, which goes back into *213 and leaves PF pointing at the
word after that `TSR`; word 6 (`PF RPA L24`) plants that address in the
exit order at word 24. So the function is written inline after the call,
and the root finder exits to the word after the function's `TSR @PF`.

On exit: T7 = root x, T5 = the last correction (or the step, on the
other exit), T6 = f at the point before the last correction, U the
convergence test. The function may use T4-T6 and U, R, S freely; it must
leave PF as `TSR @PF` sets it (that is, end with `TSR @PF`).

## How it works

Secant method. X := x0, H := 0.01 (word 26), F := f(X). Then repeat:
X := X + H; f1 := f(X); if f1 = F exit (word 33: T5 := H, T7 := X);
H := -f1 H / (f1 - F); F := f1; X := X + H; exit if |H/X| < 2^-33
(word 27, about 1.16e-10), else repeat. `IF(NNZ)TRA` (`05550`) transfers
on U negative and nonzero. There is no iteration limit.

## Transcription notes

- The three listings agree word for word. Each word was read from the
  octal dump (page 25, rendered at 600 dpi) and checked field by field
  against both back-translations with `r1 disasm`; every CC-relative
  address lands on the labelled word of page 23.
- Store orders carry the immediate bit (`4001`), as in the 1965 listings.
- Word 22 `|T5| FDV |7|` is `25 10700 00 2000 00007`: IM = 2 (absolute)
  gives the `|7|`; page 24 prints the address as `-00007`.
- Word 35 `TRA @*L24` (`4401`, hand note "= TRA @*CC-10") transfers through
  word 24, i.e. to the planted exit address.
- Constants: word 26 = 0.01 (hand note "= .01" on page 23), word 27 =
  2^-33 = 1.164153218269e-10. All 29 words, converted to floating values
  by `float_value`, agree with the decimal printout on page 25 to its 13
  printed digits (to within a unit or so of the last digit).
- No digits were uncertain.

## Emulator run

Test functions written as small inline R1 programs (FMP/FSB/FAD with
constants in memory), see `tests/library_test.py`:

- x^2 - c for c = 2 (from 1, 3 and -1), 10, 1e6, 0.25: root to a relative
  error of at most 5e-13 (sqrt(0.25) exact).
- x^3 - x - 1 from 1: 1.3247179572445, error 2e-13.
- x - 3 from 0.5: exactly 3; x from 1: exactly 0 (leaves by the f1 = F
  exit).

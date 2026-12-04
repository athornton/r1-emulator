# *237 LOG BASE 2 (SPIREL library)

- Source: `sources/102726230.pdf` ("Elementary Functions"). PDF page 39 is
  the section title "237 Log base 2"; pages 40 and 41 are two printings of
  the same assembler listing (7/14/65 12.59, `REM LOG BASE 2`). Author not
  given.
- **No octal listing survives.** `spirel-237-log2.ap1` is the source, and
  the program is assembled from it with `r1 asm` (`r1_emulator.asm`). There
  is no `.oct` file for it.

## Calling

`TSR *237` with x in T6; log2 x is returned in T6 by `TRA @PF`. T7, R, B5
and the mantissa overflow light are used. For x <= 0 the first order
returns at once, with T6 unchanged. There are no calls to other programs.

## How it works

1. `CRL @d15` moves the top 15 bits of x (exponent, sign and 8 mantissa
   bits) into the low end of R, and `R→B5` keeps them. `B5 DMR @d9` leaves
   the exponent e alone in U, and `DML @3` makes it 8e, the power of 2 of
   the base-256 exponent. `U→R` before the `DML` gives R the sign of U, so a
   negative e shifts in ones.
2. `T6 BEU @Z` puts the mantissa of x in U as a fixed-point fraction, and
   `CC+1` skips the next order, so the first one obeyed is
   `ACC,ERM @X`. X is the address 77775, i.e. -2, so this goes back two
   orders and enters repeat mode on `IF(MOV)SKP -U,B5-1`. Each repetition
   forms U - (-U) = 2U and counts B5 down, until the doubling overflows the
   mantissa and the skip ends repeat mode. This normalises the mantissa a
   bit at a time and counts the bits.
3. `-S BEU C7` takes back the last value before the overflow, m in
   [1/2, 1), as a float. With z = (m - sqrt(1/2)) / (m + sqrt(1/2)),
   log2 m = -1/2 + z (C2 + C3 z^2 + C4 z^4 + C5 z^6 + C6 z^8), the series
   for log2((1+z)/(1-z)) with fitted coefficients. C7 is sqrt(1/2) to the
   last bit and C2 is 2/ln 2 to 7e-11; C3-C6 depart more and more from the
   series terms 2/(3 ln 2), 2/(5 ln 2), ... (C6 is 0.343, not 0.321), as
   fitted coefficients do.
4. `B5 BEU C2` turns the count n = 8e - (doublings - 1) into a float by
   giving it exponent 01, and `DML @47` (39 places) scales it up to n.
   Adding log2 m gives the result.

## Transcription notes

- The two printings agree on every legible character. The doubtful ones
  were settled from both: line 5 is `CRL @d15,R→B5` (the B is faint in
  both), line 7 is `DML @3,U→B5`, and C4 has a 6 in its seventh digit
  (page 40 prints it like an o).
- `@X` is the special register name X used as a number (77775), not an
  external reference.
- The assembled program is 34 words: 27 orders, C7-C2, and the literal 0.5
  after END, as in *236.

## What a correct machine does

log2 x to within 5e-12 (absolute) for x from 1e-35 to 1e35, and log2 1 =
1.8e-12 rather than 0. `tests/library_test.py` checks 49 arguments and
that x <= 0 is returned unchanged.

# *225 HISTO (SPIREL library)

- Source: `sources/102726235.pdf`. PDF page 149 is the section title,
  page 150 the description (Gary Sitton, March 1964), page 151 the
  assembler listing (9/16/64 9.33, `REM COMPUTE HISTOGRAM OF *B1, SB2 =
  NUMBER OF POINTS, SB3 = CODEWORD ADDRESS OF HISTOGRAM VECTOR....`),
  page 152 the octal ("PROGRAM 225") with its symbol table. The ORG
  field prints the 2 in the printer's odd glyph (it can look like 235);
  the octal page ("PROGRAM 225") and the description give 225.
- File: `spirel-225-histogram.oct`, 41 words with relative addresses
  1-51 (octal). The description's "47 octal" is the length without the
  two-word literal pool.
- The number *225 is also used by an unrelated routine in
  `sources/102726230.pdf`; the slug keeps the files apart.

## Calling

B1 = codeword address of a floating point vector, B2 = number of bins
(an integer in the B register), B3 = codeword address for the
histogram; then `TSR *225`. The histogram is a new standard
(B1-modified) vector of B2 floating point counts. B1-B5, PF and T4-T7
are saved by *136/*137; SL is pushed and restored. It uses *126 (see
below), *136 and *137.

## The call to *126 XCWD

As in *227: `B2 LDR CODEWD`, `LRS @15`, `R BAU @B3, U→T7` form the
control word `nnnnn 0220 0000 fffff` with N = (B2) and F = (B3): create
a zero-filled standard vector of N words labelled at F (SPIREL IV.4,
Read, y = 2). The tests use the same Python stand-in as for *227.

## How it works

1. SCAN runs down the vector keeping the maximum in T4 and the
   minimum in T5 (floating compares).
2. T7 = B2 / (max - min) × 1.9999999999: `-B2 CPL` makes B2 a number
   with mantissa B2 (value B2 × 2^-47), `FMP TWO47` scales it to the
   floating value B2, `FDV T7` divides by the range.
3. For each element x: `-T5 FAD x` gives x - min, `FMP T7`, then
   `FAD+40` with EXP06 (a zero with exponent 6) converts to a fixed
   integer in units of 2, so the bin index is
   floor((x - min) × B2 / range × 0.99999999995). `T4 FAD→ B3+B2` adds
   1.0 to that element of the output.

The factor 1.9999999999 (not 2) keeps x = max in the last bin. A
consequence is that a value exactly on a bin boundary goes to the lower
bin: the bins are (lo + kw, lo + (k+1)w], with the first also closed on
the left. With 0, 1, ..., 10 and 5 bins the counts are 3, 2, 2, 2, 2.
The counts are floating point numbers.

## Transcription notes

- Source line n (octal) assembles to word n-6 (lines 7-55; line 56 is
  END). Words 50-51 are the literal pool: d1.9999999999
  (`01 00177 77 7777 77711`) and d1.0. The OCT constants CODEWD, TWO47
  (= 2^47) and EXP06 agree with the source.
- All words agree with the source through `r1 disasm` (10440 is
  `FAD+40`, 50100 is CPL). Symbol table: CODEWD 45, SCAN 17, TWO47 46,
  literals 50 and 51, EXP06 47, HISTO 35; every CC-relative target
  matches.
- No digit was uncertain.

## Emulator run

The scratch tests run 54 cases: 0..10 into 5 bins, -10..10 into 4,
0..99 into 10, [1.5, 2.5, 2.5, 3.0, 7.25] into 3 ([4, 0, 1]) and random
normal data (5-62 points, 1-12 bins). Every histogram equals the count
computed in Python with the right-closed rule above; B1-B6 and T4-T6
come back unchanged.

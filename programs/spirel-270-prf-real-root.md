# *270 PRF, nearest real root of a real polynomial (SPIREL library)

- Source: `sources/102726230.pdf` ("Elementary Functions"). PDF page 185 is
  the description ("PRF (*270)", Gary Sitton, May 26, 1964), pages 186-188
  the assembler source (5/22/65 12.43, `REM THIRD ORDER INTERPOLATION ROOT
  FINDER PLUS CORRECTIONS FOR MAXIMA OR MINIMA`), pages 189-191 the octal
  ("PROGRAM 270") with its symbol table.
- File: `spirel-270-prf-real-root.oct`, 116 words with relative addresses
  1-164 (octal). The description gives the length as 164 octal
  (handwritten over a typed value).

## Calling (page 185)

`TSR *270` with:

- (B1) = codeword address of the coefficient vector: a standard SPIREL
  vector holding the coefficients in **descending** order (a_n first). The
  program reads the length, address and base index from the codeword, so
  any base index works; tests use `Spirel.vector` (index 1, B1).
- T6 = first guess.
- T7 = maximum error in evaluating p. If T7 is zero, 1e-12 is used
  (EPSLON).

The root is returned in T7. All other fast registers (T4-T6, B1-B5, PF)
are saved by *136 SAVE (`-Z TRA *136,U->R`, i.e. all nine) and restored by
*137 UNSAVE; the exit is `T6 TRA *137,U->T7` (the AUX copies the root into
T7, which SAVE does not touch) followed by `PF ILF @6000,U->CC`, the
return through PF. *136 and *137 are the Python stand-ins in
`r1_emulator.spirel`; no other programs are called.

## How it works

Each iteration (at most 100, counted in B4) evaluates p, p' and p'' at x
by Horner's rule (LOOP0, LOOP1, LOOP2; the multipliers k come from
DEGREE = n converted to floating point and stepped down by T5 = 1.0) and
stops when |p(x)| <= the error bound. Otherwise it takes a third-order
(Chebyshev) step

    x <- x - p/p' - p'' p^2 / (2 p'^3)

(EVAL: `(p + p''(p/p')^2/2) / -p'`). For the cases checked the iterates
agree with that formula computed in Python to about 1e-10. If |p'| is
below DTEST = 1e-6 (a double root or an extremum) the step is CREP:
-sign(p p') |p| shifted right 3 bits by DMR (about |p|/8), in the
direction Newton would go. After 10 iterations without
convergence (B4 <= 90) the program looks for sign changes in p and p'
between the last iterates (SYD = exclusive or of the signs) and either
bisects between the last two x (HALVE) or extrapolates by X1 - X2 (words
54-57). After 100 iterations it returns the last x.

## Transcription notes

- Grouped octal, like *236. Source line n (octal) assembles to word n-7
  (line 10 = word 1). Word 164 is the literal pool: 1.0 for `LT5 d1.0`.
- Every word disassembles to its source line (register, op, modifiers,
  AUX), and every CC-relative address lands on the label the source names
  (checked against the symbol table on page 189, e.g. NEXT = 17, LOOP1 =
  33, NOFIX = 60, NOTEST = 140, EXIT = 147, X2 = 163). Immediate constants:
  d15 = 17, d100 = 144, d90 = 132.
- Constants: EPSLON (word 151) and DTEST (152) agree bit for bit with
  1e-12 and 1e-6 converted by `float_word`, and TWO47 (153) with its OCT
  line `062000000000000000` (2^47). The source reads `DEC 0.000000000001`;
  the description agrees (1 x 10^-12).
- Digits that looked uncertain: the `2`s in `45062` (LLS) and the `0`s
  that print like `9`s. All were settled by the disassembly agreeing with
  the source mnemonics and by the CC-relative targets.
- The description's "B1 = codeword address, T6 = first guess, T7 = maximum
  error, root in T7" all hold in the code.

## Emulator run

`tests/library_test.py` runs 13 polynomials of degree 2-6 (including ones
with complex roots) from guesses near a root: each returns that root to
1e-10 and leaves the saved registers and B6 as they were. A run with T7 =
1e-4 stops early with |p(x)| <= 1e-4.

Over 300 random polynomials of degree 2-7 (distinct real roots in -5..5,
guess within 20% of the gap to the nearest other root, T7 = 1e-10 x the sum
of the absolute terms) 295 returned the intended root (worst relative error
1.2e-8). The other 5 are failures of the method that the description warns
about (a first guess near a maximum or minimum): the first Chebyshev step
overshoots, and the plain Python iteration overshoots the same way.

Limitations of the original program, not of the transcription:

- **Degree 1 does not work.** LOOP1 (p') tests at the bottom, so it runs at
  least once and gives p' = a1 x instead of a1 for a linear polynomial. For
  degree >= 2 the loop count is right.
- With T7 = 0 the bound 1e-12 is absolute. For polynomials with large
  coefficients |p| never gets that small in 47-bit arithmetic: the
  program runs all 100 iterations, and the after-10 corrections can then
  move x away from a root it had found (e.g. 4.71665 instead of 4.717). The
  description says T7 "should be sufficiently large as not to challenge the
  accuracy of the machine".
- "Nearest" root is not guaranteed: from a guess near an extremum the
  third-order step can jump to another root.

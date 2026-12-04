# *236 2 TO THE X (SPIREL library)

- Source: `sources/102726230.pdf` ("Elementary Functions"). PDF page 36 is
  the section title "236 2^x", page 37 the assembler listing (7/14/65
  12.57, `REM 2 TO THE X`), page 38 the octal ("PROGRAM 236") with its
  symbol table. Author not given.
- The library directory (page 1) and the load list (pages 3-6) call it
  PWR->2. Sitton's table on page 21 lists a different *236 (the normal
  integral); the program here is the 1965 2^x.
- File: `spirel-236-two-to-x.oct`, 47 words with relative addresses 1-47.

## Calling

`TSR *236` with x in T6; 2^x is returned in T6 by `TRA @PF`. T5, T7 and
B5 are used. There are no calls to other programs.

The program is relocatable: every internal address is CC-relative (BM
`0001`), and the octal page numbers the words from 1.
`r1_emulator.spirel.Spirel.load` puts word 1 at the start of a block and
makes the codeword at 236.

## How it works

x is split into an integer and a fraction f. f is reduced to
g = f - 0.25 or f - 0.75 (B5 = 0 or -1), and 2^g is formed by a continued
fraction with constants C8-C4, then multiplied by C1 = 2^(1/4) or
C2 = 2^(3/4). The integer part goes into the exponent with `DML`
(base-256 exponents, so the integer is split into a shift and an exponent
step).

## Transcription notes

- Source line n (octal) assembles to word n-3. Words 1-32 are the 26
  orders. Word 33 (EXP77) is `77 TRA @PF`, used as a constant, and word 34
  (EXP06) is an OCT. C8-C1 are words 35-44. Words 45-47 are the literal
  pool the assembler placed after END: 0.5, 0.25 and 1.0.
- Store orders carry the immediate bit even where the source has none
  (`STO T6,B5-1` is `20001 65 4000 00006`), as in other listings of this
  assembler.
- Two digits were hard to read (2 or 3). Each was settled by the result:
  - C3 (word 42), digit 5: read as 3. With 3, C4 = C3 x sqrt 2 exactly,
    which the two branches need. With 2 the result is wrong by up to 4e-5.
  - C8 (word 35), digit 5: read as 2. With 3 the error is 3e-5.
- The constants agree digit for digit with the OCT lines of the source
  listing.

## Emulator run

`tests/library_test.py` calls the program for 51 arguments in -60..60.
The result agrees with 2^x to a relative error of about 2e-12.

For x = 0.25, 1.25, ... the reduced argument is exactly zero (an
"approximate zero" with mantissa minus zero, BMO XI-6), and `VDF C8`
divides by it. The continued fraction only works if that quotient is
huge. The emulator therefore gives the largest quotient for a floating
divide by a zero mantissa (INFERRED, `docs/isa.md`). Before this rule,
2^0.25 came out as 2.3988.

# *225 PEVAL, polynomial evaluation (SPIREL library)

- Source: `sources/102726230.pdf` ("Elementary Functions"). PDF pages
  126-128 are the overview of the polynomial routines (*220-*227), page 150
  the flow chart ("*225, PEVAL"), page 151 the assembler source (`225 ORG`,
  no date or author), page 152 the octal ("PROGRAM 225") with its symbol
  table (PEVAL = 1, OPND = 11).
- File: `spirel-225-peval.oct`, 13 words with relative addresses 1-15
  (octal). The overview gives "STORAGE 15" (octal).

## Calling

`TSR *225` with (B1) = the codeword address of the polynomial and x in T7.
P(x) is returned in T7 by `TRA @PF,U->T4`. B1, T4 and the polynomial are
unchanged (T4 is pushed on the B6-list and popped again). No other programs
are called (overview p128: "Registers, subroutines used: None").

### Polynomial format (pages 126-127)

C0 + C1 x + ... + Cn x^n is a "77777 base vector" with codeword

    C:  n+1 | 7777 | B1 | F

that is, length n+1, base index 7777 (minus zero, so f = F), B1 modifier,
and F = the address of C0. C0 is the first word of the block and Cn the
last; Cn is reached by setting (B1) = n and addressing `*C`. The overview
asks for a non-zero high-order coefficient for all routines except PADD; PEVAL
itself does not care. In the emulator:
`codeword(n + 1, F, index=0o7777, modifiers=("B1",))`.

## How it works

Horner's rule, from Cn down:

1. Push T4 (`T4 STO B6,B6+1`).
2. `B1 RPA OPND` plants the codeword address in the address field of word
   11 (OPND, `FAD *(Z),U->T7`): the routine modifies itself.
3. `CLA B1` fetches the codeword; `CRL d15,R->B1` rotates the length
   n+1 into the low bits and puts it in B1; `T7 STO T4,B1-1` copies x to T4
   and makes B1 = n.
4. `CLA *OPND,U->T7`: indirect through OPND and the codeword (B1-modified)
   gives Cn.
5. Loop: `B1 IF(NEG)TRA CC+3,B1-1` (NEG here is the compound "sign or zero",
   op 01510, i.e. the flow chart's "B1 <= 0"; the test is on B1 before the
   AUX decrement); `T7 FMP T4`; `FAD *OPND` (C at the new B1),
   `U->T7`; `TRA CC-4`.
6. `CLA OPND,U->B1` restores B1 from OPND's address field, `CLA B6-1,B6-1`
   pops the saved T4 and `TRA PF,U->T4` returns.

## Transcription notes

- The octal page of this listing prints each word as one string of 18
  digits with leading zeros dropped (e.g. `42000126410000000` is
  `04 20001 26 4100 00000`), unlike the grouped format of *236. A third
  column (1 for labelled words, 2 for words that refer to OPND) and the
  name OPND are printed beside some words; they are not part of the word.
- Source line n (octal) assembles to word n-2.
- Every word disassembles to its source line (register, op, modifiers,
  AUX). CC-relative addresses all land on OPND (words 2, 6, 13) or on the
  loop (words 7, 12).
- No digit was in doubt. The `0`s on this page print with a gap and look
  like `9`s at first sight; every such digit is a zero by field position
  (the 18-digit count and the disassembly).

## Emulator run

The test calls PEVAL for degrees 0 to 8 with random coefficients and four
x each (36 cases): the result agrees with the polynomial evaluated in
Python to 1e-11 of the sum of the absolute terms (worst seen 4.9e-12 over
216 cases), and B1, T4 and B6 come back unchanged.

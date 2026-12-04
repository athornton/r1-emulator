# IDV: integer divide test with alternating signs in numerator

- Typed source coding sheet only, PDF page 72. No listing, no date, no
  author. **The octal is hand-assembled**, not read from a listing.
- File: `integer-divide-test.oct`, 13 words, 30-44 (origin assumed).

## Purpose

From the sheet: "Integer divide test, with alternating signs in numerator.
Test count in B1, and error count in B2. HTR to repeat test with same
operands if an error is detected." T4/T5 = T6 + T7/T5. Initially
(T5) = 12345; after the nth test (T4) = (−1)^n (123 + n×456), n = 0 on the
first test.

Each test: `T4 IDV T5, R→T7` (quotient U, remainder T7), `AB1 1, U→T6`,
`MPY T5`, `R ADD T7`, `SUB T4`. If zero it goes to NEXT, else
`HTR TEST,B2+1` (halts; CONTINUE repeats the same test, B2 counts
errors). NEXT makes T4 = −(T4 + 456) if T4 ≥ 0, else −(T4 − 456), and
goes back to TEST.

## Loading and running

- Start at START (30 as transcribed). Enter 123 in T4 first: the program
  never loads T4.
- No switches, no I/O. Runs until an error (HTR at 40, CC=41) or for ever.

## What a correct machine does

Loops for ever with B2 = 0 and B1 counting tests (it wraps at 77777).
Never halts unless a divide/multiply/add disagrees.

## Hand-assembly assumptions (also in the .oct header)

- "ORG 11,30" is not a form the AP1 manual (AL68) describes; the
  transcription assumes origin 30. If 11, every address and the M of
  words 37, 40, 44 move by −17.
- `a12345` and `a456` assembled as octal literals (immediate, `4000`), as
  numbers are octal in the other listings. If decimal: 30071 and 710.
- `Z SB1 Z,U→B2` assembled like the float test's `Z SB1 0,U→B2`
  (`00 40001 42 4000 00000`). `CC+1` in field 4 is `4001 00001`
  (target = address + 2) and in AUX is 20. `-U` SETU is 11. IF(POS) is
  test code 00110 (AL68), so IF(POS)TRA is 01110.
- The crossed-out second operand on the NEXT line (probably "B1+1") is
  ignored.

## Checks done

- Disassembly matches the source line by line.
- CC-relative word 41 (`4001 00001`) goes to 43 (`ADD a456`), skipping the
  SUB for T4 ≥ 0, as the formula needs; the SUB's AUX CC+1 skips the ADD.
- Run in the emulator from a script (T4 = 123 set first, start 30):
  200000 steps, B1 = 53316, B2 = 0, no halt. The first quotients are 0 and
  −0 with remainders 123, −456−123, ... as the formula says.

## Unreadable

Nothing on the sheet; uncertainty is only in the assumptions above. No
output is recorded, so there is no `.expected.txt`.

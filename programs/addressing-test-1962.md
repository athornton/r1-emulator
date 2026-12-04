# TEST ADDRESSING / JANE: memory addressing test

- Assembler listing, dated 4/20/62 in pencil. Source on PDF page 54 (with a
  handwritten note on the error type-out); symbol table, octal by source
  line, and a relative octal dump of the block on page 55. "JANE" is in the
  REM title; no other author given.
- File: `addressing-test-1962.oct`, 23 words, 10-36. 36 is the start word.

## Purpose

Stores each address into itself and reads it back, over 100-20000, first
upwards and then downwards:

- 10-13 STORE UPWARDS: for B1 = 100 to 20000, `B1 STO B1` (store B1 at
  address B1).
- 14-20 CHECK UPWARD STORAGE: for B1 = 100 to 20000, `IF(ZER)SKP B1`
  compares (B1) with B1; on a difference `TSR TYPE`.
- 21-24 STORE DOWNWARDS and 25-31 CHECK DOWNWARDS STORAGE: the same from
  20000 down to 100.
- 32: `HTR START`.
- 33-35 TYPE: types the error address and contents (`LUL d39`, `BAU B1,U->S`,
  `PF TYP S,U->CC`) and returns through PF.

The loops use CC-relative transfers (`TRA CC-3`, `TRA CC-4`).

## Loading and running

Self-loading, ORG 10: CLEAR and LOAD; the final word `TRA 10` starts it.
Needs the typewriter (only on error). No switches.

## What a correct machine does

Runs both passes and halts at 32 (`HTR START`); CONTINUE runs it again.
Nothing is typed. Handwritten note: an error types `A 00000000 B`, where A
(5 triads) is the address of the improper store and B (5 triads) = (A).

The emulator does this: `uv run r1 run programs/addressing-test-1962.oct`
halts at the HTR at 32 with nothing typed.

## Cross-checks

- Every word agrees with its source line; START = 10 and TYPE = 33 match
  the symbol table.
- CC-relative targets: 13 -> 11, 20 -> 15, 24 -> 22, 31 -> 26, the first
  order of each loop body.
- The relative dump at the foot of page 55 (5 words a line, right-hand
  column cut off by the scan) agrees with every word it shows.

## Uncertain readings

None.

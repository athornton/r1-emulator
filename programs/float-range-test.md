# FLOAT: floating point test through full range

- Typed source coding sheet with pencil notes, PDF page 66; assembler
  listing, symbol table and self-loading tape image, PDF page 71. No date,
  no author; "Marty's variation" is pencilled on page 71.
- Page 71 is NOT program output: "ERROR IN SETU, LINE NO 22" and the REM
  text are the assembler's listing. The SETU error is probably the stray
  "10" in the register column of the empty REM line under "BEGINNING OF
  TEST LOOP"; it does not affect any word.
- File: `float-range-test.oct`, 23 words, 14-42.

## Purpose

Checks FDV, FMP, FAD and FSB against each other over the whole exponent
range. T5 = 100.0, T4 starts at 10.0. Each test (TEST, 23):

1. `T4 FDV T5, R→T7`: Q = T4/T5, remainder to T7.
2. `AB1 1, U→T6`: B1 counts tests; T6 = Q.
3. `T5 FMP T6, U→T6`: T6 = T5×Q (high part); R = low part.
4. `R FAD T7`, `FMP TM47` (2^-47), `FAD T6`, `FSB T4`: forms
   T5×Q + (Rlow + remainder)×2^-47 − T4.
5. `IF(ZER)TRA NEXT`; otherwise `TRA TEST` (pencil correction; the listing
   has `HTR TEST`, which would halt at 33 with the failing values in place).

NEXT (34) does `T4 FMP -FACTOR, U→T4` (FACTOR = 1.05) and `TRA TEST,B3+1`,
so T4 = 10 × (−1.05)^n and B3 counts cycles.

The ×2^-47 step means the program expects the FMP low part in R and the
FDV remainder both to be 47-bit extensions of a number whose exponent is
that of the high part (about the exponent of T4), so their float value is
2^47 times too big.

## Loading and running

Self-loading, ORG 14. The last tape word is word 42, `HTR 15`: after LOAD
the machine halts; CONTINUE starts at 15. Setup: SB3 0, B1 = B2 = 0,
MLN 10000 (ML3, trap enable), TLN 4 (TL13, trap on EOV), T5 = 100.0,
T4 = 10.0. No switches; no I/O in the listed version.

## What a correct machine does

Loops silently. When T4 passes the top of the exponent range (256^31) the
NEXT multiply sets EOV, the TL13 trap goes to 14, and `HTR 15` halts. That
should be after about 3477 tests: 10×1.05^n reaches 256^31 at n = 3476.07,
so B1 ≈ 6625 and B3 ≈ 6624 (octal) at the halt. (Computed, not recorded in
the notes.) A failed test re-runs the same test for ever with B1 counting
(TRA version), or halts at 33 (original HTR version).

## Corrections

- 33: `01 01000 00 4000 00023` (TRA TEST), from the pencil "TRA" on the
  source and "01-01000-00-4000-00023" beside the listing word; the listing
  has `01 00000 00 4000 00023` (HTR TEST).

## Checks done

- All 23 words disassemble to the source operations (FDV, AB1, FMP, FAD,
  FMP, FAD, FSB, IF(ZER)TRA, TRA, FMP -FACTOR, TRA ...,B3+1) with the
  stated registers and AUX.
- Listing words compared digit by digit with the tape image at the foot of
  page 71: identical.
- Symbol table: DNEOM 37, DNUM 40, TEST 23, TM47 41, NEXT 34, FACTOR 36.
  All agree with positions and M fields.
- Constants agree with the pencilled decodes on page 66 and with exact
  conversion: 1.05 → 01 00103 14 6314 63146 (truncated), 100.0 →
  01 14400 ..., 10.0 → 01 01200 ..., TM47 = 72 00200 ... = 2^-47.

## Emulator run

`uv run r1 run programs/float-range-test.oct` halts at once at the start
word HTR 15 (CC=2), as expected. With `--start 15` every test passes:
B1 = B3 + 1 throughout. In cycle 3366 (B3 = 6446 octal), the first with
T4's exponent at 31, `R FAD T7` overflows: both low parts carry T4's
exponent and their sum is over 1. The EOV trap goes to 14 and then to 15,
which starts the test again. This is earlier than the 3476 cycles that
the exponent range alone would allow, and it is what the hardware would
do too if R and the remainder have the high part's exponent.

Earlier the emulator gave the FDV remainder the quotient's exponent and
lost bits in the |U| ≥ |S| case, so the first test never passed. It now
gives the remainder the dividend's exponent (`docs/isa.md`, open question
4), inferred from this program.
`tests/programs_test.py::test_float_range_test_passes` checks the run.

## Pencil notes

- Page 66: "Paper tape for TYPE order (60700) in loc 42 should be
  changed for [easier?] use."
- Page 66, beside FDV/FMP: "1/10 in U" and `0103177777540000 0` (an
  observed or expected register value, digits as best read; meaning
  unclear).
- Page 66, line 15 (`SB3 0`): illegible pencil over the line, roughly
  "Z SB3→ IF(EOV)TRA ..., U→B3". The listing word is used.
- Page 71, "MARTY'S VARIATION:" replaces 42 onward with
  `42 01-60700-00-0000-00001` (TYP U), `43 45-60700-00-0000-00001`
  (B5 TYP? the 45 could be 41), `44 43-60700-00-0000-00001` (B3 TYP),
  `45 00-01000-00-4000-00023`, `46 01-01000-00-4000-00023` (TRA TEST).
  Not in the .oct: nothing in the listed program jumps to 42, and the
  variation is not complete enough to transcribe as a program.

## Unreadable

No uncertain digits in the 23 words. There is no record of the program's
own output, so there is no `.expected.txt`.

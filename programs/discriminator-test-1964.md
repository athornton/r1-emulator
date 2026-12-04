# DISCRIMINATOR TEST (2/15/64)

- Assembler listing dated **2/15/64 12.14** (the OCR reads "11/15/64"; the
  scan clearly shows 2/15/64). PDF pages 44-45 (source), 46-47 (symbol
  table and octal), 48-49 (line-printer output). ORG 10. Author not given.
- Title pencilled at the top of page 44: "DISCRIMINATOR TEST /" followed by
  a word that is not readable (possibly "BASKE..").
- Pencilled notes beside the source: "STORE 0s" / "TEST 0s" at CYCLE and
  LOOPA, "Store 1s" / "Test 1s" at the next pair, and "4000 / 6100"
  (faint) beside PRINT.
- Transcription: `discriminator-test-1964.oct`, 67 (octal 103) words at 10-112.
  Expected printer output: `discriminator-test-1964.expected.txt`.
- This is a different program from the "DISCRIMINATOR TEST, SELF LOADING,
  REVISED TO BANK IV 3/29/65" described on PDF page 16
  (`undescribed-discriminator.md`), though it may be an earlier version.

## Reading the octal

Page 46 prints each word as one 18-digit string with leading zeros
suppressed (e.g. `1000434200000000` = `00 01000 43 4200 00000`). Every
word was regrouped and checked field by field against its source line.

One handwritten correction: at 46 the source `Z SB2 @Z,U->B3` and the
octal `40002` are crossed out and `61072` is pencilled beside both. The
transcription uses the corrected word `00 61072 43 4000 00000`; the
original was `00 40002 43 4000 00000`. 61072 is a Class 6 printer order
(the 1968 tables call 61070 PAG, page eject); with `U->B3` it also
clears B3.

`IF(POS)` assembles as `01110` / `02110` (OP2 = 1, OP3 = 1), the code the
emulator also disassembles as POS.

## What it does

A memory read test of the block 177-17776 (B6 = 17600 words from 177+B4,
B4 = 0), run in repeat mode (ERM):

- **BEGIN (45)**: complement T5 (all ones), the corrected 61072 order
  (presumably a page eject) clearing B3, `TSR FAIL` to print a header
  line, `MLN 5000` (ML1 and ML3? the value is 05000), `SPA` (space the
  paper, B4 = 0). 05000 is ML lights 4 and 6 (light 1 = 40000).
- **CYCLE (52)**: store 0s (U = 0) throughout the block, B2+1.
- **LOOPA (54)**: in repeat mode OR every word of the block into U, then
  OR into T5. `B3 IF(POS)SKP SL` (77770 = SL) repeats the read pass
  until B3 - SL is no longer negative, so the console sense lights set
  the number of read passes. `TSR FAIL`.
- 62-70: the same with 1s (T6 = all ones), using `ORU+200` (complement
  option) to test, then `TSR FAIL`.
- 72: `IF(NUL,NTG)TRA CC`; 73 `IF(TG1)TRA CHANGE`. With tag light 1 off
  the test orders are set to ORU / ORU+200 (ORDERA, ORDERD); with it on,
  to ADD+20 / SUB+20 (ORDERB, ORDERE). Then back to CYCLE. The program
  loops forever.
- **FAIL (10)**: clears the print buffer 150-177, then scans T5 a bit at a
  time (`CRR @1` into R, `LUL @1` on the mask in T4), setting the bit of
  each failing column in the buffer word 150+B1 (B1 steps down; when it
  goes negative it restarts at 22 via `SB1 @22`). So a failing bit shows
  as a digit in its column, the digit set by B1 at that bit: on the
  header line (all bits "failing") the codes run 1234567890 along the
  line.
- **PRINT (25)**: puts -B2/B2 (cycle count) into columns 94-108 of codes
  0/1 (prints the count in binary), B3 shifted left 24 into columns
  70-84 (the read-pass count of the test just done), and one bit of the return address in B5
  into column 62 (0 after the 0s test, 1 after the 1s test). `PRO+4 @150`
  prints the line, then `TRA PF,U->B3` returns (clearing B3).

## How to run

Self-loading. The last word (112, `TRA BEGIN`) is referenced by nothing
and is in the position of the TREE start transfer, so it is taken as the
start order. In the emulator: `uv run r1 run
programs/discriminator-test-1964.oct --steps 6000000` (no `--start`).
Equivalent to `--start 45`. No switches are needed; the sense lights SL
set the number of read passes per test.

## Expected output (pages 48-49)

`discriminator-test-1964.expected.txt` is the printout as 108-column lines,
transcribed column by column (positions measured from the scan, 20.05 px
per column at 200 dpi). The scan covers lines for cycle counts 0-130:

- Line 0: the header from the first FAIL call. T5 is all ones, so every
  column 1-54 prints its code: `1234567890` repeated (in the scan the "1"
  after each "0" looks like a bar). Columns 55-108 show 0 / 0 / 0.
- A blank line (the SPA at 51).
- Lines 1-130: column 62 alternates 0 (odd lines, after the 0s test)
  and 1 (even, after the 1s test); columns 94-108 count 1..130 in binary.
  Columns 70-84 (read passes) read 1 for lines 1-84, 2 for lines 85-86,
  3 for lines 87-122 and 1 again for 123-130. So the operator evidently
  changed the sense lights during the run and then cleared them. In the
  emulator the pass count is max(SL, 1) (IF(POS) is taken to include
  zero), which would make the settings SL = 2 and then 3; if POS excluded
  zero on the hardware it would be SL = 1 and then 2.
- Failure marks: a `7` in column 37 on **every** even line (a bit failing
  in the 1s test, every time), and single digits on odd lines (0s test):
  line 13 col 44 `4`; 21 col 17 `7`; 25 col 25 `5`; 41, 45, 49 col 23
  `3`; 73 col 12 `2`; 77 col 30 `0`; 81 col 23 `3`; 99 col 23 `3`;
  121 col 12 `2`. A correct machine prints none of these, and nothing in
  columns 1-54 after the header line.

## Emulator results

Run with no switches, the printout agrees with the scan in columns 55-108
for every line except the pass counts of lines 85-122 (1 instead of 2 or
3, as expected with SL = 0; setting SL to 2 mid-run gives 2). The header
line agrees in full, and the blank line after it (SPA) is there. No
failure marks are printed in columns 1-54, as for a correct machine; the
marks in the scan come from the faulty machine.

`tests/programs_test.py` checks the first 30 lines on every run and the
whole printout with `-m slow`.

Two emulator changes came from this program (see `docs/isa.md`): PRO
prints the ten codes 0-9, and spacing orders emit a line.

## Unreadable

All octal digits are clear. The pencilled word after "DISCRIMINATOR
TEST /" and the faint "4000 / 6100" note are not readable with
confidence.

# WRITE/READ AROUND TEST (revised 3-5-62)

- Assembler listing, dated 6/11/62 in pencil. Source on PDF pages 56-57;
  symbol table and octal by source line on pages 58-60. No author.
- File: `write-read-around-1962.oct`, 113 words, 20-200. 200 is the start
  word `TRA START,U->B1`. PM EQU 300: the print matrix 300-377 is
  outside the program.

## Purpose

Memory test for "write-around" and "read-around" disturbance. A test word
(address 2000+B3) is surrounded by repeated stores or fetches through
`STO *77777,B6-1` / `NOP *77777,B6-1` in repeat mode (B6 = B1 times), then
read back. Failing bits are ORed into a print-matrix word and printed.

Four tests, each with its own print line (PM+2, +4, +6, +10):

1. LOOP1/TEST1 (34-61): zeros failing on write-around, 16 to 1024 times.
2. LOOP2/TEST2 (67-113): ones failing on write-around, 16 to 1024 times.
3. LOOP3/TEST3 (122-145): zeros failing on read-around, 128 to 2048 times.
4. LOOP4/TEST4 (153-175): ones failing on read-around, 128 to 2048 times.

In each pass B3 runs through 4000-4077, 10000-10077 and 14000-14077
(`B3+1`, then `TRA TESTn,B3+X` with X = 3700 at each 100 boundary, until
B3 = 14100), so the test words are 6000-6077, 12000-12077 and
16000-16077. B1 doubles per pass (`AB1 @B1`). Before each test a heading
line is printed from the PRINT word (757367573675736757) with a different
character code (61070/61040/61060 orders), and after each pass the error
line PM is printed (`PRN PM`). 176 is `HTR START+2`.

Handwritten note at source line 25 (word 37): "for second run: AB1 @4".
The word as printed (`AB1 @B1`) is kept; the note describes a variant run.

## Loading and running

Self-loading, ORG 20: CLEAR and LOAD; the final word `TRA START,U->B1`
starts it at 20. Needs the line printer. No switches. Runs for a long
time (about 2.3 million orders in the emulator).

## What a correct machine does

Prints a heading line for each test followed by one line per pass
(7 for tests 1 and 2, 5 for tests 3 and 4). A pass line is blank when no
bit failed; a failing bit shows as a character in its column. Halts at 176
(`HTR START+2`); CONTINUE repeats from 22.

The emulator does this: headings `1111 1111 ...`, `2222 ...`,
`3333 ...`, `4444 ...`, each followed by 7, 7, 5 and 5 blank pass lines,
then the HTR at 176. The SP4 (64) and SP6 (116) spacing orders before
headings 2-4 add one blank line each, because the emulator models every
spacing order as a single line (31 lines in all).
`tests/programs_test.py::test_write_read_around` (marked slow) checks this.

## Cross-checks

- Every word agrees with its source line field by field. The source's
  `NOP` assembles to 20040, which the emulator's disassembler calls WTG.
- Labels agree with the symbol table on page 58 (START 20, PM 300,
  PRINT 177, LOOP1 34, TEST1 40, LOOP2 67, TEST2 73, LOOP3 122, TEST3 126,
  LOOP4 153, TEST4 157).

## Uncertain readings

None. The zeros are faint on these pages; each zero-suppressed word's
digit count was checked against the position of its first printed digit.

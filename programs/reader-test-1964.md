# READER TEST: paper tape punch/reader test with back-translation

- Assembler listing dated 2/18/64. Source on PDF pages 50-51 (10.59);
  symbol table and octal "BACK-TRANSLATION" on pages 52-53 (11.00). Title
  "READER TEST" pencilled on pages 50 and 51. No author, no operating notes.
- File: `reader-test-1964.oct`, 89 words, 101-231. 231 is the start word.

## Purpose

Punches a test tape, then reads a tape and checks every hexad against the
expected value. A misread hexad is printed with its expected and actual
codes in a "back-translation" (character pattern) on the line printer.

- 101-103, 150-155: T7 = 270000000000000000, T6 = 010000000000000000,
  B2 = 0.
- 104-116: `40021 @100` (SB1 with ERM) punches 100 octal frames of leader
  with PH7 (7th-hole frames 127, i.e. stop codes). Then B1 counts from -0
  and PHX punches every hexad code 00-77, then one more PH7 frame. This
  repeats until B2 reaches 3, so the tape is 3 x (64 leader + 64 codes + 1).
- 117-131: reading. `RHX* @6` reads hexads into U (starting from T7), and
  the code is compared with the expected value counted in B1 (T6 `IF(NUL)SKP
  @B1+Z`). A mismatch goes to 133. 122 goes to the `HTR @L17` at 132 when
  the SYD against T7 is null, that is, when the read left U as it was. A
  stop code does that (`docs/isa.md` question 25), so this is the halt at
  a stop code, and CONTINUE resumes at 117 with the count reset for a new
  block. The pages do not say what the halt is for; this is our reading.
- 133-146: clears the print matrix (1000-1177, `20003 @777,B6-1` in
  repeat), and stores the letter patterns for "ERROR" (repeated across the
  line) at 1110, 1134 and 1142.
- 156-230: builds the expected and actual codes into the matrix as octal
  digits and bit patterns, prints with `PRA @1000`, and goes back to the
  read loop at 125.

## Loading and running

Self-loading, ORG 101: CLEAR and LOAD; the final word `TRA @101` starts it.
Needs the paper tape punch, the reader and the line printer. No switches.
Presumably the operator moves the punched tape (or a tape made earlier)
into the reader; nothing on the pages says so.

## What a correct machine does

Punches the 387-frame test tape, then reads. With a correctly read tape
nothing is printed. It halts at each stop code, and CONTINUE reads on; at
the end it waits for more tape at the RHX in 120. The tape has 195 stop
codes, 65 a block, 64 of them leader. Perhaps the operator placed the tape
past the leader; nothing on the pages says so.

In the emulator, `uv run r1 run programs/reader-test-1964.oct` punches the
tape and stops with "paper tape reader empty" at 121, as expected. With a
scratch script that mounts the punched frames in the reader and continues
at 120, pressing CONTINUE at each of the 195 halts, the whole tape is read
with no output. Changing one code frame
(06 to 07) prints one line:

```
ERROR ERROR ERROR ERROR ERROR ERROR ERROR ERROR ERROR     06    07        000 110  000 00X
```

## Corrections (marked in the .oct comments)

The printed back-translation is from the assembly before two pencil
corrections on the source page; the corrected words are used:

- 137: source line `20001 *110` is crossed out and `@1110` written in. The
  listing word is `01 20001 00 0400 00110`; corrected `01 20001 00 4000
  01110`. With the original word the emulator prints " RROR" (the E
  pattern is never stored), which confirms the correction.
- 231: `OCT 000000000000000000` is crossed out and `TRA @101` written in
  (the transfer on load). The listing word is 0; corrected `01 01000 00
  4000 00101`.

## Uncertain readings

None. Digit counts of the zero-suppressed words were checked by measuring
the left edge of each printed word. Every word agrees field by field with
its source line, and every label agrees with the symbol table on page 52.

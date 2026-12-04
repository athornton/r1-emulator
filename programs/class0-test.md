# CLASS0: test for class zero orders

- Typed source coding sheets on PDF pages 64-65; assembler listing on pages
  68-69 (heading, constants, symbol table, octal by source line) with the
  self-loading tape image at the foot of page 69 and top of page 70. Page 67
  is a machine-printed memory dump of 200-253 ("HALT ... PRINT 200 100
  7421") taken after the hand corrections were made. No date, no author.
- Pages 66, 71 (float-range-test) are interleaved: 64-65 and 67-70 are this
  program.
- File: `class0-test.oct`, 73 words, 201-311 (311 is the start word
  `TRA 201`).

## Purpose

Exercises every class 0 test condition through SKP: zero/non-zero, odd/
even, MOV and EOV overflow lights and their negations, sign (PSN/NSN, via
the raw OPN codes 02100/02500), sense lights (SLN/SLF), compound ALL tests
(PNZ, NNZ), and the tag tests TG1-3/NTG combined with them.

Initialisation sets T4 = -1 (fixed), T5 = 004000000000000000 (exponent 0,
mantissa sign bit set), T6 = 373000000000000000, T7 = 011000000000000000,
clears all sense lights, stores zero with tag 2 at 40, tag 3 at 41, tag 0 at
42 and tag 1 at 100, and turns on SL 40 (octal mask).

- Cycle A (CYCLEA, 220): for B4 = 22 down to 1 (18 decimal tests) copies
  word A+B4-1 into TESTA and executes it. Every A word should skip. If one
  does not, AERR types the test word (`TYP TESTA`) and the test is retried
  for ever.
- Cycle B (232): the same with the B list, every word of which should NOT
  skip. A word that skips lands on BERR, which types it and retries.
- 241 `TRA CYCLEA-4` goes back to 214, so A and B alternate for ever.
  SL1 selects: SLN 1 before cycle A, SLF 1 before cycle B. Locking SL1 off
  at the console forces cycle B only; locking it on forces cycle A only.

## Loading and running

Self-loading, ORG 201: CLEAR and LOAD; the final tape word `TRA 201`
starts it. No switches needed. Needs the typewriter (only on error).

## What a correct machine does

Runs for ever with no halt and nothing typed. Any typed line is the octal
of the failing test word (from the 242-263 or 264-305 lists), repeated
until the operator intervenes.

## Corrections (all marked in the .oct comments)

- 220 `CLA A+B4-1`, 221 `STO TESTA,B4-1`, 232 `CLA B+B4-1`: the source
  sheet and listing have pencil corrections (originally `A+B4-22`,
  `TESTA,B4+1`, `B+B4-22`, i.e. M = 220, AUX 24, M = 242 in the tape image
  on page 70). The page 67 dump shows the corrected 241, 64, 263. With the
  originals the loop indexes the wrong words.
- 253 `0 02500 -T5`: the assembler dropped the minus on this numeric-
  opcode line (listing and tape: `0000 00005`); the page 67 dump shows
  `1000 00005`, the negated operand. Used the dump value.
- 275 `0 02100 -T5`: same assembler fault, but 275 is beyond the dump.
  INFERRED patch to `1000 00005`, like 253. Without it a correct machine
  would take the skip and type 275 for ever (T5 is negative, so 0-T5 is
  positive).
- 262-263 (A list `SLN×TG2 B1+37`, `SLF×TG1 B1+77`): pencil "erase 'a'"
  beside these lines on page 65. The listing assembled them immediate
  (`4002`), so S is the number 40/100, not the tagged words at 40/100, and
  the tag test cannot succeed. Transcribed without the immediate bit
  (`0002`). The B-list twins 304-305 are left as printed (they pass either
  way).

## Checks done

- All 73 words disassemble to the source line's register, operation,
  modifiers and AUX.
- Every word was read from the listing and compared with the tape image
  (pages 69-70) and, for 201-253, the memory dump (page 67). They agree
  except at the corrected words above.
- Symbol table (page 68): L 306, CYCLEB 226, CYCLEA 220, A 242, TESTA 222,
  AERR 223, AOK 224, B 264, TESTB 234, BOK 235, BERR 236. All agree with
  the word positions and with the M fields (`CYCLEA-1` = 217,
  `CYCLEB+4` = 232, `CYCLEA-4` = 214).
- No CC-relative addresses in this program (CC+1 appears only as AUX).

## Emulator run

`uv run r1 run programs/class0-test.oct --steps 200000` boots, runs both
cycles (all 36 tests executed each pass, checked with `--trace`), types
nothing and stops only at the step limit. Each listing value at 253, 275,
262 or 263 put back makes the emulator type that word repeatedly, which
agrees with the reasons for the corrections.

## Also on the pages

- Page 67, pencil: `06 02100 00 4000 00000` and `04 02010 00 5000 00001`,
  which are words 252 and 242. Perhaps tests that failed on the machine;
  not explained.
- Lines 74-77 and 100-113 printed before the symbol table on pages 68 and
  71 are identical in both listings and belong to the assembler, not the
  program.
- The digit after each listing word (0-3) is an assembler reference code,
  not a tag; the dump shows tag 0 for every word.

## Unreadable

Nothing in the octal. The printer's 1 has a bar over it and its 2 looks
like `?`; context and the three copies settle every digit.

There is no record of the program's own typed output, so there is no
`.expected.txt`. A correct run types nothing.

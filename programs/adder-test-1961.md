# ADDER TEST 11-27-61

- PDF page 63: two typed octal tape images, one word per line, with pencil
  notes. Dated 11-27-61 in the heading. No author.
- Files:
  - `adder-test-1961-matrix.oct`: first tape, 15 words, 4-22 (22 is the
    start word `TRA @4`). Pencil note: "sets up print matrix to print
    ERROR".
  - `adder-test-1961.oct`: second tape, 21 words, 10-34 (34 is the start
    word `TRA @10`).

Each tape starts with the loader order (`00 60001 00 4001 00003` and
`... 00007`), which is not a program word. The last typed line of each
tape holds two words: the last program word and the start word, which
follows the stop code. In the .oct files the start word is given the next
address so that the emulator's tape builder can use it.

## Purpose

First tape (runs from T4: its words 4-7 load into T4-T7):

- 4-5: `SB6,ERM @200` and `Z 20003 @77,B6-1` clear the print matrix
  (100-277).
- 6-17: start with the bit in word 21 (400000000000000000) and shift it
  right one place per letter (`T4 LUR @1,U->T4`), storing or ORing it into
  210, 242, 234 and 242: the letters E, R, R, O, R of "ERROR" in print
  columns 1-5.
- 20: `00 60020 00 0000 00000`, the LOAD order, apparently to read the
  second tape straight away.

Second tape: "Program doubles number by shifting; then adding to itself.
Test on SYD; if not NUL ERROR is printed. After Print, HTR to beginning
with result of SYD in U."

- 10-20: from +1, doubles T4 by `DML @1` (into T5) and by `ADD T4`, compares
  with SYD. Equal: `IF(MOV)TRA @21` on overflow, else go round again with
  the doubled number.
- 21-31: the same from -1; on overflow back to 10.
- 32-33: on a mismatch `PRA @100` prints ERROR, then `HTR @10` with the SYD
  result in U.

## Loading and running

Self-loading. Put the first tape in the reader and press LOAD; it starts
at 4 (in T4). Its last order is the LOAD order, so the second tape should
follow (on the same tape or loaded next); the second starts at 10. Needs
the line printer. No switches.

## What a correct machine does

Loops for ever doubling +1 and -1 with no output. On an adder fault it
prints ERROR and halts with the SYD difference in U; CONTINUE restarts.

## Emulator behaviour

With both tapes on one reader tape (`tests/programs_test.py::
test_adder_chain`), the first tape builds the ERROR matrix and its LOAD
order at 20 reads the second tape, which starts at 10. The emulator now
obeys a program-executed 60020 like the console LOAD.

- The +1 half passes all the way to overflow. This needed DML to shift
  through U's sign, so that it overflows the way ADD does.
- The -1 half fails at its last step, and a BMO machine would fail there
  too: the program, not the emulator, is at fault. T4 = 005777777777777777,
  `DML @1` gives 003777777777777776 and `ADD T4` 003777777777777777 (with
  MOV), so ERROR is printed and the machine halts with 1 in U. SYD copies
  U to R before forming the difference (BMO VII-16: OP1 = 3 is U→R, S→U),
  so after SYD R holds the doubled number, and DML shifts R's top magnitude
  bit into the bottom of U. In the +1 half word 17 (`T6 IF(MOV)TRA @21,U->R`)
  puts +0 back in R after every SYD, and word 21 starts the -1 half with
  R = −0, but word 30, word 17's twin, is typed `06 01200 00 4000 00010`
  with no U→R. R then holds the previous number, 5777..., whose top
  magnitude bit is 0, at the last doubling. The scan is clear on both words.
  With word 30 as `06 01200 02 4000 00010`, which stores −0 in R, the test
  runs clean for as long as it is left. `tests/programs_test.py` runs it
  both ways. The listing is transcribed as typed.
- The printed line is `E  OR` plus three stray `R`s at columns 47, 49 and
  53, not `ERROR`. Words 13 and 17 of the first tape are typed as
  `015001100400000242` (ORU→ with the immediate bit). The emulator ORs
  the literal 242 into U, not the contents of 242, as BMO says for an
  immediate address; the 1961 machine evidently used the contents. With
  `--era 1961` the emulator does too, and the line is `ERROR`.

## Uncertain readings

None. The typed digits are clear. The 36-digit last lines were split by
character positions (narrow '1's measured): `400000000000000000` +
`010100000400000004` and `010000000400000010` + `010100000400000010`.

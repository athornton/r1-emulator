# Test counting of M in field 4 (1961)

Files: `count-m-field4-1961.oct` (Joel Cyprus, 2-14-61, PDF page 109) and
`count-m-field4-b6-1961.oct` ("Modified to count on B4 and use B6 as
tally", T.A.K. 9-10-61, PDF page 110). Both are typed octal with no notes.

## Purpose

The program tests the SETS adder that adds the selected B registers into
the address field (M) during repeat mode. 10-16 load each of B1-B6 and PF
with a different single bit (1, 10, 20, 40, 100, 200, 400). Word 4 sets the
tally register to -2 and enters repeat mode (`SB4,ERM` / `SB6,ERM`). Word 5
is a NOP whose address is 1676 plus every B register except the tally, plus
CC. That is +737 octal per repetition (731 from the B registers and 6 from
CC). Its AUX counts the tally down. In repeat mode the modified I is obeyed
again, so M counts up by 737 each time. When repeat mode ends, 6 copies S
(the final address) into U and 7 halts.

Because 1676 = 2 x 737, the count runs from the tally -2 through 32765
repetitions. M then counts round (mod 2^15 - 1) to exactly 77777, all ones.

## Loading and starting

Self-loading typed tape. The first word, `00 60001 00 4001 00003`, is the
loader order. It is not program text. It loads from address 4, so words 4-7
go into T4-T7 and the program runs from the fast registers. The last word
(20) is the start transfer `TRA @10`.

## Correct behaviour

The notes give no expected result. A correct count should halt at
`HTR @4` (in T7) with U = `00 77777 77777 77777` and the tally register at
77777. CONTINUE goes back to 4 and repeats the test.

Emulator: both versions halt this way (`uv run r1 run
programs/count-m-field4-1961.oct`). U is all ones, B4 = 77777 (B6 = 77777 in
the modified version) and CC = 10.

## Uncertain

- p110 word 5, digit 9 (the AUX register) is overstruck: a 6 over a 4,
  possibly with a 5 as well. Read as 66 (B6-1). This is the only reading
  that agrees with `SB6` at 4, with B6 left out of the address sum, and with
  "use B6 as tally".

## Order-code notes

- `40024` / `40026`: Set B (SB4 / SB6) with OP3 = 2 (ERM, enter repeat
  mode). The emulator implements this as AL68 describes.
- `30000` with AUX `7f` (I->Bf) is used to load B registers. This agrees
  with the later code.

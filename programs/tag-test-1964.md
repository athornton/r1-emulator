# TAG TEST (11/15/64)

- Assembler listing dated **11/15/64 13.40**, PDF pages 40-41 (source,
  "PAGE 1-2") and 42-43 (symbol table and octal, "PROGRAM 0"). ORG 20.
  "TAG TEST" is pencilled on page 40. Author not given; no operating
  notes accompany it.
- Transcription: `tag-test-1964.oct`, 97 (octal 141) words at 20-160. All octal
  digits are clear (the listing's zeros often print as a broken "0" that
  looks like "?"/"9" at a glance; every such digit checks against the
  source line).

## What it does

Tests the memory tag bits, the tag indicator lights IL1-3 and the tag
traps, on a block of octal 1000 (512) words (addresses B2+7777, B2 = 1000 down to 1,
i.e. 10000-10777).

1. 20-21: in repeat mode, store zero (via T6) into 200+B2 for 17600 words
   (B2 = +1 from the `I` setup): clears memory 201-17777 or so.
2. 22-31: `TLN 70000` (trap lights TL1-3 on), `MLF 10000` (trap enable
   ML3 off), and put the addresses L1, L2, L3 into 15, 16, 17, the trap
   locations for tags 1, 2, 3 (the trap order is an indirect TRA through
   them).
3. OUT (34) cycles B1 = 3, 2, 1, 0 (then `SB1 4` again, forever). For each
   B1 it patches the loop with `RPL`: ORA becomes INA+B1 (`CLA,STn->`, which
   rewrites the word with tag n, n = B1; B1 = 0 writes no tag), and ORB and
   ORC become INB+B1 (`IF(TGn)TRA IN`, or `IF(NTG)` for B1 = 0).
4. IN (43), for each of the 512 words: clear its tag (`CLA->`), turn off
   IL1-3, write it back with tag B1 (ORA), then `CLA,WTG @10000` /
   `STO,WTG ML` turn on trap enable ML3. On the real machine this
   presumably takes the tag trap for the tag just written, going via 15,
   16 or 17 to L1, L2 or L3; `MLF 10000` then `TRA LZ` is the path when
   no trap occurs (tag 0).
5. L1/L2/L3/LZ check that B1 equals the tag that trapped (0 for LZ). If
   so, `TRA BACK`. If not, build a word from MZ/M1/M2/M3 (a pattern
   marking which trap), B1 and the address, and type it with `TYP U`
   unless sense light 1 is on (`IF(SLN)SKP 40000`).
6. BACK (55): turn off IL1-3, `LDR` the word (which should light ILn),
   ORB: `IF(TGn)TRA IN` = correct, next word. If not, a second `LDR` from
   B2+1000, and ORC tests again; if right this time go to FTCHER, else
   fall into 64. Both type a word built from IL, B1 and the address
   (again unless SL1 is on), then return to IN.

So **a correct machine types nothing** and loops forever (B1 cycling
3, 2, 1, 0 over the block). Each typed word is an error report. Sense
light 1 suppresses the typing.

## How to run

Self-loading (inferred). The last word, at 160, is `HTR 20`, in the
position of the TREE start transfer: after LOAD the machine halts, and
CONTINUE starts the program at 20. In the emulator:

- `uv run r1 run programs/tag-test-1964.oct` boots and halts with
  "halt and transfer" (CC = 2), as expected.
- `uv run r1 run programs/tag-test-1964.oct --start 20 --steps 200000`
  runs the test.

## Emulator results

Run from 20, the emulator types nothing and loops, as the notes say for a
correct machine (`tests/programs_test.py::test_tag_test_types_nothing`).

An earlier version of the emulator typed an error word for every word of
the block when B1 = 3, 2 or 1, because it took a tag trap only when S came
from a tagged memory word. This program needs the trap to test the ATR
(the tag of the last operand, here written by the preceding `CLA,ST3->`),
so that turning ML3 on by `STO,WTG ML` traps at once. BMO IX-7 agrees;
the emulator now does this.

## Unreadable

Nothing.

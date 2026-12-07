# Test gating to and from A-registers (26 January 1961)

Source: "Operating notes", CHM 102726208, PDF pages 73-103. Pages 73-75 are
typed general remarks plus the expected bit patterns. Pages 76-103 are ruled
forms holding 57 short typed-octal programs, numbered here 01-57 in page
order (`a-gating-1961-NN.oct`). Pages 76-94 have one program per page. Pages
95-103 have several on each page, and a few run over a page break.

## General remarks (p73), applying to every program

- **To start testing**, press LOAD. The programs are stored in memory (and in
  T4-T7, see below). Tight loops are avoided by repeating code two or three
  times where needed.
- **Error stop** is the only programmed stop. (U) shows what was stored into
  or fetched from a T-register wrongly, if a T-register is being tested. If
  an interchange is being tested, (U) shows what was in U before the
  interchange with R that went wrong.
- **Progress** is shown by (B1). It steps by 1 after each complete pass, that
  is, after bit positions 54 through 1 have all been tested.
- **To resume** after an error stop, press CONTINUE.
- **To finish**, stop the machine by hand.

The programs come "in order as on tape". The typed list on p73-75 gives the
tests and the expected patterns ("---" means a run of identical bits; one bit
or one hole walks from bit 54 down to bit 1):

| Register | Pattern sequence | Gated to and from |
|---|---|---|
| T4 | 0---0010---0 becomes 0---0100---0 | T5 |
| T4 | 1---1101---1 becomes 1---1011---1 | T5 |
| T4 | 0---0010---0 becomes 1---1011---1 becomes 0---0100---0 | T5 |
| T4 | 1---1101---1 becomes 0---0100---0 becomes 1---1011---1 | T5 |
| T5 | the same four sequences | T6 |
| T6 | the same four sequences | T7 |
| T7 | the same four sequences | T4 |
| interchange | U 0---0100---0 with R 0---0010---0 | T4, T5 |
| interchange | U 1---1011---1 with R 1---1101---1 | T4, T5 |
| interchange | U 0---010----0 with R 1---101----1, and U 1---101----1 with R 0---010----0 | T4, T5 |
| interchange | U 1---1011---1 with R 0---0010---0, and U 0---0100---0 with R 1---1101---1 | T4, T5 |

The tape has no program for the third T4 sequence (0→1→0). Page 78 is the
fourth T4 sequence, so the tape holds 15 T-register programs, not 16.
Pages 95-103 (the counting tests, programs 20-57) are not mentioned in the
typed remarks at all.

## Loading and starting

Every program is its own typed tape and starts with the loader order
`00 60001 00 4001 00003` (RTR with store, M = 3 + (CC), CC = 1). That word
is not included in the .oct files. The following words load at 4, 5, 6, ...
so **the first four words go into T4-T7**. Data, and in programs 16-57 code,
are placed in the A-registers on purpose.

On a typed tape the last word read stays in U. When the stop code ends
repeat mode, that word is obeyed from address 1. Its forms are:

- 01-19: `Tn TRA @start, U→B1` (or `-Tn TRA`, which sets B1 = 1). This sets
  the pass counter B1 and jumps into the loop.
- 20: `TRA @5, CC-1`. AUX runs after the transfer, so CC ends at 4 and the
  program starts at 4.
- 22-35: `TRA @4`.
- 36-43: `Z TRA @4, U→B1` (B1 = 0).
- 44-57: `TRA @4, R→Z` (clears R).
- **21 (COUNT CC DOWN) has no start transfer.** Its last word is
  `SUB @1, CC-1`, the order that is meant to be counted. Word 4 (held in T4) is
  `RTR→ @77767`. It reads one more tape word into 77767, and word 7 then jumps
  to 77767 in repeat mode (`TSR,ERM @77767`). The most likely reading is that
  the operator starts this one by hand at 4, with the SUB word (or a copy of
  it) still on the tape to be read by the RTR. Obeyed from address 1 as a boot
  word, it just loops at address 1 (CC → 2 → 1). The listing does not say.

## What the programs do

**01-15: T-register gating.** One register holds a walking pattern, which is
shifted (`LLS @1`, OPN 45020/45062). It is gated into the register under
test by AUX (`U→Tn`, `R→Tn`) or by a store (`CMP->`, OPN 50005), and the two
are compared with `SYM` (OPN 53220). They must agree (`IF(NUL)TRA` taken).
If not, `Tn HTR` makes the error stop. When the bit falls off the end,
`IF(NUL)TRA` goes to the reset (`STO` of the constant 1 or 7...76) and
`B1+1`. The run never halts on a good machine: B1 keeps counting passes.

**16-19: U/R interchange** (OPN 11000, which the disassembler does not name).
The loop starts in T6/T7: words 6 and 7 are instructions obeyed from the
A-registers. It runs on into memory from 10. The pattern sequences are as
in the table. Error stop: `HTR @6`.

**20-35: "COUNT x UP/DOWN IN F3 vs U IN F2"** for CC, B1-B6 and PF. ML2
(repeat mode) is turned on (OPN 42002 @20000). The repeated order is then
`ADD/SUB @1, x±1`, so U counts in the OPN phase (F2) and register x counts
in the AUX phase (F3). Repeat mode ends when x counts to -0. Then
`HTR @x, CC+X` stops so the operator can compare U with x. X was set to 4
by `STX @4`, so on CONTINUE the target -0 plus X gives CC = 4 and the test
starts again. The faint pencil gloss on p95 (B1 programs) reads: STX @4;
?? @20000,U→B1; ADD/SUB @1,B1±1; HTR @B1,CC+X; TRA @4.

**36-43: "COUNT X/P2/TT/FT UP/DOWN IN F2 vs B1 IN F3"**. In repeat mode,
`B2 ADD-> reg, B1±1` adds into the special register in F2 while B1 counts in
F3. When B1 reaches -0, `HTR @4` stops for the comparison. The gloss
(p99) reads: B1 STO @X,B1+1; B1 SB1,ERM @Z,U→B2; B2 ADD→ @X,B1+1; HTR @4;
Z TRA @4,U→B1.

**44-57: "COUNT Bx UP/DOWN IN F2 vs By IN F3"** (B1/B2, B3/B4, B5/B6 both
ways, then PF against B1). Bx is counted through U (`Bx ADD/SUB @1, U→Bx`)
and By by AUX in a two-word loop (`By IF(NZE)TRA @5, By±1`) until By
reaches -0. Then `Bx HTR @5, R→Bx` stops. The gloss (p101): Z SB2 @1,U→B1;
B1 ADD @1,U→B1; B2 IF(..)TRA @5,B2+1; B1 HTR @5,R→B1; TRA @4,R→Z.

## Uncertain or corrected words

Hand corrections in pen (the corrected value is used):
- **03 @11 and @25**: OPN typed `45020`, changed by hand to `45062`. The
  later programs have `45062` typed.
- **03 @32, @33; 07 @32, @33; 11 @32, @33**: the address was typed `...033`
  and changed by hand to `...034`.
- **15 @32, @33** carry the same typed `...033` but were **not** corrected
  on this page. As typed, `IF(NUL)TRA @33` jumps onto `T4 HTR @33`, so the
  program stops there every pass even on a good machine (the emulator does
  this). The intended value is surely 034, as in 03, 07 and 11.

Overtyped or doubtful digits (best reading is used and flagged `?` in the
file):
- 03 @17: a blot at digit 17 before "20"; read `05 00000 00 4000 00020`
  (T5 HTR @20, which matches the gloss).
- 07 @10: digit 2 is 6 and 7 overtyped; read 7 (T7 STO @R, like @24).
- 09 @4: last digit is a heavy blot over 7; read 6 (777...776).
- 09 @24: digit 2 is 4 and 6 overtyped; read 4.
- 11 @10: digit 2 is 4 and 7 overtyped; read 4.
- 15 @24: digit 2 is 5 overtyped on another digit; read 5.
- 18 @6: digit 13 is a blot; read 0 (M = 00001).
- 19 @10: last digit is 5 overtyped (probably on 4); read 5 (CMP-> @T5).
- 20 @4: digit 9 is blank (an unstruck key); read 0.
- 33 @7: digit 4 is blank; read 0.
- 48 @6: digit 9 is 3 and 4 overtyped; read 4 (B4+1).
- 54 @7: digit 9 is overtyped; read 6 (R→B6).

In each case the reading chosen is the one that fits the program's own
pattern (the same word elsewhere on the page, or the matching program for a
neighbouring register). In the overtyped register cases (07, 09, 11, 15)
the emulator runs cleanly with either reading, so these few digits are not
confirmed by running.

## Emulator checks

- Every file disassembles. Where the listing has a gloss (p76-78, p95, p99,
  p101), register, operation, modifiers and AUX agree. The 1961 mnemonics
  differ from the emulator's: LLS = LUL/LLS, SYM = SYD, STO = OPN 50001,
  CMP = 50004, CMP-> = 50005, interchange = 11000.
- 01-14 and 16-19 boot and run with no error stop. B1 keeps counting passes,
  and the registers at any moment show the walking 0/1 patterns described.
- 15 stops at 33 as explained above (a listing bug).
- 22-35 and 44-57 halt at the intended comparison stop with U (or Bx) and
  the counted register agreeing (77777 counts).
- **Disagreements with the notes:**
  1. The notes put **X at 77774 and P2 at 77775** ("COUNT X" uses 77774,
     "COUNT P2" uses 77775, the gloss writes `@X` for 77774). The emulator
     (BMO 1962) has P2 = 77774 and X = 77775. So under the default machine,
     program 36/37 counts P2 and 38/39 counts X. With `--era 1961` they
     count the registers the notes name.
  2. Program 20 stores the start word (a full instruction) at 77777 and
     relies on obeying it from 77777 when CC counts up to -0. In the emulator
     77777 is the 15-bit FT register, so only the address (5) survives. It
     obeys `Z HTR T5` and halts at once instead of returning to the test.
     On the 1961 machine 77777 may have been an ordinary word. With
     `--era 1961` it is: the program counts once, returns through 77777 to
     4, stores the count (77777) there on its second pass and stops at it.
     Tests 42 and 43 also count "FT" at 77777; under 1961 that is a full
     word, so 43 (count down) no longer ends equal to B1.
  3. Program 21 cannot be booted as a self-starting tape (see above).

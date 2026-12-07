# Rice Magnetic Tape System CALL program

- Source: `sources/102726236.pdf` (the Magnetic Tape System listings).
  PDF pages 41-42 are the assembler listing ("TAPE SYSTEM CALL PROGRAM",
  8/09/68 16.47, printed as 8/09/65), page 43 the octal ("PROGRAM 0",
  8/09/68 16.47) and page 44 the symbol table.
- `mt-call.ap1` is the source and `mt-call.oct` is the octal. The octal was
  typed from the scan separately from the source. `r1 asm` turns the source
  into the octal word for word, and `tests/asm_test.py` checks this.

## Which version

The listing holds two assemblies of CALL from 8/09/68:

| PDF pages | Assembled | MTU | Unit | State |
|---|---|---|---|---|
| 16-17 (source, 16.45/16.46), 18 (octal), 19 (symbols) | 16.45 | 300 | 3 | broken |
| 41-42 (source), 43 (octal), 44 (symbols) | 16.47 | 200 | 2 | complete |

The transcription is 16.47, the later one. In 16.45 the label `RDMTP` is
missing from line 41 (the first order of the tape call sequence, at
57714): it is pencilled in, with a mark in the margin against line 41, on
both the source and the octal page. So `RDMTP` was undefined, the
assembler reserved a blank word for it after the end (57761, shown after
the asterisks as `RDMTP 57761 00 00000 00 0000 00000`), and the three
orders that use it (57705, 57712, 57726) address 57761, an empty word. In
16.47 lines 41-42 were repunched as `RDMTP MTU,SMZ,BCK` and `MTU,SMZ` (the
unit symbol first), `MTU` became 200, and the three orders address 57714.
Apart from these and the unit digit in 57714, 57715, 57720 and 57725, the
two octal pages agree word for word.

The 16.45 source also has pencil marks on lines 20-22: a stroke over
`STO` on line 20, `P2` on line 21 inked over, and "BNA->" written next to
`21600->` on line 22. The 16.47 source is the
same on these lines and its octal agrees with it, so they are only notes.

Taking 16.47 means unit 2. The listing is two sets, each with one unit:
pages 4-27 (MAIN 8/06/68 15.24, CALL 16.45, MARK 1/03/68 10.10, BOOT
1/20/66 16.22) are unit 3, and pages 29-52 (MAIN 8/06/68 14.57, MARK
1/03/68 10.08, CALL 16.47, BOOT 1/20/66 16.26) are unit 2. `mt-boot` is
the unit 2 BOOT to match. To run CALL on unit 3, change `MTU EQU 200` to
`MTU EQU 300`, which gives the 16.45 octal with `RDMTP` fixed.

## What CALL expects of MAIN

These EQUs are the same in 16.45 and 16.47:

| Symbol | Value | Meaning |
|---|---|---|
| MAIN | 57400 | where MAIN is read to (FT) |
| MAINLN | 300 | MAIN's length in words (300 octal) |
| READIN | 57677 | MAIN's read entry, where CALL's READ goes |
| WRTIN | 57676 | MAIN's write entry, where CALL's WRITE goes |
| MANMRK | 201 | the marker in front of MAIN on tape |
| RMTE | 400 | IL7 mask (tape error) |
| TRYS | 5 | retry limit |
| CONTRL | 63 | cleared on entry |
| SR, SAB1-SAB6, SAPF, SASPR | 40, 41-46, 47, 50 | register save area |
| ST4, ST5, ST6, SAP2, SU | 60, 61, 62, 57, 65 | register save area |

MAIN must be 300 words at 57400-57677 with its read entry at 57677 and
write entry at 57676, and it must sit on tape after a 201 marker.

## Storage

CALL is 49 words at 57700-57760: the two entries, the tape call sequence
`RDMTP` (57714-57726), the register save `SAVE` (57727-57757) and `HTR Z`
(57760). On the tape it is the 70-word (octal) block that BOOT reads.

## Calling

Enter by TSR (so PF holds the return address):

- **57700, READ**: `TRA @READ` (57707). Saves U in SU (65) and PF in SAP2
  (57), saves the registers, reads MAIN and goes to READIN (57677).
- **57701, WRITE**: saves U in SU, then `Z BAU P2` and the order the
  listing writes as `21600-> -@SAP2` (octal 21601, which the
  disassembler calls RPA; pencilled "BNA->" on the 16.45 copy) put the
  return address into SAP2 (57). It then saves the registers, reads MAIN
  and goes to WRTIN (57676).

SAVE stores R, T4-T6, B1-B6 and PF at 40-62 (the EQUs above), sets B6 to
50 and pushes SL, IL, ML, TL, X and TT on that list and FT after them
(50-56), clears CONTRL (63), turns off every light (SLF, ILF, MLF, TLF
@77777) and returns through `TRA @*P2`, to the order after the
`TRA @SAVE`.

BOOT enters at 57700 with PF = 23.

## The tape call sequence and the IL7 retry loop

`Z TSR @RDMTP,U->B3` calls `RDMTP` with B3 = 0:

1. `MTU,SMZ,BCK @MANMRK`: search backward on unit 2 for marker 201.
2. `MTU,SMZ @MANMRK`: search forward for 201, leaving the tape after it.
3. `ILF @RMTE`: turn off IL7. `SFT @MAIN`: FT := 57400.
4. `RDZ,MTU @MAINLN`: read 300 words into 57400-57677.
5. `-Z LDR -@RMTE`, `IF(NUL)SKP IL`: test IL7. If it is off, `TRA @PF`
   returns, and the caller goes on to READIN or WRTIN.
6. If IL7 is on: `B3 IF(NEG)SKP @TRYS` tests B3 - 5. While it is
   negative (B3 = 0-5, with 5 - 5 = -0 counting as negative), it skips to
   `TRA @RDMTP,B3+1` and tries again from step 1.
7. Once B3 - 5 is positive (after seven failed reads),
   `-|Z| SMZ,BCK,MTU @MANMRK,U->B3` searches back one more 201 marker
   (one block further back) and sets B3 = -1; `TRA @RDMTP,B3+1` makes it
   -0 and the loop starts again. CALL never gives up: it keeps rocking
   the tape back a block every seven or eight failed reads.

## Loading

CALL is normally read from tape by BOOT. Self-loaded from a paper tape of
these words, it stops at the `HTR Z` at 57760 (the last word); CONTINUE is
not meaningful from there.

## Checked in the emulator

Test runs (not in the test suite) put a 201 marker and 300 words on unit 2
and entered CALL at 57700 with PF = 23:

- Before d402a36, `TRA @*P2` at the end of SAVE went to 0, not 57712. The
  emulator read the special register P2 sign-extended to a full word, so
  P2 = 57712 read as 777777777777757712, and as an indirect word that has
  IA = 1 and every BM bit set. The CPU now uses a special register's plain
  15 bits in an indirect address (`docs/isa.md` item 18), and CALL runs end
  to end in `tests/mt_system_test.py`.
- With IL7 forced on for the first n reads, CALL tried 7 reads (B3 = 0-6)
  before the extra backward search, as described above.

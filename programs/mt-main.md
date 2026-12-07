# Rice Magnetic Tape System MAIN program

- Source: `sources/102726236.pdf` (the Magnetic Tape System listings).
  PDF pages 29-34 are the assembler listing ("MAIN TAPE SYSTEM PROGRAM",
  8/06/68 14.57, printed as 8/06/65; page 34 is stamped 14.58), pages
  35-38 the octal ("PROGRAM 0", stamped 8/06/68 15.13) and pages 38-39
  the symbol table. Page 1 is the handwritten "Storage locations" sheet
  (below).
- `mt-main.ap1` is the source and `mt-main.oct` is the octal. The octal was
  typed from the scan separately from the source. `r1 asm` turns the source
  into the octal word for word, and `tests/asm_test.py` checks this. Every
  label in the symbol table has the address `r1 asm --symbols` gives.

## Which version

| PDF pages | Assembled | MTU | Unit |
|---|---|---|---|
| 4-9 (source), 10-13 (octal, symbols) | 8/06/68 15.24 | 300 | 3 |
| 29-34 (source), 35-38 (octal), 38-39 (symbols) | 8/06/68 14.57 | 200 | 2 |

The transcription is 14.57, the unit 2 copy, to go with the unit 2 CALL
(8/09/68 16.47) and BOOT (1/20/66 16.26); see `mt-call.md`. It agrees
with everything CALL assumes:

| CALL's EQU | CALL's value | MAIN 14.57 |
|---|---|---|
| MAIN | 57400 | ORG 57400 |
| MAINLN | 300 | 57400-57677 is 300 (octal) words |
| READIN | 57677 | 57677 is `TRA @READIN` (READIN = 57572) |
| WRTIN | 57676 | 57676 is `TRA @WRITIN` (WRITIN = 57404) |
| SAVE (CALL's label) | 57727 | `SAVE EQU 57727` |
| SR, SAB1-6, SAPF, SASPR, SAP2, ST4-6, SU, CONTRL | 40, 41-46, 47, 50, 57, 60-62, 65, 63 | the same EQUs |
| RMTE, TRYS | 400, 5 | the same EQUs |

MAIN's own names for its entry points are `WRITIN` and `READIN`, which
are mid-program labels; CALL jumps to the three-word entry table at the end
(57675 `TRA @CKSUM`, 57676 `TRA @WRITIN`, 57677 `TRA @READIN`).

The last word, `HTR Z` at 57700, is the start word for loading from paper
tape. It is not part of the 300 words on magnetic tape, and it lies on
CALL's first word (57700, `TRA @READ`). Loaded from a self-loading paper
tape after CALL, MAIN puts `HTR Z` in 57700 and 57701, over CALL's two
entries; load MAIN first and CALL after it.

## Handwritten marks

- Page 32, source line 351 (`PF RDZ,MTU @B4+2,B3+1`): "(57625)", its
  address, pencilled in the margin.
- Page 34: a pencil stroke after `BLKNO OCT 0`, and after `HIBLK EQU 40`
  a faint pencilled "/" and two or three characters that cannot be read.
  The octal (57434) has 40.

## Storage locations (page 1, handwritten)

| Address | Holds |
|---|---|
| 40 | R |
| 41-46 | B1-B6 |
| 47 | PF |
| 50 | SL, with an arrow from "SASPR" |
| 51 | IL |
| 52 | ML |
| 53 | TL |
| 54 | X |
| 55 | FT |
| 56 | TT |
| 57 | P2 |
| 60-62 | T4-T6 |
| 63 | CONTRL |
| 64 | SPSV |
| 65 | U |

The programs disagree with the sheet on 55 and 56: CALL's SAVE pushes TT
to 55 and FT to 56, and MAIN's RESTOR loads them back the same way (STT
from 55, SFT from 56).

## Storage

| Address | Name | Use |
|---|---|---|
| 57400 | | zero word (`OCT Z`). A read puts the last sub-block's checksum word here (see below). |
| 57401 | NO | `00 00074 21 7002 55200`, the "NO" display word |
| 57402 | ARROW | `00 25222 22 2222 22222`, the arrow display word |
| 57403 | NEXBLK | first address of the current sub-block |
| 57404-57433 | WRITIN | write, manual entry |
| 57432 | PEWP | write, programmed entry |
| 57434-57442 | SEARCH | find the block whose number is in T7 |
| 57443-57502 | | write the sub-blocks |
| 57503-57511 | CKSUM | checksum routine |
| 57512-57526 | | write error and write exits |
| 57527-57557 | RESTOR | restore the registers saved by CALL's SAVE |
| 57560-57571 | LOC | return point of a manual write |
| 57572-57611 | READIN | read, manual entry; PERP (57611) programmed entry |
| 57612-57672 | | read the sub-blocks, read errors and exits |
| 57673 | BLKNO | the block number last searched for |
| 57674 | NEXEND | last address of the current sub-block |
| 57675-57677 | | entry table: CKSUM, WRITIN, READIN |

Fixed addresses outside MAIN: CONTRL 63, SPSV 64, SAIL 51 (CALL's saved
IL), SAP2 57 (return address), XCWD 126, the save area 40-65, and CALL's
SAVE at 57727. TOPNO = 57377 and BOTNO = 10: MAIN writes and reads memory
10-57377, everything below itself.

## Calling (from CALL)

CALL saves the registers, reads MAIN into 57400-57677 and jumps to 57676
(write) or 57677 (read). The block number is in T7:

- **T7 > 0: programmed entry.** WRITIN goes to PEWP (`IF(PNZ)TRA
  @PEWP-1,CC+1`, which lands on PEWP because of the CC+1), READIN to
  PERP. MAIN does the transfer and returns through SAP2 with a code in T7. In
  the read the return is `TRA @*SAP2`; in the write it is
  `TRA @*SAP2,CC+1`, one word further.
- **T7 <= 0: manual entry.** MAIN halts with the ARROW word in U and the
  last block number (BLKNO) in IL, for the operator.

### Return codes in T7

| T7 | Meaning | Where |
|---|---|---|
| 0 | done (write: `EX Z SLF @40000,U->T7` at 57521; read: `Z TRA RESTOR,U->T7` at 57652, and `Z SPF @*SAPF,U->T7` at 57656) | |
| -1 | no such block (`NOBLKX -I TRA @RESTOR,U->T7`, 57517) | write and read |
| -2 | unable to write after the retries (`WRITEX LT7 -@2`, 57524) | write only |

Each exit restores the registers (RESTOR: lights cleared, then SL, IL,
ML, TL, X, TT, FT, R, U, T4-T6, B1-B6, PF from 40-62) and then goes
`TRA @*SAP2,CC+1` (NOBLKX, EX, WRITEX: one word past the return
address, also for a -1 from a read) or `TRA @*SAP2` (normal read exit). U is restored from SU, T7 is not, so the code is left in T7. A
read that fails does not return: it halts with NO (below).

### Block numbers

SEARCH (57434) accepts 1 <= T7 <= HIBLK:

```
SEARCH  T7   IF(PNZ)SKP  @HIBLK      57434  07 06150 00 4000 00040
        T7   IF(POS)SKP  @LOBLK      57435  07 02110 00 4000 00001
             TRA         @NOBLKX     57436
```

HIBLK = 40 and LOBLK = 1 are EQUs, so the limit lives in the address field
of 57434 (00040) and the lower limit in 57435 (00001). MAIN accepts 40
(octal, 32 decimal) blocks. In the emulator 1 - 1 is +0 (POS), so block 1
is accepted, and 40 - 40 is not PNZ, so 40 is accepted; 41 and 0 give -1.

## Tape layout MAIN expects

MAIN only searches for markers and writes or reads words between them. The
markers must already be on the tape (MARK writes them):

- 201 before MAIN and 377 before CALL are used by CALL and BOOT, not by
  MAIN.
- Each block starts with a marker equal to its block number (1-40). To
  reach block n, SEARCH searches backward for marker n if n is less than
  BLKNO (`T7 IF(POS)SKP BLKNO`, then `SMZ,BCK,MTU T7`), then forward for
  marker n (`SMZ,MTU T7`), and sets BLKNO := n. The marker value is the
  low 8 bits of S, so block numbers above 377 could not work anyway.
- Inside a block, sub-block k (k = 1, 2, ...) follows marker 377 - k:
  376, 375, 374, ... B1 starts at 0 and is counted down by 1 per
  sub-block, and `SMZ,MTU @B1` searches for the low 8 bits of B1 as a
  15-bit ones' complement number (77776 -> 376, 77775 -> 375, ...). Before
  each sub-block MAIN searches forward for its marker.
- Sub-blocks end on BLKLEN = 10000 (octal) boundaries, starting at
  BOTNO = 10 (NEXEND starts at BLKLEN-1 = 7777): 10-7777, 10000-17777,
  20000-27777, 30000-37777, 40000-47777 and 50000-57377 (cut at TOPNO =
  57377, 7400 words). So a full block is six sub-blocks, after markers
  376-371. SL1 (SL 40000) is turned on for the last sub-block. MAIN
  never looks for 370; MARK never writes it (see `mt-mark.md`).
- On tape each sub-block is its words followed by one checksum word:
  the write writes length + 1 words from the sub-block's first address,
  with the checksum (from CKSUM, in T4) put temporarily into the word
  after the sub-block (saved in R and put back after). A read reads length
  + 1 words, so the checksum lands in the word after the sub-block, which
  for the last sub-block is 57400, MAIN's spare first word.

## Write (WRITIN 57404, PEWP 57432)

For each sub-block: search forward for its marker (B3 := 0), checksum it,
write it (`WDZ,MTU`, B3+1), search back and forward over its marker again,
turn off IL7 and read it back without storing (`RDZ,NST,MTU`), and test IL7:

```
        Z    LDR         -@RMTE      57472
             IF(NUL)SKP  IL          57473
             TRA         @WRITER     57474
```

IL7 off: go on to the next sub-block, or after the last to EX (T7 = 0).
IL7 on: WRITER (`B3 IF(NNZ)SKP @TRYS`, TRYS = 5) backs up over the marker
and writes again while B3 < 5. After the fifth failed write it goes to
WRITEX: T7 = -2.

## Read (READIN 57572, PERP 57611)

For each sub-block: search forward for its marker (B3 := 0), then at
THERE turn off IL7 (`ILF @RMTE`), turn on ML 400 (`MLN @RMTEBR`, RMTEBR =
400, its meaning is not known), FT := first address, read length + 1 words
(`RDZ,MTU`, B3+1), turn ML 400 off, and test IL7 the same way (57627-57631).

- IL7 on: READRR backs up over the marker and reads again while B3 < 5
  (TRYS). After that it goes to the checksum test anyway.
- CHEKS: CKSUM over the words read and the checksum word. T4 = 0 (NUL)
  means good: go on to the next sub-block (TEST, NORMAL) or, after the
  last, to the normal read exit.
- Checksum bad: back up over the marker; while B3 - LASTRY is not
  positive (LASTRY = 10 octal) read again from THERE. Then turn off SL,
  put NO in U and go to HALT (57574): the NO halt.

So the retry limits are 5 for IL7 (read and write) and 10 (octal) reads
in all for checksum errors. As in CALL, a difference of zero counts as
negative or positive depending on how the adder makes it.

CKSUM (57503) runs with ML 4000 on (`MLN @ATRBAR`, the tag indicator
suppression light, ML4). It sums the words with `SB2,ERM` repeating
`SYD (B5+1)+B6` (the parenthesized part is ignored by the assembler).

The normal read exit (57652) clears T7, then if CONTRL (63) is nonzero
it calls the routine whose address is in 126 (XCWD: `TSR @*XCWD`). The
manual write entry sets CONTRL (see below); CALL's SAVE clears it.

## Halts

All halts are HTR orders with the block number BLKNO in IL (`ILF @77777`,
`ILN @*BLKNO`):

| Halt | U | HTR at | CONTINUE goes to |
|---|---|---|---|
| Read arrow (manual read) | ARROW | 57576 (`HTR GO,U->T5`) | GO, 57601 |
| Read NO (checksum failed) | NO | 57576 | GO, 57601 |
| Write arrow (manual write; also after a -1 return) | ARROW | 57411 (`HTR @ONWD,U->T5`) | ONWD, 57420 |
| Write NO (unable to write, T7 = -2) | NO | 57411 | ONWD, 57420 |

- ARROW = `002522222222222222` at 57402.
- NO = `000007421700255200` at 57401.

At the read halt (GO): if SL1 (SL 40000) is on, MAIN goes to WRBOOT, a
manual write that returns to 23 (BOOT's PF), so after BOOT the operator can
switch to writing. Otherwise T7 := SL; if SL is zero, T7 := IL, the block
number shown. Then the read runs as a programmed read, with SPSV := the
caller's return and SAP2 := REDOUT (`CLA @REDOUT`, `LDR-> SAP2`,
`R STO @SPSV`). So a manual read does not return to the caller:

- After a good read the normal exit goes to REDOUT (57666): SAP2 := SPSV
  again, the registers are saved again (TRA @SAVE) and MAIN goes back to
  the read arrow halt (HEWEGO). The operator reads another block or
  leaves by hand.
- After a -1 (no such block) the exit is `TRA @*SAP2,CC+1`, which lands
  one word past REDOUT, at 57667 `STO @SAP2`, skipping `CLA SPSV`. So
  SAP2 gets U (restored from SU) instead of the caller's return, then the
  arrow halt follows. This looks like a quirk of the program; noted for
  Task 6.

(AUX CC+1 on a TRA adds 1 after the transfer, as in the emulator. That is
why WRITIN jumps to `PEWP-1,CC+1`: taken, it lands on PEWP; not taken,
the CC+1 skips 57405.)

At the write halt (ONWD): if the operator changed U, the new U is stored in
CONTRL (the routine at (126) is then called after a later normal read).
SL1 is turned off, and T7 := SL, or IL if SL is zero. Then the write runs
with SAP2 := LOC. After it, LOC returns to the caller (through SPSV) if T7
>= 0. Otherwise it saves the registers again and halts at 57411: with the
arrow for T7 = -1 (no such block), with NO for T7 = -2 (unable to write).

## Checked

- `uv run pytest tests/asm_test.py -k mt-main`: the source reassembles to
  the octal word for word.
- `uv run r1 disasm programs/mt-main.oct`: set-up register, operation,
  AUX, IM/BM and address agree with the source line by line.
- Every label in the symbol table (pages 38-39) has the value the
  assembler gives.
- Self-loaded with `r1 run programs/mt-main.oct`, it stops at `HTR Z`
  (57700).
- Not run against a tape yet (Task 6).

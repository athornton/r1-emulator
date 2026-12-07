# Rice Magnetic Tape System MARK program

- Source: `sources/102726236.pdf` (the Magnetic Tape System listings).
  PDF pages 46-47 are the assembler listing ("TAPE SYSTEM MARK PROGRAM",
  1/03/68 10.08, printed as 1/03/65; on page 46 the 5 is overwritten in
  pencil), page 48 the octal ("PROGRAM 0", its date stamp cut off at the top of
  the page) and pages 48-49 the symbol
  table.
- `mt-mark.ap1` is the source and `mt-mark.oct` is the octal. The octal
  was typed from the scan separately from the source. `r1 asm` turns the
  source into the octal word for word, and `tests/asm_test.py` checks
  this. Every label in the symbol table has the address `r1 asm --symbols`
  gives (MARK 57300, WRITE 57305, WRTLP 57322, CKER 57330, OUT 57350).
- The procedure is from the 1967 manual, "Tape Preparation" (MARK) and
  "Tape Format".

## Which version

| PDF pages | Assembled | MTU | Unit |
|---|---|---|---|
| 21-22 (source), 23 (octal), 23-24 (symbols) | 1/03/68 10.10 | 300 | 3 |
| 46-47 (source), 48 (octal), 48-49 (symbols) | 1/03/68 10.08 | 200 | 2 |

The transcription is 10.08, the unit 2 copy, to go with the unit 2 MAIN,
CALL and BOOT. The two octal pages agree word for word apart from the unit
digit in the tape orders (64220/64200 against 64320/64300).

MARK agrees with MAIN and CALL on every shared value:

| MARK's EQU | Value | MAIN / CALL |
|---|---|---|
| MAIN, MAINLN | 57400, 300 | MAIN's ORG and length; CALL's MAIN, MAINLN |
| CALL, CALLEN | 57700, 70 | CALL's ORG; BOOT reads 70 words after 377 |
| SAVE | 57727 | CALL's SAVE |
| BLKNO, NEXBLK, NEXEND, CKSUM | 57673, 57403, 57674, 57675 | MAIN's labels (CKSUM is the entry-table word) |
| BOTNO, TOPNO, BLKLEN | 10, 57377, 10000 | MAIN's EQUs |
| HIBLK, LOBLK | 40, 1 | MAIN's EQUs |
| SAP2, SU | 57, 65 | the save area |
| markers | 201, 377, block number, 376 down | CALL's MANMRK 201, BOOT's 377, MAIN's SEARCH and B1 count |

## Purpose

MARK writes a whole system tape: 40 (octal) blocks, each holding a copy
of MAIN and CALL and the contents of memory 10-57377. It does not check
the writes. From the manual: "fills all blocks with the same content,
does not check for bad areas on the tape or for unsuccessful writing",
and the system written may not use memory above 57277.

## Procedure (1967 manual, Tape Preparation)

1. Load the system to be written: clear memory with the CLEAR tape and
   load SPIREL from paper tape, or load SPIREL from magnetic tape, or load
   some other system.
2. Self-load CALL for the transport to be used. It stops with
   (I) = `Z HTR Z`.
3. Self-load MAIN for the same transport. It stops with (I) = `Z HTR Z`.
4. Self-load MARK for the same transport. It stops with
   (I) = `HTR 57300`.
5. Turn off the NOT WRITE light and CONTINUE. The tape is marked, and the
   machine halts as for a manual READ. Normally 40 (octal) blocks are
   written. B1 holds the number of the block being written, and the
   program may be stopped short of 40 blocks.

MARK does not rewind or search: it writes from wherever the tape is. The
procedure does not say to rewind first.

## What MARK does, from the code

```
57300 MARK   TRA @SAVE              save the registers in 40-65 (CALL's SAVE)
57301        CLA @EXIT ; STO @SAP2  SAP2 (57) := 23
57303      Z STO @SU                SU (65) := 0
57304        SB1 @LOBLK             B1 := 1
57305 WRITE  WMZ,MTU @201           marker 201
57306     B1 STO @BLKNO             BLKNO (57673, inside MAIN) := B1
57307        STT @MAIN ; WDZ,MTU @MAINLN   300 words from 57400 (MAIN)
57311        WMZ,MTU @377           marker 377
57312        STT @CALL ; WDZ,MTU @CALLEN   70 words from 57700 (CALL)
57314        WMZ,MTU @B1            marker = block number
57315        SB3 @376               B3 := 376
57316-57321  NEXBLK := 10, NEXEND := 7777
57322 WRTLP  WMZ,MTU @B3,B3-1       marker B3 (376, 375, ...), then B3 - 1
57323-57327  if NEXEND > TOPNO: NEXEND := 57377 and SL1 (40000) on
57330 CKER   CKSUM over NEXBLK..NEXEND (MAIN's routine at 57675)
57334-57337  put the checksum (T4) in NEXEND+1, write NEXEND-NEXBLK+2
             words from NEXBLK (TT := NEXBLK, WDZ,MTU @B2), put the old
             word back (STO,WTG, with its tag)
57340        SB2,ERM @MARKS         repeat the next order with B2 = 4
57341        WMZ,MTU @LOTMRK,B2-1   marker 330, four times
57342        IF(SLF)SKP @40000 ; TRA @OUT   last sub-block (SL1 on): OUT
57344-57347  NEXBLK := NEXEND+1, NEXEND := NEXBLK+7777; TRA WRTLP
57350 OUT    SLF @40000
57351     B1 IF(POS)SKP @HIBLK,B1+1 B1 - 40 >= 0: skip; B1 := B1+1
57352        TRA @WRITE             next block
57353      Z TRA @CALL,U->T7        T7 := 0, go to CALL's READ entry
57354        HTR @MARK              self-load start word
```

`21601` (57344, 57346) is written as a bare octal operation in the
listing; the disassembler calls it RPA. `STO,WTG` (57337) disassembles as
FST.

### The tape MARK writes (for Task 6)

Starting where the tape is, for each block n = 1, 2, ..., 40 (octal):

1. marker 201
2. 300 (octal) words: MAIN, 57400-57677, with BLKNO (57673) = n. Each
   block's copy of MAIN knows its own block number.
3. marker 377
4. 70 (octal) words: 57700-57767. CALL is only 57700-57760, so the last
   7 words are whatever is in 57761-57767.
5. marker n (the block number, low 8 bits of B1)
6. six sub-blocks, each a marker, the data words, one checksum word, and
   four 330 markers:

   | Marker | Addresses | Words on tape (octal) |
   |---|---|---|
   | 376 | 10-7777 | 7770 + 1 |
   | 375 | 10000-17777 | 10000 + 1 |
   | 374 | 20000-27777 | 10000 + 1 |
   | 373 | 30000-37777 | 10000 + 1 |
   | 372 | 40000-47777 | 10000 + 1 |
   | 371 | 50000-57377 | 7400 + 1 |

   Each is followed by `330 330 330 330`.

Nothing else is written between blocks: the last 330 of block n is
followed by the 201 of block n+1. After block 40 there is nothing: the
tape ends with the four 330 markers of block 40's last sub-block.

Differences from the 1967 manual's "Tape Format" drawing: the drawing
shows a 370 marker after the last sub-block (50000-57377) and no 330s.
This MARK never writes 370 (B3 is left at 370 after the 371 write and the
block ends), and writes four 330 markers (LOTMRK, MARKS = 4) after every
sub-block. MAIN never searches for 370 or 330, so both forms read the
same. The four-time repeat is the emulator's reading of `SB2,ERM` with
B2-1 counting down to zero; the hardware may differ by one.

The sub-block address ranges agree with the drawing and with MAIN's own
code (both start with NEXEND = BLKLEN-1 = 7777). The table in
`mt-main.md` that gives 10-10007, 10010-20007, ... is wrong.

In the emulator a full 40-block tape is 787168 items (decimal): 32
blocks of 24599 = 3 markers (201, 377, n) and 192 + 56 words for the
system programs,
6 sub-block markers, 24 330 markers and 24318 data and checksum words.

### Block count and B1

- The block count is `HIBLK EQU 40`, so it lives in the address field of
  **57351** (`41 02110 21 4000 00040`, `B1 IF(POS)SKP @HIBLK,B1+1`).
  Change that word's address to write fewer or more blocks.
- The first block number is `LOBLK EQU 1`, in the address of 57304
  (`SB1 @LOBLK`).
- B1 is the block being written. After the last block it is 41.

### The save area in every block

MARK first calls CALL's SAVE (registers to 40-62, lights to 50-56), then
sets SAP2 (57) := 23 and SU (65) := 0. The blocks hold memory from 10 up,
so every block carries this save area. When MAIN reads a block back it
reads the save area too, and its RESTOR then restores the registers
saved at MARK time and returns through SAP2 = 23 (BOOT's PF, the SPIREL
entry). In a scratch run, MAIN's programmed read of block 5 went to 23
after the read.

### At the end

`Z TRA @CALL,U->T7` goes to 57700 with T7 = 0. CALL's READ stores PF
(57333, from the last `TSR @CKSUM`) in SAP2, saves the registers, searches
back for 201 (block 40's), reads that copy of MAIN and goes to READIN with
T7 = 0: the manual read. MAIN halts at 57576 with ARROW in U and IL = 40
(BLKNO of block 40's copy). This is the "halt as for manual READ" of the
procedure. The tape is left just after block 40's MAIN copy.

This needs CALL's two entry words intact. With our self-loading helper,
MAIN's last word `HTR Z` is stored at 57700 and 57701 (see `mt-main.md`),
so after the manual's loading order (CALL, then MAIN) MARK would stop at
an `HTR Z` at 57700 instead.

### Loading

MARK is 55 (octal) words at 57300-57354; the last, `HTR @MARK` at 57354,
is the paper-tape start word. Self-loaded with our helper, it is stored
at 57354 (where it already is) and again at 57355, which nothing uses
(MAIN starts at 57400). The machine stops with `HTR 57300` (CC = 2, the
order obeyed from U), and CONTINUE starts MARK at 57300, as the manual
says. Nothing of CALL or MAIN is touched.

MARK needs CALL in memory (it enters SAVE at 57727 and ends at 57700)
and MAIN (it writes MAIN from 57400 and calls CKSUM at 57675).

## Checked

- `uv run pytest tests/asm_test.py -k mt-mark`: the source reassembles to
  the octal word for word.
- `uv run r1 disasm programs/mt-mark.oct`: set-up register, operation,
  AUX, IM/BM and address agree with the source line by line.
- A scratch run (not in the test suite) with MAIN, CALL and MARK loaded,
  memory 10-57377 filled, a blank tape on unit 2 and SAVE's `TRA @*P2`
  patched round (the known P2 sign-extension bug), started at 57300:
  it wrote the tape above and halted at the manual read arrow (57576,
  IL = 40). MAIN then read block 5 back with a programmed read: all data
  matched and the checksums passed (T7 = 0).

## Nothing unreadable

Both octal pages are clean, and the source reassembles to the typed
octal.

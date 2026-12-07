# Rice Magnetic Tape System BOOT

- Source: `sources/102726236.pdf` (the Magnetic Tape System listings).
  PDF page 51 is the assembler listing (1/20/66 16.26) and page 52 the
  octal (1/20/66 16.26) with the symbol table (MTU = 200, L1 = 57401).
- `mt-boot.ap1` is the source and `mt-boot.oct` is the octal. The octal was
  typed from the scan separately from the source. `r1 asm` turns the source
  into the octal word for word, and `tests/asm_test.py` checks this.

## Which version

The listing holds two copies of BOOT, and they differ only in the tape unit:

| PDF pages | Assembled | MTU | Unit | Notes |
|---|---|---|---|---|
| 26 (source), 27 (octal, 1/20/66 16.23) | 1/20/66 16.22 | 300 | 3 | pencilled "on Paper Tape" and the notes below |
| 51 (source), 52 (octal) | 1/20/66 16.26 | 200 | 2 | clean |

The transcription is the unit 2 copy (16.26), because the only CALL in the
listing that works is the unit 2 one (8/09/68 16.47; see `mt-call.md`), and
BOOT must read CALL from the same unit. The listing is two sets, each with
one unit: pages 4-27 are MAIN 8/06/68 15.24, CALL 8/09/68 16.45, MARK
1/03/68 10.10 and BOOT 16.22, all unit 3. Pages 29-52 are MAIN 8/06/68
14.57, MARK 1/03/68 10.08, CALL 8/09/68 16.47 and BOOT 16.26, all unit 2.

To get the unit 3 copy (16.22), change `MTU EQU 200` to `MTU EQU 300`. Its
octal (page 27) has 66340, 66300 and 65300 in the op fields of 57400, 57401
and 57404, and is otherwise the same word for word.

## Handwritten notes (on the 16.22 copy, page 26)

- "on Paper Tape", next to the ORG.
- Against `SFT 57700,I->PF` (57402), with an arrow: "F3 doesn't work if
  machine is cold".
- Under it: "PF = 57404". This seems to be a note of the PF value at which
  to restart by hand. It is not a correction to any word.

## What it does

BOOT is 13 words at 57400-57414, loaded from paper tape with LOAD. It reads
CALL from tape unit 2 and starts it:

1. `SMZ,MTU+40 @377`: search backward on unit 2 for marker 377.
2. `L1 SMZ,MTU @377`: search forward for marker 377, which leaves the tape
   just after it.
3. `SFT 57700,I->PF`: FT := 57700 (and PF := 57700). `PF ILF 400,I->PF`:
   turn off IL7, the tape error light, and PF := 400, the IL7 mask.
4. `RDZ,MTU @70,U->R`: read 70 (octal) words into 57700-57767; R := U,
   which is 57700.
5. `PF AND IL,R->PF`: U := 400 AND IL, and PF := R = 57700.
   `IF(NZE)TRA L1`: if IL7 came on, go back to step 2. The retry searches
   forward for the next 377 marker. It does not search back first.
6. `LT4 4` ... `LT7 Z`: T4-T7 := 4, 5, 6, 0.
7. `PF SPF 23,U->CC`: U = PF = 57700; PF := 23 and jump to 57700, the
   READ entry of CALL. CALL then reads MAIN into 57400 (over BOOT) and goes to MAIN's READIN
   entry, 57677.
8. `TRA 57400` (57414) follows the jump and is never reached.

The tape should hold, after a 377 marker, the 70-word CALL block (49 words
of program, 57700-57760, and padding).

## Checked in the emulator

A test run (not in the test suite) put marker 377 and the 70 words of
`mt-call` on unit 2 and started BOOT at 57400. BOOT read CALL into
57700-57767 word for word and jumped to 57700 with PF = 23. The emulator
never turns on IL7, so the retry loop was not exercised.

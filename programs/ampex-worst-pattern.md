# AMPEX: worst pattern test for the Ampex memory

- Listing dated 6/16/65 17.56 (source, PDF pages 9-10) and 17.57 (symbol
  table and octal, PDF pages 11-12). Handwritten operating notes on page 8,
  titled "Worst pattern test for Ampex memory". Author not given.
- "AMPEX" is the Ampex core memory, not magnetic tape. The program uses no
  tape orders.
- File: `ampex-worst-pattern.oct`, 92 words, 50000-50133.

## Purpose

Writes a two-word pattern (T4 with tag B4, T5 with tag B5) through
addresses 10-37777 and then reads back the 4K banks chosen by the sense
lights, printing any word whose value or tag differs.

Which pattern a location gets depends on the address: WLOOP takes
B1 AND 302 and BCT counts its bits, so the parity of address bits 2, 7
and 8 (octal 302) picks T4 or T5.

## Loading and running (from the page 8 notes)

1. Self-loading to 50000. CLEAR and LOAD; an HTR (at 50000) occurs at once
   after the tape is read.
2. Type the pattern into T4, B4 and T5, B5. B4 and B5 are 0-3 and give the
   tag for (T4) and (T5). Turn on SL5 to write. Choose the banks to check:
   SL1 first 4K (10-7777), SL2 second (10000-17777), SL3 third
   (20000-27777), SL4 fourth (30000-37777).
3. CONTINUE. If SL5 is on, the pattern is written in 10-37777, SL5 is
   turned off, then the banks chosen by SL1-4 are checked. On an error,
   SL5 is turned on and the printer gives: the bad word in binary (columns
   1-54), its tag as three bits T1 T2 T3, a 4 or 5 for the pattern register
   expected, and the address in binary. After checking, the program
   returns to the HTR of step 1.

Needs: the line printer, SL1-SL5 and the T4/T5/B4/B5 console entries.
No SPIREL, no magnetic tape.

Program details: the check routine (CHECKS) compares with IF(NUL) against
the pattern (T6) and the tag lights IL (the pattern tag is loaded into
B2/B3 by `LUR @B4+77760`, i.e. from 77760-77763). EPRN builds the print
image at PM = 51000-51013 and prints it with `PRO @PM`. ECHECK restarts
the check after an error (TRA @PF returns from the TSR).

## Checks done

- All 92 words disassemble to the source line's register, operation,
  modifiers and AUX (`uv run r1 disasm`).
- Every label address in the symbol table (page 11) agrees with the word
  positions, and the M fields of the listing's symbolic annotations
  (STORE4 50126, CHECKS 50055, EPRN 50075, PM+n, ...) agree.
- CC-relative words 50014 and 50120 (`4001 00001`) go to 50016 (S5) and
  50122, the instruction after the T4 store, as the source intends.
- Source/octal oddity, transcribed as printed: line 130 `T6 STO PM+13` has
  no `@`, but word 50122 has the immediate bit (`4000`), like every other
  STO in the program. The assembler presumably sets it for stores.
- Line 116 `LRS @d21` assembles to 00025 (21 decimal); line 123
  `LRS @33` to 00033.

## Emulator run

`uv run r1 run programs/ampex-worst-pattern.oct` boots and halts at the
HTR at 50000 (CC=50001), as the notes say. Driving it further from a
script (T4=525...52, B4=1, T5=252...25, B5=2, SL1+SL5, CONTINUE): it
wrote 10-37777 with the tagged patterns, turned SL5 off, checked bank 1
with no output and came back to the HTR. After flipping one bit at 1234
and pressing CONTINUE again it printed one line: the word in binary with
the bad bit, `010` (tag 2), `5`, and `000001010011100` (01234), turned
SL5 on and halted at the HTR again. That is what the notes describe.

## Unreadable

Nothing. The printer's 0 has a gap at the top and its 2 looks like `?`,
but every digit is unambiguous in context and agrees with the cross-checks.

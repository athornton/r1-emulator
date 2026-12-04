# *227 MERGE (SPIREL library)

- Source: `sources/102726235.pdf`. PDF page 157 is the section title,
  page 158 the description (Gary Sitton, March 1964), page 159 the
  assembler listing (9/10/64 9.48, `REM MERGE *B1 WITH *B2 AND STORE IN
  *B3, ASSUMES BOTH ARE SORTED.`), page 160 the octal ("PROGRAM 227")
  with its symbol table.
- File: `spirel-227-merge.oct`, 37 words with relative addresses 1-45
  (octal). The description says "41 octal"; the listing has 45.
- The number *227 is also used by an unrelated routine in
  `sources/102726230.pdf`; the slug keeps the files apart.

## Calling

B1, B2 = codeword addresses of two vectors sorted in ascending order,
B3 = codeword address for the output; then `TSR *227`. The merged
vector is created as a new standard (B1-modified) vector labelled at
(B3). SL and X are pushed on the B6-list and restored; all fast
registers except T7 are saved by *136/*137. It uses *126, *136 and *137.

## The call to *126 XCWD

MERGE forms a SPIREL control word in T7 and calls `TSR *126`:
`B4 ADD @B5` gives n1 + n2; `LDR CODEWD` (OCT 02 20000 00 0000 00000)
and `LRS @15` shift the length into the N field; `R BAU @B1` adds the
output codeword address (B1 holds (B3) at that point) as F. The control
word is `nnnnn 0220 0000 fffff`, which SPIREL IV.4 (Read) defines as
equivalent to `nnnnn 0120 0002 fffff`: create a block of N words
labelled by the codeword at F, B1-modified with initial index 1, and
fill it with SPIREL-generated zeros (y = 2), tag z = 0. *126 takes the
control word in T7 and changes no other fast register (SPIREL IV.1);
it returns to PF.

*126 is not in the scans. The tests use a Python stand-in that does
only this operation (take N words with `Spirel.take`, zero them, build
the codeword with `r1_emulator.spirel.codeword(n, first - 1, index=1,
modifiers=("B1",))`). It does not free an earlier array at F (STEX
storage control) and does not print SPIREL monitoring.

## How it works

The input codewords are read through the B6-list copies of B1/B2
(`LDR *B6-5`, `LDR *B6-6`) to get the lengths and first addresses.
Elements are taken from the ends (`CLA B2+B4`, `IF(POS)JMP B3+B5` with
X = 5) and stored by `CLA+42` (store at B6 and step B6 down) from the
last word of the output toward the first, so the larger of the two
current last elements goes first. LOOP1/LOOP2 copy what remains of
either input. The comparison is the floating subtract, so floating
numbers and fixed-point integers both work.

## Transcription notes

- Source line n (octal) assembles to word n-5 (lines 6-52; line 53 is
  END). No literal pool.
- All words agree field by field with the source through `r1 disasm`
  (`21742` is `CLA+42`). Symbol table: CODEWD 45, MERGE 26, LOOP1 32,
  SAVE 41, LOOP2 37, and every CC-relative target matches.
- As in *226, the faint last digit of the operation group is read as 0
  where it looks like `)`. No digit was uncertain.

## Emulator run

The scratch tests merge 200 pairs of sorted vectors of 1-30 words
(alternately floating with both signs and wide magnitudes, and
fixed-point integers in -50..50, with shared values in some pairs).
The output has length n1 + n2, is in non-decreasing order, and is
exactly the multiset of input words; B1-B6 and T4-T6 come back
unchanged.

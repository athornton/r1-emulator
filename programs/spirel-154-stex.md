# *154 STEX, storage exchange (SPIREL system program)

- Source: `sources/102726215-05-04.pdf` (*Assembly Language*, the "Coding
  Examples" section). PDF pages 56-58 are the assembler listing (assembled
  4/11/66 11.32, `REM STEX FOR SPIREL`). Pages 59-60 are the octal
  "PROGRAM 154" (4/12/66 15.27, relative addresses 1-213), and page 61 is
  the symbol table.
- `spirel-154-stex.ap1` is the source and `spirel-154-stex.oct` is the
  octal. The octal was typed from the scan separately from the source.
  `r1 asm` turns the source into the octal word for word, and
  `tests/asm_test.py` checks this.

## Storage

STEX manages the "STEX domain", which runs from the address in FIRSTEX
(101) up to, but not including, the address in LASTEX (102). Normally
LASTEX holds 17600, the bottom of the B6 list. Each block in the domain
starts with one header word:

- An **active** block's header is a back-reference: the address of the
  codeword that labels the block. The block's data follows the header, so
  the first word of data is at the header address + 1.
- An **inactive** block's header holds its length (header included) in
  bits 1-15. Its low 15 bits hold the address of the next inactive block in
  the chain, or 0 at the end of the chain.

Word 100 (STORAG) holds the total number of inactive words in bits 1-15 and
the address of the first inactive block in its low 15 bits.

## Calling

Call it with `TSR *154`. On entry, B1 holds the address of a codeword and
B2 holds a length. The program returns through PF.

1. If the codeword is not null, STEX frees its block and makes the codeword
   null. A block of codewords (`*` bit) is freed level by level. A freed
   block is marked inactive and its words are counted in (100), but it is
   not chained: STEX gets it back only by reorganizing.
2. If B2 is not 0, STEX activates a block of B2 + 1 words. It writes B1
   into the first word as the back-reference and returns the address of the
   second word in B1. It leaves the codeword null, so the caller sets it.
   B1 = 0 on return means there is no room: B2 + 1 is more than all the
   inactive words together.
3. If the first inactive block is too short, STEX reorganizes the domain
   and then takes the space. B1 = 0 on entry reorganizes without taking
   anything.

To reorganize, STEX moves every active block down to the low end of the
domain and stores each block's new address in the codeword its
back-reference names. It then updates the entries of the base address
vector (*125, which SPIREL keeps while working through levels of
control words) that point into blocks that moved. Finally it makes one
inactive block of everything left over. Unless sense light 2 is on, it
first prints a REORGANIZATION note through XCWD (*126).

STEX saves all the registers with SAVE (*136) and restores them with UNSAVE
(*137). It also saves X and T7 on the B6 list, so every register except B1
and PF is the same on return.

## Transcription notes

- The printer of the listing prints Z like 7, and B and R like P, F or E.
  The SETU column follows the octal.
- The order at relative address 65 (`TAKE` + 4) is written `NOP @Z,U->T6`
  in the listing, but its octal is 20000. NOP is 30000 in the November 1966
  manual. 20000 is the group III order that sets the tag to 0, just as ST1-ST3
  are 20010-20030, and like NOP it leaves U alone. So the April 1966
  assembler must have coded NOP as 20000. The source here gives the code
  20000 directly, which keeps NOP at the manual's 30000.
- "REORGANIZATION" (words 211-212) is in printer codes with blank = 25.
  This confirms the BCD code the assembler uses.
- The literal 000024010000000000 (word 213), the control word that XCWD
  gets for the note, comes after the BCD words, as the assembler puts
  literals after the end.

## What a correct machine does

`tests/library_test.py` sets up a domain with one inactive block, an
empty base address vector (its first word points just past the last
entry, so an empty vector's first word points at the second word), and
sense light 2 on. It then checks four things:

- Allocation from the first inactive block, with the registers restored.
- Freeing a codeword's block.
- B1 = 0 on return when there is no room.
- Reorganization, with a moved block's data and codeword updated, both when
  space is asked for and when B1 = 0.

Entries in the base address vector are not tested.

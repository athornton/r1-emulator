# *226 SORT (SPIREL library)

- Source: `sources/102726235.pdf`. PDF page 153 is the section title,
  page 154 the description (Gary Sitton, February 1964), page 155 the
  assembler listing (9/10/64 9.45, `REM SORT *B1 AND STORE IN *B1.`),
  page 156 the octal ("PROGRAM 226", 9/10/64 9.46) with its symbol table.
- File: `spirel-226-sort.oct`, 55 words with relative addresses 1-67
  (octal). The description gives the length as "64 words octal"; the
  listing has 67.
- The number *226 is also used by an unrelated routine in
  `sources/102726230.pdf`; the slug keeps the files apart.

## Calling

B1 = codeword address of the vector, then `TSR *226`. The vector is
sorted in place, smallest first. Restriction (p. 154): the vector must
hold no tag-1 words. All registers are saved and restored by *136/*137
except T7 and X; *136 SAVE and *137 UNSAVE are the only programs used.

The octal page numbers words from 1, as in the pilot; every internal
reference is CC-relative except the trap location (`STO @15`) and the
special registers (X = 77775, P2 = 77774).

## How it works

Comparisons are `Ti IF(NEG)SKP` / `IF(POS)JMP` with a memory operand,
which form Ti - operand with the floating subtract. Fixed-point
integers (plus-zero exponent) therefore order correctly too, as do
negative numbers and floating values of any exponent.

The program stores tag 1 on vector words (`CLA,ST1→`, op 21711) to mark
the ends of runs, puts `STORE`'s absolute address in trap location 15
(the tag-1 arithmetic trap), and turns the trap light on (`TLN @40000`).
Fetching a tagged word as an operand traps to STORE. At the end the trap
is turned off (`TLF @40000`) and `CLRTAG` (a repeated `CLA→ ... MLF
@4000`) rewrites the vector without tags. That is why the input may hold
no tag-1 words. The emulator run takes about n²/2 steps, in line with
the "N² × 10⁻⁴ seconds" on page 154.

## Transcription notes

- Source line n (octal) assembles to word n-3 (lines 4-72; line 73 is
  END). There is no literal pool: `@(Z)` assembles as address 0.
- Every word was checked field by field against the source with
  `r1 disasm`; all agree (`20002` and `21711` are printed by the
  disassembler as raw operation codes; the source names them `20002`
  and `CLA,ST1→`). The symbol table (TEST 54, SAVE 64, STORE 32,
  RESET 23, SORT 25, FINE 52, CLRTAG 62) matches every CC-relative target.
- The last digit of the five-digit operation group is printed
  faintly, often looking like `)`. It is read as 0 throughout, which
  gives the source's operations; where it is 1-7 (e.g. 43005 STX, 42003
  TLN, 42007 TLF, 42006 MLF) it is legible and agrees with the source.
- No digit was uncertain after that check.

## Emulator run

The scratch tests sort 200 random vectors of 1-43 words (alternately
floating, with magnitudes 10⁻⁵ to 10⁶ and both signs, and fixed-point
integers in -1000..1000), each with duplicates and a zero added. Every
output is in non-decreasing order and is a permutation of the input
words (exact word multiset); no tags are left on the vector; B1-B6 and
T4-T6 come back unchanged.

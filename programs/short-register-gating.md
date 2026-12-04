# TEST SHORT REGISTER GATING (operating table only, no listing)

Source: "Operating notes" (CHM 102726208), PDF pages 19-24. Typed, dated
1/10/61 (page 19). The sheets are numbered 1-6 by hand (page 19 has a mark
in the corner; pages 20-24 carry 2-6).

**No program words appear on these pages**, so there is no `.oct` file.
The pages are a cover sheet and a six-column operating table. The program
tapes themselves (loaded with 'LOAD') are not in the scan here. The only
octal on the pages is the expected contents of I at each stop, recorded
below. Pages 18 and 25 belong to other programs (page 25 is a 06/25/6x
tape listing that starts with a loader word; it is not part of this table).

## Purpose (page 19)

The series exercises:

- B-series registers <-> B-adder in F3, incrementing and decrementing by 1;
- special registers 77774-77777 (P2, X, TT, FT) <-> U in F1, F2, counting
  up and down;
- B-series registers <-> U in F1, F2, counting up and down.

## How every test is run

The table columns are: test routine; to run initially; indication of a
successful test; proper stop conditions (I)/(CC); to repeat if stop
conditions proper; to repeat if not proper; requirements.

- Run initially: 'LOAD' (self-loading tape, one tape per test).
- Stop proper: 'CONTINUE' repeats the test.
- Stop not proper: start from the (CC) given (4 or 5 or 6).
- "Requirements" says which hardware must work: in every test "Instructions
  T4-T7", i.e. the test program runs out of the fast registers T4-T7
  (addresses 4-7). A stop with (CC)=00010 is therefore a halt order held in
  T7. A restart at (CC)=4 or 5 re-enters the loop in T4 or T5.

## The table

Stop words are written on the sheet as `(I)=xx-xxxxx-xx-xxxx-xxxxx`, the
listing groups SETU OPN AUX IM/IA/BM M. Disassembly by `uv run r1 disasm`
(the emulator's 1966 decoding) is given for reference.

### Group 1: count in F3 vs U in F2 (pages 20-22)

| Test | Success indication | (I) at stop | (CC) | Restart if bad | Requires |
|---|---|---|---|---|---|
| CC UP | Manual stop while counting; (U)=(CC) (see note) | 00 00000 00 0000 00005 | 00001 | CC=5 | T4-T7, 77777, store to FT, counting of adder |
| CC DOWN | Manual stop while counting; last 15 bits of (U)=(CC) | 00 00000 00 0000 00006 | 00001 | CC=6 | T4-T7, 77777, 77767, store to FT, counting of adder |
| B1 UP | Program stop; (U)=77777 | 01 00000 30 4002 77777 | (not given) | CC=4 | T4-T7, counting of adder |
| B1 DOWN | Program stop; (U)=007-700000 | 01 00000 30 4002 77777 | 00010 | CC=4 | same |
| B2 UP / DOWN | same as B1 UP / DOWN | 01 00000 30 4004 77777 | 00010 | CC=4 | same |
| B3 UP / DOWN | same as B1 | 01 00000 30 4010 77777 | 00010 | CC=4 | same |
| B4 UP / DOWN | same as B1 | 01 00000 30 4020 77777 | 00010 | CC=4 | same |
| B5 UP / DOWN | same as B1 | 01 00000 30 4040 77777 | 00010 | CC=4 | same |
| B6 UP / DOWN | same as B1 | 01 00000 30 4100 77777 | 00010 | CC=4 | same |
| PF UP / DOWN | same as B1 | 01 00000 30 4200 77777 | 00010 | CC=4 | same |

For both CC tests a NOTE says: improper (I) denotes store to FT not
working. The CC tests have no program stop; the operator stops the machine
by hand while it counts and compares U with CC.

The stop word for Bn is the same order with only the B-modifier bit
changed (0002 B1, 0004 B2, 0010 B3, 0020 B4, 0040 B5, 0100 B6, 0200 PF),
which matches the BM bit order in `docs/isa.md`. Disassembly:
`HTR @-0+Bn, CC+X` (SETU 01, OPN 00000 = HTR, AUX 30, immediate, M=77777).

"(U)=007-700000" for B1 DOWN is read as written; it probably abbreviates a
word with 007 at the top and the rest 7s then 0s, by analogy with the
"007--7" notation below. It is not a full 18-digit word.

### Group 2: special registers, count in F2 vs B1 in F3 (page 22)

| Test | Success indication | (I) at stop | (CC) | Restart if bad | Requires |
|---|---|---|---|---|---|
| P2 UP / DOWN | Program stop; (U)=007--7 | 01 00000 00 4000 00004 | 00010 | CC=4 | T4-T7, B2->U, counting of adder, counting of B1 |
| X UP / DOWN (the DOWN row says "in P2", a typo for F2) | same as P2 | 01 00000 00 4000 00004 | 00010 | CC=4 | same |
| TT UP / DOWN | same as P2 | 01 00000 00 4000 00004 | 00010 | CC=4 | same |
| FT UP / DOWN | same as P2 | 01 00000 00 4000 00004 | 00010 | CC=4 | same |

Disassembly: `HTR @4`. "(U)=007--7" is the sheet's shorthand, read as
00 7 followed by all 7s (i.e. 007777...7, the low 15 bits all ones and
the bits above them a sign extension), not a literal word.

### Group 3: B registers, count in F2 vs another B in F3 (pages 23-24)

| Test | Pair in F3 | (I) at stop | (CC) | Restart if bad |
|---|---|---|---|---|
| B1 UP / DOWN | B2 | 41 00000 51 4000 00005 | 00010 | CC=5 |
| B2 UP / DOWN | B1 | 42 00000 52 4000 00005 | 00010 | CC=5 |
| B3 UP / DOWN | B4 | 43 00000 53 4000 00005 | 00010 | CC=5 |
| B4 UP / DOWN | B3 | 44 00000 54 4000 00005 | 00010 | CC=5 |
| B5 UP | B6 | 45 00000 55 4000 00005 | 00010 (pencilled in) | CC=5 |
| B5 DOWN | B5 (as typed; B6 intended) | 45 00000 55 4000 00005 | 00010 | CC=5 |
| B6 UP / DOWN | B5 | 46 00000 56 4000 00005 | 00010 | CC=5 |
| PF UP / DOWN (UP row typed "BF") | B1 | 47 00000 57 4000 00005 | 00010 | CC=5 |

All: 'LOAD', program stop with (U)=007--7, 'CONTINUE' to repeat,
requirements T4-T7. Disassembly: `Bn HTR @5, R→Bn` (SETU 4n = Bn->U,
AUX 5n). In 1961 notation AUX 5n most likely means U->Bn; the emulator
names it R→Bn following the 1966 manual. Not resolved here.

## Readings and doubts

- All stop words were read from the 200 dpi renders
  (`sources/pages/g2-019.png` .. `g2-024.png`) and are clean typed digits.
  The one leading "0" of "00-4000-00004" in P2 DOWN and X UP is struck
  over by a typed character; it reads 00.
- COUNT CC UP, success column: "(U)?(CC)" with an overstruck symbol that
  could be "=" or "≠". The CC DOWN row says "=", so "=" is likely.
- COUNT B1 UP gives no (CC); every other program-stop row gives 00010.
- COUNT B5 UP's "(CC)=00010" is handwritten; the rest is typed.

## Cross-checks

- The BM field of the group-1 stop words steps through B1..PF in the bit
  order given in `docs/isa.md`, consistent with each row's register.
- The SETU and AUX fields of the group-3 stop words (4n, 5n) name the same
  register n as the row, consistent with "count Bn in F2".
- (CC)=00010 at a halt in T7 and restarts at CC=4/5 fit a program held in
  T4-T7, as the Requirements column says.

Nothing could be run, since the programs themselves are not on these pages.

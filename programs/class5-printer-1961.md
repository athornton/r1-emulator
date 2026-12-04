# Class 5 Tests via Printer Output (1961)

Files: `class5-printer-1961.oct` (version 1) and
`class5-printer-1961-v2.oct` to `-v5.oct`.

Source: `sources/102726208.pdf`. The notes ("Class 5 Tests via Printer
Output", 25 January 1961) are on PDF page 34 and the "Table of Class 5 Tests"
on page 35. The typed octal tapes are on page 36 (version 1), page 37
(versions 2, 3 and 4) and page 38 (end of version 4, version 5). Version 1 is
the "Printer, Shift and Complement test" (notes dated January 5th 1961, page
106). Pages 107-108 give the same 42 words with handwritten addresses and
glosses, headed "REVISED PRINT TEST 1/5/61". The two copies agree digit for
digit. No author is named.

## Purpose

The program sets up a diagonal print matrix at 10000-10177 (two words per
print code). The matrix gives the codes 0 1 2 3 ... in print positions
45-108. The program prints the matrix, then shifts every row pair UR by the
amount in SL9-SL15, prints again, and repeats forever. The way UR is loaded
and stored before and after the shift is a logical (class 5) order, so a
fault shows up as a broken pattern. Version 1 is the plain shift and
complement test. Versions 2-5 replace the load orders at 230-231, 236-237
and 246-247 with the fifteen class 5 tests in the table on page 35. Operands
are 0, 1, eps0 (one 1 in 53 zeros) and eps1 (one 0 in 53 ones).

| Version | (A) SL4, SL5 off | (B) SL4 on | (C) SL4 off, SL5 on |
|---|---|---|---|
| 1 | S or U->U | Sbar or Ubar->U | Sbar or Ubar->U |
| 2 | S->U->R | S->U->R | Sbar or U->U |
| 3 | S XTR U->U | Sbar or U->U | S XTRbar U->U |
| 4 | S XTR U->U | S XTRbar U->U | S XTRbar U->U |
| 5 | Sbar XTR U->U | Sbar XTR U->U | Sbar XTR U->U |

Page 35 also gives the operand patterns, e.g. version 4 (A) `0(0)eps0 -> eps0`
in S(R)U notation. They are copied into the `.oct` headers.

## Loading and starting

Each version is a typed octal, self-loading paper tape. The first word is
the loader order `00 60001 00 4001 <origin-1>`, which is not program text
(the emulator builds its own loader):

- Version 1: loader `00 60001 00 4001 00200`, words 201-252, then the start
  transfer `00 01000 00 0000 00201` (TRA 201). Page 108 ends with
  "00end00  End of Tape".
- Versions 2-5: loader `00 60001 00 4001 00227`, words 230-252, then
  `00 01000 00 4000 00201` (TRA @201). These tapes go on top of version 1
  ("To execute later versions, press 'Reset' and 'Load Tape'"). The files
  repeat 201-227 from version 1 so that each one runs alone.

In the files the start transfer is shown at 253 so that the emulator's
self-loading boot can use it. It is typed after word 252 with its leading
zeros dropped (`100000000000201`, `100000400000201`). Version 5's line has
seven more zeros after it, probably blank tape.

Before loading, set the sense lights:

- SL2: off for alphanumeric print (64 characters), on for numeric (32).
- SL3: off for circular left shift, on for circular right shift.
- SL4/SL5: select option (A), (B) or (C) as in the table.
- SL9-SL15: the shift amount.
- SL1 off. SL6-SL8 are not used.

Loading transfers to 201. To restart, transfer to 201. To use a print matrix
other than 10000-10177, set B2 to its first address and transfer to 202.

## Correct behaviour

The program never halts. Each line printed is 64 characters (SL2 off) or 32
(SL2 on). The first line has the codes 0 1 2 3 ... in positions 45-108.
Each later line is shifted by the SL amount, in the SL3 direction, with
characters wrapping round. SL4 and SL5 should not change the output.
"On extract tests, left and right sides of the page are identical."

Emulator (`uv run r1 run`, with SL set through a small script): version 1
and all its options give the expected diagonal. A left shift of 1 moves the
line one position left per line, and a right shift of 3 wraps `?+'` round to
the left margin. SL2 gives 32 characters. SL4 and SL5 do not change the
output. Version 2 (A, B, C) and version 3 (B) print the same as version 1.
`tests/programs_test.py` checks every version and option this way.
The extract tests, version 3 (A, C) and versions 4 and 5 (all options),
print the first line normally. Later lines show the same 54-column pattern
on the left and right halves, as the notes say, because the extract leaves
the same row word in both U and R.

## Things to note

- Glosses for 201-252 are from the handwritten notes on pages 107-108,
  checked against the disassembly. CC-relative targets: 204 -> 211,
  210 -> 204, 217 -> 251, 220 -> 252, 221 -> 232, 222 -> 240, 223 -> 211,
  225 -> 236, 227 -> 244, 235/243 -> 223 and 250 -> 232. All agree with the
  glosses.
- Version 4, word 251 is split across the page break between pages 37 and
  38. Both partial views agree with `01 45055 61 4400 77770`, which is the
  same word as in versions 2, 3 and 5.
- In version 1, the decrement of B1 is in the load orders (231, 237, 247)
  and the shift orders 251-252 have no AUX. In versions 2-5 the decrement
  is in the shift orders (`... 61 ...` = B1-1) and the load orders have
  none. The two layouts are consistent.

## Orders that differ from the 1962/1966 order code

- **`50001`** (class 5, no logical operation, store option 1) is used as
  "store U" (205, 206, 233, 234). The 1962/1966 tables name no such order.
  The later code uses STO (`20001`). The emulator stores U correctly.
- **Complemented class 5 orders without a store option**: `50014` (version
  1 236/237/246/247), `53004`, `50210`, `50220`, `50224` and `50024`. AL68
  has no names for these. They run in the emulator, and `r1 disasm`
  shows them as raw octal (`45014`) or with a leading `-` for the
  complement (`-XTR`, `-SUR`). (An earlier disassembler crashed on these;
  that is fixed.)
- Store orders give their address as immediate (`@`), for example
  `STO @10+CC` and `50001 @-1+B2+B1`. The version 1 start transfer is
  **not** immediate (`TRA 201`, `00 01000 00 0000 00201`), but the version
  2-5 start transfers are (`TRA @201`). The emulator transfers to 201 in
  both cases.
- Version 1 (A) is listed in the table as "S or U->U", but the order used
  is class 2 `21700` (CLA, with SETU Z). The effect is the same.

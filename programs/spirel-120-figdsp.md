# *120 FIGDSP, Figurative Display (SPIREL system program)

- Source: `sources/102726235.pdf`. PDF page 14 is the section title,
  pages 15-16 the write-up ("FIGURATIVE DISPLAY", January 29 1963),
  pages 17-19 the character table and its pictures, pages 20-22 the
  assembler listing (`FIGURATIVE DISPLAY / JANE`, dated 2/6/63 by hand,
  with handwritten corrections), pages 23-26 the symbol table and the
  octal ("PROGRAM 120"), relative addresses 1-314.
- Files:
  - `spirel-120-figdsp.ap1` and `spirel-120-figdsp.oct`: the listing and
    the octal **as printed**, before the corrections. The source
    reassembles to the octal word for word (`tests/asm_test.py`).
  - `spirel-120-figdsp-corrected.ap1`: the listing with the corrections
    applied, each line marked `corrected`, with the printed line after it.
  - `src/r1_emulator/data/spirel-120-figdsp.oct`: what runs. It is the
    corrected source assembled, with the character table in TABLE
    (`tests/figdsp_test.py` checks both).
- SCOPE calls *120 for its axis labels. It is loaded with SCOPE (planner's
  call 138), at codeword 120 in either SPIREL.

## Calling

`TSR *120` with the data in T7, (B1) the mode, (B2) the line, (B3) the
position and (B4) the size, as p.15-16 give them:

| (B1) | field |
|---|---|
| < 0 | 5 octal digits, the rightmost 5 triads of (T7) |
| 0 | 18 octal digits, all of (T7) |
| 1 | 9 hexads, all of (T7) |
| 2 | advance the film one frame (ADV) |
| 3 | 18 decimal characters, (T7) through BINDC |
| 4 | 9 decimal characters: a float's first six and last three, `±X.XXX±XX`; an integer's last nine |

Size 0-4 makes a grid of YLIM lines by XLIM positions: 6 × 9, 12 × 18,
18 × 27, 24 × 36, 30 × 45, over the -1 to +1 square, line 1 at the top
and position 1 at the left. A field is cut where it leaves the area;
one on a line off the area draws nothing. On exit (B1), (B2) and (B4)
are kept and (B3) is advanced over the field. It saves and restores the
registers through *136 SAVE and *137 UNSAVE (`LDR @747`, `TRA *SAVE`),
and calls *155 BINDC by number for modes 3 and 4.

## How it works

Each mode puts its characters as hexads in INPUT1 and INPUT2 and the
count in B5. POSITN takes XLIM and YLIM for the size, and works out the
corner of the first cell: X = (B3) × XINCR − 1, Y = 1 − (B2) × YINCR
(B2 and B3 counted from 0 after `B3-1` and `B2-1`). It also takes the dot
spacing DINCR into T6. LOOP takes each hexad's word from TABLE, shifts it
out one bit at a time, and plots a dot (PLT, `67000`) for each 1. A row
is 6 dots and a character 9 rows. XINCR, YINCR and DINCR are tables of
five fractions, one for each size.

## Transcription notes

- The source and the octal were read from 200 dpi renders, with 300-500
  dpi crops where a digit or a mark was in doubt. The typed source was
  assembled and every word compared by eye with the octal. Every symbol
  lands where the symbol table (p.23) puts it.
- The first column of the octal pages counts the lines of another
  printing of the listing (SDEC is its line 41, the listing's line 30).
  The words are the same.
- The right-hand column of the octal (call 136) is two flags: 1 for a
  word with a label, 2 for a word that refers to a symbol. FILM, HEX,
  POSITN and EXIT show 3.
- **The printer's letters.** Its U reads as J (`SB2 Z,U->B3`, AUX 43),
  its B as 3 (`IF(NEG)SKP @B5`, printed "@35"), its Z as 7 (the tags of
  `Z LLS` and `Z BEU`), and its 6 as 4 or a delta (`LOOP -T6 ADD-> T5`,
  word 143, SETU 16).
- **CC−0.** `T7 TRA SDEC,U->T4` (word 11) jumps to the next word. The
  1963 assembler wrote that offset as minus zero, 77777, so the source
  writes `CC+77777`.
- **ER.** `SB5,ER4 B5+B3` (word 106) is SB5 with the ER bits: OPN 40035.
  The source writes it numerically.
- **NOP.** The corrections' NOP is written `WTG`: the 1963 NOP is 20040,
  as in SCOPE (`programs/genie/scope.md`).
- **Cut lines.** Word 127 (`TYLIM B2 IF(PNZ)SKP @Z,R->B4`) is cut off
  the top of p.25, and its AUX digit could be 3 or 5. The listing gives
  R→B4, AUX 54. Word 35 is cut off the top of p.24. It is the same word
  as word 15 (`Z BEU T7`), which the listing confirms.
- Listing lines 102-103 fall between pages 20 and 21. The octal gives
  word 57, `FILM 67700 @EXIT,I->CC` (ADV, then go to EXIT).
- **TABLE** (160-257) is `BSS 100`, so the octal prints it as zeros. The
  character table of p.18 (`data/scope-font-120.txt`) goes in it, word
  TABLE + code for printer code 00-76, with 77 left zero. *120 reads it
  as `T4 LDR TABLE+B1`, B1 the hexad.
- **DINCR.** The pencilled notes beside the constants say 1/54, 1/108,
  1/162, 1/216 and 1/270. The first four words are those fractions of
  the square's width 2 (that is, 2/54 ...). The fifth word,
  `000016161616161616`, is 1/288, not 1/270, in both the listing and the
  octal. It is run as printed.

## The handwritten corrections

The octal is of the program before the corrections. The corrections
rewrite the decimal paths for a BINDC that leaves its 18 characters
ready to show, with the decimal point in place (see call 137 and
`docs/genie/reconstructions.md`, `bindc-form`). The old code put the
point in itself. Each correction, by listing line:

| line | word | printed | margin | word as run |
|---|---|---|---|---|
| 36 | 20 | `Z LLS d12` | `Z LLS @d36` (a brace over 36-41) | `00 45062 00 4000 00044` |
| 37 | 21 | `LUL 6` | struck, inside the brace | NOP, `01 20040 00 4000 00000` |
| 40 | 22 | `ORU @23` | struck, inside the brace | NOP |
| 41 | 23 | `LLS d18` | struck, inside the brace | NOP |
| 43 | 25 | `LRL d30,CC+1` | `LRL @d36,CC+1` | `01 45002 20 4000 00044` |
| 46 | 30 | `LRS 6,R->U` | `R NOP @Z` (the R reads as K) | `02 20040 00 4000 00000` |
| 60-64 | 37-43 | `LDR T4` ... `LLS d36` | struck, inside a brace over 60-73 | NOP |
| 65 | 44 | `STO INPUT1` | `T4 STO @INPUT1` | `04 20001 00 4001 00245` |
| 66 | 45 | `T5 LUR 6` | `T5 NOP @Z` | `05 20040 00 4000 00000` |
| 67 | 46 | `ORU R` | struck, inside the brace | NOP |
| 70 | 47 | `TRA CC+4` | `TRA CC+4`, faint: the order rewritten as it stands | unchanged |
| 71 | 50 | `LINTG LDR @77` | `LINTG NOP @Z` | NOP |
| 72 | 51 | `T5 XTR @25,U->R` | `T5 NOP @Z,U->R` | `05 20040 02 4000 00000` |
| 73 | 52 | `T4 CRR 6` | `T4 NOP @Z` | `04 20040 00 4000 00000` |

- **A struck line with no order of its own in the margin is a NOP.** The
  margin writes its deletions as `NOP @Z`, and the brace takes these
  lines in. These words cannot change what is displayed: SFLPT's U and R
  must pass through 37-41 unchanged, and on the long path 65 sets U from
  T4 before anything is stored.
- `T4 STO @INPUT1`'s `@` is written as in the margin's `@Z`. The printed
  STO already has its immediate bit (`4001`), so the word changes only
  in its SETU.
- **Not corrections:**
  - `LDR+60` → `LT6` (line 144) and `LDR+50` → `LT5` (line 224) rename
    the same word: LDR is 50400, and 50460 is LT6.
  - The label `YCALC` written at line 161 names a word and changes none.
  - A pen stroke in front of line 116's `3` (`T7 LRS 3,U->T7`) has no
    margin order. The long octal field shows all 18 digits with the
    printed word, so it stays.
- Run with BINDC's 18 characters, the corrected code shows
  `-4.690000000000+01` (mode 3) and `-4.690+01` (mode 4) for −46.9.
  The printed code shows `-4..69000…` and `-4..690+0`: a doubled point
  and lost digits.

## Dialects

*120 runs as written under both GENIE SPIRELs (`GenieSpirel1964` and
`Spirel1968`). It enters SAVE with `LDR @747`, seven of the nine
registers, so the 1964 frame is shorter than 1968's fixed one, but *120
never reads its frame: it leaves through `TRA *UNSAVE`, which restores
whatever SAVE pushed. Every test in `tests/figdsp_test.py` runs in both.

## Emulator runs

`tests/figdsp_test.py` compares each call's dots with a model of the
write-up's rules: the field's characters from the character table, in
the grid's cells, with DINCR's spacing. It covers every mode, every
size's last cell, truncation at the right, a field cut at the left
(position 0 or −1), and fields wholly off the area.

One behaviour is not in the write-up. With (B2) = 0, no line, nothing
is drawn, and *120 returns with B2 and B3 both minus zero (77777). For
B2 that is 0 again in ones' complement, but B3 is not advanced from
where it was.

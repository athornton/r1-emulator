# SCOPE, the oscilloscope plotter (GENIE library)

- Source: `sources/102726235.pdf`.
  - PDF pages 48-49: the handwritten write-up. SCOPE is "the
    Genie-compatible version of the AP1 subroutine GRAPH, *123". It is
    called as `EXECUTE SCOPE(XVEC,+RxRyPD,+AGLxLy,YVEC,XMIN,XMAX,YMIN,YMAX,i)`,
    with six example calls on p.49 (seven lines, one a LET).
  - Pages 29-31: *123's write-up (Jo Kathryn Mann, April 2 1963), which
    defines the option digits.
  - Pages 50-55: the assembler listing, lines 1-563.
  - Pages 56-57: the symbol table.
  - Pages 57-62: the octal, relative addresses 1-575.
- `scope.ap1` is the source. The octal is
  `src/r1_emulator/data/genie-scope.oct`, which ships with the package
  because a run loads it (planner's call 135). `r1 asm` turns the source
  into the octal word for word, and `tests/genie_scope_test.py` checks
  this.

## How the two pages were checked

The source and the octal were read from 200 dpi renders of the page
images, not from the OCR. The source was assembled, and every word was
compared by eye with the printed octal. The printer drops leading zeros,
and its 3, 5 and 6 are hard to tell apart in the first digit, so the
assembled SETU decided those where the listing is clear.

Each address in the octal also lands on the symbol its right-hand column
names, and every symbol's address equals the symbol table's. The 15
working-storage words, MY ... TEMP at 557-575, are symbols that appear in
no LOCN. AP1 reserves a word for each after END, in order of first
reference, and the printed table agrees.

Every word is attested by at least one complete source:

- **Lines cut off the top of a listing page**, given by the octal:
  - 103 (word 101, `CLA MY`);
  - 205 (word 203, `FMP YFAC,U->T4`);
  - 307 (word 305). Its SETU digit is the printer's 5, as in word 202,
    not its 6 (word 204), so the line is `-T5 FAD Z+B1,B1+1`;
  - 411 (word 407). Half the line survives, "MABSV" and "Z". The octal's
    address `77770` makes it `IF(NMO)TRA MABSV+2,R->Z`;
  - 513 (word 511, `ROUND OCT 010020000000000000`).
- **Octal words cut off the top of an octal page**, given by the listing,
  each agreeing with the digits that survive: 77, 201, 303, 405 and 507.

## Transcription notes

- **ORG.** The ORG line is `123 ORG Z, 600`: SCOPE was assembled to load
  at codeword 123, in *123 GRAPH's place. AL68's ORG has no AUX, and the
  `600` is not explained; the file keeps it as a comment.
- **NOP.** The listing's three NOPs (lines 11, 117 and 237) assemble to
  20040, the store with tag (WTG), not AL68's 30000. The 1963 assembler's
  NOP was evidently a WTG. The source writes them `WTG`, with a comment,
  so that `r1 asm` reproduces the octal.
- **Raw orders.** The listing's `67000` lines are PLT, written as the
  octal operation.
- **The printer's spelling.** The listing's "a" is AP1's `@`, and "=" in
  an AUX or address (`B6=1`, `|Z+B2+B5=1|`) is a minus.

## Calling

GENIE pushes the address of each argument onto the B6-list, the last
argument (i) on top, and calls SCOPE by TSR. Both dialects compile the
pushes the same way: `CLA+2 V,B6+1` for a vector's reference word,
`Z BAU+2 @S,B6+1` for a scalar, and a `←Pn` word for a constant. The
call itself is `TSR @*SCOPE` in 1964 and `TSR *SCOPE` in 1967.

The entry, words 1-23:

1. **Saves T7** in TSEV and plants the return in EXEX.
2. **Takes i** through `*B6-1` into PF, as −i, and sets SIXFIX's
   address to −i, which later drops the parameters.
3. **Tests i's parity.** An odd i means XVEC was left out (the other
   parameters come in pairs), and the code reaches the rest of the
   parameters at the same offsets from B6 either way.
4. **Builds GRAPH's control word in T7**, in the layout of *123's
   write-up (p.29):
   - bits 1-15: XVEC's codeword address, or 0 for Y against its index;
   - bits 16-27: Rx, Ry, P, D;
   - bits 28-39: A, G, Lx, Ly;
   - bits 40-54: YVEC's codeword address.

   Both paths, with and without XVEC, were run (below).
5. **Calls GRAPH** (word 24) by TSR.
6. **Drops the i parameters** (SIXFIX, `AB6`), restores T7 and returns
   through EXEX.

GRAPH (words 24-556) is *123:
- it saves every register with *136;
- it reads the range values through the parameter words
  (`LDR+50 *B6-13`, `*B6+PF-13` and the like), since GENIE passes
  addresses where *123 took values on the B6-list;
- it plots with PLT (67000);
- it calls *120 for the labels and *137 to restore the registers.

## The dialects (planner's call 139)

**SCOPE runs as written under both GENIE SPIRELs.** GRAPH enters SAVE
with SETU −Z, so U is all ones, and `U->R` selects all nine registers.
A full 1964 frame (PF, B5 … B1, T6, T5, T4, then (R)) is ten words, 12
octal. That is the 1968 SAVE's fixed frame (SP68 p.89; call 27), so
GRAPH's offsets below the frame are right under either.

A scratch run of the same program under `GenieSpirel1964` (era 1963) and
`Spirel1968` gave identical results:

- **The ranges.** With `SCOPE(XV,+3301,+0000,YV,-2.0,2.0,-1.0,1.0,8)`
  (Rx = Ry = 3), GRAPH stored MX = 2.0, NX = −2.0, MY = 1.0 and
  NY = −1.0, the values passed. It plotted the five points (x, y) of
  XV = (−2, −1, 0, 1, 2) and YV = (−1, −0.5, 0, 0.5, 1) at −1 … 1 on
  both axes.
- **Y against its index.** With `SCOPE(+1101,+3000,YV,3)`, the five
  points fell at x = 0.2 … 1.0 (Rx = 1: −5 to +5), and the two axes
  added 256 points.
- **The registers.** B1-B6 at the end were the same as in a run without
  the call.

## Against the write-up (planner's call 141)

`tests/genie_scope_test.py` checks SCOPE against a model written from
*123's write-up (p.30-31) and SCOPE's own (p.48-49), not from the code.
Every case runs under both GENIE SPIRELs, which agree. Each compiled
program's points are checked against the model: the data, projections
and grid where the model puts them, and nothing else but the axes. Each
of SCOPE's calls of *120 is checked too: its value, mode and place.

The write-up is silent on where a range falls on the screen. The model
reads p.31's labels, "centered at edges of screen", and its eleven grid
rows "from one edge of the screen to the other", as the range mapping
edge to edge onto the −1 to +1 square. The code agrees.

### Where the code agrees

- **Ranges 0-3** are as p.30 gives them. The index runs 1 to n.
- **Points outside the range** are left out, with their projections.
- **Projections** are onto the axis: a point's projection along the X
  axis is (x, 0).
- **An axis off the screen** is not drawn, and nor are projections along
  it. An axis at an edge is on the screen: Rx = 0 draws the Y axis at
  the left edge.
- **The grid** is rows of points 0.2 apart: eleven from edge to edge
  with an axis off the screen, and otherwise one row along the axis. A
  row that falls on an edge is drawn, so an axis at the centre gets
  eleven rows, where p.31 has "the usual maximum" of ten.
- **The axes** are dots 1/64 apart, edge to edge (the model asks only
  for no gap over 1/32).
- **Labels** go to *120 at size 3, 24 lines by 36 positions. X's are on
  line 12, at the left edge (position 1) and the right (28); Y's are at
  position 15, centred, on lines 24 (bottom) and 1 (top). Each shows the
  range's end.
- **p.49's six calls** run as written and draw what the write-up says.
  B6 comes back as it was before the i + 1 arguments were pushed, and
  T7 as it was at the call.

### Where the write-up is silent: the code's choices

- **Ranges.** Rx or Ry 4-7 grow the range to 1, 2 or 5 times a power of
  ten, but p.30 does not say where. The code grows it about its middle:
  0.1-1.3 under 6 becomes −0.3 to 1.7. A range of positive values (4)
  keeps zero as its minimum, and 5's range stays symmetric.
- **An index's range** is integers (p.30). When its middle falls on a
  half-integer, the code moves the minimum up to a whole number (FIXRD).
  An index of 1-5 under 6 has span 4, which becomes 5, so the range is
  1-6, not 0.5-5.5.

### Where the code differs: labels

- **Every label is short decimal, *120's mode 4.** p.31 makes two
  labels short octal: X's labels when Y is plotted against its index,
  and the minimum, zero, of a range of positive values (Rx or Ry 0 or
  4). The code passes those as integers, and mode 4 shows an integer's
  last nine characters in decimal. The zero of range 0 is minus zero,
  which BINDC's stand-in shows as `-0` (reconstruction `bindc-form`);
  range 4's zero is plus zero, shown as `0`.
- **An integer's place.** An integer's field is right-aligned, so the
  code moves an integer min-X label left to bring its digits to the
  edge: position −6 for one digit and −5 for two, which *120 cuts to
  the cells on the screen. Three or more digits are not moved, and they
  stand a few cells in from the edge. A Y label's field is always
  centred, so the integer zero of a positive Y range shows right of
  centre.

# *211 DEC PRINT (SPIREL library)

- Source: `sources/102726235.pdf`.
  - PDF page 132: the section title.
  - Pages 133-134: the write-up, "ROUTINE 211 - DECPRN" (Peter A.
    Freeman, July 20 1962). The numerical conversion is by J. E.
    Kilpatrick. p.134 has two worked calling sequences.
  - Pages 135-136: the assembler listing, lines 1-163, dated 4/01/64.
  - Pages 137-139: the symbol table and the octal ("PROGRAM 211"),
    relative addresses 1-156.
- Files:
  - `spirel-211-decprn.ap1` is the source;
  - `spirel-211-decprn.oct` is the octal, 156 words, the length the
    write-up gives ("156₈ words").
  `r1 asm` turns the source into the octal word for word, and
  `tests/printer_library_test.py` checks this.

## Calling

```
SB3   no. of columns specified by format
CLA   codeword of vector to be dumped, U→T7
TSR   *211
(FORMAT)
```

Each column takes three triads in the format: two give the spacing, in
octal, from the previous column's right-most integer position (r.m.i.p.)
to this one's, and one gives the decimal places, 0-7. Six columns fill a
word. The words follow the TSR, and the last one is all zeros. Column 1's
spacing counts from position 1. Control returns after the zero word.

If the data is not a vector, T7 holds the count in bits 1-15 and the
first address - 1 in bits 40-54.

It converts the vector to decimal: floats with rounding to their places,
integers (exponent 00) as integers. It sets each line up in the print
matrix *116, B3 numbers to a line, prints the line with PRN, and clears
the matrix. The sense lights are options (p.133-134):

| Light | Effect |
|---|---|
| SL14 off | clear the matrix, convert, print each line with PRN, clear the matrix |
| SL14 on | don't clear the matrix on entry; set up one line; don't print |
| SL15 on | restore the page (PAG) on entry |
| SL13 locked on | a float has no decimal point |

It uses B3, T7 and sense lights 14 and 15. *136 SAVE and *137 UNSAVE
restore the rest. Those two, and the print matrix's codeword at 116, are
all it uses from SPIREL.

## Against the write-up

The tests model p.133-134 in Python and compare every line the routine
prints. These agree:
- the column positions;
- rounding to 0-7 places;
- the sign just left of the digits;
- integers without a point;
- a float with no places keeps its point;
- a short last line;
- the matrix cleared on entry (unless SL14) and after each print;
- SL14's one line, set up and not printed;
- SL15's PAG;
- the count-and-address form;
- the registers restored.

Three things the write-up doesn't say:

- **A tie rounds down.** Rounding adds half a unit in the last place,
  `HALF` × `TENTH`^places. TENTH is 0.1 cut short in binary, so the
  half-unit comes out a little under. 1.25 to one place prints `1.2`,
  and 0.125 to two places prints `0.12`.
- **A negative number that rounds to zero keeps its sign:** -0.04 to
  one place prints `-0.0`.
- **SL13 drops the decimal places too.** The code tests SL13 once, after
  the integer digits, and jumps past both the point and the fraction. So
  2.31 at one place prints `2`. The light must be *locked* on, its
  console toggle held UP, as the write-up says. The code turns lights 12
  and 13 off for every number (`T4 SLF @14`). SL13 is how the code marks
  an integer as it goes, so a light the program sets doesn't last.

## Sample printout

The first calling sequence on p.134: seven columns with one decimal
place each. The first r.m.i.p. is 20 (octal) past position 1, and the
rest are 10 (octal) apart. Fourteen numbers:

```
                1.3    -2.5     3.1   100.0     0.1    -0.0 12345.7
                7.0     8.0     9.0    10.0    11.0    12.0    13.5
```

## Transcription notes

- The listing and the octal were read from 200 dpi renders, not from
  the OCR. The source was assembled, and every word was compared with
  the printed octal. The printer drops leading zeros. All 156 words
  agree, and so do the symbol table's 26 symbols (p.137).
- **Line 102** (word 77) is cut off the top of p.136. The octal gives
  `00 45001 04 4020 77776`, that is `Z LRR @B4-1,U→T4`.
- **Word 137**, `PRN *116`: the octal has `20 61110 42 0400 00116`,
  without the immediate bit. AL68's table of operation codes marks PRN
  "@", and `r1 asm` follows it, but the 1964 assembler did not. The
  source writes the raw code, `61110 *116`, which assembles without it.
  The emulator's printer takes the matrix from M either way.
- **Lines 50 and 143** write `@(Z)` where `RPA ENDTST` and `RPA CLEAR`
  set the address at run time. They assemble as `@Z`, as the octal
  shows.
- Word 150 is clipped at the top of p.139, so the listing alone attests
  it.
- No digit was uncertain.

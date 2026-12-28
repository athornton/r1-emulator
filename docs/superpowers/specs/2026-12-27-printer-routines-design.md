# The SPIREL library's printer routines: design

Date: 2026-12-27. Status: questions answered by the user (2026-12-27).

## Intent

CHM 102726235, the binder SCOPE and *120 came from, has five tabs for
printer routines: *211 DEC PRINT, *216 PRINTER BAR GRAPH, *230 FX PRINT,
*231 EXACT INTEGER PRINT and *252 PRINTER GENERAL PLOT. This project
transcribes the ones whose code survives and runs them as R1 code under
the `Spirel` harness, as *225, *226 and *227 are run. They are AP1
library programs, called with `TSR *NNN`. They are not words of GENIE,
and GENIE does not call them.

## Sources (102726235, PDF pages)

- **\*211 DEC PRINT, "DECPRN"** (Peter A. Freeman, July 20 1962;
  the numerical conversion is by J. E. Kilpatrick):
  - p.132: the tab.
  - p.133-134: the write-up. It converts a vector, floating or integer,
    to decimal and sets it up in the print matrix in columns. Each
    column's format is three triads: two give the spacing (octal) to the
    column's right-most integer position, one the decimal places (0-7),
    six columns to a word, in words after the `TSR *211`, ended by a
    zero word. B3 is the number of columns, T7 the vector's codeword (or
    a count and first address - 1). SL14 off clears the print matrix,
    converts, prints with PRN and clears. SL14 on sets up one line
    without printing. SL15 on restores the page on entry. A float always
    gets a decimal point unless SL13 is on. p.134 has two worked calling
    sequences. Storage 156 words (octal).
  - p.135-136: the assembly listing, lines 1-163 (dated 4/01/64).
  - p.137-139: the octal and symbol table, which ends on p.139 (HALF,
    TENTH, SETPM, DATA, ROW, SAVWD).
  - It calls *136 SAVE and *137 UNSAVE by number. It reaches the print
    matrix through codeword *116 (`CLA 116`, `PRN *116`) and restores
    the page with PAG.
- **\*231 EXACT INTEGER PRINT, "EXINT"** (E. E. Sibert, June 1963):
  - p.142: the tab.
  - p.143: the write-up. The floating number in T7 is set up in the
    print matrix *116 with its decimal point in position 93, up to 75
    digits, the minus sign immediately to the left. Positions 1-6 and
    94-108 are not touched. By exponent: 06-37 exact, 01-05 the integer
    part exactly, 00 prints `0.`, and 40-77 (negative) "hangs up on a
    Class 5 with U all ones". Length 102 (corrected by hand from 122).
    T7 is used, SL15 and indicator light 4 (MOV) are turned off, and
    SAVE and UNSAVE restore the rest.
  - p.144: the listing, lines 1-66 (`231 ORG`).
  - p.145-146: the octal and symbol table.
- **\*252 PRINTER GENERAL PLOT, "OPTION PLOTER"** (listing 4/15/65,
  "Modified E.S." by hand):
  - p.93: the tab.
  - p.94: the write-up. It plots a two-row matrix's rows against each
    other, or a vector against its index, on a 100 × 100 printer plot.
    B1 is the codeword address. SL1 axes, SL2 open grid, SL3 closed
    grid, SL4 border, SL5 the title (off: "Y vs X" at the top of the
    page), SL6 Y's range from T4 and T5, SL7 X's from T6 and T7. Scaled
    values are printed at the left and bottom at ten intervals, and the
    scale factors at the bottom. It makes a copy of the data, so it
    needs space. It uses X, and it inactivates the extra space if STEX is
    active.
  - p.95-100: the listing.
  - p.101-107: the symbol table and octal.
  - It calls SAVE and XCWD **by name** (`*SAVE`, `*XCWD`), so it is a
    symbolic program. Its octal will show how the names were linked.
- **\*230 FX PRINT**: p.140 the tab, p.141 one handwritten page: "to set
  PM (*116) for fixed pt decimal. Input: (T4) = number to convert & set
  up, (B1) = number of fractional decimal places, (B3) = printer column
  for dec. pt. Advances B3. Uses: B1235, T4567." No listing and no
  octal. *231's write-up calls it FIXPRN and says it "allows quite
  flexible format control".
- **\*216 PRINTER BAR GRAPH**: p.108 is the tab and nothing follows it.
  p.109 is the *224/225 tab.
- **SP68 p.80 and SP64 p.44, \*116 PM, the print matrix**: a block of
  200 (octal) words, not B-modified. The address of its first word is
  the address field of SPIREL's print orders. SPIREL clears it after
  each print.

## What the harness needs

- **\*116**, a 200-word block with its codeword at 116 (SP68 p.80),
  cleared. *211 and *231 set up into it, and *211 prints from it. That
  is memory, not a routine, so it is not a stand-in.
- PAG and PRN are modelled already (`devices.Printer`).
- XCWD's stand-in creates vectors (`02yz`) already. *252 may need more
  of it. The transcription task will find out.
- *252's names `*SAVE` and `*XCWD` are linked as its octal shows. If the
  octal holds them unlinked, the harness links them as SXREF would. That
  would be a reconstruction (`printer-link`) with its page cites.

## Plan of work

1. *231 EXINT: transcribe (`programs/spirel-231-exint.oct` and `.md`)
   and test it against the write-up's table: every exponent band, the
   minus sign, positions 1-6 and 94-108 untouched, and the Class 5 hang
   on a negative exponent.
2. *211 DECPRN: transcribe and test the p.134 calling sequences, the
   column formats, SL13, SL14 and SL15, and integers against floats.
3. *252: transcribe, and test the options SL1-SL7 against the write-up.
   A printed plot is text, so the tests check its shape: the 100 × 100
   field, the axes, the grids, the border, the title and the scale
   lines.
4. Docs: a `.md` per routine as for *226, the README's list of library
   programs, `docs/isa.md`'s library paragraph, a changelog fragment.

Each transcription is checked word by word against the listing with
`r1 disasm`, as `docs/transcribing.md` says. Uncertain digits are
marked.

## Decided by the user (2026-12-27)

These are binding, and the planner's calls start at 142.

1. **\*230 FX PRINT** is left out and recorded as lost (p.140-141). The
   handwritten page gives its inputs but not the form of its output, so
   a stand-in would be almost all ours.
2. **\*216 PRINTER BAR GRAPH** is recorded as lost (p.108), with no
   stand-in.
3. **The routines run in the tests**, as the other library programs do.
   Each routine's `.md` shows a sample printout. `r1 run` gets nothing
   new.
4. **The order is \*231, then \*211, then \*252.**

## Non-goals

- GENIE calls to these routines. Their calling sequences are AP1's
  (format words after the TSR, sense lights), and in the 1964 Genie
  SPIREL *230 is CONTROL.
- Changes to the routines' code.
- The other tabs in the binder (*224/*225 strip charts, *251/*255 hexad
  lister, *200 interval timer, *244/*245 scope format).

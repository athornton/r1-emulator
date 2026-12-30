# *244 and *245, SCOPE FORMAT READ and PLOT (SPIREL library)

- Source: `sources/102726235.pdf`, by Forest Baskett, July 1963.
  - PDF page 1: the title; page 2: *244's write-up; page 3: *245's.
  - Page 4: *244's assembler listing, lines 1-65; page 5: its symbol table
    and octal, relative addresses 1-57.
  - Pages 6-9: *245's assembler listing, lines 1-343; pages 10-13: its
    symbol table and octal, relative addresses 1-336.
- Files:
  - `spirel-244-scope-format-read.ap1` and
    `spirel-245-scope-format-plot.ap1` are the sources.
  - `spirel-244-scope-format-read.oct` and
    `spirel-245-scope-format-plot.oct` are the octal, shipped in
    `src/r1_emulator/data/`.

  All four hold the printed words. `r1 asm` turns each source into its
  octal word for word, and `tests/scope_format_test.py` checks this.
- Running them: `r1_emulator.scope_format` loads and runs them under the
  library harness. `r1 panel --demo text` runs them on the panel.

## Calling

```
SB1   codeword address for the text; under 200 means 246
TSR   *244     reads the tape in the reader
SB1   codeword address of a block
TSR   *245     draws it
```

*244 stores the tape's hexads nine to a word. "Blocks of data can be
separated by stop codes": each block has the next codeword. The last word
of a block has its count of hexads in its last hexad, and tag 1 at a stop
code or tag 2 at the end of the tape. The blocks go at the address in
location 100, SPIREL's storage pointer, which *244 moves past them.

*245 draws "the first 27 characters of a line" and "the first 18 lines of
a block". Its sense lights:

| Light | Display |
|---|---|
| SL9 | reversed left to right, "for poloroid display" |
| SL12 | the film is advanced on entry |
| SL13 | the film is advanced on exit, "the preferred method" |
| SL14 | repeated X times |
| SL15 | repeated until the light is turned off by hand |

"Lower case is assumed until upper case is encountered", in each block.

## The sample

`scope_format.DEMO_TEXT`, 591 dots in about 11,400 orders:

![Three lines of text on the scope](spirel-245-scope-format-plot.png)

## The pencilled changes

**On the octal**, and run here. The two orders that restore X and the
lights from the B6-list have their `0100` changed to `4500`: *244 words 54
and 55 (p.5), and *245 words 125 and 127 (p.11). The listings have a `*`
pencilled at the same lines. As printed, the orders load the lights with
the list's address and not the word there, so the program leaves
17612 or 17613 in them. `scope_format.load_format` makes the change, and
the `.oct` files keep `0100` (the user's ruling, 2026-12-29).

**On the listings alone**, and not run:

- Names for numbers and codes: `X`, `IL` and `SL` for `77775`, `77771`
  and `77770`, `LT4` and `LT6` for `LDR+40` and `LDR+60`, `PLT` for
  `67000`, `STX`, `ILN` and `SLN` for `43005`, `42001` and `42000`.
- *244 lines 6-11: `BAU+2 X,B6+1` and `BAU+2 IL,B6+1`, each for two
  orders. Line 56: `RPA` for `STO`.
- *244 lines 17 and 44: the SPILL constant is struck out, and
  `77 LT4 CC-1` loads T4 with the order itself. As we read it, this does
  not work: the rest of the order gets into the text.
- *245 lines 16-17 and 120-121 are struck out: the first film advance for
  SL12, and the one for SL13, which p.3 prefers. Lines 21-22 then take
  their signs from themselves, `-T4 CLA CC-1` and `T4 CLA CC-1`, since
  the `-T4` they used was in line 16.

## Where the code and the write-up differ

- **SL12** advances the film twice before the picture, in words 12-13 and
  again in 23-24, so it leaves two empty frames. With lines 16-17 struck
  out it would leave one.
- **SL14** shows the display X + 1 times, once and then X more.
- **(B1) = 200** is taken as a codeword address, though p.2 says "if B1 >
  200".
- **Time.** p.3 says "1/4 sec. per character". The code takes about 230
  orders a character, about 6 ms by our 1963 order time (25 µs,
  `timing.py`), some 40 times faster. We have no explanation. The whole
  sample takes 0.28 seconds.

## Things to know

- **A stop code** has to end RHX with U unchanged for *244 to see it. This
  is INFERRED (`docs/isa.md` question 25).
- **The font** is indexed by the Flexowriter's codes (BMO Table 1), the
  lower case in words 137-236 and the upper case in 237-336, 7 rows of 5
  dots. It is not *120's, which has the printer's codes. Thirteen of its
  glyphs are for codes that `devices.FLEX_LOWER` and `FLEX_UPPER` leave
  out: 12, 22 and 23 in both cases, and 4-11 and 35 in upper case.
- **Tab and backspace** have blank glyphs and take one place each, as a
  space does.
- **HEXSAV** has no LOCN, so the assembler reserves it a word after the
  table. That is where the glyph of upper-case 77 would be. Table 1 has no
  key with that code.
- **Orientation.** The text is upright and reads left to right with X from
  U and Y from S, which bears out reconstruction `scope-coordinates`.

## On the panel

`r1 panel --demo text` starts the machine on and stopped, with the
sample's tape in the reader, and *244, *245 and a driver loaded: `TSR
*244`, `SB1 @246`, `TSR *245` and an HTR to itself. CONTINUE reads the
tape and draws it. `--era` must have a scope, so 1963 or later:

- In 1963 and 1966 the lab scope's picture fades, so SL15 is on and *245
  draws the text over and over. The three lines take 0.28 seconds and the
  glow lasts about 0.05, so only the last few characters show at a time;
  a camera with its shutter open would take the whole page. Set SL15's
  toggle to 0 to stop.
- From 1968 the 611 keeps the picture, so SL15 is off and the text is
  drawn once.

## Transcription notes

- Each program's octal was typed from the scan separately from its source
  and compared word by word with our assembly. They agreed but for *244
  word 35, `RPL STORE`. STORE is the next word, and the 1963 assembler
  wrote that as CC-0, as it did in *120. The source has it as `CC+77777`.
- *245's words 56, 160 and 262 are cut at the tops of pages 11-13 and
  agree with the listing in what shows. Its lines 103, 205 and 307 are cut
  at the tops of pages 7-9, and are from the octal.
- Pencil covers the last digits of *245 lines 21 and 22. The octal gives
  them.

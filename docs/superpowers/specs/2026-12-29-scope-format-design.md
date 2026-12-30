# *244 and *245, SCOPE FORMAT READ and PLOT: design

Branch `tickets/scope-read-plot`. Source: CHM 102726235 p.1-13.

## Intent

Transcribe *244 SCOPE FORMAT READ and *245 SCOPE FORMAT PLOT (Forest
Baskett, July 1963), run them under the library harness, and show a page
typed on the Flexowriter on the scope.

## What is there

- p.2: *244's write-up. It reads a Flexowriter tape into blocks of
  hexads, nine a word. A stop code ends a block and starts the next one,
  under the next codeword. The last word of a block has its count of
  hexads in its last hexad, and tag 1, or tag 2 at the end of the tape.
  (B1) is the codeword address if it is over 200; otherwise 246 is.
- p.3: *245's write-up. It draws a block: the first 27 characters of a
  line and the first 18 lines. SL9 reverses the picture "for poloroid
  display", SL12 and SL13 advance the film on entry and on exit ("the
  preferred method"), SL14 repeats the display X times, and SL15 repeats
  it until the light is turned off by hand.
- p.4-5: *244's listing (lines 1-65) and octal (words 1-57).
- p.6-13: *245's listing (lines 1-343) and octal (words 1-336), the last
  200 words of which are the character table. Page tops cut words 56, 160,
  262 and one line of the listing on each of p.7-9. The other copy, the
  listing or the octal, gives each of them.

## Findings

These come from a scratch transcription of both octals, run under the
harness. It is not in the repository, and task 1 types them again.

1. **The stop code.** *244 needs a stop code to end RHX with U unchanged
   (`docs/isa.md` question 25, already on this branch). With that rule it
   makes the blocks, counts and tags p.2 describes.
2. **The pencilled `45`.** On both octals, a pencil changes `0100` to
   `4500` in the two orders that restore the lights and X (*244 words 54
   and 55, *245 words 125 and 127). The listings have `*` pencilled in at
   the same lines. As printed, the orders use the B6-list address itself:
   *244 left 17612 in X and 17613 in IL, and *245 left 17612 in SL and
   17613 in X. With the change, both come back as they were.
3. **The other pencilling** is on the listings alone.
   - Most of it renames: `77775` to `X`, `LDR+60` to `LT6`, `67000` to
     `PLT`. Some shortens the code (`BAU+2 X,B6+1` for two orders).
   - One line does not work as we read it. `77 LT4 CC-1` in place of the
     SPILL constant leaves the order's own bits in the text: "AB" is
     stored as `777776...` for `767440...`.
   - Four lines of *245 are struck out: the first film advance for SL12
     (16-17) and the one for SL13 (120-121), p.3's "preferred method".
4. **SL12 advances twice.** Words 12-13 and words 23-24 both advance the
   film, so the printed program leaves two empty frames before the
   picture. The struck lines 16-17 would leave one.
5. **SL14** shows the display X + 1 times: once, and X repeats.
6. **Orientation.** The text stands upright and reads left to right with X
   from U and Y from S, which agrees with `scope-coordinates`. SL9 mirrors
   it left to right.
7. **The font** is indexed by Flexowriter code (BMO Table 1), 100 words
   for each case, in 7 rows of 5 dots. It is not *120's font, which is
   indexed by printer code. Every character in the emulator's
   Table 1 has a glyph. So do 13 codes the emulator's table leaves out: 12, 22
   and 23 in both cases, and 4-11 and 35 in upper case. Lower-case 12
   looks like the π key.
8. **Control codes.** Carriage return and the case shifts work. Tab and
   backspace have blank glyphs and take one place, as a space does.
9. **HEXSAV** has no LOCN, so the assembler reserves it a word after the
   table, where the glyph of upper-case 77 would be. No key has that code
   in Table 1 as we have it.
10. **Time.** p.3 says 1/4 second a character. The emulator takes about
    230 orders a character, about 6 ms by our 1963 order time. This is
    not explained.

## Decided by the user (2026-12-29)

Both as proposed. These are binding.

- **A. The corrections.** Run the printed octal with only the
  pencilled `45`s, which are written on the octal and which p.2 and p.3
  need ("SAVE and UNSAVE are used to restore registers used"). The other
  pencilling is recorded and not run.
- **B. The panel demo.** `r1 panel --demo text`. *244 reads its
  tape from the emulated reader, so the demo mounts a typed tape, and
  CONTINUE reads it and draws it. SL15 starts on, so that the 1963 lab
  scope's picture is redrawn as it fades, and the operator stops the
  program by turning SL15 off. (From 1968 the 611 keeps the picture, so
  there SL15 starts off.)

## Planner's calls

164. **Transcription.** Source and octal are typed from the scan
     separately and compared word for word with our assembly. The `.oct`
     and `.ap1` files keep the printed words, and the `.md` lists every
     pencilled change.
165. **The `45`s** are applied by the loader. They are the document's own
     corrections, not a reconstruction.
166. **The API** is `scope_format.py`: `load_format(s)`,
     `format_read(s, frames, codeword=0o246)`, which returns the codewords
     of the blocks, and `format_plot(s, codeword, *, reverse, repeat)`.
     Frames come from `devices.flex_frames`, with `FLEX_STOP` between
     blocks.
167. **Film.** `format_plot` turns SL13 on, the write-up's preferred
     method, so each display ends in a frame of its own.
168. **SL12's empty frames** are kept, as the printed code runs, and the
     `.md` says so.

## Non-goals

- A command to type a text file on the scope. `r1 panel --demo text` and
  the library tests are the ways to run the pair.
- The program as the listing's pencilling would have it.

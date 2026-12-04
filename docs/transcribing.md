# Transcribing R1 test programs

How the programs in `programs/` were transcribed from the scans. The source
is `sources/102726208.pdf` ("Operating notes", CHM 102726208). Get it with
`scripts/fetch_sources.sh`. Page numbers below are PDF pages.

## Rendering pages

```bash
pdftoppm -r 200 -png -f N -l N sources/102726208.pdf sources/pages/p
magick sources/pages/p-NNN.png -crop WxH+X+Y sources/pages/crop.png   # zoom in
```

Read the images directly; the OCR text layer is unreliable for digits. Crop
to a third or half of a page when the digits are small. A clean digit
transcription matters far more than speed.

## Output format: `programs/<slug>.oct`

```
# Title, date on the listing, PDF pages, author if known.
# Operating instructions copied from the notes, in plain words.
100  04 00000 07 4001 00000  ; START  T4  HTR  CC,U->T7
```

- First column: octal address. Second: the 18-digit word in the listing
  groups `xx xxxxx xx xxxx xxxxx`. After `;`: the source line or a
  handwritten comment, if any.
- A word with a tag: add `tag=N` at the start of the comment, e.g. `; tag=2 ...`.
- Uncertain digits: transcribe your best reading and add `?` to the comment,
  saying which digit and the alternatives, e.g. `; ? digit 14 could be 3 or 8`.
- Handwritten corrections on the listing (crossed-out words, pencilled
  patches): use the corrected value, and note the original in the comment.
- Data and constant words go in like any other word.

Also write `programs/<slug>.md` covering:
- purpose
- how to load and start it (self-loading, start address, switches)
- what a correct machine does: halts, lights, typed or printed output, and
  where it loops
- page numbers
- anything you could not read

## Checking a transcription

- `uv run r1 disasm programs/<slug>.oct` disassembles every word. Where the
  listing gives a source line, compare it field by field. Address labels
  will differ; the register, operation, modifiers and AUX must agree.
  Notation: `@` = immediate, `*` = indirect, `U→T7` = AUX.
- Assembler listings repeat information: the symbol table at the end gives
  label addresses, and CC-relative addresses (`4001 nnnnn`) must point at
  the labelled word (target = address + 1 + offset, ones' complement).
- Handwritten octal programs usually give a symbolic or English gloss for
  each line. Check the decoded fields against it.
- `uv run r1 run programs/<slug>.oct --start NNN --steps 100000` runs it
  from an octal start address. Without `--start`, it boots a self-loading
  tape built from the words, whose last word must be the start transfer.
  The emulator is a prototype and may well be wrong. Report behaviour that
  disagrees with the notes, but do not edit `src/`.

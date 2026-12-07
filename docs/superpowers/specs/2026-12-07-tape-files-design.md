# Magnetic tape files: design

Date: 2026-12-07. Status: approved in conversation.

## Intent

Tapes are in-memory `MagTape` objects, so a tape marked or written in one
run is lost at the end. A text file format and a `--mag-tape` option let a
tape be marked once and reused between runs, as paper tape is now.

## Design

Format (`.r1tape`): plain text like the `.oct` listings, one item per line,
front of tape first. `#` starts a comment line and `;` a trailing comment.

```text
# r1 magnetic tape
M 201                              ; marker, octal 0-377
W 00 60001 00 4001 00003 0         ; word in listing groups, then its tag
W 00 00000 00 0000 00000 0 *7777   ; the same word repeated 7777 (octal) times
```

- Repeat counts keep a marked tape small (about 32 blocks of 24K mostly
  zero words would otherwise be around 25 MB).
- The head position is not saved: mounting puts the tape at the load point.

API: `src/r1_emulator/tapefile.py`, mirroring `octfile.py`: `parse(text)`
and `load(path)` give a `MagTape`; `dumps(tape)` and `save(tape, path)`
write one (repeats folded).

CLI: `r1 run FILE --mag-tape UNIT=PATH`, repeatable, units 0-3. A missing
file mounts a blank tape. After the run each tape is written back to its
file. `UNIT=PATH:ro` mounts it NOT WRITE and never writes it back.

## Non-goals

A binary format, saving the head position, modelling tape length.

## Approaches

1. Text, listing-style, with run-length repeats (chosen): readable, diffs,
   small.
2. JSON: readable but verbose and unlike the project's other files.
3. Binary: compact but opaque; nothing needs the speed.

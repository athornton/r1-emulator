# Shift spill-connection test (SPIREL run)

- No title or date. PDF page 62: handwritten octal, one word per line with
  no addresses, a gloss for the first orders ("CLA all 1's, CC+1", "STO T4",
  "LDR T5", "T4 shift d27"), and a diagram of the 16 spill connections
  tested. PDF page 61: a machine-printed SPIREL trace of one run.
- File: `shift-spill-test.oct`, 39 words, 2276-2344.

## Purpose

Exercises the double shift order 450xy with every combination of spill
connections. T4 = 111111111111111111 and T5 = 777777777777777777 are set
up, then 16 times: `LDR T5` (R = all 7s), and `T4 450xy @33` (U = T4,
shift 27 places with connection xy). The connections, in order, are 11,
12, 15, 16, 21, 22, 25, 26, 51, 52, 55, 56, 61, 62, 65, 66, drawn on page
62 as 01-07, 01-70, 01-17, 01-74, 10-07, 10-70, 10-47, 10-71, 71-07, 71-70,
71-17, 71-74, 17-07, 17-70, 17-47, 17-71. Ends with `HTR *200` (back to
SPIREL).

## Loading and running

Runs under SPIREL. The typed control words were READ (`000470100000000200`),
TAGSET `*200` (`000002133000000200`) and EXECUTE `*200`
(`000003100000000200`). They are recorded in the .oct header, not as
program words. The program is relocatable; the trace shows SPIREL loaded it
with relative word 1 at 2276, and the .oct uses those addresses. In the
emulator: `uv run r1 run programs/shift-spill-test.oct --start 2276`. It
halts at the `HTR *200` (2344). No switches, no I/O.

## What a correct machine does

The page 61 trace gives S, U and R after every order. After the shifts
(U, R):

| order | U | R |
|---|---|---|
| 45011 | 000000000111111111 | 000000000777777777 |
| 45012 | 000000000111111111 | 777777777000000000 |
| 45015 | 000000000111111111 | 111111111777777777 |
| 45016 | 000000000111111111 | 777777777444444444 |
| 45021 | 111111111000000000 | 000000000777777777 |
| 45022 | 111111111000000000 | 777777777000000000 |
| 45025 | 111111111000000000 | 444444444777777777 |
| 45026 | 111111111000000000 | 777777777111111111 |
| 45051 | 777777777111111111 | 000000000777777777 |
| 45052 | 777777777111111111 | 777777777000000000 |
| 45055 | 777777777111111111 | 111111111777777777 |
| 45056 | 777777777111111111 | 777777777444444444 |
| 45061 | 111111111777777777 | 000000000777777777 |
| 45062 | 111111111777777777 | 777777777000000000 |
| 45065 | 111111111777777777 | 444444444777777777 |
| 45066 | 111111111777777777 | 777777777111111111 |

The four results with 444444444 (16, 25, 56, 65) are marked "?" or "A." on
the trace and "x" on the diagram: the crossed connections, where the hand
annotations suggest the writer was checking them. The other results are
ticked.

Stepping the emulator through the program reproduces all 16 (U, R) pairs
exactly.

## Cross-checks

- The trace prints every order word (relative 1-46, leading zeros
  suppressed); all agree with the handwritten sheet.
- The trace's effective address column (2277 for relative 1, 2302 for
  relative 4) fixes the load address: `CLA CC` at 2276 addresses 2277.

## Uncertain readings

None. The first READ control word on page 62 has an overwritten fourth
digit (read as 4); the printed trace confirms 470100000000200.

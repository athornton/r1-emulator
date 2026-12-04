# A-GATING TEST TAPE (06/25/68)

Source: "Operating notes" (CHM 102726208), PDF pages 25-33. A machine
listing headed `06/25/68 14.10`, listing pages 1-7, 10, 11. The page numbers
are octal, like the line numbers, so 10 and 11 follow 7 directly. **No page
is missing**: the right-hand line numbers run without a break from 1 to 733
(octal) across all nine pages (page 7 ends at line 635, page 10 starts at
636). The only annotation is the handwritten title "A-GATING TEST TAPE" on
page 1. There are no operating notes and no source lines.

Files: `a-gating-1968-01.oct` ... `a-gating-1968-17.oct`, one per tape
segment.

## What the listing is

A printout of a typed-octal paper tape. Each line is one 18-digit word. The
right-hand number is the **listing line number** (octal), not an address.
The tape holds **17 separate self-loading programs** one after another, each
introduced by the loader word

    00 60001 00 4001 00003     RTR, store at CC+3, repeat mode

so every segment loads at addresses 4, 5, 6, ... (origin 4). The words at
4-7 therefore go straight into the A-series registers T4-T7. That is the
point of the test: they set up T4-T7 and then gate words between U and the
T registers.

The last line of each segment holds **two words on one line**: the last
program word, then (after the stop code, which does not print and has no
carriage return before it) the start word that stays in U and is obeyed from
address 1. The first digit of the start word is printed slightly lower than
the rest, which is probably the printer's reaction to the stop code. That
digit is part of the word: it changes from segment to segment exactly as
the register rotation predicts (06, 26, 06, 26, 07, 27, ...). Reading it as
a stray mark would leave a 17-digit word.

The start word is included as the last address of each `.oct` file, as in
`tree.oct`. The loader word is only a comment, because the tape builder
generates its own (and generates the same one, `origin - 1 = 3`).

Since all 17 segments load over the same addresses, they cannot share a
single `.oct` file. They are numbered in tape order.

| File | Listing lines | Words (incl. start) | T4 T5 T6 T7 | Under test | Start |
|---|---|---|---|---|---|
| 01 | 2-27 | 22 | 0 1 1 0 | T5 | `06 01000 41 4000 00011` T6 TRA 11, U→B1 |
| 02 | 31-64 | 28 | -0 -1 -1 -0 | T5 | `26 01000 41 4000 00010` \|T6\| TRA 10 |
| 03 | 66-120 | 27 | 0 1 1 0 | T5 | `06 01000 41 4000 00012` |
| 04 | 122-160 | 31 | -0 -1 -1 -0 | T5 | `26 01000 41 4000 00014` |
| 05 | 162-207 | 22 | 0 0 1 1 | T6 | `07 ... 00011` |
| 06 | 211-244 | 28 | ones | T6 | `27 ... 00010` |
| 07 | 246-300 | 27 | 0 0 1 1 | T6 | `07 ... 00012` |
| 08 | 302-340 | 31 | ones | T6 | `27 ... 00014` |
| 09 | 342-367 | 22 | 1 0 0 1 | T7 | `04 ... 00011` |
| 10 | 371-424 | 28 | ones | T7 | `24 ... 00010` |
| 11 | 426-460 | 27 | 1 0 0 1 | T7 | `04 ... 00012` |
| 12 | 462-520 | 31 | ones | T7 | `24 ... 00014` |
| 13 | 522-547 | 22 | 1 1 0 0 | T4 | `05 ... 00011` |
| 14 | 551-604 | 28 | ones | T4 | `25 ... 00010` |
| 15 | 606-640 | 27 | 1 1 0 0 | T4 | `05 ... 00012` |
| 16 | 642-700 | 31 | ones | T4 | `25 ... 00014` |
| 17 | 702-733 | 26 | T4=1 T5=1 | code in T6, T7 | `05 01000 41 4000 00006` T5 TRA 6 |

"ones" means words of all 7s or 7...76 (minus zero and minus one), rotated
the same way. 458 words in all (17 start words included; the 17 loader
words are not counted).

## Purpose and behaviour

Segments 1-16 are four kinds of test, each repeated for T5, T6, T7 and T4
in turn. Each repeat is the first with every register number moved on by
one (4→5→6→7→4) in the SETU field, the AUX field and the small immediate
M values, and with the four initial T4-T7 words rotated.

- Kind 1 (01, 05, 09, 13): walk a single 1 bit through the register under
  test with `LUL @1, U→Tn`, copy it to the neighbouring register through
  the AUX path, and compare the two with `SYD` (symmetric difference). If
  they differ, `HTR`. When the bit drops off the end (`IF(NUL)`) the
  register is reloaded and B1 is counted up.
- Kind 2 (02, 06, 10, 14): the same with a 0 walking through ones
  (`LLS @1, U→R`, then class 5 order `50004 @0, R→Tn`, so R is the path).
- Kind 3 (03, 07, 11, 15) and kind 4 (04, 08, 12, 16): the same patterns
  with the transfer done through class 5 orders on U (`50005 @4, U→Tn`)
  instead of the AUX path.
- Segment 17 loads T4 = T5 = 1 and then puts **code into T6 and T7**
  (addresses 6 and 7), and starts at 6. It walks a bit with `LUL` and
  compares through R, so it tests obeying instructions held in the
  fast registers.

Each test body is three near-identical blocks; the last one transfers back
to the first, so a correct machine **loops for ever** with no halt and
nothing typed or printed. A fault stops on an `HTR`: on the error path
the stopped word shows the register under test as SETU (for example
`T5 HTR @10`), and CONTINUE goes to M (10, 16, 20, 30 or 34, depending on
which block failed: the start of the loop or the next block).

## Loading and starting

Mount the tape, position it at the segment wanted and press LOAD. Each
segment loads from address 4 and starts itself through its start word
(TRA 10, 11, 12, 14, or 6 for segment 17, setting B1 from the T register
that holds 1). The listing gives no operating instructions; how the
operator chose between the 17 segments (one long tape read segment by
segment, or 17 tapes typed together) is not stated.

To run one in the emulator: `uv run r1 run programs/a-gating-1968-NN.oct`.

## Checks done

- Line numbers are continuous 1-733 across the nine pages; every segment
  is loader line, data lines, one double line, one blank line.
- Every word has 18 octal digits.
- Segments 5-16 were compared, word by word, against segments 1-4 with the
  register rotation applied (data words, program words and start words).
  All 324 compared words agree, so each word of segments 1-16 was read
  consistently in four independent printings.
- Every transfer and HTR target lies inside its own segment and lands on
  the start of a block.
- `uv run r1 run` on all 17 files: each loops without halting for 1,000,000
  steps. A trace shows every block taken, the error `HTR`s never reached,
  and the reload/B1+1 path taken each time the walking bit leaves the
  register.

## Unreadable or uncertain

Nothing. The print is clean. The one interpretation is the low-printed
first digit of each start word (see above).

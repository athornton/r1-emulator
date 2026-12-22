# EXAMPLE3, F and ADAMS, the 1967 GENIE integration example

- Source: `sources/102726215-05-05.pdf` (the GENIE section of the 1966-68
  binder), PDF pages 68-69: the source listing, dated 4/19/66 13.24. The
  commentary is on pages 65-67.
- The program tables are on PDF page 70 (EXAMP), page 71 (F) and pages
  72-74 (ADAMS).
- `1967-example3.genie` is the source in the ASCII spelling of
  `docs/genie/index.md`, one definition set holding all three, as on the page.
  It was read from renders of the page images, not the OCR: `#` for the
  `←` the lister prints, `if` for `.IF`, `<=` for `≤`, `^` and `_` for
  superscripts and subscripts. Line numbers below are the listing's octal
  carriage-return numbers.

## What it does

`EXAMPLE3(Z)` is the driver. Its one parameter is the fast register Z, a
dummy (1967 p.6). It sets up the printer in AP2 (lines 13-16), prints the
HEADER line with SCRIBE, sets M = 6 and H = 0.01, then loops: DATA reads
X0, Y0, Z0 and XE, ADAMS integrates from X0 to XE, and two SCRIBE calls
print the inputs (format IN) and the results X, Y and ZED (format OUT).
The loop has no exit: the run ends when the data tape does (planner's
call 50).

`F(XX,YY,ZZ)` is a one-line function, y'' = F(x, y, y'), with the
auxiliary equation `TMP=XX+YY+ZZ`. It stands between the two programs
(planner's call 45).

`ADAMS(XX,YY,ZZ,EE)` is an Adams-Störmer integrator of order M, with
coefficient vectors B and C and back differences in W. It integrates
from XX to XE with step H, leaving X, Y and ZED. The first pass (DECIDE
TRUE) loops until the M-th difference settles (RLINT, BETA).

As printed, lines 65-67 and 105-107 do not compute back differences and
the program does not integrate y'' = F (planner's call 39). The file keeps
the program as printed; a test's reference is a line-by-line replica of
it. The manual gives no data or output (planner's call 22).

## Transcription notes

- Lines 11-12: `REM` alone on its line takes the next line, at the
  margin, as its text (1967 p.20, p.66; planner's call 34). The text line
  has no carriage-return number in the listing.
- The AP2 lines 13-16 and 25 have OPN at the second tab and the address
  at the third (columns 8 and 16 of the file). Line 13 is read `PAG #Z`
  and line 25 `SPA #7`; the printer's `Z` and `7` are alike.
- Line 15's operand `+00000 3120 0000 00135` keeps its spaces, as typed
  (1967 p.10; planner's call 53).
- The FORMAT text lines (after lines 27, 31 and 33) have no
  carriage-return numbers. They are typed from the margin with spaces, at
  the columns measured on the image of p.68 (character pitch from the
  ADAMS header line):
  - HEADER: `M` at 0, `H` at 9, `X0` at 23, `Y0` at 40, `Z0` at 57;
  - IN: `d` at 0, `d.dddd` at 6, then `-ddddd.ddddd` at 18, 35 and 52;
  - OUT: `-ddddd.ddddd` at 18, 35 and 52.

  So the texts are 59, 64 and 64 characters: 7, 8 and 8 words of nine
  printer characters, as the FORMAT headers on p.70 say
  (`00 00000 00 0000 00007`, `00 00500 00 0000 00010`,
  `00 00300 00 0000 00010`; planner's call 33). `X0` in HEADER prints like
  `Y0`. The third field of IN and OUT prints as an overstruck `=`; it is
  read `-`, like the others.
- Lines 52-60 keep the listing's spacing between the two equations.
  Line 60 is `C_7=275./3456.`: the OCR's 24192 is wrong.
- Line 43's `≤` is `<=` in the REM text. Line 46's REM is
  `W_0 IS THE SECOND DERIVATIVE, W_K THE KTH BACK DIFF.`, with the
  subscripts spelled `_`.
- Line 105 is printed `CC=#NSHIFT if J=C`, re-read on the image at 5x;
  the file keeps it (planner's call 23).
- Line 111 is `P=Z, Q=Z`: Z is the zero register (planner's call 42).

## Running it

EXAMPLE3 runs with `1967-example3.data` (see `1967-drivers.md`), until
its data ends. Its compiled EXAMP has the sequences of p.70 at the same
words (LOOP 15, HEADER 51, IN 61, OUT 72, END 103) and the same twelve
reference words in the same order; F has COS and SIN, and END at 25
(p.71). ADAMS as compiled is longer than the listing's (END 421 against
347, p.72-74); its code is not compared.

The reference is a line-by-line replica of ADAMS as printed
(`adams_reference` in `tests/genie_programs67_test.py`): line 105 is
FALSE, so lines 106-110 always run (planner's call 23), and R is FIX's
(planner's call 62). With M = 6 the first set takes nine passes through
RLINT before BETA is FALSE, then 51 steps.

Line 107's last store, `W_(M+2)`, is one word past W's block of M + 1
(subscripts are not checked, milestone 1's choice). The program never
reads it. In these runs W is the last block STEX has made, so the word is
the first one of free storage: had another block followed W, it would
have been that block's back-reference word (each block is preceded by
the address of its codeword). The write does no harm here, and the
program is not changed.

## Checks

`tests/genie_parse67_test.py` parses the file
(`test_example_programs_parse`) and checks that the FORMAT text lines
are not read as labelled statements and have 7, 8 and 8 words
(`test_format_text_line_is_not_a_label`). `tests/genie_scribe_test.py`
checks the three FORMAT headers (`test_format_words`), and
`tests/genie_programs67_test.py` the run (`test_example3_runs`,
`test_adams_matches_the_replica`), the reference words
(`test_example3_reference_words`) and the sequences' first words
(`test_example3_frames`).

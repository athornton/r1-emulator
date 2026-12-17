# Task 6 report: Code generation II (predicates, Booleans, jumps, loops, AP2, BCD, NUMBERS)

Status: DONE_WITH_CONCERNS

Commit: `ab8bf2f` Generate 1964 GENIE predicates, jumps, loops and embedded AP2

## What I implemented (`src/r1_emulator/genie/codegen64.py`)

- **Marks and CC-relative transfers.** `_Mark`, `place`, `transfer`,
  `resolve`. A transfer inside one command is written `CC+n`/`CC-n`
  (octal), as in the POLY listing. `_Order.size` counts multi-word BCD.
  `self.barrier` stops `op()` folding and `to_register()` putting an AUX
  into an order that comes before a placed mark (a jump target).
- **Booleans** (p.84-85, as the brief gives them): `+` CLA/ORU, `*`
  CLA/AND, `-` CLA/SYD/ORU @77776, `/` CLA/SYS/AND @77777, `not`
  `-U ORU @77776`. Boolean strings keep their written order: the generator
  uses `rearrange_in`, and only `+ * -` operands are swapped, since ORU,
  AND and SYD commute.
- **`SL^k`/`IL^k`.** For a constant k: `CLA SL; LRS @d(15-k); ORU @77776`.
  For a variable k: `CLA k; BUS @d15,U->R; CLA SL; LRS *R; ORU @77776`.
  See the first concern about LRS and LUR.
- **Predicates.** `branch_false` and `branch_true` handle And, Or,
  relations, Booleans and EOV/NEO. A simple predicate that must fall
  through when true is `IF(t)TRA CC+1; TRA false`, the POLY form.
- **Jump** (SP64 p.99 words 4-32): for each case, the predicate, then
  `CLA @label` and a TRA to the shared store order `20040 ,U->CC`.
  A lone `CC=#A` is `CLA @A,U->CC` (word 37).
- **Conditional commands and conditional EXECUTE**: the cases are coded
  one after another, in the same structure as the jump (`cases`).
- **FOR/REPEAT.** Labels are `←FORk`/`←RPTk`, k = 1..9, a..z. When the FOR
  or REPEAT has a label of its own, that label is used instead.
  - REPEAT is `CLA incr; FAD-> param; TRA ←FORk+m` (`ADD->` for an
    integer parameter).
  - A B-register parameter with step ±1 uses `TRA ←FORk+m,Bi±1`.
  - A T register uses `T FAD incr,U->T`.
  - A constant increment omits the sign test. A constant final value is
    an operand, which is immediate for an integer.
  - Otherwise the increment and the final value are stored in `←INCk`
    and `←FINk`, and the sign of the increment picks the exit test.
- **AP2 lines** go through `asm.ap2_line(" " + text, opcodes=info.opcodes)`.
  Each LET opcode that a line uses becomes `NAME EQU nnnnn` after ORG.
  Internal names and LET constants that a line references get storage.
- **BCD** is placed inline as one `BCD` line, with its size counted.
  **NUMBERS** are placed inline as one `DEC`/`OCT` line per value.
- **Unlisted statements.** A statement type that is not listed now fails
  with its own type name, which fixes the Task 5 defect where every such
  statement was labelled "embedded AP2". `_NOT_YET` now holds only Io
  (Task 7).
- The module docstring records the new choices.

## POLY transcription: `programs/genie/1964-poly-listing.oct`

- **Pages.** SP64 PDF p.99 holds words 1-61, dated 3/24/64. PDF p.100
  holds the symbol table (P = parameter 0, Q = parameter 1; ←BGIN 1,
  ONE 33, TWO 40, THREE 46) and the external symbols.
- **How it was read.** I rendered the pages at 4x with PDFKit and read
  the digits from cropped images. The comments give the symbolic
  column, the decoded order, and the source line that each run of words
  codes.
- **Uncertain reading.** The first OP digit of word 35 is smudged and
  could be read as 3. I transcribed `20001` (STO), because words 44 and
  55 are clearly 20001 and code the same store of P. This is noted
  with `?` in the file and in `1964-poly.md`.
- **Opcode name.** Words 5, 14 and 23 are `45015`, which `r1 disasm`
  names LRS. The brief's template names LUR (45010). Noted in the file
  and the .md.
- **Check.** `r1 disasm` reads the file cleanly. Every CC-relative target
  agrees with the page-100 symbol table: ONE 33, TWO 40, THREE 46,
  END 57, and the store order at 32.
- `programs/genie/1964-poly.md` gains a section on the listing pages and
  the transcription notes.

Shape result: our POLY matches the listing field for field in all words
1-61, and `end == 0o57`. The M field differs only in word 2, which is
ours `77763` against the listing's `77764`, the difference from planner's
call 2. The test asserts that difference explicitly. ←ONEF is word 62.

## Tests

`tests/genie_codegen_test.py`:
- From the brief:
  - `test_boolean_templates`
  - `test_control_program_runs`
  - `test_booleans_and_lights_run` (1,0,1,0,0, then SL^13, IL^1 and
    NEO each give 1)
  - `test_numbers_and_bcd_words`, which also runs the program to show
    the `CC=#ARND` branch around the data
- My additions:
  - `test_light_with_a_variable_power`
  - `test_control_program_loop_forms` (REPEAT forms and ←FOR/←RPT labels)
  - `test_for_with_a_computed_increment_runs`: the general form, with
    positive and negative computed steps and a loop that runs zero times
  - `test_predicates_and_conditional_execute_run`: and, or, all six
    relations and a conditional EXECUTE
  - `test_ap2_uses_let_opcodes`
  - `test_unknown_statement_names_its_type`
- Changed: `test_not_implemented_yet_is_reported` now uses PRINT,
  because conditional commands compile now.

`tests/genie_shape_test.py`:
- `test_poly_matches_its_listing`
- `test_poly_runs`, parametrised over the brief's four light settings,
  plus SL1+SL2, which takes ONE and leaves SL2 on. With SL2 only, P is
  8.125 and SL2 and SL3 are both off afterwards, because TWO falls
  through into THREE.

TDD evidence:
- **RED.** With the new tests and the old `codegen64.py` (stashed), the
  focused run had 16 failed and 20 passed. Every new test failed with
  `not implemented yet` GenieErrors.
- **GREEN.** After the change: 36 passed.

Full gate: `uvx --with nox-uv nox -s lint typing test` gave lint OK,
typing OK, and **1190 passed, 2 xfailed**. The xfails are the two
pre-existing ones.

## Files changed

- `src/r1_emulator/genie/codegen64.py`
- `tests/genie_codegen_test.py`
- `tests/genie_shape_test.py`
- `programs/genie/1964-poly-listing.oct` (new)
- `programs/genie/demo-1964-control.genie` (new, verbatim from the brief)
- `programs/genie/1964-poly.md`

## Self-review

- All of the brief's interfaces are produced: Rel, And, Or, Not, Flag,
  CondAssign, Jump, For/Repeat, conditional and compound Execute, Bcd,
  Numbers, Ap2, Boolean arithmetic, and `SL^k`/`IL^k`.
- New code takes temporaries through `temporaries_for` and
  `registers_in`, which include `self.reserved`, so a fast parameter is
  never clobbered.
- No new reference words were needed. The `refs` mechanism is unchanged.
- The control demo values all match: .Y 31, .A 25, .B 6, .C 10, K 2,
  SUM 9, T 10, N 4, P 1, Q 2.
- The demo has no `.md` of its own. Task 9 creates `demos-1964.md`,
  which covers it.

## Concerns

1. **The 1964 notes PDF (`sources/102726212.pdf`) is not on this
   machine**, and `fetch_sources.sh` does not fetch it. Downloading it
   needs the user's OK, as the Task 5 ruling says. So I could not read:
   - p.85-87, the relation, FOR (general form A-D and condensed forms
     (A)-(D)) and conditional-command templates;
   - p.64-65, the SUBR words 141-146 and 174-176 that the brief says to
     derive the condensed FOR from.

   What does come from the brief, the digest or the POLY listing:
   - REPEAT's three orders;
   - the B-register `TRA ←FORk+m,Bi±1`;
   - `T FAD incr,U->T`;
   - "a constant increment omits the sign test, an integer final goes in
     the address field".

   These are my choices: the FOR test sequence, the relation code
   (L−R, then ZER/NZE/NNZ/POS/NEG/PNZ), the conditional-command layout,
   and the ←INCk/←FINk names. Each is marked as a choice in the code.
   The tests check behaviour, not word identity, for these. Once the PDF
   is available, they should be checked against p.85-87 and against
   SUBR words 141-146 and 174-176.
2. **LUR or LRS for `SL^k`.** The brief and the digest say LUR (45010).
   The POLY listing has 45015 (LRS) in all three places. I followed the
   listing, which the word-for-word shape test requires. I used the same
   opcode in the variable-k form, where the brief's template says
   `LUR *R`.
3. **A LET opcode in an AP2 line gets no implicit `@`.** `LIGHT +40000`
   with `LET #LIGHT=+42004` assembles with IM=0, while `SLF +40000`
   gets IM=4. That follows `asm.py`, where a raw code has no automatic
   immediate bit. The test pins it.
4. **Module size.** `codegen64.py` is now 1328 lines, still one
   `_Generator` class. It is still workable, but Task 7 (I/O) and the
   non-scalar work will push it further. A split, for example of
   loops and predicates, may be worth planning.

# Task 3 report: reading 1964 GENIE

Status: DONE_WITH_CONCERNS. Commit `d63f7af` on `tickets/genie` (not pushed).

## Implemented

- `genie/dialect.py`: `Dialect`, `GenieError(line, message)` (`str()` is
  `line N: msg` or just the message for line 0), `ERA_REFUSED`,
  `NOT_YET_1967` (exact copy), `dialect_for_era`, and `refused_1967(line,
  construct)`, which builds `"<construct> is 1967 GENIE"`.
- `genie/source.py`: `Statement(line, label, text, margin)` and
  `statements()`. A tab counts 4 columns: 0 is the margin, 1-11 a body
  line, 12+ a continuation joined with one space. The margin label rule is
  as in the brief. One addition: the label must be followed by whitespace
  (so `A_1 = 2` at the margin is not label `A`). Blank lines are skipped.
- `genie/lexer.py`: `Token`, `TokenKind` (NAME INT FLOAT OCTAL OP WORD
  HASH_NAME END) and `tokenize`. It follows p.6 names, the p.8 numbers
  and the power point of planner's call 1. Limits are refused citing p.8:
  integers of 2^14 or more, more than 14 numerals, exponent beyond ±70,
  and octal over 18 digits or containing 8/9. The `|` token's `value` is
  1 when it opens an absolute value and 0 when it closes one. A
  lower-case run that is not a WORD is split into one-letter names all at
  once, so `xif` is x·i·f, not x then `if`.
- `genie/nodes.py`: the frozen dataclasses of the interface, plus the
  aliases `Expr`, `Pred` and `Stmt`. Statements take `line` and `label`
  as keyword fields with defaults (`Repeat()`, `Rem("x")`). Also exported:
  the Literal aliases `NumKind ArithOp RelOp FlagName IoVerb`, and
  `LetItem(name, value: Num | Name, address: bool)`. The LetItem fields
  were not specified; a minus sign is folded into the Num, and `#NAME=` is
  `address=True`.
- `genie/library.py`: `Type`, `Shape`, `LibraryFunction`, and
  `LIBRARY_1964` with exactly the 18 entries of 1964 p.14/Task 4's list.
  It also has `VOCABULARY_1964` (the p.7 list, re-read from the page
  image) and `PRIVATE_REFUSED = {I R S U X Z}`.
- `genie/parser.py`: `parse(text, dialect)` by recursive descent, with
  definition sets, programs, one-line functions and every 1964 command
  form. 1967 dialect input raises `GenieError(0, NOT_YET_1967)`.
- `genie/__init__.py` re-exports `Dialect, GenieError, dialect_for_era,
  parse`.
- `asm.py`: a new public `is_setu(token)`, which wraps `_parse_setu`. The
  parser needs it for planner's call 5: a SETU first token makes a line
  AP2 only if the second token is an operation code (the item deferred
  from Task 1). The `r1 asm --ap2` path is unchanged.
- `pyproject.toml`: per-file ignores (C901, PLR0912) for genie
  `lexer.py` and `parser.py`, with reason comments.
- `tests/genie_spirel_test.py`: only reformatted by the `ruff format`
  hook. Task 2 committed it unformatted (two E501), which failed `nox -s
  lint`.

## Refusals and choices made (for docs/genie.md in Task 10)

- **1967 constructs**, each `"<X> is 1967 GENIE"`: `GO TO`, `+/`,
  `.=RSEQ`, `.=ORG`, TITLE, PAGE, SET, ACCEPT, DISPLAY, DPUNCH, INPUT,
  OUTPUT, INFER, ERASE, FORMAT, COMPLEX, REAL, ARRAY(S) (also as a later
  declaration word, as in `INTEGER ARRAY A`), and `EXECUTE
  SCRIBE/PRESCRIBE(...)`. A keyword followed by `=` stays a 1964 name, so
  `PAGE = 3` is an assignment. Several elements of one non-scalar in one
  command gives `"several elements of A in one command is 1967 GENIE
  (1964 p.23)"`.
- **Vocabulary (p.7, call 15):**
  - I R S U X Z are refused anywhere as a GENIE name: expressions,
    targets, FOR parameters, I/O lists, subscripts and EXECUTE names.
  - Any p.7 vocabulary name (compared in its 5-character AP1 spelling) is
    refused as a label, program, function, parameter, declared or LET
    name.
  - Registers keep their manual uses: `T6 = ...` (p.34) and `FOR B3`
    (p.29) are fine.
- **Predicates (p.25-26):**
  - A relation outside a predicate gives "relations stand only in
    predicates in 1964 GENIE (1964 p.25)", and so does `(A<B)+D`.
  - `F1 r F2 r' F3` is refused (p.25); `and`/`or` outside predicates are
    refused.
  - `not EOV`, and EOV/NEO used as operands, are refused (p.26).
  - The default case must be last (p.25), and a conditional may not be
    compounded (p.26).
- **Silent spots** (recorded in the parser docstring):
  - `SIN X2` (function then a single operand, no parentheses) is a call,
    as on p.12.
  - Declarations are read in one pass: a function must be declared
    before the line that calls it. One-line function definitions also
    count as functions.
  - Several declaration words may share a statement (from 1967 p.13;
    1964 is silent).
  - A REM before SEQ is accepted and dropped.
  - Declarations and LETs between programs are accepted (Task 4 may
    enforce "before any SEQ").
  - A superscript or subscript of more than one token needs parentheses,
    `^(...)` or `_(...)`.
  - A unary `+` that is not an octal number is refused (p.8).
  - Labels before SEQ are refused.
  - END must be at the margin, and LEAVE must end the file.
- `LET #NAME=+nnnnn` with exactly five octal digits adds NAME to the AP2
  operation codes for later lines of that program, or of the set if it is
  in the DEFINE section (call 16).
- `ROW` is declared with a MATRIX argument and `LENGT` with a VECTOR one,
  as p.14 says. NEWTN calls `ROW(COEF)` on a VECTOR, so if Task 4 checks
  argument shapes it must allow this (they are the same routine, *210).

## Tests

`tests/genie_parse_test.py` has 48 tests: every test the brief names,
plus tests for the GenieError str, tab columns, label-only and
continuation errors, number limits, tokens, other statement forms
(Rem/Declare/Let/For/Repeat/Io/Numbers/Bcd/Flag), predicates, several
sets with one-line functions, 1967 refused, 1967 keywords as 1964 names,
`asm.is_setu` and the library.

File-line numbers in `test_command_forms` match the brief (9, 10, 20, 29)
with no adjustment.

TDD evidence. I wrote the test file before any implementation, but did
not run it until the implementation existed. I then showed RED by moving
the package aside:

```
$ mv src/r1_emulator/genie <scratch>; uv run pytest tests/genie_parse_test.py -v
E   ModuleNotFoundError: No module named 'r1_emulator.genie'
ERROR tests/genie_parse_test.py
=============================== 1 error in 0.11s ===============================
```

GREEN:

```
$ uv run pytest tests/genie_parse_test.py -q
48 passed in 0.10s
$ uvx --with nox-uv nox -s lint typing test
================== 1118 passed, 2 xfailed in 79.19s ==================
nox > * lint: success
nox > * typing: success
nox > * test: success
```

The first runs found 4 errors in my own tests, not the code:
- `F(Z)` in the helper, since Z is vocabulary;
- the line number of ONE;
- `-2*8`, which is -2×10^8;
- margin-label helper lines.

## Transcriptions

I rendered the pages at 4× and 8× from the PDFs (SP64 p.98; 1964 p.61,
p.71, p.72, p.7, p.64) and checked every line against the image.

- **POLY** matches the planner's reading.
- **SUBR** matches the planner's reading. Its `.md` records these
  readings:
  - `|` is ≠ (p.42 confirms the lister loses the `=`);
  - `*` is ≮ (the p.64 words 150-153 skip `02510` T4);
  - the stray `:` in `V1 := SCLR V1` and before names is printing noise;
  - `LNG2=` is printed with an odd glyph;
  - `.J` is lower-case j.
- **NEWTN** differs from the plan in one place: line 4 prints
  `NEWTN(COEF,GUESS).= SEQ` with a space after `.=`, and the file keeps
  it (the parser allows it, p.39).

## Concerns

1. **NEWTN `COEF_(J,M)` is very likely a misreading, and Review Focus 1
   rests on it.**
   - At 8× the subscript is a plain vertical stroke followed by `M`. It
     has no J hook (every other J on the page has one) and no visible
     comma. It has the shape of the page's `1`.
   - p.71 (the program's description, which the plan did not cite) says
     COEF is a vector "of length n" holding the coefficients
     A(n-1)..A(0) of one monic polynomial. With FN starting at 1.0, the
     M loop is Horner's rule: `FN = COEF_M + FN×GA`. With `COEF_(J,M)`,
     a vector of length L is indexed as a matrix.
   - The reading is probably `COEF_(1M)` (1×M) or `COEF_M` with a stray
     mark.

   I kept the brief's text, because the brief gives it verbatim and
   Tasks 4 and 8 build on it. Both readings parse; the parser does not
   care. The evidence is in `programs/genie/1964-newtn.md`. The
   controller or user should decide. Changing it is a one-line edit, but
   it changes Review Focus 1, Task 4's
   `test_vector_parameter_with_two_subscripts_is_allowed`, and Task 8's
   expected NEWTN results.
2. `asm.py` gained the public `is_setu`, which is outside the brief's
   file list. It is needed for the call 5 rule deferred to this task.
3. `tests/genie_spirel_test.py` was reformatted (Task 2 left it failing
   lint).

## Files

- New:
  - `src/r1_emulator/genie/{__init__,dialect,source,lexer,nodes,parser,library}.py`
  - `programs/genie/1964-{poly,subr,newtn}.{genie,md}`
  - `tests/genie_parse_test.py`
- Modified:
  - `src/r1_emulator/asm.py`
  - `pyproject.toml`
  - `tests/genie_spirel_test.py` (format only)

## Fix note: the NEWTN subscript

Following the controller's ruling, listing line 15 is read as
`FN = COEF_M+FN*GA`. The stroke before `M` also appears in the line 5
declaration `INTEGERS J,K,L,M`, so it is a lister mark; p.71 confirms it,
calling COEF a vector "of length n".

- Changed `programs/genie/1964-newtn.genie` (file line 12) to the single
  subscript.
- Rewrote the note in `programs/genie/1964-newtn.md` to give both pieces
  of evidence.
- No Task 3 test had pinned the two-subscript reading through NEWTN.
  Added two tests:
  - `test_vector_with_two_subscripts_parses`: an inline `VECTOR V`
    program with `V_(J,M)`, for 1964 p.22 rule 9;
  - `test_newtn_horner_step_has_one_subscript`.

Results:
- `tests/genie_parse_test.py`: 50 passed.
- `nox -s lint typing test`: lint, typing and test all pass (1120 passed,
  2 xfailed). The first lint run only reformatted the new test.

Superseded: concern 1 above. Task 4's
`test_vector_parameter_with_two_subscripts_is_allowed` and Task 8's
NEWTN expectations should now use the one-subscript reading.

## Fix note: review round 1

1. **EOV and NEO as operands.** `named()` now refuses EOV and NEO
   outside a predicate, with "EOV and NEO stand only as predicates (1964
   p.26)". This catches `A = EOV`, `A = NEO+1`, and `EOV+1` inside a
   predicate. New test: `test_eov_and_neo_are_not_operands`.
2. **`not (B<C)`.** I re-read 1964 p.25 from the page image (4x) and
   p.23.
   - p.23 rule 12: `not` applies to "a Boolean scalar operand".
   - p.25: predicates are relations, Boolean expressions, and compounds
     joined "with the operations 'and' and 'or'". The binding order
     lists arithmetic operations, relations, 'and', 'or', with no `not`
     over predicates. The page's only `not` is `not(SL^n)`, a Boolean
     operand.

   So the refusal stays. It now has its own message, "not applies to a
   Boolean operand, not to a relation (1964 p.23, p.25)", with a code
   comment citing both pages. New test: `test_not_of_a_relation_is_refused`,
   which also checks that `not(SL^2)` is still accepted.

   Aside: the p.25 example's continuation reads `... + not(SL^n)` /
   `D < m+p`, which looks like a word lost at the line break. Nothing
   depends on it.
3. **`T4 FOO X5`.** The test now asserts the specific message:
   `match="cannot read 'FOO' here"`.

Results:

```
$ uv run pytest tests/genie_parse_test.py -q
52 passed in 0.09s
$ uvx --with nox-uv nox -s lint typing test
================== 1122 passed, 2 xfailed in 81.73s ==================
nox > * lint: success
nox > * typing: success
nox > * test: success
```

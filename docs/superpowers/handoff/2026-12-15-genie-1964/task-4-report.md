# Task 4 report: analysis (names, types, storage, LET, reordering, rearrangement)

Status: DONE_WITH_CONCERNS (size only; see Concerns)
Commit: 18634e9 "Analyse 1964 GENIE programs" on tickets/genie (not pushed)

## Implemented

`src/r1_emulator/genie/analyse.py`:
- `Storage` enum; `Symbol` and `ProgramInfo` exactly as the brief gives them
  (`ProgramInfo.opcodes` has a default factory). `Type` and `Shape` are re-exported.
  Also exported: `TRUE_WORD`/`FALSE_WORD` (1964 p.20).
- `analyse_set(dset, dialect)`: one `ProgramInfo` per one-line function and program,
  in source order. 1967 raises `GenieError(0, NOT_YET_1967)`.
  - Externals come from set-level declarations and one-line functions (p.9, p.13).
    A program's own parameters are PARAMETER (k is 1-based) and keep their declared
    type and shape. Conflicting declarations are refused (p.10).
  - Internals: declared INTEGER/BOOLEAN/SCALAR after SEQ, or inferred. A name seen
    first on the right is FLOAT. A name seen first on the left takes the right side's
    type, worked out in coded order (p.11, p.83). A type mismatch adds the exact
    comment text and compiles anyway. A shape mismatch is an error.
  - Labels are LABEL. `#label` must be a label of the program, or `#END` (p.27).
  - RESULT (`RESUL`) is REGISTER, with `register="T7"` for a scalar and `fixed=0o240`
    for a non-scalar. Its type and shape are the program name's declaration, or FLOAT
    SCALAR (p.12-13, p.78). RESULT on a right side is refused.
  - LET (p.15-16):
    - number constants: int needs INTEGER first, Boolean needs BOOLEAN first;
    - octal words;
    - TRUE/FALSE;
    - register aliases (T4-T6, B3-B5, CC, SL, IL);
    - name aliases, which share the target's Symbol object;
    - `#NAME=+addr` gives a fixed codeword;
    - `#NAME=+nnnnn` goes into `opcodes` and is not a symbol.
    A LET after the name has been used is refused. At set level only `#` items are
    allowed.
  - Vocabulary: B6/PF are refused (p.34), other vocabulary names are refused as
    private names (p.7). TRUE/FALSE become Boolean CONSTANT symbols when used.
  - Checks:
    - distinct left sides (p.23);
    - EXECUTE needs a declared function: "FOO is not declared FUNCTION (1964 p.30)";
    - explicit-only library routines need EXECUTE, and library argument counts and
      shapes are checked (p.14);
    - subscripts must be integer scalars (p.22);
    - FOR/REPEAT nesting and distinct parameters (p.28);
    - PUNCH/READ only on externals and parameters (p.32);
    - a program may not call itself (p.13);
    - operand types and shapes follow p.20-22.
  - Names first seen in an AP2 address field become INTERNAL FLOAT. Register names
    and the vocabulary are skipped (call 15).
  - Compound commands are reordered in the body. A compound EXECUTE is split into
    `Assign` + `Execute` in coded order, and the first one takes the label.
  - One-line functions get the body `[Assign((RESULT=value, *equations) reordered)]`.
- `reorder` follows the brief's p.19 algorithm. `rearrange` and `temporaries` follow
  p.88-89 and the brief's Sethi-Ullman rule, with a call counting 9.

Small edits to Task 3 files:
- `nodes.LetItem` gains `opcode: bool = False`, which the parser sets for a
  five-digit `#NAME=+nnnnn`. `Num` loses the digit count, so analysis could not
  otherwise tell `+00247` (opcode) from `+247` (address), as planner's call 16
  requires.
- `genie/__init__.py` re-exports `analyse_set`.

## Tests and results

`tests/genie_analyse_test.py` has 24 tests: every test the brief names, plus tests for
temporaries, numerator-first, the one-line function info, LET before use, LET needing a
declaration, compound types in coded order, compound EXECUTE splitting, vocabulary,
AP2 names, missing labels, RESULT and library shapes, 1967.

Controller rulings applied:
- `test_vector_parameter_with_two_subscripts_is_allowed` uses an inline `G(V)` with
  `VECTOR V` and `A = V_(J,M)`, and asserts that V stays a VECTOR PARAMETER. It also
  asserts that NEWTN analyses without error and that COEF stays a VECTOR PARAMETER.
- NEWTN's `ROW(COEF)` on a vector is accepted (cited choice below).

TDD:
- RED: `uv run pytest tests/genie_analyse_test.py -v` gave
  `ModuleNotFoundError: No module named 'r1_emulator.genie.analyse'` (collection error,
  "1 error in 0.09s").
- First GREEN attempt: 2 failures.
  - POLY's `CC=#END` was refused. Fixed: `#END` is allowed.
  - My test used `X`, which the parser refuses (p.7). Fixed by using `W` in the test.
- GREEN: `uv run pytest tests/genie_analyse_test.py tests/genie_parse_test.py -q` gave
  76 passed.
- `uvx --with nox-uv nox -s lint typing test` passed lint and typing, with 1146 passed
  and 2 xfailed. One mypy error had come up along the way and was fixed before the
  final run.

Historical programs:
- POLY, SUBR (with REMND) and NEWTN analyse without error.
- SUBR produces one comment, which is legitimate under p.83:
  `line 29: equating unlike types: VPRIME is floating point, right side is integer`
  (the case `0` in the conditional command).

## Choices where the manual is silent

These are in the module docstring and at the code.
- Octal literal type: integer if the word's exponent field is +0 (BMO XI-5), else
  floating point.
- LET:
  - `LET K=3` needs `INTEGER K` first, and `LET t=TRUE` needs `BOOLEAN t` first
    (p.15 "if ... first been appropriately declared"); otherwise it is refused;
  - a float value for a name declared INTEGER or BOOLEAN is refused;
  - an octal value for a name declared INTEGER is allowed ("should not" only).
- A program may LET its own name a fixed codeword (p.15). The program then has an
  EXTERNAL function symbol of its own. A set-level `LET #P` for a set program also
  creates one.
- A compound EXECUTE is split into Assign + Execute in coded order (p.30 "parallel to
  the arithmetic command").
- A dependency cycle among equations 2..n codes the highest-numbered remaining
  equation first (p.19's right-to-left preference).
- Library shapes:
  - a non-scalar position takes a vector or a matrix: ROW and LENGTH are one routine
    (*210, p.14 and p.54), and NEWTN applies ROW to a vector (p.72);
  - CONTROL's arguments are not shape-checked, since 'f' is any name (p.14).
- Subscripts must be integer scalars (p.22 rules 8-9).
- `#END` is a valid jump target (POLY, SP64 p.99).
- rearrange:
  - an element with name or number subscripts is a simple variable;
  - a leading unary minus folds into the term's sign;
  - a divisor never leads a ×/÷ string: the first multiplied term in sorted order
    leads, because GENIE has no reciprocal.
- Register types: B1-B5, SL, IL and CC aliases are integer. T4-T7 take the type of
  their first value. LET may name T4-T6, B3-B5, CC, SL and IL (the interface's list).
- Labels are given type INTEGER, shape SCALAR.

## Self-review

- Every interface signature matches the brief. `ProgramInfo.body` keeps
  Declare/Let/Rem etc. statements; codegen can skip them.
- `rearrange` is not applied to the body. The codegen (Task 5) calls it, as the brief
  lists it as a separate function.
- `docs/genie.md` is not written; that is Task 10's job. The choices are recorded in
  the code.

## Concerns

- `analyse.py` is about 1230 lines, larger than parser.py (846), because of the
  type, shape and LET checks. I did not split it.
- The strict checks rest on manual rules: LET needing a declaration, Boolean/numeric
  mixing, and unary minus on non-scalars. Later demo programs must follow them (no
  extensions).
- The LetItem `opcode` field changes a Task 3 node. It has a default, and no existing
  tests change.

## Fix round 1 (review findings), commit 1fcbbe9

1. **Library argument shapes are exact.** `library_shapes` now checks each argument against the shape `LIBRARY_1964` gives for that position (1964 p.14). The one relaxation is ROW, which also takes a vector, with two citations: NEWTN uses it that way (p.72), and ROW is the same routine as LENGTH (*210, p.14 and p.54). LENGTH stays vector-only. Test: `test_library_shapes_are_exact`. It checks that `COL(V)`, `EXECUTE VSPACE(M,3)` and `LENGTH(M)` are refused with p.14, and that `ROW(V)` and `ROW(M)` are accepted.
2. **Reordering follows LET aliases.** `reorder(equations, key=_key)` takes an optional key function; the plan's signature still works through the default. The analyser passes `name_key`, which resolves aliases, and `check_distinct` uses it too. Test: `test_reorder_follows_let_aliases`. With `LET ALPHA=BETA`, `Y = ALPHA + 1.0, BETA = 2.0` is coded as [BETA, Y].
3. **Rearrangement applies only to numeric scalar strings.**
   - `rearrange(expr)` keeps the plan's signature. Its docstring now states the precondition (p.88-89 rearrange arithmetic formulae).
   - The analyser records each Boolean or non-scalar `+ - * /` operation in the new field `ProgramInfo.as_written: set[BinOp]`. Nodes are frozen and equal by value, and a program's types never change, so membership is well defined.
   - New `rearrange_in(info, expr)`: a string with any operation in `as_written` keeps its order, though its sub-expressions are still walked. **Task 5 should call `rearrange_in(info, expr)`, not `rearrange`.**
   - Tests: `test_boolean_strings_are_not_rearranged` (Boolean `P - (Q*W)` is unchanged, while plain `rearrange` would change it; numeric `A - (A*A)` still becomes `-(A*A) + A`) and `test_nonscalar_strings_are_not_rearranged` (`M*(N+P)` on matrices is unchanged).
4. **Citations and recorded choices.** These are in the module docstring and at the code.
   - `#END`: now cites p.27 ("'END' is a label in every program and may be transferred to").
   - LET of a declared name to another name: the false p.16 cite is removed, and the refusal is recorded as a choice.
   - A shape mismatch across `=` is an error: recorded as a choice, with the page cite dropped from the message.
   - DATA/READ into a LET constant: now cites p.15 (a constant has no storage) and is recorded.
5. **Lint.** In the first round, `prek run --all-files` did not check the untracked new files. Once they were tracked, ruff found these problems, now fixed:
   - D401 docstrings;
   - C901/PLR0912 in `statement` and `expr`: `statement` now uses a handler table, and new helpers `unary`, `_num_type`, `jump`, `repeat` and `let_statement` take work out of both;
   - S101 asserts: `let_number` and `let_name_value` now take typed values;
   - FURB171 and ISC004.

Commands and output:
- `uv run pytest tests/genie_analyse_test.py tests/genie_parse_test.py -q` gave 80 passed, with 28 analyse tests.
- `uvx --with nox-uv nox -s lint typing test` gave lint success, typing success, and 1150 passed with 2 xfailed.

`analyse.py` is now 1323 lines; the size concern stands.

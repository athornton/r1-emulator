# Task 5 report: Code generation I (1964 GENIE), resumed from WIP 819b720

Status: DONE_WITH_CONCERNS

Commit: 05290df "Generate 1964 GENIE code for programs, expressions and calls"
(on top of 819b720; nothing earlier rewritten).

## What the WIP had, and what I did with it

Compared against the brief, the WIP covered everything Task 5 asks for:
codegen64.py (frame, storage layout per call 3, expressions, calls,
RESULT, LET constants, one-line functions, `name_order_fields`,
"not implemented yet" / "(milestone 2)" errors), objfile.py
(`CompiledProgram`, `dumps`/`loads` in call 7's format), compiler.py
(`CompiledSet`, `compile_source`, `compile_file`, `split_ap1`, 1967
refusal), tests/support/genie.py (`fields`, `compile64`, `program`,
`value_of`, `assert_printout`, plus `load_all`), the REMND listing
transcription with p.67 back-translation comments, and its notes in
1964-subr.md. Every brief-named test exists and passed; REMND's shape
test matches the listing (fields of words 1-15, M except CC-relative,
end = 0o13, refs ((0o16, 1),) holding INT).

The `X` test: already fixed in the WIP. The scalar set uses W and
H(Y); no genie test uses a p.7 vocabulary name.

POLY/SUBR stop at "CC=# jumps" and NEWTN at "FOR and REPEAT": those are
Task 6 per the plan ("Code generation II: predicates, Booleans, jumps,
loops..."), so left as clean "not implemented yet" errors.

Kept: all of the WIP's logic. Changed:
- ruff D401: five docstrings made imperative (`_pf`, `multiplied`,
  `representation`, `prologue`, `epilogue`).
- ruff C901 (not in the controller's list; appeared once D401 was
  visible): `type_of` split out `result_type(name)`; `gen` split out
  `compute(e, want)` (the match over non-operand forms).
- ruff N802 on the two brief-named tests (`..._T7ST`, `..._TW47`):
  kept the brief's names with a per-line `# noqa: N802` (the names are
  the listing's labels).
- mypy exhaustive-match at `operand`: explicit
  `case Not() | BinOp() | Power() | Sub() | Call(): return None`.
- mypy unreachable in `type_of`: removed the dead trailing
  AssertionError (the match is exhaustive over Expr).
- `_calls(e: Expr)`, `_names(e: Pred)` instead of `object`, with
  exhaustive cases; `_calls` now also looks inside subscripts.
- ruff format reflowed some WIP lines (no logic change).

Added tests (tests/genie_codegen_test.py):
- `test_value_of_reads_an_internal_scalar`: runs F(W) with W=2.0 and
  reads A = 3.5 and ←T7ST through the `value_of` helper.
- `test_name_order_fields_hold_the_name_word`: the four fields rebuild
  `name_word("INT")`.
- `test_prologue_k1_non_scalar`: `T7 STO B6,B6+1`, then the k>1 form
  with SPF 77764, and the 3-word epilogue.

TDD: these are tests of WIP code that already existed, so no RED phase;
the first version of the value_of test failed because I passed an
address for a single scalar parameter, which per p.80 arrives as its
value in T7. The test was wrong, not the code; fixed the test.

## Verification

- `uv run pytest tests/genie_codegen_test.py tests/genie_shape_test.py`:
  15 passed.
- `uvx --with nox-uv nox -s lint typing test`: lint OK, typing OK,
  1165 passed, 2 xfailed (the pre-existing two).
- `uv run r1 disasm programs/genie/1964-remnd-listing.oct` agrees with
  the comments.
- Manual check: G(A) calling FUNCTION F(Y) through `TSR @*F` returns
  3.0 for A=2.0; a k=1 VECTOR parameter program runs to HTR.

## Files changed in 05290df

- src/r1_emulator/genie/codegen64.py
- src/r1_emulator/genie/compiler.py (format only)
- tests/genie_codegen_test.py

## Concerns

1. The "fast single parameter" template (p.77, `←BGIN PF RPA,WTG END`,
   `END TRA Z`) is in codegen64 but unreachable: the parser refuses a
   register name (T4-T7, B1-B5) as a parameter, per the p.7 ruling
   (call 15). So it is untested. Either the p.7 refusal should allow
   a single fast parameter, or the fast path should go. Needs a
   ruling. (The code writes `TRA @Z`; it assembles to the same word as
   the brief's `TRA Z`.)
2. codegen64.py is ~850 lines, beyond a "small template functions"
   module; not split, per instructions.
3. `test_integer_is_floated_with_TW47` and `..._T7ST` use per-line
   `noqa: N802` to keep the brief's names. Renaming to lowercase is the
   alternative if the controller prefers.
4. The 1964 manual PDF (sources/102726212.pdf) is not in sources/ on
   this machine, so I could not re-render p.62/p.77 myself; I relied on
   the WIP transcription, the digest and the brief.

## Fix: single fast parameter (controller ruling on concern 1)

Commit: 743fda2 "Accept a single fast parameter in 1964 GENIE (p.77)".

Changed:
- library.py: `FAST_PARAMETERS_1964 = {T4, T5, T6, B3, B4, B5}`, with a
  docstring citing p.77, p.47/p.102 (T7) and p.34 (B1, B2).
- parser.py: new `_parameters(line, text)`, used by both `.=SEQ`
  programs and one-line functions. A single parameter in that set is
  accepted, and every other parameter goes through `_private`, so the p.7
  error still covers T7, B1, B2, B6, PF, SL, IL, I R S U X Z and any
  register among two or more parameters.
- analyse.py `param`: a fast parameter is Storage.PARAMETER with
  `register=key`, and it is FLOAT for T, INTEGER for B.
- codegen64.py: the private `_FAST` set (which wrongly held T7, B1, B2)
  is replaced by `FAST_PARAMETERS_1964`. `value()` treats a fast
  parameter like a named register, so a B register is `@B4` as an
  operand, not `B4`. The fast END is now written `TRA Z`, as the brief
  gives it. The word is the same as before (`01 01000 00 4000 00000`).
  The module docstring's fast-register list is corrected.

Tests (TDD):
- tests/genie_parse_test.py: `test_single_fast_parameter_is_accepted`
  (T5, B4) and `test_fast_parameter_refusals` (T7, B1, B6, PF, SL, Z,
  `T5,A`, `A,B4`, each a p.7 error).
- tests/genie_analyse_test.py: `test_single_fast_parameter_is_its_register`
  (storage, register and type for T5 and B4), and
  `test_register_among_several_parameters_is_refused` (`T5,D`; `T7`).
- tests/genie_codegen_test.py: `test_single_fast_parameter_frame`. Word 1
  has the fields of `47 21641 00 0001 …` and its CC target is END. Word
  END is exactly `01 01000 00 4000 00000`. There is no SAVE or UNSAVE.
  It then runs F(T5) with T5 = 2.0 through `GenieSpirel1964.call` and
  gets T7 = 3.0.
- RED: `pytest ... -k "fast or register_among"` gave 3 failed, 2 passed.
  The three acceptance tests failed with the p.7 error, and the two
  refusal tests already passed. GREEN: 5 passed.

Command: `uvx --with nox-uv nox -s lint typing test`. Lint successful,
typing successful, 1170 passed, 2 xfailed. Lint first flagged RET503 in
`value()`; I fixed it with `return self.not_yet(...)`, as
`representation()` does.

Still open: how the caller loads a fast parameter. `single()` still
sends one argument to T7, so a GENIE call of a program whose
parameter is T5 would not put the value in T5. Nothing in this
milestone calls one, and the manual's caller side for fast parameters
is not in the digest. Flagged for a ruling if a later task needs it.

## Fix round 1

Commit: fac3dbf "Fix 1964 GENIE review findings: fast register, reference block, calls".

1. **The fast parameter's register was used as a temporary.** `_Generator`
   now has a `reserved` set holding the fast parameter's register.
   `named_registers` returns `named | reserved`. That function is the one
   source for both places that choose temporaries (`self.free` in
   `command`), so neither `preload` nor `save` can take the register.
2. **The reference block was found by guessing.** Codegen has a new
   `generate_program(info, dialect, *, fast_callees=...) -> Generated(ap1,
   refs)`, where `refs` lists the reference-word labels in the order
   written. `generate()` keeps its brief signature and returns `.ap1`.
   `compiler._compiled` now takes the block from
   `assemble(ap1).symbols[first label]` and the label count. The
   source-line BCD pattern match is gone.
3. **A call of a fast-parameter program.** `compile_source` now analyses
   every definition set before generating any code. It collects the
   programs whose single parameter is in `FAST_PARAMETERS_1964` and passes
   them as `fast_callees`. `call()` raises "not implemented yet: a call of
   F, whose parameter is fast", with a comment: p.77 gives only the
   callee's side.

Regression tests, all in tests/genie_codegen_test.py and all RED before
the fix:
- `test_fast_parameter_register_is_not_a_preload` uses the reviewer's
  F(T6) probe. It runs the code with T6=10, B=3 and expects T7 = 20.0.
  Before the fix it got float 13.0.
- `test_fast_parameter_register_is_not_a_temporary` uses the reviewer's
  F(T5) probe with eight cells and T5=1000, and checks T7. Before the fix
  the value was wrong.
- `test_reference_word_right_after_a_fast_end` uses the reviewer's
  `RESULT = G(T5)` probe. It checks that G's word is END+1 and that refs
  is `((END+1, 1),)`. Before the fix refs was `()`.
- `test_call_of_a_fast_parameter_program_is_not_yet`: K(W) calls F(T5).
  Before the fix it did not raise.
- RED run: `uv run pytest tests/genie_codegen_test.py -q` gave 4 failed,
  15 passed. GREEN: codegen and shape tests, 20 passed.

Command: `uvx --with nox-uv nox -s lint typing test`. Lint successful
(after making one test's `match=` a raw string for RUF043), typing
successful, 1174 passed, 2 xfailed.

Side effect: `compile_source` now reports an analysis error in a later
definition set before a generation error in an earlier one. Before, the
earlier set's generation error came first.
Minor findings left alone, as instructed.

# Task 8 report: the non-scalars SUBR and NEWTN need

Status: DONE_WITH_CONCERNS. Commit `dda8bd8` on `tickets/genie`, "Run SUBR,
REMND and NEWTN: the vectors and matrices 1964 GENIE examples use". It is
signed, and not pushed.

## What was implemented

### The SUBR transcription: `programs/genie/1964-subr-listing.oct`

- The brief's p.63-65 are PDF pages, as are p.68-70. PDF p.63 starts
  SUBR's listing, PDF p.65 has the symbol table and p.66 the external
  symbols. The printed listing has no page numbers of its own.
- Words 1-212 (octal) were transcribed from page images rendered at 4×
  and cropped.
- Two independent checks were made:
  1. `r1 disasm` of every word against the back-translation on PDF
     p.68-70. All 138 words agree field by field. The only difference is
     a name: the back-translation calls 20040 NOP, and `r1 disasm` calls
     it WTG.
  2. Every CC-relative address against the symbol table on p.65:
     - LNG1 213, LNG2 214, DPROD 215, .J 216, ←P1 217 and HALFP 220;
     - ←NUMB 222 (0.001) and 224 (0.05);
     - ARND 46, EVN 47, COMPA 55, LOW 113 and COMPB 126;
     - ←FOR1 141, ←RPT1 174 and OMIT 177.
- END is word 210. REMND's reference word is at 221 (p.66 symbol table),
  and INT's is at 16 in REMND. ←ONEF is at 223 (back-translation).
- No digit is uncertain.
- The comment on each word is the back-translation with the listing's
  names, plus the source the run of words codes. The left column of p.63
  is the word offset from the last label, not a line number, so the
  comments cite no line numbers.
- `1964-subr.md` gained a section on all of this.

### Drivers and data

- `1964-subr-driver.genie` (INT and RUNSU), `1964-subr.data` and
  `1964-subr-low.data` are verbatim from the brief.
- `1964-newtn-driver.genie` and `1964-newtn.data` differ from the brief;
  see Concern 1.
- `1964-drivers.md` documents all of them.

### `runtime64.py`

- **`call_stex(s, m, codeword_address, length, then)`**, as specified.
  - Before jumping to STEX's first word, it keeps PF, B1, B2, U, R and
    T7 in Python, sets B1 and B2, and points PF at the trampoline.
  - The trampoline is one word, which `install()` TAKEs before STEX is
    activated. It is registered as `"trampoline"` in `stand_ins_named`.
  - When STEX returns there, the trampoline restores those registers,
    sets CC to return through PF, and calls `then(m, b1)`.
  - Pending returns are a stack, held per `GenieSpirel1964` in a
    `WeakKeyDictionary`, so `spirel.py` is untouched.
  - If STEX is not active, the run stops with a `GENIE:` message.
- **`_create`** makes a vector or matrix of zeros in the p.82 standard
  forms:
  - a vector is `codeword(n, F-1, index=1, B1)`;
  - a matrix is a `*` block of row codewords, `indirect=True`, and each
    row is `codeword(n, row-1, index=1, B2)`.

  It does this through chained `call_stex` calls. It reads addresses
  again after each call, because STEX may move blocks.
- **New stand-ins**, all in `STAND_INS`:
  - **LENGTH/ROW (*210):** a null codeword gives 0.
  - **COL (*211):** the length of the first row; a vector fails.
  - **VSPACE (*213) and MSPACE (*214):** they take their parameters from
    the B6-list and drop them. A length of 0 only frees.
  - **Copy (*220):** a null B1 is set to 240 before the copy, and B1
    returns as 240, as p.55 says. A null source frees the destination.
  - **Multiply (*223):** vector·vector only, with an integer result if
    every element is an integer. Matrices fail with "not implemented
    yet: *223 of matrices (milestone 2)". An operand in U* is freed
    (planner's call 10).
  - **Scalar × non-scalar (*226):** U* is scaled in place, otherwise a
    new U* is made. An overflow stops the run instead of hanging
    `float_word`.
- **\*212** is now resumable, and does DATA and PRINT of vectors and
  matrices:
  - DATA reads `n, e1..en`, or `m, n` and then the rows (p.31-32). It
    makes the vector or matrix anew through STEX, which frees the old
    block, and then goes on with the next parameter word.
  - PRINT reads through the codeword.
  - PUNCH and READ of arrays stop with "not implemented yet".
- `print_lines` handles arrays.

### `codegen64.py` (still one module)

- **Subscripts (p.81):**
  - Computed indices are coded left to right, all but the last kept on
    the B6-list. The last goes into its B register at once, so a simple
    index to its right cannot clobber it in U. The rest are loaded right
    to left.
  - Simple indices are loaded with `21740 J,U->Bk` in a formula and with
    `CLA` for a store (SUBR words 55 and 76).
  - B registers in `self.reserved` (a B3-B5 fast parameter) raise "not
    implemented yet".
- **Element load:** `CLA+40 *PF+d(k-1)` or `CLA+40 *REF`.
- **Element store:**
  - In general it is value, `STO B6,B6+1`, the indices,
    `CLA B6-1,B6-1`, `STO elem` (words 75-100).
  - A value that is one name or number is loaded after the indices.
  - 0 is `Z STO` (word 114).
- **Scalar product:** `CLA V1,U->B1`, `CLA V2,U->B2`, `TSR *223`.
- **Non-scalar equations:** `B = A`, and `B = s A` or `B = A s`:
  - copy to U* (`Z TSR *220,U->B1`);
  - then `LDR s` and `R TSR *226`, or a computed scalar followed by
    `SB1 @Z`;
  - then the p.83 store template (SUBR words 37-44).

  Anything else raises "vector and matrix arithmetic (milestone 2)".
- **PRINT/DATA parameter words** for non-scalars: `PF+(k-1)`, or the
  reference word (planner's call 8).
- **`EXECUTE VSPACE/MSPACE`, `LENGTH/ROW/COL`:** the existing call
  paths already push `*` codeword addresses (parameter word or reference
  word).
- **FOR, REPEAT and conditional equations** now follow the 1964 notes.
  See "Contradictions" below; the SUBR shape test required this.

## Tests and results

`uvx --with nox-uv nox -s lint typing test` passes: lint and typing are
clean, with **1221 passed and 2 xfailed** (the two existing xfails).
`tests/library_test.py` passes unedited (378 passed).

- **`tests/genie_programs_test.py`**
  - `subr_reference` and `test_subr_reference`.
  - `test_subr_runs`: the printer equals `format_lines` of the reference
    values plus the `DATA SC/A/B` lines. VPRIME_3 prints `+0`, and SL is
    0 at the end.
  - `test_subr_low_path`: SCNT_2 prints `+0`, VPRIME prints `VPRIM`
    alone, and SL1 is off.
  - `newtn_reference` and `test_newtn_runs`: G within 1e-9 relative and
    POFR within 1e-9 absolute, with G ≈ (1, 2).
  - `test_remnd_driver` now compiles `1964-subr.genie` itself.
- **`tests/genie_shape_test.py::test_subr_shape`** checks:
  - words 1-2 exact and word 3's fields;
  - the three END words exact;
  - the call-target list equals the brief's 11 entries, and equals the
    list from the listing;
  - the five PRINT parameter words (bits 1-30, IA, BM) and the null;
  - ←FOR1 +0..5 and ←RPT1 +0..2 fields;
  - the REMND reference word.
- **`tests/genie_runtime_test.py`**
  - `test_stand_ins_are_listed` covers the 7 new numbers and
    `"trampoline"`.
  - New tests:
    - `test_vspace_inside_stex_domain`;
    - `test_vector_operations_run`: DATA, LENGTH, VSPACE, computed
      subscripts, dot product, copy, `3.0 C`, `A * 2.0`, PRINT, and a
      null U* afterwards;
    - `test_matrix_space_elements_and_print`: MSPACE, ROW/COL, two
      subscripts, matrix PRINT;
    - `test_data_of_a_matrix_that_exists`;
    - `test_vector_errors_stop_the_run`.
- **`tests/genie_codegen_test.py`**
  - `test_not_implemented_yet_is_reported` now uses `W = V + V`, since
    PRINT of a vector is implemented.
  - `test_control_program_loop_forms` expects `FAD-> J` (was `ADD-> J`)
    and the condensed test `CLA @d1 / IF(NEG)SKP J / TRA ←RPT1+3`.

## TDD evidence

- **RED:** `uv run pytest tests/genie_programs_test.py
  tests/genie_shape_test.py tests/genie_runtime_test.py -q` gave
  **11 failed, 27 passed**. SUBR and NEWTN failed with "not implemented
  yet: vector and matrix operations", the stand-in list was short, and
  VSPACE did nothing.
- **First GREEN pass:** 37 of 38. The two remaining failures had these
  causes:
  - My matrix test used the refused name `I` (p.7), so I renamed it.
  - `test_newtn_runs` compared POFR tokens exactly. The R1 leaves a
    float zero with an exponent (`+0.000000000000e+00`) where Python's
    is the integer-form zero word (`+0`), so the test now parses the
    numbers and compares them within 1e-9.
- **Then:** 38/38. The full suite then showed the two codegen tests
  above, which the changes in this task made out of date. I updated
  them.

## Contradictions between the 1964 notes and earlier marked choices

I changed the first three, because `test_subr_shape` requires them.

1. **FOR test sequence (p.86-87; SUBR words 141-145).**
   - The notes have `CLA final` (`LT7 final` in the general form),
     `IF(POS)SKP param` (NEG for a negative explicit increment), then
     `TRA ←RPTk+n`.
   - Task 6 had `CLA param`, `SUB final`, `IF(PNZ)TRA`.
   - It is now the p.86 template, with its condensations B and C, and
     the general form `LT7 / Z IF(POS)SKP incr / T7 IF(POS)SKP P,CC+1 /
     T7 IF(NEG)SKP P / TRA`.
2. **REPEAT (p.86; SUBR word 175).** It is `FAD->` for an integer
   parameter too, where Task 6 used `ADD->`. Integer FAD on exponent-0
   words is integer addition in the emulator (`cpu._add`).
3. **Conditional equation (SUBR words 146-173).** The notes load the
   scalars named twice or more in the whole statement first (word 146,
   `CLA .J,U->T6`). Each case leaves its value in U and transfers to one
   shared store. Task 6 coded each case as a full command. It now
   follows the listing; a conditional EXECUTE keeps the old case-by-case
   form.
4. **Relation code: not changed.**
   - The listing compares with `IF(cond)SKP other-side`: words 15, 20,
     64, 105, 122, 153 and 162 (e.g. 153 `IF(NEG)SKP T4` for
     `SCNT_j !< V2_j`, and 162 `|U| IF(NNZ)SKP ←NUMB`).
   - Ours computes L−R and uses `IF(test)TRA CC+1` / `TRA`.
   - The results are the same, but our SUBR is 7 words longer (END at
     217, not 210). This is noted in the codegen docstring and
     `1964-subr.md`.
5. **←INCk/←FINk: not changed.** p.86 keeps a computed increment and
   final value in the code, after a "skip". We keep them after END.
   This is still marked as our choice.
6. **p.14 restrictions.** EXP A<170.0 and TAN |A|<π/2 are listed. The
   Task 7 stand-ins don't check them; EXP fails only on R1 overflow. I
   left them alone.

## Files changed

- Created:
  - `programs/genie/1964-subr-listing.oct`
  - `programs/genie/1964-subr-driver.genie`, `1964-subr.data`,
    `1964-subr-low.data`
  - `programs/genie/1964-newtn-driver.genie`, `1964-newtn.data`
- Modified:
  - `programs/genie/1964-subr.md`, `1964-drivers.md`
  - `src/r1_emulator/genie/codegen64.py`, `runtime64.py`
  - `tests/genie_programs_test.py`, `genie_shape_test.py`,
    `genie_runtime_test.py`, `genie_codegen_test.py`

## Self-review

- **Brief coverage:** every listed stand-in, codegen item and test is
  in, except the NEWTN data (Concern 1).
- `call_stex` keeps its interface. It also saves U, R and T7, so a
  stand-in's inputs survive STEX.
- **Silent stand-ins:** all new routines are in `STAND_INS` with pages,
  and the trampoline is named. No silent stand-in was added.
- **Reserved registers:** subscript code respects `self.reserved`.
  Preloads never go to a fast register, as before. In a conditional
  equation, the target's indices count toward the registers left alone.
- **Rearrangement:** non-scalar strings stay as written
  (`rearrange_in`), and every new expression path uses `rearrange_in`.
- **Line counts:** `codegen64.py` grew to about 1600 lines, still one
  class, per the ruling. `_io_from` was split into `_io_one` to keep
  C901 quiet without a noqa.

## Concerns

1. **NEWTN driver and data differ from the brief, following the ruling.**
   - The brief's driver declares `MATRIX C`, with data `2, 2, -3.0, 2.0,
     -5.0, 6.0` (two polynomials, G ≈ (1, 3)).
   - That only works with the rejected `COEF_(J,M)` reading. With
     `COEF_M`, a matrix's single subscript would go through the row
     codeword with an arbitrary B2.
   - The ledger ruling, and p.71 ("Vector COEF, of length n"), make COEF
     one vector. So the driver declares `VECTORS C,G,POFR`, and the data
     is `2, -3.0, 2.0` (x²−3x+2) then `2, 0.8, 3.3`. The expected G is
     ≈ (1, 2), not (1, 3).
   - The plan's Task 10 by-hand step ("prints G ≈ (1, 3)") needs the
     same update.
2. **DATA of a null matrix.** The parameter word has no room for a shape
   (call 8). So DATA tells a matrix by the `*` bit of the codeword it
   already has, and a null codeword reads as a vector. `DATA M` of a
   never-made MATRIX would misread `m, n, ...`. This is marked as our
   choice in `_data_array`. Codegen could refuse DATA of a matrix not
   yet made, but it can't know that statically.
3. **SL14 monitoring.** p.14 says VSPACE, MSPACE and CONTROL get "SPIREL
   monitoring on the printer" if SL14 is off. Its format isn't in our
   sources, so the stand-ins print nothing; Task 7's CONTROL is the
   same. This is for `docs/genie.md` (Task 10).
4. **Relation code** differs from the listing (Contradiction 4). It is
   a candidate for a follow-up if word-level fidelity matters.
5. **STEX reorganization with matrices** is not exercised. Row blocks'
   back-references point into the `*` block; if STEX moves that block,
   whether the transcribed STEX fixes them is untested. No current
   program reorganizes.
6. Two items for `docs/genie.md` (Task 10): the NEWTN POFR printing a
   float zero (`+0.000000000000e+00`) is R1 behaviour, not a bug; and
   *220 leaving B1 = 240 follows p.55.

## Fix round 1

Commit b34d8a9, "GENIE 1964: DATA of a declared matrix; matrix codewords get the a-bit" (signed).

### Finding 1: DATA of a declared MATRIX not yet made

- `codegen64.io` now splits a DATA list into runs. Each matrix gets a `*212` call of its own with `SB1 @5` ("DATA of matrices"). The other names keep their order and stay on op 1. A parameter word has no room for a shape (planner's call 8), so this is our choice, and the code and docstrings say so (`_DATA_MATRICES` in both modules).
- `runtime64._data_array` takes `matrix=` from the op. It reads m, n and then the rows (p.31-32) whether or not the codeword exists yet. The old `*`-bit guess is gone.
- A scalar under op 5 fails loudly. That can only come from hand-written code.
- I did not need the GENIE: stop fallback.

### Finding 2: re-creating a matrix orphans its rows

The root cause was not a missing free step. It was a missing codeword bit.

- **What the manual says.** The SPIREL manual ("Codewords" p.3, sources/102726215-05-06) gives a standard matrix's primary codeword bits 28-39 = 4402. That is an **a-bit** (bit 28, "a=1 if block contains codewords") as well as the `*` bit.
- **What STEX does.** STEX's MASK1 (0o400000000) tests that a-bit in two places:
  - In GIVE, it uses the bit to free a block level by level.
  - In REORG2/3, it uses the bit to rewrite the back-references of the blocks that a moved block's codewords label.
- **What we had.** `spirel.codeword` had no a-bit. So STEX:
  - freed only the `*` block, which orphaned the rows;
  - on reorganization, moved the row-codeword block without updating the rows' back-references, so the next move stored through a stale address. That was the wild store.
- **Fix.** `spirel.codeword(..., codewords=True)` sets bit 28, and `runtime64._create` sets it on matrix primary codewords. Every re-creation path now frees the rows through the transcribed STEX:
  - MSPACE and DATA (through `_create`);
  - `*220` into an existing matrix, and a null source;
  - the p.83 store template's `Z TSR *135`.
- **Explicit row frees: written, then removed.** I first wrote the explicit per-row `call_stex(row, 0)` the finding suggested. It fixed the freeing but not the reorganization hang, because the stale back-references remained. After the a-bit fix it was redundant, so I removed it, along with a codegen `MSPACE(target,0,0)` before the store template. That leaves no extra steps beyond p.83.

### Covering tests (tests/genie_runtime_test.py)

- `test_data_of_a_declared_matrix_not_yet_made` runs `DATA P,M,Q / PRINT M` with M a MATRIX, the reviewer's probe plus scalars around it.
  - RED: it failed before the fix.
- `test_recreating_a_matrix_frees_its_rows` runs a loop of 400 over `EXECUTE MSPACE(M,10,10)` (the reviewer's probe), and the same loop with the store template `M = 2.0 N`.
  - With the fix, both reorganize six times and end HTR with K = 401.
  - RED: with the a-bit turned off, both hang with "no memory at 77764" after REORGANIZATION.
- `test_data_into_an_existing_matrix_frees_its_rows` does MSPACE(M,2,2) and then DATA M. It expects 9 active words in the STEX domain, the same as after MSPACE alone.
  - RED: 15 without the a-bit.

### Command and output

The first run of `uvx --with nox-uv nox -s lint typing test` reported lint as failed: ruff format rewrote a file. The rerun on the result was clean:

```
nox > * lint: success
nox > * typing: success
nox > * test: success   (1224 passed, 2 xfailed)
```

The focused files (genie_runtime, genie_programs, genie_shape, genie_codegen, library) gave 448 passed.

### Concerns

- `spirel.codeword` is shared beyond GENIE. The new `codewords` keyword defaults to False, so nothing else changes. Any other code that builds matrices by hand, now or later, needs the a-bit for STEX to handle it. I found no other caller that sets `indirect=True`.
- The finding asked for explicit row frees. I fixed the cause instead (see above), because explicit frees alone still hang on reorganization.

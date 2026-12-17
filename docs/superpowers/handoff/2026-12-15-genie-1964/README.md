# Handoff: GENIE milestone 1 (1964 GENIE), paused 2026-12-15, updated 2026-12-17

Work is paused partway through the plan, pending a move to another machine.
This directory holds the execution state, which normally lives in the
git-ignored `.superpowers/sdd/2026-12-15-genie-1964/`. **Delete this
directory before the branch is merged**; it is scaffolding, not
documentation.

## Where things are

- Branch: `tickets/genie` (pushed). Not yet a PR.
- Spec: `docs/superpowers/specs/2026-12-15-genie-design.md` (approved).
- Sources digest: `docs/superpowers/specs/2026-12-15-genie-sources-digest.md`.
- Plan: `docs/superpowers/plans/2026-12-15-genie-1964.md` (10 tasks).
- Execution: subagent-driven (the user's choice). A fresh implementer runs
  each task, then a task review and fix rounds; a whole-branch review comes
  at the end.
- Ledger: `progress.md` here. It lists every ruling, each deferred minor
  finding (for the final review to triage), and each carry-forward to a
  later task.

## Status

| Task | What | State |
|---|---|---|
| 1 | AP2 mode in the assembler | done, reviewed (6d7eff4..74c0358) |
| 2 | `GenieSpirel1964` in spirel.py | done, reviewed (74c0358..454d0be) |
| 3 | Lexer, parser; POLY, SUBR/REMND, NEWTN transcribed | done, reviewed (454d0be..1c59f26) |
| 4 | Analysis (`analyse.py`) | done, reviewed (1c59f26..1fcbbe9) |
| 5 | Code generation I, REMND shape test | done, reviewed (1fcbbe9..fac3dbf) |
| 6 | Code generation II, POLY listing and shape test | done, reviewed (f712704..ab8bf2f) |
| 7 | Scalar runtime stand-ins, scalar I/O, run tape | done, reviewed (3ffeb98..f514985) |
| 8-10 | Non-scalars, demos, CLI and docs | not started |

### Task 5 (finished 2026-12-17)

Resumed from the WIP commit 819b720 and finished in 05290df, 743fda2
(single fast parameter, ruled in) and fac3dbf (review fixes). Reviewed over
1fcbbe9..fac3dbf: one fix round, all findings addressed. Full suite: 1174
passed, 2 xfailed (both pre-existing); lint and typing clean. POLY and SUBR
still stop at `CC=#` jumps and NEWTN at FOR, which are Task 6. Report:
`task-5-report.md`; rulings and deferred minors are in `progress.md`.

### Task 6 (finished 2026-12-17)

ab8bf2f: predicates, Booleans, jumps, FOR/REPEAT, embedded AP2, BCD,
NUMBERS, and POLY's March 1964 listing (SP64 p.99) with a shape test.
Reviewed and approved with no fix round. Full suite: 1190 passed, 2
xfailed. POLY now compiles; SUBR stops at vector and matrix operations
and NEWTN at subscripted variables (Task 8). The FOR test, relation code,
conditional layout and ←INCk/←FINk names are marked choices pending the
1964 notes (CHM 102726212, p.85-87), which are not yet downloaded.

### Task 7 (finished 2026-12-17)

f514985: `genie/runtime64.py` (the named Python stand-ins, with pages),
`genie/run.py` (`run_1964` from the run tape), I/O statements in
codegen64, Flexowriter Table 1 in `devices.py` (checked against BMO
p.48-49), the POLY and REMND drivers and data, and spirel.py using the
shared case-shift constants. One fix round (a DATA value like 1e400 hung
`float_word`). Full suite: 1211 passed, 2 xfailed. Domain-error messages
other than SQR's, *216 with a zero base and some DATA details are marked
choices pending the 1964 notes.

## To resume

1. Restore the workspace:

   ```bash
   mkdir -p .superpowers/sdd/2026-12-15-genie-1964
   cp docs/superpowers/handoff/2026-12-15-genie-1964/*.md .superpowers/sdd/2026-12-15-genie-1964/
   mv .superpowers/sdd/2026-12-15-genie-1964/README.md .superpowers/sdd/2026-12-15-genie-1964/handoff-readme.md
   ```

2. Continue at Task 8: regenerate its brief with the
   subagent-driven-development skill's `scripts/task-brief PLAN 8`, and
   dispatch with the carry-forwards below.
3. Continue with Tasks 9-10, then the final whole-branch review. Hand it the
   ledger's deferred minors, and delete this handoff directory in the
   final cleanup.

### Carry-forwards to watch (details in the ledger)

- **Task 5 and after:** code generation must call
  `rearrange_in(info, expr)`, never bare `rearrange`. Boolean and non-scalar
  strings stay as written.
- **NEWTN:** line 15 reads `COEF_M` (one subscript), not `COEF_(J,M)` as the
  plan's Review Focus 1 says. ROW accepts a vector. The Task 8 NEWTN
  expectations use Horner's rule over one coefficient vector.
- **Tasks 6-9:** a call to a program whose single parameter is a fast
  register is refused ("not implemented yet"); the 1964 caller convention
  is unknown. Rule from the manual if a demo or listing needs it.
- **Task 10:** spirel.py finds STEX through `parents[2]/"programs"`, so an
  installed wheel can't run `r1 genie --run`. Also document the spelling
  traps: `A = B|C|` is refused, and `w2*3` reads as w×2000.0.

## Other open items, outside this plan

- Milestones 2 (1967 GENIE with the 1968 SPIREL) and 3 (complex numbers)
  need their own plans.
- For the user: contact the WRC, and scan the SPIREL book and the OSAGE
  documents. (The letter to Mrs. Cyprus was mailed by 2026-12-17.)

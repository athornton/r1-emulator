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
| 6-10 | Codegen II and POLY, runtime, non-scalars, demos, CLI and docs | not started |

### Task 5 (finished 2026-12-17)

Resumed from the WIP commit 819b720 and finished in 05290df, 743fda2
(single fast parameter, ruled in) and fac3dbf (review fixes). Reviewed over
1fcbbe9..fac3dbf: one fix round, all findings addressed. Full suite: 1174
passed, 2 xfailed (both pre-existing); lint and typing clean. POLY and SUBR
still stop at `CC=#` jumps and NEWTN at FOR, which are Task 6. Report:
`task-5-report.md`; rulings and deferred minors are in `progress.md`.

## To resume

1. Restore the workspace:

   ```bash
   mkdir -p .superpowers/sdd/2026-12-15-genie-1964
   cp docs/superpowers/handoff/2026-12-15-genie-1964/*.md .superpowers/sdd/2026-12-15-genie-1964/
   mv .superpowers/sdd/2026-12-15-genie-1964/README.md .superpowers/sdd/2026-12-15-genie-1964/handoff-readme.md
   ```

2. Continue at Task 6: regenerate its brief with the
   subagent-driven-development skill's `scripts/task-brief PLAN 6`, and
   dispatch with the carry-forwards below.
3. Continue with Tasks 7-10, then the final whole-branch review. Hand it the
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

# SDD ledger — plan: docs/superpowers/plans/2026-12-15-genie-1964.md

Spec: docs/superpowers/specs/2026-12-15-genie-design.md (approved by user 2026-12-15). Digest: docs/superpowers/specs/2026-12-15-genie-sources-digest.md.
Branch: tickets/genie. Plan base: e1c9889. Execution: subagent-driven (user's choice).
Preflight: dispatched, writing preflight.md in this workspace.
Preflight: preflight.md (53 rows, 36 findings F1-F36).
Ruling: adopt every suggested ruling in preflight.md, amended into the plan by its author before Task 1 — the findings are plan defects (cycles, false claims about code, self-contradicting tests); fixing on paper is cheaper than 36 review loops — cost if wrong: one plan revision.
Ruling: F23 — for 1964 GENIE, reference words go after END as the 1964 listings show (the spec's "before word 1" is the 1967 form, SP68); record as a deviation in docs/genie.md and the design's dialect differences — cost if wrong: loader change in milestone 2.
Ruling: F24 — SMBLZ/CNTXT at *172/*174 are installed as named stand-ins that halt "GENIE: not implemented" if called (spec lists them; no example calls them) — cost if wrong: small.
Ruling: F31 — spec's claim about devices.py overstated; plan's Task 7 adds Flexowriter Table 1; fix the asm.py docstring in Task 7 — cost: none.
Plan amended for F1-F36: 6d7eff4. Author deviations accepted — Ruling: F1 vocabulary names (I R S U X Z) refused per 1964 p.7 rather than escaped — manual-backed — cost if wrong: demo renames. F11 five-digit = opcode, fewer = fixed codeword. F13 inline REMND copy in Task 7, real file from Task 8. F24 loader does SXREF (stand-in "loader").
Task 1: dispatched (BASE 6d7eff4, implementer aa964874ec85c72a7, sonnet)
Task 1: DONE 4b35db0; plan reformat committed 3d68a7f (lint hook); review dispatched (sonnet a9f0302318ef124b5)
Task 1: review Needs fixes — Important: LET opcode key spelling (ap2_name vs raw token). Confirmed gap: AUX field untranslated though brief says every other part is translated.
Task 1: minor (deferred): missing tests for _ap2_addr/_ap2_term error paths, malformed LET number, .ap2 auto-select, ORG/END/BCD rejection.
Task 1: minor (deferred): asm.py:106 says AP1 keeps 6 chars, ap2_name cuts to 5 — note for Task 5.
Task 1: minor (deferred): %n%NAME form not parsed; ap2_line docstring omits whitespace normalisation.
Task 1: minor (deferred, Task 3): SETU-form second token not checked as an opcode (planner's call 5 assigns to Task 3).
Task 1: fix round 1/5 (2 addressed, 0 open; commits 4b35db0..74c0358)
Task 1: minor (deferred): AUX decimal rule is by analogy with ADDR (AL p.2 lists forms only); LET opcode with options (Qsr+1) not normalised.
Task 1: complete (commits 6d7eff4..74c0358, review clean)
Task 2: dispatched (BASE 74c0358, implementer ae765983a39c54e5d, sonnet)
Task 2: DONE 454d0be; review dispatched
Task 2: review Approved. ⚠️ SMBLZ/CNTXT: plan puts them in Task 7 (plan L1425, L1546) — not a Task 2 gap.
Task 2: minor (deferred): _FLEX_LOWER/UPPER_CASE private in spirel.py; _next_frame skips 0o74/0o76 while reading name hexads (printer codes ↑ +) — conflates code tables.
Task 2: minor (deferred): load_program takes block before define → leak on ST overflow/reload.
Task 2: minor (deferred): no tests for reader failure paths (bad control word, truncated name, null word, CONTINUE at 20).
Task 2: minor (deferred, CARRY TO TASK 10): spirel _PROGRAMS = parents[2]/"programs" works only from a source checkout; `r1 genie --run` from an installed wheel can't find STEX.
Task 2: minor (deferred): attribute docstring after stand_ins_named; asm _BCD_BLANK not refactored to printer_char.
Task 2: complete (commits 74c0358..454d0be, review clean)
Task 3: dispatched (BASE 454d0be, implementer a42c4310ebe9c843f, opus)
Task 3: DONE_WITH_CONCERNS d63f7af.
Ruling: NEWTN listing line 15 reads COEF_M (one subscript), not COEF_(J,M) — the page image (1964 p.72) shows the same stroke+M ("IM") in the INTEGERS declaration on line 5, where it can only be M, so the stroke is a lister mark, not J; p.71 says COEF is one vector of length n, making the M loop Horner's rule — cost if wrong: the 2-subscript vector case loses its historical test (keep a 1964 demo for p.22 rule 9 instead). CARRY TO TASKS 4 AND 8: Review Focus 1 changes — `test_vector_parameter_with_two_subscripts_is_allowed` uses a demo/inline program, not NEWTN; NEWTN expected values use Horner over one coefficient vector.
Task 3: concern 4 (ROW on a VECTOR in NEWTN) — CARRY TO TASK 4: ROW must accept a vector (length), 1964 p.14 notwithstanding; NEWTN is attested usage.
Task 3: noted: asm.is_setu added (needed by planner's call 5); genie_spirel_test.py reformatted only.
Task 3: NEWTN fix 34fa941; review dispatched over 454d0be..34fa941
Task 3: review Needs fixes — Important: EOV/NEO accepted as operands outside predicates (should refuse, p.26).
Task 3: minor (deferred, CARRY TO TASK 10 docs): `A = B|C|` refused (| after operand always closes); `w2*3` reads as w×2000.0 — spelling traps for docs/genie.md.
Task 3: minor (in fix round): `not (B<C)` refused — check p.25-26; test_ap2_lines_are_recognised raises without match.
Task 3: minor (deferred): declare() re-splits first word; TDD RED shown after the fact.
Task 3: fix round 1/5 (3 addressed, 0 open; commits 34fa941..1c59f26)
Ruling: `not` applies only to Boolean operands, not relations/compound predicates (1964 p.23 rule 12, p.25) — reviewed against the text — cost if wrong: relax one check.
Task 3: minor (deferred): `not` on a Boolean variable/function only tested via SL^2.
Task 3: complete (commits 454d0be..1c59f26, review clean)
Task 4: dispatched (BASE 1c59f26, implementer aad5cbae3a60b25fc, opus) with NEWTN/ROW carry-forwards
Task 4: DONE_WITH_CONCERNS 18634e9 (analyse.py ~1230 lines; LetItem.opcode added; strict page-cited checks); review dispatched
Task 4: review Needs fixes — Important: (1) library arg shapes relaxed for all routines, beyond ruling (b); (2) reorder ignores LET aliases → miscompile; (3) rearrange has no type/shape guard (Neg on Boolean; matrix products commuted).
Task 4: minor (deferred): unrecorded/mis-cited choices (LET name→name p.16, shape mismatch hard error, DATA into LET const, #END cite p.27) — folded into fix round; store path doesn't check label target; Boolean FOR elements, T7 use, jumps into loops unchecked (p.28/p.34); reorder ignores left-side subscripts; test_name_retention weak; small duplications (TRUE/FALSE symbol, own-name function, register typing); io() tuple; error() wrapper.
Ruling: Task 4 finding 3 (partly plan-mandated rearrange(expr) signature) — keep the plan signature; rearrangement applies only to numeric scalar strings (p.88-89 describes arithmetic strings); state the precondition in the docstring and have the analyser decide which strings may be rearranged (Boolean and non-scalar strings are left in given order) — cost if wrong: a missed optimisation in non-numeric strings, never wrong code.
Task 4: fix round 1 dispatched (resume aad5cbae3a60b25fc)
Task 4: CARRY TO TASK 5: codegen must call rearrange_in(info, expr), not rearrange (ProgramInfo.as_written).
Task 4: fix round 1/5 (4 addressed, 0 open; commits 18634e9..1fcbbe9)
Task 4: minor (deferred): rearrange still exported and unsafe on Boolean/non-scalar strings — Task 5 must use rearrange_in; analyse.py 1323 lines (optional split of pure expr functions); statement() builds handler dict per call.
Task 4: complete (commits 1c59f26..1fcbbe9, review clean)
Task 5: dispatched (BASE 1fcbbe9, implementer a53ca37e79b302452, opus) with rearrange_in carry-forward
Task 5: INTERRUPTED 2026-12-15 (user leaving; machine change). Implementer stopped mid-task. Its uncommitted work committed as WIP (see next line) — UNREVIEWED. Last implementer note: REMND shape test matches; it was fixing a test that used the refused name X. Full suite at WIP: 1162 passed, 2 xfailed; genie_codegen_test + genie_shape_test 12 passed. No task-5-report.md was written.
Task 5: WIP commit 819b720 (unreviewed). Handoff in docs/superpowers/handoff/2026-12-15-genie-1964 (pushed). Resume per its README; review Task 5 with BASE 1fcbbe9.
Resumed 2026-12-17 on the main checkout (user's machine), branch tickets/genie at 095e135; workspace restored from the handoff. User has mailed the letter to Mrs. Cyprus; WRC contact and scanning still open.
Task 5: re-dispatched (finish WIP 819b720; review BASE 1fcbbe9; pre-dispatch HEAD 095e135; implementer opus)
Task 5: implementer dispatched 2026-12-17 (id ab1f5865757697cff, opus); report → task-5-report.md
Task 5: DONE_WITH_CONCERNS 05290df (on top of WIP 819b720). lint/typing/test clean: 1165 passed, 2 xfailed (pre-existing).
Ruling: Task 5 concern 1 — a single fast parameter (1964 p.77; digest "a single fast parameter (a register name) saves only PF"; spec lists fast-register names in scope) is a register used as itself, not a private name, so call 15's p.7 refusal does not apply to it. The parser/analyser accept exactly one parameter that is a usable fast register (T4-T6 as float scalar, B3-B5 as integer; T7 never, per p.47/p.102); a register among several parameters stays refused. Generate and test the p.77 template — cost if wrong: one relaxed check and one template to remove.
Ruling: Task 5 concern 3 — keep the brief's test names with per-line noqa: N802 (brief values verbatim) — cost: none.
Task 5: minor (deferred): codegen64.py ~850 lines, not split (with analyse.py 1323 lines; final review to triage).
Task 5: minor (deferred): sources/102726212.pdf absent on this machine (not in fetch_sources.sh); p.62/p.77 not re-rendered by the implementer.
Task 5: concern-1 fix dispatched (resume ab1f5865757697cff)
Task 5: concern-1 fix 743fda2 (fast single parameter T4-T6/B3-B5 accepted; p.77 template tested; fast-register set narrowed to the same six). lint/typing/test clean: 1170 passed, 2 xfailed.
Ruling: callers still pass a single argument in T7, so a call to a program whose single parameter is a fast register would not load that register. Nothing in milestone 1 calls one, and the digest is silent on how a caller loads it — defer; CARRY TO TASKS 6-9: if any demo or listing calls a fast-parameter program, rule then (from the manual) — cost if wrong: a later caller fix.
Task 5: review dispatched over 1fcbbe9..743fda2 (opus, id ad33ba4035e76a7af)
Task 5: review Needs fixes — Important: (1) fast parameter's register taken as a temporary (silent miscompile); (2) reference block found by address/BCD guessing, misses a ref word at end+1 in fast programs. ⚠️ confirmed real: calls to a fast-parameter callee pass in T7 silently — Ruling: refuse with "not implemented yet" when the callee is known fast; the manual-backed caller convention is unknown — cost if wrong: one later feature. ⚠️ p.62/p.77 not re-rendered (PDF not on this machine; downloading 102726212 needs the user's OK) — deferred to the user.
Task 5: minor (deferred): .oct header comment `PF RWT L14` vs brief `RPA,WTG` — one spelling.
Task 5: minor (deferred): gen() calls type_of twice; quadratic on nested expressions.
Task 5: minor (deferred): unlisted statement types reported as "embedded AP2" (_NOT_YET.get default).
Task 5: minor (deferred): redundant STO T7 after a call whose result is already in T7.
Task 5: minor (deferred): objfile _listing re-assembles ap1 instead of writing words (can drift); loads fills missing word numbers with 0 instead of ValueError.
Task 5: minor (deferred): value() ignores `fixed` for EXTERNAL scalars (guard).
Task 5: minor (deferred): codegen64.py 838 lines as one class; consider splitting before Task 6.
Task 5: fix round 1 dispatched (resume ab1f5865757697cff; findings task-5-findings-round-1.md; FIX_BASE 743fda2)
Task 5: fix fac3dbf (all 3 claimed; 1174 passed, 2 xfailed); scoped re-review dispatched over 743fda2..fac3dbf (sonnet, id ac2369902506ed23d)
Task 5: fix round 1/5 (3 addressed, 0 open; commits 743fda2..fac3dbf)
Task 5: minor (deferred): fast-callee detection covers only programs in the same compile; a call to a fast-parameter program compiled elsewhere is not detected (within the ruling; revisit with milestone 2 or if a demo needs it).
Task 5: complete (commits 1fcbbe9..fac3dbf, review clean)

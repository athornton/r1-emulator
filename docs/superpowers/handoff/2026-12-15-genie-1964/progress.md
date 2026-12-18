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
Task 6: dispatched (BASE f712704, implementer opus)
Task 6: implementer id a99ddb47a4c1cf9b4; carried: rearrange_in, self.reserved fast register, Generated/refs, fast_callees not_yet, fix _NOT_YET default label
Task 6: DONE_WITH_CONCERNS ab8bf2f. lint/typing/test clean: 1190 passed, 2 xfailed. POLY shape test matches SP64 p.99 field for field (word 2 M 77763 vs listing 77764, asserted).
Ruling: Task 6 concern 2 — `SL^k` shift follows POLY's listing (45015 LRS), not the brief's LUR 45010: the transcribed 1964 listing is the primary source; the brief's code is the planner's reading — cost if wrong: one opcode.
Ruling: Task 6 concern 1 — FOR test sequence, relation code, conditional-command layout and ←INCk/←FINk names are implementer choices (marked in code; tests check behaviour) because 102726212 (1964 notes, p.85-87; SUBR words 141-146, 174-176) is not on this machine; downloading needs the user's OK — asked the user; verify against those pages when available — cost if wrong: word-level differences from the 1964 compiler, not wrong results.
Task 6: minor (deferred): LET opcode in an AP2 line gets no implicit @ (IM=0), as asm.py does; pinned by a test.
Task 6: minor (deferred): codegen64.py now 1328 lines in one class; plan a split before Task 7/8 non-scalars (final review to triage; with Task 5's note).
Task 6: minor (deferred): POLY word 35 one uncertain digit, read 20001 (STO) like words 44 and 55; marked `?`.
Task 6: review dispatched over f712704..ab8bf2f (opus)
Task 6: review Approved (spec ✅; POLY p.99 transcription spot-checked against the page image, word 35 confirmed 20001; probes of loops, predicates, jumps, Booleans all correct).
Task 6: minor (deferred): constant SL^k/IL^k with k outside 1..15 escapes as a raw AssemblyError (light(), @d{15-k}); check at generation and raise GenieError.
Task 6: minor (deferred): integer relations decided by SUB of L-R can overflow for large opposite magnitudes; note or pin the range.
Task 6: minor (deferred): constant zero FOR increment loops forever (PNZ test); record or test.
Task 6: minor (deferred): REPEAT offsets count orders while resolve() counts words (_Order.size); safe today, unify or comment.
Task 6: minor (deferred): ap2() decides internal storage by regex token scan; no test of an AP2 line referencing an internal scalar.
Task 6: ⚠️ 1964 p.85-87 condensed-form derivation (brief Step 4) unverifiable without 102726212; docs/genie.md entries for the marked choices are Task 10.
Task 6: complete (commits f712704..ab8bf2f, review clean)
Ruling: keep codegen64.py as one module through Tasks 7-9 (the plan's file structure); the split both reviewers suggest goes to the final review with the size minors — cost if wrong: a larger final-review refactor.
Task 7: dispatched (BASE 3ffeb98, implementer opus); carried: Task 2 minor (spirel.py private _FLEX_LOWER/UPPER_CASE and _next_frame conflating code tables) since Task 7 adds devices.FLEX_LOWER/UPPER; SMBLZ/CNTXT stand-ins (F24); inline REMND copy (F13); asm.py docstring (F31); Task 5/6 interfaces.
Task 7: implementer id ab890687ff6f1a882
Task 7: DONE_WITH_CONCERNS, staged but uncommitted — git commit fails "1Password: failed to fill whole buffer" (signing); controller retried once, same error; signing not disabled; waiting on the user to unlock 1Password. lint/typing/test clean on the staged tree: 1211 passed, 2 xfailed. Flexowriter Table 1 checked against BMO p.48-49 images. spirel.py now uses devices case-shift constants (Task 2 minor addressed).
Ruling: Task 7 concern 2 — analyse.py change (CONTROL's 4th argument accepts a label) is needed for the brief's own p.36 example CONTROL(2,+4010,0,MESS1); accept outside the brief's file list — cost if wrong: one relaxed check.
Ruling: Task 7 concern 4 — test tolerance 1e-11 for √2 via *216 accepted provisionally (R1 base-256 mantissa precision near 1.4); reviewer to judge — cost if wrong: a looser test.
Task 7: minor (deferred): domain-error messages other than SQR's, *216 with zero base, DATA details (lower case start; e or * exponent, SP64 p.32) are marked choices pending the 1964 notes; record in docs/genie.md (Task 10).
Task 7: review dispatched over 3ffeb98..staged (diff file review-3ffeb98..staged-task7.diff; opus)
Task 7: review Needs fixes — Important: DATA number overflowing a Python float (1e400 → inf) hangs float_word for ever; Review Focus 4.
Task 7: minor (deferred): case-shift state resets to lower case per DATA item (stream state); malformed `1,(` reads ( as 0 silently; docstring overstates SP64 p.32 — mark as our choice.
Task 7: minor (deferred): delete (177) / stop (127) frames masked & 0o77 on a data tape; a rubout should probably be ignored.
Task 7: minor (deferred): CONTROL masks its form (`+14010` passes as 4010) and coerces non-integer n via mant_to_int; should fail.
Task 7: minor (deferred): test_library_functions rel_tol=1e-12 below the ~1.8e-12 truncation bound; passes by input choice; use one mantissa-derived tolerance as test_powers does.
Task 7: minor (deferred): EVEN failing on a non-integer word cites only p.14; mark as our choice.
Task 7: minor (deferred): DATA K with -0 stores +0; unrecorded.
Task 7: minor (deferred): PRINT of a label says "not implemented yet" when it is a program error.
Task 7: minor (deferred): _Tape.frame duplicates GenieSpirel1964._next_frame feed/case skipping.
Task 7: ⚠️ m.special[4] as P2 and _control's B6 offsets — compiled-code tests pass; Flexowriter codes not re-rendered by the reviewer (implementer did).
Task 7: fix round 1 dispatched (resume ab890687ff6f1a882; findings task-7-findings-round-1.md; FIX_BASE = staged tree at review)
Task 7: fix round 1 staged (tree 6fbaf83a0b96643c4c16307ec0b1e68f8a124403); scoped re-review dispatched over review-task7-fix-round-1.diff (sonnet)
Task 7: fix round 1/5 (1 addressed, 0 open — DATA inf hang; staged, uncommitted)
Task 7: minor (deferred): word.float_word still loops for ever on inf; both callers guard it now; a guard inside float_word would protect future callers.
Task 7: minor (deferred): the new test covers only 1e400; -1e400 and 1e309 confirmed by direct check only.
Task 7: complete (3ffeb98..staged, review clean) — commit pending on signing
Task 7: committed f514985 (3ffeb98..f514985, review clean)
Task 8: BLOCKED before dispatch — the brief transcribes SUBR from 1964 p.63-65 and checks p.68-70; sources/102726212.pdf (and its OCR .txt) is not on this machine (also missing: 102726215-05-08, 102726236). Asked the user to OK downloading 102726212-05-01-acc.pdf (4.6 MB) from the CHM archive and adding it to fetch_sources.sh.
Task 8: unblocked — user OK'd the downloads; sources/102726212.pdf (+ .txt), 102726215-05-08.pdf, 102726236.pdf fetched; fetch_sources.sh gains 102726212 (commit 7fb1415).
Task 8: dispatched (BASE 7fb1415, implementer opus, id a2c7b1eb08cc6d16d)
Task 8: DONE_WITH_CONCERNS dda8bd8 (signed). lint/typing/test clean: 1221 passed, 2 xfailed; library_test unedited. SUBR words 1-212 transcribed from PDF p.63-65, all 138 words agree with the p.68-70 back-translation under r1 disasm; no uncertain digits.
Ruling: Task 8 concern 1 — NEWTN driver follows the COEF_M ruling and p.71 (VECTORS C,G,POFR; data 2,-3.0,2.0 / 2,0.8,3.3; G ≈ (1,2)), not the brief's driver — consistent with the Task 3 ruling — CARRY TO TASK 10: the by-hand step needs the same change — cost if wrong: driver rewrite.
Ruling: Task 8 concern 2 — Task 6's marked choices replaced where the 1964 notes now show them (FOR test per p.86-87; REPEAT FAD→ for integer loop variables; conditional equation loads repeated names first and stores once, per SUBR words 146-173): the primary source beats our earlier choice — cost if wrong: none expected; reviewer to check.
Task 8: concern 3 — relation code still ours (listing uses IF(...)SKP against the other side; our SUBR is 7 words longer, END 217 vs 210); inline ←INC/←FIN storage (p.86) not done. Reviewer to judge whether the shape test's tolerance of this is acceptable; candidate for Task 9/final review.
Task 8: minor (deferred): DATA of a never-made matrix reads it as a vector (parameter word has no room for the shape; planner's call 8), marked as our choice.
Task 8: minor (deferred): no SL14 printer monitoring for VSPACE/MSPACE (p.14; format not in sources).
Task 8: minor (deferred): STEX reorganization while matrices exist is untested.
Task 8: review dispatched over 7fb1415..dda8bd8 (opus)
Task 8: review Needs fixes — Important: (1) DATA of an unmade MATRIX silently reads it as a vector (contradicts p.31-32; global constraint on stand-ins); (2) re-creating a matrix orphans its row blocks; next STEX reorganization makes a wild store (HANG at 77764).
Ruling: finding 1 vs planner's call 8 — codegen knows the declared kind; pass it to the DATA stand-in by a recorded mechanism and read m, n and rows per p.31-32; fallback only if not clean: stop with a GENIE: message — spec's "no stand-in the manuals contradict" binds over call 8 — cost if wrong: one extra calling convention.
Task 8: minor (deferred): shape test doesn't pin the known 7-word difference (assert end == 0o217 with a comment).
Task 8: minor (deferred): *223 returns an integer result when every element is an integer word — unrecorded choice.
Task 8: minor (deferred): subscripts not range-checked (A_5 after VSPACE(A,2) writes past the block); probably faithful; note in docs/genie.md.
Task 8: minor (deferred): codegen64.py ~1600 lines, runtime64.py +480; non-scalar section extracts cleanly.
Task 8: minor (deferred): trampoline state in a module-level WeakKeyDictionary; KeyError if install() not called — make call_stex fail with a GENIE: message.
Task 8: ⚠️ p.66 placement of REMND's reference word at 221 not rendered by the reviewer.
Task 8: fix round 1 dispatched (resume a2c7b1eb08cc6d16d; findings task-8-findings-round-1.md; FIX_BASE dda8bd8)
Task 8: fix b34d8a9 (signed). DATA of a declared matrix: own *212 call with (B1)=5 (our choice, recorded), reads m, n, rows per p.31-32. Orphaned rows: root cause a missing a-bit (bit 28) on matrix primary codewords (SPIREL "Codewords" p.3, 4402 form); STEX's MASK1 test frees rows and fixes back-references; spirel.codeword gains codewords=True (default off); explicit row frees removed as redundant. 1224 passed, 2 xfailed.
Ruling: accept the a-bit fix over the ruled explicit row frees — it is the manual's mechanism, the explicit frees alone did not stop the hang, and it keeps the p.83 store template as printed — cost if wrong: revert to explicit frees.
Task 8: scoped re-review dispatched over dda8bd8..b34d8a9 (sonnet)
Task 8: fix round 1/5 (2 addressed, 0 open; commits dda8bd8..b34d8a9). Re-review probes: 400× MSPACE, 300× DATA into existing matrix, 300× store template with matrix target, free-and-resize — all HTR. a-bit citation confirmed (SP68 "Codewords" p.3 `4402`; SP64 same).
Task 8: minor (deferred): _copy into an existing matrix is covered only by the reviewer's probe, not a test.
Task 8: complete (commits 7fb1415..b34d8a9, review clean)
Session handoff 2026-12-17: user asked for a fresh session after Task 8; Tasks 9-10 and the final review continue there from this ledger and the handoff README.
Resumed 2026-12-17 in a fresh session (after the Task 8 handoff); workspace restored, HEAD af0f8bc.
Task 9: dispatched (BASE af0f8bc, implementer opus, id a5a185f7a310e58aa); report → task-9-report.md
Task 9: DONE_WITH_CONCERNS e3913a8 (no compiler faults exposed; G=2^3.0 prints 7.999999999998 via *216, W 3.141589999999 — within tolerance; tests/genie_codegen_test.py control test now installs runtime64). 1230 passed, 2 xfailed.
Task 9: review dispatched over af0f8bc..e3913a8 (sonnet, id a40f5ef94fbd4e823)
Task 9: review Approved (spec ✅, no Critical/Important).
Task 9: minor (deferred): .expected.txt mixes ideal values (G +8.0) with machine digits (W +3.141589999999, XC -2.799999999999); passes only by tolerance — make uniform.
Task 9: minor (deferred): *216 with integer base and integral float exponent (2^3.0) gives 7.999999999998; check SP64 promises no exact result; note in docs/genie.md.
Task 9: minor (deferred): test_demo_io_read checks only that punched frames are non-empty (covered by io-read's output).
Task 9: ⚠️ demos-1964.md page citations and assert_printout tolerance not checked by the reviewer (tolerance set in Task 7, reviewed then).
Task 9: complete (commits af0f8bc..e3913a8, review clean)
Ruling: Task 10 by-hand NEWTN expects G ≈ (1, 2) with the Task 8 driver, not the brief's (1, 3) — follows the COEF_M ruling — cost if wrong: one doc line.
Ruling: Task 10 Step 5 — 102726212 already in fetch_sources.sh (Task 8); add only 102726215-05-05 and 102726217 lines after curl -sfI; no downloads — cost: none.
Ruling: Task 10 — installed-wheel STEX path (spirel parents[2]/"programs") documented as a known limitation in docs/genie.md, packaging unchanged; final review may revisit — cost if wrong: `r1 genie --run` fails from a wheel until fixed.
Ruling: Task 10 — docs/genie.md §6 records every "our choice" marked in the genie modules plus the deferred-minor choices (list in the dispatch) — cost: none.
Task 10: dispatched (BASE fed7524, implementer opus, id af0b9878df32a19f0); report → task-10-report.md
Task 10: DONE b3d3d0c (full nox green incl. docs/linkcheck: 1237 passed, 2 xfailed; NEWTN by hand G≈(1,2); both URLs 200; extra: CLI catches OSError as path: error).
Task 10: review dispatched over fed7524..b3d3d0c (opus, id a70e01a942090aa9a)
Task 10: review Needs fixes — Important: docs/genie.md §6 omits two no-default "our choice" items (codegen64.py:1228, :1262). ⚠️ confirmed for checking: §7 SUBR symbol-table addresses (p.65-66) — sent to the fix round.
Task 10: minor (deferred): cli.py:612-616 labels every ValueError/OSError from the run with f"{data}:" — a bad --entry name with no --data prints "None: no code for ;".
Task 10: minor (deferred): cli writes each file's .ap1/.oct before the next file compiles; a later failure leaves earlier outputs (undocumented).
Task 10: minor (deferred): tests/genie_cli_test.py:778-779 redundant second assertion.
Task 10: fix round 1 dispatched (resume af0b9878df32a19f0; FIX_BASE b3d3d0c)
Task 10: fix c980832 (§6 no-default choice added; §7 SUBR addresses corrected from p.65-66: HALFP 220 is a constant; ←ONEF 223 from p.68-70); scoped re-review dispatched over b3d3d0c..c980832 (sonnet, id a179c495783831f88)
Task 10: fix round 1/5 (2 addressed, 0 open — §6 no-default choice; §7 SUBR addresses; commits b3d3d0c..c980832)
Task 10: minor (deferred): §6 cites "SP64 p.99 words 4-32" for POLY's always-present default — unchecked by the re-reviewer.
Task 10: complete (commits fed7524..c980832, review clean)

# Task 10 report: `r1 genie`, documentation and sources

Commit: b3d3d0c "Add r1 genie, with documentation of 1964 GENIE" (tickets/genie, SSH-signed, not pushed).

## Implemented

- `src/r1_emulator/cli.py`: `genie(paths, *, era, run, entry, data, steps) -> int` and the `r1 genie FILE [FILE ...] [--era YEAR] [--run] [--entry NAME] [--data PATH] [--steps N]` subparser (`--era` choices as `r1 run`; steps default 5,000,000 as `run_1964`). Module docstring lists `r1 genie`.
  - Each FILE compiled on its own; writes `FILE.ap1` / `FILE.oct` (`Path.with_suffix`, `objfile.dumps`). Comments to stderr as `FILE: comment`.
  - Era refusal and NOT_YET_1967 (GenieError line 0) print the bare message to stderr, return 1. Other errors: `f"{path}: {exc}"` (GenieError or OSError), return 1.
  - `--run`: runs all programs; a data error (ValueError/OSError, e.g. no Flexowriter code) prints `f"{data}: {exc}"`, return 1. Prints printer lines to stdout; abnormal halt prints `halted: {halt.value} {detail}` to stderr, return 1.
- `docs/genie.md`: sections 1-8 in order (what it is; dialects/eras; source spelling incl. `*` rule, the `w2*3` and `A = B|C|` traps, AP2 lines, several sets per file; compiling and running incl. `.ap1`/`.oct`/header format, `r1 asm --ap2`, run tape and DATA, SL14, installed-wheel limitation; stand-in table of all 29 `stand_in_names()` entries with number/name/page/registers, SMBLZ/CNTXT halting as deviation, SXREF by loader, what is absent; choices: planner's calls 1-18 plus every "our choice"/"manual is silent" item from parser, analyse, codegen64, runtime64 and every controller carry-forward; numeric behaviour incl. 2^3.0 = 7.999999999998; differences from listings/spec incl. POLY 77764, SUBR 7 words longer (END 217 vs 210), ←INC/←FIN not inline, storage order (SUBR symbol table 213-224), ref words after END vs spec's before word 1, SMBLZ/CNTXT; differences from 1967 from digest §5).
- `docs/index.rst`: toctree `GENIE <genie>` after the user guide. `docs/user-guide/index.rst`: "Compiling GENIE" section linking `/genie`.
- `scripts/fetch_sources.sh`: added 102726215-05-05 and 102726217 lines after 102726212 (212 already present). Not downloaded.
- `changelog.d/20261215_180000_genie_1964.md`: verbatim from brief.
- `tests/genie_cli_test.py`: the six brief tests plus `test_genie_abnormal_halt` (short data tape -> `halted:` on stderr, exit 1).

## TDD evidence

RED: `uv run pytest tests/genie_cli_test.py -q` -> 7 failed, all `SystemExit: 2` ("invalid choice: 'genie'").
GREEN: `uv run pytest tests/genie_cli_test.py tests/cli_test.py -q` -> 44 passed. (One test fixture initially used parameter `X`, which is refused as vocabulary (p.7); changed to `DUMMY`.)

## Full run

`uvx --with nox-uv nox`: lint, typing, test (1237 passed, 2 xfailed), coverage-report, docs, docs-linkcheck all success. (A first run had ruff auto-fix one formatting issue in cli.py; the second full run is clean.)

## By-hand NEWTN (from a scratch copy)

```
$ r1 genie $D/1964-newtn.genie $D/1964-newtn-driver.genie --era 1963 --run --data $D/1964-newtn.data
DATA C
DATA G
G
    1 +9.999999999994e-01 +2.000000000000e+00
POFR
    1 +0.000000000000e+00 +0.000000000000e+00
exit 0
```
G ≈ (1, 2) as ruled. No files written in the repo.

## curl

```
curl -sfI .../102726215-05-05-acc.pdf -> 200
curl -sfI .../102726217-05-01-acc.pdf -> 200
```

## Self-review

- All brief Step 1 tests present; outputs land in tmp_path.
- Docs: every section in order, every stand-in listed, choices cross-checked against module "Choices where the manual is silent" lists and the controller list. Anchors and `{doc}` refs build under `-W -n`.
- Minor: CLI also catches OSError for a missing source/data file (reported as `path: error`), beyond the brief's wording; harmless.

## Concerns

None blocking. The section-7 "storage order" difference is described from SUBR's symbol table (refs at 221 among constants vs ours in one block at the end); worth a glance by the reviewer.

## Fix round 1

Changes (docs/genie.md only):
- §6 "Code generation": added the no-default ruling (codegen64.py:1228-1229 and :1262-1263): "A conditional equation or a jump (`CC = ...`) with no default case skips the store when its last case fails; the SUBR and POLY listings always have a default (SUBR words 146-173, 1964 p.64-65; SP64 p.99 words 4-32)."
- Re-grepped `our choice|marked choice|our own|is ours` across genie/*.py and spirel.py: the 16 hits are now all covered (conditional EXECUTE, relations, DATA of matrices (B1)=5, no-default x2, ←INC/←FIN, *216 zero base, FIX rounding, DATA ends skipped / e or *).
- §7 storage order: rendered 1964 p.65-66. Page 65's SUBR symbol table shows LNG1 213, LNG2 214, DPROD 215, .J 216, ←P1 217, HALFP 220 (with a constant value word, so a constant, not an internal), ←NUMB 222 and ←NUMB 224. Page 66's external symbols show REMND at 221 (and INT 16). ←ONEF at 223 is not on these pages; it comes from the back-translation (p.68-70, per 1964-subr.md). The earlier text called HALFP an internal and put ←ONEF on the symbol table, so it is corrected to: "SUBR's symbol tables (1964 p.65-66) put LNG1, LNG2, DPROD, `.J` and ←P1 at 213-217 and the constant HALFP at 220, then REMND's reference word at 221 (p.66), among the constants: ←NUMB at 222 and 224, and ←ONEF at 223 (from the back-translation, p.68-70)."

Checks: `uvx --with nox-uv nox -s docs lint` -> `docs: success`, `lint: success` (build with -W -n, no warnings).

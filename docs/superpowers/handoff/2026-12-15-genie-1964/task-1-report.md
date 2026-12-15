# Task 1 report: AP2 mode in the assembler

Implemented in `src/r1_emulator/asm.py`: `ap2_name`, `ap2_line`, `is_operation`,
`name_word` (REF refactored onto it), `assemble(source, *, ap2=False)`,
`assemble_file(path, *, ap2=None)` (None selects AP2 by `.ap2` suffix), `_NAME`
widened to allow leading `.`/`←` and inner `.`. Module docstring gains an AP2
paragraph (AL p.5-9, SP64 p.65-70). `cli.py`: `r1 asm --ap2`.
Tests: `tests/asm_ap2_test.py` (12 equivalence cases, names, SLN word, LET opcode,
pseudo-order rejection, dot/arrow names, CLI).

TDD: RED `uv run pytest tests/asm_ap2_test.py -q` -> ImportError: cannot import
name 'ap2_line'. GREEN: `uv run pytest tests/asm_ap2_test.py tests/asm_test.py -q`
-> 179 passed. Full `uvx --with nox-uv nox -s lint typing test`: all success,
1055 passed, 2 xfailed.

Design notes / choices:
- AP2 mode needs no ORG line: `org_seen = True` on the assembler, so error line
  numbers match the source.
- `LET NAME=+nnnnn` is translated to `NAME EQU nnnnn`; LET with other than 5
  octal digits is an AssemblyError here (call 16's short form is Task 3's).
- Parenthesised text in ADDR is dropped (AP1 ignores it).
- `ap2_line` leaves registers (Z U R S X I, T4-T7, B1-B6, PF, CC, SL IL ML TL P2
  TT FT) as is; `ap2_name("ML")` gives `ML.` as specified.
- AUX field is passed through unchanged (numbers there are not translated).
- `name_word` does not upper-case; REF upper-cases before calling.
- ap2_line is one-pass; lines with `;` comments keep them.

Concerns: the working tree has an unrelated modification to
docs/superpowers/plans/2026-12-15-genie-1964.md (not mine, not committed).

## Fix report (review round 1)

1. `opcodes` keys are now the source spelling (as LET wrote them, e.g. `Qsr`).
   `_ap2_source` stores the raw name and emits `Q.SR EQU 45061`; the OPN of a
   line is run through `ap2_name` when it is in `opcodes`. Documented in the
   `ap2_line` and `is_operation` docstrings. The AP1 mnemonic regex now accepts
   `.`/`←` so `Q.SR` is readable as an OPN. Test:
   `test_ap2_let_name_with_lower_case_is_an_opcode`.
2. AUX: AL p.2 allows blank, absolute, or register forms. Bare digits are now
   decimal (converted to AP1 octal), `+n` is octal, register forms unchanged.
   Test: `test_ap2_aux_numbers_are_decimal_unless_plus`.
3. `ap2_line` docstring notes whitespace normalisation.

Run: `uv run pytest tests/asm_ap2_test.py tests/asm_test.py tests/cli_test.py -q`
-> pass; `uvx --with nox-uv nox -s lint typing test` -> lint, typing, test
success (1057 passed, 2 xfailed).

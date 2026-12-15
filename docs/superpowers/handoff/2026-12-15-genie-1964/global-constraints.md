## Global Constraints

- **No extensions to the language.** If a demo needs something the
  manual doesn't have, the program changes, not the language.
- **No blending of dialects.** A 1964 program never quietly gets 1967
  meanings. A construct from the other dialect is an error that names the
  dialect it belongs to.
- **No silent stand-ins,** and no stand-in that behaves in a way the
  manuals contradict. Every routine run as Python is named in one place
  and reported by tests.
- **No Python support code** beyond stand-ins for runtime routines that
  existed and whose code is lost.
- **Don't break the existing library tests.** `tests/library_test.py` is
  not edited and passes. `Spirel()`'s layout and behaviour are unchanged,
  except that *126 gains print forms.
- **Era mapping.** `--era 1963` selects 1964 GENIE, with the 8K
  machine. `--era 1966`, `--era 1968` and the default superset select
  1967 GENIE, with 24K. Earlier eras refuse. In this milestone 1967
  GENIE reports "not implemented yet" cleanly.
- **Source spelling.** The spec's table, minus its `+/` row (1967 GENIE
  only):

  | Flexowriter | ASCII |
  |---|---|
  | superscript (power) A<sup>B</sup> | `A^B`, or `A^(expr)` for more than one token |
  | subscripts A<sub>I,J</sub> | `A_(I,J)`; `A_I` for a single name or number |
  | ≠ ≮ ≤ ≰ | `/=` `!<` `<=` `!<=` |
  | lower-case letters and the `and if or not` operators | lower case, as typed |
  | `#` (address, shown `←` in listings) | `#` |
  | `|x|` | `|x|` |
  | tab at line start | a tab or 4+ spaces; continuation is a line starting with 3 tabs or 12+ spaces |
  | carriage return | newline |

  "Lower case stays significant: `ab` is a×b, while `AB` is one name."
  Every other character is as in the manual. For ×, see the planner's
  calls.
- **Output.** "It writes `FILE.ap1` (the generated assembly) and
  `FILE.oct` (the assembled programs)."
- **Data and output use the emulated devices.** DATA reads Flexowriter
  frames from the emulated paper tape reader. `--data` text is converted
  to frames, and the stand-in never reads the text file. PRINT output
  goes to `Printer.lines`.
- **Results match within a tolerance** suited to the R1's mantissa.
  Integers, Booleans and printed text match exactly.
- **Records.** Every choice made where the manuals are silent is
  recorded in the code (a comment or docstring citing the page) and in
  `docs/genie.md`.
- **Program files.** Each program in `programs/genie/` has a `.md` that
  gives its source pages, as `docs/transcribing.md` prescribes for
  `programs/`.
- **Per task.** Every task ends with `uvx --with nox-uv nox -s lint
  typing test` passing. The last task runs the full `uvx --with nox-uv
  nox`.
- **Commits.** Commit on `tickets/genie` only. Never push or open a PR;
  the user does that. Every commit message ends with a blank line, then
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.


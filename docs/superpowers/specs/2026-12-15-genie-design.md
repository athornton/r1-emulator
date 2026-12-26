# GENIE compiler stand-in: design

Status: draft for review. Companion: `2026-12-15-genie-sources-digest.md`
(a page-referenced digest of the GENIE manuals, with the runtime model and
coding examples; read it before planning).

## Intent

The goal is to write new software for the R1 in a high-level
language, and GENIE was the R1's high-level language. Candidate programs
are a lunar lander on the oscilloscope steered by the console sense
switches, a cave adventure in the style of the 350-point game, or
a port from Ahl's *Basic Computer Games*. Those are later projects.

This project is the first step: **a GENIE compiler that compiles the
manuals' example programs and small demo programs, and runs them on the
emulator accurately enough that we trust the basic language.** After it come
the support code a chosen program needs, then the program itself.

The compiler's source survives at CHM only as an unscanned listing
(102726229, "Genie design notes and program listing", c. 1967). So this
is a stand-in written from the manuals. If the listing is scanned, the real
compiler becomes a transcription project, and this stand-in may be retired.

## Goals

1. `r1 genie FILE` compiles a GENIE definition set into an R1 program
   that runs on the emulator under SPIREL, in either of two dialects,
   chosen by `--era` as for the machine: **1967 GENIE** (the 1967 manual,
   with the 1968 SPIREL), and **1964 GENIE** (the January 1964 *Notes on
   the Genie compiler*, with the 1964 "Genie SPIREL").
2. The surviving example programs compile and run, giving results that
   match values computed independently in Python:
   - PFIT, the 1967 least-squares fit;
   - EXAMPLE3, ADAMS and F, the 1967 numerical integration;
   - INVERT, the 1967 complex matrix inverse;
   - SUBR and REMND, 1964 Example I;
   - NEWTN, 1964 Example II;
   - POLY, from the 1964 SPIREL/assembly manual.

   **Each runs as written**, in the dialect of its manual: the 1964
   programs in 1964 GENIE, the 1967 programs in 1967 GENIE. Only the
   transliteration into ASCII spelling changes their text.
3. A set of small new demo programs, one or more per language feature,
   exercises the whole 1967 language. Each has expected output. 1964
   features that differ from 1967 (jump syntax, `IL^k`, unary minus,
   `e` exponents in DATA, CONTROL for alphabetic output) get their own
   demos in 1964 GENIE.
4. Where the compiled code of an example survives, our code is shaped like
   it: same prologue and epilogue, calling conventions, reference words,
   loop and Boolean templates. The surviving code is the back-translations
   of PFIT (1967 p.61-64), SUBR and REMND (1964 p.67-70), POLY (SP64
   p.97-100) and the PFIT/GFIT variants (math library listing, LIB
   p.99-124). Each is compared with our code in its own dialect: 1964
   conventions for SUBR, REMND and POLY (scalar parameter at `←T7ST`,
   accumulator codeword at 240, library through codewords *200-*231),
   1967 conventions for the PFIT family. Shape matters because later GENIE and AP2 library code
   will rely on these conventions. Word-for-word identity is not a goal.
5. Every routine that runs as Python rather than R1 code is named in one
   place and reported by tests, as the SPIREL stand-ins are today. Each
   can later be replaced, one at a time, by real R1 code.

## Non-goals (this project)

- *(Amended 2026-12-25: typewriter input, `ACCEPT`, and the storage
  scope, `DISPLAY`, were non-goals here; the console-devices project,
  `2026-12-24-console-devices-design.md`, implements both.)*
- **Disk, the games, and the text-handling library.** These are later
  projects.
- **GENIE before 1963.** No compiler description survives for the
  1961-62 machine. `r1 genie --era 1961` or `1962` refuses, with a
  message.
- **Byte-for-byte reproduction** of either compiler's output, error
  messages or listing layout.
- **PLACER, the back-translator, and running the compiler on the
  emulated R1.**
- **The 1961 Genie of Iliffe's paper.**
- **GENIE source as Flexowriter paper tape.** The emulator's code table
  (BMO Table 1) lacks the half-line shifts and overstrikes GENIE source
  used, so source stays ASCII. Data tapes are a different matter; see
  "Data and output".

## Anti-goals

- **No extensions to the language.** New capability (strings, files,
  paging) is written later as library programs in GENIE or AP2, the way
  a 1967 programmer would have written them. If a demo program needs
  something the manual doesn't have, the program changes, not the
  language.
- **No Python support code** beyond stand-ins for runtime routines that
  existed in 1967 and whose code is lost.
- **No silent stand-ins,** and no stand-in that behaves in a way the
  manuals contradict.
- **Don't break the existing library tests.** The 1964 SPIREL layout
  they rely on keeps working.
- **No blending of dialects.** A 1964 program never quietly gets 1967
  meanings, or the reverse. A construct from the other dialect is an
  error that names the dialect it belongs to.

## Approaches considered

- **A. Python cross-compiler with Python stand-ins for lost runtime
  routines.** Chosen.
- **B. The same compiler, with every runtime routine written as R1 code
  from the start.** Most faithful, but a large body of guessed assembly
  before the first example runs, and possibly overtaken by the listing.
- **C. The compiler written in R1 code, running on the emulated machine.**
  Bigger than everything else combined. It becomes a transcription
  project only if 102726229 is scanned.

**The user chose A.** Stand-ins are to be replaced by generated or
written R1 code later, one at a time.

## Decisions

### The two dialects

The user chose two dialects, so that the historical tests run as
written.

- **1967 GENIE** is defined by the 1967 manual (CHM 102726215-05-05).
- **1964 GENIE** is defined by the 1964 notes (102726212), with the 1964
  SPIREL/assembly manual (102726214) for POLY and AP2.
- **Gaps.** Where one manual is silent, the other fills the gap, unless
  the digest's §5 list of differences says they disagree.
- **Bad OCR.** Where one manual's OCR is plainly wrong, the other
  corrects it. For example, `and` is `AND`, not `ORU`.
- **Records.** Each such call is recorded in the code and in
  `docs/genie.md`.

**Era mapping.** `--era 1963` selects 1964 GENIE, with the 8K machine.
`--era 1966`, `--era 1968` and the default superset select 1967 GENIE,
with 24K. Earlier eras refuse. *(Designer's call: the 1964 notes date
from 1963-64, and the `Era` members are 1961, 1962, 1963, 1966 and
1968.)*

**Sharing.** The two dialects share the parser, the code generator and
the runtime stand-ins where they agree. They differ in:
- types (1964 has no complex);
- the command forms in the digest §5;
- the code templates (prologue, parameter store, accumulator, floating
  of integers);
- the runtime layout.

Sharing them should be the design, not two copies of the compiler.

### The 1967 language
- **Everything in 1967 is in scope:** types (integer, real, complex,
  Boolean), shapes (scalar, vector, matrix, array), INFER, LET, one-line
  functions, `.=SEQ`, `.=RSEQ` and `.=ORG`, compound and conditional
  commands, GO TO and `CC=#`, FOR...REPEAT, VSPACE, MSPACE and ERASE,
  EXECUTE, DATA, PRINT, PUNCH, DPUNCH, READ, INPUT, OUTPUT, TITLE, PAGE,
  SET, BCD, NUMBERS, FORMAT, SCRIBE and PRESCRIBE, `SL^k`, fast-register
  names, and embedded AP2.

### The 1964 language

Everything in the 1964 notes is in scope:
- integer, float and Boolean types;
- `CC=#A ,IF …` jumps;
- `IL^k` and `SL^k`;
- `-A^B` meaning `(-A)^B`;
- relations only in predicates;
- one element store per command;
- DATA (with `e` exponents), PRINT, PUNCH and READ;
- BCD with `EXECUTE CONTROL(...)` for alphabetic output;
- embedded AP2.

### Source spelling

GENIE was typed on a Flexowriter with case shifts, half-line
superscripts and subscripts, and overstrikes. Source files here are
plain ASCII (`.genie`), with this spelling. Every other character is as
in the manual.

| Flexowriter | ASCII |
|---|---|
| superscript (power) `A`<sup>`B`</sup> | `A^B`, or `A^(expr)` for more than one token |
| subscripts `A`<sub>`I,J`</sub> | `A_(I,J)`; `A_I` for a single name or number |
| ≠ ≮ ≤ ≰ | `/=` `!<` `<=` `!<=` |
| lower-case letters and the `and if or not` operators | lower case, as typed |
| `#` (address, shown `←` in listings) | `#` |
| `+/` (complex) | `+/` |
| `|x|` | `|x|` |
| tab at line start (continuation, program-name position) | a tab or 4+ spaces; continuation is a line starting with 3 tabs or 12+ spaces |
| carriage return | newline |

The superscript and subscript forms are the builder's to finalise if
the table proves ambiguous. Any change goes in `docs/genie.md`. Lower
case stays significant: `ab` is a×b, while `AB` is one name.

### The compiler

- **Pipeline.** `r1 genie FILE.genie` parses a definition set, then
  generates **AP1 assembly text** for each program. AP1 is what the
  surviving back-translations are written in, so the two can be compared
  by eye. It already has the pseudo-orders the output needs (ORG, BCD,
  OCT, DEC, REF and labels). Embedded AP2 lines are translated into AP1
  orders by the same parser that serves `r1 asm --ap2`. The AP1 text is
  assembled by the existing assembler. *(Designer's call, from the
  review: AP2 has no pseudo-orders, so it cannot carry reference words,
  constants or program boundaries.)*
- **Output files.** It writes `FILE.ap1` (the generated assembly) and
  `FILE.oct` (the assembled programs). The `.oct` format may grow to hold
  several named programs, each with its reference words before word 1;
  how is the builder's call.
- **Running.** `r1 genie FILE --run [--data DATA]` compiles, loads the
  1968 SPIREL stand-in and the programs, activates STEX, executes the
  named (or last) program, and prints the line-printer output. A Python
  API does the same for tests. *(Designer's call.)*
- **Data and output use the emulated devices.** DATA reads decimal
  numbers from the emulated paper tape reader, in Flexowriter frames.
  `--data` takes a plain text file, which is converted to frames with
  the BMO Table 1 code the emulator already uses (`devices.py`). The
  ←INOU stand-in reads frames from the reader; it never reads the text
  file directly. PRINT, TITLE, PAGE and SCRIBE output goes to the
  emulated line printer (`Printer.lines`). *(Designer's call.)*
- **Code generation** follows the 1967 coding conventions (manual
  p.82-103; digest §3): ←BGIN and END sequences through SAVE *136 and
  UNSAVE *137, parameters in T7 or on the B6-list via PF, results in T7,
  U* (+10), CMPLX or CSTAR, externals through reference words and the
  value table, ←Pn/←Qn temporaries, B1-B5 subscripts, the FOR and REPEAT
  templates with their condensed forms, the Boolean templates, and
  integer floating with ←TW47.
- **Formula rearrangement** (constants left, complex terms ordered by
  temporaries) is done as p.103 describes, because it changes
  floating-point results.
  *Erratum, 2026-12-23 (planner's call 111):* p.103's "complex terms"
  are compound subterms, not complex numbers.
- **Diagnostics.** Errors report the source line and a plain message.
  Type mismatches give a comment and compile anyway, as the manual says.

### AP2 in `r1 asm`

AP2 becomes a mode of the existing assembler, selected by `--ap2` or by
the `.ap2` suffix. It is used for GENIE's embedded AP2 lines and for
hand-written AP2 programs:

- decimal numbers by default, `+` for octal, `#` for immediate,
  `++n` suffixes;
- lower-case GENIE-style names, 4-5 significant characters;
- no pseudo-orders.

GENIE's embedded AP2 lines go through the same code. AP1 behaviour is
unchanged.

### SPIREL: two GENIE layouts

The SPIREL stand-in keeps its present 1964 layout for the library tests,
and gains two layouts for GENIE.

**1964 Genie SPIREL** (1964 notes p.54-58):
- fixed codewords *200-*231 for the Genie runtime and library: SIN, COS,
  SQR, ..., *212 the I/O program, *230 CONTROL;
- SMBLZ, SXREF and CNTXT at *172-*174;
- the accumulator codeword at 240, free addresses 241-277, the B6-list
  from 17600;
- TAKE at *135;
- the run tape `00000-3100-0000-00000` plus the program's name.

These numbers clash with the transcribed math library's numbering. In
1964 they were two different systems, so this layout is separate and
loads no conflicting library program.

**1968 SPIREL.** A compiled 1967 GENIE program needs:

- the Symbol Table and Value Table (*113, *122), with loading by name;
- cross-reference linking of reference words before word 1;
- STEX at *135, active for standard non-scalars, using the transcribed
  `programs/spirel-154-stex.ap1` code;
- SAVE *136 and UNSAVE *137;
- the B6-list as block *112;
- the accumulator codeword U* at +10;
- the run sequence "load programs, activate STEX, EX name, data from the
  reader".

How a layout is chosen in the Python API is the builder's call. From
the CLI it follows `--era`.

### Runtime routines

The routines compiled code calls, whose code is lost, are Python
stand-ins: behind their 1967 SPIREL names in 1967 GENIE, and behind the
fixed codewords *200-*231 in 1964 GENIE. One Python implementation
serves both where the operation is the same. They include the matrix and
vector operations (MADD, MSUB, MMPY, SMMPY, SMDIV, MPOWE, MCOPY, MFLT,
TRAN, INV, DET, SOLN), VSPACE and MSPACE, LENGT, ROW and COL, the
complex routines (CADD, CMPY, CDIV, CMPLX, CMCPY, CMSPA, ...), MOD, FIX
and FLOAT, the I/O program ←INOU (DATA, PRINT, PUNCH, DPUNCH, READ,
TITLE, PAGE), SCRIBE and PRESCRIBE with FORMAT, and the 1967 elementary
functions that the transcribed math library doesn't already supply.

- **Register conventions.** These are not documented in our sources.
  Where the surviving compiled code shows how a routine is called, the
  stand-in obeys that. Elsewhere the builder chooses, and records the
  choice in `docs/genie.md`.
- **Transcribed library programs** (*202 SQRT and others) are used
  where the 1967 call matches their conventions. Where it doesn't (the
  digest notes Genie *202 SQR with its argument in T7, against the
  library's *202 SQRT with T6), a stand-in adapts, or the routine is
  reimplemented, and the choice is recorded.
- **Output appearance.** PRINT and SCRIBE produce printer lines in the
  layout the manual describes: four scalars per line, five elements per
  line, octal leading index, "ditto" for imaginary parts. The FORMAT
  rules beyond the manual's examples are lost; we choose plausible ones
  and say so.

### Documentation and sources

- `scripts/fetch_sources.sh` fetches 102726212, 102726215-05-05 and
  102726217.
- `docs/genie.md` is the user's guide: source spelling, how to compile
  and run, what runs as a stand-in, every place we chose where the
  manuals were silent, and differences from 1967 GENIE.
- Changelog fragments as usual.

### Testing

- **Each example program** compiles and runs as written, in its own
  dialect and layout. Its
  output (printer lines, or the values of its externals) matches a
  Python computation of the same mathematics on the same data. The
  manuals give no data, so we make the data up.
- **Results match within a tolerance** suited to the R1's 46-bit
  mantissa, not bit for bit. Integers, Booleans and printed text match
  exactly. Formula rearrangement is still done, because it is part of
  the language's meaning; its effect is checked in the code-shape tests,
  not through rounding. *(Designer's call.)*
- **Code-shape tests** check our output for PFIT, POLY, SUBR and REMND
  against the surviving back-translations: entry and exit sequences,
  reference-word names, calls to library routines, loop structure.
  Their exact form is left to the builder; transcribing the needed
  back-translation pages is part of the work.
- **Feature demos** each run with expected output.
- **A test lists the stand-ins,** as `tests/library_test.py` does for
  SPIREL today.

## Left to the builder

- Parser technique and the intermediate representation.
- How the SPIREL layouts are selected.
- The register conventions of stand-in runtime routines, where no
  surviving code shows them.
- The exact form of the code-shape tests, and which back-translation
  pages to transcribe.
- The demo programs, their data, and the FORMAT rules beyond the
  manual's examples.
- Task order. A sensible order:
  1. AP2 mode;
  2. the 1964 Genie SPIREL layout and 1964 GENIE's scalar language,
     through POLY, SUBR and REMND, and NEWTN;
  3. the 1968 layout and 1967 GENIE's differences;
  4. non-scalars and I/O (PFIT, ADAMS);
  5. complex numbers (INVERT).

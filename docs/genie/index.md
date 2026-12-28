# GENIE

GENIE was the R1's high-level language.
`r1 genie` compiles GENIE into AP1 assembly and octal, and runs the compiled programs on the emulator.
It has both dialects: 1964 GENIE and 1967 GENIE.
Page references are PDF pages:

- **1964 p.N** is `sources/102726212.pdf`, *Notes on the Genie compiler* (January 1964).
- **SP64 p.N** is `sources/102726214.pdf`, SPIREL and assembly (1964).
- **1967 p.N** is `sources/102726215-05-05.pdf`, the GENIE section of the 1966-68 programming binder.
- **LIB67 p.N** is `sources/102726215-05-07.pdf`, the library manual of 1966-68: each routine's registers, and the SCRIBE and FORMAT rules.
- **SP68 p.N** is `sources/102726215-05-06.pdf`, SPIREL of 1966-68.
- **ML p.N** is `sources/102726230.pdf`, the math library listings, with the PFIT and GFIT compile listings (ML p.99-124).
- **AL p.N** is `sources/102726215-05-04.pdf`, *Assembly Language* (1966).
- **BMO** is `sources/102726213.pdf`, *Basic Machine Operation* (1962).

Get them with `scripts/fetch_sources.sh`.

## What it is

The compiler here is a stand-in, written from the manuals.
The GENIE compiler's own listing (CHM 102726229) has not been scanned, so the original compiler cannot be transcribed and run as the SPIREL programs in `programs/` are.
The stand-in follows the manuals and the compile listings that survive:

- for 1964 GENIE, the 1964 notes, REMND and SUBR (1964 p.62-65) and POLY (SP64 p.99), in the templates of the notes' appendix, "Genie coding conventions" (1964 p.76-89);
- for 1967 GENIE, the 1967 manual, its coding conventions (1967 p.83-103), and PFIT's compile listing and back-translation (1967 p.59-64; ML p.99-124).

The two dialects share the reader, the parser and the walk of the program; each has its own rules (`genie.rules`) and its own code templates (`genie.codegen64`, `genie.codegen67`).

The compiled programs run under one of two SPIREL layouts:

- 1964 GENIE under a stand-in for the 1964 "Genie SPIREL" (`spirel.GenieSpirel1964`), on the 8K machine;
- 1967 GENIE under a stand-in for the 1968 SPIREL (`spirel.Spirel1968`), on the 24K machine: the B6-list a 200-octal-word block under \*112, the Symbol and Value Tables 400 octal words each, U\* at 10, a fixed SAVE frame, and the reference words before word 1.

The runtime routines of both are lost, so the ones GENIE programs call are written in Python; see [What runs as a stand-in](stand-ins.md#what-runs-as-a-stand-in).
STEX, the storage allocator, is the transcribed `programs/spirel-154-stex.ap1` in both layouts.

## Dialects and eras

There were two GENIE dialects.
1964 GENIE is the language of the January 1964 notes, run under the 1964 Genie SPIREL on the 8K machine.
1967 GENIE is the language of the 1966-68 programming binder, run under the 1968 SPIREL.
`--era` chooses the dialect:

| `--era` | Dialect | Machine |
|---|---|---|
| 1961, 1962 | none: no description of a compiler survives; refused | |
| 1963 | 1964 GENIE | 8K |
| 1966, 1968, or no `--era` | 1967 GENIE | 24K (the 1968 machine with no `--era`) |

1967 GENIE is the default.
It is implemented in full, complex numbers included: complex scalars, vectors, matrices and ARRAYs (COMPLEX, `+/` and `-/`, `+ - * /`, powers), complex parameters, results and calls, complex input and output, and every routine of the 1967 library vocabulary (LIB67 p.8), the complex ones, the statistics, the filters, the storage routines, the transforms and PLOT among them; INVERT runs (1967 p.75-81; `programs/genie/1967-invert.md`).
DISPLAY draws on the storage scope ([`display-layout`](reconstructions.md)), SCOPE plots on it in either dialect ([Plotting with SCOPE](#plotting-with-scope)), and ACCEPT reads a line typed at the console typewriter ([`accept-errors`](reconstructions.md)).
No construct is refused with `not implemented yet: ...` (user's rulings, 2026-12-23; [choices](choices.md#the-users-rulings-of-2026-12-23)): a store into SL or IL sets the lights exactly ([`light-store`](reconstructions.md)), a 1964 scalar may be subscripted (1964 p.22 rule 9; [`scalar-subscript-1964`](reconstructions.md)), and `LET #G=+n` of a complex external puts its imaginary part at n+1.
LIB67's routines for special execution (MADD, MSUB, MMPY, MCOPY, MFLT, SMMPY, SMDIV, MPOWE, FXEXP, FLEX, and the complex CADD … CMCON) and CALL are errors when a program names them (LIB67 p.18; planner's call 79).

**A 1964 program needs `--era 1963`.**
Without it, the program is read as 1967 GENIE, and some lines mean something else there: `-A^B` is −(A<sup>B</sup>) in 1967 and (−A)<sup>B</sup> in 1964, and `1^-2` is 1 in 1967 where 1964 gives 0 for an integer to a negative power.
A 1967 compile of an unparenthesised `-A^B` adds the comment `line N: -A^B is -(A^B) in 1967 GENIE; 1964 GENIE read (-A)^B` on standard error (planner's call 63), but other differences pass without a word.

The dialects are not blended.
A 1967 construct in a 1964 program, such as `GO TO`, `+/` or `FORMAT`, is an error that names the dialect it belongs to: `GO TO is 1967 GENIE`.
A 1964 construct in a 1967 program is an error too: `IL^k is 1964 GENIE`, and a DATA number with an `e` exponent stops the run with `GENIE: DATA: the exponent e is 1964 GENIE (1967 p.38 writes *)` (planner's call 56).

## Source spelling

GENIE was typed on a Flexowriter, with superscripts, subscripts and symbols that ASCII lacks.
Source files are ASCII, spelled as follows in both dialects:

| Flexowriter | ASCII |
|---|---|
| superscript (power) A<sup>B</sup> | `A^B`, or `A^(expr)` for more than one token |
| subscripts A<sub>I,J</sub> | `A_(I,J)`; `A_I` for a single name or number |
| × | `*` (see below) |
| ≠ ≮ ≤ ≰ | `/=` `!<` `<=` `!<=` |
| lower-case letters and the `and if or not` operators | lower case, as typed |
| `#` (address, shown `←` in listings) | `#` |
| \|x\| | \|x\| |
| → (in AP2 lines) | `->` |
| tab at line start | a tab or 4+ spaces; continuation is a line starting with 3 tabs or 12+ spaces |
| carriage return | newline |
| complex x+iy (1967 only) | `x+/y`; x−iy is `x-/y` (1967 p.23) |

Lower case stays significant: `ab` is a×b, while `AB` is one name (1964 p.6).
Every other character is as in the manual.
Each respelling of a historical line is recorded in its `programs/genie/*.md`.

**Line numbers.**
The line numbers this page gives for the manual's programs (PFIT line 26, ADAMS line 105) are the compile listing's, which are octal, as in each program's `.md`.
The compiler's own messages give the line of the source file, in decimal: ADAMS's listing line 105 is line 68 of `1967-example3.genie`.

**`*` for ×.**
`*` is multiplication, except where it is the power point inside a number: directly after a numeral or `.`, and directly followed by a digit or `-digit`, with no spaces, as in `3*8` and `3.0*-8`.
Spaces may not appear within a number (1964 p.39), so `2 * 3` is 6, `2*3` is 2000.0, and `FN*GA` is FN×GA.

**`3 *8` is 24 in both dialects** (planner's call 19).
1967 p.9 ignores spaces inside numbers and prints `3 *8` for 3×10<sup>8</sup>.
On the Flexowriter the power point was its own character; in ASCII it is `*`, the same character as ×, so the spacing rule above holds in 1967 too.
A number copied from the manual with a space before its power point becomes a product without any message: type `3*8` for 3×10<sup>8</sup>.

Two more spellings catch the unwary:

- `w2*3` is w×2000.0: a lower-case name is a single letter (1964 p.6), so the `2*3` after it is a number with a power point.
- `A = B|C|` is refused (`cannot read '|' here`).
  A `|` after an operand always closes an absolute value, so it cannot open the implied product B×\|C\|.
  Write `A = B*|C|`.

**Text lines (1967).**
`FORMAT`, `TITLE` or `REM` with nothing after it on its line takes the next source line as its text, verbatim from the margin, never as a label (1967 p.20, p.42, p.68 lines 11-12 and 27-34; planner's call 34).
The text line holds spaces, not tabs (a tab is an error), so its columns are print positions.

**Names (1967).**
B6, I, PF, R, S, U and X are legal private names in 1967 (1967 p.8, p.48).
In AP1 they are spelled with a trailing `.` (`I.`, `PF.`) (planner's call 42); PRINT, DATA and PUNCH label them by their names, `I`, `PF` (1967 p.39; call 117).
In AP2 lines they are registers.
T7 as a GENIE name is an error citing 1967 p.47.
Z is the zero register (`P=Z`, ADAMS line 111) and may not be assigned.
A name of the 1967 vocabulary (1967 p.8) may not be a private name.

**AP2 lines.**
A statement is an embedded AP2 line (1964 p.35) when it has no `=` outside parentheses and its first token is an operation code.
When its first token is a register, as in `T7 STO X`, the second token must be the operation code.
Operation codes are the AP1 and AP2 mnemonics, `IF(...)`, `+` followed by five octal digits, and names defined as operation codes by `LET #NAME=+nnnnn`.
Every other statement is GENIE.
In AP2 lines, register names keep their AP1 meaning.
In 1967, an operand `+` followed by octal digit groups separated by single spaces is one octal number (1967 p.10), and an operand that does not fit an address becomes an internal constant addressed directly: `LT7 +00000 3120 0000 00135` is `LT7 ←NUMB` (1967 p.70; planner's call 53).
Spaced octal is accepted in AP2 lines only.

**Several definition sets per file.**
A file may hold several definition sets, each between two `DEFINE` lines, followed by `LEAVE`.
`r1 genie` also takes several files.
The historical programs in `programs/genie/` stay exactly as written, and the drivers that run them are separate files.

## Compiling and running

`r1 genie FILE [FILE ...]` compiles each file on its own and writes two files beside it: `FILE.ap1`, the generated AP1 assembly, and `FILE.oct`, the assembled programs.
With `--run` it then runs the programs of every file, and prints the line printer's output.

### 1967 GENIE: PFIT

PFIT, the manual's least-squares fit (1967 p.55-64), with a driver of ours and data of ours:

```sh
r1 genie programs/genie/1967-pfit.genie programs/genie/1967-pfit-driver.genie \
    --run --data programs/genie/1967-pfit.data
```

This writes `1967-pfit.ap1`, `1967-pfit.oct`, `1967-pfit-driver.ap1` and `1967-pfit-driver.oct` in `programs/genie/`, and prints the four `DATA` lines, then the coefficients CF of the quadratic through the data, the fitted values, the residuals, the sum of squares and the matrix SIGMA:

```text
DATA MC
DATA XD
DATA YD
DATA WG
CF
    1 +1.097656249998e+00 +2.162760416684e-01 +8.700520833326e-01
YC
    1 +1.097656249998e+00 +1.423307291665e+00 +2.183984374999e+00 +3.379687499999e+00 +5.010416666664e+00
    6 +7.076171874996e+00
RS
    1 +2.343750000364e-03 -2.330729166533e-02 +1.601562500036e-02 +2.031250000073e-02 -1.104166666646e-01
    6 +2.382812500218e-02
SQ    +6.513977440722e+00
SG
  1,1 +1.798129189365e+00 -2.595412886536e+00 +7.803202142529e-01
  2,1 -2.595412886536e+00 +5.719520990699e+00 -2.041272444530e+00
  3,1 +7.803202142529e-01 -2.041272444530e+00 +8.029381914776e-01
```

`programs/genie/1967-drivers.md` describes the driver and the data, and `1967-pfit.md` the transcription.

### 1967 GENIE: EXAMPLE3

EXAMPLE3, F and ADAMS (1967 p.65-74) are one definition set, and EXAMPLE3 is its own driver:

```sh
r1 genie programs/genie/1967-example3.genie \
    --run --data programs/genie/1967-example3.data
```

EXAMPLE3 loops until its data runs out, so the run ends with the data tape:

```text
M        H             X0               Y0               Z0
6     0.0100           0.00000          0.00000          0.10000
                       0.51000          0.69197          3.62888

6     0.0100           0.00000          0.10000          0.00000
                       0.21000          0.10000          0.00000

```

and on standard error, the compiler's comment on ADAMS's listing line 105, line 68 of the file (planner's call 23), the stop, and the [reconstructions](reconstructions.md) the run used:

```text
programs/genie/1967-example3.genie: line 68: comparing unlike shapes: J is a scalar, C is a vector; the relation is FALSE
halted: hang up (unassigned order) GENIE: DATA: the data tape ended
r1 genie: this run used reconstructed parts: error-halts, fix-1967-range, format-rules, format-storage, run-tape-reader, save-frame-1968 (see docs/genie/reconstructions.md)
```

The exit status is 1, and the lines printed before the stop are kept (planner's call 50).

### 1967 GENIE: INVERT

INVERT, the manual's complex matrix inversion (1967 p.75-81), with a driver of ours (`programs/genie/1967-drivers.md`):

```sh
r1 genie programs/genie/1967-invert.genie programs/genie/1967-invert-driver.genie \
    --run --data programs/genie/1967-invert.data
```

A complex matrix on the data tape is two matrix records, the real part's, then the imaginary part's.
DATA prints `DATA M`, then `DATA ←←←←←` for the imaginary part, and PRINT prints MI as two matrices, the real part under its name and the imaginary part under ditto, `←←←←←` (planner's calls 99 and 100):

```text
DATA M
DATA ←←←←←
MI
  1,1 +4.917197452234e-01 -1.719745222932e-01 +1.694267515926e-01
  2,1 -2.547770700552e-03 +2.547770700637e-01 -3.324840764333e-01
  3,1 +8.152866242035e-02 -1.528662420383e-01 +6.394904458602e-01
←←←←←
  1,1 -2.318471337579e-01 +1.847133757962e-01 -2.560509554142e-01
  2,1 -7.133757961796e-02 +1.337579617836e-01 -3.095541401275e-01
  3,1 +2.828025477710e-01 -2.802547770703e-01 -9.426751592354e-02
```

A singular matrix (`1967-invert-singular.data`) prints INVERT's `NO INVERSE DUE TO SINGULARITY` and leaves MI null (planner's call 107).

### 1964 GENIE: POLY

```sh
r1 genie programs/genie/1964-poly.genie programs/genie/1964-poly-driver.genie \
    --era 1963 --run --data programs/genie/1964-poly.data
```

This writes `1964-poly.ap1`, `1964-poly.oct`, `1964-poly-driver.ap1` and `1964-poly-driver.oct` in `programs/genie/`.
(The transcribed compile listings there are named `*-listing.oct` or `*-backtranslation.ap1`, so nothing is overwritten.)
It prints:

```text
DATA Q
P     +2.500000000000e+00
DATA Q
P     +1.500000000000e+01
DATA Q
P     +1.875000000000e+00
DATA Q
P     +1.875000000000e+00
```

The demonstration programs, `programs/genie/demo-1964-*.genie` (with `--era 1963`) and `demo-1967-*.genie`, run the same way, with `--data` for those that have a `.data` file; `demos-1964.md` and `demos-1967.md` describe them, and each `.expected.txt` holds its printer lines (floats within the tolerance of [Numeric behaviour](notes.md#numeric-behaviour)).
The `io-read` demos are the exception: they READ the tape the `io` demos punch, which `r1 genie` cannot pass to the reader, so they run from Python (`data_frames`).

### Options and messages

- `--era YEAR` chooses the dialect and the machine (see [Dialects and eras](#dialects-and-eras)).
- `--run` runs the compiled programs and prints the printer lines on standard output.
- `--entry NAME` chooses the program to run.
  By default it is the last program, in the order the files are given, that takes at most one parameter, since the run tape gives its program one dummy parameter (1964 p.57); choosing by parameters is our choice.
  So `RUNPO(DUMMY)` runs whichever order the POLY files are given in, and a file whose only program is `POLY(P,Q)` is refused: `no program takes one parameter, as a run tape's program does (1964 p.57) (POLY): name one with --entry`.
  NAME is the program's AP1 spelling (`P.X`), as the run tape carries it, or its source spelling (`Px`), which is converted as `asm.ap2_name` does (our choice; the two cannot be confused, since a source name has no `.`).
  A name that is no compiled program's is refused before the run: `--entry arith: no program named arith (POLY, RUNPO)`.
- `--data PATH` gives the text for DATA (see below).
  A run that ends normally with some of that text unread (blank space aside) fails, with `PATH: the run ended before reading all of the data`: the wrong entry program, or one that reads fewer values than the data holds, would otherwise end quietly.
- `--typewriter PATH` gives the lines typed at the console typewriter, for ACCEPT (1967 GENIE): each line of PATH, then a carriage return.
  Without it, when ACCEPT wants a line and standard input is a terminal, `r1` says the blue light is on and reads one; otherwise the run stops, `GENIE: SAMPLE: no typed line for ACCEPT A`.
  Each line is printed on standard output as it is taken, `typed: 46.9, -3`, and DISPLAY's lines as they are drawn, `scope: X     +4.690000000000+01`.
- `--scope DIR` writes the frames of the scope's film as pictures in DIR after the run, and `--scope-format` chooses `svg`, `png` or `svg,png` (see the user guide's display scope).
- `--steps N` limits the number of orders obeyed (5,000,000 by default).

`r1 panel FILE.genie ...` compiles 1967 GENIE source the same way and loads it on the web panel, ready to run, so that ACCEPT reads the browser's keys and DISPLAY draws on the panel's scope; it takes `--entry`, `--data` and `--typewriter` (see the user guide, and [GENIE on the panel](choices.md#genie-on-the-panel-console-devices-call-133)).

The compiler's comments, such as those on stores between unlike types (1964 p.83; 1967 p.29), go to standard error.
An error in a file is reported as `FILE: line N: message`, and `r1 genie` exits with status 1.
A construct not implemented yet is such an error: `x.genie: line 3: not implemented yet: a store into SL`.
`--run` with no programs to run (a file of definition sets with no programs) says `no programs to run`.
A run that does not end normally prints `halted: REASON DETAIL` on standard error and exits with status 1; the printer lines before it are printed.
An error found by a runtime routine that stops the run has a detail that starts `GENIE:`, such as `GENIE: DATA: the data tape ended`.
A run that used reconstructed parts, behaviour built where no source says what the original did, ends with a line on standard error naming them, after everything else: `r1 genie: this run used reconstructed parts: print-layout-1964 (see docs/genie/reconstructions.md)`.
See [Reconstructions](reconstructions.md).
In 1964 GENIE, so does a load that would make more than 64 external names, the size of the Symbol Table (1964 p.38): `GENIE: loading P64: more than 64 external names (1964 p.38)`, before any program runs.

### Plotting with SCOPE

SCOPE, the oscilloscope plotter, is "the Genie-compatible version of the AP1 subroutine GRAPH, \*123" (102726235 p.48).
Its code survives (p.50-62) and runs as transcribed, under both dialects (`programs/genie/scope.md`).
A program calls it by name:

```
    FUNCTION SCOPE
    ...
    EXECUTE SCOPE(XVEC,+RxRyPD,+AGLxLy,YVEC,XMIN,XMAX,YMIN,YMAX,i)
```

- XVEC is the X vector; leave it out to plot YVEC against its index, 1 to n.
- `+RxRyPD` and `+AGLxLy` are two 4-digit octal numbers of options, given as constants or as names set by `LET`.
- XMIN and XMAX are given only when Rx is 3 or 7, as integers when XVEC is left out; YMIN and YMAX only when Ry is 3 or 7.
- i is the number of parameters before it, 3 to 8.

The options are \*123's (p.30-31):

| Digit | Value | Meaning |
|---|---|---|
| Rx, Ry | 0 | zero to the maximum |
| | 1 | −max\|v\| to +max\|v\| |
| | 2 | the minimum to the maximum |
| | 3 | XMIN to XMAX, or YMIN to YMAX, as given |
| | 4-7 | as 0-3, with the range grown to 1, 2 or 5 times a power of ten |
| P | 0-3 | projections of the data onto no axis, the X axis, the Y axis, both |
| D | 0, 1 | plot the data points or not |
| A | 0-3 | draw no axis, the X axis, the Y axis, both |
| G | 0, 1 | draw the grid or not |
| Lx, Ly | 0-3 | label no end of the range, its minimum, its maximum, both |

The range runs from edge to edge of the screen, and points outside it are left out, with their projections.
An axis off the screen is not drawn, and neither are projections onto it.
The grid is rows of points a tenth of the screen apart, one row along each axis that is on the screen.
The labels are drawn by \*120 FIGDSP, centred on the edges of the screen.
SCOPE differs from the write-up in its labels, and chooses where the write-up is silent: `programs/genie/scope.md` gives both.

A run whose programs call SCOPE, none of them named SCOPE, gets it loaded, with \*120 (`programs/spirel-120-figdsp.md`) and BINDC (\*155), which \*120 calls and whose code is lost ([`scope-load`](reconstructions.md), [`bindc-form`](reconstructions.md); [stand-ins](stand-ins.md)).
A program of your own named SCOPE is called instead.
The picture stays on the scope: no GENIE statement advances the film, and only 1967's DISPLAY erases the screen.
`--scope DIR` writes it, and `r1 panel` shows it.
`demo-1964-scope.genie` and `demo-1967-scope.genie` plot a sine curve and a cosine (`programs/genie/demos-1964.md`, `demos-1967.md`).

### The `.ap1` and `.oct` files

`FILE.ap1` holds each program's AP1 source, from its `NAME ORG` to its `END`, one after the other.
Each reassembles with `r1 asm` once the file is split at each `NAME ORG` line, as `genie.compiler.split_ap1` does: `r1 asm` of the whole file assembles only the first program, stopping at its END.

`FILE.oct` holds the assembled programs, each relocatable from word 1, in the listing format of `programs/*.oct` (see {doc}`/transcribing`).
Each program is preceded by a header line:

```text
# genie program NAME end=OOO fixed=OOO|- refs=FFF+NNN,...|- [prefix=K]
```

The numbers are octal.
`end` is the address of the END sequence, `fixed` a codeword address given by `LET #NAME=+addr` (or `-`), and `refs` the blocks of reference words after the code, first address and count (`refs=-` when there are none, as in every 1967 program).
`prefix=K` is written only when K > 0: the program has K reference words before word 1, at −(K−1) … 0, listed before word 1 (planner's call 43).
1967 programs have them, 1964 programs do not, so 1964 `.oct` files are as before.
PFIT's header is `# genie program PFIT end=315 fixed=- refs=- prefix=10`: eight reference words.
`r1 disasm` skips `#` lines, so it reads a file of one program.

### AP2

`r1 asm --ap2 FILE`, or `r1 asm` of a file named `.ap2`, assembles AP2 (AL p.5-9; SP64 p.65-70), the assembler of the 1964 SPIREL system and of the AP2 lines in GENIE programs.
A bare number is decimal, `+n` is octal, and `#` is the address sign:

```text
START   CLA     #10
        ADD     #+12
        SLF     +40000
        HTR
```

AP2 has no pseudo-orders, except `LET NAME=+nnnnn`, which defines an operation code (AL p.5).
Continuation lines and FLX are not implemented.

Two choices are ours:

- A bare number in AUX is decimal and `+n` octal, as in ADDR. AL p.2 lists the forms AUX may take (a blank, an absolute number, `U-F`, `Bi+1` and so on) but does not say how an absolute number is read; the rule is taken from ADDR's.
- AP1's assembler-made names `%n%NAME` (the labels local to a macro) are not read in AP2 lines. AP2 has no macros (AL p.5), so it has no use for them.

### The run tape and DATA

The programs are loaded by name, as SPIREL's symbolic load does, and linked through their reference words (1964 p.49-51; in 1968, CHINDX, SP68 p.34).
The paper tape reader then holds a run tape (1964 p.57; SP68 p.24): a control word that activates STEX, and a control word that executes the entry program by name.
The entry program gets T7 = 0 as its one dummy parameter, so a program run from the run tape is written `NAME(DUMMY).=SEQ` (planner's call 58).
1967 GENIE allows a fast parameter there, `EXAMPLE3(Z)`, which reads as zero (planner's call 41).

The reader is a native routine: at 20 in the 1964 layout, and at **21** in the 1968 layout, where 20 is the CHECK codeword and 11-20 are traps (SP68 p.14).
In 1968 its stop (`HTR`) is at **22**; 21 and 22 are the two words SP68 p.13 marks "not used", and a program run from the tape returns to 21 through PF (planner's call 25).

The `--data` text follows the run tape on the same paper tape.
It is converted to Flexowriter frames (BMO Table 1) before the run, and DATA reads those frames from the emulated reader; the runtime never reads the text file.
A character with no Flexowriter code (`;`, say) is an error before the run starts.
Numbers on a data tape are as on 1964 p.31-32 and 1967 p.38:

- A number ends at a carriage return, tab or comma; spaces are skipped.
- A number with `.` or an exponent is floating point; any other is an integer.
  An integer must be below 2<sup>15</sup> in size in 1964, 2<sup>14</sup> in 1967.
  The exponent is `e` or `*` in 1964, `*` only in 1967 (planner's call 56).
- A vector is its length n, then its n elements; a matrix is its numbers of rows and columns, then the rows.

With sense light 14 off, as it is at the start, DATA prints `DATA NAME` before each item it reads (1964 p.32; 1967 p.39).
Turn SL14 on in the program (an AP2 `SLN` line, or `SET SL^14` in 1967) to read silently.
The data running out stops the run with `GENIE: DATA: the data tape ended`, in both dialects (planner's call 50).

```{toctree}
:hidden:

stand-ins
reconstructions
choices
notes
differences
```

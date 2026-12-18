# GENIE

GENIE was the R1's high-level language.
`r1 genie` compiles GENIE into AP1 assembly and octal, and runs the compiled programs on the emulator.
It has both dialects: 1964 GENIE and 1967 GENIE (all but complex numbers, ACCEPT and DISPLAY).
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

The runtime routines of both are lost, so the ones GENIE programs call are written in Python; see [What runs as a stand-in](#what-runs-as-a-stand-in).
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
It is implemented except for complex numbers (COMPLEX, `+/` and `-/`, the complex library, ←Qn and INVERT), which are refused with `not implemented yet: COMPLEX (milestone 3)` and the like, and for ACCEPT and DISPLAY, which compile but stop the run if reached (planner's call 52).
Library names of the 1967 vocabulary that are not implemented (FFT, PLOT, RANDM, MEAN, ...) are refused with `not implemented yet: NAME` (planner's call 59).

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
In AP1 they are spelled with a trailing `.` (`I.`, `PF.`), and PRINT and DATA print them so (planner's call 42).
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

and on standard error, the compiler's comment on ADAMS's listing line 105, line 68 of the file (planner's call 23), and the stop:

```text
programs/genie/1967-example3.genie: line 68: comparing unlike shapes: J is a scalar, C is a vector; the relation is FALSE
halted: hang up (unassigned order) GENIE: DATA: the data tape ended
```

The exit status is 1, and the lines printed before the stop are kept (planner's call 50).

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

The demonstration programs, `programs/genie/demo-1964-*.genie` (with `--era 1963`) and `demo-1967-*.genie`, run the same way, with `--data` for those that have a `.data` file; `demos-1964.md` and `demos-1967.md` describe them, and each `.expected.txt` holds its printer lines (floats within the tolerance of [Numeric behaviour](#numeric-behaviour)).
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
- `--steps N` limits the number of orders obeyed (5,000,000 by default).

The compiler's comments, such as those on stores between unlike types (1964 p.83; 1967 p.29), go to standard error.
An error in a file is reported as `FILE: line N: message`, and `r1 genie` exits with status 1.
A construct not implemented yet is such an error: `x.genie: line 3: not implemented yet: COMPLEX (milestone 3)`.
`--run` with no programs to run (a file of definition sets with no programs) says `no programs to run`.
A run that does not end normally prints `halted: REASON DETAIL` on standard error and exits with status 1; the printer lines before it are printed.
An error found by a runtime routine that stops the run has a detail that starts `GENIE:`, such as `GENIE: DATA: the data tape ended`.
In 1964 GENIE, so does a load that would make more than 64 external names, the size of the Symbol Table (1964 p.38): `GENIE: loading P64: more than 64 external names (1964 p.38)`, before any program runs.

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

## What runs as a stand-in

The routines below are Python, not R1 code.
`stand_in_names()` of each layout names each one, and the tests report them; every one is a stand-in for a routine that existed, whose code is lost.

"Returns through PF" means the routine was called by TSR; U\* is the accumulator codeword, at 240 in 1964 and at 10 in 1968.

### The 1964 Genie SPIREL

`GenieSpirel1964` after `runtime64.install`:

| Number | Name | Source | Registers |
|---|---|---|---|
| 20 | the reader | 1964 p.57 | reads control words from the reader; runs the named program with T7 = 0 and PF = 20; halts with HTR at the first frame that does not start a control word |
| \*126 | XCWD | SP64 p.20-21 | control word in T7; only vector creation and the hexad print form; returns through PF |
| \*135 | TAKE | SP64 p.40 | (B2) words; first address to B1, 0 if no room; replaced by STEX when the run tape activates it |
| \*136 | SAVE | SP64 p.VII-6 | pushes the registers selected by (R) bits 46-54, then (R), on the B6-list; returns through P2 |
| \*137 | UNSAVE | SP64 p.VII-6 | restores what SAVE pushed; returns through P2 |
| loader | symbolic load and SXREF \*173 | 1964 p.49-51 | Python, before the run: loads each program by name and links its reference words |
| \*172 | SMBLZ | 1964 p.54 | halts with `GENIE: SMBLZ not implemented` if called |
| \*174 | CNTXT | 1964 p.54 | halts with `GENIE: CNTXT not implemented` if called |
| \*200 | SIN | 1964 p.14, p.54 | argument in T7; result in U and T7; returns through PF |
| \*201 | COS | 1964 p.14, p.54 | as SIN |
| \*202 | SQR | 1964 p.14, p.54 | as SIN; a negative argument stops the run |
| \*203 | EXP | 1964 p.14, p.54 | as SIN |
| \*204 | LOG | 1964 p.14, p.54 | as SIN; an argument not positive stops the run |
| \*205 | ATAN | 1964 p.14, p.54 | as SIN |
| \*206 | TAN | 1964 p.14, p.54 | as SIN |
| \*207 | COT | 1964 p.14, p.54 | as SIN; a multiple of pi stops the run |
| \*210 | LENGTH, ROW | 1964 p.14, p.54 | `*` codeword address in T7; integer result in U and T7; returns through PF |
| \*211 | COL | 1964 p.14, p.54 | as LENGTH; a matrix only |
| \*212 | I/O | 1964 p.31-33, p.54, p.65 | reached by TRA; (B1) is 1 DATA, 2 PRINT, 3 PUNCH, 4 READ, 5 DATA of matrices; the parameter words follow the TRA and end with a null word; returns after the null |
| \*213 | VSPACE | 1964 p.14, p.54 | two parameters on the B6-list, dropped; returns through PF |
| \*214 | MSPACE | 1964 p.14, p.54 | three parameters on the B6-list, dropped; returns through PF |
| \*215 | integer power | 1964 p.21, p.55 | base in U, exponent in R; result in U and T7; returns through PF |
| \*216 | floating power | 1964 p.21, p.55 | as \*215, by LOG and EXP |
| \*217 | FIX | 1964 p.14, p.54 | as SIN; integer result |
| \*220 | copy | 1964 p.55, p.83 | copies the non-scalar whose codeword address is in B2 to the one in B1 (null B1: U\*); returns through PF |
| \*223 | multiply | 1964 p.55 | the scalar product of the vectors at (B1) and (B2) (null: U\*), to U and T7; returns through PF |
| \*226 | scalar times non-scalar | 1964 p.55, p.82 | floating scalar in U, non-scalar at (B1) (null: U\*); the product goes to U\*; returns through PF |
| \*227 | EVEN | 1964 p.14, p.55 | integer in T7; Boolean result in U and T7; returns through PF |
| \*230 | CONTROL | 1964 p.14, p.36, p.80 | four addresses on the B6-list, dropped; only the hexad print form 4010; returns through PF |
| trampoline | | | one word where STEX returns to a stand-in that called it |

SMBLZ \*172 and CNTXT \*174 are listed as stand-ins that halt if called.
That differs from the 1964 layout in the design, which has SMBLZ, SXREF and CNTXT at \*172-\*174: no compiled program calls them, and the work of SXREF \*173 is done by the loader.

### The 1968 SPIREL

`Spirel1968` after `runtime67.install67`.
The library routines are entered in the Symbol and Value Tables by name, each a one-word native block with the `*` codeword (LIB67 p.3, p.20; planner's call 29), and are called by name through the program's reference words.
The library constants LINCT and PAGCT (LIB67 p.16) are scalars in the Value Table, 0 at the start (LIB67 p.79).
Every routine called by TSR returns through PF.

| Number or name | Source | Registers and behaviour |
|---|---|---|
| 20 | CHECK, SP68 p.14; call 26 | halts with `GENIE: CHECK not implemented` if called |
| 21 | the reader, SP68 p.24, p.59; call 25 | reads control words; runs the named program with T7 = 0 and PF = 21; stops at 22 (HTR) |
| \*126 | XCWD, SP68 p.20-21, p.25, p.33 | control word in T7: STEX activation, 01yz and 02yz zeros, 1150 append, the hexad print form |
| \*135 | TAKE, SP68 p.73-74 | as in 1964, until STEX replaces it |
| \*136 | SAVE, SP68 p.89; call 27 | the fixed frame of call 27 |
| \*137 | UNSAVE, SP68 p.90; call 27 | restores the frame; returns through P2 |
| loader | load by name and CHINDX \*141, SP68 p.34, AL p.38 | Python, before the run: loads each program by name, with its reference words before word 1, and links them |
| SIN, COS | LIB67 p.4, p.144, p.63 | argument in T7; result in U and T7; the other function in R |
| SINH | LIB67 p.4, p.145 | as SIN; COSH in R |
| SQR EXP LOG LOG10 ASIN ATAN COSH TANH ASINH ACOSH ATANH GAMMA LGAMM | LIB67 p.4-5 | argument in T7; result in U and T7 |
| TAN, COT | LIB67 p.4, p.151, p.65 | as SQR |
| FIX | LIB67 p.88 | T7 → U, T7, an integer (call 62) |
| FLOAT | LIB67 p.90 | T7 → U, T7, floating point |
| EVEN, ODD | LIB67 p.83, p.126 | integer in T7 → U, T7: TRUE (−0) or FALSE (−1) |
| FXEXP | LIB67 p.92; 1967 p.25 | base in U, integer power in R → U, T7 (call 40) |
| FLEXP | LIB67 p.89 | base in U, floating power in R → U, T7, by LOG and EXP |
| CONTR | LIB67 p.61; 1964 p.80 | N, WXYZ, R, NAME on the B6-list, dropped; only the hexad print form 4010 |
| VSPAC | LIB67 p.156; call 47 | A, N on the B6-list, dropped; A made of N zeros |
| MSPAC | LIB67 p.123; call 47 | A, R, C on the B6-list, dropped; A made of R×C zeros |
| MCOPY | LIB67 p.108; 1967 p.95 | copy at (B1) (null: U\*), original at (B2) |
| MFLT | LIB67 p.110 | (B1) (null: U\*) floated → U\* |
| LENGT | LIB67 p.99; 1967 p.61 | `*` codeword address in T7 → U, T7: a vector's length, a matrix's rows (ROW compiles as LENGT) |
| ROW, COL | LIB67 p.137, p.59 | as LENGT |
| MADD, MSUB | LIB67 p.103, p.124 | (B1) ± (B2) (null: U\*) → U\* |
| SMMPY | LIB67 p.147 | U × (B1) (null: U\*) → U\* |
| SMDIV | LIB67 p.146 | (B1) (null: U\*) / U → U\* |
| MMPY | LIB67 p.116 | (B1) × (B2) (null: U\*) → U\*; two vectors → U, T7 |
| TRAN | LIB67 p.153 | T7 → U\* |
| INV | LIB67 p.96; call 60 | T7 → U\*; the determinant in T7 |
| DET | LIB67 p.80; call 60 | T7 → U, T7 (floating point); U\* freed |
| SOLN | LIB67 p.148; call 60 | A, B on the B6-list, dropped → U\* |
| MPOWE | LIB67 p.121; 1967 p.64; call 60 | codeword address in U (null: U\*), integer power in R → U\* |
| SCRIB | LIB67 p.139-143; 1967 p.41, p.81 | A1 … AK, F, −(K+1) on the B6-list, dropped; counts lines in LINCT |
| PRESC | LIB67 p.132-133; call 49 | A1 … AK, F, N, TITLE, LIMIT, −(K+4) on the B6-list, dropped; LINCT, PAGCT |
| ←INOU | LIB67 p.164, p.95; 1967 p.38-41; call 30 | reached by `TRA`; (B1) the operation; the parameter words follow and end with a null word; returns after the null |
| ←INOU return | call 48 | one word where a user's INPUT or OUTPUT program returns to ←INOU |
| trampoline | | one word where STEX returns to a stand-in that called it |

### Not here yet

- 1964 GENIE vector and matrix arithmetic: vector and matrix add and subtract (\*221, \*222), matrix products (the rest of \*223), INV, TRAN, \*231, EVEN of a non-scalar, and PUNCH and READ of vectors and matrices.
  1967 GENIE has all of these.
  The 1964 refusals say `(milestone 3)`.
- 1967 GENIE, each refused as `not implemented yet: ... (milestone 3)`:
  - complex numbers and their routines;
  - ACCEPT and DISPLAY (no typewriter input, no storage scope; planner's call 52);
  - the library routines of the 1967 vocabulary not in the table above (planner's call 59);
  - conditional vector and matrix equations, `W = V if A < 0.0, U` (p.28 makes any simple arithmetic command conditional);
  - a call of a program whose single parameter is fast;
  - a product of an ARRAY's element and another non-scalar inside a larger formula, such as `W = M*Q_1 + V` (a product that is the whole right side, `S = Q_1*V` or `W = M*Q_1`, compiles);
  - PRINT, DATA, PUNCH and READ of a fast parameter or of an RSEQ's private word, and a function in an I/O list.
- SPIREL's monitoring, other than the `DATA NAME` lines.

## Choices where the manuals are silent

Each choice is also recorded in the code that makes it, with its page.
Calls 1-18 were made for 1964 GENIE and still hold for it; calls 19-63 were made for 1967 GENIE.

### The planner's calls for 1964 GENIE

1. **`×` in ASCII is `*`,** except where `*` is the power point inside a number (1964 p.39); see [Source spelling](#source-spelling).
2. **Prologue offset.**
   A program with k parameters on the B6-list starts with `SPF @B6-(k+10)`.
   That follows the January 1964 listings: REMND's word 2 is `77763` with k=2 (1964 p.62), and SUBR's is `77760` with k=5 (p.63).
   It also matches SAVE storing 9 registers and (R) (SP64 p.VII-6).
3. **Layout after the code.**
   Constants, internal scalars and reference words come after the END sequence, as on 1964 p.62 (INT's reference word at 16, right after END+2).
   Constants and internals come in order of first use.
   The reference words come last, in one block, written in the p.50 AP1 form `NAME BCD NAME  0000`, with `A000` for the `*` bit.
4. **Compiler-made names** keep the listings' spellings: `←BGIN`, `←T7ST`, `←TW47`, `←ONEF` (1.0), `←Pn`, `←FORk`, `←RPTk`.
   Other constants are `←NUMB`, `←NUM2` ... `←NUM9`, then `←N10`, `←N11`, ... (decimal), so that no name passes AP1's six-character key.
   A GENIE name is written in AP1 as `asm.ap2_name` spells it: `.M` for m, `M.AN` for Man, `HALFP` for HALFPI, `P2.` for P2.
5. **AP2 or GENIE:** see [Source spelling](#source-spelling).
6. **Several files** and several definition sets per file: see [Source spelling](#source-spelling).
7. **The multi-program `.oct`:** see [The `.ap1` and `.oct` files](#the-ap1-and-oct-files).
8. **I/O parameter words** (1964 p.65, words 202-206).
   The name is in bits 1-30, in printer hexads with blank 25.
   Bits 31-54 hold an order's address field: `*PF+(k-1)` for a scalar parameter, `PF+(k-1)` for a non-scalar parameter, the label (CC-relative) for an internal scalar.
   For an external, scalar or not, it is the address of its reference word, which the I/O program knows because its bits 1-30 equal the parameter word's name.
9. **PRINT layout.**
   Numbers use SPIREL's decimal print forms (SP64 p.21).
   A float prints as `+4.690000000000e+01`.
   An integer prints as `±d...`, and ones'-complement minus zero as `-0`; a word whose exponent field is +0 is an integer (BMO XI-5).
   - A scalar is one line: the name in six columns, then the number (1964 p.32).
   - A vector is a line with its name, then lines of up to five elements, each line led by the octal index of its first element.
   - A matrix is the same, row by row, each line led by `i,j` in octal.
   - A vector or matrix with a null codeword prints its name line only.
   - Booleans print as integers (TRUE `-0`, FALSE `-1`): the parameter word has no room for a type.
   - With SL14 off, DATA prints `DATA NAME` before each item (1964 p.32).
   - Names, in PRINT and in DATA's `DATA NAME` line, are printed in their AP1 spelling, which the parameter word holds (call 8): `h` prints as `.H` and `Jx` as `J.X`.
10. **Operands are freed only when they are U\*.**
    SP64 says \*221-\*223 and \*226 free their first operand's storage; that is read as "consume it when it is U\* (240)", and named operands are never freed.
    SUBR words 24-35 (1964 p.63) call \*223 on V1 without a copy, but copy V1 into U\* with \*220 before \*226.
11. **An integer to a negative power is 0,** for every base (1964 p.21).
12. **Loading.**
    Programs are placed by a Python loader that does SPIREL's symbolic load and SXREF; they are not read from hexad tape.
    Only the run tape and the data go through the reader.
    The run-tape program gets T7 = 0 as its dummy parameter.
13. **Errors in the runtime** stop the run (`Halt.HANG`) with the detail `GENIE: <message>`.
14. **PUNCH and READ of a scalar** use SPIREL's tagged form (SP64 p.31-32, 1964 p.32): a CR and the control word `00001 0040 0000 00000` as 18 octal digits; a CR and the name as 5 hexads; a CR and the value as 9 hexads and a tag triad (4, no tag); then the checksum as 9 hexads, the ones'-complement sum of the left half, the right half and the tag.
    READ accepts only this form (1964 p.33).
15. **Register names.**
    The 1964 vocabulary (p.7) includes `I R S U X Z`, `T4`-`T7`, `B1`-`B6`, `PF`, `CC`, `SL` and `IL`, which "may not be used by the coder as private names".
    Declaring, assigning, labelling or passing one as a private name is an error citing p.7.
    AP1 names outside that vocabulary (`ML TL P2 TT FT`) get a trailing `.` in AP1.
    In AP2 lines register names keep their AP1 meaning and never become variables.
16. **`LET #NAME=+n`.**
    Five octal digits define an operation code, for AP2 lines; fewer define a fixed codeword address (1964 p.15-16: `#PROG=+247`, `#CDWD=+265`).
17. **Spaces on a data tape** are skipped; CR, tab and comma end a number (1964 p.31 names those three).
18. **After the entry program returns,** the reader at 20 halts with HTR at the first frame that does not start a control word (anything but feed, case shift or CR).
    Data left on the tape is not read.

### The planner's calls for 1967 GENIE

19. **`*` in ASCII is the same in both dialects.**
    1967 p.9 ignores spaces inside numbers and writes `3 *8`; ASCII source is our transliteration, so call 1 holds: the power point is `*` with no spaces (`3*8`), and `3 * 8` and `3 *8` are 24.
    The transcriptions are spelled so, and each `.md` records any respelling.
20. **`SL^k` shift.**
    1967 GENIE uses LUR, as 1967 p.99 prints it: for a constant k `CLA A; LUR @(15-k); ORU @77776`; for a variable k `CLA k; BUS @15,U->R; CLA A; LUR *R; ORU @77776`.
    1964 GENIE keeps LRS from POLY's listing (SP64 p.99).
21. **STEX.**
    `Spirel1968` uses the transcribed April 1966 STEX (`programs/spirel-154-stex.ap1`, AL p.56-61), loaded at \*154 and made \*135 on activation, as in 1964.
    It is not SP68's STEX: it messages REORGANIZATION under SL2 (SP68 p.78 says SL14), it is 213 octal words (SP68 p.101 lists 364 or 332), and in-place reuse and duplicate back-references (SP68 p.76-77) are not known to be in it.
    The run tape activates STEX explicitly, since SP68 p.24 and p.59 disagree about whether the first execute does.
22. **Data and expected results are ours.**
    The 1967 manual gives no data or output for its examples.
    Each driver's data is ours, and expected values come from Python computations in the tests, within the tolerance.
23. **ADAMS line 105, `CC=#NSHIFT if J=C`,** is kept as printed (1967 p.69, read at 5×): C is the external vector of Störmer coefficients.
    A relation between a scalar and a non-scalar is a shape mismatch.
    The compiler comments `line N: comparing unlike shapes: J is a scalar, C is a vector; the relation is FALSE` and compiles `=` as FALSE and `/=` as TRUE, since values of different shapes are never equal; `<`, `!<`, `<=` and `!<=` between shapes are errors.
    This follows the manual's rule that mismatches are commented and compiled (1967 p.29, p.96), and the evidence that the 1966 compiler accepted the line (the ADAMS listing continues to END, p.72-74).
    It gives the same run as the likeliest misprint, `J=0` (J counts from 1).
    The code is `CLA @Z`, then a test that always fails (NZE for `=`) or always succeeds (ZER for `/=`).
24. **SQR, SIN and COS conventions.**
    1967 GENIE calls them by name with LIB67's conventions: argument in T7, result in U and T7, and for SIN and COS the other function in R (LIB67 p.144, p.63).
    The 1964 numbered library's \*202 SQRT and \*230 SIN/COS keep theirs; in 1968 they do not share an address, only a name.
25. **Reader and stop in 1968.**
    20 is the CHECK codeword and 11-20 are traps in 1968 (SP68 p.14).
    The run-tape reader is a native at 21 and its stop (`HTR`) at 22, the two words SP68 p.13 marks "not used".
    A program run from the tape returns to 21 through PF.
26. **CHECK (\*20)** is the codeword of a one-word stand-in that halts with `GENIE: CHECK not implemented` if called.
27. **SAVE and UNSAVE in 1968** use a fixed 12-octal-word frame (SP68 p.89-90): B6+0 … B6+8 hold PF, B5, B4, B3, B2, B1, T6, T5, T4 when selected (unselected slots are skipped, not written), and B6+9 holds (R).
    UNSAVE restores, decrements B6 by 12 octal, clears the T-flags, and returns through P2.
    SAVE halts with `GENIE: SAVE: the B6-list (*112) is full` when the frame would pass the block's end; nothing in SP68 says what SPIREL did.
28. **ST and VT** are 400-octal-word blocks under \*113 and \*122 (SP68 p.13), with (\*117) the index of the last entry in use (STPNT).
    Library names are appended like any name, not placed at negative indices (SP68 p.43 and LIB67 p.20 describe EDIT's compressed form, which no test can observe).
    ST words hold the name only, as in 1964.
29. **The 1967 library** is installed before any user program: each stand-in is a one-word native block entered in VT by name, with the `*` codeword (LIB67 p.3, p.20).
    The library constants LINCT and PAGCT (LIB67 p.16) are VT scalars, 0 at start (LIB67 p.79).
30. **←INOU.**
    Entered by `TRA *←INOU`, (B1) is the operation: 0 DPUNCH, 1 READ, 2 PRINT, 3 PUNCH, 4 DATA, 5 INPUT, 6 OUTPUT, 7 DISPLAY, 10 ACCEPT (LIB67 p.164; EXAMPLE3's DATA sets `SB1 @4`, 1967 p.70).
    The parameter words are call 8's.
    DATA of a declared matrix uses (B1) = 14 octal, our extension, for the reason of call 8: the word has no room for a shape.
    INPUT and OUTPUT of a matrix use 15 and 16 octal for the same reason.
31. **1967 PRINT layout** (1967 p.39).
    Scalars are four to a line: each field `f"{name:<6}{format_number(w):<19}"`, fields joined by two spaces, the line right-stripped.
    A run of scalars is broken by a vector or matrix, which prints as in call 9 (name line, then five elements a line with the octal index, or `i,j` for a matrix, in front: p.39's "leading column index" is read as call 9's `i,j`, which contains it).
    Names print in AP1 spelling, as in call 9.
32. **Elementary-function errors in 1967** follow LIB67 p.4-5: the result is what the table gives (0 for SQR of a negative number, and so on), the run goes on, and the printer gets the line `ERROR IN NAME ARGUMENT x` (our text; ←ERPR's is lost).
33. **FORMAT storage** (1967 p.70, p.80): a header word whose OPN field is `0o100 ×` the number of argument-taking dummies and whose address is the number of text words, then the text in printer hexads, 9 to a word, blank-filled.
    Lower-case `a`-`f` are printer codes 12-17, which is why LIB67 p.139 can use them as dummy characters.
    EXAMPLE3's HEADER, IN and OUT headers are `00 00000 00 0000 00007`, `00 00500 00 0000 00010` and `00 00300 00 0000 00010`.
34. **Text lines.**
    `FORMAT`, `TITLE` or `REM` with nothing after it on its line takes the next source line as its text, verbatim from the margin, never as a label (1967 p.20, p.42, p.68 lines 11-12 and 27-34).
    The text line holds spaces, not tabs (a tab is an error), so columns are print positions.
35. **TITLE** compiles as a FORMAT of its text and a SCRIBE call with no arguments (1967 p.42: "like SCRIBE only with greater ease").
    A dummy character (`a`-`f`) in TITLE text is an error, since the text is literal.
36. **PAGE k** compiles to the printer order for k: 1 `SPA`, 2-6 `SP2`-`SP6`, 7 or no list `PAG` (1967 p.42; AL p.14-15).
    Several numbers give several orders, in order.
    The emulated printer decides what lines this shows.
37. **SET** compiles each item to `SLN @m` or `SLF @m` (`not`), m = 1 << (15−k), in order (1967 p.44); k is a number 1-15.
38. **A relation or predicate used as a value** is coded as a branch that leaves TRUE or FALSE in U (p.23's words); the manual shows no template.
    Our test leaves the difference of the two sides in U, so the loads come after the test: `IF(test)TRA` to `CLA TRUE`, else `CLA FALSE` and a `TRA` past it.
39. **The examples' bugs stay.**
    PFIT line 65 adds WGHTS<sub>i</sub> where × was surely meant (the back-translation confirms `FAD`, 1967 p.64 words 252-261).
    ADAMS as printed (lines 65-67 and 105-107) does not compute back differences, and does not integrate y'' = F.
    Each test's reference is a line-by-line replica of the program; see [The examples as printed](#the-examples-as-printed).
40. **Powers in 1967** call FXEXP (U base, R integer power) and FLEXP (U base, R float power) by name (LIB67 p.92, p.89).
    An integer base with an integer power gives an integer: 0 when |base| > 1 and the power is negative, 1 for base 1, ±1 for base −1 (1967 p.25).
    Constant integer powers 1-7 of a float are multiplied out, as in 1964 (1967 p.97).
41. **Fast parameters in 1967** are T4-T6, B3-B5 and Z.
    EXAMPLE3(Z)'s one-word prologue `PF RWT END` (1967 p.70 word 1) shows that a register parameter gets the fast frame; Z reads as zero.
42. **Register names in 1967.**
    B6, I, PF, R, S, U and X are legal private names (1967 p.8, p.48); in AP1 they are spelled with a trailing `.` (`I.`, `PF.`), as call 15 does for ML TL P2 TT FT, and so is a reference word's label.
    In AP2 lines they are registers.
    T7 as a GENIE name is an error citing 1967 p.47.
    Z is the zero register (`P=Z`, ADAMS line 111) and may not be assigned.
43. **Reference words before word 1.**
    1967 programs emit AP1 `REF` lines, so the k reference words sit at −(k−1) … 0 (AL p.38), allocated in order of first use, the first used at 0 (`77777`) (1967 p.59, p.70).
    Scalar externals have no `*` bit; non-scalars, programs and library routines have it.
    The `.oct` header gains ` prefix=K` (octal) only when K > 0, so 1964 files are unchanged.
    The 1968 loader makes the codeword with initial index −(k−1) and links the prefix as CHINDX does (SP68 p.7-8, p.34).
44. **Storage after END in 1967:** declared internals in declaration order, then other internals and constants in order of first use (PFIT `.N .M .H .J .I ←TW47`, 1967 p.59; ADAMS, p.73).
45. **One-line functions** may stand anywhere at the margin of a set, between programs, as EXAMPLE3's F does (1967 p.68 line 37), though p.15 says "before any `.=`".
46. **Function arguments.**
    A FUNCTION name in an argument list, not followed by `(`, is passed as a function: its `*` codeword address, as an external non-scalar is passed.
    p.17's extra parentheses, `(F1(F2))`, are accepted too.
    A function parameter is called `TSR *PF+(k-1)`.
47. **ARRAY.**
    An array's codeword has the a-bit, and its elements are codewords.
    VSPACE and MSPACE of an ARRAY make null elements; an element is set by a non-scalar store `A_J = expr` (the p.95 store template aimed at the element) and read as `A_J` (a non-scalar) or `(A_J)_K` (1967 p.26 rule 12).
    PRINT, DATA, PUNCH and READ of an ARRAY are errors (p.38 lists only standard vectors and matrices).
48. **INPUT and OUTPUT** enter the user's program named INPUT or OUTPUT by name once per item, with T7 as LIB67 p.95 (the manual's p.54.1) gives it: name in bits 1-30, shape in bits 34-36 (0 scalar, 2 vector, 4 matrix), address or codeword address in bits 40-54.
    A missing program halts with `GENIE: INPUT: no program named INPUT`.
49. **PRESCRIBE's heading** (LIB67 p.132-133) is three blank lines, a line with `PAGE n` right-aligned to position 108, the title lines, and a blank line.
    The date and time are left out: the emulator has no calendar clock (SP68's DATIME \*131 is not modelled).
    The page break itself is not recorded, as the printer does not record PAG.
50. **DATA at the end of the tape** stops the run with `GENIE: DATA: the data tape ended`, as in 1964.
    EXAMPLE3 loops until then, so its run ends so; the printed lines are kept.
51. **DPUNCH** punches what DATA reads back: each number then a CR; an integer `f"{n:+d}"`, a float `f"{x:+.13e}"` with `e` written `*`; a vector its length then its elements; a matrix its rows and columns, then the rows (1967 p.38, p.41).
52. **ACCEPT and DISPLAY** parse and compile to ←INOU calls (operations 10 and 7).
    Reached at run time, ←INOU halts with `GENIE: ACCEPT is not implemented (no typewriter input)` or `GENIE: DISPLAY is not implemented (no storage scope)`.
53. **AP2 literals in 1967.**
    An AP2 operand `+` followed by octal digit groups separated by single spaces is one octal number (1967 p.10).
    An operand that does not fit an address becomes an internal constant addressed directly (`LT7 +00000 3120 0000 00135` → `LT7 ←NUMB`, 1967 p.70 internal storage).
54. **At most 15 equations per command** (1967 p.76, on INVERT line 24); more is an error citing the page.
55. **`^-1` is respelled `^(-1)`** in PFIT line 67, by the spelling rule for an exponent of more than one token.
    Recorded in `1967-pfit.md`.
56. **1964 constructs in 1967.**
    `IL^k`, with IL not declared in the program, is `IL^k is 1964 GENIE`.
    A DATA number with an `e` exponent stops the run with `GENIE: DATA: the exponent e is 1964 GENIE (1967 p.38 writes *)`.
57. **The store template is inline** (`LDR-> 10,R->B2 / STO B1 / RPA,WTG B2`), as the 1966 listings have it (1967 p.62-64; ML p.106), not the later ←RSWP helpers (LIB67 p.157-160, July 1968).
58. **The entry program** gets T7 = 0 and PF = 21 under the run tape, as in 1964 (SP68 p.24 leaves T7 unstated).
59. **Library names this milestone does not implement** (the rest of the p.8 vocabulary: FFT, PLOT, RANDM, MEAN, …) parse as calls and are refused by analysis with `not implemented yet: NAME`; complex ones with ` (milestone 3)`.
60. **Singular matrices.**
    INV, DET, SOLN and MPOWE follow LIB67 p.96, p.80, p.148 and p.121, which each say what happens, so the fallback of the plan (a halt where the page is silent) is not needed.
    See [The runtime](#the-runtime) for what each does.
61. **The code generator is split by subclass with hooks:** a shared walk (`genie.codegen`) and a subclass per dialect, since the hooks need the emitter's state.
62. **FIX in 1967** rounds half away from zero, as in 1964, and for |x| ≥ 16383.5 prints the call-32 error line and gives the result LIB67 p.88 gives (0).
63. **The `-A^B` comment.**
    A 1967 compile of an unparenthesised `-A^B` adds the comment `line N: -A^B is -(A^B) in 1967 GENIE; 1964 GENIE read (-A)^B`.
    Comments are the compiler's own (1967 p.29), and this one catches the commonest silent change for a 1964 source compiled without `--era 1963`.

### Reading the source

Both dialects:

- A library or declared function followed by a single operand without parentheses is a call on that operand, as `SIN X2` on 1964 p.12.
- A name followed by `(` is a call only if it is a function: declared FUNCTION in the set, a one-line function, or in the library (1964 p.14).
  Otherwise it is implied multiplication, as NEWTN's `FN(GA-GO)` (1964 p.72).
- Declarations are read in one pass, as a one-pass compiler would read them: a function must be declared before the line that calls it.
- Several declaration words may share a statement (`INTEGER VECTOR A`), as the 1967 manual allows (1967 p.14); the 1964 notes are silent.

1964 GENIE:

- The vocabulary names `I R S U X Z` are refused wherever they appear as a GENIE name (1964 p.7): they are registers with no use in the language.
  The other register names keep the uses the manual gives them (T4-T7 and B3-B5, p.34; SL and IL, p.21; CC, p.27).
- `not` applies only to a Boolean operand (1964 p.23 rule 12, p.25), and binds tighter than `^`: `not A^B` is (not A)<sup>B</sup>.
- NEWTN's line 15 reads `FN = COEF_M+FN*GA`, one subscript: COEF is one vector of coefficients, and the loop is Horner's rule (1964 p.71-72; see `programs/genie/1964-newtn.md`).

1967 GENIE:

- `-A^B` is −(A<sup>B</sup>), and `not`, like unary minus, applies after exponentiation and subscription (1967 p.27 rules 14 and 16): `not SL^3` is not (SL<sup>3</sup>).
- Relations are values; a chained relation (`A<B<C`) is an error citing 1967 p.26.
- `GO TO L` and `GO TO A if P, B` are the jump `CC=#...`.
  In a conditional command, `, NAME =` is refused as "must stand alone" (1967 p.31).
- More than one word from the same declaration group (type, shape, mode) in one statement, such as `INTEGER BOOLEAN B`, is an error citing 1967 p.14.
  REAL, REALS, BOOLEAN and BOOLEANS are all accepted: p.13 allows "either singular or plural".
- INFER takes a type, a shape, or both, in either order.
- An empty parameter list is an error citing 1967 p.6.
- Labels, parameters and declared names are checked against the vocabulary of 1967 p.8, transcribed from the page image (179 names).
  Six-letter names there are stored as five (ACCEP, CATAK, DPUNC); p.8 prints `FLEX`, not FLEXP, and it is kept as printed.
- PAGE takes numbers 1-7 and SET takes `SL^k` with k a number 1-15.

### Analysis

1964 GENIE:

- An octal number's type is its word's: integer when the exponent field is +0 (BMO XI-5), floating point otherwise.
- `LET K=3` needs `INTEGER K` first, and `LET t=TRUE` needs `BOOLEAN t` (1964 p.15, "if the variable has first been appropriately declared").
  Otherwise the LET is refused, as is a floating point value for a name declared INTEGER or BOOLEAN.
- `LET ALPHA=BETA` is refused when ALPHA was declared: ALPHA stands for BETA "throughout the program" (p.16) and takes its type.
- A program may name its own codeword in `LET #NAME=+addr` (p.15).
- A compound EXECUTE (p.30) is coded as its equations, then the EXECUTE.
- A cycle among equations 2..n of a compound command codes the highest-numbered remaining equation first (p.19, "preference ... from right to left").
- Library arguments are checked for shape as p.14 types each position, except that ROW also takes a vector: NEWTN applies ROW to a vector (p.72), and ROW is the same routine as LENGTH (\*210, p.14 and p.54).
- CONTROL's arguments are not checked, since its `f` is any name (p.14); its 4th argument may be a label, as in the p.36 example.
- Subscripts must be integer scalars (p.22 rules 8-9).
  Their count is not checked against the shape: "any operand may be subscripted by as many as five integer operands" (p.22 rule 9; 1967 p.26 rule 12 says the same of any non-scalar), loaded into B1-B5 before the indirect address through the codeword.
  So `V_(2,1)` of a standard vector is element 2, and `M_2` of a matrix uses whatever B2 holds.
  They are not checked against the vector's length at run time.
- PUNCH and READ apply to externals and parameters only (p.32).
- A store between shapes (a scalar into a vector, say) is an error: p.83's comment and unconverted store are for unlike types, and p.20-23 give no store between shapes.
- DATA and READ into a LET constant are refused: a LET constant has no storage (p.15).
- Rearrangement (p.88-89) applies to numeric scalar strings only; a Boolean string, or one with a non-scalar term, keeps its order.
  An element with name or number subscripts counts as a simple variable, and a divisor never leads a ×/ string.
- B1-B5, SL and IL named as variables are integers; T4-T7 take the type of their first value, as internals do (p.34, p.83).

1967 GENIE (the module docstring of `genie.analyse` has them too):

- REAL is floating point, and ARRAY is a shape.
- **INFER.** Set-level INFERs apply in source order; an INFER inside a program updates the same state, so an INFER holds across the set's programs until it is respecified.
  A name first seen on the right takes the inferred type; internals stay scalar (1967 p.14, "all internal variables are scalars").
  An undeclared parameter takes the inferred type and shape at its first use on the right, or the right side's at its first store, and the defaults if it is never used.
- **LET.** `LET K=3` and `LET t=TRUE` need no declaration (1967 p.18).
  `LET #NAME=+addr` may also fix a declared external scalar (p.19, "every numbered scalar").
  A LET may name the registers T4-T6, B3-B5, CC and SL (p.19, p.47), not IL, which is not a 1967 register (p.8): `LET X=IL` makes X an alias of the private name IL.
- **Relations.** A relation is a Boolean value; Boolean operands of a relation are an error (p.26), and so is a relation between two non-scalars.
  A scalar against a non-scalar is call 23.
- **Booleans.** A Boolean never combines with a non-Boolean (p.97); a Boolean base needs an integer exponent, and `A^k` of any Boolean variable is a bit test, as `SL^k` is (p.25, p.99).
  Unary minus on a Boolean is allowed and stays Boolean (p.27 rule 16).
- **`IL^k`** is refused unless IL is declared (an external, a declaration in the program, or a parameter); an internal that is only assigned does not count (call 56).
  Declared, IL is a private name.
- **Shapes.** A non-scalar over a scalar is allowed (rule 6); a matrix to an integer power is a floating matrix (rule 10); vector × matrix and matrix × vector are vectors, vector × vector a scalar.
  Arithmetic on an ARRAY is an error.
- **ARRAY elements.** `A_J` of an ARRAY is a vector, or a matrix while `INFER MATRIX` holds (call 47); `(A_J)_K` is a scalar of A's type, and on a name that is not an ARRAY an error citing p.26.
  VSPACE and MSPACE accept an ARRAY as their first argument.
- **Library.** Arguments are checked by LIB67's shapes; errors cite LIB67 without a page.
  SCRIBE's last argument, and PRESCRIBE's F, must be a FORMAT statement's label; PRESCRIBE's N and LIMIT are integer scalars, and its title a FORMAT or a vector (p.41).
  SCRIBE's values are any expressions, not checked for shape.
- **Externals before any `.=`:** a set-level declaration after the first program header is an error citing p.14.
- **Recursion:** a program calls itself only if it is `.=RSEQ`; otherwise the call is an error citing p.16.
- **Function parameters:** a parameter declared FUNCTION is a function; a library name passed alone is accepted.
- **Registers.** Z may not be stored into (p.8, call 42); B6 and PF are private names.
- **I/O lists (p.38).** A label, a fast register or an ARRAY in a list is an error; a function in a list, which p.38 allows, is `not implemented yet: PRINT of a function (milestone 3)`.
  DPUNCH applies only to externals (p.41).
- **ERASE** takes vectors, matrices and arrays only (p.35).
- **Several elements** of one non-scalar may be stored in one command (p.28); only whole names must differ.
- **TITLE text** with a dummy character `a`-`f` is an error (call 35).

### Code generation

1964 GENIE:

- Integer arithmetic uses ADD, SUB, IMP and IDV (and BUS and VDI); the manual gives no integer templates.
  `LDR @Z` clears R before IDV and VDI.
- A float raised to a constant integer 1-7 is multiplied out (p.84; SP64 p.99); every other power calls \*215 or \*216.
- A program with no parameters gets the frame of one scalar parameter, without the store to `←T7ST`.
- A single parameter that is a fast register (T4-T6, B3-B5) is the "fast" case of p.77: uses of it in the program are the register.
  A call of a program whose parameter is fast is refused with "not implemented yet", since the notes do not show how a caller loads it.
  The refusal works only when the callee is compiled in the same file: `r1 genie` compiles each file on its own, so a call from another file passes its argument in T7 while the callee reads its register, and the result is wrong without a warning.
  The same holds in 1967.
- Calls push their arguments as SUBR words 47-50 and 56-61 do (p.80-81); `←Pn` are numbered through the program and never reused.
- Integer arguments of SIN ... COT and FIX are floated; other arguments are passed as they are (in 1967 too).
- A store into B1-B5 whose last order already uses its AUX is `CLA U,U->Bi`.
- The shift of `SL^k` is the listing's 45015 (LRS), from POLY's listing (SP64 p.99), where p.85 reads LUR.
- A constant k in `SL^k` or `IL^k` must be 1-15, since the bits of a short logical word "are numbered 1 to 15" (1964 p.21 rule 7); any other is an error.
  An integer expression of numbers, such as `SL^(10+6)`, is folded to its value for this check (division truncating toward zero); the code still computes it.
  A variable k is not checked when the program runs (our choice).
- A conditional EXECUTE is coded case by case, as a jump is.
- A conditional equation or a jump (`CC = ...`) with no default case skips the store when its last case fails; the SUBR and POLY listings always have a default (SUBR words 146-173, 1964 p.64-65; SP64 p.99 words 4-32).
- A relation is decided by testing the difference of its two sides.
  This is our own code: SUBR's listing tests with `IF(...)SKP` against the other side (words 15, 105, 153 and 162).
  1967 GENIE keeps it for jumps (`SUB`, then the test), not PFIT's `IF(ZER)SKP @Z`.
- The computed increment and final value of a FOR are kept in `←INCk` and `←FINk` after END, not inline in the code as p.86 has them.
- DATA of a declared matrix is a \*212 call of its own, with (B1) = 5: the parameter word has no room for a shape (call 8), so the compiler tells the I/O program.
  DATA makes the matrix anew, whether or not it was made before.

1967 GENIE (the module docstring of `genie.codegen67` has them too):

- **SETU folding.** A load of the integer 1, −1 or 0, or of 0.0, folds into the SETU of the store or add that follows (`I STO`, `I FAD->`, `I ADD`, `Z STO`), as PFIT's code has it (p.59 ←FORk, ←RPTk, SUMM), except where that order is a jump target.
  PFIT shows no unfolded form.
- **AP2 operands.** In an AP2 line a parameter's name stands for its word, `PF+k-1` (PFIT line 14, `XDATA`, is `PF` at p.61 word 30), so a scalar parameter's value is `*PF+k-1`; an external is its reference word.
  An SPF may carry the AUX that saves a call's result.
- **Boolean templates** follow 1967 p.98, with `*` as AND (p.98's ORU there is a misprint): `not A` and −A of an operand are `-I ORU -A`; of a value computed into U, `-U ORU -@d1`, the same or of −1 and −A; A/B is `-U SYD B`.
- **RSEQ** (1967 p.84-86): the private words are the internal scalars, a single scalar parameter, ←Pn, ←INCk and ←FINk, kept on the B6-list at PF+1 … PF+i in order of first use; parameters are at PF−p … PF−1.
  I/O of an RSEQ's private words is refused as not implemented yet, since a parameter word cannot address them.
- **Calls** go through the program's reference word, `TSR *REF`, for the library and for programs alike; only STEX, SAVE and UNSAVE keep their numbers.
  An external scalar is pushed `Z BAU+2 @*X,B6+1` (p.62-64).
  A single function argument is passed `CLA word,U->T7`.
- **ERASE** of each name is `CLA A,U->B1 / Z TSR @*135,U->B2 / SPF` (STEX with B2 = 0, p.95).
- **INFER inside a program** compiles no code.
- **Vector and matrix formulas.** A value is made in U\* and stored by p.95's template (call 57).
  A named one is copied by MCOPY; `+ - *` of two non-scalars are MADD, MSUB and MMPY, with B1 or B2 null for an operand computed into U\* (PFIT words 217-223); a scalar with a non-scalar is SMMPY or SMDIV with the scalar in U, a computed scalar kept in T4 … and brought back by the TSR's SETU (PFIT words 264-276).
  An integer non-scalar in a floating result is floated by MFLT (p.97).
- **Two formulas** (`(A+B)*(C+D)`): the manual says temporaries are on the B6-list (1967 p.29, p.94-95) but shows no code.
  The left operand is computed into U\* and saved to the word at (B6) by the p.95 store template without its free; the right is computed into U\*; the routine is called with the temporary as B1, so the left operand stays left (it matters for MSUB and MMPY); the temporary is then freed by STEX with B2 = 0.
  For MMPY of two vectors, U is pushed above the temporary while STEX runs.
  p.103's reordering of terms to save temporaries is not done: formulas are evaluated as written.
- **ARRAY marking** (call 47 does not say how VSPACE knows an ARRAY): before VSPACE or MSPACE of an ARRAY, the compiler ORs the a-bit into its codeword.
  A null codeword so marked is the word `matrices.ARRAY_MARK`, which the routine clears before calling STEX.
  The routines take the old codeword as an ARRAY's when it has the a-bit and also one of: it is that mark; it has no `*` bit (a vector of codewords); or its block's first word, the first row's codeword, has the a-bit (a matrix of codewords).
  A codeword without the a-bit is never an ARRAY's (`matrices._is_array`).
  The weakness: VSPAC or MSPAC reached from an AP2 line, or passed as a function argument, does not mark an ARRAY.
- **ARRAY elements.** `(A_J)_K` keeps element J's codeword address, with the `*` bit, in the private word `←ELMT`, and addresses K through it, the indices again from B1 (p.26 rule 12 says only "restarted with B1").
- **A matrix power** loads R with the power (`LDR`, or `LDR U` for a computed one), U with the codeword address, and calls MPOWE (PFIT words 271-273); an integer matrix is floated by MFLT first.
- **FORMAT** words stand where they are written, with no branch around them (1967 p.46; control must not reach them), as EXAMPLE3's HEADER, IN and OUT at 51, 61 and 72 (p.70).
  TITLE's FORMAT is kept after the storage under `←TLnn`.
- **SCRIBE and PRESCRIBE** push each argument (an expression through ←Pn), the FORMAT as `CLA+2 @F,B6+1`, and minus the count as one word, then `TSR *SCRIB` or `*PRESC` (EXAMPLE3's `SCRIBE(HEADER)` is three words, p.70; INVERT's BYE has 5 words before MESS, p.80).
- **I/O.** `SB1 @op`, `TRA *←INOU`, the parameter words and a null word.
  The I/O routine's reference word is taken before the names', which gives EXAMPLE3's reference words exactly as p.70 has them.
  I/O parameter words spell register names in AP1 (`R.`), and the runtime matches an external's parameter word to its reference word, which holds the Symbol Table name `R`, by that name plus `.`.

### The 1968 SPIREL layout

- The program codeword with k reference words: f is word 1, at F + k; the initial index i = −(k−1) in 12-bit ones' complement (k=0 gives 0001, k=1 7777, k=2 7776); n is k plus the code length (SP68 p.7-8; AL p.38).
  An index field of 0000 in a codeword without B-mods is read as zero, the same as 7777; `Spirel1968` never makes one.
- XCWD 1150 (append; SP68 p.33, "the old form is freed when the new form is complete"): the new block is taken through STEX with a scratch codeword, so the old block stays where it is; its back-reference is set to F, and when F's codeword has the a-bit, the back-references of the blocks its codewords label move with them; the old block alone is then freed with the a-bit and `*` cleared, so that its rows survive; F's codeword keeps its bits and index.
- XCWD 01yz and 02yz with STEX inactive use TAKE, and nothing is freed.
- The B6-list block is taken after the base stand-ins and the ST, VT and STEX blocks, not literally first; nothing depends on the order.
- The printer's code 75 is `←`: EXAMPLE3's reference word for ←INOU is `755055566440000000` (1967 p.70), and "ditto" prints `←←←←←` (1967 p.39).

### The runtime

1964 GENIE:

- The error messages are ours, except where a page is cited.
  SQR of a negative number stops the run; so do LOG of a number not positive, COT of a multiple of pi, and the other domain errors, with messages of our own.
- \*216 raises a zero base to a positive power as 0, and stops the run for a power of 0 or less.
  A negative base stops the run, as LOG would (p.55).
- FIX rounds to the nearest integer, halves away from zero.
- EVEN of a word that is not an integer stops the run.
- \*223 gives an integer result when every element of both vectors is an integer word.
- DATA's reader is in lower case at first, as SPIREL's decimal tapes begin (SP64 p.32); a case shift holds from one item to the next, as on a typed tape.
  An exponent may be written `e` or `*`.
  Ends (CR, tab, comma) before a number's first character are skipped.
- DATA of the integer `-0` stores +0.

1967 GENIE, the scalar routines (`genie.runtime67`):

- EXP below −170 gives 0 with no error line: LIB67 p.4's "and prints error message" is read as belonging to the > 170 clause (p.49: "If A < -170.0, EXP gives result = 0.", with no message).
  TANH beyond 170 gives ±1.0 with no message (p.4).
- GAMMA and LGAMM at 0, a pole, give 0 and the error line.
- SIN, COS and SINH with an argument in error leave R = 0.
- TAN's errors are |x| ≥ 2<sup>47</sup> or cos x = 0 (LIB67 p.151); COT's, sin x = 0 (LIB67 p.65), which for a float is only x = 0.
- A result too large or too small for a word, EVEN or ODD of a floating point number, and an FXEXP integer result of 2<sup>47</sup> or more stop the run, as in 1964: LIB67 does not say.
- FXEXP of 0 to a power of 0 or less gives 0 and the error line (p.92).
- INPUT and OUTPUT return to ←INOU through a resume word that `install67` takes; the state of a pending INPUT or OUTPUT list is kept by the stand-in.

The non-scalar routines (`genie.matrices`):

- Error lines are ours, in call 32's form: `ERROR IN NAME OPERAND` for a null operand, `ERROR IN NAME DIMENSIONS`, `ERROR IN SMDIV ARGUMENT +0` for a zero divisor, and `ERROR IN INV SINGULAR` (and MPOWE, SOLN).
- These stop the run (`GENIE: ...`), as LIB67 does not say what happens: a vector with a matrix in MADD or MSUB; COL, TRAN, INV, DET or MPOWE of a vector; MCOPY of an ARRAY; a floating VSPACE or MSPACE dimension or MPOWE power; a result too large or too small for a word (`runtime.result_word`, which every stand-in uses: the hardware's FMP gives 0 on underflow, but LIB67 is silent, so a stand-in stops on both, `GENIE: NAME: the result is too large` or `too small`); PUNCH or DPUNCH of a null vector or matrix; a matrix whose rows differ in length.
- MADD, MSUB and MMPY of differing dimensions work on the corresponding subset and print the DIMENSIONS line.
- MCOPY with (B1) = (B2) does nothing (SP68's duplicate codewords are not modelled).
- Integer SMDIV truncates toward zero, as the R1's IDV does.
- Operands are read before the result is made, and an operand other than U\* is never changed.
- "No result is given" (INV, MPOWE) leaves U\* null; "performs no operation" leaves U\* as it was.
  After a singular INV, T7 = 0.0; a singular DET is 0 with no error line, since p.80 lists none.
- Elimination is Gauss-Jordan with partial pivoting in Python floats, rounded to R1 words at the end.
  A pivot of at most 2<sup>-44</sup> × the largest element × the order counts as zero, so the matrix is singular; LIB67 gives no test.
- MPOWE with a negative power inverts, then multiplies |k| times; with a matrix that is not square it uses the square portion (power ≥ 0) or does nothing (power < 0), with the error line.
- SPIREL's monitoring of results with SL14 off (LIB67 p.103 and others) is not done; VSPACE and MSPACE's "fast space" with SL14 on is the same space.
- PUNCH and READ of a vector use `nnnnn 0240 0000 00000`, and of a matrix `nnnnn 0440 cccc 00000`, the columns in the 12-bit `irrr` field (SP68 p.20-21, p.60-62; p.21 names it R and does not explain its first triad); a CR is the spill before the data, as call 14 has it (SP68 p.61 says 25).

SCRIBE, PRESCRIBE and FORMAT (`genie.scribe`; LIB67 p.132-143):

- A dummy is a run of `a-f`, digits, `+`, `-` and `.` containing `a` (hexads), `b` (octal) or `d` (decimal); `fnf` is a position dummy; any other run is text, and the comma is not special.
- A number without a sign position loses its sign; decimals round half away from zero in the last digit; zero in the `e` form prints with a zero exponent; an exponent that overflows its field takes `X` (p.142); an integer part of 0 prints `0`; leading octal zeros are blanked, but the last digit is always printed.
- A hexad dummy of more than nine `a`s takes several words (LIB67 p.141); a code with no character prints `?`, and 25 is the blank.
- A line is 108 positions (p.142); what falls beyond is dropped.
- When values remain at the end of the format, it restarts on a new line; it stops at the first dummy with no value left, printing the partial line.
  A format with no argument dummy prints once.
- PRESCRIBE heads a page when LINCT is 0 (p.133: "Setting LINCTR = 0 forces a new page") or exceeds LIMIT (p.132); a title from a vector is the elements' hexads, 108 a line.
  Its count of arguments includes F, which p.132's list leaves out, since F is "exactly as for SCRIBE".
- SCRIBE writes straight into the printer's lines, as PRINT does; a line partly formed by AP2 print orders is not merged with it.

### Numeric behaviour

The stand-ins compute in Python floating point and store their results as R1 words, so results agree with exact arithmetic only within the R1's mantissa, which holds a value to about 2<sup>-40</sup> of it.
`2^3.0` goes through \*216 (FLEXP in 1967), by LOG and EXP, and prints `+7.999999999998e+00`, not 8.
The tests compare printed floats within a relative tolerance of 1e-11 (absolute 1e-14), and integers, Booleans and text exactly.
A printed float has thirteen significant digits, so 1e-11 of its value is 10 to 100 units in the last digit, depending on the leading digit: about ten times the R1's own precision.
PFIT's results add an absolute tolerance of 1e-11, since its residuals, near 0.02, are differences of values near 7 and carry errors of that size.
An expected file holds the digits the machine prints where they differ by more.

## Differences from the surviving code and the spec

- **POLY's prologue word.**
  POLY's March 1964 listing has `77764` in word 2 (SP64 p.99), B6-k-9 for k=2, as the OCR of 1964 p.77 reads.
  The compiler follows REMND and SUBR, B6-(k+10) (call 2), so its POLY has `77763`.
- **SUBR is 7 words longer.**
  The compiler codes relations as the difference of the two sides; SUBR's listing tests with `IF(...)SKP` against the other side.
  The compiled SUBR's END is word 217, where the listing's is 210.
- **`←INC` and `←FIN`** are stored after END, not inline as p.86 has them.
- **Storage order after the code.**
  Constants and internals come in order of first use, then one block of reference words (call 3).
  SUBR's symbol tables (1964 p.65-66) put LNG1, LNG2, DPROD, `.J` and ←P1 at 213-217 and the constant HALFP at 220, then REMND's reference word at 221 (p.66), among the constants: ←NUMB at 222 and 224, and ←ONEF at 223 (from the back-translation, p.68-70).
- **Reference words come after END in 1964,** as the 1964 listings show them (1964 p.62: INT's at 16).
  The design's sentence on the `.oct` file puts them before word 1, which is the 1967 and SP68 form, and 1967 programs have them so (call 43).
- **SMBLZ and CNTXT** halt if called, and SXREF is done by the loader; see [What runs as a stand-in](#what-runs-as-a-stand-in).
- **PFIT against its listing and back-translation** (1967 p.59-64; `programs/genie/1967-pfit-backtranslation.ap1`).
  Words 1-3, the END sequence, the eight reference words, the call targets, the store template after every `TSR @*135`, the storage after END (`.N .M .H .J .I ←TW47`) and the AP2 block are the listing's (`tests/genie_shape_test.py`).
  Three things differ:
  - END is word 315, where the listing's is 306: 7 words longer.
    One is in line 13's relation `j = 0`, which our code tests as the difference of the two sides (as in 1964, above) where the listing has `IF(ZER)SKP @Z`.
    Five are in the subscripted stores of lines 51 and 53: our code keeps the product on the B6-list while it reloads the subscripts, where the listing keeps it in R (`FMP T4,U->R`, then `R STO`), and line 51 moves its subscript through T6 where the listing loads it into B1 directly.
    One is in line 65, where the listing adds into SQSUM in memory with `FAD->` and our code adds and stores.
    So the sequence starts from LOOP on are 1 to 7 words later than page 59's, and the shape test compares them by their fields and the internal they address.
  - Line 27's `BNA` assembles to 21600 in our instruction set; the back-translator, whose table lacks BNA, printed `00204` for it (p.61).
  - Line 26 is read `←B4+B3+1, U→B3`, which compiles to the back-translation's word 42, `@B3+B4+1`, though both pages print the first `B` like a `3`.
    The printer drops left strokes in that column (on the same line ADD's second D prints `Ɔ`); the back-translator prints addresses in octal and last, after the B registers, so `?3+B4+1` is two registers and the address 1; and B4 + B3 + 1 − B2 is the address of the new row's codeword that lines 35-40 fill. Read as the constant 34, the codeword went outside XDATA's block and the run stopped at TRAN.
    `programs/genie/1967-pfit.md` gives the evidence.
- **ADAMS compiles 42 words longer than its listing:** END is word 421 octal, the listing's 347 (1967 p.72-74), 52 octal words apart.
  23 of them come before LOOP, in the VSPACE calls and the stores into B and C of lines 47-60; the rest are 1 to 3 words on each subscripted store.
  EXAMPLE3 and F compile to their listings' lengths and reference words (END 103 and 25, p.70-71).
  ADAMS's code is not compared word by word.
- **The STEX version** (call 21): the transcribed April 1966 STEX runs under the 1968 layout, not SP68's own, which is longer and messages under another light.
- **The store template is inline** (call 57), as the 1966 listings have it, not the ←RSWP helpers of LIB67's July 1968 pages.
- **TITLE and PAGE are not ←INOU operations.**
  The design lists them with ←INOU's (DATA, PRINT, PUNCH, DPUNCH, READ, TITLE, PAGE); LIB67 p.164 numbers ←INOU's operations and has neither.
  TITLE is "like SCRIBE only with greater ease" (1967 p.42), so it compiles as a FORMAT of its text and a SCRIBE call (call 35); a dummy character `a`-`f` in its text is an error.
  PAGE is the printer's own spacing order (call 36), as EXAMPLE3 spaces the printer with `PAG` and `SPA` in AP2 (1967 p.68 lines 13 and 25).

## The examples as printed

The manual's programs run as printed, bugs and all (call 39); the files in `programs/genie/` keep the printed text, and each `.md` records any respelling.

- **PFIT line 65** (1967 p.58) adds the weight where it surely meant to multiply: SQSUM sums WGHTS<sub>i</sub> + RESID<sub>i</sub><sup>2</sup>, not WGHTS<sub>i</sub> × RESID<sub>i</sub><sup>2</sup>.
  The back-translation confirms `FAD` (p.64, words 252-261).
  So PFIT's SQSUM, and SIGMA, which is scaled by it, are not the weighted figures; the coefficients are the weighted least-squares fit, which the tests check against the normal equations.
- **ADAMS lines 65-67 and 105-107** do not compute back differences (1967 p.69).
  Line 105, `CC=#NSHIFT if J=C`, compares the scalar J with the vector C of Störmer coefficients, which is never equal (call 23), so its jump is never taken and lines 106-110 always run.
  As printed, ADAMS does not integrate y'' = F: a Python replica of it diverges from an RK4 solution at the planner's trial data.
  It runs, and gives finite values for the data in `1967-example3.data`: X, Y and ZED after R + 1 = 51 steps of 0.01 in the first set.
  The test's reference is a line-by-line replica of ADAMS (`adams_reference` in `tests/genie_programs67_test.py`), and the printed fields agree with it exactly.
- **ADAMS line 107's last store,** W<sub>M+2</sub>, is one word past W's block of M + 1 words (subscripts are not checked, as in 1964).
  The program never reads it; in these runs W is the last block STEX has made, so the word is free storage (`programs/genie/1967-example3.md`).

## Differences between the dialects

Both dialects are implemented, 1967 GENIE without complex numbers, ACCEPT and DISPLAY.
These are the differences that matter (1964 notes against the 1967 manual):

- 1964 has integer, floating point and Boolean types.
  1967 adds complex numbers, REAL, ARRAY and INFER, function parameters, and RSEQ recursion.
- The accumulator codeword U\* is at 240 in 1964 and at 10 in 1967.
- The 1964 library is at fixed codewords \*200-\*231; 1967 loads named routines through the Symbol and Value Tables, from a much larger vocabulary.
- 1964 programs have their reference words after END; 1967 programs before word 1.
- 1964 I/O is DATA, PRINT, PUNCH and READ; alphabetic output is BCD and CONTROL.
  1967 adds INPUT, OUTPUT, DISPLAY, ACCEPT, DPUNCH, TITLE, PAGE, SET, FORMAT, SCRIBE and PRESCRIBE.
- 1964 PRINT puts one scalar on a line; 1967 puts four.
- DATA integers are below 2<sup>15</sup> in 1964 and 2<sup>14</sup> in 1967, and a 1967 exponent is written `*` only.
- Relations appear only in predicates in 1964; in 1967 they yield Booleans, and `GO TO` exists.
- 1964 has `IL^k` as well as `SL^k`; its `SL^k` shifts with LRS, 1967's with LUR.
- In 1964 `-A^B` is (-A)<sup>B</sup> (1964 p.22); in 1967 the minus applies after the power, and so does `not`.
- An integer to a negative power is 0 in 1964; in 1967 a base of 1 or −1 gives 1 or ±1.
- A domain error in a library function stops a 1964 run; in 1967 the routine prints an error line and the run goes on (LIB67 p.4-5).
- 1964 stores one element of a non-scalar per command; 1967 allows several.
- A single scalar parameter is kept in `←T7ST` in 1964 and under its own name in 1967.
- 1964 gives size limits for the 8K machine (1964 p.38).

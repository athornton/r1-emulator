# GENIE

GENIE was the R1's high-level language.
`r1 genie` compiles 1964 GENIE into AP1 assembly and octal, and runs the compiled programs on the emulator.
Page references are PDF pages:

- **1964 p.N** is `sources/102726212.pdf`, *Notes on the Genie compiler* (January 1964).
- **SP64 p.N** is `sources/102726214.pdf`, SPIREL and assembly (1964).
- **AL p.N** is `sources/102726215-05-04.pdf`, *Assembly Language* (1966).
- **BMO** is `sources/102726213.pdf`, *Basic Machine Operation* (1962).

Get them with `scripts/fetch_sources.sh`.

## What it is

The compiler here is a stand-in, written from the manuals.
The GENIE compiler's own listing (CHM 102726229) has not been scanned, so the original compiler cannot be transcribed and run as the SPIREL programs in `programs/` are.
The stand-in follows the 1964 notes and the compile listings that survive instead: REMND and SUBR (1964 p.62-65) and POLY (SP64 p.99).
Its code is written in the templates of the notes' appendix, "Genie coding conventions" (1964 p.76-89).

The compiled programs run under a stand-in for the 1964 "Genie SPIREL".
Its runtime routines are lost too, so the ones GENIE programs call are written in Python; see [What runs as a stand-in](#what-runs-as-a-stand-in).
STEX, the storage allocator, is the transcribed `programs/spirel-154-stex.ap1`.

## Dialects and eras

There were two GENIE dialects.
1964 GENIE is the language of the January 1964 notes, run under the 1964 Genie SPIREL on the 8K machine.
1967 GENIE is the language of the 1966-68 programming binder, run under the 1968 SPIREL.
`--era` chooses the dialect:

| `--era` | Dialect | Machine |
|---|---|---|
| 1961, 1962 | none: no description of a compiler survives; refused | |
| 1963 | 1964 GENIE | 8K |
| 1966, 1968, or no `--era` | 1967 GENIE | 24K |

1967 GENIE is being implemented: with those eras `r1 genie` compiles what it can and refuses the rest, saying `not implemented yet`, and `--run` runs it under the 1968 SPIREL with stand-ins for the 1967 library routines it uses, SCRIBE and PRESCRIBE among them.
The dialects are not blended.
A 1967 construct in a 1964 program, such as `GO TO`, `+/` or `FORMAT`, is an error that names the dialect it belongs to: `GO TO is 1967 GENIE`.

## Source spelling

GENIE was typed on a Flexowriter, with superscripts, subscripts and symbols that ASCII lacks.
Source files are ASCII, spelled as follows:

| Flexowriter | ASCII |
|---|---|
| superscript (power) A<sup>B</sup> | `A^B`, or `A^(expr)` for more than one token |
| subscripts A<sub>I,J</sub> | `A_(I,J)`; `A_I` for a single name or number |
| × | `*` (see below) |
| ≠ ≮ ≤ ≰ | `/=` `!<` `<=` `!<=` |
| lower-case letters and the `and if or not` operators | lower case, as typed |
| `#` (address, shown `←` in listings) | `#` |
| \|x\| | \|x\| |
| tab at line start | a tab or 4+ spaces; continuation is a line starting with 3 tabs or 12+ spaces |
| carriage return | newline |

Lower case stays significant: `ab` is a×b, while `AB` is one name (1964 p.6).
Every other character is as in the manual.

**`*` for ×.**
`*` is multiplication, except where it is the power point inside a number: directly after a numeral or `.`, and directly followed by a digit or `-digit`, with no spaces, as in `3*8` and `3.0*-8`.
Spaces may not appear within a number (1964 p.39), so `2 * 3` is 6, `2*3` is 2000.0, and `FN*GA` is FN×GA.

Two spellings catch the unwary:

- `w2*3` is w×2000.0: a lower-case name is a single letter (1964 p.6), so the `2*3` after it is a number with a power point.
- `A = B|C|` is refused (`cannot read '|' here`).
  A `|` after an operand always closes an absolute value, so it cannot open the implied product B×\|C\|.
  Write `A = B*|C|`.

**AP2 lines.**
A statement is an embedded AP2 line (1964 p.35) when it has no `=` outside parentheses and its first token is an operation code.
When its first token is a register, as in `T7 STO X`, the second token must be the operation code.
Operation codes are the AP1 and AP2 mnemonics, `IF(...)`, `+` followed by five octal digits, and names defined as operation codes by `LET #NAME=+nnnnn`.
Every other statement is GENIE.
In AP2 lines, register names keep their AP1 meaning.

**Several definition sets per file.**
A file may hold several definition sets, each between two `DEFINE` lines, followed by `LEAVE`.
`r1 genie` also takes several files.
The historical programs in `programs/genie/` stay exactly as written, and the drivers that run them are separate files.

## Compiling and running

`r1 genie FILE [FILE ...] --era 1963` compiles each file on its own and writes two files beside it: `FILE.ap1`, the generated AP1 assembly, and `FILE.oct`, the assembled programs.

```sh
r1 genie programs/genie/1964-poly.genie programs/genie/1964-poly-driver.genie \
    --era 1963 --run --data programs/genie/1964-poly.data
```

This writes `1964-poly.ap1`, `1964-poly.oct`, `1964-poly-driver.ap1` and `1964-poly-driver.oct` in `programs/genie/`.
(The transcribed compile listings there are named `*-listing.oct`, so nothing is overwritten.)
With `--run` it then runs the programs of every file, and prints the line printer's output:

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

The options are:

- `--run` runs the compiled programs and prints the printer lines on standard output.
- `--entry NAME` chooses the program to run.
  By default it is the last program, in the order the files are given, that takes at most one parameter, since the run tape gives its program one dummy parameter (1964 p.57); choosing by parameters is our choice.
  So `RUNPO(DUMMY)` runs whichever order the POLY files are given in, and a file whose only program is `POLY(P,Q)` is refused: `no program takes one parameter, as a run tape's program does (1964 p.57) (POLY): name one with --entry`.
  NAME is the program's AP1 spelling (`P.X`), as the run tape carries it, or its source spelling (`Px`), which is converted as `asm.ap2_name` does (our choice; the two cannot be confused, since a source name has no `.`).
  A name that is no compiled program's is refused before the run: `--entry arith: no program named arith (POLY, RUNPO)`.
- `--data PATH` gives the text for DATA (see below).
  A run that ends normally with some of that text unread (blank space aside) fails, with `PATH: the run ended before reading all of the data`: the wrong entry program, or one that reads fewer values than the data holds, would otherwise end quietly.
- `--steps N` limits the number of orders obeyed (5,000,000 by default).

The compiler's comments, such as those on stores between unlike types (1964 p.83), go to standard error.
An error in a file is reported as `FILE: line N: message`, and `r1 genie` exits with status 1.
`--run` with no programs to run (a file of definition sets with no programs) says `no programs to run`.
A run that does not end normally prints `halted: REASON DETAIL` on standard error and exits with status 1.
An error found by a runtime routine stops the run with a detail that starts `GENIE:`, such as `GENIE: DATA: the data tape ended`.
So does a load that would make more than 64 external names, the size of the Symbol Table (1964 p.38): `GENIE: loading P64: more than 64 external names (1964 p.38)`, before any program runs.

### The `.ap1` and `.oct` files

`FILE.ap1` holds each program's AP1 source, from its `NAME ORG` to its `END`, one after the other.
Each reassembles with `r1 asm` once the file is split at each `NAME ORG` line, as `genie.compiler.split_ap1` does: `r1 asm` of the whole file assembles only the first program, stopping at its END.

`FILE.oct` holds the assembled programs, each relocatable from word 1, in the listing format of `programs/*.oct` (see {doc}`/transcribing`).
Each program is preceded by a header line:

```text
# genie program NAME end=OOO fixed=OOO|- refs=FFF+NNN,...
```

The numbers are octal.
`end` is the address of the END sequence, `fixed` a codeword address given by `LET #NAME=+addr` (or `-`), and `refs` the blocks of reference words, first address and count (`refs=-` when there are none).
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

The programs are loaded by name, as SPIREL's symbolic load does, and linked through their reference words (1964 p.49-51).
The paper tape reader then holds a run tape (1964 p.57): a control word that activates STEX, and a control word that executes the entry program by name.
The entry program gets T7 = 0 as its one dummy parameter, so a program run from the run tape is written `NAME(DUMMY).=SEQ`.

The `--data` text follows the run tape on the same paper tape.
It is converted to Flexowriter frames (BMO Table 1) before the run, and DATA reads those frames from the emulated reader; the runtime never reads the text file.
A character with no Flexowriter code (`;`, say) is an error before the run starts.
Numbers on a data tape are as on 1964 p.31-32:

- A number ends at a carriage return, tab or comma; spaces are skipped.
- A number with `.` or an exponent (`e`, or `*`) is floating point; any other is an integer, which must be below 2<sup>15</sup> in size.
- A vector is its length n, then its n elements; a matrix is its numbers of rows and columns, then the rows.

With sense light 14 off, as it is at the start, DATA prints `DATA NAME` before each item it reads (1964 p.32).
Turn SL14 on in the program (an AP2 `SLN` line, say) to read silently.

## What runs as a stand-in

The routines below are Python, not R1 code.
`GenieSpirel1964.stand_in_names()` names each one, and the tests report them; every one is a stand-in for a routine that existed, whose code is lost.

"Returns through PF" means the routine was called by TSR; U\* is the accumulator codeword at 240.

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

Not here yet:

- The non-scalar routines of milestone 2: vector and matrix add and subtract (\*221, \*222), matrix products (the rest of \*223), INV, TRAN, \*231, and EVEN of a non-scalar.
- PUNCH and READ of vectors and matrices.
- Complex numbers, ACCEPT and DISPLAY (1967 GENIE).
- SPIREL's monitoring, other than the `DATA NAME` lines.

## Choices where the manuals are silent

Each choice is also recorded in the code that makes it, with its page.

### The planner's calls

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

### Reading the source

- A library or declared function followed by a single operand without parentheses is a call on that operand, as `SIN X2` on 1964 p.12.
- A name followed by `(` is a call only if it is a function: declared FUNCTION in the set, a one-line function, or in the library (1964 p.14).
  Otherwise it is implied multiplication, as NEWTN's `FN(GA-GO)` (1964 p.72).
- Declarations are read in one pass, as a one-pass compiler would read them: a function must be declared before the line that calls it.
- Several declaration words may share a statement (`INTEGER VECTOR A`), as the 1967 manual allows; the 1964 notes are silent.
- The vocabulary names `I R S U X Z` are refused wherever they appear as a GENIE name (1964 p.7): they are registers with no use in the language.
  The other register names keep the uses the manual gives them (T4-T7 and B3-B5, p.34; SL and IL, p.21; CC, p.27).
- `not` applies only to a Boolean operand (1964 p.23 rule 12, p.25).
- NEWTN's line 15 reads `FN = COEF_M+FN*GA`, one subscript: COEF is one vector of coefficients, and the loop is Horner's rule (1964 p.71-72; see `programs/genie/1964-newtn.md`).

### Analysis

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
  They are not checked against the vector's length at run time.
- PUNCH and READ apply to externals and parameters only (p.32).
- A store between shapes (a scalar into a vector, say) is an error: p.83's comment and unconverted store are for unlike types, and p.20-23 give no store between shapes.
- DATA and READ into a LET constant are refused: a LET constant has no storage (p.15).
- Rearrangement (p.88-89) applies to numeric scalar strings only; a Boolean string, or one with a non-scalar term, keeps its order.
  An element with name or number subscripts counts as a simple variable, and a divisor never leads a ×/ string.
- B1-B5, SL and IL named as variables are integers; T4-T7 take the type of their first value, as internals do (p.34, p.83).

### Code generation

- Integer arithmetic uses ADD, SUB, IMP and IDV (and BUS and VDI); the manual gives no integer templates.
  `LDR @Z` clears R before IDV and VDI.
- A float raised to a constant integer 1-7 is multiplied out (p.84; SP64 p.99); every other power calls \*215 or \*216.
- A program with no parameters gets the frame of one scalar parameter, without the store to `←T7ST`.
- A single parameter that is a fast register (T4-T6, B3-B5) is the "fast" case of p.77: uses of it in the program are the register.
  A call of a program whose parameter is fast is refused with "not implemented yet", since the notes do not show how a caller loads it.
  The refusal works only when the callee is compiled in the same file: `r1 genie` compiles each file on its own, so a call from another file passes its argument in T7 while the callee reads its register, and the result is wrong without a warning.
- Calls push their arguments as SUBR words 47-50 and 56-61 do (p.80-81); `←Pn` are numbered through the program and never reused.
- Integer arguments of SIN ... COT and FIX are floated; other arguments are passed as they are.
- A store into B1-B5 whose last order already uses its AUX is `CLA U,U->Bi`.
- The shift of `SL^k` is the listing's 45015 (LRS), from POLY's listing (SP64 p.99), where p.85 reads LUR.
- A constant k in `SL^k` or `IL^k` must be 1-15, since the bits of a short logical word "are numbered 1 to 15" (1964 p.21 rule 7); any other is an error.
  An integer expression of numbers, such as `SL^(10+6)`, is folded to its value for this check (division truncating toward zero); the code still computes it.
  A variable k is not checked when the program runs (our choice).
- A conditional EXECUTE is coded case by case, as a jump is.
- A conditional equation or a jump (`CC = ...`) with no default case skips the store when its last case fails; the SUBR and POLY listings always have a default (SUBR words 146-173, 1964 p.64-65; SP64 p.99 words 4-32).
- A relation is decided by testing the difference of its two sides.
  This is our own code: SUBR's listing tests with `IF(...)SKP` against the other side (words 15, 105, 153 and 162).
- The computed increment and final value of a FOR are kept in `←INCk` and `←FINk` after END, not inline in the code as p.86 has them.
- DATA of a declared matrix is a \*212 call of its own, with (B1) = 5: the parameter word has no room for a shape (call 8), so the compiler tells the I/O program.
  DATA makes the matrix anew, whether or not it was made before.

### The runtime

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

### Numeric behaviour

The stand-ins compute in Python floating point and store their results as R1 words, so results agree with exact arithmetic only within the R1's mantissa.
`2^3.0` goes through \*216, by LOG and EXP, and prints `+7.999999999998e+00`, not 8.
The tests compare printed floats within a relative tolerance of 1e-11 (absolute 1e-14), a few units in the last of the thirteen printed digits, and integers, Booleans and text exactly; an expected file holds the digits the machine prints where they differ by more.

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
- **Reference words come after END,** as the 1964 listings show them (1964 p.62: INT's at 16).
  The design's sentence on the `.oct` file puts them before word 1, which is the 1967 and SP68 form.
- **SMBLZ and CNTXT** halt if called, and SXREF is done by the loader; see [What runs as a stand-in](#what-runs-as-a-stand-in).
- **TITLE and PAGE are not ←INOU operations.**
  The design lists them with ←INOU's (DATA, PRINT, PUNCH, DPUNCH, READ, TITLE, PAGE); LIB67 p.164 numbers ←INOU's operations and has neither.
  TITLE is "like SCRIBE only with greater ease" (1967 p.42), so it compiles as a FORMAT of its text and a SCRIBE call (planner's call 35); a dummy character `a`-`f` in its text is an error.
  PAGE is the printer's own spacing order (planner's call 36), as EXAMPLE3 spaces the printer with `PAG` and `SPA` in AP2 (1967 p.68 lines 13 and 25).

## Differences from 1967 GENIE

1967 GENIE is being implemented.
These are the differences that matter (1964 notes against the 1967 manual):

- 1964 has integer, floating point and Boolean types.
  1967 adds complex numbers, REAL, ARRAY and INFER, function parameters, and RSEQ recursion.
- The accumulator codeword U\* is at 240 in 1964 and at 10 in 1967.
- The 1964 library is at fixed codewords \*200-\*231; 1967 loads named routines through the Symbol and Value Tables, from a much larger vocabulary.
- 1964 I/O is DATA, PRINT, PUNCH and READ; alphabetic output is BCD and CONTROL.
  1967 adds INPUT, OUTPUT, DISPLAY, ACCEPT, DPUNCH, TITLE, PAGE, SET, FORMAT, SCRIBE and PRESCRIBE.
- DATA integers are below 2<sup>15</sup> in 1964 and 2<sup>14</sup> in 1967.
- Relations appear only in predicates in 1964; in 1967 they yield Booleans, and `GO TO` exists.
- 1964 has `IL^k` as well as `SL^k`.
- In 1964 `-A^B` is (-A)<sup>B</sup> (1964 p.22); in 1967 the minus applies after the power.
- 1964 stores one element of a non-scalar per command; 1967 allows several.
- A single scalar parameter is kept in `←T7ST` in 1964 and under its own name in 1967.
- 1964 gives size limits for the 8K machine (1964 p.38).

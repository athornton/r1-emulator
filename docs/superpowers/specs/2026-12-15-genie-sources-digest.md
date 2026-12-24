# GENIE digest for an r1-emulator stand-in

Sources and page convention (PDF page numbers from the `=== PDF PAGE N ===` markers):

- **1967 p.N**: `sources/102726215-05-05.txt`, GENIE section of the Programming staff binder. Pages carry dates from Nov 1966 to July 1968, so this is really "1966-68 Genie".
- **1964 p.N**: `sources/102726212.txt`, *Notes on the Genie compiler*, January 1964. The epilogue is dated Apr/Oct 1963.
- **1961 p.N**: `102726217.txt` (Iliffe). **SP68 p.N**: `102726215-05-06` (SPIREL 1968). **AL p.N**: `102726215-05-04` (Assembly Language). **SP64 p.N**: `102726214`. **LIB p.N**: `102726230` (math library listings).

I re-read the source listings on 1967 p.57/68/69/77 and 1964 p.61/72 from the PDF images, using a scratch PDFKit renderer (`scratchpad/render.swift`), because the OCR of those pages is poor.

---

## 1. Language summary (1967 unless noted)

**Genie and AP2.** The language and the compiler are both called "Genie". AP2 assembly is "a subset of the Genie language", and the AP2 assembler is a subset of the compiler (1967 p.4).

### Program format (p.5-6)

The unit of compilation is a **definition set**:

```
DEFINE
   declarations of externals and non-scalar parameters; LET #name=+addr; one-line function defs
PROG1(PARAM1).=SEQ
   internal declarations, REM, LET, commands
END
PROG2(...).=SEQ ... END
   DEFINE
LEAVE
```

- **Starting the set.** Typing starts with `cr tab uc DEFINE`. The first DEFINE clears symbols left by a previous user.
- **Lines.** Every line begins with a case punch and ends with cr. `cr tab tab tab` continues a statement onto the next line.
- **Opening a program.** `.=SEQ` starts code generation. `.=RSEQ` makes the program recursive (1967 only). `.=ORG` makes a mostly-AP2 program with no automatic prologue (p.49).
- **END** at the margin, followed by cr, ends a program. The compiler emits output and backs the symbol table up to vocabulary plus the set's externals.
- **Second DEFINE** ends the set and prints the externals.
- **LEAVE cr cr** exits the compiler.
- **Parameters.** The parameter list must be non-empty. The top-level program gets a dummy parameter, e.g. `EXAMPLE3(Z).=SEQ` (p.11, p.68).

### Names (p.7-8)

- **Forms.** A name is either a single lower-case letter, or a run of upper-case letters followed by lower-case letters followed by digits: `A CAT Fn DDxy PQ29 Dog3`.
- **Implied multiplication.** Concatenation multiplies: `ab` means a×b, `M5ef` means M5×e×f, `w10` means w×10.
- **Retention.** Only 5 characters are kept, and an embedded lower-case letter counts as 2. The lister prints lower case as `.`+upper, so `m` prints as `.M` and `Man` as `M.AN`. In the listings `INTEGER .N, .M` is really `n, m`.
- **Reserved names.** The vocabulary (p.8, July 1968) has about 200 reserved names, all of which are library names or keywords:
  - library: SIN COS SQR EXP LOG LOG10 ATAN TAN COT ASIN ACOS SINH COSH TANH ASINH ACOSH ATANH GAMMA LGAMM, plus complex C-forms (CADD CMPY CDIV CEXP CLOG CSIN CSQR CDET CINV CSOLN …), matrix M-forms (MADD MSUB MMPY SMMPY SMDIV MPOWE MCOPY MFLT MCONJ MTAKE …), LENGT ROW COL DIAG DET INV TRAN SOLN FIX FLOAT EVEN ODD MOD REAL RE IM CONJ POLAR CARTN MAX MIN MEAN STNDV RANDM TIME ITIME FFT FFTC PLOT SCRIB PRESC VSPAC MSPAC CMSPA ERASE …;
  - registers: B1-B5 CC T4-T7 SL Z;
  - keywords: DATA TRUE FALSE LET FOR REPEAT …
- **AP2 meanings.** B6 I PF R S U X are legal Genie names but mean registers in AP2.
- **Lower-case operators.** `and if or not` are operators, punched in lower case.

### Numbers (p.9-10)

- **Integers.** An integer literal is a decimal string under 2^14.
- **Floating point.** A float has `.` or the power point `*`: `3.0*-8` is 3.0×10^-8. Up to 14 digits; exponent within ±70.
- **Octal.** `+` followed by up to 18 octal digits is a right-adjusted octal word.
- **Spaces** inside numbers are ignored.

### Types, shapes and modes (p.11-14, p.96-97)

- **Types:** integer, real (single-precision float), complex (Cartesian, a pair of reals), Boolean. **There is no double-precision type.** DBL appears only in generated code that moves complex pairs (p.95).
- **Shapes:** scalar, VECTOR, MATRIX, ARRAY (non-scalars whose elements are non-scalars).
- **Mode:** FUNCTION.
- **Declarations** may use singular or plural keywords and may be combined, e.g. `INTEGER VECTOR A,B`, `BOOLEAN MATRIX FUNCTION F` (p.13).
- **Inference.** A name first seen on the right is real scalar (or whatever `INFER type/shape` says). A name first seen on the left takes the type of the right-hand side (p.14, p.96). A type never changes once assigned. A left/right type mismatch gets a compiler comment, and the right-hand side is stored without conversion (p.29, p.96).

### Variables (p.11)

- **Internal** variables are scalars only, and labels count as internals. A non-recursive program stores them inside the program; a recursive one keeps them on the B6-list.
- **External** variables are named at run time in SPIREL's Symbol Table (ST, codeword *113), with their value or codeword in the Value Table (VT, *122). They must be declared in the set before any `.=`. All non-scalars are external.
- **Parameters** may be scalar or non-scalar. Non-scalar parameters must be declared before `.=`.

### Functions (p.15-17)

- **Implicit use** inside a formula: `Y=a+F(P)+b`. The function body sets `RESULT=expr` as its last executed command.
- **Explicit use**: `EXECUTE G(Q)`.
- **Arguments.** An argument that the function computes must be a plain name. Other arguments may be expressions.
- **One-line definition**: `f(x,y)=3ax+a^2y, a=2+x` (here `a` is an auxiliary equation).
- **Recursion** needs RSEQ:
  ```
  FACTL(k).=RSEQ ... m=FACTL(n-1) ... END
  ```
- **Function-valued parameters** are allowed in 1967. A lone function argument needs an extra pair of parentheses: `(F1(F2))`.
- **Declarations.** Every non-library function must be declared FUNCTION. Library programs need no declaration.

### Constants: LET (p.18-19)

LET defines compile-time constants:

- `LET PI=3.14159` is real, `LET K=3` integer, `LET CVAL=-3.2+/5.19` complex, `LET t=TRUE` Boolean, `LET MASK=+777777077` an octal word.
- `LET #TIME=+200` gives a fixed codeword address.
- `LET ALPHA=BETA` and `LET COUNT=B5` make aliases.
- Several may share one statement: `LET A=3, z=5.41*-6, #PROG=+127`.

A LET generates no code.

### Expressions (p.22-27)

**Precedence**, tightest first:

1. unary inflections
2. subscription
3. exponentiation
4. × and /
5. + and binary −
6. relations (= ≠ < ≮ ≤ ≰)
7. `and`, `or`, `not`

**Operand rules** (numbered 1-16 in the manual):

- Mixed int/real arithmetic floats the integer.
- `x+/y` builds a complex number from scalar or non-scalar parts.
- On Booleans, + − × / mean or, xor, and, eqv. TRUE is `+007777777777777777`, FALSE `+007777777777777776`.
- Non-scalar + − × follow the matrix rules: vector×vector gives the dot product, vector×matrix a vector.
- A scalar may multiply a non-scalar, and a non-scalar may be divided by a scalar.
- Exponentiation is typed with superscript shifts: `A sup B sub`. Integer^negative gives 0 when |base|>1.
- **Sense lights:** `SL^k` is TRUE if light k is on. A Boolean variable used this way is a 15-bit set of flags.
- Matrix^integer: a negative power gives the inverse.
- **Subscripts** are typed with subscript shifts, up to 5 integer subscripts loaded into B1..B5.
- **Two-level array references:** `(A_{J,K})_{L,M}` (rule 12).
- **Absolute value:** `|x|`.
- **Relations.** Relations yield Booleans. `ArBr'C` is not allowed; write `(ArB)×(Br'C)` instead.
- **No > or ≥.** There are no `>` or `≥` operators; ≰ and ≮ serve. The negated relations are typed as overstrikes, e.g. `= backspace /`.

### Arithmetic commands (p.28-29)

- **Compound commands.** `y=a+b, a=5c/d, b=6, c=b+4` is reordered so that later equations define subexpressions of the first. This one is coded as b, c, a, then y.
- **Distinct left sides.** All left sides in one command must differ. Several elements of one non-scalar are allowed in 1967.
- **Storing a non-scalar** frees the old storage of the left side first.

### Conditional commands (p.30-31)

- **Form:** `A=E1 if P1, E2 if P2, ..., En+1`, where the final default may be omitted. For example:
  ```
  K = 1.0 if B≤C, 2.0 if x<-12.9, 3.0
  ```
- **Predicates** combine with and/or, where and binds tighter. `EOV` and `NEO` test exponent overflow and turn the light off.
- **Standing alone.** A conditional cannot be part of a compound command.

### Transfer (p.32)

- **Jumps:** `CC=#LOOP`, or `GO TO LOOP` (1967). `#` means the address. END is an implicit label.
- **Conditional jumps:** `GO TO A1 if P1, ..., #An+1` (sic in the OCR).
- **In the listings** the source form is `CC=←MORE ,IF KMOD≰GMOD` (p.77). The lister prints `#` as `←` and `if` as `.IF`.

### Loops (p.33-34, code p.100-101)

- **Form:** `FOR P=A,B,C ... REPEAT`. P takes A+kB while P≤C (B>0) or P≥C (B<0).
- **Re-evaluation.** B and C are re-read each pass only if they are plain names. Expressions are evaluated once on entry.
- **Generated labels.** The compiler labels loops `←FORn`/`←RPTn`, with n = 1..9, a, b, … per program.
- **Jumps into loops** from outside are forbidden. Jumping to the FOR itself is allowed.
- **Index registers.** B3-B5 as loop parameters give cheaper code.

### Storage (p.35-36)

- **Creation:** `EXECUTE VSPACE(V,n)` and `EXECUTE MSPACE(M,r,c)` create non-scalars filled with zeros. Re-creating one erases the old copy. For a complex declared target, `MSPACE` is turned into `CMSPACE` (p.76).
- **Erasing:** `ERASE A,B,C` frees storage.
- **Pool.** The storage pool is the STEX domain, and STEX may move blocks.

### EXECUTE (p.37)

Arguments follow the parameter rules. EXECUTE has a conditional form:

```
EXECUTE A(P) if a<b+c, B(Q)
```

It also has a compound form:

```
EXECUTE SUM(x,y), x=2a/b, y=ab, b=4
```

### I/O (p.38-44)

The commands are DATA, PRINT, PUNCH, DPUNCH, READ, INPUT, OUTPUT, DISPLAY, ACCEPT, TITLE and PAGE. Argument lists are names only, with no elements or expressions.

- **DATA** reads hand-punched decimal numbers from paper tape. A number with `.` becomes real, without it integer. Numbers end with cr, tab or comma; exponents use `*`.
  - A vector is punched as `n, e1..en`; a matrix as `m, n` then the elements by rows.
  - With SL14 off, each item read prints `DATA NAME`.
- **PRINT** goes to the line printer:
  - scalars four per line, labelled by name;
  - vectors and matrices five per line, with the leading index in octal;
  - complex numbers as the real part, then the imaginary part labelled "ditto".
- **PUNCH and READ** apply only to externals. They write and read control words plus hexads with checksum, loadable by SPIREL.
- **DPUNCH** punches decimal for DATA.
- **DISPLAY** shows up to 8 lines on the console storage scope.
- **INPUT and OUTPUT** call user-supplied programs named INPUT and OUTPUT.
- **ACCEPT** reads from the typewriter:
  - Example: `ACCEPT A,B,C` with the input `-234.0, 8.34*4, .62023, T, +0142000000`.
  - `(n)` resizes an array.
  - A forward arrow leaves an item unchanged.
- **Formatted output:** `EXECUTE SCRIBE(A1..Ak,F)` and `EXECUTE PRESCRIBE(A1..Ak,F,N,NAME,LIMIT)` with FORMAT statements (p.41).
- **TITLE text** prints a literal line.
- **PAGE k** moves the paper: blank or 7 restores the page; 1..6 move by 1/66, 1/22, 1/11, 1/6, 1/3 or 1/2 page.
- **SET** sets sense lights: `SET not SL^5, SL^9, SL^1, not SL^15` (p.44). In 1964 the lights were set with AP2 `SLN +10000`.

### Data commands (p.45-46)

These are not executable; branch around BCD and NUMBERS.

- **BCD** stores printer text, 9 characters per word: `MESS1 BCD TEMPUS FUGIT`.
- **NUMBERS** places numbers in the program: `CONST NUMBERS 36.5, -2*8, 6, +774777`. These are real, real, integer and octal. Complex values are not allowed.
- **FORMAT** gives a dummy line for SCRIBE: `LINE FORMAT ddd ITERATIONS, CASE aa, K=bb, T=-d.ddde+d`. Lower-case letters and `. + −` with `d` form the fields, and everything else prints as text. The detailed rules are in the "library literature", which is not among our sources.

### Fast registers (p.47, p.102)

| Register | Use in Genie |
|---|---|
| T7 | Never use. |
| T4-T6 | Usable as scalar names within one command. They are clobbered between commands. |
| B3-B5 | Usable as integers. |
| B1, B2 | Only if you understand the coding conventions. |
| B6, PF | Forbidden. |

### Embedded AP2 (p.48-49; AL p.3-9)

- **Mixing.** AP2 lines may be interspersed freely with Genie commands. Unnamed operations go in as octal (`+45061 #15`), or a mnemonic is made with `LET #QSR=+45061`.
- **AP2 vs AP1.** In AP2:
  - numbers are decimal by default, and octal needs a leading `+`;
  - the immediate symbol is `#` (AP1 uses its own `a` symbol; the emulator writes `@`);
  - Class-1 octal suffixes are written `++n`;
  - Genie-style lower-case names are allowed, and 4 or 5 characters are kept;
  - there are no pseudo-orders.
- **An example from 1967 p.68.** It activates STEX and sets up the printer:
  ```
  PAG  #7 / SLN +10002 / LT7 +00000 3120 0000 00135 / TSR *+126
  ```
- **Caution (SP64 p.84).** One Genie command may expand into many orders, so relative jumps and skips belong only inside runs of AP2.

### Punctuation (p.50-51)

- Every tape starts with a cr and a case punch.
- Spaces are ignored except inside names.
- Backspace counts only inside negated relations.
- `sup sub` is not the same as nothing.
- The carriage up/down counter must be back at zero before each cr.
- `and/or/not/if` are lower case; every other keyword is upper case.
- Labels, program names, function definitions, END and LEAVE start at the margin. Program names may instead sit at the first tab.
- SEQ, END and DEFINE must be followed immediately by cr.

---

## 2. Compiling and running

### Compiler input

The compiler reads a Flexowriter paper tape, which can use case shifts, half-line superscript and subscript shifts, backspace and tab. That tape is first read into **PLACER** (1964 p.41-43):

- PLACER is a tape-image editor that lives on the MT system tape at block 101.01. Loading it runs *240 and halts at `(I): 00 HTR CC`.
- The operator chooses functions with sense lights:

| Sense light | PLACER function |
|---|---|
| SL1 | read |
| SL2 | edit (edit tape `i sp f sp n cr` replaces cr-lines i+1..f) |
| SL3 | punch |
| SL4 | list with carriage-return numbers |
| SL5 | check |
| SL6 | compile |
| SL7 | back-translate |

- **Compiling.** SL6 halts at `06 HTR CC`; then the operator puts the tape in the reader and presses CONTINUE.
- **Output.** At each END the compiler prints that program's output and punches the absolute tape. The final DEFINE prints the externals, and LEAVE returns to *240.
- **In 1967.** The manual just says "option #6 in the PLACER system" (p.52) and refers to "PLACER-TRANSLATE", a section that is **not in our sources**. SP68 adds a compile option, SL12: keep internal names, so SPIREL commands can then say `PR F!A` or `TR F FROM ←FOR2 TO ←RPT2` (SP68 p.~35).

### What the compiler produces

It produces machine code, not AP2 text: a relocatable program for symbolic loading by SPIREL.

- **1964 (p.49):** the tape has two sections. First comes the program in hexads without checksum, loaded by name. Then a control word plus a list loads the symbolic cross references (via SXREF *173, format `nnnnn 0000 rrrr fffff|sssss`, p.51).
- **1967 listing (p.59-61):** the reference words sit at negative relative addresses 77770..77777 before word 1, e.g. `SMMPY 77770 … LENGT 77777`. SP68 says that setting the initial index (control word `nnnnn 1160 0000 fffff`) on a block without B-mods "loads the cross references preceding word 1" (SP68 p.~34).
- **Each reference word** holds the 5-hexad name, plus the `*` bit for a non-scalar. Linking writes in the VT address.

### Listings (1967 p.52-53)

- **Errors** are reported by PLACER carriage-return number. The cr number of the line being compiled shows in FT.
- **The program listing** has four columns: symbolic location, relative octal location, the instruction split into fields with its tag, and the symbolic address. It is followed by:
  - "REFERENCE WORDS" and "INTERNAL STORAGE" (name, location, content);
  - "PARAMETERS AT PF+" (name and increment);
  - a per-program internal symbol table.
- **Symbol-table type digits** are type, then shape, then parameter:
  - type: 1 real, 2 integer, 4 Boolean, 5 complex;
  - shape (odd values mean function): 0/1 scalar, 2/3 vector, 4/5 matrix, 6/7 array;
  - parameter: 0 none, 1 non-scalar, 2 scalar.
- **"SUBROUTINES REFERENCED"** lists library items prefixed `GENIE,,,`, e.g. `GENIE... SMMPY`.
- **The 1964 listing** (p.62-66) also gives "PROGRAM SEQUENCE" lines and an external-symbol table per definition set.

### Error messages

Specific error messages are **not enumerated anywhere**. The only ones mentioned are the type-incompatibility comment (p.29, p.96) and the PLACER CHECK error print.

### Back-Translator (1964 p.44-46; SP64 p.84)

The back-translator is part of Genie PLACER (SL7) and turns absolute code back into an AP1 symbolic tape image.

- **It accepts** SPIREL relative tapes, SPIREL absolute tapes and self-loading tapes. The first word identifies the type.
- **It works in two phases.** First a flow analysis tags each word:
  - tag 0: data;
  - tag 1: referenced data;
  - tag 2: an instruction;
  - tag 3: a referenced instruction.

  Then it builds the AP1 image, with OCT for data words and labels only where words are referenced.
- **Options** are set at the `07 HTR`:
  - SL12: trust the existing tags;
  - SL13: read extra entry points (5-digit octal, one per cr) at a `13 HTR`;
  - SL14: punch the tagged program;
  - SL15: do not translate.
- **Known failure cases:** extra entry points, computed transfers, and use of X.
- **Sample output:** 1967 p.61-64 (PFIT); 1964 p.67-70 (REMND, SUBR).

### Running under SPIREL

**1964 (p.57-58):**

1. Load Genie SPIREL from MT block 101.03.
2. Read the programs.
3. Activate STEX with `00000-3120-0000-00135`.
4. Read data prefixed by control words.
5. Use a run tape `cr 00000-3100-0000-00000 cr PPPPP` (the program's 5-hexad name) followed by its data.
6. Start with a fetch from 21 or CONTINUE to 20.

**1968 (SP68 p.59, p.53):** load SPIREL (console `SP`), read the programs, activate STEX (or let the first execute do it), then run tape or console `EX name`.

**Debugging advice:**

- Run with SL14 off; that monitors every SPIREL and I/O operation.
- Dump ST-VT with `00000-0500-0000-00000`, or console PRSYM *151.
- Do not trace *136, *137 or *212: they return via P2 (1964 p.58, p.88).

---

## 3. Runtime model (1967 p.82-103; 1964 p.76-89)

### Prologue and epilogue (p.83-86)

- **Labels.** SEQ generates a `←BGIN` sequence, and END generates an END sequence. Each complex parameter counts as two parameters.
- **Non-recursive programs, parameter passing:**
  - A single parameter arrives in T7: the value of a scalar, or the `*`-codeword address of a non-scalar.
  - A single scalar is stored at the internal location named after it. In 1964 it went to `←T7ST`.
  - A single non-scalar is pushed on the B6-list.
- **Non-recursive programs, entry and exit:**
  - On entry the prologue saves all registers through `TRA *+136, U→R`.
  - If there are B6-list parameters, PF points at them and is kept in the address of END+1. AP2 code restores it with `SPF *END+1` after any TSR.
  - END does `TRA *+137` (UNSAVE), `SB6` to drop the parameters, then `T7 TRA PF`, which leaves the result in U.
- **Code fragments.** The OCR'd fragments include:
  ```
  ←BGIN  -Z TRA *+136,U→R / SPF B6-p-10 / PF RWT END+1
  END    TRA *+137 / SB6 (z) / T7 TRA PF
  ```
- **Recursive programs (p.84-86):**
  - Parameters sit at PF-p..PF-1, and the previous PF is stored after them.
  - The current PF goes into END+1. Private storage is at PF+1..PF+i, followed by 10 words of SAVE, then working space.
  - END restores the old PF from END+1 and backs B6 up by p+i+1.
- **Single fast parameter.** A single "fast" parameter (a register name) saves only PF.

### Results (p.87)

| Result type | Where it is left |
|---|---|
| Non-complex scalar | T7, which END moves to U |
| Complex scalar | CMPLX |
| Real non-scalar | the accumulator codeword at **+10** (U*) |
| Complex non-scalar | CSTAR |

`RESULT` is the name for this location. In 1964 the accumulator codeword was at **+240**.

### Addressing (p.88-89)

- **Externals** are reached through reference words: `*ES` for a scalar's value, `*ENS` for a non-scalar's codeword, with the value or codeword itself in VT.
- **Parameters** are reached through PF:
  - non-recursive programs: the p-th parameter's address is at (PF)+p-1;
  - recursive programs: it is at (PF)-p.

### Calls (p.91)

- **One argument:** T7.
- **Several arguments:** pushed on B6 as addresses, with `*`-codeword addresses for non-scalars.
- **Expression arguments** go into compiler names ←P1, ←P2, …, or ←Q1, … for complex values. A non-scalar ←Pn is freed after the call.
- **The call** itself is `TSR *PROG`, through PROG's reference word; PROG is an external.

### B6-list (p.90)

- **Working area.** In 1967 the B6-list is the SPIREL block *112, 200 octal words. In 1964 it was a fixed area from 17600.
- **Usage.** Push with `CLA+2 x, B6+1` or `STO B6,B6+1`; pop with `CLA B6-1,B6-1`.
- **Temporaries.** Non-scalar temporaries always live on the B6-list, with STEX back-references adjusted to match.

### Subscripts (p.93)

- **Loading.** Up to 5 subscripts are loaded into B1..Bn. Computed subscripts are evaluated left to right onto the B6-list, then loaded right to left.
- **Element access** is indirect through the codeword, whose B-mods select the element.
- **Standard forms.** A standard vector or matrix is loaded with STEX active, indexed by B1 (B1,B2), with initial index 1 (p.94).
- **Complex non-scalars** are two adjacent codewords: the real part (named), then the imaginary part ("ditto", printed `.....`).

### Non-scalar stores (p.94-95; 1964 p.83)

A store `A→B` generates this sequence:

```
z CLA A,U→B2 / TSR *MCOPY,U→B1 / SPF *END+1      ; copy unless A is U*
z CLA B,U→B1 / TSR *+135,U→B2 / SPF *END+1       ; free B via STEX
LDR +10,R→B2 / STO B1 / RPA,WTG B2               ; move U* codeword; fix back-reference
```

The library programs read a null codeword address as "the accumulator".

### Mixed types (p.97)

- **Floating an integer** costs two orders: `-LDU -A; FMP ←TW47`. In 1964 the first order was `+53100 -A`. The constant 2^47 is stored in the program.
- **Constant integers** are floated at compile time.
- **An integer power of 7 or less** is not floated (B1 is used).
- **Integer non-scalars** are floated by MFLT; in 1964, by *231.

### Booleans (p.98-99)

```
or   CLA A; ORU B
xor  CLA A; SYD B; ORU #+77776
SL^B CLA A; LUR 15-B; ORU #+77776
```

The 1967 OCR says "and = CLA A; ORU B", but 1964 p.84 says `CLA A; AND B`, which is surely right.

### Loops (p.100-101)

The general FOR code computes and stores the increment and final value, then tests the sign of the increment with `LT7 final; IF(POS)SKP …` pairs. REPEAT is `CLA incr; FAD→ param; TRA ←FORk+m`. There are condensed forms:

- a constant increment omits the sign test;
- an integer final value goes in the address field;
- a fast-register parameter uses `F FAD incr,U→F`;
- a B-register parameter with an increment of ±1 uses `TRA ←FORk+m, Bi±1`.

### Formula rearrangement (p.103)

- **Reordering.** Constants move left, and complex terms move left ordered by how many temporaries they need.
  *Erratum, 2026-12-23 (planner's call 111):* p.103's "complex terms" are compound subterms, not complex numbers.
- **Effect on results.** This changes the order of floating-point evaluation. To fix the order, the coder names each subterm.

### Fast-register use by the compiler (p.102)

- T7: single parameters and temporaries.
- T4-T6: temporaries and repeated operands.
- B1: ←Pn set-up, ~INOUT operation codes, and integer powers.
- B1-B5: subscripts.
- B1, B2: complex arithmetic and vector or matrix operations.
- B6: always the B6-list.
- PF: as above.

### Library and I/O runtime

**1964 "Genie SPIREL" (p.54-56)** has fixed codeword numbers:

| Codewords | Programs |
|---|---|
| 200-207 | SIN COS SQR EXP LOG ATAN TAN COT |
| 210 | LENGTH and ROW (the same routine) |
| 211 | COL |
| 212 | the I/O program: (B1) = 1 DATA, 2 PRINT, 3 PUNCH, 4 READ; a parameter list follows the TRA and ends with a null word |
| 213, 214 | VSPACE, MSPACE |
| 215 | int^int |
| 216 | float^float |
| 217 | FIX |
| 220 | copy |
| 221-223 | add, subtract, multiply |
| 224, 225 | INV, TRAN |
| 226 | scalar×non-scalar |
| 227 | EVEN |
| 230 | CONTROL(n,+WXYZ,r,f), which builds a control word for *126 |
| 231 | float a non-scalar |
| 172-174 | SMBLZ, SXREF, CNTXT |

- **Conventions:** B1 and B2 hold operand codeword addresses, the result goes to 240, and the first operand's storage is freed (p.56). Free addresses are 241-277, and the system is about 6000 octal words.
- **In 1967** these are named ST/VT items instead: SMMPY, MPOWE, MSUB, SOLN, MMPY, TRAN, VSPAC, LENGT, SCRIB, ←INOU (the I/O program), CADD, CMPY, CDIV, CMPLX, MOD, CMCPY, CMSPA, CROW, … (reference-word lists on p.59, 70, 73, 80). The library literature that documents their registers is **not in our sources**.

**Storage allocation:**

- STEX is SPIREL's allocator: *135 in SP68, with back-references and compaction (SP68 p.74-75).
- The STEX domain must be active before standard non-scalars are made.
- In 1964, TAKE was *135.

---

## 4. Coding examples: candidate test programs

None of these gives the expected run output; expected values would have to be computed independently in Python.

### 1967 Least Squares PFIT (p.55-64)

- **Signature:** `PFIT(XDATA,YDATA,WGHTS,COEFS,YCALC,RESID,SQSUM,SIGMA)`. It does a weighted polynomial least-squares fit using matrix algebra.
- **What it exercises:** an AP2 block that builds SPIREL control words (lines 14-40), nested FOR, TRAN, matrix products, SOLN, and `SIGMA^-1` for the inverse.
- **What survives:**
  - the source (p.57-58, clear in the image);
  - the compile listing with octal (p.59-60);
  - a full AP1 back-translation (p.61-64, about 230 words).

  This is the best sample of real generated code.
- **Same program in the library listing.** The four library variants PFIT/GFIT, with and without WGHTS, are in **LIB p.99-124**: source plus complete compile listings dated 1/11/66.

### 1967 Numerical integration (p.65-74)

- **Programs:**
  - EXAMPLE3(Z): the driver. It activates STEX in AP2, PAGE/HEADER, then loops with DATA X0,Y0,Z0,XE, `EXECUTE ADAMS(...)`, and SCRIBE with FORMATs.
  - `F(XX,YY,ZZ)=ZZ(SIN(TMP)+COS(TMP)+YY^2+2), TMP=XX+YY+ZZ`: a one-line function, placed **between** programs.
  - ADAMS(XX,YY,ZZ,EE): Adams extrapolation with starting iteration, using VSPACE vectors B, C and W and ERASE.
- **Run setup:** M=6 and H=0.01; the data come from tape, and none are given.
- **What survives:** source on p.68-69 (clear). p.70-74 give only sequence, reference and internal-storage tables, with octal for the first word of each sequence.

### 1967 Complex Matrix Inverse (p.75-81)

- **Signature:** `INVERT(B)`. It is a Gauss-Jordan inverse with pivoting on complex matrices.
- **What it exercises:**
  - `COMPLEX MATRIX`, `INTEGER VECTOR`, implicit `ROW(B)`, `MOD(A_{D,E})`;
  - `NEW_{C,C}=(1.+/0.)/A_{C,C}`;
  - `RESULT=A` and a SCRIBE error message.
- **What survives:** source on p.77-78; tables on p.79-81.

### 1964 Example I (p.59-70)

- **Programs:**
  - `SUBR(SCLR,V1,V2,SCNT,VPRIME)`: dot product, sec(), sense lights set with AP2 SLN/SLF, a sense-light test `SL^1`, and a conditional element assignment.
  - `REMND(A,B)=A/B-INT(A/B)`: a one-line function. INT must be supplied by the user, and its listing does not survive.
- **What survives:** source on p.61 (clear); compile listings with octal (p.62-66); back-translations (p.67-70).

### 1964 Example II (p.71-72)

- **Signature:** `NEWTN(COEF,GUESS)`. It refines polynomial roots by a secant/Newton variant over at most 20 iterations and writes POFR.
- **What survives:** source only, p.72 (clear).

### SPIREL/assembly 1964 POLY (SP64 p.97-100)

- **Signature:** `POLY(P,Q)` with AP2 SLF orders.
- **What survives:** source plus full compile listing with octal. This is a small, good first target.

### Snippets in the manual text

These are fragments, not full programs: FACTL (p.16), the SUM example (p.37), the ACCEPT example (p.43), and the BCD printing sequence (1964 p.36).

---

## 5. Differences between 1964 and 1967 that matter

### Types and declarations

- **1964 types:** integer, float and Boolean. Booleans became available in Oct 1963 (p.74).
- **1967 adds:**
  - complex numbers: `+/`, CMPLX, CSTAR, ditto pairs, ←Qn;
  - REAL as a synonym for SCALAR, the ARRAY shape, and INFER;
  - function parameters;
  - RSEQ recursion and `.=ORG`.

### Accumulator and library

- **Accumulator:** U* was codeword **240** in 1964 and **10** in 1967.
- **Library:** 1964 used fixed codewords 200-231 in Genie SPIREL. 1967 uses named items through ST/VT and has a much bigger vocabulary.
- **Conflict with the math library.** The 1964 Genie numbering clashes with the library numbering the emulator uses: Genie *202 is SQR (argument in T7, result in U), but library *202 is SQRT (argument and result in T6); Genie *230 is CONTROL, but library *230 is SIN/COS.

### I/O

- **1964 had only** DATA, PRINT (one scalar per line), PUNCH and READ.
- **1967 adds** INPUT, OUTPUT, DISPLAY, ACCEPT, DPUNCH, TITLE, PAGE, SET, FORMAT, SCRIBE and PRESCRIBE.
- **Alphabetic output** in 1964 was BCD plus `EXECUTE CONTROL(2,+4010,0,MESS1)`.
- **DATA limits:** the integer limit was 2^15 in 1964 and 2^14 in 1967. The exponent marker was `e` in 1964 and `*` in 1967.

### Expressions and commands

- **Relations:** in 1964 they appear only in predicates. In 1967 they are operators that yield Booleans, and `GO TO` exists.
- **Light registers:** 1964 allows `IL^k` on indicator lights; 1967 has only `SL`.
- **Unary minus:** in 1964, `-A^B` means `(-A)^B` (p.22). In 1967 negation happens after exponentiation and subscription.
- **Element stores:** 1964 allows only one element of a non-scalar per command; 1967 allows several.

### Generated code

- **Single scalar parameter:** stored at `←T7ST` in 1964, at its own name in 1967.
- **Prologue:** `SPF B6-k-9` in 1964, `SB6 B6-p-10` in 1967. The 1967 version may be an OCR misreading.
- **Boolean code** differs in detail.

### Limits and tooling

- **Size limits** appear only in 1964 (p.38), for 8K memory:
  - at most 300 octal words per command sequence and 1000 octal per program, with no checks;
  - 70 private symbols;
  - 64 ST names.
- **PLACER options** are documented only in 1964. 1967 defers to PLACER-TRANSLATE, which we do not have.

### Iliffe 1961: an earlier, different Genie

Iliffe's 1961 paper describes an earlier and much broader design. Shared roots with the later Genie are `.=SEQ … END`, `#A`, the `go to # A if P` style, codewords (p.25-26), and type inference.

- **Nested definition sets** with `Context A/B/G` statements (1961 p.18-19).
- **"Continuous evaluation"**: compile-time evaluation interleaved with code building (p.22-23).
- **Notation:** recurrence schemes, a Σ operator, postfix `for`, and the `dim V = n` declaration.
- **Implicit arrays** implemented by tag traps (p.26-27).

The 1964 language is the implemented subset. Use 1961 only as background.

---

## 6. Gap analysis against the emulator

### What exists

**CPU (`cpu.py`):**

- **ISA:** the full instruction set, era-aware (`--era`), with tags, sense, indicator and mode lights, and indirect B-mod addressing.
- **Devices:**
  - paper tape reader and punch, as 7-bit frames;
  - the line printer through the print matrix, with output in `Printer.lines` (`devices.py`);
  - typewriter **output** only (Class 6 op2=7);
  - magnetic tape.
- **Missing devices:** the storage scope is a no-op, and there is no typewriter input.

**Assembler (`asm.py`, `r1 asm`): AP1 only.**

- **Supported:** octal by default, `d` for decimal, `@` for immediate, ORG/END/EQU/BSS/BES/BCD/DEC/OCT/HDC/REF/MACRO, relocatable `CC+n` addressing, and a literal pool.
- **Missing:** FLX (the Flexowriter table does not survive), continuation lines, self-loading output, and **any AP2 dialect**.
- **Useful for Genie:** REF already builds 5-hexad cross-reference words with the `*` bit.

**SPIREL stand-in (`spirel.py`), 1964 layout:**

- **Provides:**
  - codewords from 200, blocks from 300, B6-list at 17600, STORAG at 100;
  - `codeword()`, plus `load`, `load_words`, `vector`, `block` and `call`, where `call` runs `TSR *n`;
  - Python stand-ins for *135 TAKE, *136 SAVE, *137 UNSAVE, *126 XCWD (vector creation only), *202, *204 and *230.
- **STEX** exists only as transcribed AP1 (`programs/spirel-154-stex.ap1`). The tests load it at *154; SP68 numbers it *135.
- **Missing:** a Symbol Table or Value Table, loading by name, cross-reference linking, a control-word reader or run tape, PRINT/PUNCH/CONVRT, the print-matrix setup (*116/*127), and the console command interpreter.

**Library programs (`programs/spirel-*`).** The transcribed numeric routines, each tested in `tests/library_test.py` against Python, with STEX tests:

- 213 root finder, 214 simultaneous root finder;
- 225 histogram and polynomial evaluation (peval);
- 226 sort, 227 merge;
- 236 2^x, 237 log2;
- Bessel functions 240-243;
- 270 PRF real root.

None of the Genie runtime routines survive (VSPACE, MMPY, SCRIBE, ←INOU, …). The library listings contain only Genie-*compiled* programs that call them.

**CLI (`cli.py`):** `asm`, `disasm`, `run` and `panel`. There is no SPIREL or Genie command.

### What a GENIE stand-in needs

1. **Source format.** A text encoding of the Flexowriter tape: superscript and subscript shifts (e.g. `A_{I,J}`, `X^{2}`), overstrike relations (≠ ≮ ≰, or ASCII spellings), `#`/`←`, case, `cr tab tab tab` continuation, and tab-column structure. AP2 lines are told apart by their columns (SETU at the first tab, OPN at the second), so tabs must be kept or emulated.
2. **Lexer.** Name rules with implicit multiplication, 5-character retention (lower case counts 2), numbers with the `*` power point and `+` octal, lower-case operators, and the vocabulary list.
3. **Parser and checker:**
   - definition sets, declarations and INFER, LET, REM, labels;
   - compound and conditional commands, FOR/REPEAT, GO TO/CC=, EXECUTE (plain, conditional, compound);
   - the I/O and data commands, SET, one-line functions, RSEQ and ORG;
   - type and shape inference and checking with the "unlike types" comment;
   - equation reordering for compound commands;
   - the optional commutative rearrangement, which only matters for bit-exact float agreement.
4. **Code generator** following §3: BGIN/END sequences (non-recursive and recursive), PF/END+1, B6 temporaries and parameters, ←Pn/←Qn, T4-T6 allocation, subscript loading into B1-B5, loop forms, Boolean and SL code, conditional and predicate code, U*/CSTAR protocols, and a constant pool (←NUMB, ←TW47). The simplest route is to generate AP1 text and reuse `asm.py`.
5. **AP2 dialect** for embedded lines. The differences are listed in §1: decimal by default, `+octal`, `#`, `++n`, Genie names, LET opcodes, no pseudo-orders. It could be a mode flag in `asm.py`.
6. **Output and loader:**
   - relocatable programs with reference words at negative indices, a program codeword named on the ST, and cross-reference linking;
   - the 1967 four-column listing, symbol tables and type digits, and errors by line number;
   - optionally a PUNCH-format tape for `r1 run` or the panel.
7. **SPIREL runtime additions:**
   - ST *113 and VT *122, with SMNAM, SXREF and CHINDX-style linking;
   - STEX at *135 with back-references (adapt the transcribed *154);
   - the USTAR codeword at 10 and the CSTAR and CMPLX cells;
   - a fuller XCWD: activate STEX (3120), execute by name (3100), and read and print;
   - SL14 monitoring lines.
8. **Library stand-ins** in Python via `native`, with Genie register conventions (argument in T7, result in U, codeword addresses in B1/B2, result codeword at +10, a null address meaning the accumulator):
   - elementary functions;
   - int and float powers;
   - LENGTH, ROW, COL, FIX, FLOAT, EVEN, ODD;
   - VSPACE, MSPACE, CMSPACE, ERASE;
   - MCOPY, MADD, MSUB, MMPY, SMMPY, SMDIV, MPOWE, TRAN, INV, DET, SOLN, MFLT;
   - complex scalar and matrix routines, MOD, CONJ;
   - ←INOU, which needs decimal conversion, the PRINT layout, DATA tape parsing and the PUNCH/READ hexad format;
   - SCRIBE, PRESCRIBE and the FORMAT interpreter;
   - TITLE and PAGE;
   - ACCEPT, which needs a typewriter input device;
   - DISPLAY, which needs a scope model or a text substitute.
9. **Numbering decision.** The emulator's numbered math library (CHM 102726230) clashes with the 1964 Genie SPIREL numbering. Targeting 1967 named loading avoids the clash.
10. **CLI and tests:**
    - `r1 genie FILE` to compile and list, and a way to run under the SPIREL stand-in, e.g. `r1 spirel`, with tape data and printer output;
    - tests built from §4, with Python-computed expected values;
    - comparison of generated code against the surviving 1964/1967/LIB octal listings, as a fidelity check rather than a requirement.

---

## 7. Hard or ambiguous parts

- **The compiler's own code.** The source listing (CHM 102726229) is unscanned. The parsing algorithm, the exact code templates and register allocation, the error texts, the size limits in 1967, and the PLACER-TRANSLATE options are all unknown. Matching generated octal word for word is unrealistic. The listings (1967 p.59-64, 1964 p.62-70, SP64 p.99, LIB p.104-124) let us check *style*: the prologue shape, reference-word layout and loop code.
- **Flexowriter details.** The code table does not survive, so the exact tape encoding of superscripts, subscripts, backspace overstrikes, the carriage counter and `#` is unknown. The lister's rendering (`←` for `#`, `.X` for lower case, `I` for `+` in 1964) can only be partly inferred.
- **AP2 vs Genie lines.** How the compiler told an AP2 line from a Genie command is never stated. The likely rule is that the second-tab column holds an OPN mnemonic, but `SLN +10002` and `-B2 ADD` lines (p.57) have SETU in column 1.
- **Unclear code tables.** The OCR is bad on p.84-86 (BGIN/END tables), p.95 (complex store), p.98-99 (Boolean code) and p.100 (loop code). The 1967 entry "and = ORU" contradicts 1964's "AND". The `SPF B6-k-9` vs `SB6 B6-p-10` difference is uncertain.
- **Undocumented library conventions.** The 1967 manual defers to "library literature", which we do not have, for SCRIBE/PRESCRIBE/FORMAT field rules, INPUT/OUTPUT, ←INOU and all the matrix and complex routines. Only the 1964 Genie SPIREL table (p.55-56) gives operand registers.
- **One-line functions.** p.15 says they come before any `.=`, but EXAMPLE3 puts F between programs (p.68). Do they also produce independent output? Do they need the FUNCTIONS declaration? In 1964, yes, it was declared.
- **Compound-command reordering.** The "first equation last, rest right to left" rule is under-specified for chains.
- **Formula rearrangement.** Commutative rearrangement changes float results, so outputs from a stand-in may differ in the last bits from 1960s runs. No run outputs survive to compare anyway.
- **Integer semantics.** Integers are fixed-point in the mantissa with exponent 0, floated by FMP with 2^47. Overflow, division and FIX rounding are unspecified. Integer^negative is defined differently in 1964 and 1967.
- **RSEQ and ARRAY.** Recursive B6-list layout details, ARRAY (two-level) codewords, and non-standard subscripting are only sketched.
- **Unsupported devices.** DISPLAY (scope), ACCEPT (typewriter input), and PUNCH/READ hexad-with-checksum formats depend on parts the emulator does not model or SPIREL details (RDCHK *156 and PUNCHK *157) that we lack.
- **Monitoring output.** The SL14 monitoring line formats ("DATA NAME", SPIREL monitoring) are only partly given.
- **OCR noise.** The OCR of the compile listings (p.59-64, 70-81) is very noisy. Any transcription for tests should come from the PDF images, as `docs/transcribing.md` prescribes. `pdftoppm` is not installed here; a PDFKit `swift` script works (see `scratchpad/render.swift`).

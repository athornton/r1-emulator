# Choices where the manuals are silent

Each choice is also recorded in the code that makes it, with its page.
Calls 1-18 were made for 1964 GENIE and still hold for it; calls 19-63 were made for 1967 GENIE.

## The planner's calls for 1964 GENIE

1. **`×` in ASCII is `*`,** except where `*` is the power point inside a number (1964 p.39); see [Source spelling](index.md#source-spelling).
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
5. **AP2 or GENIE:** see [Source spelling](index.md#source-spelling).
6. **Several files** and several definition sets per file: see [Source spelling](index.md#source-spelling).
7. **The multi-program `.oct`:** see [The `.ap1` and `.oct` files](index.md#the-ap1-and-oct-files).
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
    Only the run tape and the data go through the reader, which also reads the control words of SMBLZ's and CNTXT's tapes (milestone 4's call 121).
    The run-tape program gets T7 = 0 as its dummy parameter.
13. **Errors in the runtime** stop the run (`Halt.HANG`) with the detail `GENIE: <message>`.
14. **PUNCH and READ of a scalar** use SPIREL's tagged form (SP64 p.31-32, 1964 p.32): a CR and the control word `00001 0040 0000 00000` as 18 octal digits; a CR and the name as 5 hexads; a CR and the value as 9 hexads and a tag triad (1-3 for the word's tag, 4 for none; milestone 4's call 116); then the checksum as 9 hexads, the ones'-complement sum of the left half, the right half and the tag.
    READ accepts only this form (1964 p.33).
15. **Register names.**
    The 1964 vocabulary (p.7) includes `I R S U X Z`, `T4`-`T7`, `B1`-`B6`, `PF`, `CC`, `SL` and `IL`, which "may not be used by the coder as private names".
    Declaring, assigning, labelling or passing one as a private name is an error citing p.7.
    AP1 names outside that vocabulary (`ML TL P2 TT FT`) get a trailing `.` in AP1.
    In 1964 PRINT, DATA and PUNCH label them so (`TT.`); in 1967 they label them `TT` (1967 p.39; milestone 4's call 117, user's ruling 2026-12-23: 1967 only).
    In AP2 lines register names keep their AP1 meaning and never become variables.
16. **`LET #NAME=+n`.**
    Five octal digits define an operation code, for AP2 lines; fewer define a fixed codeword address (1964 p.15-16: `#PROG=+247`, `#CDWD=+265`).
    Exactly five digits count, so an address of 10000 or more is written with six (`+077777`); milestone 4's call 120 range-checks it.
    Five digits for a declared name get a compiler comment ([Settled after milestone 4](#settled-after-milestone-4)).
17. **Spaces on a data tape** are skipped; CR, tab and comma end a number (1964 p.31 names those three).
18. **After the entry program returns,** the reader at 20 halts with HTR at the first frame that does not start a control word (anything but feed, case shift or CR).
    Data left on the tape is not read.

## The planner's calls for 1967 GENIE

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
    A frame that ends exactly at the block's end is saved.
    UNSAVE halts with `GENIE: UNSAVE: the B6-list (*112) is empty` when there is no frame below B6.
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
    Each test's reference is a line-by-line replica of the program; see [The examples as printed](differences.md#the-examples-as-printed).
40. **Powers in 1967** call FXEXP (U base, R integer power) and FLEXP (U base, R float power) by name (LIB67 p.92, p.89).
    An integer base with an integer power gives an integer: 0 when |base| > 1 and the power is negative, 1 for base 1, ±1 for base −1 (1967 p.25).
    Constant integer powers 1-7 of a float are multiplied out, as in 1964 (1967 p.97), and so are an integer's, with IMP for FMP (1967 p.102, "B1 is used in raising an integer or a real floating point scalar to an integer power ≤ 7"; call 119).
    Such an integer product too large for a word keeps its low part, as any IMP does (the manuals are silent), where FXEXP stops the run.
41. **Fast parameters in 1967** are T4-T6, B3-B5 and Z.
    EXAMPLE3(Z)'s one-word prologue `PF RWT END` (1967 p.70 word 1) shows that a register parameter gets the fast frame; Z reads as zero.
42. **Register names in 1967.**
    B6, I, PF, R, S, U and X are legal private names (1967 p.8, p.48); in AP1 they are spelled with a trailing `.` (`I.`, `PF.`), as call 15 does for ML TL P2 TT FT, and so is a reference word's label.
    An I/O parameter word holds the name itself, `X`, so PRINT, DATA and PUNCH label it so (1967 p.39; milestone 4's call 117).
    In AP2 lines they are registers.
    T7 as a GENIE name is an error citing 1967 p.47.
    Z is the zero register (`P=Z`, ADAMS line 111) and may not be assigned.
    Z has no type in the manual: it reads 0, which is 0 of either type, so `K = Z` or `B4 = Z` stores it with no unlike-types comment.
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
    Anywhere else, as in `X = F + 1.0` or `X = (F)`, a function name needs arguments (1967 p.16: "To specify execution, a function must be followed by arguments").
    A library function may be passed too, `P(SIN)`: p.16 counts the library's among the functions, and LIB67 p.17 gives a library function of one scalar its argument in T7 and its result in U and T7, as a GENIE program takes and gives them.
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
    An integer DATA cannot read, 2<sup>14</sup> or more in size (1967 p.38), stops the run before anything is punched: `GENIE: DPUNCH: the integer 16384 is out of DATA's range (1967 p.38)`.
52. **ACCEPT and DISPLAY** parse and compile to ←INOU calls (operations 10 and 7).
    They are deferred until the emulator models the console typewriter and the storage scope, not refused for good.
    Reached at run time, ←INOU halts with `GENIE: not implemented yet: ACCEPT (needs the console typewriter model)` or `GENIE: not implemented yet: DISPLAY (needs the storage scope model)`, the wording of a deferred construct (`dialect.not_yet(..., needs=...)`).
    Amended: the console-devices project implements both (calls 128 and 129 below).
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
    Since milestone 3 every name of the vocabulary is implemented (calls 79-91, 110, 112).
60. **Singular matrices.**
    INV, DET, SOLN and MPOWE follow LIB67 p.96, p.80, p.148 and p.121, which each say what happens, so the fallback of the plan (a halt where the page is silent) is not needed.
    See [The runtime](notes.md#the-runtime) for what each does.
61. **The code generator is split by subclass with hooks:** a shared walk (`genie.codegen`) and a subclass per dialect, since the hooks need the emitter's state.
62. **FIX in 1967** rounds half away from zero, as in 1964, and for |x| ≥ 16383.5 prints the call-32 error line and gives the result LIB67 p.88 gives (0).
63. **The `-A^B` comment.**
    A 1967 compile of an unparenthesised `-A^B` adds the comment `line N: -A^B is -(A^B) in 1967 GENIE; 1964 GENIE read (-A)^B`.
    Comments are the compiler's own (1967 p.29), and this one catches the commonest silent change for a 1964 source compiled without `--era 1963`.

## The planner's calls for milestone 3

Calls 64-114 of the milestone-3 plan, with what the tasks found; the reconstructions among them have their rows in [Reconstructions](reconstructions.md).

64. **Only deferred refusals are meant to outlive the milestone.**
    `dialect.not_yet(line, construct, needs=what)` gives `not implemented yet: CONSTRUCT (needs WHAT)`, and a run-time halt the same text after `GENIE: `; it is for a construct whose sources exist but which waits for work outside GENIE, and `needs` and `milestone` are exclusive.
    There is no "not supported" form: a permanent refusal would be added when one is needed.
    Three refusals without `needs` remained after Task 20's triage, each waiting for a ruling: a store into SL or IL (`SL = 5`; an R1 store into the lights ORs them, BMO IX-6, so a plain store could not turn a light off), a 1964 scalar with subscripts (1964 p.22 rule 9 lets any operand be subscripted, "indirectly addressed", which needs a rule per kind of storage), and `LET #G=+n` of a complex external (where ditto's word goes).
    Amended (user's ruling, 2026-12-23): all three are implemented, and every `not_yet` but that guard passes `needs` (tests/genie_inventory_test.py); see [The user's rulings of 2026-12-23](#the-users-rulings-of-2026-12-23).
    `not implemented yet: Odd` stays as the guard on an unknown statement class, pinned by a milestone-1 test.
65. **ACCEPT and DISPLAY are deferred** to a future console-device project (user's ruling, 2026-12-20), not refused for good.
    Amended: the console-devices project implements both ([DISPLAY](#display-console-devices-call-128), [ACCEPT](#accept-console-devices-call-129)); nothing is deferred now ([Deferred](stand-ins.md#deferred)).
    They compile, as call 52 has them, and stop the run with `GENIE: not implemented yet: ACCEPT (needs the console typewriter model)` or `... DISPLAY (needs the storage scope model)`.
66. **EVEN of a non-scalar is not a 1964 construct**: 1964 p.14 gives EVEN an integer scalar, and analysis refuses EVEN of a vector citing p.14.
67. **1964 non-scalar errors stop the run** (call 13), with our messages in \*223's style: `*221: a null vector or matrix`, `*221: vectors of lengths 2 and 3`, `*221: a 2 by 2 matrix and a 2 by 3 matrix`, `*221: a vector and a matrix`, `*223: a 2 by 3 matrix times a 2 by 2 matrix`, `*223: a vector of length 3 times a 2 by 2 matrix`, `*223: a 2 by 2 matrix times a vector of length 3`, `INV of a singular matrix`, `INV of a 2 by 3 matrix`, `TRAN: a null matrix`; \*222 uses \*221's texts with its own number.
    LIB67's print-and-continue lines are 1967's and are not carried back.
68. **\*231 floats the non-scalar at (B1) in place,** a null B1 meaning U\* (1964 p.56, p.82).
    The compiler aims it only at U\*, a named integer operand being copied there first by \*220; it is generated only on paths milestone 2 refused, so 1964 output is as it was; floating elements are left as they are.
69. **An integer scalar times an integer non-scalar in 1964 is floating**, as milestone 1 compiled it and as p.55 calls \*226 "multiplication of floating point scalar and vector or matrix", against p.21 rule 4 ([Differences](differences.md)).
70. **The temporaries protocol is shared.** When both operands are computed, the left goes to the B6-list as milestone 2's `push_accumulator` and `pop_temporary` do (1967 p.95; 1964 p.24 and p.82 in words), our template in both dialects.
71. **1964 INV and TRAN.** The argument's `*` codeword address goes in T7 (1964 p.80) and the result is left in U\* (p.78); a formula argument is computed into U\* and passed as `@240`.
    INV's result is floating whatever A's type, TRAN keeps A's type.
    INV stops the run on a singular, non-square or null matrix, or a vector ("if A non-singular", p.14), with the singularity test of [`singular-stops`](reconstructions.md).
72. **Implicit-only names in 1964.** `EXECUTE` of the eight functions, LENGTH, ROW, COL, FIX, INV, TRAN or EVEN is the error `NAME may be used only implicitly (1964 p.14)`; 1967's execution types are LIB67's (call 79).
73. **READ makes what the tape holds** ([`read-shape`](reconstructions.md)), in both dialects: a vector's or matrix's tape replaces the variable whatever was declared; a scalar's tape into a vector or matrix, or the reverse, stops the run with `READ V: the tape holds a scalar` (or `a vector or matrix`).
74. **Non-scalar results of 1964 programs** are left in U\* (240), as RESULT of a non-scalar is (1964 p.78), and the caller takes them from there as from INV, on 1967's `into_accumulator` path.
    A 1967 real vector or matrix RESULT is left in U\* (+10) the same way (1967 p.87), declared or not (user's ruling, 2026-12-23: "Fix both now").
    `EXECUTE F(V)` of such a function calls it the same way and leaves the value in U\*, unstored (Task 20).
75. **Conditional non-scalar equations** (1967 p.30; 1964 p.25) use the scalar template of SUBR words 146-173: each case builds its value in U\* and jumps to one shared store, p.83's and p.95's template; with no default and every predicate false nothing is made or stored; a non-scalar target has no preload of T4-T6; an ARRAY element target stores through its element codeword.
76. **ARRAY elements in formulas.** Analysis records the element shape it used for each node (`ProgramInfo.element_shapes`), which code generation reads; the contents must match the INFER shape at run time, as call 47 assumes.
77. **Calls of fast-parameter programs** ([`fast-call`](reconstructions.md)) are ordinary one-argument calls, the value in T7, then `TSR`.
    Within one compile the argument must be the callee's own register, or anything for a `Z` parameter; otherwise `F's parameter is the fast register T4; pass T4 itself (1964 p.76)` (1967 p.83).
    The caller holds no preloaded T4-T6 or B3-B5 across the call, since a fast SEQ saves only PF; a fast RSEQ restores registers (1967 p.86).
78. **I/O lists.**
    - A fast parameter, or any fast register, is `VERB T4: fast registers may not be listed (1967 p.38)`, in 1964 citing 1964 p.76; since Task 20 a 1964 REGISTER name is refused the same way, where it compiled before to a parameter word with no address.
    - An RSEQ's private word is copied around the ←INOU call through a word `←IOn` after END ([`rseq-io-copy`](reconstructions.md)).
    - A function in PRINT, DATA, DPUNCH, INPUT or OUTPUT is an error citing 1967 p.39, p.38, p.41 and LIB67 p.95; PUNCH and READ of a function are implemented (user's ruling, 2026-12-20; [`function-punch`](reconstructions.md)); in 1964, `VERB of a function is not 1964 GENIE (1964 p.31)`.
    - RESULT in a list is `RESULT may appear only on the left hand side (1964 p.78)` (1967 p.87) (Task 20).
79. **LIB67's special routines** (MADD, MSUB, MMPY, MCOPY, MFLT, SMMPY, SMDIV, MPOWE, FXEXP, FLEX, and the complex ones, call 110) named by a program are `NAME is a library routine for special execution, not a function (LIB67 p.18)`; CALL is `CALL is the Magnetic Tape System's resident program (MT p.8), not a library function (LIB67 p.18)`.
80. **MAX and MIN** compare signed values and return the first index on a tie, counted from the vector's initial index, as an integer (LIB67 p.104, p.112).
81. **STNDV divides by n** ([`stndv-divisor`](reconstructions.md)): LIB67 p.150, rendered at 3×, gives no formula.
82. **QCONF** is the normalised Q(χ²|ν) of Abramowitz and Stegun 26.4.2, ν = length − 1 ([`qconf-normalised`](reconstructions.md)).
83. **RANDM's generator is ours** ([`randm-generator`](reconstructions.md)): x ← x · 5<sup>17</sup> mod 2<sup>47</sup> from the seed 1, the value x / 2<sup>47</sup>; an argument other than 0 restarts, `RANDM(Z)` continues (LIB67 p.135).
84. **MODUL's remainder takes A's sign** ([`modul-sign`](reconstructions.md)), as the R1's divide does; B = 0 stops the run.
85. **CRCOR** gives unnormalised sums over the lags of [`crcor-lags`](reconstructions.md); C ≡ Z gives the longest result, a C too large the error line and the longest.
86. **CONVL is a true convolution** ([`convl-direction`](reconstructions.md)), the filter reversed, as its VREV support implies, of length nB − nA + 1; A longer than B is `ERROR IN CONVL DIMENSIONS` and no operation.
87. **DIAG** uses cyclic Jacobi rotations ([`diag-order`](reconstructions.md)); a null C is 2<sup>−48</sup> × the smallest diagonal element; it takes a full symmetric matrix or TTAKE's upper triangular one.
88. **ORTHOG**'s rows are dependent when a residual's norm is at most 2<sup>−44</sup> × the row's ([`orthog-threshold`](reconstructions.md)): `ERROR IN ORTHO DEPENDENT` and no operation.
89. **Library error lines and integer operands.** The new routines print `ERROR IN NAME WHAT` through one helper, `matrices.error_line`; MEAN, STNDV, MAX, MIN, CHISQ, QCONF, CONVL, CRCOR and ORTHOG float an integer vector first, as INV does (1967 p.97).
90. **PLOT, and the printer model it assumes** (LIB67 p.129-130; user's ruling, 2026-12-20): a declared stand-in whose layout is ours ([`plot-layout`](reconstructions.md)) on our printer page ([`printer-page`](reconstructions.md)), 108 positions and 60 printed lines (`plot.PAGE_LINES`).
    PLOT(A,B) is one page, x = A across and y = B down, min at the left and max at the top; PLOT(Z,B) takes x = k; PLOT(A,Z) prints one line per index on as many pages as it takes.
    Each point is a `*` at the nearest position and line, a half going toward the left and the top; a constant vector is in the middle.
    p.129-130, rendered at 3×, show ruled sketches of the axes' directions, which a chain printer cannot make, so no axes are printed ([Notes](notes.md#the-runtime)).
    A non-vector or null operand is `ERROR IN PLOT OPERAND` and no operation.
91. **FFT, FFTC, RTRAN, FTRAN and ITRAN** (Task 19; `genie.transforms`).
    - FFT(A,B,C) (LIB67 p.85) transforms A in place: A′_j = (1/B) Σ_k A_k e^(∓i2πjk/N), element 1 ↔ k = 0, the minus sign when C is TRUE; a mixed-radix recursion, a prime length summed directly; any N ≥ 1, as p.85 sets no length.
      A null A is `ERROR IN FFT OPERAND` and no operation; B = 0 stops the run (call 13).
    - FFTC(A,B,C,D,E) (p.86-87): D TRUE is a transform (the minus sign); C multiplies (p.87: "C=1.0/length N" gives the inverse, FFTC's alone); E TRUE with an even length takes the real-symmetric path, FFT on N/2 packed values and RTRAN, else the whole transform.
      p.87's forbidden combinations (A and B real; A and B complex with E TRUE; A complex, B real, E FALSE), and a symmetric complex A with D TRUE, are `ERROR IN FFTC PARAMETERS` and no operation.
      A real or complex argument is told from its words on the B6-list ([`fftc-arguments`](reconstructions.md)); A and B may be one vector (p.86).
    - RTRAN(A,B,C) (p.138) is user-callable; its formula is [`rtran-formula`](reconstructions.md), the split step of a real FFT with M = N/2 and w = e<sup>∓i2π/N</sup>: X_k = ½(Z_k + conj Z_(M−k)) − ½i(Z_k − conj Z_(M−k))w<sup>k</sup>, k = 0 … M.
      The second term's sign is − for both signs of the exponent, the sign being carried by w; the plan's `∓` before it was wrong (Task 19's finding; the plan is amended).
      It needs N/2+1 ≥ 2 elements; fewer stops the run.
    - FTRAN(A,B,C,D,E,F) and ITRAN (p.91, p.98) integrate by the trapezoidal rule over A's equally spaced samples from C to B, at E, E+F, … up to and including D, with a slack of 10⁻⁹ of F for rounding ([`ftran-rules`](reconstructions.md)); FTRAN leaves a complex vector in CSTAR and ITRAN a real one in U\*.
      B − C ≤ 0 or D − E < 0 is `ERROR IN NAME LIMITS` and no operation, as is a null A with `OPERAND`; F not positive with D > E, or fewer than two samples, stops the run.
    - FFT, FFTC and RTRAN may be used only with EXECUTE (p.85-87, p.138: no result); their output argument must be a simple name (p.18), and their arguments are checked by type at compile time.
92. **`Z` as an argument** pushes the address of the Z register, 0, `CLA+2 @Z,B6+1`: LIB67 p.129's "actually zero on the B6-list", which a routine can test for null.
93. **Non-standard forms** ([`standard-forms-only`](reconstructions.md)).
    MINDEX and TTAKE make vectors and matrices whose initial index is not 1, and GENIE subscripting copes (1967 p.93).
    The standard form is indexed by B1, with a matrix's columns by B2 (1967 p.94).
    The other stand-ins, PRINT and PUNCH accept only standard forms, and otherwise stop the run with `GENIE: NAME: not a standard vector or matrix`; DIAG accepts TTAKE's form (call 87).
    Amended (user's ruling, 2026-12-22): LENGT and ROW accept any form (LIB67 p.99, p.137: "a vector", "a matrix"); COL refuses only a matrix whose rows differ in length (LIB67 p.59); MINDEX, MINSERT and MPATCH accept any form in the STEX domain (LIB67 p.113, p.114, p.119).
94. **MTAKE and ATAKE targets.**
    MTAKE's A is declared VECTOR (N = 1), MATRIX or ARRAY (any N ≤ 5); ATAKE's A is an ARRAY.
    The argument counts are checked against N when N is a constant, otherwise at run time.
    Amended (user's ruling, 2026-12-22): a MATRIX takes N ≥ 2, not only N = 2, so it may be made 3-D or higher; its elements are reached with N subscripts (1967 p.93, p.26 rule 12), and PRINT refuses it as not standard (call 93).
    The plan's example, `ARRAY C; MTAKE(C,2,3,4,3); C_(2,3,4)=5.0`, cannot work, as an ARRAY's elements are non-scalars (calls 47 and 76).
    CMTAKE and CATAKE (LIB67 p.58, p.34) are MTAKE and ATAKE on both halves, with one DIMENSIONS line for the pair; CCONTROL (p.39) is CONTROL on the real part, then the imaginary part (Task 19).
95. **Ditto linking.**
    A complex external is two Symbol and Value Table entries, the name, then ditto (`←←←←←`) at +1 (SP68 p.48); its reference words are the name's, then ditto's, the name's at the lower address (1967 p.80).
    The loader links a ditto reference word to the entry after the one the word before it links to, and makes a name followed by a ditto word a pair (`Spirel1968.define_pair`), so two complex externals in one program each reach their own ditto.
    A ditto word first in a program's prefix, or after another ditto word, is the load error `a ditto reference word with no name before it`; a name already in the Symbol Table without its ditto after it is the load error `NAME is in the Symbol Table without its ditto (SP68 p.48)`.
    A run reports either as `GENIE: loading PROGRAM: ...`, and READ of a function's block (`function-punch`) stops the run with `GENIE: READ NAME: ...`.
    CMPLX and CSTAR are installed as pairs (LIB67 p.16).
96. **Internal storage order stays call 44's.**
    INVERT's internal storage (1967 p.80) is in first-use order, against call 44, which the milestone-2 tests pin; INVERT's internal addresses are not compared, its reference words are (`test_invert_shape`).
97. **INVERT readings** (1967 p.77-78, read at 4x; `programs/genie/1967-invert.md`): line 61's `NEW_(C,F)` is `NEW_(C,E)`, lines 23 and 30's glyph is `<=`, and `1.0*-12` is kept.
98. **Complex scalar arithmetic** passes operands by the address of their real part, with the imaginary part at +1: in B1 and B2 for CADD, CSUB, CMPY and CDIV (LIB67 p.30, p.74, p.55, p.44); the base's in U's address part for CXEXP, CFEXP and CCEXP, with R the integer power, the floating power, or the complex power's address in its address part (LIB67 p.79, p.46, p.37).
    The result is in U (real part), R (imaginary part) and CMPLX.
    MOD's complex argument is two arguments on the B6-list, the addresses of the real and the imaginary part (LIB67 p.17-19: "Two words are used on the B6-list for each complex argument"), dropped; its real result is in U and T7.
    A zero base gives 0, with the error line `ERROR IN NAME ARGUMENT x`, x the base's real part as PRINT prints it, except for CXEXP to a positive power, which gives 0 alone (LIB67 p.79).
    A part of a result that no word holds stops the run (call 13); CXEXP takes a floating R at its mantissa, as FXEXP does.
    Code generation (Task 13):
    - A complex internal is two words after END, or two private words PF+i and PF+i+1 of an RSEQ (1967 p.85); a complex LET constant is two DEC words under its name, and any other complex constant a pair `←Kn` after END (`←K1`, `←K2`, ...).
    - A complex external has two reference words, its name's, then ditto's (`REF ←←←←←`, labelled with the name's label and a `.`), at +1; so has CMPLX.
      `CLA,DBL *G` and `STO,DBL *G` reach both parts, as a DBL order repeats for R "with the original F4 address + 1" (AL68 p.9), here ditto's reference word.
    - An element of a complex vector or matrix is reached the same way, through the name's and ditto's codewords with the same indices: one `CLA,DBL` or `STO,DBL`, not two stores; a stored value waits in a fresh `←Qn` while the indices are loaded.
    - An operand that is not a named scalar or a constant is put in a fresh pair `←Qn` (numbered as ←Pn are), or left in CMPLX when the code of the other operand calls no routine; an element operand always goes to `←Qn`.
    - A real or integer operand of a complex operation is made a pair with a zero imaginary part, a constant `←Kn` or a `←Qn`, and the complex routine called: 1967 p.25 rule 8 makes the result complex and LIB67 gives no mixed routine.
      A real value stored into a complex name is floated, then `LDR @Z` and the store (call 102).
    - A real base of a complex power is such a pair, with CCEXP.
99. **DATA, PUNCH and READ of complex values** ([`complex-data`](reconstructions.md); Task 16; `genie.complex67`).
    A complex item of a list is two parameter words, the item's own, then one named ditto (`←←←←←`) addressing the imaginary part: ditto's reference word for an external (`G.`), the next word for an internal or a LET constant (`Q+1`), the next parameter word for a parameter (`*PF+d1` after `*PF`, `PF+d3` after `PF+d2`; 1967 p.91), and the next word of a two-word `←IOn` for an RSEQ's private, both words copied around the call (`rseq-io-copy`).
    So every verb takes it as two items, each in its usual form: DATA reads two numbers, or two vector or matrix records, printing `DATA ←←←←←` before the second when SL14 is off; PUNCH punches two blocks, the second named ditto, and READ reads them back by name, so a list in another order stops at the name check; DPUNCH punches both halves as DATA reads them; INPUT and OUTPUT enter the user's program twice, the second time with ditto's name and the imaginary part's address in T7.
    1967 p.38 is silent for complex values; p.39-40 make PRINT "two items".
100. **PRINT of a complex value** prints the real part under its name and the imaginary part under ditto, as two items in call 31's layout: two fields for a scalar, `G     +1.500000000000e+00  ←←←←← -2.000000000000e+00`, and for a vector or matrix the real block under its name, then the imaginary block under ditto, each in call 9's layout.
101. **SCRIBE of a complex argument** fills two dummies, real then imaginary (1967 p.91: "each part is treated like a non-complex parameter"): its two words are pushed as a complex argument's are (call 106), and count as two in the count after F.
    A complex vector or matrix gives its real elements by rows, then its imaginary ones, as its two codewords are two arguments (our reading).
102. **Mixed stores** (1967 p.96).
    A real or integer value stored into a complex name gets p.96's comment, `equating unlike types: G is complex, right side is floating point`; it is made complex, with a zero imaginary part.
    A complex value stored into any other name is the error `X is floating point; a complex value cannot be stored in it (1967 p.96)`, since a two-word store over one word would overwrite the next word.
    A register is one word whatever its type, so `T4 = G` is the same error, and `LET G=T4` with G complex is an error; a complex function's RESULT is CMPLX (1967 p.87).
    The elements of FOR may not be complex: "All elements must be scalars, either integer or floating point" (1967 p.33).
103. **CDIV by zero** ([`cdiv-zero`](reconstructions.md)) stops the run with `GENIE: CDIV: division by zero`.
    LIB67 p.44 says "Errors: none", and call 13 covers what the manual does not.
104. **Unary minus of a complex value** is inline, `CLA -x` and `LDR -x+1`, x the operand of its real part: after an operation, CMPLX's, or a `←Qn` the value is stored in; CSUB is not called.
105. **`+/` and `-/` grammar** (1967 p.23).
    An operand of `+/` is a primary (a name, a number, an element, a call) or a parenthesised expression, or a minus and a number, as LET's `-3.2+/5.19` (1967 p.18).
    Any other operand, or `x+/y` as one term of a larger formula, is the error `x+/y in a larger formula must be in parentheses (1967 p.23)`; `x+/y` may stand alone as a whole right side or a whole argument.
    `-/` is `x+/(-y)` for scalars only, and the parser joins `-` directly followed by `/`.
    In LET, `[-]num +/ [-]num` and `-/` are constants, whose parts are integer or floating point numbers.
106. **Complex results.**
    `COMPLEX FUNCTION F` and `COMPLEX MATRIX FUNCTION F` are declarations: 1967 p.14 allows one word of each group, as "BOOLEAN MATRIX FUNCTION F is a legal statement", so INVERT's caller declares it so.
    A complex scalar RESULT is stored in CMPLX (`STO,DBL *CMPLX`; 1967 p.87); the END sequence's `T7 TRA PF` sets U, so the caller loads U and R from CMPLX after the call (Task 15).
    A complex non-scalar RESULT is left in CSTAR with no store: `RESULT = A` copies A there by CMCPY with B1 null (INVERT words 515-527), and a computed value is already there; the caller stores CSTAR by the p.95 template, or operates on it.
    A complex function's reference word is one word, its program's, with no ditto.
    A program with no declaration of its own name, as INVERT in its own set (p.77), takes RESULT's shape from its first store and is complex if that is, so `RESULT = A` of a complex matrix is CSTAR ("RESULT=scalar or non-scalar arithmetic expression", 1967 p.15; p.87 picks T7, CMPLX, +10 or CSTAR by the right side); a real or integer one stays floating point, as p.14 infers (Task 17).
    **Complex parameters and arguments** (Task 15; `genie.complex67`, `genie.complexns67`):
    - "Each complex parameter is counted as two parameters, the real part followed by the imaginary part" (1967 p.83): p counts words, so a single complex parameter has the multi-parameter frame (INVERT's, p.79), and a parameter after a complex one is two words further on (`F(X,K)`: K at PF+2).
    - A complex scalar parameter is reached through its two words, `CLA,DBL *PF+k` (a DBL order's second word is through PF+k+1, AL68 p.9); a complex vector or matrix parameter's words hold its two codeword addresses, as an external's two reference words do.
    - "Genie constructs two argument words on the B6-list for each complex argument" (p.80): a named complex vector or matrix, or a complex parameter, pushes its two words (`CLA+2 A,B6+1`, `CLA+2 A.,B6+1`); a named complex scalar its parts' addresses (`Z BAU+2 @*G,B6+1`, `Z BAU+2 @*G.,B6+1`); anything else is stored in a fresh pair `←Qn` (p.91), a constant too, so a program cannot change it, and the pair's two addresses pushed.
    - A computed complex vector or matrix argument is made in CSTAR and moved to a fresh pair `←Qn` by the template's second half, pushed as `*←Qn` and `*←Qn+1` with the `*` bit as a real one is (`B1 BNA+2 ←NUMk,B6+1`), and freed after the call by the template's two STEX calls (p.91: "A non-scalar at ←Pn is freed upon return"), for programs and for CLENG, CROW and CCOL alike.
    - A single complex argument is two words on the B6-list, not T7.
    - Within one compile, a complex argument for a parameter that is not complex, or the reverse, is the error `argument k of P: its parameter X is complex, and a complex value is two words (1967 p.91)` (or `is not complex`): either would shift every word after it, and the manuals give no conversion. A program compiled apart is not checked.
107. **INVERT's singular path** leaves CSTAR null: BYE prints MESS by SCRIBE (p.78 line 107) and goes to END with no RESULT.
    The plan expected the caller's `MI = INVERT(M)` to run CMCPY and print `ERROR IN CMCPY OPERAND` (LIB67 p.53), but p.95's complex store copies "A→CSTAR only if A≠CSTAR", and a function's result is in CSTAR (p.87), so no CMCPY runs (Task 17's finding).
    The template's second half moves CSTAR's two null codewords into MI, its RPAs through B2 = 0 leave word 0 as it was (0), and CSTAR is cleared: MI is null and the run goes on.
    PRINT MI prints its two names with no elements.
    No traceback and no `GENIE:` stop (Review Focus 5; `test_invert_singular`).
    Amended (user's ruling, 2026-12-23): the plan's call 107 is amended to this: INVERT on a singular matrix prints its SCRIBE line, no `ERROR IN CMCPY OPERAND` prints, the driver's MI ends up null, PRINT shows MI with no elements, and the run ends normally.
108. **INVERT's END** is `TRA @*137`, `SB6 @0`, `T7 TRA @PF` (p.80 words 553-555), as milestone 2's rule gives for a program whose one complex parameter counts as two (p.83): the words match p.80's octal.
    Amended (user's ruling, 2026-12-23): a called routine's reference word comes after its arguments' (1967 p.73, p.80; [Reference-word order of calls](notes.md#code-generation)), which gives p.80's 19 reference words exactly.
    The rule reorders the reference words in the AP1 of ADAMS (EXAMPLE3), the PFIT driver, demo-1967-control and demo-1967-scribe, with no change in their run output; this is accepted as a ruled AP1 change.
109. **The complex store template is inline,** 1967 p.95 as printed (Task 14): `CLA A,U->B2`, `Z TSR *CMCPY,U->B1` unless the value is already in CSTAR; `CLA,DBL B,R->B1`, `Z TSR *+135,U->B2`, `NOP Z,B1-1`, `Z TSR *+135,U->B2` to free both halves of B, with no `SPF *END+1` after the two STEX calls, as printed; then `CLA CSTAR,U->PF`, `CLA,DBL PF,U->B2`, `STO,DBL B1`, `B1 RPA B2,R->B2`, `NOP Z,B1+1`, `B1 RPA B2,R->Z`, `Z STO,DBL PF`, and `SPF *END+1` in a program that addresses through PF.
    Complex vectors and matrices (Task 14; `genie.complexns67`, `genie.complexes`):
    - A value is made in CSTAR: a named one by CMCPY; `R+/J` by CMCON of the real parts made by the real walk; `+ - *` of two non-scalars by CMADD, CMSUB and CMMPY with B1 or B2 null for the one in CSTAR; a scalar and a non-scalar by CSMMP or CSMDV, the scalar's real part's address in U; a real non-scalar, or a real formula, by MCMPL, floated first by MFLT if integer (1967 p.97).
    - The product of two complex vectors, or of a complex and a real one, is the complex scalar Σ A·conj(B) in CMPLX (LIB67 p.54), in a complex formula as a complex operation's result.
    - When both operands are computed, the left is kept on the B6-list as two codewords, CSTAR's codewords moved there by the template's second half (1967 p.94: "a word or pair of words on the B6-list are taken as codewords"), and freed after by the template's two STEX calls (call 70's protocol; our template).
    - A scalar operand of CSMMP or CSMDV is made first, and kept in a `←Qn` if the non-scalar's code may change CMPLX (our choice).
    - LENGTH, ROW, COL, VSPACE and MSPACE of a complex argument push it as two words, its reference word and ditto's (LIB67 p.17); CLENG, CROW and CCOL read the real part's codeword.
    - ERASE frees both halves as the template does.
    - CMADD, CMSUB and CMMPY use the parts of unlike dimensions that correspond, with `ERROR IN NAME DIMENSIONS`; CMCON's unlike operands are that line and no operation (LIB67 p.52); a missing operand is `ERROR IN NAME OPERAND` and no operation; CSMDV by zero is `ERROR IN CSMDV ARGUMENT x`, x the scalar's real part, and no operation.
    - MCMPL and CMCON free an operand in U\*, as the real routines use it up (call 10): LIB67 p.106 and p.52 say only that an operand which is not \*10 is kept, and a result in CSTAR makes no new U\* (our choice).
    - A complex ARRAY is two ARRAYs of one shape, the real parts' and ditto's ([`complex-array`](reconstructions.md); Task 19, which no call of the plan assigned; 1967 p.13 allows them): VSPACE, MSPACE, MTAKE and ATAKE of one are CVSPACE, CMSPACE, CMTAKE and CATAKE, which mark both codewords as ARRAYs; an element is read by copying its two codewords to a `←Qn` for CMCPY, and stored by freeing the two places through STEX and moving CSTAR's two codewords there, with no use of PF.
110. **Generic names switch by argument type in analysis** (LIB67 p.1-9).
    A complex argument switches LENGTH, ROW, COL, VSPACE, MSPACE, MTAKE, ATAKE, CONTROL, INV, TRAN, DET, SOLN and SQR … ATANH to their C-forms; a vector or matrix argument switches RE, IM, CONJ, POLAR, CARTN and ITIMES to their M-forms.
    Any complex argument switches the call, not only the first.
    A complex argument to another library routine is `NAME has no complex form (LIB67 p.8)`; SCRIBE and PRESCRIBE take any value.
    RE, IM, MOD, CONJ, POLAR, CARTN and ITIMES take a complex argument, being "functions of a single complex argument" (LIB67 p.3); a real argument is an error, and MOD has no matrix form.
    A C- or M-form the program names itself, such as CSQR, MRE or CINV, is typed as the generic name's switched call is (Task 18); CMTAKE and CATAKE as MTAKE's and ATAKE's are, with a complex first argument (Task 19).
    Every argument of a complex function must be complex, but for the dimensions of CVSPACE and CMSPACE, the scalars of CMTAKE and CATAKE, and CCONTROL's first three (its fourth, CNAME, is the complex one, LIB67 p.39): `SOLN(A,W)` of a complex A and a real W is the error `argument 2 of SOLN must be complex, as CSOLN's is (LIB67 p.72)`, as a real argument is one word where the routine reads two (LIB67 p.17), and the manuals give no conversion (our check).
    The complex special routines (CADD, CSUB, CMPY, CDIV, CXEXP, CFEXP, CCEXP, MCMPL, CMCPY, CMADD, CMSUB, CMMPY, CSMMP, CSMDV, CMCON; LIB67 p.3.1, p.4-6: "special") named by a program are call 79's error.
    RE and IM of a complex scalar are a load of its real or imaginary part, with no call; MOD pushes the addresses of its argument's two parts.
    Every other complex function is called as any library function is: each complex argument two words on the B6-list, the result in CMPLX for a complex scalar, in CSTAR for a complex vector or matrix, and in U\* for MRE's and MIM's (LIB67 p.17).
    Since Task 19 no construct waits for a later task of milestone 3; what the compiler cannot generate is refused with `not implemented yet: ...` and no milestone.
111. **p.103's "complex terms" are compound subterms,** not complex numbers; the rule is already in `rearrange`.
112. **The complex library** (Task 18; `genie.complexlib`).
    Every complex routine on 1967 p.8 is a stand-in; the transforms are call 91's, and CMTAKE, CATAKE and CCONTROL call 94's (Task 19).
    The special routines (CADD … CMCON) are entered in `library.SPECIAL_1967`, which call 79's error reads, not in the function vocabulary.
    - The elementary functions follow each page's limits and branches, which differ from the plan's call in two ways, where the pages are followed: beyond 170.0 (CEXP, CSNH, CCSH, CSIN, CCOS) or 85.0 (CTAN, CCOT, CTNH) the result is the one for the limit, with the error line, not 0 (LIB67 p.3-3.1, p.45, p.69, p.42, p.68, p.40, p.75, p.41, p.76), as EXP's is (p.4), and CEXP below -170.0 gives 0 with no line (p.45); and CSQR's and CLOG's results have an imaginary part ≥ 0 (p.73, p.50), not cmath's principal branch, so CSQR(3-/4) = -2+/1 and CLOG(0-/1) = 0+/(3π/2).
    - CLOG(0) is 0, CATN(±i) and CATNH(±1) are 0, each with the error line (p.50, p.35, p.36).
    - CASN, CATN, CASNH, CACSH and CATNH are cmath's principal values ([`complex-inverse-branches`](reconstructions.md)).
    - The error line is `ERROR IN NAME ARGUMENT x`, x the part the page's limit or condition is on: the real part for CEXP, CSNH, CCSH, CTNH, CLOG and CATNH, the imaginary part for CSIN, CCOS, CTAN, CCOT and CATN (our choice).
    - "Near singularity" of CTAN and CTNH (p.75, p.76) is a cosine or hyperbolic cosine of exactly 0, as TAN's test (p.151): never for a floating argument, but tested; then the result is the tangent of the real part, as printed, with the line.
      CCOT at a pole (a sine of 0: the argument 0) gives 0 and the line, as COT does (p.65); its page names no such error (our choice).
    - POLAR's angle is in [0, 2π), and POLAR of 0 is 0+/0 (p.131, p.120); CARTN and MCARTN take r+/θ (p.31, p.105).
    - CINV, CDET and CSOLN eliminate by Gauss-Jordan in complex numbers, pivoting by modulus ([`singular-stops`](reconstructions.md)); CINV of more columns than rows gives the left square's inverse and the systems' solutions (p.48), more rows than columns is `ERROR IN CINV DIMENSIONS` and no operation, and a singular matrix `ERROR IN CINV SINGULAR` and a null CSTAR; CDET of a matrix not square is 0 with `ERROR IN CDET DIMENSIONS`; CSOLN of improper dimensions or a singular matrix is its line and no operation, and takes a matrix B too, as p.72 allows "in assembly language coding".
    - CTRAN does not conjugate (p.77: B_i,j = A_j,i).
    - MRE and MIM copy the half's words into U\*, "on any double word non-scalar argument" (p.122, p.111).
    - A vector where CINV, CTRAN, CDET or CSOLN take a matrix stops the run, as for INV.
    - RE and IM are stand-ins too, for assembly coding (p.136, p.94), though GENIE code takes the part itself.
113. **Reconstructions are marked** (user's ruling, 2026-12-20): behaviour a program or its output could tell apart from the original's, where no source says what the original did, carries a `RECONSTRUCTION <id>:` marker in the code and a row in [Reconstructions](reconstructions.md); the inventory test checks the two against each other.
    Choices on edge cases the manuals do not cover are recorded here, not marked.
114. **A run says when it used reconstructed parts**: `r1 genie --run` ends with `r1 genie: this run used reconstructed parts: IDS (see docs/genie/reconstructions.md)` on standard error ([Compiling and running](index.md#options-and-messages)).

## Choices made in Task 20

Task 20 settled the refusals milestone 3 left as `not implemented yet`: those no program can reach became internal assertions, those the manuals forbid became errors citing the page, and the small ones the manuals allow were implemented.
The three that waited for a ruling are listed under call 64, and settled below.

- **An integer stored into a floating RESULT stays an integer word** (user's ruling, 2026-12-23: keep the manual's rule).
  `RESULT = N` in a floating function gets the comment `equating unlike types: RESULT is floating point, right side is integer` and stores N unfloated, as any unlike-type store keeps the right side's form (1964 p.83; 1967 p.96), RESULT being T7 (1964 p.78; 1967 p.87).
- **A fixed codeword or address** (`LET #V=+265`, 1964 p.15; 1967 p.18-19) works for a vector, a matrix and a 1967 scalar external: the reference word is a constant holding the name and the address, so I/O parameter words still carry the name ([`io-parameter-word`](reconstructions.md)).
  A 1967 fixed external scalar was linked by name before, not to its address: a silent miscompile, now fixed.
  A complex one has its imaginary part at n+1 (below).
- **`EXECUTE F(V)` of a vector or matrix function** leaves its value in U\* (call 74).
- **A fast B3-B5 parameter in a program that subscripts by three or more indices** is used, not refused: the subscript code disturbs it, as the manuals warn (1964 p.34; 1967 p.47).
- **RESULT may appear only on the left hand side** (1964 p.78; 1967 p.87): reading RESULT, subscripting it on either side, or listing it in an I/O list is that error.
  A scalar RESULT read in a formula compiled before (user's ruling, 2026-12-23, ends it): it read T7, which a call in the same formula replaces first, so `RESULT = RESULT + H(A)` added H's result to itself, a silent wrong answer.
- **A 1967 scalar with subscripts** is `AA is a scalar; subscripts select an element of a vector, matrix or array (1967 p.26)`, from rule 12.
  1964 p.22 rule 9 allows it ("any operand may be subscripted"), and the 1964 form is implemented (below).
- **CC is not a value**: `LET K = CC` and other reads of CC are `K is CC, which is set by CC = #label and is not a value (1964 p.27)` (1967 p.32).
- **A program has at most 35 FOR loops**, named ←FOR1 … ←FOR9 and ←FORa … ←FORz (1964 p.29; 1967 p.34 name them with digits and letters); a 36th is an error.

## The user's rulings of 2026-12-23

The three refusals left by Task 20 (call 64) are implemented as the user ruled.

- **A store into SL or IL sets the lights exactly** (user's ruling, 2026-12-23).
  `SL = X` leaves exactly the low 15 bits of X lit: `SLF @77777` (`ILF` for 1964 IL) turns every light off after the value is made, then `STO SL` ORs the value in (BMO IX-6, VII-13; [`light-store`](reconstructions.md)).
  The same store serves a name LET to SL, a conditional store, and SL or IL as a FOR parameter, whose increment is `CLA SL`, `FAD incr` and the store, since no AUX reaches the lights.
  `SL = 0` clears them; `SL = FALSE` stores FALSE's word, ...7776 (1964 p.20; 1967 p.98), unconverted as any unlike type is (1964 p.83; 1967 p.96), so lights 1-14 are left lit.
- **A 1964 scalar may be subscripted** (user's ruling, 2026-12-23), as 1964 p.22 rule 9 allows: `S_(i,j)` loads the indices into B1 … Bn by p.81's procedure, then addresses the element indirectly through S's word, which acts as a codeword ([`scalar-subscript-1964`](reconstructions.md)).
  An internal, a LET constant, the single stored parameter, T4-T7, SL and IL are reached as `*S`; an external, a parameter on the B6-list, a B register and a label's address are copied to ←SUB first, after the indices, so no call or index comes between the copy and its use.
  The element has S's type (p.22 rule 8), and no bound is checked, as neither page names one.
  A B register's 15 bits are an address with no B bits, so its subscripts do not move the element; a subscript load into B1 … B5 disturbs a register of those named, as 1964 p.34 warns for arrays.
  1967 GENIE still refuses a subscripted scalar (1967 p.26 rule 12).
- **`LET #G=+n` of a complex external puts its real part at n and its imaginary part, ditto's, at n+1** (user's ruling, 2026-12-23), as a double operand's name and ditto are consecutive (SP68 p.48) and a DBL order reaches the next word (AL68 p.9).
  The two reference words the loader would have linked are two constant words after END, labelled as the name's and ditto's are: the name, or ditto's name (1967 p.80), the `*` bit for a vector or matrix, and n or n+1, so I/O parameter words still carry the names.
  A complex vector or matrix has its two codewords at n and n+1.
  Nothing checks that n+1 is a word of storage, as nothing checks n.

## The planner's calls for milestone 4

Calls 115-121 of the milestone-4 plan cleared milestone 3's loose ends; the reconstructions among them have their rows in [Reconstructions](reconstructions.md).
These are the choices the tasks made where the pages are silent, and the user's rulings.

115. **CONTROL composes the whole control word** (1964 p.14; LIB67 p.61, CCONTROL p.39) and does SPIREL's print and punch forms ([`control-print-layout`, `control-punch-form`](reconstructions.md)).
    - LIB67 p.61's N = 1 for a scalar is the programmer's to keep, in both dialects (user's ruling, 2026-12-23): F is only an address, so a run cannot tell a scalar from a label (1964 p.36 gives a label N = 2), and `CONTROL(2,+4030,0,K)` prints K and the word after it, as SPIREL would.
    - 1964 has no LIB67 p.61 check (user's ruling, 2026-12-23: no blending of dialects): 1964 p.14 only composes the word and executes \*126, so a 1964 word goes to the stand-in as it is.
    - In 1964 x = 0 with N = 0 does nothing: there are no words, as SP64 p.17 gives N = 0 a meaning only for a block.
    - With SL14 off no block identifier is printed before a block ([`control-print-layout`](reconstructions.md)).
    - N = 0 with R not 0 on a block prints from the Rth word to the end of the block, as x = 1 takes a block (SP64 p.17; SP68 p.3-4, p.32).
    - A null codeword has no words, and prints or punches nothing.
    - A punch of part of an array, or of an array of another shape than a standard vector or matrix, and any form the stand-in does not do, stops the run as not done, as XCWD's stand-in does.
116. **READ takes tagged words; PUNCH writes them** (SP64 p.31-32; 1967 p.40).
    - A tag triad of 4 is no tag, and READ stores tag 0, clearing a tag the word held in memory (SP64 p.31: "no tag").
      SP64 p.32's decimal form, where G = 4 stores "without changing the tag", is not carried over to the hexad form.
    - A tag triad outside 1-4 is its own error (`tag triad N is not 1-4 (SP64 p.31)`), not a checksum failure.
    - A tagged word READ stores sets IL's tag light when an ordinary machine order reads it: the machine's behaviour, not GENIE's.
117. **A 1967 register-named variable prints by its name** (1967 p.39; user's ruling, 2026-12-23: 1967 only), see calls 15 and 42.
    The same holds for `TT ML TL P2 FT`: the parameter word holds `TT`, PRINT, DATA and PUNCH label it `TT`, and READ matches `TT`, while the reference word and the Symbol Table keep `TT.` (call 15).
    1964 keeps `TT.` throughout.
    The task also fixed an older bug: a 1967 external whose AP1 name ends in `.` was given ditto's reference word, and its load failed; ditto's reference words are now known by `Complex1967.ditto_refs` ([Notes](notes.md#code-generation)).
118. **A failed STEX allocation never writes past memory** (user's ruling, 2026-12-23).
    - The overrun was in the transcribed April 1966 STEX: REORG8's `PF ADD-> T4` leaves a block's back-reference one short after a move of more than 37777 words, which only a 24K domain allows; `GenieSpirel.call_stex` sets the back-reference itself ([`stex-1968`](reconstructions.md)).
    - In 1967 no room prints ERPR's message 2, `INSUFFICIENT SPACE IN MEMORY FOR READ`, or 3, `... FOR INSERT`, for XCWD's insert (SP68 p.70), and stops ([`stex-no-room`](reconstructions.md)).
      Creating a block of zeros counts as a read (y = 2, SP64 p.17), though SP68 p.8 calls it a control word "to take space"; MINSE's block, being made, gives message 2.
    - In 1964 no room stops naming SPIREL's read halt `41 00010 47 4001 XXXXX` (SP64 p.37; user's ruling, 2026-12-23); 1964 does not reach the insert halt.
119. **An integer to a constant power 1-7 is multiplied out in 1967** (1967 p.102; user's ruling), see call 40.
    A product too large for a word keeps its low 47 bits, as `M*M*M` written out does, where FXEXP stopped the run; that is kept, as the language has no overflow check to add (no extensions).
    1964 calls \*215 for it, as its manual's code generation (1964 p.84) and B1 list name only the float case ([Differences](differences.md)).
120. **`LET #G=+n` is range-checked** (user's ruling, 2026-12-23): n past 77777, or n+1 past it for a complex G, is a compile error naming the address (1964 p.15; 1967 p.18-19).
    - There is no lower bound, as no page gives one.
    - 77770-77777, the special registers' addresses, are accepted; a store there keeps the register's 15 bits, as the machine does.
    - An address past the era's memory but within 77777 compiles, and the run hangs where the machine stops on it.
    - Five octal digits are an operation code (call 16), so an address of 10000 or more needs six digits (`+077777`).
121. **SMBLZ and CNTXT are built from 1964 p.52-53** (user's ruling, 2026-12-23): see [below](#smblz-and-cntxt-milestone-4s-call-121).

## SMBLZ and CNTXT (milestone 4's call 121)

1964 p.52-53 describe the two utility programs; what the pages leave open about their tapes is reconstructed ([`smblz-tape`, `cntxt-tape`, `cntxt-kind`](reconstructions.md)).
These are choices on edge cases the pages do not reach:

- **SMBLZ stops the run** (`GENIE: SMBLZ: ...`) on a line it cannot read, a tape that ends inside a line, x other than 0 or 1, a digit of nnn that is not octal, or an x = 1 codeword that is null or labels no program, standard vector or matrix; 1964 p.53 names no errors, and it exits only at the end of the tape.
- **CNTXT with an empty ST** punches only 117's word, since a correction with N = 0 would be of the whole block (SP64 p.16).
- **A VT entry of 0** is punched as a scalar of 0: it may be a scalar, a null vector or a program not loaded, and reading it back leaves 0 there in each case.
- **The reader's read and correct forms** do not monitor with SL14 off or compare with SL15 on (SP64 p.15, p.17); a named item read by the reader replaces what its VT entry labels through STEX, which must be active, as for READ.
- **The 1964 run-tape reader reads SP64 p.16-19's absolute-read, correct and load-by-name forms,** so SMBLZ's and CNTXT's tapes read back; a run tape holding one of them, which stopped before with `unknown control word`, now loads it.
  It also reads the `0240` and `0440` forms with F set that CONTROL's punch writes with monitoring, so that tape reads back into the same place.
- **What a loaded item replaces:** if the codeword address labels an active STEX block (its header, the word before it, holds that address), the block is freed through STEX; anything else there, a scalar's value or a block TAKE loaded below FIRSTEX, is abandoned, as 1967's READ of a function does.
- **A program goes to tape with its reference words as linked,** absolute VT addresses, and is loaded by name with no relinking: CNTXT's context tape (1964 p.52) puts ST and VT back in their order first, so its reference words hold.
  A program loaded by name into a run whose ST is in another order refers to other entries, as on the machine.

## Settled in milestone 4 without work

The milestone-4 research found these already follow the manuals; nothing was changed.

- **FXEXP and FLEXP** (LIB67 p.89, p.92; 1967 p.25, p.97): a float base with an integer exponent floats the exponent and calls FLEXP, as 1967 p.97 says ("the integer must be floated before the combination").
  LIB67's FXEXP takes a float base too, but the manual's code generation does not use it.
- **INPUT and OUTPUT for a complex item** are entered twice, ditto second: LIB67 p.95 ("A complex variable is treated as two items") and 1967 p.40.
- **PLOT draws no axes**: LIB67 p.129-130's ruled lines are direction sketches; the text names none (call 90).
- **A vector passed to a parameter used as a scalar** in a program compiled apart is not checked: 1967 p.15 puts agreement "in number and type" on the programmer, and p.40 and 1964 p.33 say there are "no checks built into the compiler".
- **`PRINT RESULT`** gets `RESULT may appear only on the left hand side (1967 p.87)` since the RESULT ruling ([Choices made in Task 20](#choices-made-in-task-20)).

## DISPLAY (console devices, call 128)

The console-devices project (planner's call 128) ends DISPLAY's deferral (calls 52 and 65); ACCEPT stays deferred until its own task.

- **The compiler refuses** a non-scalar, `DISPLAY V: not a scalar; non-scalars may not be displayed (1967 p.40)`, and a list needing more than eight lines, a complex scalar counting two: `DISPLAY: 9 lines; as many as 8 are displayed by a single command (1967 p.40)`.
- **At run time** ←INOU's operation 7 erases the scope, then writes each item on a line of PLOT's grid (8 lines of 27; reconstruction `plot-character`) from the top: the name in six columns, as PRINT's field has it, then the value, a float in \*120's 18-character form `+4.690000000000+01` (102726235 p.16) and an integer as PRINT prints it (`-3`; a Boolean `-0` or `-1`).
  A complex scalar's imaginary part is on the next line, named `←←←←←` (1967 p.40).
  Each line also goes to the text echo, `scope: A     +4.690000000000+01` on standard output.
  This is reconstruction `display-layout`.
- **The erase** means a second DISPLAY replaces the first, and starts a new frame of the film (call 123); a SAMPLE line typed after it is echoed below it (call 131).

## ACCEPT (console devices, call 129)

The console-devices project (planner's call 129) ends ACCEPT's deferral (calls 52 and 65), so nothing is deferred.
ACCEPT is ←INOU's operation 10 (LIB67 p.164), in `genie/accept67.py`.

- **One line per command** (1967 p.43: "each line is processed before another may be typed"), taken through SAMPLE's Python core: the keys of `--typewriter`, the terminal's prompt, or the panel's keyboard, with SAMPLE's editing keys and echo (reconstruction `sample-input`).
  With none, the run stops: `GENIE: SAMPLE: no typed line for ACCEPT A`, naming the list's first item.
- **The line** (1967 p.43): values separated by commas, blanks around them ignored; a decimal number as DATA reads one (`runtime.decimal_word`, 1967 p.38: `8.34*4`, integers below 2<sup>14</sup>); `+` and octal digits only an octal word, right-justified (`+002345`); a value starting `T` or `F` TRUE (-Z) or FALSE (-1); `→` leaves a whole item as it is.
- **A vector or matrix** takes as many values as it has elements, a matrix by rows; `(n)` or `(n,m)` before them makes it anew through STEX, as DATA does.
  A null one with no size typed is an error.
- **A complex scalar** is two items, its real part and its imaginary part (named ditto), each taking a value.
- **With SL14 off**, `ACCEPT NAME` is printed for each item, as DATA prints `DATA NAME` (1967 p.38).
- **A line ACCEPT cannot read** stops the run, naming the item and the line, before anything is stored: `GENIE: ACCEPT B: cannot read 'Q', in the line '1.0, Q'`, `... 4 values wanted ...`, `... no value typed ...`, `... more values than the list takes ...`.
  This is reconstruction `accept-errors`.
- **SAMPLE's commands** are not ACCEPT's: the line's text is read, so `F` is FALSE, though SAMPLE alone would return to PF+1 for it.
- **The comma** is typed as \*120's hexad 37, the one its font draws as a comma (102726235 p.18); BMO's printer table, whose codes 20-37 are uncertain in `PRINTER_CHARS`, has 32 (reconstruction `sample-input`).

## GENIE on the panel (console devices, call 133)

`r1 panel FILE.genie ...` compiles 1967 GENIE as `r1 genie` does, writing the `.ap1` and `.oct` files and the comments to standard error, and loads the programs under the 1968 SPIREL with `run_1967`'s set-up (`genie.run.prepare_1967`).

- **The machine starts on and stopped**, with CC at SPIREL's reader (21) and the run tape, then `--data`'s text, in the reader; CONTINUE runs it.
  It is not off, as for a listing, because switching on clears the registers (an inference of the panel's), and SPIREL keeps B6 pointing at its list of saved B6s; neither SP68 nor BMO says how an operator started a SPIREL already in memory.
  So switching the power off and on, or clearing the B group, loses the layout: start `r1 panel` again.
- **`--typewriter PATH`** types its lines ahead, as for `r1 genie --run`; otherwise ACCEPT lights the blue light and waits for the browser's keys.
  `--entry` and `--data` are `r1 genie`'s.
- **`--era 1963` is refused**: the panel runs 1967 GENIE, since 1964 GENIE has no ACCEPT or DISPLAY to use it for; `r1 genie --run` runs 1964 GENIE.
  A listing and GENIE source cannot be mixed, and only one listing is taken.
- **The reconstruction note** goes on the desk's note when a run halts (with the stop's own note, if any), and to standard error when the panel exits.

## Settled after milestone 4

The two items milestone 4 left open (user's rulings, 2026-12-24):

- **A five-digit `LET #` value for a declared name gets a comment.**
  Five digits define an operation code (call 16), so `LET #V=+77777` for a declared vector V leaves V the vector it is declared, with no fixed codeword, and the compiler says so on standard error and goes on: `LET #V=+77777 defines an operation code, five digits (1964 p.15-16), not an address for the declared V; an address is written +077777`.
  An undeclared name takes five digits as the operation code it is, with no comment.
- **The 1967 tape name of `TT ML TL P2 FT` stays as call 117 has it.**
  PUNCH writes `TT`; a tape SPIREL punched straight from the Symbol Table would say `TT.`, which READ of `TT` refuses as another name, but nothing in the emulator writes such a tape, so nothing is changed.

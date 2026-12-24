# Implementation notes

## Reading the source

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

## Analysis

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
  VSPACE, MSPACE and MTAKE accept an ARRAY as their first argument, and ATAKE takes only one.
- **Library.** Arguments are checked by LIB67's shapes; errors cite LIB67 without a page.
  SCRIBE's last argument, and PRESCRIBE's F, must be a FORMAT statement's label; PRESCRIBE's N and LIMIT are integer scalars, and its title a FORMAT or a vector (p.41).
  SCRIBE's values are any expressions, not checked for shape.
- **Externals before any `.=`:** a set-level declaration after the first program header is an error citing p.14.
- **Recursion:** a program calls itself only if it is `.=RSEQ`; otherwise the call is an error citing p.16.
- **Function parameters:** a parameter declared FUNCTION is a function; a library name passed alone is accepted.
- **Special routines (call 79).** MADD, MSUB, MMPY, MCOPY, MFLT, SMMPY, SMDIV, MPOWE, FXEXP and FLEX, and the complex ones (CADD, CSUB, CMPY, CDIV, CXEXP, CFEXP, CCEXP, MCMPL, CMCPY, CMADD, CMSUB, CMMPY, CSMMP, CSMDV and CMCON), called or passed by name, are `NAME is a library routine for special execution, not a function (LIB67 p.18)`; CALL is `CALL is the Magnetic Tape System's resident program (MT p.8), not a library function (LIB67 p.18)`.
- **MODUL's arguments** must be integers (LIB67 p.118: "where A and B are integers"), or Z; a floating one is an error citing the page.
- **Registers.** Z may not be stored into (p.8, call 42); B6 and PF are private names.
- **I/O lists (p.38).** A label, a fast register (a fast parameter too: `PRINT T4: fast registers may not be listed (1967 p.38)`, 1964 p.76 in 1964) or an ARRAY in a list is an error.
  A function, which p.38 allows, is PUNCHed and READ as its program block ([`function-punch`](reconstructions.md)); in PRINT, DATA, DPUNCH, INPUT and OUTPUT it is an error citing the page that gives what the verb takes (1967 p.39, p.38, p.41; LIB67 p.95; call 78).
  In 1964 a function in any list is `PUNCH of a function is not 1964 GENIE (1964 p.31)`.
  DPUNCH applies only to externals (p.41).
- **ERASE** takes vectors, matrices and arrays only (p.35).
- **Several elements** of one non-scalar may be stored in one command (p.28); only whole names must differ.
- **TITLE text** with a dummy character `a`-`f` is an error (call 35).

## Code generation

1964 GENIE:

- Integer arithmetic uses ADD, SUB, IMP and IDV (and BUS and VDI); the manual gives no integer templates.
  `LDR @Z` clears R before IDV and VDI.
- A float raised to a constant integer 1-7 is multiplied out (p.84; SP64 p.99); every other power calls \*215 or \*216.
- A program with no parameters gets the frame of one scalar parameter, without the store to `←T7ST`.
- A single parameter that is a fast register (T4-T6, B3-B5) is the "fast" case of p.77: uses of it in the program are the register.
  A call of such a program is [`fast-call`](reconstructions.md) (call 77): the argument must be the callee's own register (anything for 1967's `Z`), its value goes to T7 too, and `CLA T7` after the call takes RESULT, since the fast END (`TRA Z`) does not fetch it.
  The calling command keeps no preload or temporary in T4-T6 across the call, as a fast SEQ saves only PF; the callee may change its register, which the caller then sees.
  A fast RSEQ restores the registers at its END (1967 p.86), so a change it makes to its register is not seen.
  The argument is checked only when the callee is compiled in the same file: `r1 genie` compiles each file on its own, so a call from another file passes its argument in T7 alone, and the callee reads whatever its register holds.
  The same holds in 1967.
- Calls push their arguments as SUBR words 47-50 and 56-61 do (p.80-81); `←Pn` are numbered through the program and never reused.
- Integer arguments of SIN ... COT and FIX are floated; other arguments are passed as they are (in 1967 too).
- A store into B1-B5 whose last order already uses its AUX is `CLA U,U->Bi`.
- The shift of `SL^k` is the listing's 45015 (LRS), from POLY's listing (SP64 p.99), where p.85 reads LUR.
- A constant k in `SL^k` or `IL^k` must be 1-15, since the bits of a short logical word "are numbered 1 to 15" (1964 p.21 rule 7); any other is an error.
  An integer expression of numbers, such as `SL^(10+6)`, is folded to its value for this check (division truncating toward zero); the code still computes it.
  The fold is bounded: a power whose exponent passes 64, or any value of 2<sup>47</sup> or more in size, is not folded and is left to the run, so a nested power such as `9^(9^(9^9))` cannot stall the compiler.
  A variable k is not checked when the program runs (our choice).
- A conditional EXECUTE is coded case by case, as a jump is.
- A conditional equation or a jump (`CC = ...`) with no default case skips the store when its last case fails; the SUBR and POLY listings always have a default (SUBR words 146-173, 1964 p.64-65; SP64 p.99 words 4-32).
- A relation is decided by testing the difference of its two sides.
  This is our own code: SUBR's listing tests with `IF(...)SKP` against the other side (words 15, 105, 153 and 162).
  1967 GENIE keeps it for jumps (`SUB`, then the test), not PFIT's `IF(ZER)SKP @Z`.
- The computed increment and final value of a FOR are kept in `←INCk` and `←FINk` after END, not inline in the code as p.86 has them.
- DATA of a declared matrix is a \*212 call of its own, with (B1) = 5: the parameter word has no room for a shape (call 8), so the compiler tells the I/O program.
  DATA makes the matrix anew, whether or not it was made before.
- **Vector and matrix arithmetic** (calls 67-70) is the walk 1967 GENIE uses (`genie.nonscalar`), with the 1964 routines: `+ - *` of two non-scalars call \*221, \*222 and \*223 with B1 or B2 null for an operand computed into U\*; when both are computed, the left waits in a temporary on the B6-list, freed by STEX after the call.
  A scalar times a computed non-scalar is \*226 on U\*, B1 cleared first; a computed scalar is computed before the non-scalar and kept in a temporary.
  A named integer operand of a floating result is copied to U\* with \*220 and floated there with \*231, never floated in place (call 68).
  The forms milestone 1 compiled keep their code: `W = V`, `W = 2.0 V` (copy, then \*226) and `D = V * W` of two named vectors, whatever their types.
- **INV and TRAN** (\*224, \*225; call 71) take the argument's `*` codeword address in T7 (`CLA A,U->T7`, p.80) and leave the result in U\* (p.78); a formula argument is computed into U\* and passed as `CLA @240,U->T7`.
  INV's result is floating; TRAN's has its argument's type, and `T = TRAN(K)`, like `T = K`, stores it unconverted, so T holds K's integers.
- **A program's vector or matrix result** is left in U\*, as `RESULT = ...` of a non-scalar leaves it (p.78), and the caller takes it from there as it takes INV's (call 74).
- **A computed vector or matrix argument** of a program, or of VSPACE or MSPACE, is made in U\*, moved to a new `←Pn` by the store template, and `*←Pn`, ←Pn's address with the `*` bit, goes on the B6-list (p.80-81), as a named non-scalar's reference word does: `B1 BNA+2 ←NUMk,B6+1`, ←NUMk a constant holding only the `*` bit (our code; the manual shows none).
  The bit lets the callee reach an element through the word and lets SCRIBE, MTAKE and ATAKE tell a non-scalar's word from a scalar's.
  A single one goes in T7 the same way, `*←Pn` (`B1 BNA ←NUMk,U->T7`), our choice: p.80-81 name only an expression among a group, and the called program reads its parameter through T7 while it uses U\* for its own work, so the value cannot be left in U\* as INV's is.
  After the call each such ←Pn is freed by STEX, as 1967 p.91 frees it; 1964 does not say, and freeing it is our choice.
  A scalar result waits on the B6-list meanwhile.
- **Conditional vector and matrix equations** (call 75; 1964 p.25, 1967 p.30), `W = V if A < 0.0, U`, take the scalar template of SUBR words 146-173: each case builds its value in U\*, every case jumps to one store, the store template (1964 p.83; 1967 p.95, aimed at an ARRAY element's codeword in 1967), and with no default a last case that fails skips it, so the target is untouched.
  Nothing is preloaded into T4-T6, as a non-scalar equation preloads nothing.
  A conditional `RESULT = ...` of a non-scalar leaves the case's value in U\* (call 74).
- **Implicit-only names** (call 72): `EXECUTE` of a library function that 1964 p.14 lists for implicit use (the eight functions, LENGTH, ROW, COL, FIX, INV, TRAN and EVEN) is the error `NAME may be used only implicitly (1964 p.14)`.

1967 GENIE (the module docstring of `genie.codegen67` has them too):

- **SETU folding.** A load of the integer 1, −1 or 0, or of 0.0, folds into the SETU of the store or add that follows (`I STO`, `I FAD->`, `I ADD`, `Z STO`), as PFIT's code has it (p.59 ←FORk, ←RPTk, SUMM), except where that order is a jump target.
  PFIT shows no unfolded form.
- **AP2 operands.** In an AP2 line a parameter's name stands for its word, `PF+k-1` (PFIT line 14, `XDATA`, is `PF` at p.61 word 30), so a scalar parameter's value is `*PF+k-1`; an external is its reference word.
  An SPF may carry the AUX that saves a call's result.
- **Boolean templates** follow 1967 p.98, with `*` as AND (p.98's ORU there is a misprint): `not A` and −A of an operand are `-I ORU -A`; of a value computed into U, `-U ORU -@d1`, the same or of −1 and −A; A/B is `-U SYD B`.
- **Computed vector and matrix arguments** (p.91) are named ←Pn as in 1964, a single one too, and passed by `*←Pn`; each is freed by STEX when the call returns ("A non-scalar at ←Pn is freed upon return").
  The library's single-argument functions, DET, TRAN and the rest, take theirs the same way.
- **RSEQ** (1967 p.84-86): the private words are the internal scalars, a single scalar parameter, ←Pn, ←INCk and ←FINk, kept on the B6-list at PF+1 … PF+i in order of first use; parameters are at PF−p … PF−1.
  A private word in an I/O list is copied to a word `←IOn` after END around the ←INOU calls, and back after DATA, READ and INPUT ([`rseq-io-copy`](reconstructions.md), call 78); a user's INPUT or OUTPUT program that runs the same RSEQ again while ←INOU waits shares the word.
- **Calls** go through the program's reference word, `TSR *REF`, for the library and for programs alike; only STEX, SAVE and UNSAVE keep their numbers.
  An external scalar is pushed `Z BAU+2 @*X,B6+1` (p.62-64).
  `Z` as one of several arguments is pushed `CLA+2 @Z,B6+1`, the Z register's address, 0: LIB67 p.129's "actually zero on the B6-list", which a routine can test for null (call 92); a program reading that parameter reads Z, 0.
  A single function argument is passed `CLA word,U->T7`.
- **ERASE** of each name is `CLA A,U->B1 / Z TSR @*135,U->B2 / SPF` (STEX with B2 = 0, p.95).
- **INFER inside a program** compiles no code.
- **Vector and matrix formulas.** A value is made in U\* and stored by p.95's template (call 57).
  A named one is copied by MCOPY; `+ - *` of two non-scalars are MADD, MSUB and MMPY, with B1 or B2 null for an operand computed into U\* (PFIT words 217-223); a scalar with a non-scalar is SMMPY or SMDIV with the scalar in U, a computed scalar kept in T4 … and brought back by the TSR's SETU (PFIT words 264-276).
  An integer non-scalar in a floating result is floated by MFLT (p.97).
- **A program's real vector or matrix result** is left in U\*, with no store: RESULT "is interpreted by the compiler ... as codeword address +10 for a non-complex non-scalar" (p.87), so `RESULT = A` copies A to U\* by MCOPY and a computed value is already there, conditional or not, in a SEQ or an RSEQ, declared in its own set or not; the caller takes it from U\* (`call_into_accumulator`), as 1964's (call 74) and as a complex one from CSTAR (call 106).
  `EXECUTE F(V)` of a vector or matrix function calls it the same way and leaves its value in U\*, unstored, where the next value made there replaces it (Task 20; 1964 too).
- **Two formulas** (`(A+B)*(C+D)`): the manual says temporaries are on the B6-list (1967 p.29, p.94-95) but shows no code.
  The left operand is computed into U\* and saved to the word at (B6) by the p.95 store template without its free; the right is computed into U\*; the routine is called with the temporary as B1, so the left operand stays left (it matters for MSUB and MMPY); the temporary is then freed by STEX with B2 = 0.
  For MMPY of two vectors, U is pushed above the temporary while STEX runs.
  p.103's reordering of terms to save temporaries is not done: formulas are evaluated as written.
- **ARRAY marking** (call 47 does not say how VSPACE knows an ARRAY): before VSPACE, MSPACE or MTAKE of an ARRAY (call 94), the compiler ORs the a-bit into its codeword.
  A null codeword so marked is the word `library.ARRAY_MARK`, which the routine clears before calling STEX.
  The routines take the old codeword as an ARRAY's when it is that mark, or when its lowest level, reached through the `*` codewords of a matrix or of MTAKE's array, has the a-bit: a vector of codewords, or a matrix or array whose lowest codewords label blocks of codewords.
  A codeword without the a-bit is never an ARRAY's (`forms.is_array`).
  The weakness: VSPAC, MSPAC or MTAKE reached from an AP2 line, or passed as a function argument, does not mark an ARRAY.
- **ARRAY elements in formulas** (call 76): analysis records the shape it gives each `A_J`, a vector or the matrix of `INFER MATRIX` where the element stands, and code generation reads it, so `W = M*Q_1 + V` and `S = Q_1*V + 1.0` compile.
  The element's contents must have that shape when the program runs, as call 47 already assumes; nothing checks it.
- **ARRAY elements.** `(A_J)_K` keeps element J's codeword address, with the `*` bit, in the private word `←ELMT`, and addresses K through it, the indices again from B1 (p.26 rule 12 says only "restarted with B1").
- **A matrix power** loads R with the power (`LDR`, or `LDR U` for a computed one), U with the codeword address, and calls MPOWE (PFIT words 271-273); an integer matrix is floated by MFLT first.
- **FORMAT** words stand where they are written, with no branch around them (1967 p.46; control must not reach them), as EXAMPLE3's HEADER, IN and OUT at 51, 61 and 72 (p.70).
  TITLE's FORMAT is kept after the storage under `←TLnn`.
- **SCRIBE and PRESCRIBE** push each argument (an expression through ←Pn), the FORMAT as `CLA+2 @F,B6+1`, and minus the count as one word, then `TSR *SCRIB` or `*PRESC` (EXAMPLE3's `SCRIBE(HEADER)` is three words, p.70; INVERT's BYE has 5 words before MESS, p.80).
- **I/O.** `SB1 @op`, `TRA *←INOU`, the parameter words and a null word.
  The I/O routine's reference word is taken before the names', which gives EXAMPLE3's reference words exactly as p.70 has them.
  An I/O parameter word holds a register name as `R`, not its AP1 label `R.` (1967 p.39: output is "labelled by the name given in the argument list"; planner's call 117), so PRINT and DATA label it `R`, PUNCH writes `R` on tape as the Symbol Table and SPIREL name it, and READ matches `R`; the runtime matches an external's parameter word to its reference word by that name.
  In 1967 the same goes for `TT ML TL P2 FT` (`TT.` in AP1, call 15): the parameter word holds `TT`, PUNCH writes `TT` and READ matches it, while the reference word, and so the Symbol Table, holds `TT.`; the runtime matches `TT` to `TT.`. 1964 keeps `TT.` throughout.
  Ditto's reference words are known by `Complex1967.ditto_refs`, not by a trailing `.`, so an external whose AP1 name ends in `.` (`TT.`, `ABCD.` for `ABCDe`) has its own reference word; before, it was given ditto's and its load failed.
- **Reference-word order of calls.** A call's arguments take their reference words before the routine's, and a complex operation takes CMPLX's pair before CADD's, CSUB's, CMPY's or CDIV's: that gives INVERT's 19 reference words exactly as p.80 has them (ROWW before VSPAC at line 11; CMPLX before CDIV at line 45), and ADAMS's B before VSPAC and FIX after its arguments, as on p.73 (our reading of first use; ADAMS's H and XE are still in the other order, from the expression walk). The AP1 changes this made in ADAMS, the PFIT driver, demo-1967-control and demo-1967-scribe are accepted (user's ruling, 2026-12-23; [call 108](choices.md)).

## The 1968 SPIREL layout

- The program codeword with k reference words: f is word 1, at F + k; the initial index i = −(k−1) in 12-bit ones' complement (k=0 gives 0001, k=1 7777, k=2 7776); n is k plus the code length (SP68 p.7-8; AL p.38).
  An index field of 0000 in a codeword without B-mods is read as zero, the same as 7777; `Spirel1968` never makes one.
- XCWD 1150 (append; SP68 p.33, "the old form is freed when the new form is complete"): the new block is taken through STEX with a scratch codeword, so the old block stays where it is; its back-reference is set to F, and when F's codeword has the a-bit, the back-references of the blocks its codewords label move with them; the old block alone is then freed with the a-bit and `*` cleared, so that its rows survive; F's codeword keeps its bits and index.
- XCWD 01yz and 02yz with STEX inactive use TAKE, and nothing is freed.
- XCWD makes zeros with tag z = 0 only, the tag GENIE's programs give; any other control word, or 1150 before STEX is active, stops the run with `GENIE: XCWD: ...` (call 13), as it can be reached only from an AP2 line.
- The B6-list block is taken after the base stand-ins and the ST, VT and STEX blocks, not literally first; nothing depends on the order.
- The printer's code 75 is `←`: EXAMPLE3's reference word for ←INOU is `755055566440000000` (1967 p.70), and "ditto" prints `←←←←←` (1967 p.39).
- A double operand's ditto is linked by position, not by name (call 95): every ditto has the same name, so a link by name would give each ditto word the first ditto in the Symbol Table.
  A pair made by the loader takes two new entries together; a name met first alone and later with a ditto word after it is a load error, since its +1 entry may belong to another name.

## The runtime

1964 GENIE:

- The error messages are ours, except where a page is cited.
  SQR of a negative number stops the run; so do LOG of a number not positive, COT of a multiple of pi, and the other domain errors, with messages of our own.
- \*216 raises a zero base to a positive power as 0, and stops the run for a power of 0 or less.
  A negative base stops the run, as LOG would (p.55).
- FIX rounds to the nearest integer, halves away from zero.
- EVEN of a word that is not an integer stops the run.
- INV (\*224) stops the run on a singular matrix (`GENIE: INV of a singular matrix`, by the test of [`singular-stops`](reconstructions.md)), a non-square one (`INV of a 2 by 3 matrix`), a null one (`INV of a null matrix`) or a vector (`INV of a vector`); TRAN (\*225) on a null matrix (`TRAN: a null matrix`) or a vector (`TRAN: a vector`).
  1964 p.14 gives INV "if A non-singular" and no errors (call 71); the null and vector messages are ours.
- PUNCH and READ of a vector or matrix punch and read 1967's tape forms (see the non-scalar routines below).
  READ makes what the tape holds, whatever the name was declared; a scalar's tape read into a vector or matrix, or the reverse, stops the run (call 73).
- \*221, \*222 and \*223 give integer elements when both operands' are integers, and \*223 an integer scalar product when every element of both vectors is an integer word.
- \*221-\*223 stop the run on a null operand, a vector with a matrix (\*221, \*222) or sizes that do not fit, with call 67's messages; a vector times a matrix takes the vector as a row, a matrix times a vector takes it as a column.
- DATA's reader is in lower case at the start of each tape, as SPIREL's decimal tapes begin (SP64 p.32); a case shift holds from one item to the next of the same tape, as on a typed tape, and a tape mounted since starts again in lower case.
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
- PUNCH and READ of a function (`genie.blocks`; ←INOU operations 17 and 20 octal, call 78): the tape bears the program's Symbol Table name, also when the list names a function parameter, so a parameter punches and reads the function passed to it.
  PUNCH of a function with no block loaded, or whose codeword is not a program's, stops the run; so does a READ whose tape holds no program block or another name.
  READ abandons an old block that was loaded before STEX's domain began (TAKE's storage cannot be given back), and frees one an earlier READ made through STEX.

The statistics routines (`genie.statistics`; LIB67 p.109, p.150, p.104, p.112, p.47, p.134, p.118, p.135):

- MEAN, STNDV, MAX and MIN take the codeword address in T7; CHISQ and QCONF take A's and B's on the B6-list, and MODUL the addresses of A and B, dropping them; RANDM takes its argument's value in T7.
  An integer vector is floated first (call 89).
- MEAN of a vector that does not exist gives 0.0 and `ERROR IN MEAN OPERAND`; STNDV prints `ERROR IN STNDV OPERAND` and "performs no operation", leaving U and T7 as DET does; MAX and MIN give 0 and the OPERAND line.
- STNDV divides by n ([`stndv-divisor`](reconstructions.md); LIB67 p.150, read at 3×, gives no formula).
- MAX and MIN compare signed values, and a tie gives the first index (call 80).
- CHISQ is the sum of (B<sub>i</sub> − A<sub>i</sub>)<sup>2</sup> / A<sub>i</sub>.
  A missing vector prints the OPERAND line and unequal lengths the DIMENSIONS line, each with the result p.47 or p.134 gives (0 for CHISQ, 1.0 for QCONF); QCONF tests that before length < 2, whose line is DIMENSIONS too and whose result is 0.
  A theoretical value A<sub>i</sub> of 0, which LIB67 does not cover, stops the run (`GENIE: CHISQ: a theoretical value of 0`).
- QCONF is the normalised Q(χ²|ν), ν = length − 1 ([`qconf-normalised`](reconstructions.md)), by Abramowitz and Stegun's closed forms 26.4.4-5.
- MODUL's remainder takes A's sign ([`modul-sign`](reconstructions.md)); B = 0 stops the run (`GENIE: MODUL: division by zero`), as LIB67 lists no errors.
- RANDM's numbers are ours ([`randm-generator`](reconstructions.md)): any argument other than 0 restarts from the seed, and 0 (`RANDM(Z)`) continues, starting the sequence on first use.

CONVL, CRCOR, ORTHOG, VREV, DIAG, TTAKE and PLOT (`genie.matrices`, `genie.forms`, `genie.plot`; LIB67 p.62, p.66, p.127, p.155, p.81, p.154, p.129-130):

- CONVL and CRCOR take A's and B's codeword addresses (and C's address) on the B6-list, ORTHOG and VREV the codeword address in T7; DIAG, TTAKE and PLOT take their arguments' addresses on the B6-list.
  Each drops them.
  CONVL, CRCOR and ORTHOG float an integer operand (call 89), and their result is floating; VREV moves the words as they are.
- CONVL is a true convolution ([`convl-direction`](reconstructions.md)); a null operand prints the OPERAND line, and A longer than B the DIMENSIONS line, and each does nothing.
  "Performs no operation" leaves U\* null, so the store of `W = CONVL(A,B)` (1967 p.95) leaves W null: W does not keep its old value (so too ORTHOG and TRAN).
- CRCOR's lags are [`crcor-lags`](reconstructions.md); B is "≡ A" when its codeword address is A's.
  A null vector prints the OPERAND line and unequal lengths the DIMENSIONS line, and do nothing; C too large prints the DIMENSIONS line and gives the longest; C = Z (0) gives the longest; a floating or negative C stops the run.
- ORTHOG's dependence test is [`orthog-threshold`](reconstructions.md); its lines are `ERROR IN ORTHO OPERAND` and `ERROR IN ORTHO DEPENDENT`, in the AP1 spelling.
- VREV of a vector that does not exist prints the OPERAND line and "gives no result".
- DIAG ([`diag-order`](reconstructions.md)) reads the upper triangle of A, which is symmetric; A keeps its form, standard or TTAKE's, and B, unless Z, is freed and made n × n, row i the unit eigenvector of A<sub>i,i</sub>.
  C of 0 or less is the null bound, 2<sup>−48</sup> × the smallest diagonal element's magnitude.
  The off-diagonal elements are stored as the rotations leave them (a rotated one is 0.0), and one too small for an R1 word as 0.0.
  "Errors: none": a null A, one not a matrix, not square or in neither form, a nonzero integer element ("of floating point type"; TTAKE's zeros are integer words), or B the same matrix as A stop the run.
- TTAKE makes row i of elements i … N, its codeword's initial index i; N of 0 or less frees and clears A, as VSPACE does; a floating N stops the run.
- Only DIAG takes TTAKE's form: every other stand-in, PRINT, PUNCH and DPUNCH stop the run on a vector or matrix that is not in 1967 p.94's standard form, `GENIE: NAME: not a standard vector or matrix` ([`standard-forms-only`](reconstructions.md), call 93): the codeword's initial index not 1 or its B-mod not B1, or a row codeword's not 1 and B2, or a level below the rows (MTAKE's arrays of three or more dimensions).
  LENGTH, ROW and COL read the dimensions of any form, as p.99, p.137 and p.59 take "a vector" or "a matrix", not a standard one; COL stops on a matrix whose rows differ in length, TTAKE's as not standard.
  MINDEX, MINSERT and MPATCH take any form "in the STEX domain"; VSPACE, MSPACE, TTAKE, MTAKE and ATAKE, which only free their A, and SCRIBE's and PRESCRIBE's scalars do not look.
- PLOT prints `*`s only ([`plot-layout`](reconstructions.md), on [`printer-page`](reconstructions.md)'s 60 lines).
  LIB67 p.129-130, rendered at 3×, draw each form beside a sketch: two ruled lines crossing, with arrowheads and the typed labels "increasing A<sub>i</sub>", "increasing B<sub>i</sub>" and "increasing i", and dots for points.
  A chain printer cannot draw those lines or arrows, and in the PLOT(Z,B) sketch points stand left of the vertical line though every x there is an index k ≥ 1: the sketches show the axes' directions, and PLOT prints no axes.
  A null operand or a matrix, and two Z's (p.130: "If both arguments are Z, an error message is printed"), print `ERROR IN PLOT OPERAND` and do nothing.
  An integer vector is plotted by its values.
- The printer model PLOT assumes (call 90, [`printer-page`](reconstructions.md)): 108 print positions (BMO VII-21; `devices.Printer`), and a page of 60 printed lines, as a 1403-like chain printer on 11-inch forms at 6 lines to the inch has 66, less the skip over the fold.
  No description of the R1 printer's paper survives, and the photographs show it was not a 1403; better evidence replaces the number in one place, `plot.PAGE_LINES`.
  PLOT(A,B) and PLOT(Z,B) fill one page; PLOT(A,Z) prints one line per index, on as many pages as it takes.
  The page skip (`PAG`) before a plot is not recorded by the emulated printer, which keeps lines, not pages.
- Z for a vector or matrix argument is allowed only where LIB67 gives it: PLOT's A or B, and DIAG's B (`library.Z_ARGUMENTS_1967`).

MINDEX, MINSERT, MPATCH, MTAKE and ATAKE (`genie.forms`; LIB67 p.113, p.114, p.119, p.125, p.26; planner's call 94):

- Their number of arguments varies, and LIB67 p.17 passes no count: analysis checks each form (`library.VARIABLE_ARGS_1967`), and the stand-in reads the B6-list backward from the last argument.
  The operand's codeword tells MINDEX, MINSERT and MPATCH which form they were given; N tells MTAKE and ATAKE.
  The output argument (MINDEX's, MINSERT's and MPATCH's last, MTAKE's and ATAKE's first) must be a simple name (LIB67 p.18).
- MTAKE's and ATAKE's N is checked against the arguments at compile time when it is a constant (`MTAKE: 2 dimensions given, N is 3 (LIB67 p.125)`).
  A computed N is checked at run time: the output's B6-list word has the `*` bit and the scalars' do not (1967 p.91), so an N that is not the count, too large or too small, is seen; it prints the DIMENSIONS line and stops the run, as the B6-list cannot be put right.
- An operand that does not exist (a null codeword) does not tell MINDEX's or MINSERT's vector form from its matrix form, nor MPATCH's forms apart, so the stand-in cannot drop the right number of arguments: MINDEX prints p.113's line, `ERROR IN MINDE OPERAND`, and then stops the run; MINSERT and MPATCH ("Errors: none") stop it.
- MINDEX's i of +0 leaves the initial index as it is, as b = 0 leaves the B-mod: p.113 says "for i = zero, use -Z", and -Z, minus zero, makes the index zero, 7777 in the codeword (SP68 p.7).
  All arguments +0 make the standard form.
  b is a register 1-7, which replaces the codeword's B-mods.
  The block does not move: the codewords' f is F − i.
  An index outside −2047 … 2047, a b outside 0-7, or a floating argument stops the run.
- MINSERT's and MPATCH's indices count from each block's initial index, as GENIE subscripts do (1967 p.93), and MINSERT keeps the codewords' initial indices and B-mods while the block is made anew through STEX.
  MINSERT's zeros are integer words, as STEX's are; a vector or matrix left with no elements is freed and cleared, as VSPACE does with a length below 1.
  A null r (Z) is after the last element, row or column; an r or a deletion outside the elements, a k other than 1 or 2, or a matrix whose rows differ in length, initial index or B-mods stops the run.
- MPATCH copies the words as they are and leaves the source as it was (our reading of "moves").
  Its [what] is p.119's chart: m for a vector to a vector, 1,m or n,1 between a vector and a matrix, n,m from a matrix to a matrix; a count below 1, neither count 1 between a vector and a matrix, or a part not wholly inside both stops the run.
- MTAKE's A is a VECTOR with one dimension, a MATRIX with two or more, or an ARRAY (call 94, extended to MATRIX: 1967 p.93 and p.26 rule 12 let any non-scalar hold data of up to five dimensions, addressed with as many subscripts).
  Each level is indexed by the next B register, and the levels above the lowest have the `*` bit and the a-bit, as a matrix's primary codeword does; so one, or two, dimensions make a standard vector, or matrix.
  An ARRAY's codeword is marked by the compiler, as for VSPACE and MSPACE ([`array-a-bit`](reconstructions.md)), and its lowest level holds null codewords, its elements.
  ATAKE's A is an ARRAY whose lowest level holds the elements' own codewords (a-bit, no `*` bit), each element made as MTAKE makes an array.
- "Gives no result" (MTAKE, a D below 1) and ATAKE's error print the DIMENSIONS line and leave A freed and clear, as INV's "no result" leaves U\* null; a floating D stops the run.
- An ARRAY's element's element, `(Q_2)_3`, is not a left side (1967 p.28: "a subscripted non-scalar (denoting a scalar element of a vector or matrix)").

The non-scalar routines (`genie.matrices`):

- Error lines are ours, in call 32's form: `ERROR IN NAME OPERAND` for a null operand, `ERROR IN NAME DIMENSIONS`, `ERROR IN SMDIV ARGUMENT +0` for a zero divisor, and `ERROR IN INV SINGULAR` (and MPOWE, SOLN).
- These stop the run (`GENIE: ...`), as LIB67 does not say what happens: a vector with a matrix in MADD or MSUB; COL, TRAN, INV, DET or MPOWE of a vector; MCOPY of an ARRAY; a floating VSPACE or MSPACE dimension or MPOWE power; a result too large or too small for a word (`runtime.result_word`, which every stand-in uses: the hardware's FMP gives 0 on underflow, but LIB67 is silent, so a stand-in stops on both, `GENIE: NAME: the result is too large` or `too small`); PUNCH or DPUNCH of a null vector or matrix; a matrix whose rows differ in length.
- MADD, MSUB and MMPY of differing dimensions work on the corresponding subset and print the DIMENSIONS line.
- MCOPY with (B1) = (B2) does nothing (SP68's duplicate codewords are not modelled).
- Integer SMDIV truncates toward zero, as the R1's IDV does.
- Operands are read before the result is made, and an operand other than U\* is never changed.
- "No result is given" (INV, MPOWE) leaves U\* null; "performs no operation" leaves U\* as it was.
  DET of a matrix that does not exist prints `ERROR IN DET OPERAND` and "performs no operation" (LIB67 p.80): U, T7 and U\* are left as they were, though p.80 also says "In any case \*10 is freed", read as belonging to the DET that is done.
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

## Numeric behaviour

The stand-ins compute in Python floating point and store their results as R1 words, so results agree with exact arithmetic only within the R1's mantissa, which holds a value to about 2<sup>-40</sup> of it.
`2^3.0` goes through \*216 (FLEXP in 1967), by LOG and EXP, and prints `+7.999999999998e+00`, not 8.
The tests compare printed floats within a relative tolerance of 1e-11 (absolute 1e-14), and integers, Booleans and text exactly.
A printed float has thirteen significant digits, so 1e-11 of its value is 10 to 100 units in the last digit, depending on the leading digit: about ten times the R1's own precision.
PFIT's results add an absolute tolerance of 1e-11, since its residuals, near 0.02, are differences of values near 7 and carry errors of that size.
An expected file holds the digits the machine prints where they differ by more.

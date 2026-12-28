# What runs as a stand-in

The routines below are Python, not R1 code.
`stand_in_names()` of each layout names each one, and the tests report them; every one is a stand-in for a routine that existed, whose code is lost.

"Returns through PF" means the routine was called by TSR; U\* is the accumulator codeword, at 240 in 1964 and at 10 in 1968.

## The 1964 Genie SPIREL

`GenieSpirel1964` after `runtime64.install`:

| Number | Name | Source | Registers |
|---|---|---|---|
| 20 | the reader | 1964 p.57; SP64 p.16-19 | reads control words from the reader; runs the named program with T7 = 0 and PF = 20; reads the forms SMBLZ's and CNTXT's tapes hold: `nnnnn 0040 0000 fffff`, the corrections `nnnnn 1140 0000 fffff` and `nnnnn 1120 0000 fffff`, and, with F null and the name after it, a scalar, standard vector or matrix, or program, loaded by name; halts with HTR at the first frame that does not start a control word |
| \*126 | XCWD | SP64 p.20-21, p.37 | control word in T7; only vector creation and the hexad print form; returns through PF; no room for a block stops the run naming SPIREL's read halt `41 00010 47 4001 XXXXX` (SP64 p.37) |
| \*135 | TAKE | SP64 p.40 | (B2) words; first address to B1, 0 if no room; replaced by STEX when the run tape activates it |
| \*136 | SAVE | SP64 p.VII-6 | pushes the registers selected by (R) bits 46-54, then (R), on the B6-list; returns through P2 |
| \*137 | UNSAVE | SP64 p.VII-6 | restores what SAVE pushed; returns through P2 |
| \*155 | BINDC | SP64 p.53; call 137 | only in a run that loads SCOPE (call 138); (T4) to 18 printer hexads in T4, T5: a float `+4.690000000000+01`, an integer right-aligned with blanks (reconstruction bindc-form); returns through PF |
| loader | symbolic load and SXREF \*173 | 1964 p.49-51 | Python, before the run: loads each program by name and links its reference words |
| \*172 | SMBLZ | 1964 p.53-54 | reads lines `cr sssss tab x tab nnn` until the tape ends and punches each item with its name as PUNCH does: the scalar at nnn (x = 0), or the program, standard vector or matrix whose codeword is at nnn (x = 1); with SL13 on, 10 feed frames between items; a line it cannot read stops the run; returns through PF |
| \*174 | CNTXT | 1964 p.52, p.54 | punches the context: 117's value, ST's first n words as a correction of \*113, a clearing of \*122's first n (n = (117)); with SL13 off, then every quantity named in ST as SMBLZ punches it; returns through PF |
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
| \*212 | I/O | 1964 p.31-33, p.54, p.65 | reached by TRA; (B1) is 1 DATA, 2 PRINT, 3 PUNCH, 4 READ, 5 DATA of matrices; the parameter words follow the TRA and end with a null word; returns after the null; READ of a vector or matrix makes what the tape holds (call 73) |
| \*213 | VSPACE | 1964 p.14, p.54 | two parameters on the B6-list, dropped; returns through PF |
| \*214 | MSPACE | 1964 p.14, p.54 | three parameters on the B6-list, dropped; returns through PF |
| \*215 | integer power | 1964 p.21, p.55 | base in U, exponent in R; result in U and T7; returns through PF |
| \*216 | floating power | 1964 p.21, p.55 | as \*215, by LOG and EXP |
| \*217 | FIX | 1964 p.14, p.54 | as SIN; integer result |
| \*220 | copy | 1964 p.55, p.83 | copies the non-scalar whose codeword address is in B2 to the one in B1 (null B1: U\*); returns through PF |
| \*221 | add | 1964 p.55-56 | the non-scalars at (B1) and (B2) (null: U\*) added element by element into a new U\*; integer and integer stay integer; returns through PF |
| \*222 | subtract | 1964 p.55-56 | as \*221, (B1) minus (B2) |
| \*223 | multiply | 1964 p.55-56 | (B1) times (B2) (null: U\*): two vectors' scalar product to U and T7; a vector and a matrix, or two matrices, into a new U\*; returns through PF |
| \*224 | INV | 1964 p.14, p.54, p.78, p.80 | `*` codeword address in T7; the inverse, floating, in a new U\*; T7 left as it was; a singular, null or non-square matrix, or a vector, stops the run; returns through PF |
| \*225 | TRAN | 1964 p.14, p.54, p.78, p.80 | as INV; the transpose, of A's type; a null matrix or a vector stops the run |
| \*226 | scalar times non-scalar | 1964 p.55, p.82 | floating scalar in U, non-scalar at (B1) (null: U\*); the product goes to U\*; returns through PF |
| \*227 | EVEN | 1964 p.14, p.55 | integer in T7; Boolean result in U and T7; returns through PF |
| \*230 | CONTROL | 1964 p.14, p.36, p.80; SP64 p.20-21 | four addresses on the B6-list, dropped; composes `nnnnn wxyz rrrr fffff` and does the print forms `40y0` and `44y0` (y = 0, 1, 3) and the punch forms `5040` and `5440`; x = 0 with N = 0 does nothing, and any other word stops the run as not done (call 115; no LIB67 check in 1964); returns through PF |
| \*231 | float a non-scalar | 1964 p.56, p.82 | floats the integer elements of the non-scalar at (B1) (null: U\*) in place; returns through PF |
| trampoline | | | one word where STEX returns to a stand-in that called it |

SMBLZ \*172 and CNTXT \*174 are utility programs (1964 p.54), entered from an AP2 line (`TSR *+172`); no compiled program calls them (planner's call 121).
SXREF \*173 is not a stand-in: its work is done by the loader.

## The 1968 SPIREL

`Spirel1968` after `runtime67.install67`.
The library routines are entered in the Symbol and Value Tables by name, each a one-word native block with the `*` codeword (LIB67 p.3, p.20; planner's call 29), and are called by name through the program's reference words.
The library constants LINCT and PAGCT (LIB67 p.16) are scalars in the Value Table, 0 at the start (LIB67 p.79).
The complex accumulators CMPLX and CSTAR (LIB67 p.16) are pairs, each name with its ditto after it, 0 at the start (call 95).
Every routine called by TSR returns through PF.

| Number or name | Source | Registers and behaviour |
|---|---|---|
| 20 | CHECK, SP68 p.14; call 26 | halts with `GENIE: CHECK not implemented` if called |
| 21 | the reader, SP68 p.24, p.59; call 25 | reads control words; runs the named program with T7 = 0 and PF = 21; stops at 22 (HTR) |
| \*126 | XCWD, SP68 p.20-21, p.25, p.33 | control word in T7: STEX activation, 0120 and 0220 zeros (tag z = 0), 1150 append with STEX active, the hexad print form; any other halts; no room prints ERPR's message 2 or 3 and stops (SP68 p.70; reconstruction stex-no-room) |
| \*135 | TAKE, SP68 p.73-74 | as in 1964, until STEX replaces it |
| \*136 | SAVE, SP68 p.89; call 27 | the fixed frame of call 27 |
| \*137 | UNSAVE, SP68 p.90; call 27 | restores the frame; returns through P2 |
| \*155 | BINDC, SP68 p.94; call 137 | as in 1964 |
| loader | load by name and CHINDX \*141, SP68 p.34, p.48, AL p.38; 1967 p.80; call 95 | Python, before the run: loads each program by name, with its reference words before word 1, and links them; a ditto word links to the entry after its name's |
| SIN, COS | LIB67 p.4, p.144, p.63 | argument in T7; result in U and T7; the other function in R |
| SINH | LIB67 p.4, p.145 | as SIN; COSH in R |
| SQR EXP LOG LOG10 ASIN ATAN COSH TANH ASINH ACOSH ATANH GAMMA LGAMM | LIB67 p.4-5 | argument in T7; result in U and T7 |
| TAN, COT | LIB67 p.4, p.151, p.65 | as SQR |
| FIX | LIB67 p.88 | T7 → U, T7, an integer (call 62) |
| FLOAT | LIB67 p.90 | T7 → U, T7, floating point |
| EVEN, ODD | LIB67 p.83, p.126 | integer in T7 → U, T7: TRUE (−0) or FALSE (−1) |
| FXEXP | LIB67 p.92; 1967 p.25 | base in U, integer power in R → U, T7 (call 40) |
| FLEXP | LIB67 p.89 | base in U, floating power in R → U, T7, by LOG and EXP |
| CONTR | LIB67 p.61; SP68 p.13-16, p.32 | N, WXYZ, R, NAME on the B6-list, dropped; composes the control word and does the print forms `40yz` and `44yz` (y = 0, 1, 3; z = 0, 2, 3) and the punch forms `504z` and `544z` (z = 0, 1); x other than 0 or 4, or x = 0 with N = 0, prints `ERROR IN CONTROL PARAMETERS` and goes on (call 115) |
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
| MEAN, STNDV | LIB67 p.109, p.150; call 81 | `*` codeword address in T7 → U, T7 (floating point) |
| MAX, MIN | LIB67 p.104, p.112; call 80 | `*` codeword address in T7 → U, T7, the index (integer) |
| CHISQ, QCONF | LIB67 p.47, p.134; call 82 | A, B on the B6-list, dropped → U, T7 (floating point) |
| MODUL | LIB67 p.118; call 84 | the addresses of A, B on the B6-list, dropped → U, T7 (integer) |
| RANDM | LIB67 p.135; call 83 | T7 → U, T7 (floating point); our generator, not 1967's numbers |
| CONVL | LIB67 p.62; call 86 | A, B on the B6-list, dropped → U\* |
| CRCOR | LIB67 p.66; call 85 | A, B, C on the B6-list, dropped → U\* |
| ORTHO | LIB67 p.127; call 88 | `*` codeword address in T7 → U\* |
| VREV | LIB67 p.155 | `*` codeword address in T7; A reversed in place |
| DIAG | LIB67 p.81; call 87 | A, B (Z: no eigenvectors), C on the B6-list, dropped; A diagonalized in place, B made |
| TTAKE | LIB67 p.154; call 93 | A, N on the B6-list, dropped; A made N × N upper triangular (`genie.forms`) |
| MINDE | LIB67 p.113 | i, b, V or ir, br, ic, bc, M on the B6-list, dropped; the codewords' initial indices and B-mods changed in place (`genie.forms`) |
| MINSE | LIB67 p.114 | n, r (Z: after the last), V or n, r, k, M on the B6-list, dropped; V or M made anew |
| MPATC | LIB67 p.119 | [what], [from], [to] on the B6-list, dropped; words copied into TV or TM |
| MTAKE | LIB67 p.125; call 94 | A, D1 … DN, N on the B6-list, dropped; A made an N-dimensional array of zeros |
| ATAKE | LIB67 p.26; call 94 | A, D1 … Dm, Z, D1 … Dn, N on the B6-list, dropped; A made an ARRAY of n-dimensional arrays |
| PLOT | LIB67 p.129-130; call 90 | A, B (Z: the indices) on the B6-list, dropped; printer lines (`genie.plot`) |
| CADD, CSUB, CMPY, CDIV | LIB67 p.30, p.74, p.55, p.44; calls 98 and 103 | the addresses of the operands' real parts in B1 and B2 → U (real part), R (imaginary part) and CMPLX; CDIV by zero stops the run (`genie.complexes`) |
| CXEXP, CFEXP, CCEXP | LIB67 p.79, p.46, p.37; call 98 | the base's address in U's address part; R the integer power, the floating power, or the complex power's address → U, R and CMPLX; a zero base gives 0 and the error line (not CXEXP to a positive power) |
| MOD | LIB67 p.117, p.17-19 | the addresses of A's real and imaginary parts on the B6-list, dropped → U, T7 (floating point) |
| CMCPY | LIB67 p.53; 1967 p.95 | B1 the copy's real codeword address (null: CSTAR), B2 the original's; both halves copied |
| CVSPA, CMSPA | LIB67 p.78, p.56, p.17 | A's reference word and ditto's, then N or R, C on the B6-list, dropped; both halves of A made anew of zeros |
| CLENG, CROW, CCOL | LIB67 p.49, p.67, p.38, p.17 | A's reference word and ditto's on the B6-list, dropped → U, T7 (integer) |
| CMADD, CMSUB, CMMPY | LIB67 p.51, p.57, p.54 | the real parts' codeword addresses in B1 and B2 (null: CSTAR) → CSTAR; CMMPY of two vectors → Σ A·conj(B) in U, R and CMPLX (`genie.complexes`) |
| CSMMP, CSMDV | LIB67 p.71, p.70 | B1 the non-scalar's real codeword address (null: CSTAR), U the scalar's real part's address → CSTAR; CSMDV by zero is the error line |
| MCMPL | LIB67 p.106 | B1 a real non-scalar's codeword address (null: U\*, then freed) → CSTAR, zero imaginary parts |
| CMCON | LIB67 p.52 | B1 the real part's codeword address, B2 the imaginary part's (null: U\*, then freed) → CSTAR |
| RE, IM | LIB67 p.136, p.94, p.17 | A's parts' addresses on the B6-list, dropped → U, T7 (floating point); GENIE code takes the part itself (`genie.complexlib`) |
| CONJ, ITIME, POLAR, CARTN | LIB67 p.60, p.97, p.131, p.31 | A's parts' addresses on the B6-list, dropped → U, R and CMPLX; POLAR gives r+/θ, 0 ≤ θ < 2π, and CARTN takes it |
| CSQR, CEXP, CLOG, CSIN, CCOS, CTAN, CCOT, CSNH, CCSH, CTNH, CASN, CATN, CASNH, CACSH, CATNH | LIB67 p.73, p.45, p.50, p.68, p.40, p.75, p.41, p.69, p.42, p.76, p.32, p.35, p.33, p.29, p.36; call 112 | A's parts' addresses on the B6-list, dropped → U, R and CMPLX; out of range, the page's result and the error line; the inverse functions' branches are ours ([`complex-inverse-branches`](reconstructions.md)) |
| MRE, MIM | LIB67 p.122, p.111 | A's reference word and ditto's on the B6-list, dropped → U\*, the half's words |
| MCONJ, MITIM, MPOLA, MCART | LIB67 p.107, p.115, p.120, p.105 | A's reference word and ditto's on the B6-list, dropped → CSTAR, each element mapped |
| CINV, CTRAN, CDET | LIB67 p.48, p.77, p.43 | A's reference word and ditto's on the B6-list, dropped → CSTAR (CDET: U, R and CMPLX); CINV of a singular matrix leaves CSTAR null |
| CSOLN | LIB67 p.72 | A's and B's reference words and dittos on the B6-list, dropped → CSTAR |
| FFT | LIB67 p.85; call 91 | A's two words, B, C on the B6-list, dropped; A transformed in place |
| FFTC | LIB67 p.86-87; call 91 | A's word or two, B's word or two, C, D, E on the B6-list, dropped; B made; [`fftc-arguments`](reconstructions.md) |
| RTRAN | LIB67 p.138; call 91 | A's two words, B, C on the B6-list, dropped; A in place ([`rtran-formula`](reconstructions.md)) |
| FTRAN, ITRAN | LIB67 p.91, p.98; call 91 | A's word or two and five scalars on the B6-list, dropped → CSTAR (FTRAN) or U\* (ITRAN) ([`ftran-rules`](reconstructions.md)) |
| CMTAK, CATAK | LIB67 p.58, p.34 | as MTAKE and ATAKE, A's reference word and ditto's first; both halves made |
| CCONT | LIB67 p.39 | three scalars and CNAME's two addresses on the B6-list, dropped; CONTROL on each part |
| ←INOU | LIB67 p.164, p.95; 1967 p.38-41; calls 30 and 78 | reached by `TRA`; (B1) the operation (17 and 20 octal: PUNCH and READ of a function's block, `genie.blocks`); the parameter words follow and end with a null word; returns after the null |
| ←INOU return | call 48 | one word where a user's INPUT or OUTPUT program returns to ←INOU |
| trampoline | | one word where STEX returns to a stand-in that called it |

## The library harness

`Spirel`, the layout the SPIREL library programs in `programs/` run under (`tests/library_test.py`, `tests/printer_library_test.py`).
Every routine called by TSR returns through PF.

| Number | Name | Source | Registers and behaviour |
|---|---|---|---|
| \*126 | XCWD | SPIREL IV.4; SP64 p.20-21; SP68 p.21 | control word in T7: `nnnnn 02yz 0000 fffff` (y = 2) makes a vector of n zeros with tag z; `nnnnn 04yz irrr fffff` (y = 2) a standard matrix of n rows of r zeros (call 145); `nnnnn 4010 0000 fffff` prints n words as hexads; `nnnnn 4410 rrrr fffff` prints the lowest-level blocks of the array at f as hexads, a nonzero n the first n of them (SP64 p.III-7, SP68 p.14; for \*226, reconstruction xcwd-print-rows); anything else raises |
| \*135 | TAKE | SPIREL VII-5 | (B2) words; first address to B1, 0 if no room |
| \*136 | SAVE | SPIREL VII-6 | pushes the registers selected by (R) bits 46-54, then (R); returns through P2 |
| \*137 | UNSAVE | SPIREL VII-6 | restores what SAVE pushed; returns through P2 |
| \*202, \*204, \*230 | SQRT, LN, SIN COS | CHM 102726230 p.9 | after `use_math_stand_ins()`: argument and result in T6 (and T7) |
| \*127 | SETPM | SP68 p.84-87 | after `use_printer_stand_ins()` (call 145): (B1) = 1 sets (T7) up as 9 hexads at print position (B3), ORed, the blank (25) setting no bit, positions outside 1-108 lost, and adds 9 to (B3); (B1) = 2 prints and clears the print matrix and sets (B3) to 1; (B1) = 3 (\*225 and \*226) sets (T7) up in 18 positions as BINDC's 18 hexads (SP68 p.III-6; reconstruction bindc-form) and adds 18 to (B3); T7 is left as it was (SP68 does not preserve it); other modes raise |
| \*152 | PWRTN | SP68 p.93 | after `use_printer_stand_ins()`: (T5) × 10^(B2), (B2) in ones' complement, rounded to the nearest float; PF 0, or (T5) = 0 and PF 1 if \|(B2)\| ≥ 75 |
| \*155 | BINDC | SP68 p.94; call 137 | after `use_printer_stand_ins()`: as the 1964 layout's (reconstruction bindc-form) |

## Deferred

Nothing is deferred.
A construct waiting for work outside GENIE would be listed here and refused as `not implemented yet: CONSTRUCT (needs WHAT)` (planner's calls 64 and 65).

ACCEPT and DISPLAY were, until the console-devices project modelled the storage scope and SPIREL's SAMPLE: they compiled (call 52) and halted the run when ←INOU reached them.
They now run: DISPLAY ([choices](choices.md#display-console-devices-call-128)) through PLOT's grid, and ACCEPT ([choices](choices.md#accept-console-devices-call-129)) through SAMPLE.

## Not modelled

SPIREL's monitoring, other than the `DATA NAME` lines, is not modelled (see [Differences](differences.md)).

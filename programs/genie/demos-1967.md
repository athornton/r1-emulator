# Demo programs for 1967 GENIE

These files are new, written for the emulator in 1967 GENIE. They are not
transcriptions. Each one shows a group of language features, with the
page of the 1967 GENIE manual (`sources/102726215-05-05.pdf`, PDF pages)
that describes them. They use only 1967 GENIE, in the ASCII spelling of
`docs/genie/index.md`. Each is one definition set whose last program is
`NAME(Z).=SEQ`, so that it runs from the run tape (the register parameter
Z gets the fast frame and reads as zero: planner's calls 41 and 58).

Each demo's `demo-1967-NAME.expected.txt` holds the printer lines of a
correct run. PRINT puts scalars four to a line (1967 p.39; planner's
call 31), each name in its AP1 spelling: `y` prints `.Y`; a private name that
is a register name, `I.` in AP1 (call 42), prints as its name, `I`
(1967 p.39; call 117). TRUE prints `-0` (call 9). The expected lines are computed in
Python by `tests/genie_demo67_test.py`, independently of the emulator
(call 22), which checks that each file holds them and then runs every
demo. Floats are compared within a tolerance suited to the R1's
mantissa; integers, Booleans and text match exactly.

Run one with `r1_emulator.genie.compiler.compile_file(...,
Dialect.GENIE_1967)` and `r1_emulator.genie.run.run_1967`, passing its
data file's text if it has one, or with
`r1 genie FILE --run [--data FILE.data]`.

## `demo-1967-arith.genie`: ARITH

Arithmetic, where 1967 GENIE differs from 1964 GENIE.

- `K = M^J + M/J - 3` with M = 8, J = 2: 64 + 4 - 3 = 65, all integer
  (FXEXP for the integer power, LIB67 p.92; planner's call 40).
- `N = 2^(-1) + 2 * 3`: an integer to a negative power is 0 (1967 p.25),
  and `2 * 3`, with spaces, is a product: 6.
- `P = 1^(-2)` is 1 and `Q = (-1)^(-3)` is -1: p.25's exceptions for a
  base of 1 or -1.
- `A = -2.0^2` is -4.0: in 1967 the minus applies after the power (p.27
  rule 14). 1964 GENIE read (-2.0)^2, and the compiler comments on the
  line (planner's call 63). `B = (-2.0)^2` is 4.0.
- `C = 3*2 + 1`: `3*2` is a number with a power point, 3 × 10² (1967
  p.9; planner's call 19): 301.0.
- `D = 2.0^0.5` (FLEXP, LIB67 p.89) is √2.
- `E = |3 - 10|` is the integer 7: E is first stored into, so it takes
  the right side's type (p.96 rule 2).

## `demo-1967-types.genie`: TYPES

Declarations, Booleans and the lights.

- `REAL R,X`, `BOOLEANS T,U`, and `INFER INTEGER` (1967 p.14), which
  types names first met on the right after it.
- `LET K=3, t=TRUE`: a LET takes its type from its value (p.18).
- I, X, R, S and U are register names used as private names (p.8,
  p.48); in AP1, and so in PRINT, they are `I.`, `X.`, `R.`, `S.`, `U.`
  (planner's call 42).
- `T = 1 < 2`: a relation as a value (p.26 rule 13; call 38). `U = T*t`
  is T and t (p.25).
- `GO TO L if U` (p.32) skips `I = 0`, so I keeps K + 1 = 4.
- `L SET SL^2, not SL^3` (p.44), then `S = 1 if SL^2 and not SL^3, 0`:
  `not SL^3` is not (SL^3), since not, like unary minus, applies after
  the power (p.27 rule 16). S = 1.

The demo found two faults, fixed with tests: `not` bound tighter than
`^` (`tests/genie_parse67_test.py::test_not_after_power`), and INFER
inside a program was refused as not implemented
(`tests/genie_codegen67_test.py::test_infer_in_a_program_compiles_no_code`).

## `demo-1967-control.genie`: CTRL

Control, Booleans, recursion and commands. `tests/genie_codegen67_test.py`
runs CTRL under `Spirel1968` and reads its internals; a PRINT of its
results, after `PAGE 1`, makes it a demo with an expected printout.

- `FACTL(k).=RSEQ`: a recursive program (1967 p.16, p.84-86). FACTL and
  k are declared INTEGER in the DEFINE, so that `FACTL(5)` is the
  integer 120: a type never changes, and a mismatch is stored
  unconverted (p.14, p.29).
- `APPLY(G,y)` calls its function parameter G, and CTRL passes TWICE to
  it by name (planner's call 46). G is declared in FUNCTIONS, as a
  function parameter must be.
- `y=a+b, a=5c/d, b=6, c=b+4, d=2.0`: a compound command, coded b, c, a,
  y (p.28-29). b is first stored with the integer 6, so b and c are
  integers (p.96 rule 2): `.B +6`, `.C +10`, `.A 25.0`, `.Y 31.0`.
- A conditional equation, FOR loops with a negative step, with B3 as
  the parameter (p.101 D), nested with a labelled REPEAT that a GO TO
  reaches (p.32-34, p.76).
- `BIG = 1 < 2`: a relation as a value (p.26 rule 13; planner's call 38).
- `SET SL^3, not SL^4` (p.44), `SL^3` by LUR (p.99), `I = 7` (I is a
  private name, `I.` in AP1: planner's call 42) and `PAGE 1` (p.42).
- It prints a blank line (PAGE 1, after nothing printed), then .Y 31.0,
  .A 25.0, .B +6, .C +10, K 2.0, SUM +9, T +10, N 4.0, BIG TRUE, F5
  +120, AP 7.0, S3 +1 and I +7.

## `demo-1967-io.genie`: IODEM, with `demo-1967-io.data`

Input and output.

- `TITLE RESULTS` prints its text (1967 p.42; planner's call 35).
- `DATA M,A,B,N,C` reads five numbers (1967 p.38). The data file holds
  p.38's forms, with `*` for the power point: `328`, `46.9`, `.469*2`,
  `-5391` and `-69.*-1`. With SL14 off each item is monitored by a
  `DATA name` line (p.39).
- `PRINT M,A,B,N,C`: four scalars a line, then C.
- `PUNCH KEEP` punches the integer 17 (p.39), KEEP being declared in
  DEFINE, so an external.
- `PAGE 1` spaces the printer one line (p.42; call 36): with nothing
  printed since, the printer shows a blank line.

## `demo-1967-io-read.genie`: IOREAD

`READ KEEP` reads back the tape io punched (1967 p.39-40) and prints
`KEEP  +17`. Run it with io's punched frames after the run tape
(`run_1967(..., data_frames=punch)`).

## `demo-1967-scribe.genie`: SCRDM

Formatted output (1967 p.41, p.46; LIB67 p.132-143).

- `LINE FORMAT`, with its text on the next line,
  `ITER ddd  X=-dd.ddd  V=+d.dde-d`: three decimal dummies, the last in
  `e` form (LIB67 p.141).
- `EXECUTE SCRIBE(K, X+1.0, V, LINE)` with K = 12, X = -3.25 and V the
  3-vector (1.5, 40.0, -2.0), made by VSPACE. The expression goes
  through a temporary; the vector gives its elements in order. Five
  values fill the three dummies once, then the format starts again on a
  new line, and stops at the first dummy with no value left (LIB67
  p.140): the second line is `ITER  40  X= -2.000  V=`.
- `EXECUTE PRESCRIBE(J, J*J, SQ, 0, HEAD, 3)` for J = 1 to 4, with
  LIMIT 3. SCRIBE's two lines leave LINCT at 2, so J = 1 and 2 print
  without a heading. LINCT is then 4, over LIMIT, so J = 3 heads PAGE 1;
  a heading sets LINCT to 5 plus the title's line (LIB67 p.132-133), so
  J = 4 heads PAGE 2. A heading is three blank lines, `PAGE n` at the
  right, the title (`HEAD FORMAT`, `SQUARES`) and a blank line (planner's
  call 49).
- `CC = #END` passes over the FORMATs, which are stored in place.

## `demo-1967-matrix.genie`: MATDM, with `demo-1967-matrix.data`

Vectors, matrices and an ARRAY.

- `DATA M,V` reads a 3×3 matrix (rows, columns, then the rows) and a
  3-vector (length, then the elements) (1967 p.38).
- `MI = M^(-1)`: a matrix to the power -1 is its inverse (p.25-26 rule 10).
  `P = M*MI` is the unit matrix.
- `D = DET(M)` and `S = SOLN(M,V)` (LIB67 p.80, p.148). S is a register
  name (`S.` in AP1), and prints `S` (call 117).
- `ARRAY Q`, `EXECUTE VSPACE(Q,2)`, `Q_1 = V` and `Q_2 = TRAN(M)*V`: an
  array of two vectors (p.26 rule 12; planner's call 47). `E = (Q_2)_1`
  is the first element of the second.
- `ERASE Q,MI` frees their storage (p.35); the test checks that their
  codewords are null after the run.

M is chosen so that its inverse, determinant and the solution are exact
in binary: M = ((2, 1, 0), (0, 1, 0), (1, 0, 4)), V = (1, 2, 3). Then
P is exactly the unit matrix, D = 8.0, S = (-0.5, 2.0, 0.875) and
E = 5.0, as `tests/support/linalg.py` computes them in fractions.

## `demo-1967-complex.genie`: COMPX, with `demo-1967-complex.data`

Complex numbers (1967 p.13, p.23-27; LIB67 p.3-8).

- `COMPLEX A,B,...` declares complex scalars, `COMPLEX VECTORS VC,VD`
  complex vectors, and `COMPLEX FUNCTION SQ` a program whose RESULT is
  complex (p.14; planner's call 106). SQ's parameter Y is declared
  COMPLEX, so it counts as two (p.83).
- `A = 3.0+/4.0` and `B = 1.0-/2.0`: `+/` joins a real and an imaginary
  part, and `-/` is `+/` with the imaginary part negated (p.23; call
  105).
- `G = A+B`, `H = A-B`, `P = A*B`, `Q = A/B` and `N = -A`: CADD, CSUB,
  CMPY and CDIV, and an inline negation (calls 98 and 104).
- `C2 = B^K` with K = 3, `CH = A^0.5` and `CZ = A^(0.0+/1.0)`: CXEXP,
  CFEXP and CCEXP, the three complex powers (LIB67 p.79, p.46, p.37).
  `A^0.5` is 2+i.
- The maps: `CONJ(A)`, `POLAR(A)` (r+/θ, 0 ≤ θ < 2π), `CARTN` of that,
  which gives A back, `ITIMES(A)` (iA), and `RE(A)`, `IM(B)` and
  `MOD(A)`, which are real (LIB67 p.60, p.131, p.31, p.97, p.136, p.94,
  p.117).
- `S1 = SQ(B)` and `W1 = SQ(G-(0.0+/1.0)) + 2.0` call the complex
  function with a named and a computed argument; its result comes back
  in CMPLX (p.87).
- `PRINT` puts each complex scalar as two items, the real part under its
  name and the imaginary part under ditto, `←←←←←` (p.39-40; call 100).
- `DATA V,W` reads two real vectors; `VC = V+/W` makes a complex vector
  (CMCON), and `VD = CONJ(VC)*(0.0+/2.0)` maps it with MCONJ and scales
  it by a complex scalar (CSMMP). A complex vector prints as its real
  block, then its imaginary block under ditto.

The expected values are Python's complex arithmetic: `a**0.5` and
`a**1j` are the principal values, as LIB67's pages give them for these
arguments.

## `demo-1967-library.genie`: LIBRY, with `demo-1967-library.data`

The 1967 library's statistics, filters, storage routines, FFT and PLOT
(LIB67).

- `DATA A,EX,OB,F,M,Q` reads five vectors and a 2×2 matrix.
- `MEAN(A)` and `STNDV(A)` of A = (2, 4, 4, 4, 5, 5, 7, 9): 5.0 and 2.0,
  the divisor being n (p.109, p.150; planner's call 81).
- `MAX(A)` and `MIN(A)` give the index of the largest and the smallest
  element, an integer: 8 and 1 (p.104, p.112; call 80).
- `CHISQ(EX,OB)` with EX five 10s and OB = (12, 8, 10, 13, 7):
  Σ (OB−EX)²/EX = 2.6; `QCONF(EX,OB)` is Q(2.6 | 4) = e^−1.3 (1 + 1.3)
  (p.47, p.134; call 82).
- `C = CONVL(F,A)` with the filter F = (1, 0.5): the filter reversed,
  C_j = F₁A_(j+1) + F₂A_j, of length 8 − 2 + 1 = 7 (p.62; call 86).
- `P = ORTHOG(M)` of M = ((3, 4), (1, 0)): the rows made orthonormal in
  order, ((0.6, 0.8), (0.8, −0.6)) (p.127; call 88).
- `D = A`, `EXECUTE VREV(D)`: D reversed in place (p.155).
- `E = F`, `EXECUTE MINSERT(2,2,E)`: two zeros become elements 2 and 3
  (p.114).
- `H = Q +/ (0.0*Q)` with Q = (1, 2, 3, 4), `EXECUTE FFT(H,4.0,TRUE)`:
  (1/4) Σ Q_k e^(−i2πjk/4) = (2.5, −0.5+0.5i, −0.5, −0.5−0.5i) (p.85;
  call 91).
- `EXECUTE PLOT(Z,A)` plots A against its index on one page: 108
  positions across, 60 lines down, max at the top, a `*` for each point
  and no axes (p.129-130; call 90).

## `demo-1967-console.genie`: CONSL, with `demo-1967-console.typed`

The console devices: the storage scope and the typewriter (1967
p.40-43).

- `DISPLAY A,N` writes A = 1.5 and N = 2 on the scope, a line each: the
  name in six columns, then the value, a float in \*120's form
  `+1.500000000000+00` (reconstruction `display-layout`).
- `ACCEPT A,N` takes a line typed at the console typewriter (p.43). The
  `.typed` file holds `2.5, 12`, as `--typewriter` types it; on the web
  panel, type it when the blue light comes on. With SL14 off, each item
  prints `ACCEPT name`.
- `DISPLAY A,N` again: the scope is erased first, so it shows only 2.5
  and 12.
- `B = A*N` is 30.0, and `PRINT A,N,B` prints the three.

Run it with
`r1 genie demo-1967-console.genie --run --typewriter demo-1967-console.typed`,
which prints DISPLAY's lines as `scope: ...` and the typed line as
`typed: 2.5, 12` as they come, or on the panel with
`r1 panel demo-1967-console.genie`. `tests/genie_demo67_test.py` also
checks those echoed lines.

## `demo-1967-scope.genie`: PLOTS, with `demo-1967-scope.data`

SCOPE, the oscilloscope plotter (102726235 p.48-49, with \*123's options
p.30-31), loaded with the run because PLOTS calls it.

- `DATA XS` reads 65 values, −4 to 4 in steps of 0.125, which are exact
  in binary, so the labels show `-4.000+00` and `+4.000+00`. `YS = XS`
  and `CS = XS` make two vectors of the same length, and the loop fills
  them with SIN and COS.
- `EXECUTE SCOPE(XS,+2501,+3133,YS,4)` plots YS against XS. Rx = 2 takes
  X from its minimum to its maximum, and Ry = 5 makes Y's range ±1, the
  symmetric range rounded to 2. A = 3, G = 1 and Lx = Ly = 3 draw both
  axes, the grid and all four labels.
- `EXECUTE SCOPE(+2501,+0000,CS,3)` plots CS against its index on the
  same picture, data only. Rx = 2 maps the index 1-65 onto the same
  width as XS, so the cosine lines up with the sine. No GENIE
  statement advances the film, so the two plots share one frame.

The run prints only `DATA XS`. The picture is one frame of 961 points:
65 + 65 data points, an 11 × 11 grid, two axes of 128 dots and 454 dots
of label. Run it with
`r1 genie demo-1967-scope.genie --run --data demo-1967-scope.data --scope DIR`,
which writes the frame to DIR, or on the panel with
`r1 panel demo-1967-scope.genie --data demo-1967-scope.data`.

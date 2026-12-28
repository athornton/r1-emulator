# Demo programs for 1964 GENIE

These files are new, written for the emulator in 1964 GENIE. They are not
transcriptions. Each one shows a group of language features, with the
page of the GENIE manual (`sources/102726212.pdf`, "Notes on the Genie
compiler", PDF pages) that describes them. Each is one definition set
with a top-level program `NAME(DUMMY).=SEQ`, so that it runs from a run
tape (1964 p.57; the dummy parameter gets T7 = 0). They use only 1964
GENIE, in the ASCII spelling of `docs/genie/index.md`.

Each demo's `demo-1964-NAME.expected.txt` holds the printer lines of a
correct run (scalar PRINT, planner's call 9: the name in its AP1
spelling, so `h` prints `.H`, then the value). Floats are compared
within a tolerance suited to the R1's mantissa, so a printed
`+7.999999999998e+00` matches the expected `+8.000000000000e+00`;
integers, Booleans and text match exactly. `tests/genie_demo_test.py`
runs them all.

Run one with `r1_emulator.genie.compiler.compile_file` and
`r1_emulator.genie.run.run_1964`, passing io its data file's text.

## `demo-1964-arith.genie`: ARITH

Integer and float arithmetic.

- `K = M^J + M/J - 3` with M = 8, J = 2: 64 + 4 - 3 = 65, all integer.
- `N = 2^(-1) + 2 * 3`: an integer to a negative power is 0 (1964 p.21),
  and `2 * 3`, with spaces, is a product: 6.
- `A = -2.0^2` is 4.0 and `B = -(2.0^2)` is -4.0: the minus binds to the
  base (1964 p.22).
- `C = M/2.0 + 3*2`: the integer M is converted for the float divide,
  and `3*2` is a number with a power point, 3 × 10² (1964 p.39): 304.0.
- `D = 1.5*2 - .5`: 150.0 - 0.5 = 149.5.
- `E = 2.0^0.5` (*216, float power) is √2; `G = 2^3.0` (*216 again,
  integer base) is 8.0.
- `F = |3 - 10|` is the integer 7.

## `demo-1964-functions.genie`: FUNCS

Functions, programs and LET.

- `f(x,y)=3ax+a^2y, a=2+x`, a one-line function with an auxiliary
  equation (1964 p.13), called implicitly in `h = k f(m,n)`: with m = 1,
  n = 2, a = 3 and f = 9 + 18 = 27, so h = 54.0.
- `HALF(Y)`, a function program setting RESULT, called explicitly in
  `BETA = HALF(PI)`. Its one parameter, passed in T7, is kept in
  ←T7ST.
- `TWICE(OUT,IN)`, a program run by EXECUTE (1964 p.30): plainly, with a
  condition (`if K < 2`, false, so `TWICE(V, 2.5)` runs: V = 5.0), and as
  a compound with auxiliary equations (`x = 2a/b`, so UU = 3.0).
- LET forms (1964 p.15-16): a float constant (PI), an integer constant
  (K = 3), an octal constant (MASK = +777, printed as 511), a Boolean
  (t), a name (ALPHA stands for BETA, so W = 2 × 1.570795 = 3.14159) and
  a register (COUNT is B5, so J = K + 4 = 7).
- `M = 1 if t, 0`, a conditional on a LET Boolean: 1.

## `demo-1964-control.genie`: CTRL

Task 6's control program, with a PRINT of its results added before END.

- A compound with auxiliary equations, reordered so that each is coded
  after the ones it uses (1964 p.19): b = 6, c = 10, a = 25.0, y = 31.0.
- A conditional command: K = 2.0.
- `FOR J = 5,-2,1`, a negative step: SUM = 5 + 3 + 1 = 9.
- `FOR B3 = 1,1,4`, a loop on a B register: T = 10.
- Nested loops, and `CC = #NEXT if L = 3` jumping to a labelled REPEAT:
  N = 4.0.
- `CC = #SKIP if SUM /= 9`, not taken: P = 1.0, Q = 2.0.

## `demo-1964-booleans.genie`: BOOLS

Boolean operators and the lights.

- With P TRUE and Q FALSE: `P+Q` (or) is true, `P*Q` (and) false, `P-Q`
  true, `P/Q` false and `not P` false (1964 p.84-85). Each is tested with
  `Ki = 1 if Ri, 0`.
- An AP2 `SLN +00004` turns on sense light 13, tested by `SL^13`; an AP2
  `ILN +40000` turns on indicator light 1, tested by `IL^1`.
- `SL^12 or P and not Q`: light 12 is off, but `P and not Q` is true.
- `NEO` (no exponent overflow) is true.

It prints K1 to K9: +1 +0 +1 +0 +0 +1 +1 +1 +1.

## `demo-1964-io.genie`: IODEM, with `demo-1964-io.data`

Input and output.

- `DATA M,A,B,N,C` reads five numbers from the tape (1964 p.31). The data
  file holds the manual's example forms: `328`, `46.9`, `.469e2`,
  `-5391` and `-69.e-1`, one per line. With SL14 off, each item is
  monitored by a `DATA name` line (1964 p.32). PRINT then prints them.
- `MESS1 BCD TEMPUS FUGIT` and `EXECUTE CONTROL(2,+4010,0,MESS1)` print
  the text (1964 p.36).
- `CONST NUMBERS 36.5, -2.8, 6, +774777` assembles constant words
  (1964 p.35); AP2 lines `CLA CONST+1` and `STO XC` copy -2.8 to XC,
  which is printed. (-2.8 is not exact in binary: it prints
  `-2.799999999999e+00`, the same as the expected value.)
- `PUNCH KEEP` punches the integer 17, KEEP being declared in DEFINE.

## `demo-1964-io-read.genie`: IOREAD

`READ KEEP` reads back the tape io punched (1964 p.33) and prints
`KEEP  +17`. Run it with io's punched frames after the run tape
(`run_1964(..., data_frames=punch)`).

## `demo-1964-matrices.genie`: MATS, with `demo-1964-matrices.data`

Vectors and matrices (1964 p.14, p.21-24, p.55-56, p.78, p.82-83).

- `DATA A,B,V,W,J,E,K` reads two 2 × 2 matrices, A = (1 2 / 3 4) and
  B = (0 1 / 1 0); two vectors, V = (1, 2, 3) and W = (0.5, 0.25, 4);
  an integer vector J = (1, 2, 3); E = (2 1 / 1 1); and an integer
  2 × 3 matrix K = (1 2 3 / 4 5 6). A matrix's data is its rows and
  columns, then the rows (1964 p.31-32).
- `C = A + B` (\*221) is (1 3 / 4 4); `D = A * B` (\*223) is (2 1 / 4 3).
- `G = (A+B)*(A-B)` keeps A+B in a temporary on the B6-list while A−B is
  made (1964 p.24, p.82): (7 13 / 12 20).
- `P = V - W` (\*222) is (0.5, 1.75, −1); `H = J + V` floats the integer
  J in U\* (\*220 then \*231), never in place: (2, 4, 6).
- `DOT = V * W`, two vectors' product, is the scalar 13.
- `EI = INV(E)` (\*224) is (1 −1 / −1 2), and `T = TRAN(K)` (\*225) is
  K's transpose, still integers: (1 4 / 2 5 / 3 6).
- `ATA = TRAN(A) * A` uses TRAN inside a formula: (10 14 / 14 20).
- `F = TWICE(A)` calls a `MATRIX FUNCTION` program whose
  `RESULT = ARG + ARG` is left in U\* (1964 p.78), where the caller
  takes it: (2 4 / 6 8).

## `demo-1964-scope.genie`: PLOTS, with `demo-1964-scope.data`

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
  width as XS, so the cosine lines up with the sine. 1964 GENIE has no
  way to erase the screen or advance the film, so the two plots share
  it.

The run prints only `DATA XS`. The picture is one frame of 961 points:
65 + 65 data points, an 11 × 11 grid, two axes of 128 dots and 454 dots
of label. Run it with
`r1 genie demo-1964-scope.genie --era 1963 --run --data demo-1964-scope.data --scope DIR`,
which writes the frame to DIR. The panel runs only 1967 GENIE, so
`demo-1967-scope.genie` is the one to watch there.

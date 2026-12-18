# Drivers and data for the 1967 GENIE programs

These files are new, written for the emulator in 1967 GENIE. They are not
transcriptions. A driver is a program that can be run from a run tape: it
has one dummy parameter, which gets T7 = 0 (planner's call 58). The data
and the expected results are ours (planner's call 22).

Run a driver with `r1_emulator.genie.run.run_1967`, or with
`r1 genie FILE --run --data DATA` (no `--era`, or `--era 1966` or `1968`).

## `1967-scalars-driver.genie`: RUNSC

Exercises the scalar library and scalar I/O. `RUNSC(Z)` has the fast
dummy parameter Z (planner's call 41). It reads `DATA A,K`, then computes
and prints:

- `SQ = SQR(A)`, `EX = EXP(1.0)`: the library functions by name (LIB67
  p.4);
- `FX = FIX(-2.5)`: −3, halves rounded up in absolute value (LIB67 p.88);
- `KINV = K^(-1)`: 0, an integer to a negative power (1967 p.25; FXEXP,
  LIB67 p.92);
- `ONE = 1^(-3)` and `MONE = (-1)^(-3)`: 1 and −1 (1967 p.25);
- `P = 2.0^K`: 8.0, by FLEXP (LIB67 p.89).

FX, KINV, ONE, MONE and K are declared INTEGERS; the rest are real (1967
p.14).

`1967-scalars.data` holds `2.0` and `3`, one per line (decimal data, 1967
p.38). With SL14 off, each DATA item is monitored by a `DATA NAME` line
(1967 p.39), and PRINT puts scalars four to a line (planner's call 31). A
correct run prints:

```
DATA A
DATA K
A     +2.000000000000e+00  SQ    +1.414213562373e+00  EX    +2.718281828459e+00  FX    -3
KINV  +0                   ONE   +1                   MONE  -1                   P     +8.000000000000e+00
```

Floating results match within the tolerance of `assert_printout`; FLEXP
computes by LOG and EXP, so P prints as `+7.999999999998e+00`.

## `1967-pfit-driver.genie`: RUNPF

Runs PFIT (`1967-pfit.genie`, 1967 p.55-64). `RUNPF(Z)` reads `DATA
MC,XD,YD,WG`, makes COEFS (CF) a vector of MC zeros with `EXECUTE
VSPACE(CF,MC)` (PFIT takes COEFS's length as the number of coefficients,
line 10), calls PFIT, and prints `CF,YC,RS,SQ,SG`. XD and SG are
matrices and YD, CF, YC, RS and WG vectors, declared in the driver's
DEFINE; SQ is a real scalar external (1967 p.14).

Data (ours, planner's call 22), one number a line; a matrix is its rows
and columns, then its rows; a vector its length, then its elements
(1967 p.38):

- `1967-pfit.data`: MC = 3; XD 2 x 6, row 1 all 1.0 and row 2 the
  abscissae 0.0, 0.5, 1.0, 1.5, 2.0, 2.5; YD = 1.1, 1.4, 2.2, 3.4, 4.9,
  7.1; WG = 1.0, 1.0, 2.0, 1.0, 0.5, 1.0. XD has 2 rows and COEFS 3
  elements, so PFIT extends XD by a row of squares (its AP2 block, lines
  14-40, and lines 41-45): a quadratic fit.
- `1967-pfit-linear.data`: MC = 2, the same points. j = 0, so PFIT jumps
  to WATE past its AP2 block (line 13): a straight line.

The printer gets the four `DATA` lines (SL14 off, 1967 p.39), then CF,
YC and RS as vectors, SQ, and SG as a matrix (planner's call 31).

`tests/genie_programs67_test.py` compares the printout with a
line-by-line replica of PFIT in exact arithmetic (`pfit_reference`),
which keeps line 65's `+` (planner's call 39), and checks CF against the
weighted least-squares fit from the normal equations. The replica starts
from the data as R1 words (1.1 is not one). Results agree within
`assert_printout`'s relative tolerance and an absolute one of 1e-11: the
R1 holds a value to about 2^-40 of it, and RESID = YDATA - YCALC
cancels.

The quadratic run goes through PFIT's AP2 block, whose line 26 is read
`#B4+B3+1` (see `1967-pfit.md`); the linear run does not reach it.

## `1967-example3.data`: data for EXAMPLE3

EXAMPLE3 (`1967-example3.genie`, 1967 p.65-74) is its own driver: run
`EXAMPLE3` with `1967-example3.data`. It holds two sets of X0, Y0, Z0
and XE, one number a line (ours, planner's call 22):

- `0.0, 0.0, 0.1, 0.5`: y(0) = 0, y'(0) = 0.1, to x = 0.5;
- `0.0, 0.1, 0.0, 0.2`: y(0) = 0.1, y'(0) = 0, to x = 0.2. F is
  `ZZ(...)`, so y'' stays 0 and the integration leaves Y and ZED as they
  were.

Both stay finite through ADAMS as printed (checked with the replica). The
program's `SLN +00002` (listing line 14) turns SL14 on, so DATA prints no
monitoring lines (1967 p.39). The driver loops until the data ends, so
the run stops with `GENIE: DATA: the data tape ended` (planner's call
50), after printing:

```
M        H             X0               Y0               Z0
6     0.0100           0.00000          0.00000          0.10000
                       0.51000          0.69197          3.62888

6     0.0100           0.00000          0.10000          0.00000
                       0.21000          0.10000          0.00000

```

Each set ends with the blank line of `SPA #7` (listing line 25). X is 0.51, not
0.5: ADAMS runs R + 1 = 51 steps of 0.01 (`FOR J=1,1,R+1`).
`tests/genie_programs67_test.py` compares the printout with SCRIBE's
lines for a line-by-line replica of ADAMS (`adams_reference`), and X, Y
and ZED with the replica within 2e-11.

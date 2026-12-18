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

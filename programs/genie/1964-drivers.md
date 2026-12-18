# Drivers and data for the 1964 GENIE programs

These files are new, written for the emulator in 1964 GENIE. They are not
transcriptions: the historical programs (`1964-poly.genie`,
`1964-subr.genie`, `1964-newtn.genie`) stay exactly as written, and a
driver is a separate program that calls one of them, so that it can be
run from a run tape (1964 p.57). Each driver has one dummy parameter, as
every program run from the run tape does (it gets T7 = 0).

Run a driver with the program it calls, for example with
`r1_emulator.genie.run.run_1964`, entry the driver's name.

## `1964-poly-driver.genie`: RUNPO

Calls POLY (`1964-poly.genie`, SP64 p.97-100) four times. Each time it
reads Q with DATA, turns on one sense light with an AP2 `SLN` (light 1,
2, 3, then none), executes `POLY(P,Q)` and prints P. POLY turns the light
off again.

`1964-poly.data` holds the four values of Q: 1.5, 2.0, 0.5 and 3.0, one
per line (decimal data, 1964 p.31). With SL14 off, each DATA item is
monitored by a `DATA Q` line. A correct run prints:

```
DATA Q
P     +2.500000000000e+00
DATA Q
P     +1.500000000000e+01
DATA Q
P     +1.875000000000e+00
DATA Q
P     +1.875000000000e+00
```

- SL1, Q = 1.5: P = Q+1.
- SL2, Q = 2.0: TWO has no jump to END, so POLY falls into THREE and P
  = 8+4+2+1 = 15 (see `1964-poly.md`).
- SL3, Q = 0.5: P = Q³+Q²+Q+1.
- No light: POLY jumps to END and P keeps its last value.

All sense lights are off at the end.

## `1964-remnd-driver.genie`: INT and RUNRE

REMND (`1964-subr.genie`, 1964 p.61) calls INT, "the largest integer
contained in a number" (1964 p.59), which the user had to supply; its
listing does not survive. This file supplies it, with FIX (*217), and
RUNRE, which prints REMND(7.0, 2.0) and REMND(-1.25, 0.5): RX = 3.5 −
INT(3.5) = 0.5 and RY = −2.5 − INT(−2.5) = 0.5.

## `1964-subr-driver.genie`: INT and RUNSU

Runs SUBR (`1964-subr.genie`, 1964 p.61). It declares `VECTORS A,B,C,D`
and `FUNCTIONS SUBR,INT`, supplies INT as `1964-remnd-driver.genie`
does, and defines RUNSU. RUNSU reads SC, A and B with DATA, then
executes `SUBR(SC,A,B,C,D)`. SUBR makes C (its SCNT) and D (its VPRIME)
with VSPACE and prints SCLR, DPROD, V1, SCNT and VPRIM.

A vector on a data tape is its length n and then its n elements (1964
p.31):

| File | SC | A | B |
|---|---|---|---|
| `1964-subr.data` | `2.0` | `3, 0.5, 1.0, 2.0` | `3, 0.25, -2.0, 0.01` |
| `1964-subr-low.data` | `2.0` | `3, 0.5, 3.14159265, 1.0` | `3, 0.25, -2.0, 0.01` |

With `1964-subr.data`:

- DPROD = 0.125 − 2 + 0.02 = −1.855.
- V1 = (1, 2, 4).
- SCNT = (sec 1, sec 2, sec 4).
- VPRIME = (0.25, 2.0, 0). The last element is the integer 0, which
  prints as `+0`.

With `1964-subr-low.data`, V1_2 = 6.2831853 is within 0.001 of 4·HALFPI.
So SUBR takes LOW, which sets SCNT_2 = 0 and turns on SL1, and it skips
the second section. VPRIME is never made, so it prints its name only.
OMIT turns SL1 off again. `tests/genie_programs_test.py` checks both runs
against a Python reference that follows SUBR line by line.

## `1964-newtn-driver.genie`: RUNNE

Runs NEWTN (`1964-newtn.genie`, 1964 p.71-72). It declares
`VECTORS C,G,POFR` and `FUNCTION NEWTN`. RUNNE reads C and G, executes
`NEWTN(C,G)` and prints G and POFR. POFR is external in both programs,
and NEWTN makes it with VSPACE.

`1964-newtn.data` holds C = (−3.0, 2.0), the coefficients of
x² − 3x + 2, and the guesses G = (0.8, 3.3). The roots are 1 and 2. p.71
says COEF is one vector of length n (see `1964-newtn.md` for the
one-subscript reading of line 15). So C is a vector here, where the
plan had a matrix of two polynomials. A correct run prints G ≈ (1, 2),
and POFR values near 0. `tests/genie_programs_test.py` compares them
with a Python replica of NEWTN.

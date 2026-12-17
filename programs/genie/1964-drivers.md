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

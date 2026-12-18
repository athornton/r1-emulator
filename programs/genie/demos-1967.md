# Demo programs for 1967 GENIE

These files are new, written for the emulator in 1967 GENIE. They are not
transcriptions. Each one shows a group of language features, with the
page of the 1967 GENIE manual (`sources/102726215-05-05.pdf`, PDF pages)
that describes them. They use only 1967 GENIE, in the ASCII spelling of
`docs/genie.md`.

## `demo-1967-control.genie`: CTRL

Control, Booleans, recursion and commands. `tests/genie_codegen67_test.py`
runs CTRL under `Spirel1968` and reads its internals.

- `FACTL(k).=RSEQ`: a recursive program (1967 p.16, p.84-86). FACTL and
  k are declared INTEGER in the DEFINE, so that `FACTL(5)` is the
  integer 120: a type never changes, and a mismatch is stored
  unconverted (p.14, p.29).
- `APPLY(G,y)` calls its function parameter G, and CTRL passes TWICE to
  it by name (planner's call 46). G is declared in FUNCTIONS, as a
  function parameter must be.
- `y=a+b, a=5c/d, b=6, c=b+4, d=2.0`: a compound command, coded b, c, a,
  y (p.28-29).
- A conditional equation, FOR loops with a negative step, with B3 as
  the parameter (p.101 D), nested with a labelled REPEAT that a GO TO
  reaches (p.32-34, p.76).
- `BIG = 1 < 2`: a relation as a value (p.26 rule 13; planner's call 38).
- `SET SL^3, not SL^4` (p.44), `SL^3` by LUR (p.99), `I = 7` (I is a
  private name, `I.` in AP1: planner's call 42) and `PAGE 1` (p.42).

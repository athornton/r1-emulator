# Machine era: design

Date: 2026-12-07. Status: approved in conversation.

## Intent

The R1 changed over its life: orders, registers, devices and memory were
added and removed, so manuals and programs from different years disagree.
The emulator follows BMO (January 1962) and adds later orders, which makes
the 1961 hardware tests misbehave in three documented ways. An `era` option
gives "the machine as it was in year N" where the sources say how it
differed. With no era, the machine stays what it is now: the most compatible
superset.

## Goals

- `Machine(era=YEAR)` and `r1 run --era YEAR`. Default `None` = superset,
  which is today's behaviour exactly (no test changes needed).
- One module (`src/r1_emulator/era.py`) holds every era-dependent rule, each
  with its date range and source, so `docs/isa.md` can cite it.
- Rules:
  - Before 1962 (the 1961 hardware tests, `docs/isa.md` "Differences in the
    1961 programs"):
    - X is at 77774 and P2 at 77775 (BMO swapped them).
    - 77777 is an ordinary memory word, not FT.
    - Class 5 orders with the immediate bit take (M), not M.
  - Memory: 8K (to 17777) before 1966, 24K (to 57777) from 1966
    (Iliffe 2017; SPIREL 1967-68 lists E for 8K/16K/24K). Only with an era.
  - Magnetic tape orders exist from 1963 (BMO Class 6 supplement, July
    1963). Before that they halt UNIMPLEMENTED as they used to.
- Conflicts: the default follows BMO, since almost all surviving software is
  from 1962 or later.
- Tests: under `era=1961`, A-gating program 20 loops (obeys its word at
  77777), the adder test prints `ERROR` exactly, and the counting programs
  36-43 count the registers their notes name.

## Non-goals

- Dating each AL68 order: AL68 says only "after 1962". They stay on in every
  era.
- A 1968 rule for open question 20: no source; keep the xfail.
- Era selection for `asm`/`disasm`.

## Approaches

1. One `Era` value object with a property per rule, read by `Machine`
   (chosen): rules in one place, cheap checks, easy to cite.
2. Separate `Machine` subclasses per era: duplicates behaviour and multiplies
   with each rule.
3. Feature flags set one by one: flexible, but loses the "state of the
   machine at a date" meaning the user asked for.

## Decided calls (INFERRED where noted)

- Access to memory that the era's machine does not have halts with
  `Halt.HANG` and a detail naming the address. **INFERRED**: no source says
  what an 8K R1 did with a larger address.
- Era is an `IntEnum` of the years the sources describe (1961, 1962, 1963,
  1966, 1968; changed from a plain int at review), and the rules live in
  `EraRules`. Rules compare `era < N` / `era >= N`.

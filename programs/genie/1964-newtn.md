# NEWTN, 1964 GENIE Example II

- Source: `sources/102726212.pdf` (*Notes on the Genie compiler*, January
  1964), PDF page 72: the source listing. Page 71 describes the program.
  No compile listing survives.
- `1964-newtn.genie` is the source in the ASCII spelling of `docs/genie.md`.

## What it does

From p.71: NEWTN(COEF,GUESS) refines the roots of the polynomial
P(X) = X^n + A(n-1)X^(n-1) + ... + A(1)X + A(0) by a variant of Newton's
method (a secant step). COEF is a vector of length n holding the
coefficients A(n-1), ..., A(0); GUESS holds n approximate roots and gets
the refined ones; POFR gets P at the next-to-last iterate of each root.
The first two iterates are the guess and 1.001 times the guess, and at
most 20 iterations are done.

## Transcription notes

- **Listing line 15 (file line 12), `FN = COEF_(J,M)+FN*GA`: the
  subscript is uncertain.** This transcription keeps the planner's
  reading, two subscripts J and M with a faint comma. One product
  subscript J·M would run past a vector of length L, so it is read as
  two; COEF is then used as a matrix although it is declared VECTOR,
  which 1964 p.22 rule 9 allows ("any operand may be subscripted by as
  many as five integer operands").

  Evidence against it, found while transcribing:
  - At 8× magnification the subscript shows a plain vertical stroke and
    then `M`. The stroke has no hook at its foot, unlike every `J` on the
    page (GUESS_J, POFR_J, `FOR J`), and no comma is visible. It is
    shaped like the page's `1` (as in `1,1,L`).
  - p.71 says COEF is "of length n", the coefficients of one polynomial,
    and FN starts at 1.0, so the loop over M is Horner's rule for P(GA)
    with `FN = COEF_M + FN×GA`.

  So the line may read `COEF_(1M)` (1×M, that is COEF_M) or `COEF_M`
  with a stray mark. Either runs the method p.71 describes; `COEF_(J,M)`
  indexes a vector with two subscripts. This is reported to the
  controller for a decision; the file follows the plan until then.
- Listing line 4 prints `NEWTN(COEF,GUESS).= SEQ` with a space after
  `.=`; the file keeps it (spaces are ignored outside names and numbers,
  1964 p.39). A stray `:` before COEF is printing noise.
- `FN×GA` uses the multiplication sign; in ASCII it is `FN*GA`.
- `GA = 1.001GA` is implied multiplication of a number and a name.
- `GA = GA-FN(GA-GO)/DELF`: FN is not a function, so `FN(GA-GO)` is
  FN × (GA-GO).

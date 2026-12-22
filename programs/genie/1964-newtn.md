# NEWTN, 1964 GENIE Example II

- Source: `sources/102726212.pdf` (*Notes on the Genie compiler*, January
  1964), PDF page 72: the source listing. Page 71 describes the program.
  No compile listing survives.
- `1964-newtn.genie` is the source in the ASCII spelling of `docs/genie/index.md`.

## What it does

From p.71: NEWTN(COEF,GUESS) refines the roots of the polynomial
P(X) = X^n + A(n-1)X^(n-1) + ... + A(1)X + A(0) by a variant of Newton's
method (a secant step). COEF is a vector of length n holding the
coefficients A(n-1), ..., A(0); GUESS holds n approximate roots and gets
the refined ones; POFR gets P at the next-to-last iterate of each root.
The first two iterates are the guess and 1.001 times the guess, and at
most 20 iterations are done.

## Transcription notes

- **Listing line 15 (file line 12), `FN = COEF_M+FN*GA`: one subscript.**
  The subscript is printed as a plain vertical stroke followed by `M`.
  The stroke is a lister mark, not `J` (it has no hook at its foot,
  unlike every `J` on the page) and not `1`. The reading rests on two
  pieces of evidence:
  - The same stroke-then-M appears on listing line 5, in the
    declaration `INTEGERS J,K,L,M`, where it can only be `M`.
  - p.71 says COEF is a vector "of length n" holding the coefficients
    A(n-1), ..., A(0) of one polynomial. With FN starting at 1.0, the
    loop over M is Horner's rule for P(GA): `FN = COEF_M + FN×GA`.

  The plan first read the line as `COEF_(J,M)`, with a faint comma. That
  reading would index a vector of length L with two subscripts, and the
  page does not support it.
- Listing line 4 prints `NEWTN(COEF,GUESS).= SEQ` with a space after
  `.=`; the file keeps it (spaces are ignored outside names and numbers,
  1964 p.39). A stray `:` before COEF is printing noise.
- `FN×GA` uses the multiplication sign; in ASCII it is `FN*GA`.
- `GA = 1.001GA` is implied multiplication of a number and a name.
- `GA = GA-FN(GA-GO)/DELF`: FN is not a function, so `FN(GA-GO)` is
  FN × (GA-GO).

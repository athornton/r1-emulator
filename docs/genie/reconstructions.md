# Reconstructions

The R1 is a broken vessel.
The fragments that survive, the manuals and the compile listings, give its dimensions and techniques and some of its glaze; the missing pieces are filled in so that it holds water.
A museum makes such infill a different colour.
This project's colour is a marker (planner's call 113).

**What is marked.**
A reconstruction is behaviour that a program, or its printed or punched output, could tell apart from the original's, where no surviving source says what the original did.
It was inferred from a routine's name, its stated purpose, or the rest of the system.
The code that makes it carries a comment or docstring line

```text
RECONSTRUCTION <id>: <what>. Evidence: <pages>. Ours: <what we chose>.
```

Each id is defined once in `src/`; elsewhere the code names it in lower case, as `(reconstruction <id>)`.

**What is not marked.**
A documented behaviour done our own way, where the original's way does not matter to a program, is a stand-in, not a reconstruction: the Python bodies of MADD and the other routines, the loader written in Python, STEX's bookkeeping.
Those are listed in [What runs as a stand-in](stand-ins.md#what-runs-as-a-stand-in).
The other places where we chose because the manuals were silent are the [planner's calls](choices.md).

**What a run says.**
A run records each reconstruction it uses, where the reconstructed behaviour runs (planner's call 114).
`r1 genie --run` then ends, after the run's output and any `halted:` line, with a line on standard error:

```text
r1 genie: this run used reconstructed parts: print-layout-1967, run-tape-reader, save-frame-1968 (see docs/genie/reconstructions.md)
```

`genie.run.RunResult.reconstructions` holds the same set.
Every 1967 run uses `run-tape-reader`.
The compile-time reconstructions, `io-parameter-word`, `unlike-shape-relation`, `title-as-scribe` and `page-orders`, shape the compiled code and are listed here only, not reported by a run.

| id | what | evidence | ours | planner's call |
|---|---|---|---|---|
| `io-parameter-word` | how an I/O command's parameter word addresses its item | SUBR's listing (1964 p.65, words 202-206) shows parameter words, a name in printer hexads and an address field; LIB67 p.164: "name in BCD and addressing information"; no page says how the field is read | name in bits 1-30, blank 25 filling it; bits 31-54 an order's address field: `*PF+(k-1)` for a scalar parameter, `PF+(k-1)` for a non-scalar one, the label of an internal scalar, an external's reference word, known by its name | 8 |
| `print-layout-1964` | the lines PRINT makes in 1964 GENIE | 1964 p.32: PRINT labels each item by its name, with no layout; SP64 p.21: SPIREL's decimal print forms; BMO XI-5: exponent field +0 is an integer | the name in six columns, then `+4.690000000000e+01` or `+d...` (`-0` for minus zero); vectors and matrices a name line, then up to five numbers a line in 19 columns, led by the octal index (`i,j` for a matrix); a null codeword prints its name only; Booleans print as integers; AP1 spelling | 9 |
| `error-halts` | what a runtime routine does with an error no page covers | the 1964 notes name the routines and what they compute (1964 p.14, p.54-55), not their errors; LIB67 p.4-5 and the routines' pages give only the library's listed errors | the run stops, `Halt.HANG` with the detail `GENIE: <message>`, the message ours unless it cites a page; the printed lines are kept | 13 |
| `unlike-shape-relation` | what a relation between a scalar and a non-scalar compiles to | ADAMS line 105, `CC=#NSHIFT if J=C` (1967 p.69), relates a scalar to a vector, and its listing goes on to END (p.72-74); mismatches are commented and compiled (p.29, p.96); relations compare scalars (p.26) | a comment, `comparing unlike shapes: ...`; `=` compiles as FALSE and `/=` as TRUE; the orderings are errors | 23 |
| `run-tape-reader` | where the 1968 run-tape reader and its stop are, and how the entry program is entered | SP68 p.13 marks 21 and 22 "not used"; p.14 makes 20 CHECK and 11-20 traps; p.24 does not give the entry program's PF and T7; in 1964 the reader is at 20 (1964 p.57) | the reader is at 21 and its HTR at 22; the entry program gets T7 = 0 and PF = 21, and returns to the reader | 25, 58 |
| `save-frame-1968` | where SAVE puts what it saves, and SAVE and UNSAVE at the ends of the B6-list | SP68 p.89: 12 (octal) words, the registers "from right to left (i.e., PF saved first)", then (R); p.90: UNSAVE restores, decrements B6 by 12 (octal), clears the T-flags; nothing on unselected registers or a full or empty list | PF, B5, B4, B3, B2, B1, T6, T5, T4 at B6+0 ... B6+8 when selected (an unselected slot is skipped) and (R) at B6+9; SAVE past the block's end and UNSAVE with no frame stop the run | 27 |
| `inou-matrix-op` | how ←INOU is told that DATA, INPUT or OUTPUT names a matrix | LIB67 p.164 gives the operations 0-7 and 10 octal; a parameter word has no room for a shape, and a null codeword does not tell a matrix; DATA of a matrix reads two dimensions (1967 p.39) | a declared matrix's DATA, INPUT and OUTPUT are calls of their own, with (B1) = 14, 15 and 16 octal | 30 |
| `print-layout-1967` | the lines PRINT makes in 1967 GENIE | 1967 p.39: scalars four per line; vectors five elements per line led by the octal element index; matrices by row, led by "the leading column index in octal"; no printout survives | each scalar `f"{name:<6}{number:<19}"`, four to a line joined by two spaces, right-stripped; a vector or matrix ends the line of scalars and prints as `print-layout-1964` does, `i,j` read as holding the column index | 31 |
| `library-error-line` | what the 1967 library prints for an error | LIB67 p.4-5 and the routines' pages (p.80, p.88, p.96, p.103 and others): the routine "prints error message" and gives a result; ←ERPR's text is lost | the printer line `ERROR IN NAME ARGUMENT x`, `OPERAND`, `DIMENSIONS` or `SINGULAR`, and the run goes on | 32 |
| `format-storage` | how a FORMAT is stored | EXAMPLE3's back-translation (1967 p.70) shows HEADER, IN and OUT in place as `00 00000 00 0000 00007`, `00 00500 00 0000 00010`, `00 00300 00 0000 00010` and text; INVERT's MESS (p.80); LIB67 p.139's dummy letters; no page explains the header | the header's OPN field is 0o100 × the dummies that take an argument, its address the number of text words; the text in printer hexads, nine to a word, blank-filled; `a`-`f` are printer codes 12-17 | 33 |
| `format-rules` | how SCRIBE reads a format and prints values in it where LIB67's rules and examples stop | LIB67 p.139-143: the dummies, conversions with examples, the 108-position line, the restart for more values; 1967 p.41, p.46; the design spec: "The FORMAT rules beyond the manual's examples are lost" | the choices in [SCRIBE, PRESCRIBE and FORMAT](notes.md#the-runtime): which runs are dummies (the comma is not special), signs, rounding half away from zero, zero and overflow in `e` form, leading zeros, long hexad dummies, the end of the line, where a format restarts and stops | spec |
| `title-as-scribe` | what TITLE compiles to | 1967 p.42: TITLE prints literal text "like SCRIBE only with greater ease"; no listing shows its code | a FORMAT of the text after the storage, and a SCRIBE call of it alone; a dummy character in the text is an error | 35 |
| `page-orders` | what PAGE compiles to | 1967 p.42: what PAGE 1-7 and a blank list do to the page; AL p.14-15: the printer's spacing orders; no listing shows PAGE's code | `SPA` for 1, `SP2`-`SP6` for 2-6, `PAG` for 7 or no list; several numbers give several orders, in order | 36 |
| `input-output-word` | how ←INOU runs the user's INPUT and OUTPUT programs | LIB67 p.95 (p.54.1): INPUT is "entered once for each named variable in the list", with T7's name, shape (bits 34-36) and address (bits 40-54); p.164 names INPUT and OUTPUT as ←INOU's support; nothing on finding the program, or its absence | ←INOU enters the program named INPUT or OUTPUT through its Value Table entry once per item, with T7 as p.95 gives it and PF set to a resume word of ours; a missing program stops the run | 48 |
| `prescribe-heading` | the heading PRESCRIBE prints | LIB67 p.132: three blank lines, a line with "date and time" at the left and "page no" at the right, the title and a blank line; p.133: LINCT = 0 forces a new page | the line is `PAGE n` right-aligned to position 108, with no date and time (no calendar clock is modelled); a heading when LINCT is 0 or exceeds LIMIT | 49 |
| `dpunch-format` | the characters DPUNCH punches | 1967 p.41: "standard decimally formatted punched tape to be later read by a DATA command only"; p.38-39: the forms DATA reads and the order of a vector's and a matrix's numbers; no page gives the digits | each number then a CR: `f"{n:+d}"`, or `f"{x:+.13e}"` with `*` for `e`; an integer of 2<sup>14</sup> or more in size stops the run before anything is punched | 51 |
| `singular-stops` | when INV, DET, SOLN and MPOWE find a matrix singular, and what they give | LIB67 p.96, p.80, p.148 and p.121 say what a singular matrix gives, but give no test for one, or the method | Gauss-Jordan elimination with partial pivoting; a pivot of at most 2<sup>-44</sup> × the largest element × the order is zero; INV and MPOWE then print the `SINGULAR` line and leave U\* null (INV with T7 = 0.0), SOLN prints it and does nothing, DET gives 0 with no line | 60 |
| `fix-1967-range` | how 1967's FIX rounds, and what its range error gives | LIB67 p.88: "integer closest to A, rounded up in absolute value"; "If \|A\| ≥ 16383.5, FIX gives result = 0 and prints error message" | halves go away from zero; 16383.5 or more in size gives the integer 0 and the `library-error-line` line; an integer argument is taken at its value | 62 |

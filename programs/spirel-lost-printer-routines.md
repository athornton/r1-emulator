# Lost SPIREL printer routines: *216 and *230

The printer routines' part of the library binder (`sources/102726235.pdf`)
has tabs for five routines. Three survive with their code and are
transcribed: *211 DEC PRINT (`spirel-211-decprn.md`), *231 EXACT INTEGER
PRINT (`spirel-231-exint.md`) and *252 PRINTER GENERAL PLOT
(`spirel-252-plotter.md`). The other two are lost, and the emulator has
no stand-in for either (user's decision, 2026-12-27).

## *216 PRINTER BAR GRAPH

PDF page 108 is its tab, and nothing follows it: p.109 is the tab for
*224 and *225. No write-up, listing or octal survives. Only the name is
known.

## *230 FX PRINT

PDF page 140 is its tab, and p.141 is one handwritten page:

> *230, FX PRINT
>
> To set PM (*116) for fixed pt decimal.
>
> Input: (T4) = number to convert & set up
> (B1) = number of fractional decimal places
> (B3) = printer column for dec. pt.
>
> Advances B3
>
> Uses: B1235, T4567.

*231's write-up (p.143) calls it FIXPRN and says that numbers with
exponents 77-06 "may be converted exactly with FIXPRN, *230, which allows
quite flexible format control".

There is no listing and no octal. The page gives the inputs but not the
form of the output: the digits' layout, the sign, the rounding and how
far B3 advances. A stand-in would be almost all ours, so *230 is left
out.

In the 1964 Genie SPIREL, *230 is CONTROL (1964 p.14), a different
program.

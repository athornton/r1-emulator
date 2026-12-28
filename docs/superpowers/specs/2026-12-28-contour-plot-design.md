# *225 and *226, the contour plotters: design

Branch `tickets/contour-plot`. Source: CHM 102726235 p.74-92.

## What is there

- p.74: the write-up, "CONTOUR PLOTTERS *225 and *226" (Gary Sitton,
  August 1964), with pencilled changes. B2 "must be an INTEGER", no longer
  a power of two, and "(B6 list input option.)" beside SL12.
- p.75-84: *226, the printer version, in its 01/03/68 listing (lines
  1-364) and octal (words 1-361).
- p.85-92: *225, the scope version, in its 8/17/64 listing (lines 2-310)
  and octal (words 1-306).

## Findings

1. **The 1968 *226.** It is 361 words where the write-up says 406. With
   SL12 on, it takes its lower and upper limits from the B6 list (lines
   10-15), which is the pencilled option.
2. **The comma.** Both assemblers coded the comma in BCD as 37. *120's
   font has 37 as a comma too. Our printer table, from BMO Table 2, has 32
   and leaves 37 unread.
3. **A leading blank.** " LOWER LIMIT =" begins with a blank, which our
   assembler drops from BCD text. Those lines become OCT words, as *252's
   transcription does.
4. **SETPM mode 3** prints the limits in decimal through BINDC (SP68
   p.III-6). Our stand-in had modes 1 and 2.
5. **XCWD `nnnnn 4410 rrrr fffff`** prints an array's lowest-level blocks
   as hexads (SP64 p.III-7, SP68 p.14), with n and r zero in the manuals.
   *226 puts a row count in n, and for the demo the counts make its 100
   lines.
6. **Orientation.** *226 prints the matrix as written. *225's scope
   picture is that map reflected in a diagonal: rows run right to left,
   and columns run up.

## Decided by the user (2026-12-28)

These are binding.

- The comma is code 37 as well as 32. 37 prints as a comma, and text is
  turned into hexads with 37.
- There is a panel demo, `r1 panel --demo contour`.

## Planner's calls

158. **Transcription.** Each program's source and octal are typed from the
     scan separately and compared word for word with our assembly. The
     leading-blank BCDs are OCT words.
159. **SETPM mode 3.** The stand-in sets up BINDC's 18 hexads, as mode 1
     sets up two words, and adds 18 to (B3).
160. **XCWD 4410.** The stand-in prints the lowest-level blocks as hexads,
     the first n of them when n is not zero (reconstruction
     `xcwd-print-rows`), and ignores r.
161. **Orientation.** The scope picture is shown as plotted, with no
     viewing turn: unlike *224's pair, it is a picture of one view, and
     SL12 is the program's own mirror.
162. **The demo.** *225 on *224's demo surface, with B2 = 16, B3 = 10
     (the write-up's A to J) and B4 = 10, ready for CONTINUE. `--era` must
     have a scope.
163. **The API.** `contour.contour_plot(s, number, matrix, *, refinement,
     levels, tolerance, reverse=False, limits=None)`. For *226, LIMITS go
     on the B6 list with SL12 on.

## Non-goals

- SETPM's other modes, and XCWD's other print formats.
- A model of the interpolation and tolerance test. The tests check
  properties: straight level lines from a ramp, symmetry, orientation,
  SL12, 100 printed lines and the limits line.

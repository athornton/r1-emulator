### New features

- The contour plotters \*225 (scope, August 1964) and \*226 (printer, its 1968 version) by Gary Sitton run as transcribed from their listings and octal (102726235). They plot the level curves of a SPIREL matrix and print the limits and level spacing; \*226 marks level k with the k-th letter on a 100 × 100 map. `programs/spirel-225-contour-plot.md` shows both, and `r1 panel --demo contour` runs \*225 on the panel. The SETPM stand-in gains decimal output (mode 3), and the XCWD stand-in prints an array's blocks (reconstruction `xcwd-print-rows`).

### Bug fixes

- The printer's comma is code 37, which three of the sources use, as well as 32: 37 now prints as a comma, and the assembler and GENIE code the comma as 37.

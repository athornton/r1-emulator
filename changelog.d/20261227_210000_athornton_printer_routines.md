### New features

- The SPIREL library's printer routines run as transcribed from their listings and octal (102726235): \*211 DEC PRINT prints a vector in columns of decimal numbers, \*231 EXACT INTEGER PRINT sets up a float's exact integer, and \*252 PRINTER GENERAL PLOT plots a vector or a two-rowed matrix on the line printer with axes, grids, a border and labels. `tests/printer_library_test.py` checks them against their write-ups, and each `.md` shows a sample printout and records where the code and the write-up differ.
- The library harness has the print matrix \*116, XCWD's matrix form, and stand-ins for SETPM (\*127), PWRTN (\*152) and BINDC (\*155), whose code is lost. BINDC's digits are reconstruction `bindc-form`.
- \*216 PRINTER BAR GRAPH and \*230 FX PRINT are recorded as lost (`programs/spirel-lost-printer-routines.md`).

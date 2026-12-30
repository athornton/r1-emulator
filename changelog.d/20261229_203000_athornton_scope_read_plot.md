### New features

- \*244 SCOPE FORMAT READ and \*245 SCOPE FORMAT PLOT (Forest Baskett, July 1963) run as transcribed from their listings and octal (102726235), with the corrections pencilled on the octal. \*244 reads a Flexowriter tape into blocks of text, and \*245 draws a block on the scope, 27 characters to a line and 18 lines, in upper and lower case. `programs/spirel-245-scope-format-plot.md` shows a sample, and `r1 panel --demo text` runs them on the panel.

### Bug fixes

- Outside repeat mode, a stop code on paper tape ends RTR or RHX with U and R as they were, where it used to be skipped (INFERRED, `docs/isa.md` question 25). \*244 SCOPE FORMAT READ needs this to find the end of a block, and the 1964 READER TEST halts at each stop code, as its code provides; CONTINUE reads on.

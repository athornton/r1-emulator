### Bug fixes

- Outside repeat mode, a stop code on paper tape ends RTR or RHX with U and R as they were, where it used to be skipped (INFERRED, `docs/isa.md` question 25). \*244 SCOPE FORMAT READ needs this to find the end of a block, and the 1964 READER TEST halts at each stop code, as its code provides; CONTINUE reads on.

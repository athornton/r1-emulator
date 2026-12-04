# ADDER TEST 11-27-61, first tape (ERROR print matrix)

First of two typed tapes on PDF page 63. It clears the print matrix
100-277, stores the letters of "ERROR" and ends with the LOAD order to read
the second tape. See `adder-test-1961.md` for the purpose, the loading,
what a correct machine does, and the emulator discrepancies.

- File: `adder-test-1961-matrix.oct`, 15 words, 4-22 (22 is the start
  word `TRA @4`; words 4-7 load into T4-T7, and the program runs from T4).
- Self-loading. Needs no switches. In the emulator it stops with "paper
  tape reader empty" at the LOAD order in 20, waiting for the second tape.
- No uncertain readings.

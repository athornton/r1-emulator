# Elementary Class 0 Test Program (undated)

PDF page 104 of `sources/102726208.pdf`. The heading reads "ELEMENTARY
CLASS 0 TEST PROGRAM", not class 2. **This page has only the notes. No
octal is on pages 104-110, so there is no `.oct` file.** Pages 100-103 hold
other typed tapes that start with the loader `006000100400100003`, which
might be the listing. They were not transcribed here.

- Operating instructions: (a) clear lights, (b) load tape, (c) the program
  ends properly with `HTR a10` in I.
- It tests conditional SKP, JMP and TRA for the following cases: (1)
  positive test on a negative result; (2) positive test on a positive
  result; (3) not-zero test on a zero result; (4) NUL test on a non-null
  number; (5) MOV test with the MOV indicator on; (6) NMO test with the
  indicator off; (7) ODD test on a negative even number; (8) EVEN test on a
  positive odd number.
- Typewriter output on errors: for orders executed in repeat mode, ORDER
  (the order that failed) and COUNT (the number of executions before the
  failure); for orders executed in a loop, ORDER.
- Breakpoints: `0077...76` at the end of test 2 and `0077...76` at the end
  of test 3.

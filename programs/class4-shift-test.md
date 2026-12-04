# Class 4 - Shift Orders - Test Program (undated)

PDF page 105 of `sources/102726208.pdf`. **This page has only the notes. No
octal is on pages 104-110, so there is no `.oct` file.** The "January 5th
1961" date on page 106 belongs to the next item, the Printer, Shift and
Complement test (see `class5-printer-1961.md`).

- Operating instructions: (a) clear lights, (b) load paper tape
  (self-loading), (c) the program ends properly with `HTR a1+B3` in I.
- Each test types an initial word first. On an error it types the number of
  executions before the failure and the ORDER that failed.

| Test | Initial type-out | Description |
|---|---|---|
| U-left-right | `334501000000...0` | shifts an isolated 1 between stage 54 and the sign stage |
| U-left-right | `33450100...011111` | shifts an isolated 0 between stage 54 and the sign |
| CIRCLE 0 | `3345050...0....0` | shifts an isolated 1 with a circle right order |
| CIRCLE 1 | `3345050...011111` | shifts an isolated 0 with a circle right order |
| DOUBLE MANTISSA | `3344000...00000` | shifts +1, then -1, with an arithmetic right shift |

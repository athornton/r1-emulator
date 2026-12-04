# W/R write-around / read-around test (description only)

Typed description, PDF page 14: "W/R, Revised 3/29/65 to operate with
electrostatic memory in the fourth bank. Self loading." No listing for it
is on pages 8-18.

Paraphrase of the full text:

- Four nearly identical programs, all loaded together, run in turn with
  repeat-mode printer delays between them:
  1. tests null words 16 to 1024 times by writing their neighbours, in
     repeat mode;
  2. tests full words 16 to 1024 times by writing their neighbours;
  3. tests null words 128 to 2048 times by reading nearby;
  4. tests full words 128 to 2048 times by reading nearby.
- For every setting of the x bits, each program works on addresses of the
  form 11x x00 000 xxx xxx (binary). It stores a full or null word there
  and then writes or reads the location 2000 higher a number of times. It
  starts with a small count and doubles it up to that program's maximum.
  (A struck-out phrase, "then a larger number", is replaced by "then double
  that number".)
- Each program prints:
  1. a line of groups of four ones and a blank, to help pick out columns;
  2. one line per disturbance count. The write-around programs print 7
     lines, the read-around programs 6. Program 1 prints a line for bits
     that failed after 16 close writes, one for 32, and so on. A failing
     bit is shown by a digit in its column (columns 1-54 = bits 1-54); the
     digit is the line's place in the count order, so in test 1 the 1s are
     failures after 16 operations, the 2s after 32, and so forth.
- When all four sections have run, CONTINUE runs all four again.

Needs: self-loading paper tape, the line printer, and memory in bank IV
(electrostatic memory, per the revision note).

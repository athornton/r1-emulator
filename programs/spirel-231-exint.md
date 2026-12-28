# *231 EXACT INTEGER PRINT (SPIREL library)

- Source: `sources/102726235.pdf`.
  - PDF page 142: the section title.
  - Page 143: the write-up, "EXACT INTEGER CONVERSION *231" (E. E.
    Sibert, June 1963), with hand corrections: T4 struck out for T7 in
    INPUT and OUTPUT, the length changed from 122 to 102, and the running
    time changed to 1/150 s per digit.
  - Page 144: the assembler listing, lines 1-66 (`231 ORG`, EXINT).
  - Pages 145-146: the symbol table and the octal, relative addresses
    1-74.
- Files:
  - `spirel-231-exint.ap1` is the source;
  - `spirel-231-exint.oct` is the octal, 74 words.
  `r1 asm` turns the source into the octal word for word, and
  `tests/printer_library_test.py` checks this.
- The write-up's corrected length, 102, is the octal page's last line
  number. The block is 74 (octal) words: 60 of program and constants,
  then A1 and C1, six words each.

## Calling

A floating number in T7, then `TSR *231`. The number's integer part is
set up in the print matrix *116, with its decimal point in print
position 93 and a minus sign immediately to the left of the digits.
Then print the matrix, for example with `PRN *116`.

By the number's exponent (p.143):

| Exponent (octal) | What is set up |
|---|---|
| 06 to 37 | the exact decimal value, an even integer, up to 75 digits |
| 01 to 05 | the integer part, converted exactly |
| 00 | `0.` |
| 40 to 77 (-37 to -0) | nothing: the routine hangs on a Class 5 with U all ones |

Positions 1-6 and 94-108 are left alone. T7 is used, sense light 15 and
indicator light 4 (MOV) are turned off, and *136 SAVE and *137 UNSAVE
restore the other fast registers. Those two, and the print matrix's
codeword at 116, are all it uses from SPIREL.

The tests load it with `Spirel.print_matrix()`. That call sets up *116
as SP68 p.80 describes it: a cleared block of 200 (octal) words,
labelled by the codeword at 116 (planner's call 143).

## How it works

1. CONVRT sets sense light 15 for a negative number, and CHECKS takes
   the print matrix's address from *116 into B5.
2. The exponent is tested. A negative one (`IF(NNZ)SKP @40`) reaches
   the raw order 50140, which is Class 5, and the machine hangs with U
   all ones. Exponent 00 goes straight to LEAVE, with only the point set
   up.
3. The exponent sets a shift (`DIV @6`, `DML`) that lays the mantissa
   out as a long integer in A1, up to six words. DLOOP divides it by ten
   (`DIV @12`) word by word, from the top. The quotient goes to C1 and
   the remainder is the next digit, from the right.
4. NLOOP ORs that digit's bit into the print matrix (`ORU→ B5+B3`).
   T6 and T7 hold the position's bit and move one position left for
   each digit (`LLS @1`). The loop repeats until the quotient is zero.
   Then SIGN adds the minus sign if the light is on.
5. LEAVE restores the registers through UNSAVE and returns through PF,
   turning sense light 15 off on the way.

It ORs bits in and clears nothing. Whatever the matrix already holds in
positions 7-93 stays there. SPIREL clears the matrix after each print
(SP68 p.80), so a program that prints between calls sees only the
number.

## Sample printout

The last 48 positions of the line, for four numbers:

```
                           12345.
                              -3.
            99999999999982174208.
41162602522202993782792835301376.
```

Those numbers are 12345, -3.75, 10^20 and 2^200. -3.75 has exponent 01,
so only its integer part is set up. 10^20 is not exactly a floating
number. The nearest one is 99999999999982174208, and *231 prints that
exactly.

## Transcription notes

- The listing and the octal were read from 200 dpi renders, not from
  the OCR. The source was assembled, and every word was compared with
  the printed octal. The printer drops leading zeros. All 74 words
  agree, and so do the symbol table's 15 symbols (p.145).
- **Word 26** (`CLR1`): the listing has `STO B1+(C1-1),B2-1`. The octal
  has `00 20001 62 4002 00000`, that is `@B1` with address 0. The word
  before the loop, `RPA CLR1`, puts C1-1's address there at run time,
  so the 1963 assembler left it 0. The source is written `STO @B1,B2-1`
  so that it assembles to the printed word.
- Word 6 is the raw operation 45026 and word 10 the raw 50140, as the
  listing writes them.
- The octal page's right-hand column (0-3) is not part of the word.
- No digit was uncertain.

## Emulator run

The tests check:
- the write-up's table, with random mantissas of both signs in every
  exponent from 00 to 37, against an exact Python model;
- the Class 5 hang on negative exponents, with U all ones;
- that positions 1-6 and 94-108 are untouched;
- the restored registers and the two lights.

Every result agrees with p.143.

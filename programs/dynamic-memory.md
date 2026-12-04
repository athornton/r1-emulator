# DYNAMIC MEMORY TEST (source listing only)

- Assembler source listing dated 3/12/65 19.43, PDF page 17, ORG 10.
  Remarks: "DYNAMIC MEMORY TEST," and "MIGRATE IF SL. 1 ON." Author not
  given.
- **No octal is printed** for this program on pages 8-18 (the OCR of the
  whole PDF finds its labels only on page 17), so there is no `.oct`
  file. Assembling it by hand would mean guessing encodings (IMP, IDV,
  CRR, ORU+2, raw 53405), so it is left as source.
- PDF page 18 (handwritten, "Worst case for P, C1, ..., C6") is a separate
  note about check-bit patterns, probably for the TREE program; see the
  end of this file.

## Source (page 17)

Addresses in the first column are pencilled on the listing (10, 11, 12,
21, 30, 31, 32, 40, 45, 62) or counted from ORG 10; the pencilled ones
agree with the count.

```
10           ORG
             REM   DYNAMIC MEMORY TEST,
             REM   MIGRATE IF SL. 1 ON.
10       I   SB6   @STORE,U->T6
11           LT5   FIV19,I->B1
12 RANLP T5  IMP   T6,U->T6
13           LUL   @7
14           CRR   @d13,U->T7
15     |U|   IDV   @4
16       Z   CRR   @d18
17           ORU+2 CC,CC+1
20      T7   STO   @B1
21 STORE     OCT   Z
22      B1   IF(ZER)SKP @57777    see corrections below
23           TSR   @RANLP,B1+1
24           LT4   INST1,I->B4
25      B4   SUB   @TEST,U->B4
26           LT5   INST2,U->B6
27           LT6   INST3
30 TEST      STX   @3,I->B5
31      T7   SB2   @37777,U->B2
32 LOOP  Z   LLS   @d15,R->T7     "d15" retouched by hand
33           ADD   @10,U->B3
34           IF(NNZ)JMP @TEST,B2-1
35      B3   IF(PNZ)JMP @LAST
36      T7   ADD   U,U->T7
37           IF(NZF,MOV)TRA @LOOP,U->R
40           53405 B3,CC+1
41           53405 B3+1
42      B2   IF(POS)TRA @LOOP
43      B6   IF(SLN)SKP @40000,U->B4
44           TSR   @TEST+1
45      B4   ADD   @B3,B5+1
46           IF(NEG)SKP @57777,B3-1   see corrections below
47      B3   SUB   @B4-1,U->B3
50           SLF   @37777
51           SB1   @TEST
52           SLN   @B3
53           STX   @77773,B1-1
54           LT7   INST4,CC+1
55 INST4     LDR   B1+B4,CC+X
56 LAST  B5  LDR   B1+B4,U->CC
57 INST1  R  LDR-> B3+B4
60 INST2  R  STO   B1+B4,B4-1
61 INST3 B4  IF(ZER)TRA @B3+1
62 FIV19     OCT   000475434430110475
63           TRA   @10            (self-loading start word, presumably)
             END
```

## Handwritten changes

- Line 17 (address 22): the condition `ZER` is overwritten in heavy ink
  and "pos ch..." is pencilled above it, so it may have been changed to
  POS (or from POS to ZER; the typed letters underneath are not legible).
  The address is overwritten in ink as `57777`; the typed digits beneath
  are not legible. "60000" is pencilled faintly in the right margin.
- Line 27 (address 32): the decimal count after `@d` is overwritten as
  `15`.
- Line 43 (address 46): the address is overwritten in ink as `57777`.
- Pencilled arrows link lines 7 and 20 (RANLP loop), 25/26/31/34 (TEST
  loop), 27/37 and 40/41 (LOOP), and from LAST/INST4 back to line 35.
  Lines 17 and 43 are marked with a dash in the right margin.

## What it seems to do (from the source, not from notes)

RANLP fills memory from FIV19 upward with pseudo-random words (multiply,
shift and divide on T5/T6/T7) until B1 reaches the limit at line 17. It
then loads four instructions INST1-INST4 into T4-T7 and runs a test loop
from the T registers that reads, transforms and re-stores each location
B1+B4. With SL1 on (`IF(SLN)SKP @40000`) the program moves ("migrates")
itself: lines 45-53 recompute B3/B1 and jump to the copy.

No operating notes for it are on pages 8-18. The typed descriptions on
pages 13-16 do not name it. The "MAY 23 and MAR 26" description (page 15)
also mentions programs that "run out of the T registers", but its dates and
four-section structure do not match this listing, so the link is not
established.

## Page 18 (handwritten)

"Worst case for P, C1, ..., C6":

- A: T7 = all 0's; T5 = 00 21000 10 0000 00000 [TG 3]
- Ã: T7 = 02 00400 00 1000 00000; T5 = 03 00000 00 0000 00000 [TG 3]
  (the last two groups of this T5 are struck through)

These look like worst-case words for the parity and check bits (P,
C1-C6), the quantities the TREE program computes. Nothing ties them to the
dynamic memory test.

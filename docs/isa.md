# R1 instruction set: working notes

What the emulator implements, where each piece comes from, and what had to be
guessed. Sources:

- **BMO**: *Rice University Computer: Basic Machine Operation*, January 1962,
  CHM 102726213.
- **AL68**: *Assembly Language*, Programming Systems manual set, November 1966
  revision, CHM 102726215-05-04. Covers orders added after 1962.
- **Listings**: assembler output in *Operating notes*, CHM 102726208. It shows
  each source line next to its assembled octal, so it pins down encodings.
- **Iliffe 2017**: *Rice Computer Project: Technical Guide*.

Run `scripts/fetch_sources.sh` to download these into `sources/` (not committed).

## Word and registers

- 54-bit word, bit 1 most significant. Exponent is bits 1–6 (6-bit ones'
  complement, base 256). Mantissa is bits 7–54 (48-bit ones' complement, bit 7
  is the sign). BMO III.
- An exponent of plus zero (octal 00) marks a fixed-point number. A
  floating-point result with true exponent 0 therefore has exponent field 77
  (minus zero). BMO XI-5/6.
- Each memory word also has 2 tag bits. The 7 Hamming bits are not modelled.
- Addresses 0–7 are the A-series registers Z U R S T4–T7 (Z reads as zero).
  Addresses 10–77767 are memory. Addresses 77770–77777 are the 15-bit special
  registers SL IL ML TL P2 X TT FT. BMO VI.
- The B-series registers are CC B1–B6 PF, all 15 bits, ones' complement.
- Storing into SL/IL/ML/TL ORs into the register. BMO IX-6.
- Widening a 15-bit value into a word: it goes in bits 40–54, bits 7–39 copy
  bit 40, and the exponent is cleared. BMO VII-5.

## Instruction format and cycle

The listing groups `xx xxxxx xx xxxx xxxxx` are SETU, OPN, AUX, IM+IA+BM and
M. The BM bits are PF B6 B5 B4 B3 B2 B1 CC, most significant first. This is
confirmed against many listing words, e.g. `0002` = B1, `0040` = B5,
`4400` = immediate + indirect.

The cycle is FETCH (CC advances), SETU, SETS, OPN, then AUX. BMO VII-1/2.

- **SETS** adds the selected B registers to M. If IA is set, it replaces the
  last 24 bits of I with the last 24 bits of (M) and repeats. The final M is
  left in I. In repeat mode this modified I is what runs next time, so
  addresses step. BMO VII-5, IX-3. The repeat-mode clear example passes.
- **AUX runs even when the OPN transferred.** The TREE listing relies on this
  at 101–103.
- SETU code 20 gives +1 and code 30 gives −1. AUX code 10 clears R. AL68 p.21.
- Changing CC by any means except the fetch increment saves the old CC in P2.
  BMO IX-5.

## Orders: status

| Class | Implemented from | Notes |
|---|---|---|
| 0 tests/transfers | BMO VII-6..8, AL68 | SKP/JMP form U−S first (or a masked compare for NUL). Tested lights are turned off. |
| 1 arithmetic | BMO VII-9..11, XI | Fixed and floating add, subtract, multiply and divide, with the OP1 pre-swaps and OP3 options. See the open questions on rounding and double-length add. |
| 2 fetch/store/tags | BMO VII-12, AL68 p.7-9 | Partial-word moves, ATR handling, and DBL (U then R at address N+1). |
| 3 | BMO | No operation. |
| 4 B/lights/shifts | BMO VII-13..15, AL68 p.10-12 | TSR, set/add B, lights, P2/X/TT/FT, DMR/DML, logical shifts with spill connections, BCT, TFU, ERM. |
| 5 logic | BMO VII-16..18, AL68 p.13 | OP1–OP4 micro-orders run in sequence. AND = 50314 (complement U and S, OR, complement U). SYD/SYS use extract through R. |
| 6 I/O | BMO VII-19..21 | Paper tape read/punch of triads and hexads, typewriter, line printer. **Magnetic tape is not implemented yet** (it halts). |
| 7 analog | AL68 p.17 | Store options only. WAT and the A-D orders have no effect. |

Traps (ML3 with TL1–13, trap addresses 11–17), repeat mode (ML2) and its four
exit conditions, and the tag indicators IL1–3 with ML4 suppression are all
implemented from BMO IX.

## Boot (LOAD PAPER TAPE)

BMO XII-5: U, I and CC are cleared. The order `00 60020 00 0000 00000` (read
triads, enter repeat mode) runs from OPN onward. The word read is then obeyed
from U in repeat mode, with (CC) = 1.

The self-loading tape layout: the first word is the loader order
`00 60001 00 4001 <origin−1>`, run in repeat mode; its M steps by (CC) = 1
each time. Then come the program words, a stop code, and one final word.
That final word stays in U, so it is fetched from address 1 when repeat mode
ends. The typed tape images of 1961 (adder test, A-gating tests, page 63 and
pages 76-101) and 1968 (A-gating) start with exactly this loader order, and
the TREE listing ends with such a final word, `00 01000 04 4000 00100`
(TRA START). The frame-level format (CR then 18 digit frames per word,
stop code 127) is **INFERRED**.

A program can obey the LOAD order itself: the 1961 adder test ends its
first tape with `00 60020 00 0000 00000`, which reads the loader of the
next tape. The emulator treats any paper-tape read with ERM (Class 6,
OP2 = 0 or 1, OP3 bit 2) the same way as the console LOAD: the word read is
obeyed from U in repeat mode with (CC) = 1. **INFERRED**.

## Inferences and open questions

1. **T-flags** (AL68 says only "indirect addressing through Ti"). Assumed: with
   Ti's flag on, SETU reads from, and AUX `U→Ti` stores to, the address formed
   from Ti's last 24 bits (with B-modification and IA chaining). `LTi` without
   STF clears the flag. Program 260 in the operating notes tests this, but it
   runs under SPIREL.
2. **Class 5 load orders**. LDR 50400, LDU 50410, LTi 504i0 and STF 50540
   suggest that when OP2 is 4 or 5, OP3 names the destination (0 R, 1 U, 4–7
   Ti) rather than an OR/extract, and OP2 bit 3 sets the T-flag.
3. **ERM** (OP3 = 2) is honoured only for Class 4 OP1 = 0/1 and for Class 6
   paper-tape orders (the LOAD order is 60020).
4. **Floating point**:
   - The aligned operand is truncated, not rounded.
   - R is left unchanged by FAD/FSB without the double option. With it, R
     holds the low-order part, using the multiply convention (same exponent
     and sign as U).
   - FDV with |U| ≥ |S| shifts the dividend right 8 bits (exponent + 1) to
     keep the quotient a fraction.
   - The FDV remainder in R has the dividend's exponent (after that shift)
     and sign; FMP's low part in R has the high part's exponent. Both are
     the low 47 bits, so their float value is 2^47 too big. The undated
     floating point range test (`programs/float-range-test.oct`) depends on
     this: it multiplies their sum by 2^−47. **INFERRED** from that program,
     which passes every cycle with this rule.
   - Overflow beyond exponent 31 sets IL5 and keeps the wrapped exponent.
   - FDV or VDF by a divisor with a floating exponent and a zero mantissa
     (an "approximate zero", BMO XI-6) turns on the divide check light and
     gives the largest quotient: magnitude all ones, exponent formed as for
     a dividend shifted right. **INFERRED** from the SPIREL 2^x program
     (`programs/spirel-236-two-to-x.oct`). Its continued fraction divides
     by the reduced argument, which is exactly zero for x = 0.25, 1.25, …,
     and the result is right only if that quotient is huge. A fixed point
     divide by zero still only turns on the light.
5. **Zero results** take the sign rule "mantissa sign = sign of the product".
   This gives +0 for (+0)×(+0), as BMO says. Other zero cases may differ in
   sign from the hardware.
6. **Rounding** (Class 1 OP3 bit 3) sets the last bit of U to 1, as AL68
   describes, unless ML1 is on.
7. **B registers counted "to zero"** in repeat mode accept either +0 or −0.
8. **Printer**:
   - Several Table 2 glyphs are illegible in the scan (marked `?` in
     `devices.py`).
   - Print orders overprint one line buffer. Each spacing order (OP3 ≠ 0)
     emits it as one line, whatever the number of lines it spaces. A page
     skip (OP3 = 7) with nothing printed emits nothing.
   - PRO (OP2 = 3) prints the ten codes 0–9. **INFERRED** from the 2/15/64
     discriminator test: its printout shows 8 and 9, and the program keeps
     test patterns in the matrix words for codes 12 up. AL68 reads "0–7".
9. **Traps** take the order `TRA` indirect through the trap address
   (11–17). The tag trap (trap point 2) tests the ATR, i.e. the tag of the
   word just fetched as operand. BMO IX-7; the 11/15/64 TAG TEST
   (`programs/tag-test-1964.oct`) runs clean only with this.
10. **DMR/DML** shift the 95-bit join of U's 48-bit mantissa (sign included)
   and R's 47-bit magnitude; vacated bits take U's original sign, and R's
   sign is set to U's new sign. So DML moves bits through U's sign and
   overflows the way ADD does. **INFERRED** from the 11-27-61 adder test.
   The test's −1 half fails at its last step, as it would on a BMO
   machine: SYD copies U to R (BMO VII-16), and the program, unlike its +1
   half, does not reset R after SYD (word 30 lacks word 17's U→R). With
   that store added it runs clean (`programs/adder-test-1961.md`).
11. **Timing** is not modelled. The machine was asynchronous; only DLY/WAT and
   the interval timer would need it.

## Differences in the 1961 programs

The 1961 hardware tests in the operating notes were written for the machine
before BMO (January 1962). The emulator follows BMO; these programs show
where the earlier machine differed:

- X and P2 are at 77774 and 77775 (BMO: P2 = 77774, X = 77775). The 1961
  A-gating tests "COUNT X" and "COUNT P2" use the swapped addresses.
- 77777 was apparently ordinary memory: A-gating test 20 stores a full
  start order there and obeys it. In the emulator 77777 is the 15-bit FT
  register, so test 20 halts at once.
- Class 5 store orders with the immediate bit (`ORU→ @242` in the adder
  test) expect the contents of 242, not the literal. The emulator ORs the
  literal, so its ERROR matrix gets stray bits.

## Test programs

Hardware test programs transcribed from the operating notes are in
`programs/`, each with a `.md` describing its source pages, how to run it,
and what a correct machine does. `tests/programs_test.py` runs them and
checks that behaviour; `uv run pytest -m slow` adds the long runs (the full
discriminator printout and the write-read-around test).
`docs/transcribing.md` describes the method.

SPIREL library programs (`programs/spirel-NNN-*.oct`, from CHM 102726230
and 102726235) are subroutines of the SPIREL system. They are
relocatable, numbered from word 1, and called by `TSR *NNN` through a
codeword. `r1_emulator.spirel.Spirel` provides the SPIREL conventions they
need (codewords, the B6-list, TAKE, SAVE, UNSAVE, the vector-creating
XCWD control word) and Python stand-ins for the square root, logarithm and
sine/cosine programs, whose code is not in the scans.
`tests/library_test.py` checks each one against values computed in Python.
*237 (log2 x) survives only as assembler source: `programs/spirel-237-log2.ap1`
is assembled by `r1_emulator.asm` when the test runs. *154 (STEX, storage
exchange) is assembled from `programs/spirel-154-stex.ap1`, the coding example
in the *Assembly Language* manual; its test sets up a STEX domain and checks
allocation, freeing and reorganization.

Programs whose listings show their source lines also have an AP1 source,
`programs/<name>.ap1`, that `r1 asm` reassembles to the transcribed octal
word for word (`tests/asm_test.py`). This pins down the assembler's
encoding rules: store orders and the "@" orders of the AL68 summary set
the immediate bit, a raw octal operation code does not, and a relocatable
program addresses its own words as `CC+n`.

- `programs/tree.oct`: the TREE check-bit/parity program (12/09/66). It boots
  from a generated self-loading tape and matches an independent model for all
  four tag values on random words (`tests/tree_test.py`). Breaking the SYD
  extract makes that test fail.

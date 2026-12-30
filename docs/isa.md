# R1 instruction set: working notes

What the emulator implements, where each piece comes from, and what had to be
guessed. Sources:

- **BMO**: *Rice University Computer: Basic Machine Operation*, January 1962,
  CHM 102726213.
- **AL68**: *Assembly Language*, Programming Systems manual set, November 1966
  revision, CHM 102726215-05-04. Covers orders added after 1962.
- **Listings**: assembler output in *Operating notes*, CHM 102726208. It shows
  each source line next to its assembled octal, so it pins down encodings.
- **Magnetic Tape**: the 1967 *Magnetic Tape* manual, CHM 102726215-05-08.
- **MT listing**: *Magnetic tape system design notes and program listing*
  (AP1 source and octal of MAIN, CALL, MARK and BOOT, 1966-68), CHM 102726236.
- **Iliffe 2017**: *Rice Computer Project: Technical Guide*.
- **Final report**: Walter Orvedahl, *Rice University Computer Project:
  Final Technical Report* (AEC report ORO-2572-27, June 1970), CHM
  102726204. It has the project's history by contract year, including its
  two display scopes.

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
| 6 I/O | BMO VII-19..21, 1963 supplement (PDF pp. 46-47), AL68 p.15-16 | Paper tape read/punch of triads and hexads, typewriter, line printer, magnetic tape (write, write marker, read, search, rewind; four units), and the display scope (PLT 67000 plots (U, S), ADV 67700 advances the film; AL68 p.26, PDF page). Tape is an in-memory `MagTape`, the scope a `Scope` (`scope.py`). No timing. See open questions 12-17, 23 and 24. |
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
   - A floating multiply whose product mantissa is zero gives an
     approximate zero with exponent twelve less than the operands' sum,
     as BMO XI-4 allows twelve normalisation shifts after a multiply and
     says a zero difference has its exponent decreased by five. Below −31
     it underflows to null; with the no-normalise option it keeps the sum.
     **INFERRED**: the BMO states the zero case only for add. Without it,
     GENIE's integer-to-float template (1964 p.84, 1967 p.97: `53100 -A`,
     `FMP ←TW47`) makes 0 an approximate zero of exponent +6, which wipes
     out any addend below 256 (BMO XI-6).
5. **Zero results** take the sign rule "mantissa sign = sign of the product".
   This gives +0 for (+0)×(+0), as BMO says. Other zero cases may differ in
   sign from the hardware.
6. **Rounding** (Class 1 OP3 bit 3) sets the last bit of U to 1, as AL68
   describes, unless ML1 is on.
7. **B registers counted "to zero"** in repeat mode accept either +0 or −0.
8. **Printer**:
   - Several Table 2 glyphs are illegible in the scan (marked `?` in
     `devices.py`).
   - The comma is code 37, which Table 2 leaves unread, as well as 32,
     where Table 2 seems to put it: *120's font draws 37 as a comma, and
     the 1964 and 1968 assemblers coded the comma in BCD text as 37
     (*225 and *226, `programs/spirel-225-contour-plot.md`; the user's
     ruling, 2026-12-28). Text is turned into hexads with 37.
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
    **Console trap switch** (BMO XII-7/8): down transfers at once (the
   default); neutral halts (`Halt.TRAP_HALT`) with the console's trapping light
   (a console lamp, lit while halted; not ML#3, which the trap turns off as
   BMO IX describes) and trap light 1-4 on until the TRAP button. Control flow at each trap point
   is unchanged by the halt (an arithmetic tag trap still abandons the
   order). Switch up behaves like neutral, **INFERRED**. Continue up halts
   on HTR as neutral does and rings a bell (**INFERRED**). RESET turns off
   all control flip-flops and halts; CONTINUE afterwards resumes at CC
   (**INFERRED**).

   **Reader wait (INFERRED).** No source says what happens when the reader
   runs dry. With `reader_waits` the machine halts as "waiting for paper
   tape" in the middle of the read order, keeping the partial word in U and
   R; placing tape re-enters the order at OPN and carries on through AUX.
   While it waits, OPN stays primed and CONTINUE does nothing.

   **Front panel (INFERRED).** There is only ever one primed field:
   priming a different field abandons the rest of the cycle in progress,
   and the registers keep what the completed fields left in them, as in
   hardware. The trap switch up behaves like neutral. Emulator-only stops
   (unimplemented order, indirect loop, missing memory, no mag tape) stop
   the machine with the lights frozen and a note on the desk; RESET or
   CLEAR recovers. A failure inside the emulator itself stops the machine
   the same way, with the note "the emulator failed".

   The panel bounds what a program can pile up, since nothing else stops
   a program left running (`r1 run` has its step limit): printer and
   typewriter paper keep their last 10,000 lines. **INFERRED**: the punch
   holds at most 1,300,000 frames (as much as the reader takes); when it
   is full the machine stops (halted as by RESET, so CONTINUE resumes)
   with the note "the punch is full: tear off the tape" (also when
   stepping field by field). **INFERRED**: a magnetic tape holds at most
   2^21 items, an estimate of a reel, or its length when mounted if that
   is longer; a write past that end stops the machine the same way with
   the note "end of tape on unit N". What the last orders run put past
   either limit is kept; output more than 2^16 past it (by pressing
   CONTINUE again and again) is dropped, as off the end of the reel.

   **Field control** (BMO XII-6/7). The cycle runs a field at a time when
   any field switch is not down: it stops (`Halt.FIELD_STOP`) with a field
   primed when that field's switch is up or neutral. Raising a field's
   switch and lowering it to neutral primes that field ("it is sufficient
   to prime manually the execution of one field", BMO XII-6). The field's
   push button executes the primed field only with its switch neutral
   (BMO XII-7: "when the switch is neutral"); depressing the switch
   executes it too. **INFERRED** (carry-on): after a button press, or a
   switch depressed with its field primed, the cycle carries on through
   the fields whose switches are down and stops at the next primed field
   whose switch is up or neutral, as "fully automatic execution once the
   cycle has been entered" suggests; a stop the executed field makes
   itself (HTR, trap, reader wait) stands, and from a trap halt or an
   emulator stop the button executes its field alone. After AUX, SETU is
   primed if repeat mode carries on (no fetch), otherwise FETCH. An HTR halts with AUX primed; CONTINUE
   executes it. LOAD PAPER TAPE primes OPN ("an execution sequence is
   started in OPN", BMO XII-5) and, like CONTINUE and placing tape, carries
   the order on to its end unless a field switch stops it. **INFERRED**:
   priming a field abandons the rest of the cycle in progress (registers
   keep what the completed fields left; a waiting HTR or tape read is
   abandoned and the machine stops); the field executed next begins an
   order; LOAD clears CTR with I; a FETCH primed in repeat mode obeys I
   again without fetching, as the whole-order cycle always has; a native
   stand-in runs as the FETCH field; whether the next order starts at SETU
   (repeat) or FETCH is decided at the end of AUX, so forcing ML REPEAT off
   with a toggle between orders still skips the next fetch; DBL goes back
   to the I that SETU last saw, which after a hand-primed SETS or OPN may
   be an older order's; while halted on an HTR with the continue light on,
   neither the field buttons nor a whole-order step do anything: only
   CONTINUE completes the order (BMO XII-7, "the normal cycle is
   re-entered when the continue button is pressed").

   **INFERRED** (crank): the panel's crank, after the "grind crank" fitted
   to the console so that one revolution cycled through sixty instructions
   (Thornton, *A Brief History of the Rice Computer*, "Other
   Peculiarities", note 58, Martin Graham interview 2/19/94; The New
   Hacker's Dictionary, "grind crank", note 57), turns each notch as one
   press of the primed field's button, under the button's rule, 60 notches
   to a turn. With one field's switch neutral and the rest down a notch is
   one order; with every switch neutral, one field. No source says whether
   the cam stepped orders or fields. A press that carries on is run to its
   next stop before the next notch is turned; the notches owed (at most
   60) are dropped when the machine stops anywhere else (HTR, trap, reader
   wait, emulator stop), when every field switch is down and nothing can
   stop it, on RESET and on power-off. The crank was on the console by
   1963: it is the knob on the centre panel in the portrait of Iliffe,
   Graham, Salsburg and Kilpatrick at the console (Rice Digital
   Collections, image wrc00504), before its "The Crank" Dymo label and
   heart (ca. 1970, wrc04969).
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

12. **Tape items carry tags (INFERRED).** A tape holds markers (8 bits) and
   words (54 bits and the 2 tag bits). A read stores the tags back with the
   word. The documents do not say, but a SPIREL memory load is full of tagged
   codewords, and the MT System could not restore it otherwise. The 1967
   manual's tape format (p. 5) lists no tag items.
13. **Writing replaces in place (INFERRED).** A write of n words replaces the
   n items after the position (before it, if backward) and extends the tape at
   its end. A marker write replaces one item. MAIN's programmed WRITE
   rewrites a block of a tape MARK has already laid out, and needs the block
   positions not to move.
14. **Reads stop at a marker; track B skips them (INFERRED).** The 1963
   supplement says reading past the end of a block on clock track A "is not
   meaningful"; the emulator stops the read at the marker, leaves the rest of
   the count unstored and leaves the position before the marker. Clock track B
   (OP4 bit 2) reads straight through markers, as the supplement says it can
   "read successive data blocks with one instruction". A search forward
   leaves the position just after the marker, backward just before it. BOOT
   (`SMZ,MTU+40 @377`, then `SMZ,MTU @377`, then `RDZ,MTU @70`) relies on
   that. The momentary forward option (search OP4 bit 2) has no effect.
15. **Tape orders do no OP4 store (INFERRED for writes).** OP4 carries the
   read options (no store, track B) and the search options (rewind,
   momentary forward), so tape orders skip the store the other Class 6
   orders do. AUX still works: BOOT's read uses `U->R`. The supplement leaves
   OP4 undefined for writes.
16. **Tape hang cases (INFERRED).** These stop the machine with `Halt.HANG`
   and a detail: a search that runs off either end without finding the
   marker, a read or write with no tape mounted on the unit, a write to a unit
   set to NOT WRITE, and a backward write past the load point.
17. **IL7 is the tape error light (INFERRED), never turned on.** BOOT
   turns IL7 (octal 400) off before a read and retries if it is on
   afterwards, so the emulator leaves it off: no tape faults are modelled.
   The tape search lights (IL10-13) are never left on either, because every
   order completes at once.
18. **Indirect address from a special register (INFERRED).** When indirect
   addressing fetches its 24 bits from a special register (77770-77777),
   the register's plain 15 bits are used: IA = 0 and BM = 0, not the
   sign-extended word a fetch to S gives (BMO VII-5). Ordinary fetches to S
   stay sign-extended. Needed by the MT System's returns `TRA @*P2` with
   P2 >= 40000: CALL 57757 (end of SAVE) and MAIN 57557 (RESTOR).
19. **Replace orders keep the rest of the word (AL68 p.8; mechanism
   INFERRED).** RPA (21601) and RPE, RPM, RPL, RPR and RPI replace only the
   named part of the word at M, here the address part (last 15 bits) for
   RPA, and leave the rest of that word. Without the immediate bit, RPA is
   BNA then store to M: it replaces the address part and leaves U holding
   the new word. With the immediate bit (the MT System only) the emulator
   replaces the part at M and leaves U unchanged (**INFERRED**). CALL's
   WRITE entry (57703, `21600-> -@SAP2`) needs this, so that MAIN's
   `TRA @*SAP2` return works. The code's gate is class 2 with a part-word
   mask, store option 1 (to M) and the immediate bit, so a hand-written
   bring order with an immediate bit and a store to M would be caught too;
   no program does that.
   RWT's "keep M's tag" is still not modelled.
20. **Open: saved B registers at 40000 or more.** CALL's SAVE stores B1-B6,
   PF and P2 with `Bi STO @SABi`, sign-extended (BMO VII-5), and MAIN's RESTOR
   reloads them with `SBi @*SABi`. A saved value of 40000 or more has IA and
   BM set once widened, so the restore goes astray (a programmed WRITE made
   with B4 = 57400 hangs). No source says how the hardware avoided this, so
   the emulator is left as is. `tests/mt_system_test.py` has a strict xfail
   (`test_programmed_write_keeps_b_register_above_40000`) that records it.
   The tests use small register values.
21. **Console power-up and typewriter layout (INFERRED).** BMO XII-4 gives
   no power-up sequence beyond the on/off lights. `console.power_on` clears
   the registers, I, ATR and CTR as the clear switches do, keeps memory and
   tags, then resets: halted with FETCH primed. The front panel lights its
   lamps in a 2 s sequence first (BMO says power-up took about four
   minutes), and switching off stops the machine as RESET does. The
   tape punch's feed button punches FLEX_FEED frames at the punch rate for as
   long as it is held. The typewriter's exact tab
   widths are also a choice: a short register's mnemonic is padded to
   column 13 ("tab across 13 positions"), and five spaces follow a completed
   load before any notes. Of the console's nineteen carriage lamps, the
   first eighteen show the digit position over the register; the nineteenth
   is lit once a read-in register is complete and the carriage has tabbed
   past it.
22. **Open: the dynamic memory test's migration (3/12/65).** With SL1 off
   the program (assembled from its source, `programs/dynamic-memory.ap1`)
   fills memory up to 57777 with pseudo-random words and runs its test
   loop for ever.
   With SL1 on it should move itself and carry on ("MIGRATE IF SL. 1 ON"),
   but as transcribed the first move goes wrong: line 46,
   `IF(NEG)SKP @57777`, compares the new copy's top with an immediate
   57777, which BMO VII-5 widens to a negative number (bits 7-39 = bit
   40), so the test never skips. Line 47 then wraps the destination below
   0, and the copy overwrites the T registers it is running from. The
   57777 at 46 (and at 22) is written over in ink on the listing; the
   typed address beneath is not legible, and an earlier bound below 40000
   would have compared as intended. Taking only that one immediate as
   positive does not mend the migration either, so the reading of lines
   43-56 may be wrong too. The emulator is left as BMO describes it.
   `tests/programs_test.py` has a strict xfail
   (`test_dynamic_memory_migrates`) that records it.
23. **The scope's coordinates (INFERRED).** AL68 p.26 names PLT 67000,
   "Plot on oscilloscope or strip chart", and refers to a "Rice Computer
   Manual" we do not have for the details. Every listing that plots puts X
   in the prefix register (to U at SETU) and Y in the operand (to S)
   (CHM 102726235: *120 p.22, *123 p.53, *224 p.67, *245 p.6), so PLT
   plots (U, S). Which bits it uses is inferred from *120 (p.21-22), which
   places character cells with fixed-point fractions (ONE =
   003777777777777777). For each of its five sizes the steps are XINCR =
   2/XLIM across, YINCR = 2/YLIM down and a dot step of 2/(6 XLIM); the
   handwritten "1/27" and so on beside them do not match the octal. Column
   c is at X = c XINCR - ONE and line l at Y = ONE - l YINCR, so the grid
   runs from -1 at the left to +1 at the right and from +1 at the top to
   -1 at the bottom. PLT therefore takes each mantissa as a signed
   ones'-complement fraction with (0, 0) at the centre of the screen.
   *224's reversed picture, X negated (p.67, `-T7 PLT T4`), is then a
   mirror image about the centre, and *123's axis from -1 to +1 (p.53)
   spans the screen. The emulator does that: X runs right and Y up, minus
   zero is zero, the exponent is ignored, and every word is on the
   screen. The converters' resolution is not known, so a point keeps all
   47 bits. The other OP1 = 7 codes are in no source and hang;
   OP3 and OP4 are ignored. This is reconstruction `scope-coordinates`
   (`docs/genie/reconstructions.md`). The final report (CHM 102726204)
   gives the display scopes. From mid-1963 the display was "An ordinary
   laboratory oscilloscope", with a "small screen" and a 16 mm camera,
   writing "a 512 x 512 dot raster" (p.3-4). In 1967-68 it became a
   "Tektronix 611 display storage scope" writing "the 1024 x 1024 dot
   raster" (p.12). The report never names the lab scope, so the panel
   draws a round lab-scope face in 1963 and 1966, with the square
   inscribed and a faint graticule. From 1968, and in the superset, it
   draws the 611's 21 x 16.3 cm screen with the square filling its height
   (`EraRules.storage_scope`; reconstruction `scope-face`). The film's
   pictures are the square alone on either scope. The two rasters suggest
   10-bit converters in 1968 and 9-bit ones before, but PLT still keeps
   every bit.
24. **The scope's frames and erasing (INFERRED).** No order erases the
   screen, and no source says how it was erased. In 1963 a 16 mm camera
   photographed it, with its shutter "open except when the film is being
   advanced" (CHM 102726235 p.16); by 1967 it was a storage scope (GENIE
   1967 p.40). `Machine.scope` keeps the screen, every point since the
   last erase, and the film: ADV closes a frame, empty or not, and an
   erase (the panel's button, or GENIE's DISPLAY) closes one that has
   points. This is reconstruction `scope-frames`. On the panel, the lab
   scope's P11 glow fades in about 50 ms of machine time, and the 611
   keeps its picture until erased (reconstruction `scope-phosphor`).
25. **A stop code outside repeat mode (INFERRED).** BMO VII-23 says only
   that a stop code "turns off repeat mode light when reading" and that a
   7th-hole frame "is not read into U". Feeds and deletes are skipped,
   and in repeat mode a stop code turns repeat mode off and the read goes
   on, so the LOAD switch reads the start word after it (`devices.
   self_loading_tape`). Outside repeat mode a stop code ends RTR or RHX
   with U and R as they were. *244 SCOPE FORMAT READ (July 1963, CHM
   102726235 p.2-5) needs this: it reads each hexad with U holding a
   spill marker, `77000...` (the SPILL word), and takes a T6 still equal
   to SPILL as the stop code that ends a block, warning that the tape
   "should not be proceded by any spill character". The READER TEST of
   February 1964 (CHM 102726208 p.50-53) agrees: it reads each hexad with
   U holding T7, `270000...`, and halts at 132 when U still equals T7. No
   hexad read leaves U so; a stop code does, and CONTINUE then starts a
   new block of its test tape.

## Differences in the 1961 programs

The 1961 hardware tests in the operating notes were written for the machine
before BMO (January 1962). By default the emulator follows BMO; these
programs show where the earlier machine differed. With `era=Era.Y1961` (`r1 run
--era 1961`) the emulator follows the 1961 machine on all three (see
*Machine era* below):

- X and P2 are at 77774 and 77775 (BMO: P2 = 77774, X = 77775). The 1961
  A-gating tests "COUNT X" and "COUNT P2" use the swapped addresses.
- 77777 was apparently ordinary memory: A-gating test 20 stores a full
  start order there and obeys it. Under BMO 77777 is the 15-bit FT
  register, so test 20 halts at once. Under 1961 it counts once, returns
  through 77777, and stops there on its second pass, when the word at 77777
  is the count. The 1961 programs disagree among themselves here: tests 42
  and 43 count "FT" at 77777, and 43 (count down) only ends equal to B1 if
  FT is 15 bits. Under 1961 it ends with a full-word count.
- Class 5 store orders with the immediate bit (`ORU→ @242` in the adder
  test) expect the contents of 242, not the literal. Under BMO the
  emulator ORs the literal, so its ERROR matrix gets stray bits; under 1961
  it prints `ERROR`.

## Machine era

The R1 was a research machine: orders, registers, devices and memory were
added and removed over its life, so manuals from different years need not
agree. `Machine(era=...)` (and `r1 run --era YEAR`) gives the machine as
the sources say it was in that year. The era is an `Era` (an `IntEnum`
whose values are years), one for each year a source describes: 1961 (the
operating notes), 1962 (BMO), 1963 (the tape supplement), 1966 (24K core,
AL68) and 1968 (the MT System and SPIREL 1967-68). With no era the machine is the most
compatible superset: BMO plus every later addition, with all of memory;
where eras conflict it follows BMO. The rules are in
`src/r1_emulator/era.py`:

| Rule | Years | Source |
|---|---|---|
| X at 77774, P2 at 77775 | before 1962 | 1961 A-gating tests 36-39 |
| 77777 is memory, not FT | before 1962 | 1961 A-gating test 20 |
| Class 5 immediate takes (M) | before 1962 | 1961 adder test |
| Magnetic tape orders | from 1963 | BMO Class 6 supplement, July 1963 |
| Scope orders PLT and ADV | from 1963 | *120, January 29 1963 (CHM 102726235 p.15) |
| The scope is the Tektronix 611 | from 1968 | Final report, contract year 1967-68 (CHM 102726204 p.12) |
| Memory to 17777 (8K) | before 1966 | Iliffe 2017 |
| Memory to 57777 (24K) | from 1966 | Iliffe 2017; SPIREL 1967-68 |

- Before 1962 the immediate rule covers every class 5 order with the
  immediate bit, the AL68 load orders (OP2 4-5) included.
- The swap moves addresses only. Orders that name a register directly
  (`set_cc` saving CC in P2, the X increment, class 4 OP1=3 by OP4
  number) are unchanged, and `--trace` disassembly still names 77774 P2
  and 77777 FT.
- An address beyond the era's memory hangs the machine (`Halt.HANG`). Tape
  orders check the whole block first: a write hangs before the tape moves,
  a read after it moves but before anything is stored.
  **INFERRED**: no source says what an 8K R1 did with a larger address.
- The orders AL68 lists as added after 1962 are not dated individually, so
  they exist in every era.
- No era rule settles open question 20: the 1964 library programs (MERGE,
  HISTOGRAM, LOG2, PEVAL) need BMO's sign extension and B-modified
  indirect words, and nothing in the 1966-68 sources says the 24K machine
  changed either.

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
need (codewords, the B6-list, TAKE, SAVE, UNSAVE, the print matrix *116,
XCWD's vector and matrix control words) and Python stand-ins for the
square root, logarithm and sine/cosine programs, and for SETPM, PWRTN and
BINDC, whose code is not in the scans (`docs/genie/stand-ins.md`).
`tests/library_test.py` checks each one against values computed in Python.
The printer routines *211 DEC PRINT, *231 EXACT INTEGER PRINT and *252
PRINTER GENERAL PLOT are checked in `tests/printer_library_test.py`
against models of their write-ups; each `.md` shows a sample printout and
where the code and the write-up differ. *216 and *230 are lost
(`programs/spirel-lost-printer-routines.md`). *224 STEREO PLOT draws two
perspective views of a surface on the scope, with an HTR between them for
the camera; `tests/stereo_plot_test.py` checks it, and
`programs/spirel-224-stereo-plot.md` shows the pair. *225 and *226 plot the
level curves of a surface on the scope and on the printer;
`tests/contour_plot_test.py` checks them, and
`programs/spirel-225-contour-plot.md` shows both. *244 reads a typed tape
and *245 draws it on the scope; `tests/scope_format_test.py` checks them,
and `programs/spirel-245-scope-format-plot.md` shows a sample.
*237 (log2 x) survives only as assembler source: `programs/spirel-237-log2.ap1`
is assembled by `r1_emulator.asm` when the test runs. *154 (STEX, storage
exchange) is assembled from `programs/spirel-154-stex.ap1`, the coding example
in the *Assembly Language* manual; its test sets up a STEX domain and checks
allocation, freeing and reorganization. *120 (FIGDSP, characters on the
scope) is the listing with its handwritten corrections applied
(`programs/spirel-120-figdsp.md`); it is checked against its write-up in
`tests/figdsp_test.py`. GENIE's SCOPE plotter, a version of *123 GRAPH, is
`programs/genie/scope.ap1` (`programs/genie/scope.md`).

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

## The MT System

`programs/mt-boot`, `mt-call`, `mt-main` and `mt-mark` (`.ap1`, `.oct`, `.md`)
are the 1966-68 Rice Magnetic Tape System, transcribed from the listing
CHM 102726236. `tests/mt_system_test.py` runs it end to end on a `MagTape`:
MARK lays out a tape, a programmed WRITE dumps a memory load, a programmed
READ restores it, the manual READ goes to SPIREL's entry, and BOOT finds
CALL. The tests use unit 2: the transcribed programs are the unit-2 copies
(the unit-3 CALL in the listing is incomplete). MAIN is self-loaded before
CALL. MARK writes no 370 marker and four 330 markers per sub-block, unlike the
1967 drawing; see `programs/mt-mark.md`.

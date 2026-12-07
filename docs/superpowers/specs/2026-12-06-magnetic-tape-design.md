# Magnetic tape: design

Date: 2026-12-06. Status: implemented.

## Intent

The R1 emulator stops with `Halt.UNIMPLEMENTED` on any Class 6 order with
OP1 = 4, 5 or 6 (`cpu.py`, `_class6`). The aim is to run SPIREL-era magnetic
tape software, not to model a tape transport. The proof is the real Rice
**Magnetic Tape System** (MT System) of 1966–68 running in the emulator:
marking a tape, dumping a memory load to it, and reading it back.

## Goals

- Implement the magnetic tape orders of the 1963 Class 6 supplement (BMO,
  PDF pages 46–47): write data, write marker, read, search for marker,
  each forward or backward; rewind; the no-store read.
- Up to four tape units (0–3), each holding an in-memory tape that a test or
  caller mounts, inspects and reuses, like `TapeReader`.
- Transcribe the MT System programs MAIN, CALL, MARK and BOOT from the listing
  in CHM 102726236 as `programs/*.ap1` and `programs/*.oct`. Each `.ap1`
  must reassemble to its `.oct` word for word (`tests/asm_test.py`), as the
  existing programs do. Each gets a `.md` like the others.
- An end-to-end test (`tests/mt_system_test.py` or in `programs_test.py`)
  that follows the procedures of the 1967 *Magnetic Tape* manual
  (CHM 102726215-05-08):
  1. Self-load CALL, MAIN and MARK from paper tape onto a blank tape on the
     unit their `MTU` selects, mark it, and check the tape layout against
     the manual's Tape Format page.
  2. Load a recognisable memory load, do a programmed WRITE (T7 = K,
     `TRA 57701`) and check (T7) = 0 and the return to the second order
     after the TRA.
  3. Clear memory, do a programmed READ (T7 = K, `TRA 57700`) and check
     memory 10–57377 and the registers come back, with control at the first
     order after the TRA to 57701.
  4. The manual READ path: (T7) ≤ 0 halts with the arrow in U and the block
     number in IL; set SL and CONTINUE.
  5. BOOT from paper tape finds CALL by searching backward.
- `docs/isa.md`: update the Class 6 row and add the tape inferences to
  *Inferences and open questions*. README feature list and a changelog.d
  fragment.

## Non-goals

- Timing, tape motion, start/stop delays, overlapped searches. Every order
  completes at once. The tape search lights (IL 10–13) are never left on.
- Tape faults. No parity errors, no unit malfunction; the error paths of the
  MT System (five retries, the NO halt) are not exercised.
- Saving tapes to files between runs, and a CLI option to mount one. Tapes
  are Python objects, as paper tape is now. (Can come later if wanted.)
- SBSS, SPIREL's backing storage system (*160–*167): its code does not
  survive.
- COPY (also in 102726236). Transcribe it only if time allows; it is not
  needed for the end-to-end test.

## Anti-goals

- Python stand-ins for the MT System programs. The point is that the real
  code runs.
- Changing the orders to suit the programs without saying so. Any behaviour
  the documents do not state is marked **INFERRED** in `docs/isa.md`, with
  the program that depends on it, as the project does for everything else.

## Sources

- BMO supplement to Class 6, July 10, 1963 (`sources/102726213.pdf`, PDF
  pp. 46–47): the orders, TT and FT, and two worked examples.
- AL68 operation codes (`sources/102726215-05-04.pdf`, p. 15–16): WDi 64i00,
  WMi 64i20, RDi 65i00, SMi 66i00, RWi 66i01, BCK 60040, NST 65004. The
  assembler already has these (`asm.py`).
- *Magnetic Tape*, July–August 1967 (`sources/102726215-05-08.pdf`): usage,
  system organisation, tape format, MARK and COPY procedures.
- *Magnetic tape system design notes and program listing*
  (`sources/102726236.pdf`, 62 pages): AP1 listings with octal of MAIN
  (57400–57677), CALL (57700–57777), MARK (57300), BOOT (57400, "on paper
  tape") and COPY (7000), in more than one dated version (1966–68).
- The SPIREL manuals (102726214, 102726215-05-06) describe the MT System's
  console commands and the tape layout.

Both new PDFs are fetched by `scripts/fetch_sources.sh` (added). They have
no text layer; read them as images (PyMuPDF renders the JBIG2 pages).

## Approaches considered

1. **Orders plus the real MT System (chosen).** Implement the orders and
   prove them by running the transcribed 1968 programs end to end. Costs a
   transcription of about 400 words of listing, but tests the orders the
   way they were used, and gives SPIREL a working tape system.
2. Orders plus a small test program written from the two BMO examples.
   Quicker, but nothing historical runs, so wrong guesses about the orders
   would go unnoticed.
3. Python stand-ins for the MT System, like the SPIREL stand-ins in
   `spirel.py`. Rejected: it skips the code the user wants to run.

## Design

### Tape model

A `MagTape` (in `devices.py`) is a list of items and a position. An item is
either a **marker** (8 bits) or a **data word** (54 bits plus 2 tag bits).
The position is an index between items: 0 is the load point (rewound), and
`len(items)` is the end of what has been written. A blank tape is an empty
list.

- **Tags go on tape with the word.** **INFERRED**: the documents never say,
  but a SPIREL memory load is full of tagged codewords, and the MT System
  could not restore a working SPIREL if tags were lost. A read stores the
  tags back with the word.
- **Writing replaces in place.** A write of n words replaces the n items
  after the position (forward) or before it (backward), extending the list
  at the end if needed. A marker write replaces one item. This is what lets
  the MT System rewrite a block of a pre-marked tape between its markers.
  **INFERRED** (a physical tape cannot be partly overwritten so cleanly,
  but the system relies on block positions not shifting).
- A unit has a **NOT WRITE** (write-protect) flag set at mount time.

`Machine` gets `mag_tapes: dict[int, MagTape]` (units 0–3), defaulting to
no tape mounted.

### The orders

From the 1963 supplement. OP2 is the unit. TT addresses the block to write,
FT the block to read, and both step as the words go (up forward, down
backward), leaving them one past the block. (M) is the word count. A block
written backward is the same on tape as one written forward: the word
nearest the front of the tape goes with the lowest address.

| Order | Effect |
|---|---|
| OP1 = 4, OP3 bit 2 = 0 | Write (M) words from (TT). Bit 1: backward. |
| OP1 = 4, OP3 bit 2 = 1 | Write the marker in the last 8 bits of S. TT unused. |
| OP1 = 5 | Read (M) words to (FT). OP3 bit 1: backward. OP4 bit 1: no store (FT unused). OP4 bit 2: clock track B. |
| OP1 = 6 | Search for the marker in the last 8 bits of S, forward or (OP3 bit 1) backward. OP4 bit 3: rewind instead. OP4 bit 2: momentary forward (no effect). |

Search forward leaves the position just after the marker found; backward,
just before it. This is how BOOT (1/20/66) uses them: `SMZ,MTU+40 @377`
(search backward for 377), then `SMZ,MTU @377` (search forward, which finds
that same 377 at once), then `RDZ,MTU @70` reads CALL forward. So a read
never needs to start on a marker. BMO example 2 (search backward for marker
42, then read backward) also works with this rule.

**Error light: IL7** (octal 400 in IL). BOOT turns it off (`ILF 400`)
before each read, then ANDs IL with 400 and retries the search and read if
it is on. So "off" means the read was good. The emulator never turns IL7
on. Confirm that MAIN and CALL test the same light when transcribing them;
if they test another one, it is also left off. **INFERRED** that IL7 is
the tape parity/malfunction ("UME") indicator.

**No OP4 store for tape orders.** OP4 carries tape options for reads
(no store, clock track B) and searches (rewind = 1, momentary forward = 2),
so the paper-tape path's `self._store(f.op4 & 3, …)` must not run for
OP1 = 4–6, or every rewind would store U. The AUX field still works as for
any order (BOOT's read uses `U→R`). **INFERRED** for writes, where the
supplement leaves OP4 undefined.

### Cases the documents leave open (builder decides, marks INFERRED)

- Reading past the end of a block with clock track A. The 1963 note says
  it "is not meaningful". Proposed: the read stops at the marker, leaving
  the rest unstored and the position before the marker.
- Clock track B reads straight through markers ("may be used to read
  successive data blocks with one instruction"): skip markers.
- A search that runs off the end of the tape, or back to the load point,
  without finding the marker; reading or writing with no tape mounted;
  writing to a NOT WRITE unit. Proposed: `Halt.HANG` with a detail, as
  `_hang` does now for orders that would hang the machine.
- The momentary forward order (OP4 bit 2): no effect.

### MT System programs

Transcribe the latest consistent set from 102726236. The listing pages are
dated; MAIN 8/06/68 and 8/09/68, CALL 8/09/68, MARK 1/03/68 and BOOT
1/20/66 are visible. Choose one MAIN and one CALL that agree on their
shared EQUs (CALL's `MAIN`, `MAINLN`, `READIN`, `WRITIN`; MAIN's `CONTRL`,
`SAVE` and so on) and say which in each `.md`.

- They select their unit with `MTU EQU 00300`, i.e. unit 3, the public
  systems tape transport. Test on unit 3.
- BOOT (1/20/66) is older than the others, but it matches the 1968 tape
  format: it searches for marker 377 and reads the CALL that follows it,
  which is where MARK's layout puts CALL. The older format in the 1964
  SPIREL manual (system mark 0, file marks 100–130) is not used. If
  MAIN, CALL and MARK still turn out not to fit together, use the older
  dated versions in the same listing before changing any code, and record
  the choice in the `.md`.
- MAIN and CALL live at 57400–57777, the MT System dumps 10–57377 and keeps
  fast and special registers in 40–77 (the handwritten "Storage locations"
  page lists which).
- The tape layout to check after MARK (manual, Tape Format): leader of
  markers 201, then MAIN, marker 377, CALL, then per block: block number
  marker, 376, sub-block 10–7777, 375, 10000–17777, 374, 20000–27777, 373,
  30000–37777, 372, 40000–47777, 371, 50000–57377, 370, then 201 and MAIN
  again. Read the exact sequence from MARK's code rather than the drawing.
- Normally 40 (octal) blocks. The test may stop MARK early (B1 holds the
  block being written) or let it run; a full mark is 32 × 24K words, which
  is fine in memory but check the run time against the slow-test marker.
- Each program self-loads from paper tape. Use `self_loading_tape` and
  `Machine.load_paper_tape`, as `programs_test.py` does.

## Left to the builder

- Module layout (a `MagTape` class in `devices.py` is the suggestion).
- How the test builds the memory load to dump.
- Whether to add a `Halt` value for tape errors or reuse `HANG`.
- Whether `r1 run` gains a way to mount tapes (not required).
- Assembler changes if the listings use syntax `asm.py` does not handle yet
  (for example `SMZ,MTU,BCK`, which ORs operation names).

## As built

The design held except for these points, found when the MT System ran:

- Tests use tape unit 2. The transcribed programs are the unit-2 copies; the
  unit-3 CALL in the listing is incomplete.
- MAIN is self-loaded before CALL.
- MARK writes no 370 marker and four 330 markers per sub-block, unlike the
  1967 drawing (`programs/mt-mark.md`).
- Two CPU changes were needed beyond the tape orders: indirect addresses
  fetched from a special register give their plain 15 bits, and RPA and the
  other replace orders replace only the named part of the word at M. Both are
  in `docs/isa.md` as INFERRED.
- One question stays open: B registers of 40000 or more saved by CALL's SAVE
  (`docs/isa.md`, open question 20; strict xfail in `tests/mt_system_test.py`).
- The assembler accepts EQU symbols in combined operation names (`SMZ,MTU,BCK`)
  and `OCT Z`.

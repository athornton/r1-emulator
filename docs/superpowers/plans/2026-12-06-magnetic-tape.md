# Magnetic Tape Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement the R1 magnetic tape orders (Class 6, OP1 = 4, 5, 6) and prove them by running the transcribed 1966–68 Rice Magnetic Tape System (BOOT, CALL, MAIN, MARK).

**Architecture:** A `MagTape` in `devices.py` holds a list of markers and tagged words plus a position. `Machine` gets four tape units, and `_class6` hands OP1 = 4–6 to a new `_mag_tape` method. The MT System programs are transcribed as `programs/mt-*.ap1/.oct/.md`, checked word for word by the existing `tests/asm_test.py`, and run end to end in `tests/mt_system_test.py`.

**Tech Stack:** Python 3.13, pytest, uv, nox. No new dependencies.

**Spec:** `docs/superpowers/specs/2026-12-06-magnetic-tape-design.md`

## Global Constraints

- Orders as in the BMO 1963 supplement (PDF pp. 46–47). OP2 = unit 0–3. OP3 bit 1 (value 4) = backward. Write: OP3 bit 2 (value 2) = write the marker in the last 8 bits of S. Read: OP4 bit 1 (4) = no store, OP4 bit 2 (2) = clock track B. Search: OP4 bit 3 (1) = rewind, OP4 bit 2 (2) = momentary forward.
- TT (77776) addresses the write block and FT (77777) the read block. Both step by one per word (up forward, down backward) and are 15 bits.
- The word nearest the front of the tape goes with the lowest address, in both directions.
- Tags are written to and read from tape with each word (INFERRED).
- Writes replace items in place, extending the tape at the end (INFERRED).
- A search forward leaves the position just after the marker. A search backward leaves it just before.
- IL7 (`light(7)`, octal 400) is the tape error light. The emulator never turns it on.
- Tape orders do no OP4 store. The AUX field works as for any order.
- Not found, no tape mounted, or a write to a NOT WRITE unit → `self._hang(...)` (`Halt.HANG`).
- Everything the documents don't state goes in `docs/isa.md` marked **INFERRED**.
- Commit messages end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **A backward block round trip.** A block written backward and read forward (and the reverse) must land at the same addresses. Test in Task 2.
2. **A read that meets a marker early** (clock track A). It stores only the words before the marker and stops before it. Clock track B skips the marker. Test in Task 1.
3. **A search past the end or back past the load point.** It must hang with a clear detail and not loop. Test in Task 2.
4. **TT/FT wrapping and the no-store read.** A no-store read leaves FT and memory alone but still moves the tape. Test in Task 2.
5. **Rewriting a block in the middle of a tape.** The markers after it must stay where they are. Test in Task 1.

---

### Task 1: `MagTape` device

**Files:**
- Modify: `src/r1_emulator/devices.py` (add after `TapePunch`)
- Test: `tests/magtape_test.py` (create)

**Interfaces:**
- Produces, in `devices.py`:
  - `@dataclass(frozen=True) class Marker: value: int` (0–377 octal)
  - `@dataclass(frozen=True) class TapeWord: word: int; tag: int = 0`
  - `@dataclass class MagTape: items: list[Marker | TapeWord] = []`, `position: int = 0`, `not_write: bool = False`
  - `MagTape.rewind() -> None`
  - `MagTape.write_words(words: list[TapeWord], *, backward: bool) -> None`: `words` in front-to-back order. Forward replaces `items[pos:pos+n]` and leaves pos + n. Backward replaces `items[pos-n:pos]` and leaves pos − n. If pos − n < 0, raise `TapeError`.
  - `MagTape.write_marker(value: int, *, backward: bool) -> None`: the same, for one `Marker(value & 0o377)`.
  - `MagTape.read_words(n: int, *, backward: bool, through_markers: bool = False) -> list[TapeWord]`: returns up to n words in front-to-back order and moves past them. With `through_markers=False` it stops at the first `Marker` (the position stays on the near side of it) or at the end of the tape or the load point. With `True` it skips markers.
  - `MagTape.search(value: int, *, backward: bool) -> bool`: forward leaves the position after the matching marker; backward leaves it before. If nothing matches, return False and leave the position at the end of the tape (forward) or at 0 (backward).
  - `class TapeError(Exception)`
  - `MagTape.markers() -> list[tuple[int, int]]` (index, value), for tests and docs.

- [ ] **Step 1: Write the failing tests** in `tests/magtape_test.py`:

```python
def test_write_then_read_forward():
    t = MagTape()
    t.write_marker(0o42, backward=False)
    t.write_words([TapeWord(1, 2), TapeWord(3)], backward=False)
    t.rewind()
    assert t.search(0o42, backward=False)
    assert t.read_words(2, backward=False) == [TapeWord(1, 2), TapeWord(3)]


def test_search_backward_stops_before_marker():
    t = MagTape([Marker(0o377), TapeWord(7)], position=2)
    assert t.search(0o377, backward=True) and t.position == 0
    assert t.search(0o377, backward=False) and t.position == 1


def test_read_stops_at_marker_track_a():
    t = MagTape([TapeWord(1), Marker(5), TapeWord(2)])
    assert t.read_words(3, backward=False) == [TapeWord(1)]
    assert t.position == 1


def test_read_track_b_skips_markers():
    t = MagTape([TapeWord(1), Marker(5), TapeWord(2)])
    assert t.read_words(2, backward=False, through_markers=True) == [
        TapeWord(1),
        TapeWord(2),
    ]


def test_read_backward_returns_front_to_back():
    t = MagTape([TapeWord(1), TapeWord(2)], position=2)
    assert t.read_words(2, backward=True) == [TapeWord(1), TapeWord(2)]
    assert t.position == 0


def test_rewrite_in_middle_keeps_later_markers():
    t = MagTape(
        [Marker(1), TapeWord(0), TapeWord(0), Marker(2), TapeWord(9)]
    )
    t.search(1, backward=False)
    t.write_words([TapeWord(5), TapeWord(6)], backward=False)
    assert t.items == [
        Marker(1),
        TapeWord(5),
        TapeWord(6),
        Marker(2),
        TapeWord(9),
    ]


def test_search_not_found():
    t = MagTape([Marker(1)])
    assert not t.search(2, backward=False) and t.position == 1
```

- [ ] **Step 2: Run** `uv run pytest tests/magtape_test.py -v`. Expected: import error / FAIL.
- [ ] **Step 3: Implement** the interfaces above in `devices.py`.
- [ ] **Step 4: Run** `uv run pytest tests/magtape_test.py -v`. Expected: all pass.
- [ ] **Step 5: Commit** `git add src/r1_emulator/devices.py tests/magtape_test.py && git commit -m "Add the magnetic tape device"`

### Task 2: Tape orders in the CPU

**Files:**
- Modify: `src/r1_emulator/cpu.py`: `Machine` fields, `_class6` (around line 990), new `_mag_tape`
- Test: `tests/magtape_test.py` (add the CPU tests)

**Interfaces:**
- Consumes: Task 1's `MagTape`, `TapeWord`, `Marker`.
- Produces: `Machine.mag_tapes: dict[int, MagTape]` (default empty dict, so no units are mounted). `Machine.mount_mag_tape(unit: int, tape: MagTape) -> None`. `IL_TAPE_ERROR = light(7)` in `cpu.py`.

Write the tests with the assembler, as `asm_test.py` does, so the orders are named as in the listings (`WD3`, `WM3`, `RD3`, `SM3`, `RW3`, `BCK`, `NST`). Use `@` immediate operands for markers and word counts, as BOOT does (`SMZ,MTU @377`). If the assembler rejects an op name combined with an EQU expression such as `SMZ,MTU+40`, fix that in Task 3, not here; here use the plain `SM3`/`SM3,BCK` forms.

- [ ] **Step 1: Write the failing tests:**
  - `test_bmo_example_1_and_2`: BMO example 1 with unit 3. Put 200 (octal) known words with tags at 10001–10200. Run `WM3 @177`, then `TT := 10001` (use `STT`), `WD3 @200`, `WM3 @42`. Then move on past the block by writing a few more words. Then BMO example 2: `SM3,BCK @42`, `FT := 15240` (`SFT`), `RD3,BCK @200`. Assert memory 15041–15240 equals the original words and tags, FT == 15040, and TT == 10201.
  - `test_write_backward_read_forward_same_addresses`: write 3 words backward from TT = 2002 (the last word), then search and read them forward to FT = 3000. Assert 3000–3002 holds the words that were at 2000–2002, in order.
  - `test_no_store_read_moves_tape_only`: `RD3,NST @2`. Memory at FT and FT itself are unchanged, and `tape.position` advanced by 2.
  - `test_rewind`: `RW3` → `position == 0`, and memory at M is unchanged (no OP4 store).
  - `test_search_not_found_hangs`: `SM3 @5` on a tape without 5 → `m.halt is Halt.HANG` and `"marker 005"` is in `m.halt_detail`.
  - `test_no_tape_hangs`: `RD2 @1` with nothing mounted on unit 2 → `Halt.HANG`.
  - `test_not_write_hangs`: a write to a tape with `not_write=True` → `Halt.HANG`.
  - `test_error_light_stays_off`: after any read, IL7 is off.
- [ ] **Step 2: Run** `uv run pytest tests/magtape_test.py -v`. Expected: the new tests FAIL (UNIMPLEMENTED halt).
- [ ] **Step 3: Implement** `_mag_tape(self, f: isa.Fields) -> None`, called from `_class6` for OP1 in (4, 5, 6) instead of the UNIMPLEMENTED halt (keep that halt for OP1 = 2, 3). Unit = `f.op2 & 3`. A write takes words from `self.mem`/`self.tags` and a read stores through `self.write(addr, word, tag)`. Word count = `self.m` (the M after SETS). Forward: addresses TT … TT+n−1, then TT += n. Backward: addresses TT−n+1 … TT, then TT −= n. The same holds for FT. A short read stores the k words it got next to FT the same way and steps FT by k. Mask TT and FT with `SHORT_MASK`. Translate `TapeError` and a False search into `self._hang(...)`. Do not call `self._store` for these orders. A read with OP4 bit 2 passes `through_markers=True`. A search with OP4 bit 2 (momentary forward) does nothing, and with OP4 bit 3 it rewinds instead of searching.
- [ ] **Step 4: Run** `uv run pytest -q`. Expected: everything passes, including the existing 653.
- [ ] **Step 5: Commit** `git commit -am "Implement the magnetic tape orders"` (add `tests/magtape_test.py`).

### Task 3: Transcribe BOOT and CALL

**Files:**
- Create: `programs/mt-boot.ap1`, `programs/mt-boot.oct`, `programs/mt-boot.md`
- Create: `programs/mt-call.ap1`, `programs/mt-call.oct`, `programs/mt-call.md`
- Modify: `src/r1_emulator/asm.py` only if the listings need syntax it lacks
- Test: `tests/asm_test.py` (covered automatically by `test_reassembles_listing`)

**Source:** `sources/102726236.pdf`, rendered with PyMuPDF at 220 dpi (`uv run --no-project --with pymupdf python -I <script>`). BOOT is "1/20/66 16.22 … on Paper Tape" (PDF p. 26) with its octal on a later page. CALL is "TAPE SYSTEM CALL PROGRAM", ORG 57700. Take the 8/09/68 version and its octal page, and record the PDF pages in the `.md`. Follow `docs/transcribing.md` and the format of the existing `programs/*.oct` header comments.

- [ ] **Step 1:** Transcribe the `.oct` files from the octal pages: address, word in listing groups, `; source line`.
- [ ] **Step 2:** Transcribe the `.ap1` sources from the source pages, keeping the handwritten notes as comments in the `.md`, not the source.
- [ ] **Step 3: Run** `uv run pytest tests/asm_test.py -k "mt_boot or mt_call" -v`. Expected: PASS. If it fails on syntax (for example `SMZ,MTU+40`, ORing an op with an EQU symbol plus a constant), add that to `asm.py` with a unit test in `asm_test.py` (`one(" SMZ,MTU+40 @377")` with `MTU EQU 300` gives `66340`), then rerun. Where the octal and the source disagree, the octal wins: note it in the `.md`, as the other programs do.
- [ ] **Step 4:** Write the `.md` files: pages, date, purpose, how to load (BOOT: LOAD from paper tape; CALL: self-load, stops at `HTR Z`), entry points 57700 (READ) and 57701 (WRITE), the IL7 retry loop, and which unit (`MTU EQU 300` → unit 3).
- [ ] **Step 5: Commit** `git add programs/mt-boot.* programs/mt-call.* src tests && git commit -m "Transcribe the MT System BOOT and CALL"`

### Task 4: Transcribe MAIN

**Files:**
- Create: `programs/mt-main.ap1`, `programs/mt-main.oct`, `programs/mt-main.md`

MAIN is "MAIN TAPE SYSTEM PROGRAM", ORG 57400, six source pages plus octal, dated 8/06/68. The listing has more than one version. Choose the one whose EQUs and entry points (`READIN`, `WRITIN`, `CONTRL`, `SAVE`, `SAP2` …) agree with the CALL chosen in Task 3, and say which in the `.md`. The handwritten "Storage locations" page (PDF p. 1, 40 = R … 65 = U) goes in the `.md`.

- [ ] **Step 1:** Transcribe `mt-main.oct`.
- [ ] **Step 2:** Transcribe `mt-main.ap1`.
- [ ] **Step 3: Run** `uv run pytest tests/asm_test.py -k mt_main -v`. Expected: PASS (same rules as Task 3, step 3).
- [ ] **Step 4:** Write `mt-main.md`: the block and sub-block layout, the five-try logic, the IL7 test, the NO and arrow halts, and the T7 return codes (0, −1, −2). Check whether MAIN tests IL7 like BOOT, and record which light it tests.
- [ ] **Step 5: Commit** `git commit -m "Transcribe the MT System MAIN program"` (add the three files).

### Task 5: Transcribe MARK

**Files:**
- Create: `programs/mt-mark.ap1`, `programs/mt-mark.oct`, `programs/mt-mark.md`

MARK is "TAPE SYSTEM MARK PROGRAM", ORG 57300, two source pages plus octal, dated 1/03/68.

- [ ] **Step 1:** Transcribe `mt-mark.oct`.
- [ ] **Step 2:** Transcribe `mt-mark.ap1`.
- [ ] **Step 3: Run** `uv run pytest tests/asm_test.py -k mt_mark -v`. Expected: PASS.
- [ ] **Step 4:** Write `mt-mark.md`: the procedure from the 1967 manual (Tape Preparation), the exact marker sequence it writes (read it from the code), the address of the block-count constant (normally 40 octal), and B1 = the block being written.
- [ ] **Step 5: Commit** `git commit -m "Transcribe the MT System MARK program"`.

### Task 6: Run the MT System end to end

**Files:**
- Create: `tests/mt_system_test.py`

**Interfaces:**
- Consumes: `Machine.mount_mag_tape`, `MagTape`, `Marker`, `TapeWord` (Tasks 1–2); `programs/mt-*.oct` (Tasks 3–5); `self_loading_tape` and `octfile` as in `tests/programs_test.py`.

Helpers in the test module:
- `self_load(m: Machine, name: str, start_order: int) -> Halt`: mount `self_loading_tape(origin, words, start_order)` from `programs/{name}.oct`, `m.load_paper_tape()`, `m.run()`. Following the 1967 manual, CALL and MAIN stop at `HTR Z` and MARK at `HTR 57300`.
- `marked_tape(blocks: int) -> tuple[Machine, MagTape]`: a fresh machine with a recognisable memory load. Every address a in 10–57277 holds a word derived from a, with tag `a % 4`, and SPIREL-like registers are set. Mount a blank `MagTape()` on unit 3. Self-load CALL, MAIN, MARK. Set MARK's block count to `blocks` (patch the constant found in Task 5). CONTINUE, and run until the manual-READ arrow halt (U == MAIN's `ARROW` word).

Tests:
- [ ] **Step 1: Write the failing tests:**
  - `test_mark_layout`: `marked_tape(2)`. `tape.markers()` begins with the leader of 201 markers, then 377 after MAIN, and the words after 377 equal CALL's words. Each block is the block-number marker, then 376, then data, 375, … 370, matching the Tape Format page and the sequence recorded in `mt-mark.md`.
  - `test_programmed_write_and_read`: after `marked_tape(2)`, CONTINUE out of the arrow halt as the manual READ does with SL = 0. Then put a small program at 1000: `LT7 2` (T7 = 2), `TRA 57701`, `HTR 1`  (return after read), `HTR 2` (return after write). Run it and assert it halts at the "return after write" HTR with (T7) == 0. Clear 10–57377 (keep 57400–57777). Set T7 = 2 and start at 57700. Run, and assert it halts at the "return after read" HTR with memory 10–57377 and tags as before the write.
  - `test_programmed_write_bad_block`: T7 = 77 (above the block count) → returns with (T7) == −1 (ones' complement, `int_to_word(-1)`).
  - `test_manual_read_arrow_halt`: T7 = 0, `TRA 57700` → HTR with U == the ARROW word and the block number in IL. Set SL = 2 and CONTINUE → block 2 is read.
  - `test_boot_finds_call`: from a tape left by the write test, clear 57700–57777, LOAD the BOOT paper tape → it searches back to 377, reads CALL into 57700, and reaches the arrow halt.
  - `@pytest.mark.slow test_mark_full_tape`: `marked_tape(0o40)` marks all 40 blocks, and `tape.markers()` holds 40 block-number markers.
- [ ] **Step 2: Run** `uv run pytest tests/mt_system_test.py -v`. Expected: FAIL at first, then iterate on the emulator until it passes. Any change to the orders' behaviour goes back into Task 2's tests and `docs/isa.md` as INFERRED, with the program that needed it.
- [ ] **Step 3: Run** `uv run pytest -q` and `uv run pytest -q -m slow`. Expected: all pass. Keep the fast tests under about 10 s in total.
- [ ] **Step 4: Commit** `git add tests/mt_system_test.py && git commit -m "Run the MT System end to end"`.

### Task 7: Documentation and changelog

**Files:**
- Modify: `docs/isa.md` (Class 6 row; *Inferences and open questions*: tags on tape, write in place, read stops at marker, track B, hang cases, IL7, no OP4 store; the source list gains the 1967 *Magnetic Tape* manual and 102726236)
- Modify: `README.md` (feature list: magnetic tape and the MT System; drop "Magnetic tape … not done", keep the analog orders)
- Create: `changelog.d/<scriv fragment>` via `uv run scriv create` (New features: magnetic tape orders and the MT System programs)
- Modify: `docs/superpowers/specs/2026-12-06-magnetic-tape-design.md` status → implemented

- [ ] **Step 1:** Make the edits.
- [ ] **Step 2: Run** `uv run nox` (lint, typing, tests, docs). Expected: all sessions pass.
- [ ] **Step 3: Commit** `git commit -am "Document magnetic tape"` (add the changelog fragment).

# GENIE's SCOPE: the oscilloscope plotter: design

Date: 2026-12-26. Status: questions answered by the user (2026-12-26).

## Intent

The emulator has a display scope (PLT and ADV, the console-devices
project), but no GENIE program can draw a graph on it. CHM 102726235 has
SCOPE, "the Genie-compatible version of the AP1 subroutine GRAPH, *123"
(p.48), called from GENIE as

    EXECUTE SCOPE(XVEC,+RxRyPD,+AGLxLy,YVEC,XMIN,XMAX,YMIN,YMAX,i)

Its code survives, so this project transcribes it and runs it as R1 code,
with the programs it calls. Nothing about the plot is reconstructed. The
reconstructions are confined to what SCOPE's code doesn't contain: the
loader that brings it in, and the one SPIREL routine whose code is lost.

## Sources (102726235, PDF pages)

- **p.48-49, SCOPE's write-up** (handwritten, undated). The parameters:
  - XVEC, the X vector, omitted to plot Y against its index;
  - two 4-digit octal numbers, `+RxRyPD` and `+AGLxLy`;
  - YVEC;
  - XMIN, XMAX when Rx = 3 or 7 (integers when XVEC is omitted);
  - YMIN, YMAX when Ry = 3 or 7;
  - i, "a positive decimal integer 3, 4, ..., 8 indicating the number of
    parameters preceding i".

  p.49 gives seven example calls. Its note: "If labels are requested,
  program *120 FIGDSP must be loaded along with SCOPE".
- **p.50-55, SCOPE's assembly listing, lines 1-563.** It is *123 with a
  GENIE entry in front. The entry (words 1-23):
  - saves T7;
  - takes i through `*B6-1`; its parity says whether XVEC is present;
  - builds GRAPH's control word in T7 from the parameter words on the
    B6-list (`*PF+B6+1`, `*PF+B6+2`, `PF+B6+3`, shifted into place);
  - calls GRAPH (word 24);
  - drops the parameters with `AB6` (SIXFIX, its address set to -i);
  - restores T7 and returns through PF (EXEX).

  GRAPH reaches the range values through the parameter words
  (`LDR+50 *B6-13`, `*B6-14`, `*B6+PF-13`, `*B6+PF-14`), not as values
  on the B6-list as *123 does. It plots with PLT (67000) only. It calls
  only *136 SAVE, *137 UNSAVE and *120 for the labels.
- **p.56-62, SCOPE's symbol table and octal**, relative addresses 1-561,
  with working storage (MY ... TEMP) to 575.
- **p.29-31, *123's own write-up** (Jo Kathryn Mann, April 2 1963), the
  "mimeographed explanation" p.48 refers to. It defines every option
  digit:
  - Rx, Ry: the ranges 0-7;
  - P: the projections;
  - D: the data points;
  - A: the axes;
  - G: the ten- or eleven-point grid;
  - Lx, Ly: the labels, short decimal or short octal through *120.

  It also gives the rule that points out of range are omitted. Its
  listing (p.35-47) is the plain *123. SCOPE contains GRAPH, so *123 is
  not transcribed separately.
- **p.14-28, *120 FIGDSP** (January 29 1963):
  - p.15-16: the write-up. Modes by (B1): short and long octal, hexad,
    film advance, long and short decimal. Line (B2), position (B3) and
    size (B4).
  - p.18: the font (already used by PLOT, `scope-font-120.txt`).
  - p.20-28: the listing, dated 2/6/63, and its octal.

  The listing carries **handwritten corrections**: struck lines, with
  replacements in the margin (for example lines 36-43 and 60-73).
  *120 calls *SAVE and *BINDEC (*155) by name.
- **SP64 p.53 and SP68 p.94, *155 BINDC.** It converts (T4) to 18
  printer hexads in T4 and T5: floating `±d.ddddddddddd±dd`, or a
  blank-filled integer. T6, T7 and B1-B3 are not preserved. Its code is
  in neither manual.
- **SP64 and SP68, the codeword lists.** In both SPIRELs, *120 is DIADMP
  (diagnostic dump). FIGDSP takes the number when it is loaded, as p.49
  says to; the emulator has no DIADMP to displace.

## How GENIE calls SCOPE (checked by compiling)

`EXECUTE SCOPE(XVEC,M,N,YVEC,-5.5,2.5,-3.0,5.0,8)` compiles to the same
pushes in both dialects:
- `CLA+2 XVEC,B6+1` for a vector;
- `Z BAU+2 @M,B6+1` for a scalar, its address;
- `←Pn` words for constants, then their addresses.

The call itself is `TSR @*SCOPE` in 1964 and `TSR *SCOPE` through a
reference word in 1967. `+3301` is an octal constant in both: "A string of 18 or fewer octal
numerals immediately preceded by a unary '+' ... is a right-adjusted
octal configuration" (1964 p.8; 1967 p.9 has the same words). So the parameter words are
addresses, which is why SCOPE's GRAPH reads through `*`.

## Goals

1. **Transcribe SCOPE** into `programs/genie/scope.oct`, with
   `programs/genie/scope.md`. Read both from the page images, not the OCR,
   as POLY's and *225's were. Every word is checked against the
   assembly listing's fields, and any uncertain digit is noted.
2. **Transcribe *120 FIGDSP** into `programs/spirel-120-figdsp.oct`, with
   its `.md`. The handwritten corrections are applied: they are what
   ran. The printed octal is checked against
   the uncorrected lines, and each correction becomes a noted word change.
3. **A BINDC (*155) stand-in** in both GENIE SPIRELs, from SP64 p.53 and
   SP68 p.94: Python, with the registers as documented. It sits in
   `stand-ins.md` like the other stand-ins, and its output format is a
   reconstruction where the manuals' rendering is unclear (the sign of
   the exponent, and the blanks before an integer).
4. **Loading.** When a compiled program calls SCOPE and no program given
   defines it, the run loads `scope.oct` by name, as the symbolic loader
   loads a program (1964 p.49-51; SP68 p.34), and `spirel-120-figdsp.oct`
   at *120. *120 is loaded whether or not labels are asked for: p.49 makes
   it optional, not forbidden. How a library program not in the 1964
   numbered library or LIB67 comes onto the machine is a reconstruction
   (`scope-load`).
5. **The dialects SCOPE runs in are decided by running it, not by
   adapting it.** GRAPH's offsets below its SAVE frame (`*B6-13`,
   `*B6-14`) fit a frame of one length:
   - the 1964 SAVE's frame is as long as the registers it selects, plus
     (R);
   - the 1968 SAVE's is a fixed 12 octal words (call 27).

   Under each SPIREL, the first plan task runs a SCOPE call with known
   ranges and checks the values GRAPH picks up. Where it does not run as
   written, SCOPE is not offered in that dialect: a call is a compile
   error naming the reason. That outcome goes back to the user before any
   later task proceeds. (Expectation, not a decision: it fits 1964 only.)
   The same check is run for *120 under each SPIREL.
6. **Demos and tests**:
   - a demo program for each dialect SCOPE runs in, built from p.49's
     examples, with data;
   - its `--scope` pictures checked by tests that compute, independently
     from *123's write-up, where the data points, axes, grid and labels
     must fall:
     - the range rules 0-7, including rounding up to 1, 2 or 5 times a
       power of ten;
     - the omission of out-of-range points;
     - the grid's ten or eleven rows;
     - the labels' text drawn by *120.
   - *120 tested on its own: each mode, size and the truncation at the
     right edge;
   - BINDC tested against the documented forms.
7. **Docs**:
   - `docs/genie/index.md`: SCOPE, and how to run it;
   - the user guide;
   - `stand-ins.md`: BINDC;
   - `reconstructions.md`: `scope-load`, and BINDC's format if needed;
   - the plan's calls from 135;
   - a changelog fragment;
   - a README line.

## Non-goals

- *123 GRAPH on its own, called with a control word in T7 from AP1. Its
  listing is the same code without the entry; it could follow later.
- *224 stereo plot, *225/*226 contour plots and *244/*245 scope format.
  These are other scope programs in the same binder.
- Changes to SCOPE's code to make it fit a dialect it was not written
  for.
- A GENIE vocabulary entry: SCOPE is a library program called by name,
  not a word of either language.
- The panel. It runs 1967 GENIE only. If SCOPE turns out to be 1964 only,
  whether to let the panel run 1964 GENIE is a separate question for the
  user.

## Decided by the user (2026-12-26)

1. *120 is transcribed with its handwritten corrections applied.
2. SCOPE and *120 are loaded automatically when a program calls SCOPE
   and no program given defines it.
3. If SCOPE runs as written under only one SPIREL, it is offered in that
   dialect only; a call from the other is a compile error naming the
   reason. Its code is not changed.

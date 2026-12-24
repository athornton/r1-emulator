# Change log

r1-emulator is versioned with [semver](https://semver.org/).

Find changes for the upcoming release in the project's [changelog.d directory](https://github.com/athornton/r1-emulator/tree/main/changelog.d/).

<!-- scriv-insert-here -->

<a id='changelog-0.6.0'></a>
## 0.6.0 (2026-12-24)

### New features

- 1964 GENIE (`--era 1963`) now has its vector and matrix arithmetic: `+`, `-` and products of vectors and matrices, scalar multiples, INV and TRAN, vector and matrix results of programs, conditional vector and matrix equations, and PUNCH and READ of vectors and matrices, each by the 1964 notes' runtime routines (\*221-\*231). Errors the notes do not cover stop the run with a `GENIE:` message.
- 1967 GENIE has complex numbers: COMPLEX scalars, vectors, matrices and ARRAYs, `x+/y` and `x-/y`, arithmetic and powers, the complex library (RE, IM, MOD, CONJ, POLAR, CARTN, ITIMES, the complex elementary functions, CINV, CTRAN, CDET, CSOLN and their matrix forms), complex parameters, results and calls, and complex PRINT, DATA, PUNCH, READ, DPUNCH, INPUT and OUTPUT. The manual's INVERT, a complex matrix inverse (1967 p.75-81), runs as printed with a driver in `programs/genie/`.
- The rest of the 1967 GENIE library runs: MEAN, STNDV, MAX, MIN, CHISQ, QCONF, MODUL and RANDM; CONVL, CRCOR, ORTHOG, VREV, DIAG and TTAKE; MINDEX, MINSERT, MPATCH, MTAKE and ATAKE; FFT, FFTC, RTRAN, FTRAN and ITRAN; and PLOT on the line printer. Calls of fast-parameter programs compile, and PUNCH and READ take a function's program block. Where the manuals leave what a routine did open, the behaviour is a marked reconstruction, listed in `docs/genie/reconstructions.md`, and `r1 genie --run` names the reconstructions a run used on standard error. ACCEPT and DISPLAY are deferred until the emulator models the console typewriter and the storage scope.
- GENIE's CONTROL and CCONTROL compose the whole SPIREL control word and print a block in octal, hexad or decimal, or punch it in hexad with tags and checksum, in both dialects; a 1967 word breaking LIB67 p.61's rule prints `ERROR IN CONTROL PARAMETERS` and the run goes on.
- GENIE's PUNCH writes each word's own tag and READ stores it (SP64 p.31), so a tagged block punched and read back keeps its tags.
- The 1964 utility programs SMBLZ (\*172) and CNTXT (\*174) run, built from 1964 p.52-53, and the 1964 run-tape reader reads SPIREL's absolute-read, correct and load-by-name control words, so their tapes read back.
- 1967 GENIE multiplies out an integer raised to a constant power 1-7, as 1967 p.102 says, instead of calling FXEXP.
- GENIE comments on standard error when `LET #NAME=+nnnnn` gives five digits for a declared name: five digits define an operation code, not an address, so the name keeps its declared meaning; the comment shows the six-digit address form.

### Bug fixes

- The CPU gives a zero floating product its normalisation shifts (BMO XI-4): FMP of a zero product left an approximate zero of exponent +6, which wiped out an addend below 256, so a GENIE integer 0 floated and added to 2.5 gave 2.0.
- GENIE fixes: DATA's reader starts each tape in lower case again; the 1967 integer constant fold is bounded; 1968 XCWD and UNSAVE errors, and DPUNCH of an integer too large to read back, stop the run with a `GENIE:` message; a bare function name outside an argument list is an error; `Z` is typeless; TITLE labels no longer collide. A 1967 external with a fixed address (`LET #AA=+200`) is reached at that address, not linked by name.
- GENIE refuses RESULT anywhere but as a whole left-hand side, as 1964 p.78 and 1967 p.87 require: a scalar RESULT read in a formula compiled, and read T7 after a call in the same formula had replaced it, so `RESULT = RESULT + H(A)` gave a wrong answer. A subscripted function name, `F_(2) = 1.0`, is refused as `F = 1.0` is, and a 1964 subscripted scalar held in T4-T6 is no longer overwritten by a preload before it is read.
- A 1964 name LET to CC is refused when subscripted, as it is unsubscripted, instead of stopping the compiler; DATA's reader keeps its case when tape is added behind the unread frames, which is more of the same tape, not a new one.
- 1967 PRINT, DATA and PUNCH label a register-named variable, and `TT ML TL P2 FT`, by its name (`X`), not its AP1 spelling (`X.`) (1967 p.39); a 1967 external whose AP1 name ends in `.` now loads.
- A STEX allocation with no room no longer writes past memory: 1967 prints SPIREL's `INSUFFICIENT SPACE IN MEMORY FOR READ` (or `FOR INSERT`) and stops, and 1964 stops naming SPIREL's read halt. A move of more than 37777 words by the transcribed STEX no longer leaves a block's back-reference one short.
- `LET #NAME=+n` with an address past 77777, or past 77776 for a complex name, is a compile error naming the address.

<a id='changelog-0.5.0'></a>
## 0.5.0 (2026-12-18)

### New features

- `r1 genie` compiles and runs 1967 GENIE (the 1966-68 GENIE manual), the default dialect, under a 1968 SPIREL stand-in on the 24K machine: vectors, matrices and arrays, recursion, FORMAT with SCRIBE and PRESCRIBE, and the 1967 I/O commands. The manual's PFIT, EXAMPLE3, F and ADAMS run as written. Not implemented yet, each refused naming milestone 3: complex numbers, ACCEPT and DISPLAY, the library routines outside the documented table, conditional vector and matrix equations, calls of programs whose parameter is fast, a product of an ARRAY's element and another non-scalar inside a larger formula, and I/O of fast parameters, of an RSEQ's private words and of functions. 1964 GENIE needs `--era 1963`; its vector and matrix arithmetic beyond milestone 1's is not implemented yet either.

<a id='changelog-0.4.1'></a>
## 0.4.1 (2026-12-17)

### Bug fixes

- `r1 genie --run` no longer quietly runs the wrong program when the files are given in another order. By default it now runs the last program that takes at most one parameter, as a run tape's program does (1964 p.57), not simply the last program; with none, it asks for `--entry`. A run that ends normally with some of the `--data` text unread now fails with a message saying so.

<a id='changelog-0.4.0'></a>
## 0.4.0 (2026-12-17)

### New features

- `r1 genie` compiles 1964 GENIE (the January 1964 *Notes on the Genie compiler*) into AP1 and octal with `--era 1963`, and `--run` runs the programs under a 1964 Genie SPIREL stand-in, with DATA from the emulated paper tape reader and PRINT on the line printer. The manuals' examples POLY, SUBR, REMND and NEWTN run as written. 1967 GENIE is not yet implemented.
- `r1 asm --ap2` (or a `.ap2` file) assembles AP2, the assembly language used inside GENIE programs.

<a id='changelog-0.3.0'></a>
## 0.3.0 (2026-12-15)

### New features

- The panel is dedicated to Joel Cyprus. The first time a browser opens it, a splash shows one of four photographs of him, leaving the power switch uncovered; it fades as the machine powers up, on a click or Escape, or after a few seconds. The "In memoriam" link at the foot of the panel replays it and then opens a page about the people who built the R1.
- The panel has The Crank, a knob beside the field buttons after the hand crank on the real console's single-step switch: each notch presses the primed field's button, 60 notches to a turn (Thornton's history of the R1, note 58: 60 instructions per revolution). Drag it round, use the mouse wheel, or the arrow keys and Page Up/Down.
- Add the DYNAMIC MEMORY TEST of 3/12/65 (`programs/dynamic-memory.ap1` and `.oct`). Only its source listing survives, so the tape is assembled from the source by `r1 asm`; every label lands on the address pencilled on the listing. It fills memory with pseudo-random words and then runs its test loop for ever, printing nothing on a good machine. Its "migrate if SL1 on" mode does not work as transcribed; the reasons are recorded as open question 22 in `docs/isa.md`.

### Documentation

- Publish Adam Thornton's *A Brief History of the Rice Computer, 1959-1971* with the docs (`docs/history/r1rpt/`, copied from the Computer History Museum's Software Preservation Group), linked from the front page.
- The history's photograph of Joel Cyprus at work on the Arithmetic Unit is now the Woodson Research Center's scan (wrc05887).

<a id='changelog-0.2.0'></a>
## 0.2.0 (2026-12-08)

### New features

- Operate the R1 from a web browser: `r1 panel [FILE]` serves a virtual operator's station, with the console (lights, toggles, field control, power, CLEAR and LOAD PAPER TAPE) and a desk of typewriter, reader, punch, line printer and magnetic tape units, with a throttle to the real machine's speed. One browser operates and others watch. `--listen`, `--tls-cert`/`--tls-key` and `--access-key` allow serving it on the Internet; `--era` and `--mag-tape` work as for `r1 run`, and the tapes are saved on Ctrl-C or SIGTERM. Field switches prime their field (up, then neutral), and a field button runs on through the fields whose switches are down. So that a program left running cannot exhaust memory, the panel keeps the last 10,000 lines of paper and stops the machine when the punch is full or a magnetic tape runs out.
- The console's switches work on `r1_emulator.cpu.Machine`: forced SL, IL, ML and TL toggles, field-by-field execution, the trap and continue switches, and a reader that waits for tape when `reader_waits` is set (`r1 run` still reports an empty reader).
- Emulate magnetic tape: the write, write marker, read, search and rewind orders of Class 6, on four in-memory tape units (`MagTape`). Tape items carry tags; writes replace in place; tape errors and timing are not modelled.
- Save magnetic tapes between runs: `r1_emulator.tapefile` reads and writes a plain-text tape file format (`.r1tape`, markers and tagged words, with repeat counts), and `r1 run --mag-tape UNIT=PATH[:ro]` mounts one on a unit and saves it back after the run unless it is read-only (NOT WRITE).
- Add the Rice Magnetic Tape System of 1966-68 (BOOT, CALL, MAIN and MARK) as `programs/mt-*.ap1` and `.oct`, transcribed from CHM 102726236. `tests/mt_system_test.py` runs it end to end: marking a tape, programmed and manual writes and reads, and BOOT finding CALL.
- Add `Machine(era=Era.Y1961)` (and the other `Era` members 1962, 1963, 1966 and 1968) and `r1 run --era YEAR` to emulate the machine as it was in a given year. Before 1962 X and P2 swap addresses, 77777 is ordinary memory and Class 5 immediate orders take (M), so the 1961 A-gating test 20 and adder test run as their notes describe; magnetic tape exists from 1963; memory is 8K before 1966 and 24K after. The default is the most compatible superset, unchanged from before.
- The assembler accepts EQU symbols in combined operation names (such as `SMZ,MTU,BCK`) and `OCT Z`.

### Bug fixes

- An indirect address fetched from a special register (77770-77777) now gives its plain 15 bits, not the sign-extended word. The MT System's `TRA @*P2` returns need this.
- Replace orders written with the immediate bit (as the MT System's CALL and MAIN do) now replace only the named part of the word at M; ordinary RPA was already correct.

<a id='changelog-0.1.1'></a>
## 0.1.1 (2026-12-04)

### Other changes

- The 11-27-61 adder test is no longer a known failure. Its −1 half fails at the last step on a machine that follows BMO, because the program does not reset R after SYD there as it does in the +1 half. The test suite now checks that it fails exactly there as typed, and that it runs clean with that one store added.

<a id='changelog-0.1.0'></a>
## 0.1.0 (2026-12-04)

First release.

### New features

- Emulate the Rice University R1 computer: instruction classes 0-5, paper tape reader and punch, typewriter, line printer, the console LOAD switch, repeat mode, traps, tags and T-flags.
- Add the `r1` command, with `r1 disasm` to disassemble a transcribed listing and `r1 run` to run one.
- Add hardware test programs transcribed from the R1 operating notes (1961-1968), each with notes on how to run it and what a correct machine does. Versions 2-5 of the 1961 class 5 printer test are tested with every option.
- Run SPIREL library programs. `r1_emulator.spirel` sets up SPIREL's memory layout, codewords and B6-list, and provides SAVE, UNSAVE, TAKE, the vector-creating form of XCWD, and the square root, logarithm and sine/cosine routines as Python stand-ins, since their code does not survive.
- Add twelve SPIREL library programs transcribed from the scans, with tests: 2^x, two root finders, Bessel functions J0, J1, J0/Y0 and J1/Y1, polynomial evaluation and real root finding, and sort, merge and histogram.
- Add an assembler for AP1, the R1 assembly language of the 1966 *Assembly Language* manual: `r1_emulator.asm` and the `r1 asm` command. It handles relocatable (SPIREL) and absolute programs, literals, EQU, BSS/BES, DEC/OCT/HDC, BCD, REF and macros.
- Add AP1 sources for 24 transcribed listings (`programs/*.ap1`). Each one reassembles to its listing word for word, which the tests check.
- Add the SPIREL log2 program (*237), which survives only as source. It is assembled from `programs/spirel-237-log2.ap1` and tested.
- Add STEX (*154), SPIREL's storage exchange (dynamic storage allocation), from the coding example in the *Assembly Language* manual. Its source and its octal were transcribed separately and agree word for word. Tests cover allocating, freeing, running out of room and reorganizing.

### Known limitations

- Magnetic tape and the analog orders are not implemented.
- The 1961 adder test fails at its last step; see `docs/isa.md`.

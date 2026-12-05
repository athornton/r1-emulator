# Change log

r1-emulator is versioned with [semver](https://semver.org/).

Find changes for the upcoming release in the project's [changelog.d directory](https://github.com/athornton/r1-emulator/tree/main/changelog.d/).

<!-- scriv-insert-here -->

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

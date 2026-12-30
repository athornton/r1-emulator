# r1-emulator

Emulator for the Rice University R1 computer (1961)

Install from PyPI:

```sh
pip install r1-emulator
```

r1-emulator is developed at https://github.com/athornton/r1-emulator.

The emulator is built from the documents in the Computer History Museum's
[Rice Computer Project collection](https://softwarepreservation.computerhistory.org/Rice_Computer_Project/).

## Features

- The CPU core: instruction classes 0–5, repeat mode, traps, tags and T-flags.
- Paper tape reader and punch, typewriter, line printer and the console LOAD switch.
- `r1 disasm FILE` disassembles a transcribed listing; `r1 run FILE` runs it.
- `r1 run --era YEAR` emulates the machine as it was in that year (1961, 1962, 1963, 1966 or 1968); the default is the most compatible superset.
- `r1 asm FILE` assembles AP1, the R1 assembly language of 1966, into a listing. It reproduces 25 transcribed listings word for word.
- Hardware test programs transcribed from the R1 *Operating notes* (1961–1968), run by the test suite.
- Magnetic tape: the write, read, search and rewind orders on four tape units, and the Rice Magnetic Tape System of 1966–68 (BOOT, CALL, MAIN, MARK) running on them. `r1 run --mag-tape UNIT=PATH` mounts a tape file (`.r1tape`) and saves it back after the run.
- `r1 panel [FILE]` serves a virtual operator's station, the console and the desk below it, to a web browser; see the user guide.
- The display scope (PLT and ADV) and SPIREL's PLOT and SAMPLE: `--scope DIR` writes the scope's frames as SVG or PNG pictures.
- `r1 genie FILE --run` compiles and runs GENIE, the R1's algebraic language, in its 1964 and 1967 dialects; 1967 GENIE's DISPLAY draws on the scope and ACCEPT reads the console typewriter, from `--typewriter PATH` or the terminal. `r1 panel FILE.genie` loads 1967 GENIE on the web panel, with a scope face and typing from the browser. The panel's scope is the era's: a round lab scope whose P11 glow fades in 1963 and 1966, and the Tektronix 611 storage scope from 1968.
- GENIE's SCOPE plots vectors on the scope with axes, a grid and labels: the library's own plotter and \*120 FIGDSP, transcribed and loaded with any run that calls SCOPE.
- SPIREL library programs (elementary functions, Bessel functions, root finders, polynomials, sort, merge, histogram, the printer routines: decimal print, exact integer print and a printer plot, \*224 STEREO PLOT, a stereo pair of a surface on the scope, the contour plotters \*225 and \*226, its level curves on the scope and the printer, and \*244 and \*245, which show a typed tape on the scope), run with a stand-in for the parts of the SPIREL system they call.

The analog orders are not done.
`docs/isa.md` lists what was implemented from which page, and every point where the documents had to be interpreted.

```sh
uv run r1 disasm programs/tree.oct
uv run r1 run programs/tree.oct --trace
uv run r1 asm programs/spirel-237-log2.ap1
uv run r1 panel programs/tree.oct
```

`programs/*.oct` are listings transcribed from the scans: an octal address, the word in listing groups, and the source line as a comment.
Most are the hardware test programs from the *Operating notes*: A-gating, adder, class 0, class 5 and printer, floating point, integer divide, tag, discriminator, addressing, write-read-around, reader, shift and AMPEX tests.
Each has a `.md` with its pages, how to run it and what a correct machine does.

`tests/programs_test.py` runs them, and they behave as their notes describe. The 1961 adder test, as typed, stops at the end of its −1 half: the program does not reset R there as it does in its +1 half. See `programs/adder-test-1961.md`.
`uv run nox -s test -- -m slow` runs the two long runs as well.

`programs/spirel-NNN-*.oct` are SPIREL library programs, numbered by their library number in octal.
`tests/library_test.py` loads each one with `r1_emulator.spirel.Spirel`, calls it with `TSR *NNN` and checks the result against Python.
`tests/printer_library_test.py` does the same for the printer routines, \*211 DEC PRINT, \*231 EXACT INTEGER PRINT and \*252 PRINTER GENERAL PLOT, and compares what they print with models of their write-ups. Two more, \*216 and \*230, are lost: see `programs/spirel-lost-printer-routines.md`.
`tests/stereo_plot_test.py` runs \*224 STEREO PLOT, and `r1 panel --demo stereo` runs it on the panel: see `programs/spirel-224-stereo-plot.md` for its pictures.
`tests/contour_plot_test.py` runs \*225 and \*226, and `r1 panel --demo contour` runs \*225 on the panel: see `programs/spirel-225-contour-plot.md`.
`tests/scope_format_test.py` runs \*244 SCOPE FORMAT READ and \*245 SCOPE FORMAT PLOT, and `r1 panel --demo text` runs them on the panel: see `programs/spirel-245-scope-format-plot.md`.

`programs/*.ap1` are AP1 sources: for listings that show their source lines, the source as transcribed, which `tests/asm_test.py` reassembles and compares with the `.oct` word for word.
`programs/spirel-237-log2.ap1` (log2 x) survives only as source and is assembled when it is tested.
`programs/spirel-154-stex.ap1` is STEX, SPIREL's dynamic storage allocator, from the coding example in the *Assembly Language* manual; it is tested allocating, freeing and reorganizing storage.
`programs/spirel-120-figdsp.*` is \*120 FIGDSP, which draws numbers and characters on the scope, and `programs/genie/scope.*` is SCOPE, GENIE's plotter; GENIE runs load both when a program calls SCOPE.

`programs/mt-*.ap1` and `programs/mt-*.oct` are the Magnetic Tape System (BOOT, CALL, MAIN and MARK) from the 1966–68 listing; each `.ap1` reassembles to its `.oct`.
`tests/mt_system_test.py` self-loads them, marks a tape, and does programmed and manual writes and reads on it. `tests/magtape_test.py` tests the tape orders themselves.

`scripts/fetch_sources.sh` downloads the scans into `sources/`.

`docs/history/r1rpt/` is a copy of Adam Thornton's *A Brief History of the Rice Computer, 1959-1971*, published with the docs.

## Developing r1-emulator

The best way to start contributing to r1-emulator is by cloning this repository, creating a virtual environment, and running the `make init` command:

```sh
git clone https://github.com/athornton/r1-emulator.git
cd r1-emulator
make init
```

You can run tests and build documentation with [nox](https://nox.thea.codes/en/stable/):

```sh
uv run nox
```

To learn more about the individual sessions:

```sh
uv run nox --list
```

See `docs/dev/development.rst` for more information.

## LLM use

Claude Code was used to assist with the development of this emulator.

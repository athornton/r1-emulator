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
- Hardware test programs transcribed from the R1 *Operating notes* (1961–1968), run by the test suite.
- SPIREL library programs (elementary functions, Bessel functions, root finders, polynomials, sort, merge and histogram), run with a stand-in for the parts of the SPIREL system they call.

Magnetic tape and the analog orders are not done.
`docs/isa.md` lists what was implemented from which page, and every point where the documents had to be interpreted.

```sh
uv run r1 disasm programs/tree.oct
uv run r1 run programs/tree.oct --trace
```

`programs/*.oct` are listings transcribed from the scans: an octal address, the word in listing groups, and the source line as a comment.
Most are the hardware test programs from the *Operating notes*: A-gating, adder, class 0, class 5 and printer, floating point, integer divide, tag, discriminator, addressing, write-read-around, reader, shift and AMPEX tests.
Each has a `.md` with its pages, how to run it and what a correct machine does.

`tests/programs_test.py` runs them; all but one behave as their notes describe (the 1961 adder test is a known failure, see `docs/isa.md`).
`uv run nox -s test -- -m slow` runs the two long runs as well.

`programs/spirel-NNN-*.oct` are SPIREL library programs, numbered by their library number in octal.
`tests/library_test.py` loads each one with `r1_emulator.spirel.Spirel`, calls it with `TSR *NNN` and checks the result against Python.

`scripts/fetch_sources.sh` downloads the scans into `sources/`.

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

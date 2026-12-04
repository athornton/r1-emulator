"""Command line: ``r1 disasm FILE`` and ``r1 run FILE``."""

from __future__ import annotations

import argparse
import sys

from . import isa, octfile
from .cpu import Machine
from .devices import self_loading_tape
from .word import to_octal


def disasm(path: str) -> int:
    """Print the disassembly of every word in a listing.

    Parameters
    ----------
    path
        Path of a transcribed listing (``.oct``).

    Returns
    -------
    int
        Exit status.
    """
    for addr, word in sorted(octfile.load(path).items()):
        print(f"{addr:05o}  {to_octal(word)}  {isa.disassemble(word)}")
    return 0


def run(path: str, start: int | None, steps: int, *, trace: bool) -> int:
    """Load a listing, run it, and print the final state and output.

    Parameters
    ----------
    path
        Path of a transcribed listing (``.oct``).
    start
        Address to start at. If `None`, a self-loading paper tape is built
        from the listing (whose last word must be the start order) and
        booted with the console LOAD switch.
    steps
        Maximum number of orders to obey.
    trace
        Whether to print a trace of every order obeyed.

    Returns
    -------
    int
        Exit status.
    """
    words = octfile.load(path)
    m = Machine()
    if trace:
        m.trace = []
    if start is None:
        origin, block = octfile.contiguous(words)
        m.reader.mount(self_loading_tape(origin, block, block[-1]))
        m.load_paper_tape()
    else:
        for addr, word in words.items():
            m.mem[addr] = word
        m.start(start)
    halt = m.run(steps)
    if m.trace:
        print("\n".join(m.trace))
    print(f"halted: {halt.value} {m.halt_detail}".rstrip())
    print(m.registers())
    for line in m.typewriter:
        print(f"typewriter: {line}")
    for line in m.printer.lines:
        print(f"printer: {line}")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Run the ``r1`` command.

    Parameters
    ----------
    argv
        Command-line arguments; `None` means ``sys.argv[1:]``.

    Returns
    -------
    int
        Exit status.
    """
    p = argparse.ArgumentParser(prog="r1", description="Rice R1 emulator")
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser(
        "disasm", help="disassemble a transcribed listing (.oct)"
    )
    d.add_argument("file")
    r = sub.add_parser("run", help="load and run a listing (.oct)")
    r.add_argument("file")
    r.add_argument(
        "--start",
        type=lambda s: int(s, 8),
        help="octal start address; default is to boot a self-loading tape",
    )
    r.add_argument("--steps", type=int, default=1_000_000)
    r.add_argument("--trace", action="store_true")
    args = p.parse_args(argv)
    if args.cmd == "disasm":
        return disasm(args.file)
    return run(args.file, args.start, args.steps, trace=args.trace)


if __name__ == "__main__":
    sys.exit(main())

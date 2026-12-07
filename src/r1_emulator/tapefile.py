"""Read and write magnetic tape files (``.r1tape``).

A tape file is plain text, one item per line, front of the tape first::

    # r1 magnetic tape
    M 201                              ; a marker, octal 0-377
    W 00 60001 00 4001 00003 0         ; a word in listing groups, its tag
    W 00 00000 00 0000 00000 0 *7777   ; that word 7777 (octal) times

``#`` starts a comment line and ``;`` a trailing comment. The head position
is not kept: a tape read from a file is at the load point, as a reel is
when it is threaded.
"""

from __future__ import annotations

from itertools import groupby
from pathlib import Path

from .devices import MagTape, Marker, TapeWord
from .word import from_octal, to_octal

__all__ = ["dumps", "load", "parse", "save"]

HEADER = "# r1 magnetic tape"


def _parse_line(line: str) -> list[Marker | TapeWord]:
    kind, _, rest = line.partition(" ")
    fields = rest.split()
    if kind == "M":
        if len(fields) != 1:
            raise ValueError("a marker line is 'M value'")
        value = int(fields[0], 8)
        if not 0 <= value <= 0o377:
            raise ValueError(f"marker {fields[0]} is not 0-377")
        return [Marker(value)]
    if kind == "W":
        count = 1
        if fields and fields[-1].startswith("*"):
            count = int(fields.pop()[1:], 8)
            if count < 1:
                raise ValueError("a repeat count must be at least 1")
        if len(fields) < 2:  # noqa: PLR2004 - the word and its tag
            raise ValueError("a word line is 'W word tag [*count]'")
        tag = int(fields.pop(), 8)
        if not 0 <= tag <= 3:  # noqa: PLR2004 - two tag bits
            raise ValueError(f"tag {tag} is not 0-3")
        digits = "".join(fields)
        if len(digits) != 18:  # noqa: PLR2004 - a whole word, so a
            # missing tag is not taken from the word's last group
            raise ValueError("a word needs all 18 octal digits, then a tag")
        return [TapeWord(from_octal(digits), tag)] * count
    raise ValueError(f"unknown item {kind!r}: use M or W")


def parse(text: str) -> MagTape:
    """Parse tape-file text into a tape at its load point.

    Raises
    ------
    ValueError
        If a line is not a marker or a word line; the message gives the
        line number.
    """
    items: list[Marker | TapeWord] = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.split(";", 1)[0].strip()
        if not line or line.startswith("#"):
            continue
        try:
            items += _parse_line(line)
        except ValueError as exc:
            raise ValueError(f"line {lineno}: {raw!r}: {exc}") from exc
    return MagTape(items)


def dumps(tape: MagTape) -> str:
    """Format a tape's items as tape-file text, folding repeated words."""
    lines = [HEADER]
    for item, run in groupby(tape.items):
        if isinstance(item, Marker):
            lines += [f"M {item.value:o}"] * len(list(run))
            continue
        n = len(list(run))
        line = f"W {to_octal(item.word)} {item.tag}"
        lines.append(f"{line} *{n:o}" if n > 1 else line)
    return "\n".join(lines) + "\n"


def load(path: str | Path) -> MagTape:
    """Read a tape file."""
    return parse(Path(path).read_text())


def save(tape: MagTape, path: str | Path) -> None:
    """Write a tape file."""
    Path(path).write_text(dumps(tape))

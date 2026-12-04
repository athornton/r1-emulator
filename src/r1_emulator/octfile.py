"""Read transcribed listings.

Each line is ``address  xx xxxxx xx xxxx xxxxx  [; comment]``: an octal
address and an octal word in the listing groups.  ``#`` starts a comment
line.
"""

from __future__ import annotations

from pathlib import Path

from .word import from_octal


def parse(text: str) -> dict[int, int]:
    """Parse listing text into a map of address to word."""
    words: dict[int, int] = {}
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.split(";", 1)[0].split("#", 1)[0].strip()
        if not line:
            continue
        addr_text, _, word_text = line.partition(" ")
        try:
            words[int(addr_text, 8)] = from_octal(word_text)
        except ValueError as exc:
            raise ValueError(f"line {lineno}: {raw!r}: {exc}") from exc
    return words


def load(path: str | Path) -> dict[int, int]:
    """Read a listing file into a map of address to word."""
    return parse(Path(path).read_text())


def contiguous(words: dict[int, int]) -> tuple[int, list[int]]:
    """Return the lowest address and the words from there to the highest,
    with 0 in any gaps.
    """
    origin = min(words)
    end = max(words)
    return origin, [words.get(a, 0) for a in range(origin, end + 1)]

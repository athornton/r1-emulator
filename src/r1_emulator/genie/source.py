"""ASCII GENIE source to statements: margins, labels and continuations.

The Flexowriter source had a margin and tab positions (1964 p.5, p.39).
In ASCII a tab counts as 4 columns.  Column 0 is the margin; columns 1-11
hold a statement (the first or second tab); 12 or more continue the
previous statement, as ``cr tab tab tab`` did.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .dialect import GenieError

__all__ = ["Statement", "statements"]

_TAB = 4
_CONTINUATION = 12
_FIRST = re.compile(r"[A-Za-z][A-Za-z0-9]*")
_NOT_LABELS = {"END", "LEAVE", "DEFINE"}


@dataclass(frozen=True)
class Statement:
    """One statement of GENIE source.

    Parameters
    ----------
    line
        The file line it starts on (1-based).
    label
        The label typed at the margin, or ``""``.
    text
        The statement without its label, continuation lines joined with
        one space.
    margin
        True if the statement started at the margin.
    """

    line: int
    label: str
    text: str
    margin: bool


def _indent(line: str) -> int:
    col = 0
    for ch in line:
        if ch == "\t":
            col += _TAB
        elif ch == " ":
            col += 1
        else:
            break
    return col


def _split_label(text: str) -> tuple[str, str]:
    """Split a margin line into its label (if any) and the rest.

    The first token is a label when it is a plain name, is not ``END``,
    ``LEAVE`` or ``DEFINE``, and the next non-blank character is not
    ``(``, ``.`` or ``=`` (a program header, a function definition, or an
    equation typed at the margin).
    """
    m = _FIRST.match(text)
    if not m or m.group() in _NOT_LABELS:
        return "", text
    rest = text[m.end() :]
    after = rest.lstrip()
    if after[:1] in ("(", ".", "="):
        return "", text
    if rest and not rest[0].isspace():
        return "", text
    return m.group(), after


def statements(text: str) -> list[Statement]:
    """Split GENIE source into statements.

    Blank lines are skipped.

    Raises
    ------
    GenieError
        If a continuation line has no statement to continue.
    """
    out: list[Statement] = []
    for lineno, raw in enumerate(text.splitlines(), start=1):
        if not raw.strip():
            continue
        col = _indent(raw)
        body = raw.strip()
        if col >= _CONTINUATION:
            if not out:
                raise GenieError(lineno, "continuation of no statement")
            prev = out[-1]
            joined = f"{prev.text} {body}" if prev.text else body
            out[-1] = Statement(prev.line, prev.label, joined, prev.margin)
        elif col == 0:
            label, rest = _split_label(body)
            out.append(Statement(lineno, label, rest, margin=True))
        else:
            out.append(Statement(lineno, "", body, margin=False))
    return out

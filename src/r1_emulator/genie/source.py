"""ASCII GENIE source to statements: margins, labels and continuations.

The Flexowriter source had a margin and tab positions (1964 p.5, p.39).
In ASCII a tab counts as 4 columns.  Column 0 is the margin; columns 1-11
hold a statement (the first or second tab); 12 or more continue the
previous statement, as ``cr tab tab tab`` did.

In 1967 GENIE, ``FORMAT``, ``TITLE`` or ``REM`` with nothing after it on
its line takes the next source line as its text, verbatim from the
margin (1967 p.20, p.42, p.68; planner's call 34).  The statement's text
is the word, a newline, and that line.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .dialect import Dialect, GenieError

__all__ = ["Statement", "statements"]

_TAB = 4
_CONTINUATION = 12
_FIRST = re.compile(r"[A-Za-z][A-Za-z0-9]*")
_NOT_LABELS = {"END", "LEAVE", "DEFINE"}
_TEXT_WORDS = frozenset({"FORMAT", "TITLE", "REM"})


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


def statements(
    text: str, *, dialect: Dialect = Dialect.GENIE_1964
) -> list[Statement]:
    """Split GENIE source into statements.

    Blank lines are skipped, except as a 1967 text line.

    Raises
    ------
    GenieError
        If a continuation line has no statement to continue, or a 1967
        text line is missing or holds a tab.
    """
    out: list[Statement] = []
    lines = text.splitlines()
    k = 0
    while k < len(lines):
        lineno, raw = k + 1, lines[k]
        k += 1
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
            continue
        if col == 0:
            label, rest = _split_label(body)
            st = Statement(lineno, label, rest, margin=True)
        else:
            st = Statement(lineno, "", body, margin=False)
        if dialect is Dialect.GENIE_1967 and st.text in _TEXT_WORDS:
            if k == len(lines):
                raise GenieError(lineno, f"{st.text} has no text line")
            line = lines[k].rstrip()
            k += 1
            if "\t" in line:
                raise GenieError(
                    k,
                    "a text line holds spaces, not tabs: its columns are "
                    "print positions",
                )
            st = Statement(st.line, st.label, f"{st.text}\n{line}", st.margin)
        out.append(st)
    return out

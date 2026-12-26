"""The inventory of GENIE milestone 3 (Task 20): no milestone wording is
left, every deferred construct is listed, every reconstruction's row
cites its call, and every stand-in is documented.
"""

from __future__ import annotations

import re
from pathlib import Path

from r1_emulator.genie.reconstruction import markers
from r1_emulator.genie.runtime64 import STAND_INS
from r1_emulator.genie.runtime67 import STAND_INS_67

ROOT = Path(__file__).resolve().parents[1]
GENIE = ROOT / "src" / "r1_emulator" / "genie"
SRC = ROOT / "src" / "r1_emulator"
DOCS = ROOT / "docs" / "genie"

_NEEDS_CALL = re.compile(
    r"not_yet\(\s*[^,()]+,\s*\"([^\"]+)\"\s*,\s*needs=\"([^\"]+)\"\s*\)"
)
_DEFERRED_ENTRY = re.compile(
    r"^- \*\*(\w+)\*\* \(needs ([^)]+)\)", re.MULTILINE
)


def _sources() -> dict[Path, str]:
    return {p: p.read_text(encoding="utf-8") for p in SRC.rglob("*.py")}


def _section(page: str, heading: str) -> str:
    """Return the text of PAGE's ``## HEADING`` section."""
    start = page.index(f"## {heading}\n")
    end = page.find("\n## ", start + 1)
    return page[start : end if end >= 0 else None]


def test_no_milestone_3_messages() -> None:
    for path in GENIE.rglob("*.py"):
        assert "milestone 3" not in path.read_text(encoding="utf-8"), path


def test_refusal_inventory() -> None:
    """The final review's recommendation (planner's calls 64 and 65)."""
    sources = _sources()
    deferred = {
        (construct, needs)
        for text in sources.values()
        for construct, needs in _NEEDS_CALL.findall(text)
    }
    page = (DOCS / "stand-ins.md").read_text(encoding="utf-8")
    listed = set(_DEFERRED_ENTRY.findall(_section(page, "Deferred")))
    assert listed == deferred
    assert deferred == set()  # ACCEPT and DISPLAY run (console devices)
    for path, text in sources.items():
        assert not re.search(r"not_yet\([^)]*milestone=", text), path
        assert "not_supported" not in text, path
    assert not any("(milestone" in needs for _, needs in deferred)


# The one refusal without ``needs``: the guard on an unknown statement
# class, pinned by tests/genie_codegen_test.py (milestone 1).
_PINNED_GUARD = (
    Path("genie") / "commands.py",
    "self.not_yet(type(st).__name__)",
)


def test_every_not_yet_is_deferred() -> None:
    """Every ``not_yet(`` call passes ``needs=``, but the pinned guard
    (planner's call 64; the user's rulings of 2026-12-23 settled the
    last three refusals without it).
    """
    calls = []
    for path, text in _sources().items():
        for m in re.finditer(r"(?<!def )\b(?:self\.)?not_yet\(", text):
            depth, end = 0, m.end() - 1
            for end in range(m.end() - 1, len(text)):
                depth += {"(": 1, ")": -1}.get(text[end], 0)
                if depth == 0:
                    break
            calls.append((path.relative_to(SRC), text[m.start() : end + 1]))
    bare = [(p, c) for p, c in calls if "needs=" not in c]
    assert bare == [_PINNED_GUARD]
    # Since the console-devices project no ``not_yet`` passes ``needs``
    # either: nothing is deferred.


def test_reconstruction_rows_cite_their_call() -> None:
    # tests/genie_reconstruction_test.py checks the ids against the
    # markers, unpinned; each row's last column names its call.
    page = (DOCS / "reconstructions.md").read_text(encoding="utf-8")
    rows = [
        line
        for line in page.splitlines()
        if re.match(r"^\| `[a-z0-9-]+` \|", line)
    ]
    assert len(rows) == len(markers(SRC))
    for row in rows:
        call = row.rstrip(" |").rsplit("|", 1)[1].strip()
        assert re.fullmatch(r"\d+(, \d+)*|spec", call), row


def test_stand_ins_documented() -> None:
    page = (DOCS / "stand-ins.md").read_text(encoding="utf-8")
    cells = [
        line.split("|")[1].strip()
        for line in page.splitlines()
        if line.startswith("| ") and not line.startswith("| Number")
    ]
    names = " ".join(cells)
    for name in STAND_INS_67:
        assert re.search(rf"(?<![A-Z←]){re.escape(name)}(?![A-Z])", names), (
            name
        )
    # 1964's are numbered (p.54-56), and some named by what they do
    # (``int^int``), so each number has its row.
    for number in STAND_INS:
        assert rf"\*{number:o}" in cells, oct(number)

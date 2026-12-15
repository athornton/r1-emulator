"""The paper's images: each is in its folder or shared from the panel."""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).parent.parent
PAPER = ROOT / "docs/history/r1rpt"
STATIC = ROOT / "src/r1_emulator/panel/static"


def _shared() -> tuple[str, ...]:
    """R1RPT_SHARED_PHOTOS from docs/conf.py, read without importing it."""
    tree = ast.parse((ROOT / "docs/conf.py").read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "R1RPT_SHARED_PHOTOS"
            for t in node.targets
        ):
            return tuple(ast.literal_eval(node.value))
    msg = "docs/conf.py has no module-level R1RPT_SHARED_PHOTOS"
    raise AssertionError(msg)


def test_every_paper_image_resolves() -> None:
    names: set[str] = set()
    for page in PAPER.glob("*.html"):
        names |= set(
            re.findall(
                r'(?:href|src)="([^"/:#]+\.jpg)"',
                page.read_text(encoding="latin-1"),
            )
        )
    assert names  # the paper does link images
    missing = [
        n
        for n in sorted(names)
        if not (PAPER / n).is_file() and n not in _shared()
    ]
    assert missing == []


def test_shared_photos_live_only_in_the_panel() -> None:
    assert _shared() == ("cyprus.jpg", "r1folksg.jpg")
    for name in _shared():
        assert (STATIC / name).is_file()
        assert not (PAPER / name).exists()

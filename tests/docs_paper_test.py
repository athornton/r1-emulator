"""The paper's images: each is in its folder or shared from the panel."""

from __future__ import annotations

import ast
import re
import shutil
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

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


def _copy_hook() -> Callable[[object, BaseException | None], None]:
    """docs/conf.py's build-finished hook, run without documenteer."""
    tree = ast.parse((ROOT / "docs/conf.py").read_text())
    func = next(
        n
        for n in tree.body
        if isinstance(n, ast.FunctionDef) and n.name == "_copy_shared_photos"
    )
    names: dict[str, Any] = {
        "shutil": shutil,
        "Path": Path,
        "R1RPT_SHARED_PHOTOS": _shared(),
        "_PANEL_STATIC": STATIC,
    }
    exec(compile(ast.Module([func], []), "docs/conf.py", "exec"), names)  # noqa: S102
    return names["_copy_shared_photos"]


def _app(fmt: str, outdir: Path) -> SimpleNamespace:
    return SimpleNamespace(builder=SimpleNamespace(format=fmt), outdir=outdir)


def test_html_build_gets_the_shared_photos(tmp_path: Path) -> None:
    _copy_hook()(_app("html", tmp_path), None)
    for name in _shared():
        copied = tmp_path / "r1rpt" / name
        assert copied.read_bytes() == (STATIC / name).read_bytes()


@pytest.mark.parametrize(
    ("fmt", "exc"), [("html", RuntimeError("build failed")), ("", None)]
)
def test_failed_or_non_html_build_copies_nothing(
    tmp_path: Path, fmt: str, exc: BaseException | None
) -> None:
    _copy_hook()(_app(fmt, tmp_path), exc)
    assert not (tmp_path / "r1rpt").exists()

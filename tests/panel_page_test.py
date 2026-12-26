"""Smoke tests for the front panel page (no browser).

The page itself is checked by eye; these catch a lamp group the page does
not draw, an action the server would refuse, and static files missing from
the package.
"""

from __future__ import annotations

import importlib.resources
import re
from html.parser import HTMLParser
from typing import get_args, override

import pytest

from r1_emulator.panel.state import LAMPS, Action, parse_action

STATIC = importlib.resources.files("r1_emulator.panel") / "static"
PAGE_FILES = ("index.html", "panel.css", "panel.js", "memoriam.js")
MEMORIAM_PHOTOS = (
    "cyprus-platter.jpg",
    "cyprus-chassis.jpg",
    "cyprus-chalkboard.jpg",
    "cyprus.jpg",
    "r1folksg.jpg",
)


class _LampGroups(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.groups: list[str] = []

    @override
    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        for name, value in attrs:
            if name == "data-lamps" and value is not None:
                self.groups.append(value)


def _snake(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


def _unknown(kind: str) -> bool:
    """Whether `parse_action` refuses ``kind`` as a type (not its fields)."""
    try:
        parse_action({"type": kind})
    except ValueError as exc:
        return "unknown action type" in str(exc)
    return False


def _js_action_types() -> set[str]:
    js = (STATIC / "panel.js").read_text()
    return set(re.findall(r"\btype:\s*\"([a-z_]+)\"", js))


def test_page_has_every_lamp_group() -> None:
    parser = _LampGroups()
    parser.feed((STATIC / "index.html").read_text())
    assert sorted(parser.groups) == sorted(LAMPS)


def test_page_uses_only_known_actions() -> None:
    used = _js_action_types()
    assert used, "no action types found in panel.js"
    assert [kind for kind in sorted(used) if _unknown(kind)] == []
    # And every action the server takes has a control on the page.
    assert used == {_snake(cls.__name__) for cls in get_args(Action)}


@pytest.mark.parametrize("name", PAGE_FILES)
def test_static_files_in_package(name: str) -> None:
    assert (STATIC / name).is_file()
    assert (STATIC / name).read_text().strip()


class _Crank(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.knobs: list[dict[str, str | None]] = []

    @override
    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        if any(name == "data-crank" for name, _ in attrs):
            self.knobs.append(dict(attrs))


def test_page_has_the_crank() -> None:
    parser = _Crank()
    parser.feed((STATIC / "index.html").read_text())
    assert len(parser.knobs) == 1
    assert "The Crank" in (parser.knobs[0].get("aria-label") or "")
    assert "crank" in _js_action_types()
    assert "CRANK_NOTCHES = 60" in (STATIC / "panel.js").read_text()


@pytest.mark.parametrize("name", MEMORIAM_PHOTOS)
def test_memoriam_photos_in_package(name: str) -> None:
    data = (STATIC / name).read_bytes()
    assert data[:3] == b"\xff\xd8\xff"  # JPEG
    assert len(data) > 20_000


DEDICATION = "Dedicated to Joel Cyprus. May his memory be a blessing."


def test_splash_dedication_text() -> None:
    assert DEDICATION in (STATIC / "index.html").read_text()


def test_splash_photos_exist() -> None:
    js = (STATIC / "memoriam.js").read_text()
    files = re.findall(r'file:\s*"([^"]+\.jpg)"', js)
    assert sorted(files) == sorted(MEMORIAM_PHOTOS[:4])
    assert all((STATIC / f).is_file() for f in files)


def test_panel_defers_to_memoriam() -> None:
    js = (STATIC / "panel.js").read_text()
    assert "R1Memoriam?.onSnapshot" in js
    assert js.count("R1Memoriam?.isOpen()") >= 2  # document + crank keydown


def test_keys_follow_the_latest_blue_light() -> None:
    # A machine waiting at SAMPLE stays the same, so the server publishes
    # no new snapshot: the latest one's blue light must still count, not
    # only one seen in the last moments.
    js = (STATIC / "panel.js").read_text()
    lit = js[js.index("const blueLit") :]
    lit = lit[: lit.index(";")]
    assert "snap.blue_light" in lit


PEOPLE = (
    "Joel Cyprus",
    "Zevi Salsburg",
    "John Kilpatrick",
    "Larry Biedenharn",
    "Martin Graham",
    "Joe Bighorse",
    "Ted Schutz",
    "Phil Deck",
    "Dwayne Chesnut",
    "Sigsby Rusk",
    "John Iliffe",
    "Jodeit",
    "Jo Kathryn Mann",
    "Mary Shaw",
)
CHM = (
    "https://softwarepreservation.computerhistory.org/"
    "Rice_Computer_Project/Thornton/r1rpt_ToC.html"
)


def test_people_page_names_everyone() -> None:
    html = (STATIC / "index.html").read_text()
    assert [p for p in PEOPLE if p not in html] == []
    assert 'id="cyprus-paragraph"' in html
    assert "more importantly, as a good man" in html
    assert CHM in html
    assert 'id="memoriam-link"' in html
    assert 'id="people"' in html
    assert 'aria-modal="true"' in html


def test_people_page_photos_exist() -> None:
    # Joel's four photos are built from PHOTOS in memoriam.js; the group
    # photo is in the page.
    html = (STATIC / "index.html").read_text()
    js = (STATIC / "memoriam.js").read_text()
    used = set(re.findall(r'src="/static/([^"]+\.jpg)"', html))
    used |= set(re.findall(r'file:\s*"([^"]+\.jpg)"', js))
    assert used == set(MEMORIAM_PHOTOS)
    assert "people-photos" in html
    assert "people-photos" in js


GROUP_KEY = (
    "Ted Schutz",
    "Ann Heard",
    "Jo Kathryn Mann",
    "Jane Griffin",
    "Martin Graham",
    "John Iliffe",
    "Philip Deck",
    "Tom Roth",
    "Jim Peal",
    "Joe Bighorse",
)


def test_group_photo_alt_names_the_key() -> None:
    # The alt text gives what the caption doesn't: who is in the photo.
    html = (STATIC / "index.html").read_text()
    alt = re.search(r'src="/static/r1folksg\.jpg" alt="([^"]+)"', html)
    assert alt is not None
    assert [n for n in GROUP_KEY if n not in alt[1]] == []


def test_overlays_close_without_a_mouse_or_a_close_button() -> None:
    js = (STATIC / "memoriam.js").read_text()
    # A click in the people page's margin closes it.
    assert "ev.target === people) closePeople()" in js
    # A keyboard or screen-reader click on the splash dismisses it; one on
    # a panel control behind it is swallowed.
    assert "ev.detail === 0 && !splash.contains(ev.target)" in js

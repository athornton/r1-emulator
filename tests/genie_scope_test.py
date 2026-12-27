"""SCOPE, GENIE's oscilloscope plotter (102726235 p.48-62).

The transcription: ``programs/genie/scope.ap1`` assembles to the octal
that ships in ``r1_emulator/data``, word for word.
"""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path

from r1_emulator import octfile
from r1_emulator.asm import assemble
from r1_emulator.word import to_octal

SOURCE = Path(__file__).parent.parent / "programs" / "genie" / "scope.ap1"


def scope_octal() -> dict[int, int]:
    text = files("r1_emulator").joinpath("data/genie-scope.oct").read_text()
    return octfile.parse(text)


def test_source_reassembles_to_the_octal() -> None:
    want = scope_octal()
    got = assemble(SOURCE.read_text()).words
    assert {a: to_octal(w) for a, w in got.items()} == {
        a: to_octal(w) for a, w in want.items()
    }


def test_octal_is_the_listings_length() -> None:
    words = scope_octal()
    assert min(words) == 1
    assert max(words) == 0o575
    assert len(words) == 0o575


def test_known_words() -> None:
    """Words read from the octal pages (p.57-62)."""
    words = scope_octal()
    assert to_octal(words[1]) == "07 20001 10 4001 00021"  # T7 STO TSEV
    assert to_octal(words[0o24]) == "10 01000 02 4400 00136"  # GRAPH: SAVE
    assert to_octal(words[0o344]) == "00 00400 00 0000 00000"  # DELTA, 2**41
    assert to_octal(words[0o452]) == "77 37777 77 7777 77777"  # DONE
    assert to_octal(words[0o556]) == "45 01000 47 4200 00000"  # B5 TRA PF
    assert all(words[a] == 0 for a in range(0o557, 0o576))

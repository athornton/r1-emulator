"""Tests for the word module's conversions."""

from __future__ import annotations

import math

import pytest

from r1_emulator.word import float_word


def test_float_word_rejects_inf_and_nan() -> None:
    # NaN first: before the guard, infinity loops in float_word.
    for x in (math.nan, math.inf, -math.inf):
        with pytest.raises(ValueError, match="cannot represent"):
            float_word(x)

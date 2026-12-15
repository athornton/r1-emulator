"""GENIE, the R1's high-level language: a compiler stand-in.

The 1964 dialect is read by `parse`; see ``docs/genie.md``.
"""

from .dialect import Dialect, GenieError, dialect_for_era
from .parser import parse

__all__ = ["Dialect", "GenieError", "dialect_for_era", "parse"]

"""GENIE, the R1's high-level language: a compiler stand-in.

The 1964 dialect is read by `parse` and analysed by `analyse_set`; see
``docs/genie/index.md``.
"""

from .analyse import analyse_set
from .dialect import Dialect, GenieError, dialect_for_era
from .parser import parse

__all__ = ["Dialect", "GenieError", "analyse_set", "dialect_for_era", "parse"]

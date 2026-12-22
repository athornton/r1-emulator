"""The 1967 GENIE code generator's complex values.

`Complex1967` is the mixin of `codegen67.Generator1967` for complex
scalars and non-scalars (1967 p.23, p.95-96).  Until milestone 3's later
tasks generate them, a program that needs a complex value anywhere (one
of its names is complex, or a formula of its gives a complex value) is
refused with ``not implemented yet: complex code generation (milestone
3)`` at the line `ProgramInfo.complex_line` names, before any code is
written, so no complex value is ever coded as a real one.
"""

from __future__ import annotations

from .analyse import ProgramInfo
from .codegen import Generator
from .dialect import not_yet

__all__ = ["Complex1967"]


class Complex1967(Generator):
    """The complex values of `codegen67.Generator1967`."""

    def __init__(
        self, info: ProgramInfo, fast_callees: frozenset[str] = frozenset()
    ) -> None:
        if info.complex_line is not None:
            raise not_yet(
                info.complex_line, "complex code generation", milestone=3
            )
        super().__init__(info, fast_callees)

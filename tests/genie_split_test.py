"""The milestone-3 split of the large GENIE modules keeps its interfaces."""

import inspect
from pathlib import Path

import r1_emulator.genie
from r1_emulator.genie import (
    analyse,
    expressions,
    nonscalar67,
    parser,
    rearrange,
    text67,
)
from r1_emulator.genie.codegen import Generator
from r1_emulator.genie.codegen64 import Generator1964
from r1_emulator.genie.codegen67 import Generator1967


def test_split_modules_exist_and_reexport() -> None:
    assert analyse.rearrange_in is rearrange.rearrange_in
    assert parser._Tokens is expressions.ExpressionParser
    assert issubclass(Generator1967, nonscalar67.NonScalar1967)
    assert issubclass(Generator1967, text67.Text1967)
    for name in (
        "scalar_product",
        "nonscalar_assign",
        "copy_to_accumulator",
        "scale",
    ):
        assert name in vars(Generator1964)
        assert "raise NotImplementedError" in inspect.getsource(
            getattr(Generator, name)
        )


def test_module_sizes() -> None:
    root = Path(r1_emulator.genie.__file__).parent
    for name in ("analyse.py", "parser.py", "codegen67.py", "codegen.py"):
        assert len((root / name).read_text().splitlines()) < 1200, name

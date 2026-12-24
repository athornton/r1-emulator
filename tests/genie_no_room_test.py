"""STEX out of room (milestone 4, planner's call 118).

A failed allocation never writes past memory; in 1967 it prints SPIREL's
ERPR message 2, ``INSUFFICIENT SPACE IN MEMORY FOR READ`` (SP68 p.70),
and stops (reconstruction stex-no-room).  1964 names SPIREL's read halt
(SP64 p.37).
"""

from __future__ import annotations

import pytest

from r1_emulator.cpu import SPECIAL_BASE, Halt
from r1_emulator.genie.run import RunResult, run_1964, run_1967
from r1_emulator.spirel import ACTIVATE_STEX, GenieSpirel, Spirel1968
from r1_emulator.word import SHORT_MASK

from .support.genie import compile64, compile67

READ = "INSUFFICIENT SPACE IN MEMORY FOR READ"
HALT_1964 = (
    "GENIE: SPIREL halt 41 00010 47 4001 XXXXX: sufficient space is not"
    ' available in memory for execution of the "read" control word'
    " (SP64 p.37)"
)
TOP_1964 = 0o17777  # 8K (era.py)
TOP_1968 = 0o57777  # 24K


def wrap(head: str, *lines: str, define: tuple[str, ...]) -> str:
    """Return a definition set holding program HEAD with LINES."""
    defines = ["    DEFINE", *(f"    {d}" for d in define)]
    return "\n".join(
        [*defines, head, *lines, "END", "    DEFINE", "LEAVE", ""]
    )


def run67(*lines: str, define: tuple[str, ...]) -> RunResult[Spirel1968]:
    source = wrap("TP(Z).=SEQ", *lines, define=define)
    return run_1967(compile67(source).programs)


def run64(*lines: str, define: tuple[str, ...]) -> RunResult:
    source = wrap("TP(DUMMY).=SEQ", *lines, define=define)
    return run_1964(compile64(source).programs)


def domain_is_whole(s: GenieSpirel) -> bool:
    """Whether the STEX domain's headers chain from FIRSTEX to LASTEX,
    each active block's back-reference naming a codeword of its length
    (programs/spirel-154-stex.md).
    """
    mem = s.machine.mem
    at, last = mem[0o101] & SHORT_MASK, mem[0o102] & SHORT_MASK
    while at < last:
        header = mem[at]
        if header >> 39:
            size = header >> 39 & SHORT_MASK
        else:
            codeword = mem[header & SHORT_MASK]
            if header >> 15 or not codeword:
                return False
            size = (codeword >> 39 & SHORT_MASK) + 1
            if s.block(header & SHORT_MASK)[0] != at + 1:
                return False
        at += size
    return at == last


def nothing_past(s: GenieSpirel, top: int) -> bool:
    return not any(s.machine.mem[top + 1 : SPECIAL_BASE])


def ran_out(result: RunResult[Spirel1968], last_k: int) -> None:
    """Check that the 1967 loop stopped with message 2 after K = LAST_K."""
    assert result.halt is Halt.HANG
    assert result.detail == f"GENIE: {READ} (SP68 p.70)"
    assert result.printer[-1] == READ
    ks = [line for line in result.printer if line.startswith("K ")]
    assert ks[-1] == f"K     +{last_k}"
    assert "stex-no-room" in result.reconstructions
    assert "error-halts" not in result.reconstructions
    assert nothing_past(result.spirel, TOP_1968)


# ------------------------------------------------------------------ 1967


@pytest.mark.parametrize(
    ("space", "define", "last_k"),
    [
        ("MSPACE(M,10K,10K)", "MATRIX M", 15),
        ("VSPACE(M,1000K)", "VECTOR M", 23),
        ("CMSPACE(M,10K,10K)", "COMPLEX MATRIX M", 10),
        ("CVSPACE(M,500K)", "COMPLEX VECTOR M", 23),
    ],
)
def test_growing_in_a_loop_runs_out_1967(
    space: str, define: str, last_k: int
) -> None:
    result = run67(
        "    INTEGER K",
        "    FOR K = 1,1,40",
        f"    EXECUTE {space}",
        "    PRINT K",
        "    REPEAT",
        define=(define,),
    )
    ran_out(result, last_k)


def test_real_and_complex_grown_together() -> None:
    # Milestone 3's probe: a real matrix and a complex one grown in turn
    # ended with "no memory at 60000" (call 118).
    result = run67(
        "    INTEGER K",
        "    FOR K = 1,1,40",
        "    EXECUTE MSPACE(T,5K,5K)",
        "    EXECUTE CMSPACE(G,5K,3)",
        "    PRINT K",
        "    REPEAT",
        define=("MATRIX T", "COMPLEX MATRIX G"),
    )
    ran_out(result, 29)
    assert domain_is_whole(result.spirel)


def test_a_row_moved_far_keeps_its_place() -> None:
    # Row 2 of M is taken in a reorganization that moves the row
    # codewords down by over 37777 words; the April 1966 STEX's REORG8
    # gives the new block a back-reference one word short (row 1's
    # codeword), and the next reorganization moved row 2 through row 1's
    # codeword, losing row 2 (W was +0).
    result = run67(
        "    EXECUTE VSPACE(E,1000)",
        "    EXECUTE VSPACE(A,10000)",
        "    EXECUTE VSPACE(B,7000)",
        "    EXECUTE VSPACE(A,0)",
        "    EXECUTE VSPACE(B,0)",
        "    EXECUTE MSPACE(M,2,4000)",
        "    M_(1,1) = 1.0",
        "    M_(2,4000) = 2.0",
        "    EXECUTE VSPACE(E,0)",
        "    EXECUTE VSPACE(D,14600)",
        "    Y = M_(1,1)",
        "    W = M_(2,4000)",
        "    PRINT Y,W",
        define=("VECTORS A,B,D,E", "MATRIX M", "SCALARS Y,W"),
    )
    assert result.halt is Halt.HTR, result.detail
    assert result.printer == [
        "REORGANIZATION",
        "REORGANIZATION",
        "Y     +1.000000000000e+00  W     +2.000000000000e+00",
    ]
    s = result.spirel
    assert domain_is_whole(s)
    at = s.lookup("M")
    assert at is not None
    primary = s.block(at)[0]
    for i in range(2):
        assert s.machine.mem[s.block(primary + i)[0] - 1] == primary + i


@pytest.mark.parametrize(
    ("make", "define"),
    [("TTAKE(M,300)", "MATRIX M"), ("MTAKE(M,200,200,2)", "MATRIX M")],
)
def test_other_makers_run_out_1967(make: str, define: str) -> None:
    result = run67(f"    EXECUTE {make}", define=(define,))
    assert result.detail == f"GENIE: {READ} (SP68 p.70)"
    assert result.printer[-1] == READ
    assert nothing_past(result.spirel, TOP_1968)


def test_normal_allocations_in_a_loop_still_work() -> None:
    result = run67(
        "    INTEGER K",
        "    FOR K = 1,1,300",
        "    EXECUTE MSPACE(M,3,4)",
        "    EXECUTE CVSPACE(G,5)",
        "    M_(3,4) = 1.5",
        "    REPEAT",
        "    Y = M_(3,4)",
        "    PRINT Y",
        define=("MATRIX M", "COMPLEX VECTOR G", "SCALAR Y"),
    )
    assert result.halt is Halt.HTR, result.detail
    assert result.printer == ["Y     +1.500000000000e+00"]
    assert "stex-no-room" not in result.reconstructions
    assert domain_is_whole(result.spirel)


def test_insert_runs_out() -> None:
    # XCWD 1150 is SPIREL's insert (SP68 p.33): message 3 (p.70).
    s = Spirel1968()
    m = s.machine
    m.a[7] = ACTIVATE_STEX
    assert s.call(0o126) is Halt.HTR
    m.a[7] = 0o20000_0120_0002_00241
    assert s.call(0o126) is Halt.HTR
    m.a[7] = 0o20000_1150_0000_00241
    assert s.call(0o126) is Halt.HANG
    text = "INSUFFICIENT SPACE IN MEMORY FOR INSERT"
    assert m.halt_detail == f"GENIE: {text} (SP68 p.70)"
    assert m.printer.lines[-1] == text
    assert s.block(0o241)[1] == 0o20000  # unchanged
    assert nothing_past(s, TOP_1968)


# ------------------------------------------------------------------ 1964


@pytest.mark.parametrize(
    ("space", "define", "last_k"),
    [
        (
            "MSPACE(M,10K,10K)",
            "MATRIX M",
            8,
        ),
        (
            "VSPACE(M,1000K)",
            "VECTOR M",
            7,
        ),
    ],
)
def test_growing_in_a_loop_runs_out_1964(
    space: str, define: str, last_k: int
) -> None:
    # 1964 names SPIREL's read halt: SP64 p.37 has error halts, not
    # ERPR's messages (no blending); XXXXX is not on the page.
    result = run64(
        "    INTEGER K",
        "    FOR K = 1,1,40",
        f"    EXECUTE {space}",
        "    PRINT K",
        "    REPEAT",
        define=(define,),
    )
    assert result.halt is Halt.HANG
    assert result.detail == HALT_1964
    assert READ not in result.printer
    ks = [line for line in result.printer if line.startswith("K ")]
    assert ks[-1] == f"K     +{last_k}"
    assert nothing_past(result.spirel, TOP_1964)
    assert domain_is_whole(result.spirel)

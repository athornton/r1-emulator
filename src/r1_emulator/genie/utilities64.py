"""SMBLZ (*172) and CNTXT (*174), utility programs of 1964 Genie SPIREL.

1964 p.54 lists them among Genie SPIREL's "utility programs", not among
the names a GENIE program may use; they are entered at their codewords,
``TSR *172`` from an AP2 line, and return through PF.

- SMBLZ, "number to name conversion" (1964 p.53), reads a line
  ``cr sssss tab x tab nnn`` for each item and punches the item with the
  name sssss for symbolic loading: a scalar at address nnn (x = 0), or
  the program, vector or matrix whose codeword is at nnn (x = 1), all of
  a matrix.  It exits only at the end of the tape; with sense light 13
  on it punches tape feed between the items.
- CNTXT, "context output" (1964 p.52), punches a tape that re-establishes
  context: the value of 117 (the current length of ST and VT), a
  correction of *113 (ST) to its current length and a clearing of *122
  (VT) to its current length.  With sense light 13 off it goes on to
  punch, in hexad with checksum, every quantity named in ST, for later
  symbolic loading.

Each item is punched as GENIE's PUNCH punches it (`runtime.punch_words`,
reconstruction punch-tape-form), a program with the read control word
``nnnnn 0140 0000 00000`` (SP64 p.18: ``01yz`` makes a block of N words,
initial index 0 when R gives no B-modification).

`read_control` gives the run-tape reader (1964 p.57) the read and
correct control words these tapes hold (SP64 p.16-19), so that a context
tape can be read back: ``nnnnn 0040 0000 fffff`` (N words from F) and
``nnnnn 11y0 0000 fffff`` (correct the first N words of the block at F,
y = 4 from tape or y = 2 zeros), ``nnnnn 0240 0000 fffff`` and
``nnnnn 0440 cccc fffff`` (a standard vector or matrix labelled at F, as
CONTROL's punch has them with monitoring), and, with F null and the name
after the control word, a scalar, standard vector or matrix, or program
as above, loaded by name.  What the codeword address labelled before is
freed through STEX if it is an active STEX block, and abandoned
otherwise.  None of this is the original code.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from ..asm import printer_char
from ..cpu import SL, light
from ..devices import FLEX_CR, FLEX_FEED, FLEX_TAB, octal_word_frames
from ..spirel import (
    FIRST_BLOCK,
    SYMBOL_TABLE,
    TABLE_LENGTH,
    VALUE_TABLE,
    codeword,
)
from ..word import SHORT_MASK, WORD_MASK
from .control import standard_shape
from .reconstruction import used
from .runtime import (
    NAME_BITS,
    PROGRAM_FORM,
    SCALAR_CONTROL,
    Operand,
    Tape,
    array_dimensions,
    call_stex,
    cells,
    create,
    fail,
    punch_array,
    punch_scalar,
    punch_words,
    read_tagged,
    return_via_pf,
    tagged_frames,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from ..cpu import Machine
    from ..spirel import GenieSpirel

__all__ = ["SL13", "cntxt", "read_control", "smblz"]

SL13 = light(13)  # on: SMBLZ feeds between items, CNTXT stops at ST-VT
_FEED = 10  # feed frames SMBLZ punches between items (smblz-tape)
_ABSOLUTE_READ = 0o0040  # wxyz: read N words in mode 4 from F (SP64 p.18)
_CORRECT_TAPE = 0o1140  # correct the block at F in mode 4 (SP64 p.19)
_CORRECT_ZEROS = 0o1120  # correct with SPIREL's zeros, mode 2

type Kind = Literal["scalar", "array", "program"]

# A codeword's fields other than its length and address, for a 1964
# program (initial index 0, no B-mods; 1964 p.82).
_SHAPE_BITS = WORD_MASK & ~(SHORT_MASK << 39 | SHORT_MASK)
_PROGRAM = codeword(0, 0)
# STEX's domain runs from FIRSTEX to LASTEX (SP64 p.13; SP68 p.76).
_FIRSTEX, _LASTEX = 0o101, 0o102


def _kind(s: GenieSpirel, at: int) -> Kind | None:
    """Return what the codeword at AT labels: a program, a standard
    vector or matrix, or None if it is no such codeword.

    RECONSTRUCTION cntxt-kind: how CNTXT tells a scalar's value in VT
    from a codeword. Evidence: SP64 p.44 has each VT entry hold "the
    value of or the codeword for" the item named in ST, which holds "the
    name and descriptive parameter", whose bits no page gives; 1964
    p.50-51 marks a non-scalar only in a program's reference words, with
    the ``*`` bit; 1964 p.82 and SP64 p.11 give the codewords of
    programs and of standard vectors and matrices. Ours: an entry is a
    program's codeword if its length is not 0, its initial index,
    B-mods, a-bit and ``*`` bit are 0 and its block lies from 300 to
    the top of memory; a standard vector's or matrix's if those fields
    are a vector's or a matrix's (1964 p.82) and its block, and a
    matrix's rows, have the standard form (`control.standard_shape`);
    anything else, 0 included, is a scalar's value.
    """
    m = s.machine
    word = m.mem[at]
    n = word >> 39 & SHORT_MASK
    if not n:
        return None
    first = s.block(at)[0]
    if first + n > m.rules.memory_top + 1:
        return None
    shape = word & _SHAPE_BITS
    if shape == _PROGRAM:
        return "program" if first >= FIRST_BLOCK else None
    if standard_shape(s, at) is not None:
        return "array"
    return None


def _punch_item(
    s: GenieSpirel, m: Machine, name_bits: int, at: int, kind: Kind
) -> None:
    """Punch the item at AT, as KIND, with the name NAME_BITS, as PUNCH
    punches it (reconstruction punch-tape-form; smblz-tape).
    """
    if kind == "scalar":
        punch_scalar(m, Operand("", "scalar", at), name_bits)
    elif kind == "array":
        punch_array(s, m, name_bits, at)
    else:
        first, n = s.block(at)
        words = [(m.mem[a], m.tags[a]) for a in range(first, first + n)]
        punch_words(m, n << 39 | PROGRAM_FORM << 27, name_bits, words)


# ------------------------------------------------------------- SMBLZ


def smblz(s: GenieSpirel, m: Machine) -> None:
    """*172 SMBLZ: punch each item the tape describes with its name
    (1964 p.53), until the end of the tape; return through PF.

    RECONSTRUCTION smblz-tape: the frames of SMBLZ's input lines and the
    tape it punches. Evidence: 1964 p.53 gives each line as ``cr sssss
    tab x tab nnn``, sssss the 5-hexad name, x the digit 0 for a scalar
    and 1 for a program, vector or matrix, nnn the "three digit address
    or codeword address", and says that with sense light 13 on "tape
    feed will be supplied between the items punched"; it gives neither
    the frames of the digits, nor the base of nnn, nor the form punched
    beyond "with the name" for symbolic loading, nor the length of the
    feed. Ours: the name is 5 hexad frames, as after the run tape's
    execute control word (1964 p.57); x and nnn are digit frames, nnn in
    octal like every SPIREL address; feeds and case shifts are skipped
    around the CR, tabs and digits; each item is punched as GENIE's
    PUNCH punches it (reconstruction punch-tape-form), a program with
    ``nnnnn 0140 0000 00000`` (SP64 p.18); SL13 is read at entry, and
    10 feed frames go between items, as many as the self-loading tape's
    leader (`devices.self_loading_tape`).

    A line SMBLZ cannot read, a tape ending inside a line, or an x = 1
    codeword that is null or labels no program, standard vector or
    matrix stops the run (our choice; the page gives no errors).
    """
    used(s, "smblz-tape")
    feed = m.light_on(SL, SL13)
    tape = Tape(m)
    punched = False
    while (frame := tape.frame(skip_case=True)) is not None:
        item = _line(tape, frame)
        if isinstance(item, str):
            fail(m, f"SMBLZ: {item}")
            return
        name_bits, block, at = item
        kind = _kind(s, at) if block else "scalar"
        if kind is None:
            what = "null" if m.mem[at] == 0 else "not a block SMBLZ punches"
            fail(m, f"SMBLZ: the codeword at {at:03o} is {what}")
            return
        if feed and punched:
            for _ in range(_FEED):
                m.punch.punch(FLEX_FEED)
        _punch_item(s, m, name_bits, at, kind)
        punched = True
    return_via_pf(m)


def _line(tape: Tape, frame: int) -> tuple[int, bool, int] | str:
    """Read the rest of a line ``cr sssss tab x tab nnn`` whose first
    frame was FRAME; return (name bits, x = 1, nnn) or an error.
    """
    if frame != FLEX_CR:
        return f"frame {frame:03o} where a line's CR should be"
    name = tape.hexads(5)
    if name is None:
        return "the tape ended inside a line"
    digits = []
    for expect in ("tab", "x", "tab", "n", "n", "n"):
        got = tape.frame(skip_case=True)
        if got is None:
            return "the tape ended inside a line"
        if expect == "tab":
            if got != FLEX_TAB:
                return f"frame {got:03o} where a tab should be"
        elif expect == "x" and got not in {0, 1}:
            return f"x is frame {got:03o}, not the digit 0 or 1"
        elif got > 7:
            return f"frame {got:03o} is not an octal digit of nnn"
        else:
            digits.append(got)
    x, *address = digits
    at = address[0] << 6 | address[1] << 3 | address[2]
    return name << 24, x == 1, at


# ------------------------------------------------------------- CNTXT


def _read_frames(control: int, words: Sequence[tuple[int, int]]) -> list[int]:
    """Return the frames of CONTROL and WORDS read in mode 4, as
    CONTROL's punch has them (reconstruction control-punch-form).
    """
    return [*octal_word_frames(control), FLEX_CR, *tagged_frames(words)]


def cntxt(s: GenieSpirel, m: Machine) -> None:
    """*174 CNTXT: punch a tape that re-establishes context (1964 p.52),
    and, with sense light 13 off, every quantity named in ST; return
    through PF.

    RECONSTRUCTION cntxt-tape: the control words of CNTXT's context
    tape. Evidence: 1964 p.52 names what the tape does: the value of
    117, a correction of *113 to its current length, a clearing of *122
    to its current length; SP64 p.16-19 give the read and correct
    control words, mode 4 from tape and mode 2 zeros, and p.13 and p.44
    location 117 and ST and VT; no page shows the tape. Ours:
    ``00001 0040 0000 00117`` and 117's word; ``nnnnn 1140 0000 00113``
    and ST's first n words; ``nnnnn 1120 0000 00122``, n being 117's
    value; each a CR and 18 octal digits, the words after a CR in the
    tagged form with checksum (reconstruction control-punch-form).  With
    n = 0 only 117's word is punched, since N = 0 would mean the whole
    block (SP64 p.16).  The quantities follow in ST's order, each as
    SMBLZ punches it (reconstruction smblz-tape), a VT entry being a
    scalar's value or a codeword by reconstruction cntxt-kind; SL13 is
    read at entry.
    """
    used(s, "cntxt-tape")
    mem, tags = m.mem, m.tags
    n = mem[TABLE_LENGTH] & SHORT_MASK
    st, vt = s.block(SYMBOL_TABLE)[0], s.block(VALUE_TABLE)[0]
    frames = _read_frames(
        1 << 39 | _ABSOLUTE_READ << 27 | TABLE_LENGTH,
        [(mem[TABLE_LENGTH], tags[TABLE_LENGTH])],
    )
    if n:
        names = [(mem[st + k], tags[st + k]) for k in range(n)]
        frames += _read_frames(
            n << 39 | _CORRECT_TAPE << 27 | SYMBOL_TABLE, names
        )
        frames += octal_word_frames(
            n << 39 | _CORRECT_ZEROS << 27 | VALUE_TABLE
        )
    for frame in frames:
        m.punch.punch(frame)
    if not m.light_on(SL, SL13):
        for k in range(n):
            used(s, "cntxt-kind")
            kind = _kind(s, vt + k) or "scalar"
            _punch_item(s, m, mem[st + k] & NAME_BITS, vt + k, kind)
    return_via_pf(m)


# --------------------------------------------------- the reader's part


def read_control(s: GenieSpirel, m: Machine, control: int) -> bool | None:
    """Do a read or correct CONTROL word the run-tape reader met.

    Return None if it is not one of the forms in this module's
    docstring, True when it is done, and False when the run stopped or
    STEX was called, to return to the reader (`GenieSpirel.more_controls`).
    SL14's monitoring and SL15's comparison (SP64 p.15, p.17) are not
    done.
    """
    n = control >> 39 & SHORT_MASK
    wxyz = control >> 27 & 0o7777
    r = control >> 15 & 0o7777
    f = control & SHORT_MASK
    tape = Tape(m)
    if f and wxyz in {_ABSOLUTE_READ, _CORRECT_TAPE, _CORRECT_ZEROS}:
        return _read_at(s, m, tape, control) if n and not r else None
    if f:
        dims = array_dimensions(control)
        if dims is None or not n or (dims[1] is None) == bool(r):
            return None
        return _array_at(s, m, tape, control, dims)
    if wxyz == PROGRAM_FORM and not r and n:
        return _load_named(s, m, tape, "program", (n, None))
    if control == SCALAR_CONTROL:
        return _load_named(s, m, tape, "scalar", (1, None))
    dims = array_dimensions(control)
    if dims is None or not n or (dims[1] is None) == bool(r):
        return None
    return _load_named(s, m, tape, "array", dims)


def _read_at(s: GenieSpirel, m: Machine, tape: Tape, control: int) -> bool:
    """Read N words in mode 4 from F, or correct the block at F."""
    n = control >> 39 & SHORT_MASK
    wxyz = control >> 27 & 0o7777
    f = control & SHORT_MASK
    who = f"run tape: control word {control:018o}"
    if wxyz == _ABSOLUTE_READ:
        first = f
        if first + n > m.rules.memory_top + 1:
            fail(m, f"{who} reaches past memory")
            return False
    else:
        first, length = s.block(f)
        if m.mem[f] == 0 or n > length:
            fail(m, f"{who} reaches past the block at {f:o}")
            return False
    if wxyz == _CORRECT_ZEROS:
        words = [(0, 0)] * n
    else:
        if tape.frame(skip_case=True) != FLEX_CR:
            fail(m, f"{who}: no words")
            return False
        got = read_tagged(tape, n, who)
        if isinstance(got, str):
            fail(m, got)
            return False
        words = got
    for k, (word, tag) in enumerate(words):
        m.mem[first + k], m.tags[first + k] = word, tag
    return True


def _load_named(
    s: GenieSpirel,
    m: Machine,
    tape: Tape,
    kind: Kind,
    dims: tuple[int, int | None],
) -> bool:
    """Load a named KIND of DIMS, the name after the control word, into
    its VT entry: a scalar's value, or a block made anew through STEX,
    whose codeword goes there.
    """
    used(s, "punch-tape-form")
    got = _named_words(s, m, tape, dims[0] * (dims[1] or 1))
    if got is None:
        return False
    vt, words = got
    return _load(s, m, vt, kind, dims, words=words)


def _array_at(
    s: GenieSpirel,
    m: Machine,
    tape: Tape,
    control: int,
    dims: tuple[int, int | None],
) -> bool:
    """Read a standard vector or matrix of DIMS, labelled by the codeword
    at F, as CONTROL's punch has it with monitoring (reconstruction
    control-punch-form): a CR and the tagged words.
    """
    used(s, "control-punch-form")
    f = control & SHORT_MASK
    who = f"run tape: control word {control:018o}"
    if f > m.rules.memory_top:
        fail(m, f"{who} reaches past memory")
        return False
    if tape.frame(skip_case=True) != FLEX_CR:
        fail(m, f"{who}: no words")
        return False
    words = read_tagged(tape, dims[0] * (dims[1] or 1), who)
    if isinstance(words, str):
        fail(m, words)
        return False
    return _load(s, m, f, "array", dims, words=words)


def _owns_block(s: GenieSpirel, at: int) -> bool:
    """Whether the codeword at AT labels an active block in STEX's domain.

    STEX's header of an active block, the word before it, holds the
    address of the block's codeword (``programs/spirel-154-stex.md``), so
    a word at AT that only looks like a codeword, a scalar's value or
    the codeword of a block TAKE loaded below FIRSTEX, does not.
    """
    mem = s.machine.mem
    if not mem[at]:
        return False
    header = s.block(at)[0] - 1
    first_ex, last_ex = mem[_FIRSTEX] & SHORT_MASK, mem[_LASTEX] & SHORT_MASK
    return first_ex <= header < last_ex and mem[header] == at


def _load(
    s: GenieSpirel,
    m: Machine,
    vt: int,
    kind: Kind,
    dims: tuple[int, int | None],
    *,
    words: list[tuple[int, int]],
) -> bool:
    """Put WORDS, as KIND of DIMS, at the codeword address VT.

    What VT labels now goes: an active STEX block is freed through STEX,
    anything else is abandoned, as `blocks.read_program` does, so that
    STEX is never given a word that labels none of its blocks.  Return
    as `read_control` does.
    """
    if not _owns_block(s, vt):
        m.mem[vt] = 0
        if kind == "scalar":
            m.mem[vt], m.tags[vt] = words[0]
            return True
    m.b[7] = s.reader  # STEX returns to the reader through PF
    if kind == "scalar":
        call_stex(s, m, vt, 0, lambda m, _: _put(m, [vt], words))
    elif kind == "array":
        create(
            s,
            m,
            vt,
            dims,
            lambda m: _put(m, [a for row in cells(s, vt) for a in row], words),
        )
    else:
        call_stex(s, m, vt, len(words), lambda m, f: _made(s, m, vt, f, words))
    return False


def _put(m: Machine, at: list[int], words: list[tuple[int, int]]) -> None:
    """Store WORDS, with their tags, at the addresses AT."""
    for a, (word, tag) in zip(at, words, strict=True):
        m.mem[a], m.tags[a] = word, tag


def _made(
    s: GenieSpirel,
    m: Machine,
    vt: int,
    first: int,
    words: list[tuple[int, int]],
) -> None:
    """Fill a program's new block at FIRST and label it at VT."""
    if first == 0:
        s.no_room("READ")
        return
    _put(m, list(range(first, first + len(words))), words)
    m.mem[vt] = codeword(len(words), first)


def _named_words(
    s: GenieSpirel, m: Machine, tape: Tape, count: int
) -> tuple[int, list[tuple[int, int]]] | None:
    """Read a CR, a name and COUNT tagged words; return the name's VT
    address and the words, or None when the run has stopped.
    """
    if (
        tape.frame(skip_case=True) != FLEX_CR
        or (name := tape.hexads(5)) is None
    ):
        fail(m, "run tape: no name after a control word with F null")
        return None
    who = f"run tape: {_text(name)}"
    if tape.frame() != FLEX_CR:
        fail(m, f"{who}: no words")
        return None
    words = read_tagged(tape, count, who)
    if isinstance(words, str):
        fail(m, words)
        return None
    try:
        vt = s.define_bits(name << 24)
    except ValueError as exc:
        fail(m, f"{who}: {exc}")
        return None
    return vt, words


def _text(name: int) -> str:
    """Return the 5-hexad NAME as text, blanks dropped."""
    return "".join(
        printer_char(name >> 6 * (4 - k) & 0o77) for k in range(5)
    ).rstrip()

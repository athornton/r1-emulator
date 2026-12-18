"""Word formats and ones'-complement arithmetic for the Rice R1.

Bit numbering follows the manuals: bit 1 is the most significant bit of a
54-bit word and bit 54 the least significant.  Python integers hold words
with bit 54 at position 0.

Numeric layout (Basic Machine Operation, 1962, section III):

* bits 1-6   exponent, 6-bit ones' complement, base 256
* bits 7-54  mantissa, 48-bit ones' complement (bit 7 is the sign)

Short (15-bit) registers are ones' complement too.  When a short value is
sent to a long register it lands in bits 40-54, bits 7-39 copy bit 40 and
bits 1-6 are cleared (section VII, field 4 note).
"""

from __future__ import annotations

import math

WORD_BITS = 54
WORD_MASK = (1 << WORD_BITS) - 1
SHORT_BITS = 15
SHORT_MASK = (1 << SHORT_BITS) - 1
MANT_BITS = 48
MANT_MASK = (1 << MANT_BITS) - 1
MAG_BITS = 47
MAG_MASK = (1 << MAG_BITS) - 1
EXP_BITS = 6
EXP_MASK = (1 << EXP_BITS) - 1
ADDR24_MASK = (1 << 24) - 1


def bits(word: int, first: int, last: int) -> int:
    """Return manual-numbered bits ``first``..``last`` (inclusive)."""
    width = last - first + 1
    return (word >> (WORD_BITS - last)) & ((1 << width) - 1)


def set_bits(word: int, first: int, last: int, value: int) -> int:
    """Replace manual-numbered bits ``first``..``last`` with ``value``."""
    width = last - first + 1
    shift = WORD_BITS - last
    mask = ((1 << width) - 1) << shift
    return (word & ~mask) | ((value << shift) & mask)


def field_mask(first: int, last: int) -> int:
    """Return a mask of manual-numbered bits ``first``..``last``."""
    width = last - first + 1
    return ((1 << width) - 1) << (WORD_BITS - last)


# ---------------------------------------------------- ones' complement


def oc_neg(value: int, width: int) -> int:
    """Ones'-complement negation: complement every bit."""
    return value ^ ((1 << width) - 1)


def oc_add(a: int, b: int, width: int) -> int:
    """Ones'-complement add with end-around carry."""
    mask = (1 << width) - 1
    s = a + b
    if s > mask:
        s = (s & mask) + 1
    return s & mask


def oc_to_int(value: int, width: int) -> int:
    """Return the signed value of a ones'-complement number."""
    if value >> (width - 1):
        return -(oc_neg(value, width))
    return value


def oc_from_int(n: int, width: int) -> int:
    """Return the ones'-complement form of ``n`` (0 as plus zero)."""
    mask = (1 << width) - 1
    if n < 0:
        return oc_neg((-n) & mask, width)
    return n & mask


def oc_is_zero(value: int, width: int) -> bool:
    """Return whether a ones'-complement number is plus or minus zero."""
    return value == 0 or value == (1 << width) - 1


def oc_abs(value: int, width: int) -> int:
    """Return the magnitude of a ones'-complement number."""
    return oc_neg(value, width) if value >> (width - 1) else value


# ---------------------------------------------------------------- word pieces


def exponent(word: int) -> int:
    """Return the exponent field (bits 1-6)."""
    return word >> MANT_BITS


def mantissa(word: int) -> int:
    """Return the mantissa field, sign included (bits 7-54)."""
    return word & MANT_MASK


def make_word(exp: int, mant: int) -> int:
    """Assemble a word from exponent and mantissa fields."""
    return ((exp & EXP_MASK) << MANT_BITS) | (mant & MANT_MASK)


def mant_sign(word: int) -> int:
    """Return the mantissa sign bit (bit 7)."""
    return (word >> MAG_BITS) & 1


def short_to_word(value: int) -> int:
    """Widen a 15-bit register value into a 54-bit word."""
    value &= SHORT_MASK
    if value >> (SHORT_BITS - 1):
        return (MANT_MASK & ~SHORT_MASK) | value
    return value


def word_to_short(word: int) -> int:
    """Return the low 15 bits of a word (bits 40-54)."""
    return word & SHORT_MASK


def mant_to_int(word: int) -> int:
    """Signed integer value of the mantissa (ones' complement)."""
    return oc_to_int(mantissa(word), MANT_BITS)


def int_to_word(n: int, exp: int = 0) -> int:
    """Return a word whose mantissa is the ones'-complement form of ``n``."""
    return make_word(exp, oc_from_int(n, MANT_BITS))


def to_octal(word: int) -> str:
    """Format as in the assembly listings: ``xx xxxxx xx xxxx xxxxx``."""
    s = f"{word & WORD_MASK:018o}"
    return f"{s[0:2]} {s[2:7]} {s[7:9]} {s[9:13]} {s[13:18]}"


def from_octal(text: str) -> int:
    """Parse a word in octal; spaces between digit groups are ignored."""
    digits = "".join(text.split())
    if len(digits) > 18 or not digits:
        raise ValueError(f"bad octal word {text!r}")
    return int(digits, 8)


# ------------------------------------------------------- floating point


def float_value(word: int) -> float:
    """Interpret a word as an R1 floating-point number (for debugging)."""
    e = oc_to_int(exponent(word), EXP_BITS)
    m = mant_to_int(word)
    return m / (1 << MAG_BITS) * (256.0**e)


def float_word(x: float) -> int:
    """Encode a Python float as a normalised R1 floating-point word.

    Raises
    ------
    ValueError
        If X is infinite or NaN, which no R1 word represents.
    OverflowError
        If X is beyond the R1's exponent range.
    """
    if not math.isfinite(x):
        msg = f"cannot represent {x!r} as an R1 floating-point word"
        raise ValueError(msg)
    if x == 0:
        return 0
    neg = x < 0
    x = abs(x)
    e = 0
    while x >= 1.0:
        x /= 256.0
        e += 1
    while x < 1.0 / 256.0:
        x *= 256.0
        e -= 1
    if not -31 <= e <= 31:
        raise OverflowError(x)
    mag = int(x * (1 << MAG_BITS))
    # A plus-zero exponent marks a fixed-point number (BMO XI-5), so a true
    # exponent of zero is written as minus zero.
    exp_field = EXP_MASK if e == 0 else oc_from_int(e, EXP_BITS)
    return make_word(exp_field, oc_from_int(-mag if neg else mag, MANT_BITS))

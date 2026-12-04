# DISCRIMINATOR TEST (description only)

Typed description, PDF page 16: "DISCRIMINATOR TEST, SELF LOADING,
REVISED TO BANK IV 3/29/65". No listing for it is on pages 8-18.

Paraphrase of the full text:

- For every location in bank IV it stores either a full word or a null
  word, then checks the whole bank and prints every failure. It alternates:
  one pass with null words, the next with full words.
- The page starts with a heading line 123456789012345678... Every later
  line reports errors: in the first 54 columns a character marks a failed
  bit, and the character is the last decimal digit of the bit number
  (1-54). The line also carries a one, marking it as not the heading, and
  in some versions a line count as a 15-bit binary number.

Needs: self-loading paper tape, the line printer, and memory bank IV.

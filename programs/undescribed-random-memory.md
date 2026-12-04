# RANDOM MEMORY TEST (description only)

Typed description, PDF page 13: "RANDOM MEMORY TEST, SELF LOADING,
3/20/65". No listing for it is on pages 8-18.

Paraphrase of the full text:

- Self-loading. When loaded it first clears bank IV to null words.
- It then, 100,000 (octal) times, stores a random word at a random
  location, limited to addresses without the 200 bit. At the same time it
  stores either the same word or its complement in the location 200
  higher.
- Next it picks locations at random, again with the 200 bit off, and
  compares each with the word 200 locations higher. Unless that word is a
  copy or the complement of the lower one, it prints the address of the
  lower word at the right-hand margin and, at the left, their symmetric sum
  or difference, from which the failing bit can be found.
- After 100,000 (octal) location pairs have been tested it goes back to
  storing random words.

Needs: self-loading paper tape, the line printer, and memory bank IV.

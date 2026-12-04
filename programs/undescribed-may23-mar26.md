# MAY 23 and MAR 26 memory exercisers (description only)

Typed description, PDF page 15: "MAY 23 and MAR 26, SELF LOADING". No
listing for either is on pages 8-18.

Paraphrase of the full text:

- Two programs that exercise memory so that the parity-correction logic
  can report faults by sounding the beep. They run out of the T registers,
  so they still work when memory is too faulty to hold the instructions of
  a normal test.
- The two are identical except for the memory they assume. MAY 23 is the
  older one, for a machine with one memory bank. MAR 26 is revised to test
  bank IV, octal 60000-77767; with only two banks in operation those
  addresses are equivalent to octal 20000-37767.
- Each tape has four sections separated by tape-feed characters. All but
  the second can be loaded on their own; the second relies on the X
  register (77775) set by the first.
  - Program I stores full (all ones) words throughout the bank, sets X for
    program II, and then gives a load order to read program II.
  - Program II stores null words in every location of the bank whose
    address has the 400 bit on. It needs X set beforehand. When done it
    gives a load order to read the next program into the T registers.
  - Program III complements the whole bank and ends with a halt and
    transfer to its own entry; CONTINUE runs it again. To load program IV,
    press the LOAD switch.
  - Program IV reads and restores every location, also ending with a halt
    and transfer to itself; CONTINUE runs it again.

Needs: self-loading paper tape (four sections, loaded in sequence by the
programs' own load orders and by LOAD for section IV); the beep/parity
logic gives the result. No printer output is described.

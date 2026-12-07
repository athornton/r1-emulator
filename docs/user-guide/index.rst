:og:description: Learn how to use r1-emulator.

##########
User guide
##########

Run a transcribed listing with the :command:`r1` command:

.. code-block:: sh

   r1 disasm programs/tree.oct
   r1 run programs/tree.oct --trace

``r1 run`` builds a self-loading paper tape from the listing and boots it with the console LOAD switch, unless ``--start`` gives an octal start address.
``--era YEAR`` emulates the machine as it was in that year, one of 1961, 1962, 1963, 1966 and 1968 (``--era 1961`` for the 1961 hardware tests); without it the machine is the most compatible superset (see "Machine era" in :doc:`/isa`).
See :doc:`/isa` for the machine as emulated and :doc:`/transcribing` for the listing format.

Assembling
==========

:command:`r1 asm` assembles AP1, the R1 assembly language of the 1966 *Assembly Language* manual, into a listing in the same format:

.. code-block:: sh

   r1 asm programs/spirel-237-log2.ap1
   r1 asm programs/tree.ap1 -o tree.oct --symbols

Lines are ``LOCN SETU OPN ADDR+MOD,AUX TAG``, separated by blanks or tabs.
A line has a label only if it starts in column 1; SETU may be left out.
Numbers are octal unless written with a leading ``d`` (``d15``), ``@`` marks an immediate address, ``*`` an indirect one, and ``->`` (or ``→``) the store option and the AUX arrow.
``;`` starts a comment.
The pseudo-orders ORG, END, EQU, BSS, BES, BCD, REM, DEC, OCT, HDC, REF, MACRO and MEND are supported; FLX and continuation lines are not.

A program whose ORG has a label (``237 ORG``, a SPIREL program) or no address is relocatable: its words are numbered from 1, and references to its own locations go through the control counter (``CC+n``).
With an address (``ORG 100``) the program is absolute.
Long numbers and floating-point numbers in ADDR (``d0.5``), and symbols that are never defined, get words after the end of the program.

The assembler reproduces the transcribed listings word for word: each ``programs/*.ap1`` reassembles to its ``.oct`` (:file:`tests/asm_test.py`).
The rules it follows where the manual is silent are described in the docstring of ``r1_emulator.asm``.

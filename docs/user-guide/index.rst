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

Magnetic tape files
===================

``--mag-tape UNIT=PATH`` mounts a tape file on unit 0-3; give it once per unit.
A file that does not exist is a blank tape.
After the run the tape is written back to its file, so a tape marked in one run can be read in the next.
``UNIT=PATH:ro`` mounts the tape NOT WRITE (write-protected) and never writes it back.

.. code-block:: sh

   r1 run myprog.oct --mag-tape 2=systems.r1tape
   r1 run other.oct --mag-tape 2=systems.r1tape:ro --mag-tape 3=scratch.r1tape

A tape file (``.r1tape``) is plain text, one item per line, front of the tape first.
``M`` lines are markers (octal 0-377) and ``W`` lines are words in the listing's digit groups followed by the word's tag (0-3).
A ``*n`` after a word repeats it ``n`` (octal) times, which keeps a freshly marked tape small.
``#`` starts a comment line and ``;`` a trailing comment.

.. code-block:: text

   # r1 magnetic tape
   M 201
   W 00 60001 00 4001 00003 0
   W 00 00000 00 0000 00000 0 *7777

The head position is not kept: a mounted tape starts at the load point.
In Python, ``r1_emulator.tapefile`` reads and writes these files (``load``, ``save``, ``parse``, ``dumps``).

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

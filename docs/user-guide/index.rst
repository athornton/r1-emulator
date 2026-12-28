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

The display scope
=================

From 1963 the R1 had an oscilloscope at the console, photographed by a 16 mm movie camera; by 1967 it was a storage scope.
PLT (67000) plots one point, X from U and Y from S, and ADV (67700) advances the film.
Each coordinate is a fraction from -1 to +1: (0, 0) is the centre of the screen, X runs right and Y up.
``--scope DIR`` writes each frame of film as a picture in ``DIR`` after the run, ``frame-0001.svg`` and so on: green dots on black.
ADV ends a frame, and the last frame is written too if it has points.
``--scope-format`` chooses ``svg`` (the default), ``png``, or ``svg,png`` for both.
``r1 genie --run`` takes the same two options.
In 1967 GENIE, DISPLAY erases the scope and writes its scalars there, one line each, and each line is printed on standard output as it is drawn, ``scope: A     +4.690000000000+01``.
In either dialect, ``EXECUTE SCOPE(...)`` plots vectors with axes, a grid and labels; the run loads SCOPE, the library's transcribed plotter, by itself (see :doc:`/genie/index`):

.. code-block:: sh

   r1 genie programs/genie/demo-1964-scope.genie --era 1963 --run \
       --data programs/genie/demo-1964-scope.data --scope frames

.. code-block:: sh

   r1 run plot.oct --scope frames --scope-format svg,png

How PLT's coordinates were worked out from the surviving scope programs is open question 23 in :doc:`/isa`.

The console typewriter
======================

A 1967 GENIE run can take lines typed at the console typewriter: ACCEPT reads one line per command, through SPIREL's SAMPLE (\*171).
``--typewriter PATH`` types each line of ``PATH``, then a carriage return.
Without it, when SAMPLE needs a line and standard input is a terminal, ``r1`` says that the typewriter's blue light is on and reads a line there.
With neither, the run stops with ``GENIE: SAMPLE: no typed line for ...``.
SAMPLE edits as the console did: backspace erases the last character, ``?`` the line, and a carriage return or ``;`` ends it.
Each typed line is shown on standard output as ``typed: <line>`` as it is taken, and drawn on the scope.

.. code-block:: sh

   r1 genie prog.genie --run --typewriter answers.txt --scope frames

Operating the front panel
=========================

:command:`r1 panel` is a virtual operator's station: the console of BMO XII across the top and, on the desk below it, the typewriter and portable keyboard, the paper tape reader and punch, the line printer and the magnetic tape units.
It starts a small web server, prints its URL and opens it in your browser:

.. code-block:: sh

   r1 panel programs/tree.oct
   r1 panel --era 1963 --mag-tape 2=systems.r1tape --no-browser

``FILE``, if given, is a listing (``.oct``) that is placed in the reader but not run.
``--era`` and ``--mag-tape`` mean what they mean for ``r1 run``, and writable tapes are saved when you press Ctrl-C or the process is sent SIGTERM (as ``systemd`` or ``docker stop`` do); either way it exits with status 0.
You can also choose a listing from the browser's machine at the reader, and place another behind the one still there.
A listing becomes a tape exactly as ``r1 run`` makes it.

The machine starts switched off.
Flip ON and wait a few seconds for the lamps to settle (BMO says the real machine took about four minutes).
Press the CLEAR switches, then LOAD PAPER TAPE, as an operator would; the tape in the reader loads and runs.
If the reader runs dry in the middle of a read, the machine waits with the low paper tape light on, and goes on when you place more tape.
A stop the real R1 never had (an unimplemented order, say) freezes the lights and puts a note on the desk; RESET or CLEAR recovers.

The toggles for the SL, IL, ML and TL lights are neutral in the middle, and hold a light on (up) or off (down) whatever the program does.
The field control switches (FETCH, SETU, SETS, OPN, AUX) are down for normal running.
Raising one, or leaving it neutral, stops the cycle when that field is primed.
Raising a switch and then lowering it to neutral primes its field, which is how BMO starts a program by hand.
With a field's switch neutral its push button executes the primed field; depressing the switch does too.
Either way the cycle then carries on through the fields whose switches are down and stops at the next primed field whose switch is up or neutral, so with only AUX neutral each press of AUX runs one order, and with every switch neutral each press steps one field.
The crank presses the primed field's button for you: each notch is one press, and a full turn is 60 notches.
Leave one field's switch neutral and the rest down, and a turn runs 60 orders; turn it fast to get near the code of interest, then slowly to step.
It does nothing while the machine runs, with the power off, or when the primed field's switch is not neutral.
Turn it by dragging round the knob, with the mouse wheel, or with the arrow keys (Page Up and Page Down turn it ten notches) when it has focus.
The continue switch is neutral to halt on HTR; up also rings a bell.
The trap switch is down to make traps at once; neutral or up halts at the trap with the trapping light on, and the TRAP button carries on.

The display scope sits on the desk (a tab of its own on a narrow screen): green dots on a round tube of black glass that stay until the ERASE button, or a program's DISPLAY, clears them.
PLT's square of -1 to +1 sits inside the circle, and each dot is a soft spot, so that dots plotted close together run into a line; no source gives the tube's shape or the spot's size, so both are a reconstruction, ``scope-face``.
It keeps the last 50,000 dots; older ones fade.
A machine before 1963 has no scope, and the face says so.
When SPIREL's SAMPLE wants a line (ACCEPT in 1967 GENIE), the blue light by the typewriter's red read-in light comes on.
Type on your own keyboard: letters, digits and the signs go to the typewriter, Backspace erases the last character, ``?`` the line, Enter or ``;`` ends it, and the right arrow types ``→``.
The line shows on the scope as you type, and on the paper in red once it is taken.
While read-in is on, digits go to read-in as before.

1967 GENIE source runs on the panel too, so that ACCEPT reads its keyboard and DISPLAY draws on its scope:

.. code-block:: sh

   r1 panel ask.genie --typewriter typed.txt

The files are compiled as ``r1 genie`` compiles them, and ``--entry``, ``--data`` and ``--typewriter`` mean what they mean for ``r1 genie --run``.
The machine starts switched on and stopped, with SPIREL loaded, CC at its reader (21) and the run tape in the reader: press CONTINUE.
Switching off, or clearing the B registers, loses SPIREL's set-up; start ``r1 panel`` again.
When the run halts, the desk's note names the reconstructed parts it used, as ``r1 genie`` does on standard error; so does the panel on exit.
``--era 1963`` (1964 GENIE) is refused.

The throttle on the desk chooses between full speed and the real machine's.
At real speed an order costs two memory reads and five register accesses of 1 us: a read takes 10 us in the electrostatic memory of the eras before 1966, 2 us in the RCA core memory of 1966 and 1967, and 1 us in the Ampex memory of 1968 and later, which is also the default.
The printer runs at 300 lines a minute; the typewriter, reader and punch at estimated rates.
At the punch, tearing off tape either downloads it or moves it into the reader.

So that a program left running cannot fill the host's memory, the panel keeps the last 10,000 lines of printer and typewriter paper.
The punch holds up to 1,300,000 frames, as much as the reader takes: when it is full the machine stops with a note on the desk; tear off the tape and press CONTINUE.
A magnetic tape holds up to 2,097,152 words and markers, an estimate of a reel; a program that writes past the end stops with a note "end of tape".
A tape mounted with ``--mag-tape`` that is already longer keeps its length as its limit, so it is saved back whole.
What a program punched or wrote just past either limit is kept; only output piled up by pressing CONTINUE again and again past the limit is dropped.
Tearing tape into a reader that cannot take it all leaves the tape on the punch, with a note.

One browser operates at a time and everyone else watches, with every switch and key inert and a note saying who has the machine.
Control is free to take, with a "take control" button, when the operator disconnects or has been idle for ten minutes.

By default the server listens on 127.0.0.1 and a free port.
``--listen HOST:PORT`` (or ``:PORT``) chooses the address, and ``--listen 0.0.0.0:8443`` lets other machines in.
An IPv6 address goes in brackets: ``--listen [::1]:8443``.
To put it on the Internet, serve HTTPS with a certificate you supply, and consider an access key:

.. code-block:: sh

   r1 panel --listen 0.0.0.0:8443 --tls-cert cert.pem --tls-key key.pem --access-key

``--tls-cert`` and ``--tls-key`` go together.
``--access-key`` makes up a random key, puts it in the printed URL (``?key=...``) and refuses requests without it; a cookie remembers it after the first load.
Without it access is open: an emulated R1 can do no harm, and anyone who can reach the port may watch and operate.
Uploads are capped at 4 MiB, the number of connections is limited, and nothing is written to disk except the ``--mag-tape`` files you named.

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

Compiling GENIE
===============

:command:`r1 genie` compiles GENIE, the R1's high-level language, into AP1 and octal, and ``--run`` runs the compiled programs on the emulator.
1967 GENIE, the default, runs under a 1968 SPIREL stand-in on the 24K machine:

.. code-block:: sh

   r1 genie programs/genie/1967-pfit.genie programs/genie/1967-pfit-driver.genie \
       --run --data programs/genie/1967-pfit.data

1964 GENIE needs ``--era 1963``, and runs under the 1964 Genie SPIREL on the 8K machine:

.. code-block:: sh

   r1 genie programs/genie/1964-poly.genie programs/genie/1964-poly-driver.genie \
       --era 1963 --run --data programs/genie/1964-poly.data

It writes ``FILE.ap1`` and ``FILE.oct`` beside each file and prints the line printer's output.
A 1964 program compiled without ``--era 1963`` is read as 1967 GENIE, where some lines mean something else (``-A^B``, for one).
DISPLAY draws its lines on the storage scope (see `The display scope`_), and ACCEPT reads a line typed at the console typewriter (see `The console typewriter`_).
:command:`r1 asm --ap2` assembles AP2, the assembly language of GENIE's embedded lines.
See :doc:`/genie/index` for the language as spelled in ASCII, the runtime stand-ins and the choices made where the manuals are silent.

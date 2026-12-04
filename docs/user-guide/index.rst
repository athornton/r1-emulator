:og:description: Learn how to use r1-emulator.

##########
User guide
##########

Run a transcribed listing with the :command:`r1` command:

.. code-block:: sh

   r1 disasm programs/tree.oct
   r1 run programs/tree.oct --trace

``r1 run`` builds a self-loading paper tape from the listing and boots it with the console LOAD switch, unless ``--start`` gives an octal start address.
See :doc:`/isa` for the machine as emulated and :doc:`/transcribing` for the listing format.

### Other changes

- The 11-27-61 adder test is no longer a known failure. Its −1 half fails at the last step on a machine that follows BMO, because the program does not reset R after SYD there as it does in the +1 half. The test suite now checks that it fails exactly there as typed, and that it runs clean with that one store added.

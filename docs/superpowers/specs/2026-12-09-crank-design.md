# The Crank: design

Short design (small change). 2026-12-09.

## Intent

A rotary knob on the web panel, after the "grind crank" of the real
console (labelled "The Crank" in Dymo tape on the ca. 1970 photograph,
Rice wrc04969). Someone tired of toggling the stepper switch for every
instruction fitted a crank and cam to it, "so that one revolution of the
crank would cycle through sixty instructions"; the operator turned it
fast to get near the code of interest, then stepped one by one (Thornton,
*A Brief History of the Rice Computer*, "Other Peculiarities", note 58:
Martin Graham, 2/19/94; note 57: *The New Hacker's Dictionary*, 2nd ed.,
pp. 212-213). It is for the person at the panel, to debug the way the
R1's operators did.

Goals: turn fast to run ahead, turn slowly to single-step; 60 steps a
turn. Non-goals: a speed control (the throttle is that), the operator's
key and NO KEY lamp (a separate change). Anti-goal: a crank that steps in
a way the field switches and buttons don't, so the two disagree.

## Approaches

- **A. Each notch is one press of the primed field's button (chosen).**
  Reuses `Runner._press_field`; the field switches decide how much a notch
  does. With one field's switch neutral and the rest down (the usual
  stepping set-up) a notch is one whole order, a turn sixty, as the
  source says. With every switch neutral a notch is one field: beyond
  the source, marked INFERRED.
- B. Each notch is always one whole order, ignoring the switches. Needs a
  second stepping path that disagrees with the field stops. Dropped.
- C. The crank sets a run speed. Loses one notch, one step. Dropped.

No source says whether the cam stepped orders or fields, or how it met
the field switches; the user chose A. Recorded as INFERRED in
`docs/isa.md`, to revise if a witness turns up.

## Design

- **Action.** `Crank(notches: int)`, wire form `{"type": "crank",
  "notches": n}`, n from 1 to 60 (one turn) like the other bounded
  fields. The runner applies it as up to n presses of the primed field's
  button, under exactly the button's rule (BMO XII-6: the primed field's
  switch neutral). It stops early once a press leaves the machine anything
  but stopped at a field (an HTR, a trap halt, a reader wait, an emulator
  stop), or if the primed field's switch is not neutral. While the machine
  runs, or with the power off, the crank does nothing, as the buttons.
- **Rate.** A notch takes effect when it arrives. A press that carries on
  through fields switched down runs as any run does (paced at real
  speed), and the runner keeps later notches, at most 60, until the next
  stop. Turning faster gives more notches
  per second; nothing else changes.
- **Control.** A round black knob with an offset handle, beside the field
  buttons, under a Dymo-style "The Crank" label (raised white letters on
  a black strip), with the heart beside it. 60 notches a turn: the knob
  turns 6 degrees per notch. Either direction steps (a cam does not care);
  the knob turns the way it is dragged.
  - Drag round the knob with mouse or touch: one notch per 6 degrees.
  - Mouse wheel: one notch per wheel step.
  - Keyboard, when focused: an arrow key is one notch, Page Up/Down ten.
  - The browser gathers notches and sends at most one `crank` action per
    animation frame, split at 60.
- **Hardware.** On a replica panel the crank is a rotary encoder sending
  the same action, one notch per detent.
- **Docs.** User guide: a paragraph on the crank. `docs/isa.md`: an
  INFERRED item (notch = button press; 60 per turn from Thornton note 58).
  Changelog fragment.
- **Tests.** Runner: n notches with only FETCH neutral run n orders; with
  every switch neutral they run n fields; they stop at an HTR; nothing
  happens while running, with the primed switch up, or with the power
  off. State: `crank` parsing and the 1-60 bound. Panel page: the knob is
  present and wired (as the other controls are tested).

## Left to the builder

The knob's drawing and exact size, the label's look, keyboard focus
styling, and the drag maths, within the above.

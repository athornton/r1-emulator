# Front panel: design

Date: 2026-12-07. Status: approved 2026-12-08.

## Intent

A virtual R1 operator's station: sit at the console, load a tape, flip the
switches and watch the lights, the way the operators (and Joel Cyprus) did.
It is for the pleasure of operating the machine, not a debugger. A physical
replica in the spirit of Oscar Vermeulen's PiDP panels will probably never
be built, but the design keeps that door open: the panel's state lives in
one object that a browser or a GPIO driver can equally read and write.

## Goals

- `r1 panel` starts the emulator and a small web server and opens the
  console in a browser.
- The console follows BMO XII and its Fig. 5 (sources/102726213.txt, PDF
  pages 74-83): SL, IL, ML, TL lights with 3-position toggles; on/off; the
  five clear switches; many-one; feed paper tape; advance printer; reset;
  load paper tape; field control (FETCH SETU SETS OPN AUX: two lights, a
  3-position switch and a push button each); continue light, switch and
  button; four trap lights and the trapping light, switch and button; the
  uncorrectable-memory-error and low-paper-tape lights; U, I + CTR and CC
  displays; the 19-light carriage-position display; the portable keyboard
  (U, I, CC).
- The whole operator's station on a desk below the console: the console
  typewriter (read-in and read-out of registers, BMO XII-1 to XII-2, plus
  program output), the paper-tape reader (choose a `.oct` to place in it),
  the tape punch, the line printer, and the mag-tape units.
- Runs at full speed by default; a throttle slows it to the real machine's
  speed.
- Usable from a browser on another machine, including over the Internet
  (the user intends to make it public).

## Non-goals (this stage)

- The oscilloscope display (Class 6 OP1=7). A later stage, Type 30 in
  spirit.
- The memory display. A later stage: the 8x8 frame of 63 Radechon
  storage tubes (one bit of every word each) plus the monitor CRT, which
  could be "clipped" to any one tube to show its bit pattern (laid out as
  a cross, per Thornton's R1 report, Physical Configuration > Memory).
  Radechons had no viewable face, so this is a visualisation, not a copy of
  something the operators saw. From 1966 eras, core memory instead.
- A GPIO / hardware panel driver. The design must allow one; nobody is
  building it now.
- Circuit-level, asynchronous timing. The throttle uses a simple cost
  model; a finer one could replace it later.
- Multiple operators. One browser operates; others watch.

## Anti-goals

- Slowing the emulator when the panel is idle at its normal settings. With
  every toggle neutral and the field switches down, the machine must run
  at (close to) the speed of `r1 run`.
- A panel that looks like a debugger: no hex, no register-dump tables.
  Octal lamps, labels and switches as on the console.
- Anything a visitor can do that reaches outside the emulated machine:
  no server-side file access beyond the files named on the command line,
  no unbounded memory or connection use.

## Look and layout (decided by the user)

- Style: "period console". Grey-green enamel, amber incandescent lamps,
  bat-handle toggles, white engraved labels. The mockup is
  `.superpowers/brainstorm/*/content/panel-style-v2.html`, option A.
- Lamp brightness is the fraction of time the lamp was lit during each
  display frame, drawn as a glow (the incandescent fade). Plain on/off is
  an acceptable fallback if that proves awkward. A future hardware driver
  would use the same number as a PWM duty cycle.
- Register lights are grouped as listing octal (54-bit words as
  2 5 2 4 5 digits; 15-bit registers as five triads, as BMO describes).
- Layout: "everything on the desk". The console across the top in the
  manual's left (SL IL ML TL) / centre (controls) / right (U, I, CTR, CC,
  carriage) arrangement; below it a desk with the typewriter and portable
  keyboard, the reader, the punch, the line printer (green-bar paper) and
  the mag-tape units. On a small screen: the console with the typewriter
  beneath it and the other devices in a tabbed side drawer. Mockup:
  `station-layout.html`.

## Behaviour

- The machine starts powered off. ON is the on/off switch; BMO says power-up
  took about 4 minutes, so a short (a few seconds) lamp sequence is enough.
  Then CLEAR and LOAD PAPER TAPE as an operator would.
- `r1 panel [FILE] [--era YEAR] [--mag-tape UNIT=PATH[:ro]]...
  [--listen HOST:PORT] [--tls-cert PEM --tls-key PEM] [--access-key]
  [--no-browser]`. FILE, if given, is placed in the
  reader; nothing runs until LOAD PAPER TAPE is pressed. `--era` and
  `--mag-tape` mean what they mean for `r1 run` (mag tapes are written back
  on exit unless read-only).
- `--listen` defaults to `127.0.0.1` and a free port. `--tls-cert` and
  `--tls-key` (both or neither) serve HTTPS with a certificate the user
  supplies (standard-library `ssl`). The server prints its URL.
- Access is open by default: an emulated R1 can do no harm, so anyone who
  can reach the port may watch and operate (the user's decision).
  `--access-key` generates a random key, puts it in the printed URL and
  refuses requests without it (a cookie remembers it after the first load).
- One operator at a time; everyone else watches. The operator is whoever
  last took control; control is free to take when the operator disconnects
  or has been idle for 10 minutes (my call). Watchers see the same panel
  with every input inert: switches, buttons, the typewriter and the
  portable keyboard. A watcher is told plainly that someone else is
  operating the machine and so they cannot give it any input, and is
  offered "take control" once control is free (the user's requirement).
  The server enforces this too: actions from a watcher are refused.
- Public-server limits (my call): uploads held in memory and capped (a
  `.oct` of a full 32K memory is well under 1 MB; cap at a few MB), a cap
  on concurrent connections, and nothing written to disk except the
  `--mag-tape` files named on the command line.
- Default switch positions: toggles neutral; field-control switches down
  (BMO XII-7: the normal state for automatic execution); continue switch
  neutral (halt on HTR, as now); trap switch down (trap transfers made at
  once, which is what the emulator does now).
- Speed: full speed by default; a throttle control (on the desk, not the
  console, since the real machine had none) selects real-machine speed. The
  first cost model: electrostatic memory read about 10 us, write about
  20 us, register access about 1 us, per Thornton's report; core from 1966
  (8K RCA: 2 us cycle; 1967 Ampex: 1 us). The cost model is a separate
  object so a better one can replace it.

- Reader tapes (my call): the operator uploads a `.oct` from the
  browser's machine (the browser may not be on the server), or FILE is
  placed in the reader at start. No server-side file browsing. A `.oct`
  becomes tape exactly as `r1 run` makes it (`self_loading_tape`). The
  reader holds one tape; a new one can be placed behind what is left
  (MT System loads CALL, MAIN, MARK in turn; the adder tests chain two
  tapes).
- Punched tape (my call): "tear off" at the punch either downloads it (as
  raw frames; a `.oct` only when it is one) or moves it into the reader,
  which `reader-test-1964` needs.
- Emulator-only stops (my call): halts the real machine never had
  (unimplemented order, indirect loop, missing memory, no mag tape) stop
  the machine with the lights frozen, and a small note appears on the
  desk, outside the console; RESET or CLEAR then recovers as usual.
- Throttle (my call): an on/off choice between full speed and real speed.
  At real speed the devices also run at their real rates where a source
  gives one (printer 300 lines a minute; others from the manuals, or a
  marked estimate). The waiting happens in one place: the run loop adds
  each order's and each device action's cost to a clock and sleeps to keep
  pace with it.
- Priming mid-cycle (my call, INFERRED): there is only ever one primed
  field. Priming a different field abandons the rest of the cycle in
  progress; registers keep whatever the completed fields left in them, as
  in hardware.

## Emulator changes

- **Reader empty: wait (the user's decision, INFERRED; no surviving
  witness or source says).** A read from an empty reader leaves the order
  waiting and turns on the LOW PAPER TAPE light; placing a tape lets the
  order carry on. `r1 run`, which has no operator, keeps reporting
  "paper tape reader empty" as now.

- **Forced toggles.** Each of SL, IL, ML, TL gets a forced-on and a
  forced-off mask. A bit whose toggle is up or down is held at that value
  whatever the program does (BMO IX-6, XII-3). Applied wherever the lights
  change: `set_lights` (and so `turn_on`/`turn_off`) and the OR path in
  `write` for the light registers. All-neutral (both masks zero) behaves
  exactly as today.
- **Field-by-field execution.** The instruction cycle becomes a resumable
  sequence of fields (FETCH, SETU, SETS, OPN, AUX) with a "primed" field and
  an "executing" field for the lights. A field switch locked up or neutral
  stops the cycle when that field is primed; raising-then-neutral primes a
  field; depressing it or pressing its button executes the primed field.
  Traps, HTR/continue, repeat mode (re-entering at SETU without a fetch),
  LOAD (entering at OPN) and the native stand-ins must leave the cycle in a
  consistent primed state. The existing whole-order `step()` stays as the
  fast path used when all field switches are down; behaviour there must not
  change (the existing test suite guards it).
- **Trap switch.** Neutral halts with the trapping light and the trap-point
  light on; the trap button proceeds. Up behaves like neutral (BMO gives no
  separate meaning; INFERRED). Down is today's behaviour.
- **Continue switch.** Up halts and rings a bell (a sound in the browser).
- **Console typewriter read-in / read-out** of any fast or special register,
  I, and the portable keyboard's U, I, CC, as a console function that writes
  registers directly (BMO XII-1 to XII-3), echoed on the typewriter paper:
  input in red, output in black, mnemonic at the start of the line.
- **Lamp sampling.** The run loop records lamp state every N orders (N chosen
  so the cost is negligible) into on-time counts that the panel turns into
  per-frame brightness.

## Architecture (chosen: one process)

- The emulator runs in a background thread of the `r1 panel` process.
- `PanelState` holds lamp brightnesses and switch positions and is the only
  thing the emulator, the web server and a future hardware driver share.
  Switch changes are applied between orders (or between fields when field
  stepping).
- The web server uses only the standard library: Server-Sent Events push
  lamp and device state to the browser at about 30 frames a second; plain
  POSTs carry switch and key actions back. The page is static HTML, CSS and
  JavaScript shipped in the package. No new runtime dependencies; it must
  run comfortably on a Raspberry Pi.

## Approaches considered

1. One process, `PanelState` in the middle, standard-library server
   (chosen): simplest; a browser elsewhere and a GPIO driver are both just
   consumers of the same state.
2. Separate processes with a socket protocol between an emulator daemon and
   its clients: restartable parts, but a protocol to design and keep stable
   for one person's toy; remote viewing is covered by (1) anyway.
3. Everything in the browser via Pyodide: no server, but no Pi panel and a
   much slower emulator.

## Left to the builder

- Module layout, the exact `PanelState` shape and the event/POST message
  format.
- The sampling interval N and how brightness is smoothed.
- Lamp sequence on power-up; drawing details (SVG vs canvas vs CSS).
- Which "unlabelled engineering" typewriter-select buttons to draw (they
  may be drawn and do nothing).
- Tests: the emulator changes are unit-tested like the rest of the CPU;
  the server gets request-level tests; the page needs only a smoke test.

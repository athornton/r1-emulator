# The two display scopes: design

## Intent

The panel draws one display scope for every era: a round tube that keeps
its dots until erased (reconstructions `scope-face` and `scope-frames`).
The project's final report (CHM 102726204, June 1970) shows that there
were two scopes, and names the second:

- p.3-4: in mid-1963 a D/A converter was built into the computer, and
  "An ordinary laboratory oscilloscope was connected as a display, for
  both plotting and alphanumeric displays. The small screen was a
  handicap for direct viewing. However, a 16 mm motion picture camera was
  mounted on the oscilloscope, with film advance controlled by machine
  command." Displays used "a 512 x 512 dot raster".
- p.12, the contract year October 1967 to September 1968: "An IBM
  Selectric input writer and Tektronix 611 display storage scope were
  added to the system. The display utilizes the computer memory and
  digital to analog converter for writing the 1024 x 1024 dot raster."

The emulator should draw the scope of the machine's era: the lab scope,
round and fading, before 1968, and the Tektronix 611, rectangular and
storing, from 1968 and in the superset.

## Sources

- **CHM 102726204**, *Rice University Computer Project: Final Technical
  Report*, Walter Orvedahl, June 19, 1970 (added to
  `scripts/fetch_sources.sh`).
- **Tektronix 611** (*Service Scope* 47, December 1967, "Storage Display
  Instruments", p.5-6):
  - an 11-inch magnetically deflected bistable storage tube, with a
    "21-cm x 16.3-cm display screen";
  - "non-refreshed displays of alpha-numerics and graphics without
    flicker or fade";
  - "The time required to erase and return to ready-to-write status is
    0.5 seconds";
  - "internal gain calibration adjustments to set the full screen
    deflection voltage within 2% of 1 volt", and "provision for other
    less-sensitive deflection factors".
  - TekWiki (611): "300 by 400 line pairs"; introduced October 1967.
- **The lab scope**: no make or model is named. Tektronix led the market
  from 1956. The T5360 CRT of Tek's X-Y scope, the 536 (1957), is a
  "5-inch, flat-faced" tube with a "minimum useful screen diameter" of
  4½ inches and 10 divisions of 8 mm on each axis (data sheet, 1-15-65):
  an 8 x 8 cm square whose diagonal just fits the useful circle. Its
  phosphors were P1, P2, P7, P11 and P16.
- **P11**: a blue phosphor (ZnS:Ag) for visual and photographic use
  (HP Application Note 25). CRT phosphor tables give a short to medium
  short persistence, with a fast initial decay and a long low tail: 1%
  at about 50 ms.

## Decided by the user (2026-12-27)

These are binding, and the planner's calls start at 146.

1. **The panel's scope from 1968, and in the superset, is a Tektronix
   611.** PLT's square fits the screen's height (16.3 cm), centred, with
   the sides of the 21 cm screen dark (the X gain set down, as the 611
   allows, so that plots stay square).
2. **The 1963 scope is round, with P11 fading**, in eras 1963 and 1966,
   before the 611 came.
3. **The 1963 scope shows a faint 10 x 10 graticule** over PLT's square,
   marked as ours.
4. Add CHM 102726204 to the sources.

## What changes

- `EraRules.storage_scope`: True from 1968 and in the superset. The 611
  year is a constant in `era.py` with its source.
- `Scope` records the step at which each point was plotted, so that the
  lab scope's fading follows machine time.
- The panel:
  - the 611: a 21 x 16.3 face, the square inscribed in its height; green
    stored dots of even brightness, sized from the 611's 300 stored line
    pairs (a core 1/600 of the height); a faint glow over the whole
    screen; ERASE flashes the screen and clears it over 0.5 s.
  - the lab scope: the round face as now, with a faint graticule and no
    ERASE button. Each dot is drawn at brightness exp(−age/τ), τ = 21.7 ms
    (1% at 50 ms), in P11's blue, where age is measured on a fade clock:
    machine time while the machine runs, wall time while it is stopped.
    Dots plotted again add up to full brightness.
- The film's pictures (`r1 run --scope`) stay as they are: the square,
  green dots on black. The camera integrated every point between ADVs on
  either scope.
- Reconstructions: `scope-face` is rewritten for the two tubes with the
  report's evidence, `scope-frames` cites it, and a new
  `scope-phosphor` records the P11 model and the 611's look.

## Non-goals

- PLT's cost in time (the 611 took 20 µs to write a dot). The timing model
  charges every order the same.
- The dark-trace storage tube of p.4, which was a lab experiment, not the
  console display.
- Changing the film's pictures.

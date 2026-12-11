# In memoriam: design

2026-12-11.

## Intent

The web panel will be dedicated to Joel Cyprus and will acknowledge the
people who built the R1. Cyprus was the faculty advisor on the user's 1994
history of the machine (`docs/history/r1rpt/`). He gave the work a great
deal of his time and declined coauthorship. The machine is nothing without
the people who built it. The tone is restrained: an acknowledgement, not a
shrine. Anti-goal: anything that feels mawkish to a visitor who came for
the machine, or that gets between an operator and the controls.

Goals:

- A dedication splash, shown once per browser.
- An "In memoriam" link that replays the splash and then opens a page about
  the people.
- Both work offline, from the installed package.

Non-goals:

- Biographies.
- Any server-side state.
- Any edit to the paper's HTML.

## What the user sees

**The splash.**

- It shows one photo of Joel Cyprus, chosen at random, and the words
  "Dedicated to Joel Cyprus. May his memory be a blessing." Nothing else,
  apart from a one-line photo credit in small type.
- It appears the first time a browser opens the panel.
- It sits below the centre-top power unit (`data-press="power"` and its
  ON/OFF lamps). The power switch stays visible and clickable. The rest of
  the panel is dimmed behind the splash.
- It fades out:
  - **As power comes up.** The lamp check takes about 2 s
    (`POWER_ON_SECONDS`), and the fade runs across it.
  - **On a click or Escape.**
  - **After about 8 s,** if the machine was already on when the page loaded.
    A watcher may never see power come up, and the operator of a running
    machine has nothing to switch on.

  If the machine is off and nobody powers it on or dismisses the splash, it
  stays.
- Keystrokes don't reach the typewriter while the splash is up, except
  Escape, which dismisses it.

**The "In memoriam" link.**

- A small, quiet text link at the bottom of the panel, in its existing
  engraved-label style. It is always there, for operators and watchers.
- Clicking it replays the splash with a random photo different from the one
  last shown.
- The splash fades after about 4 s, or on a click or Escape. The people page
  then opens.

**The people page.**

- An overlay inside the panel page, scrolling, with a Close control. Escape
  also closes it. The machine keeps running underneath, and the operator
  keeps control.
- Contents, in order:
  1. A heading, then Joel Cyprus: one plain, factual line about his role in
     the project, written like everyone else's. Directly after that line
     comes a paragraph the user will write. Until then a placeholder reads,
     in effect, "Adam Thornton will write this paragraph." No length is
     fixed because the page scrolls; 100–250 words reads well.
  2. The four photos of Joel, each with a short caption, date and credit.
  3. One dry, factual line each for the people central to the project, drawn
     from the paper. At least: Zevi Salsburg, John Kilpatrick and Larry
     Biedenharn (who started it), Martin Graham, John Iliffe, Sigsby Rusk,
     Dwayne Chesnut and Jane Griffin Jodeit. Add others the paper shows to
     be central, such as the programmers named alongside Jodeit. Claude
     drafts the lines and the user corrects them. Each line rests on the
     paper, so nothing is invented.
  4. The October 23, 1959 group photo, captioned as in the paper ("Some of
     the major figures in the Rice Computer Project, October 23, 1959.
     Photograph courtesy of Sigsby Rusk.").
  5. A link to the paper. The package doesn't ship the docs, so this points
     to the copy CHM hosts:
     https://softwarepreservation.computerhistory.org/Rice_Computer_Project/Thornton/r1rpt_ToC.html
     The panel works offline; only this link needs a network connection.

## The photos

| File role | Rice id | What | Rights and credit |
|---|---|---|---|
| splash/people | wrc03596 | 1996, holding a Bryant disc platter (user's favourite) | Rice, CC BY 3.0 |
| splash/people | wrc05885 | 1996, beside an R1 logic chassis | Rice, CC BY 3.0 |
| splash/people | wrc05897 | 1985, colour, at a chalkboard | Rice, CC BY 3.0 |
| splash/people, paper | wrc05887 | on the machine-room floor wiring (paper: "Arithmetic Unit, July 29, 1960") | copyright holder unknown; photo courtesy of Sigsby Rusk, scan courtesy of the Woodson Research Center |
| people, paper | (paper's `r1folksg.jpg`) | group, October 23, 1959 | courtesy of Sigsby Rusk |

- **Sources.**
  - The user's downloads in `~/Downloads/cyprus/`.
  - wrc05887 already exists, processed, as `docs/history/r1rpt/cyprus.jpg`.
  - The group photo is `docs/history/r1rpt/r1folksg.jpg`.
- **Preparation.**
  - Crop off the white print borders on wrc05885 and wrc03596.
  - Keep 05897 in colour. Keep the others as they are, greyscale.
  - Save as JPEG at about 1000 px on the long side. wrc03596 is only 750 px
    wide; a sharper copy from Rice's zoom viewer is welcome but optional.
- **Credit wording.** Take each item's exact attribution from its Rice
  detail page; the pages are saved under the session scratchpad
  `rice/wrc*.html`, or fetch them again. Each credit names the Woodson
  Research Center, Rice University and the item id, and CC BY 3.0 where it
  applies.

**One copy of each file (the user's requirement).**

- The full-size `cyprus.jpg` and `r1folksg.jpg` move out of
  `docs/history/r1rpt/` into the panel's package data. They are deleted
  from `docs/history/r1rpt/`.
- **The paper's HTML is not edited.** Its links stay `href="cyprus.jpg"`
  and `href="r1folksg.jpg"`. Instead, the docs build copies the two files
  from the package into `r1rpt/` in the built site. This is a small
  `conf.py` hook, for example on `build-finished`, with one named list of
  shared files. (Claude's call: it keeps the paper untouched, and
  `html_extra_path` can't target a subdirectory.)
- The paper's small `*_inline.jpg` thumbnails stay where they are. They are
  separate, smaller derivatives.
- `docs/history/r1rpt/README.md` lists the changes made to the paper. Add
  two to it:
  - the Woodson scan of the floor photo (from PR #15, not yet recorded);
  - that the two full-size photos now come from the panel package at
    build time.
- Only PNG sources live in `~/Downloads`. Commit JPEGs only.

## How it is built (decided)

- **Approach:** overlays inside the existing `panel/static/index.html`, in
  the same plain HTML, CSS and JavaScript as the rest of the panel. No
  framework and no new dependencies.
  - Rejected: a separate HTML page. It would disconnect the panel or open a
    second tab.
  - Rejected: anything server-side. This is purely per-browser.
- **"Seen" state:** a `localStorage` key. If storage is unavailable, show
  the splash on each load. That fails toward showing it.
- **Power-up:** detected from the snapshot the page already receives, when
  power goes from off to on.
- **Motion:** honour `prefers-reduced-motion`, cutting rather than fading.
- **Serving:** the static route must serve `.jpg` as `image/jpeg` (add it to
  `_TYPES`). It currently serves only names listed in `static/` itself; a
  subdirectory for the photos is fine if the route is extended safely,
  still matching listed names only.
- **Packaging:** setuptools-scm already ships git-tracked files under the
  package, so committed photos are installed.

## Tests

Following `tests/panel_page_test.py` and `tests/panel_server_test.py`:

- Every photo the page refers to exists in the package.
- The server serves a photo with `image/jpeg`.
- The dedication text is present.
- Every image the paper links to (`href` and `src` in `r1rpt*.html`)
  either is in `docs/history/r1rpt/` or is one of the shared files on the
  `conf.py` list, and each listed file exists in the package. Linkcheck
  ignores `r1rpt/` and `history/**` is excluded from Sphinx, so a test has
  to do this check. Keep the ignore as it is.
- After `nox -s docs`, check by hand that `r1rpt/cyprus.jpg` and
  `r1rpt/r1folksg.jpg` exist in the built site.

The look and the timings are checked by eye in a browser, at a laptop
size and a narrow one.

## Smaller calls (Claude's)

- **Keyboard.** While either overlay is open, keystrokes go to the overlay
  and not to the typewriter or the crank. The power switch is driven by
  the mouse, as it is today; keyboard access to it is not added.
- **Photo rotation.** The last photo shown is stored in `localStorage` too,
  so a replay after a reload still picks a different one.
- **The splash's photo pool.** All four photos are in it, wrc05887
  included, with its credit line. The user chose all four.
- **The people.** The list includes the programmers the paper names with
  Jodeit: Jo Kathryn Mann and Mary Shaw. There is no cap; the paper
  decides who is central. The drafted lines are flagged in the PR
  description for the user to correct before merging.

## Left to the builder

- Exact sizes and placement within the rules above.
- Fade durations.
- The link's exact position and the overlay's styling, matching the panel's
  existing look.
- The file layout for the photos.
- The order of the builders' lines, which defaults to the paper's.

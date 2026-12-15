// The dedication to Joel Cyprus: a quiet splash over the panel, shown the
// first time a browser opens it and again on request. It leaves the power
// unit uncovered, so the machine can be switched on while it is up.
//
// panel.js hands each state snapshot to onSnapshot() and stands its
// keyboard handlers down while isOpen().
(() => {
  "use strict";

  const IDLE_MS = 8000;   // fade after this, if the machine was on at load
  const FADE_MS = 2000;   // matches POWER_ON_SECONDS on the server
  const REPLAY_MS = 4000; // a replayed splash is shorter

  const SEEN = "r1.memoriam.seen";
  const LAST = "r1.memoriam.last";
  const GAP = 14;         // px between the power unit and the splash
  const MIN_ROOM = 160;   // px the card needs below the unit to be legible

  const ROOM = "Woodson Research Center, Rice University";
  const PHOTOS = [
    {
      file: "cyprus-platter.jpg",
      caption: "1996, with a Bryant disc platter.",
      alt: "Joel Cyprus holding a huge disc platter from the R1's Bryant bulk memory, 1996",
      credit: `${ROOM} (wrc03596), CC BY 3.0`,
    },
    {
      file: "cyprus-chassis.jpg",
      caption: "1996, beside a chassis from the R1\u2019s Arithmetic Unit.",
      alt: "Joel Cyprus beside the R1, showing a rack of its disassembled Arithmetic Unit, 1996",
      credit: `${ROOM} (wrc05885), CC BY 3.0`,
    },
    {
      file: "cyprus-chalkboard.jpg",
      caption: "1985, teaching.",
      alt: "Joel Cyprus in a dark suit, writing formulas on a blackboard, 1985",
      credit: `${ROOM} (wrc05897), CC BY 3.0`,
    },
    {
      file: "cyprus.jpg",
      caption: "At work on the Arithmetic Unit, July 29, 1960.",
      alt: "Joel Cyprus lying on the machine-room floor, wiring an R1 rack",
      credit: "Photograph courtesy of Sigsby Rusk; scan courtesy of the " +
        "Woodson Research Center, Rice University (wrc05887).",
    },
  ];

  const store = {
    get(key) {
      try { return localStorage.getItem(key); } catch { return null; }
    },
    set(key, value) {
      try { localStorage.setItem(key, value); } catch { /* not kept; fine */ }
    },
  };

  const splash = document.getElementById("memoriam");
  const photo = document.getElementById("memoriam-photo");
  const credit = document.getElementById("memoriam-credit");
  photo.addEventListener("load", () => { if (open || fading) place(); });
  const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

  let open = false;       // true while the splash is up, before its fade
  let peopleShown = false;
  let mode = null;        // "first" or "replay"
  let then = null;        // replay's callback
  let timer = null;
  let fading = false;
  let lastShown = null;   // last photo shown, for when storage is unavailable
  let power = null;       // power at the previous snapshot

  const powerUnit = () =>
    document.querySelector('[data-press="power"]').closest(".unit");

  // Put the splash below the power unit, and dim everything but that unit.
  // The card shrinks to the room below the unit (panel.css caps its height
  // by --top), so it never covers the power switch. Scrolled out of view, or
  // with too little room below it to show the card, the unit is not
  // protected: centre the card instead.
  function place() {
    const r = powerUnit().getBoundingClientRect();
    const w = innerWidth, h = innerHeight;
    const l = Math.max(0, r.left), t = Math.max(0, r.top);
    const rt = Math.min(w, r.right), b = Math.min(h, r.bottom);
    const visible = r.bottom >= GAP && r.top < h && rt > l && b > t;
    let top = r.bottom + GAP;
    if (!visible || h - top < MIN_ROOM) {
      // Measure the card standing at the top, where it may be tallest.
      splash.style.setProperty("--top", `${GAP}px`);
      const card = splash.querySelector(".memoriam-card");
      top = Math.max(GAP, (h - (card ? card.offsetHeight : 0)) / 2);
    }
    splash.style.setProperty("--top", `${top}px`);
    splash.style.setProperty(
      "--hole",
      visible
        ? `polygon(evenodd, 0 0, ${w}px 0, ${w}px ${h}px, 0 ${h}px, 0 0, ` +
          `${l}px ${t}px, ${l}px ${b}px, ${rt}px ${b}px, ${rt}px ${t}px, ${l}px ${t}px)`
        : "none",
    );
  }

  function pick() {
    const last = store.get(LAST) || lastShown;
    const fresh = PHOTOS.filter((p) => p.file !== last);
    const from = mode === "replay" && fresh.length ? fresh : PHOTOS;
    return from[Math.floor(Math.random() * from.length)];
  }

  function show(kind, after) {
    mode = kind;
    then = after || null;
    const p = pick();
    photo.src = `/static/${p.file}`;
    photo.alt = p.alt;
    credit.textContent = p.credit;
    store.set(SEEN, "1");
    store.set(LAST, p.file);
    lastShown = p.file;
    const inside = document.activeElement;
    if (inside && inside.closest && inside.closest("main")) inside.blur();
    clearTimeout(timer);
    fading = false;
    open = true;
    splash.classList.remove("fading");
    splash.style.removeProperty("--fade");
    splash.hidden = false;   // visible first, so place() can measure the card
    place();
    if (kind === "replay") timer = setTimeout(dismiss, REPLAY_MS);
  }

  // Fade out over `ms` (cut, under reduced motion), then hide, then call back.
  function dismiss(ms = FADE_MS) {
    if (!open) return;
    open = false;
    clearTimeout(timer);
    const done = () => {
      splash.hidden = true;
      splash.classList.remove("fading");
      fading = false;
      const next = then;
      then = null;
      mode = null;
      if (next) next();
    };
    if (reduced() || ms <= 0) { done(); return; }
    fading = true;
    splash.style.setProperty("--fade", `${ms}ms`);
    splash.classList.add("fading");
    timer = setTimeout(done, ms);
  }

  function onSnapshot(s) {
    const was = power;
    power = !!s.power;
    // panel.js has built the console by now, so the power unit is where it
    // will stay (it was not yet, when the splash first went up).
    if (open || fading) place();
    if (!open || mode !== "first") return;
    if (was === null) {
      // First look at the machine: if it is already running, nobody need
      // switch it on, so give the splash a short while and then let go.
      if (power) timer = setTimeout(dismiss, IDLE_MS);
    } else if (power && !was) {
      dismiss(FADE_MS);
    }
  }

  // Replay the splash, then call `after`. A splash already up or fading is
  // dropped without calling its callback; the new one starts afresh.
  function replay(after) {
    clearTimeout(timer);
    then = null;
    open = false;
    fading = false;
    splash.hidden = true;
    show("replay", after);
  }

  // The people page: the people overlay, scrolling inside itself.
  const people = document.getElementById("people");
  const closeBtn = document.getElementById("people-close");
  const link = document.getElementById("memoriam-link");

  const figure = (src, alt, caption, credit) => {
    const fig = document.createElement("figure");
    fig.className = "people-fig";
    const img = document.createElement("img");
    img.src = src;
    img.alt = alt;
    img.loading = "lazy";
    const cap = document.createElement("figcaption");
    cap.textContent = credit ? `${caption} ${credit}` : caption;
    fig.append(img, cap);
    return fig;
  };
  document.getElementById("people-photos").append(
    ...PHOTOS.map((p) => figure(`/static/${p.file}`, p.alt, p.caption, p.credit)),
  );

  // The rest of the page is inert while the dialog is up.
  const behind = () => [
    document.querySelector("main.station"), document.getElementById("banner"),
  ].filter(Boolean);

  function openPeople() {
    peopleShown = true;
    behind().forEach((el) => { el.inert = true; });
    people.hidden = false;
    people.scrollTop = 0;
    closeBtn.focus();
  }

  function closePeople() {
    if (!peopleShown) return;
    peopleShown = false;
    people.hidden = true;
    behind().forEach((el) => { el.inert = false; });
    link.focus();
  }

  closeBtn.addEventListener("click", closePeople);
  // A click in the margin beside the page, not on it, closes it too.
  people.addEventListener("click", (ev) => {
    if (ev.target === people) closePeople();
  });
  link.addEventListener("click", (ev) => {
    ev.preventDefault();
    replay(openPeople);
  });

  // True while any overlay is up, fading included: panel.js takes no keys.
  const isOpen = () => open || fading || peopleShown;

  // A click anywhere on the page dismisses the splash, except on the power
  // unit, whose own click is the switch (the lamps then bring it down).
  // A click with no pointer behind it (detail 0) comes from the keyboard or
  // a screen reader: on the splash itself it dismisses it, but on a panel
  // control behind the splash it does nothing.
  document.addEventListener("click", (ev) => {
    if (!open || powerUnit().contains(ev.target)) return;
    if (ev.detail === 0 && !splash.contains(ev.target)) {
      ev.preventDefault();
      ev.stopPropagation();
      return;
    }
    dismiss(mode === "replay" ? FADE_MS / 2 : FADE_MS);
  }, true);

  document.addEventListener("keydown", (ev) => {
    if (peopleShown && ev.key === "Escape") {
      ev.preventDefault();
      closePeople();
    } else if (open && ev.key === "Escape") {
      ev.preventDefault();
      dismiss(FADE_MS / 2);
    }
  });

  addEventListener("resize", () => { if (open || fading) place(); });
  addEventListener("scroll", () => { if (open || fading) place(); }, true);

  window.R1Memoriam = { onSnapshot, isOpen, replay, IDLE_MS, FADE_MS, REPLAY_MS };

  if (!store.get(SEEN)) show("first");
})();

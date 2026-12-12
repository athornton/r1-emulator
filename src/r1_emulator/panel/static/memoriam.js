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

  const ROOM = "Woodson Research Center, Rice University";
  const PHOTOS = [
    {
      file: "cyprus-platter.jpg",
      alt: "Joel Cyprus holding a huge disc platter from the R1's Bryant bulk memory, 1996",
      credit: `${ROOM} (wrc03596), CC BY 3.0`,
    },
    {
      file: "cyprus-chassis.jpg",
      alt: "Joel Cyprus beside the R1, showing a rack of its disassembled Arithmetic Unit, 1996",
      credit: `${ROOM} (wrc05885), CC BY 3.0`,
    },
    {
      file: "cyprus-chalkboard.jpg",
      alt: "Joel Cyprus in a dark suit, writing formulas on a blackboard, 1985",
      credit: `${ROOM} (wrc05897), CC BY 3.0`,
    },
    {
      file: "cyprus.jpg",
      alt: "Joel Cyprus lying on the floor between two banks of the R1's control section, wiring a rack",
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
  const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

  let open = false;       // true from show until the fade starts
  let mode = null;        // "first" or "replay"
  let then = null;        // replay's callback
  let timer = null;
  let fading = false;
  let power = null;       // power at the previous snapshot

  const powerUnit = () =>
    document.querySelector('[data-press="power"]').closest(".unit");

  // Put the splash below the power unit, and dim everything but that unit.
  function place() {
    const r = powerUnit().getBoundingClientRect();
    const w = innerWidth, h = innerHeight;
    const l = Math.max(0, r.left), t = Math.max(0, r.top);
    const rt = Math.min(w, r.right), b = Math.min(h, r.bottom);
    splash.style.setProperty("--top", `${Math.min(r.bottom + GAP, h - 80)}px`);
    splash.style.setProperty(
      "--hole",
      `polygon(evenodd, 0 0, ${w}px 0, ${w}px ${h}px, 0 ${h}px, 0 0, ` +
      `${l}px ${t}px, ${l}px ${b}px, ${rt}px ${b}px, ${rt}px ${t}px, ${l}px ${t}px)`,
    );
  }

  function pick() {
    const last = store.get(LAST);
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
    clearTimeout(timer);
    fading = false;
    open = true;
    splash.classList.remove("fading");
    splash.style.removeProperty("--fade");
    place();
    splash.hidden = false;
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
    if (was === null && open) place();
    if (!open || mode !== "first") return;
    if (was === null) {
      // First look at the machine: if it is already running, nobody need
      // switch it on, so give the splash a short while and then let go.
      if (power) timer = setTimeout(dismiss, IDLE_MS);
    } else if (power && !was) {
      dismiss(FADE_MS);
    }
  }

  function replay(after) {
    if (open) dismiss(0);
    show("replay", after);
  }

  const isOpen = () => open;

  // A click anywhere on the page dismisses the splash, except on the power
  // unit, whose own click is the switch (the lamps then bring it down).
  document.addEventListener("click", (ev) => {
    if (!open || powerUnit().contains(ev.target)) return;
    dismiss(mode === "replay" ? FADE_MS / 2 : FADE_MS);
  }, true);

  document.addEventListener("keydown", (ev) => {
    if (open && ev.key === "Escape") {
      ev.preventDefault();
      dismiss(FADE_MS / 2);
    }
  });

  addEventListener("resize", () => { if (open || fading) place(); });
  addEventListener("scroll", () => { if (open || fading) place(); }, true);

  window.R1Memoriam = { onSnapshot, isOpen, replay, IDLE_MS, FADE_MS, REPLAY_MS };

  if (!store.get(SEEN)) show("first");
})();

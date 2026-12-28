// The R1 operator's station in the browser.
//
// The server streams the panel's state (`state` events: the runner's
// snapshot plus "you" and "control_free"); every control here POSTs an
// action to /action, whose vocabulary is `parse_action` in state.py.  The
// page keeps nothing of its own: switches are drawn from the snapshot.
"use strict";

(() => {
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
  const el = (tag, cls) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    return e;
  };

  // BMO XII-4: the memory clear switch must be held about a second.  A
  // shorter press does nothing, as on the real switch.
  const MEMORY_CLEAR_MS = 1000;
  const HELD_MS_LIMIT = 60000; // the server refuses a longer hold
  // A switch the operator has just moved keeps its new position this long
  // while the server catches up.
  const SETTLE_MS = 400;

  const WATCHING_TEXT =
    "Someone else is operating this R1, so you can watch but not give it any input.";
  const FREE_TEXT = "Nobody is operating this R1.";

  let snap = null; // the latest snapshot
  let operator = false;
  let lastBell = null;

  // ---------------------------------------------------------- building

  const lamps = {}; // lamp group name -> [{glow, v}], light #1 first

  function buildLamps() {
    for (const box of $$("[data-lamps]")) {
      const list = [];
      for (const n of box.dataset.groups.split(",").map(Number)) {
        const grp = el("span", "grp");
        for (let k = 0; k < n; k++) {
          const lamp = el("i", "lamp");
          const glow = el("b");
          lamp.append(glow);
          grp.append(lamp);
          list.push({ glow, v: -1 });
        }
        box.append(grp);
      }
      lamps[box.dataset.lamps] = list;
    }
  }

  function buildToggles() {
    // Fifteen toggles under each light register, in five triads.
    for (const row of $$("[data-toggles]")) {
      for (let g = 0; g < 5; g++) {
        const grp = el("span", "grp");
        for (let k = 1; k <= 3; k++) {
          const t = el("span", "tog");
          t.dataset.switch = "toggle";
          t.dataset.reg = row.dataset.toggles;
          t.dataset.light = String(3 * g + k);
          t.append(el("i"));
          grp.append(t);
        }
        row.append(grp);
      }
    }
    for (const t of $$(".tog:not([data-pos])")) t.dataset.pos = "neutral";
  }

  function buildRegisterButtons() {
    // The typewriter's white register buttons; "-" is an unlabelled
    // engineering button, drawn but connected to nothing.
    for (const box of $$("[data-regs]")) {
      for (const reg of box.dataset.regs.split(" ")) {
        const cell = el("span", "regbtn");
        const pb = el("span", "pb");
        const name = el("span", "engraved");
        if (reg !== "-") {
          pb.dataset.press = "select";
          pb.dataset.reg = reg;
          name.textContent = reg;
        } else {
          pb.dataset.press = "none";
        }
        cell.append(pb, name);
        box.append(cell);
      }
    }
  }

  // ---------------------------------------------------------- actions

  // Each control names its action in data-switch, data-press or data-hold.
  const SWITCHES = {
    toggle: (t, pos) => ({
      type: "toggle", reg: t.dataset.reg, light: Number(t.dataset.light), pos,
    }),
    field_switch: (t, pos) => ({ type: "field_switch", field: t.dataset.field, pos }),
    continue_switch: (t, pos) => ({ type: "continue_switch", pos }),
    trap_switch: (t, pos) => ({ type: "trap_switch", pos }),
    many_one: (t, pos) => ({ type: "many_one", pos }),
  };
  const PRESSES = {
    power: () => ({ type: "power" }),
    field_button: (t) => ({ type: "field_button", field: t.dataset.field }),
    continue_button: () => ({ type: "continue_button" }),
    trap_button: () => ({ type: "trap_button" }),
    reset: () => ({ type: "reset" }),
    load: () => ({ type: "load" }),
    advance_printer: () => ({ type: "advance_printer" }),
    read_in: () => ({ type: "read_in" }),
    read_out: () => ({ type: "read_out" }),
    select: (t) => ({ type: "select", reg: t.dataset.reg }),
    keyboard: (t) => ({ type: "keyboard", reg: t.dataset.reg }),
    throttle: () => ({ type: "throttle", real: !(snap && snap.real_speed) }),
    erase_scope: () => ({ type: "erase_scope" }),
    none: () => null,
  };
  // Sent on release, with how long the switch was held.
  const HOLDS = {
    clear: (t, ms) =>
      t.dataset.group === "MEMORY" && ms < MEMORY_CLEAR_MS
        ? null
        : { type: "clear", group: t.dataset.group, held_ms: ms },
    feed_tape: (t, ms) => ({ type: "feed_tape", held_ms: ms }),
  };
  const keyAction = (digit) => ({ type: "key", digit });
  const crankAction = (notches) => ({ type: "crank", notches });

  // Actions go one at a time, so typed digits arrive in order.
  let queue = Promise.resolve();

  function post(path, body, json) {
    const headers = json ? { "Content-Type": "application/json" } : {};
    return fetch(path, { method: "POST", headers, body });
  }

  function send(action) {
    if (!operator || !action) return queue;
    queue = queue
      .then(() => post("/action", JSON.stringify(action), true))
      .then(async (r) => {
        if (!r.ok && r.status !== 403) {
          console.warn("The R1 refused", action, (await r.text()).trim());
        }
      })
      .catch(() => {}); // the event stream shows a lost connection
    return queue;
  }

  // ---------------------------------------------------------- pointer

  // Hold a control down until the pointer lets go; `released` gets the
  // milliseconds it was held.
  function engage(t, ev, released) {
    if (t.setPointerCapture) t.setPointerCapture(ev.pointerId);
    t.classList.add("pressed");
    const spring = t.classList.contains("spring");
    if (spring) t.dataset.pos = "down";
    const t0 = performance.now();
    const end = () => {
      t.removeEventListener("pointerup", end);
      t.removeEventListener("pointercancel", end);
      t.classList.remove("pressed");
      if (spring) t.dataset.pos = "neutral";
      if (released) released(Math.round(performance.now() - t0));
    };
    t.addEventListener("pointerup", end);
    t.addEventListener("pointercancel", end);
  }

  function flash(t) {
    if (!t) return;
    t.classList.add("pressed");
    setTimeout(() => t.classList.remove("pressed"), 110);
  }

  document.addEventListener("pointerdown", (ev) => {
    wakeAudio();
    if (!operator || ev.button !== 0) return;
    const t = ev.target.closest("[data-switch], [data-press], [data-hold], [data-digit]");
    if (!t) return;
    ev.preventDefault();
    const d = t.dataset;
    if (d.switch) {
      // Top of the toggle: up; middle band: neutral; bottom: down.
      const r = t.getBoundingClientRect();
      const y = (ev.clientY - r.top) / r.height;
      const pos = y < 0.36 ? "up" : y > 0.64 ? "down" : "neutral";
      t.dataset.pos = pos;
      t.settle = performance.now() + SETTLE_MS;
      send(SWITCHES[d.switch](t, pos));
    } else if (d.press) {
      engage(t, ev);
      if (d.press === "read_in" || d.press === "keyboard" || d.press === "read_out") {
        readInPressed = d.press !== "read_out";
        readInPressedUntil = performance.now() + SETTLE_MS;
      }
      if (t.id === "throttle") {
        t.dataset.pos = snap && snap.real_speed ? "down" : "up";
        t.settle = performance.now() + SETTLE_MS;
      }
      send(PRESSES[d.press](t));
    } else if (d.hold) {
      engage(t, ev, (ms) =>
        send(HOLDS[d.hold](t, Math.min(ms, HELD_MS_LIMIT))));
    } else {
      engage(t, ev);
      send(keyAction(Number(d.digit)));
    }
  });

  // ---------------------------------------------------------- crank

  // The hand crank: a cam on the stepping switch, 60 notches to the turn
  // (Thornton, note 58). Notches gather here and go at most once a frame.
  const CRANK_NOTCHES = 60;
  const CRANK_DEGREES = 360 / CRANK_NOTCHES;
  const crank = $("[data-crank]");
  let crankOwed = 0;
  let crankFrame = 0;
  let crankAngle = 0;

  function crankTurn(dir, notches) {
    if (!operator || !notches) return;
    crankAngle += dir * notches * CRANK_DEGREES;
    crank.style.setProperty("--turn", crankAngle);
    crank.setAttribute("aria-valuenow", String(((crankAngle % 360) + 360) % 360));
    crankOwed += notches;
    if (!crankFrame) {
      crankFrame = requestAnimationFrame(() => {
        crankFrame = 0;
        while (crankOwed > 0) {
          const n = Math.min(crankOwed, CRANK_NOTCHES);
          crankOwed -= n;
          send(crankAction(n));
        }
      });
    }
  }

  if (crank) {
    // Drag round the knob: one notch for each 6 degrees, either way.
    let last = null;
    let carry = 0;
    // Near the centre the angle swings wildly: ignore moves there.
    const nearCentre = (ev) => {
      const r = crank.getBoundingClientRect();
      return Math.hypot(ev.clientX - (r.left + r.width / 2),
                        ev.clientY - (r.top + r.height / 2))
        < 0.25 * Math.min(r.width, r.height) / 2;
    };
    const angleOf = (ev) => {
      const r = crank.getBoundingClientRect();
      return Math.atan2(ev.clientY - (r.top + r.height / 2),
                        ev.clientX - (r.left + r.width / 2)) * 180 / Math.PI;
    };
    crank.addEventListener("pointerdown", (ev) => {
      wakeAudio();
      if (!operator || ev.button !== 0) return;
      ev.preventDefault();
      crank.setPointerCapture(ev.pointerId);
      crank.focus();
      last = angleOf(ev);
      carry = 0;
    });
    crank.addEventListener("pointermove", (ev) => {
      if (last === null) return;
      if (nearCentre(ev)) {
        last = undefined;  // take a fresh reference on leaving the centre
        return;
      }
      const now = angleOf(ev);
      if (last === undefined) {
        last = now;
        return;
      }
      let step = now - last;
      if (step > 180) step -= 360;
      if (step < -180) step += 360;
      last = now;
      carry += step;
      const notches = Math.floor(Math.abs(carry) / CRANK_DEGREES);
      if (!notches) return;
      const dir = Math.sign(carry);
      carry -= dir * notches * CRANK_DEGREES;
      crankTurn(dir, notches);
    });
    const letGo = () => { last = null; };
    crank.addEventListener("pointerup", letGo);
    crank.addEventListener("pointercancel", letGo);
    crank.addEventListener("wheel", (ev) => {
      if (!operator) return;
      ev.preventDefault();
      if (ev.deltaY) crankTurn(Math.sign(ev.deltaY), 1);
    }, { passive: false });
    const KEY_NOTCHES = {
      ArrowUp: 1, ArrowRight: 1, ArrowDown: -1, ArrowLeft: -1,
      PageUp: 10, PageDown: -10,
    };
    crank.addEventListener("keydown", (ev) => {
      const k = KEY_NOTCHES[ev.key];
      if (window.R1Memoriam?.isOpen()) return;
      if (!operator || !k || ev.ctrlKey || ev.metaKey || ev.altKey) return;
      ev.preventDefault();
      crankTurn(Math.sign(k), Math.abs(k));
    });
  }

  // ---------------------------------------------------------- keyboard

  // Read-in as last shown, or as just pressed here (the lamp follows a
  // frame or two later, and a quick typist should not lose a digit).
  let readInPressed = null;
  let readInPressedUntil = 0;
  const readInLit = () =>
    performance.now() < readInPressedUntil
      ? readInPressed
      : !!snap && snap.lamps.read_in[0] > 0.5;

  // The blue light: SAMPLE is ready for a line.  Keys go to it while the
  // latest snapshot has the light on, or one had it on a moment ago:
  // between two keys of a line SAMPLE runs, and the light may be off for
  // a frame.  The latest snapshot counts however old it is, since the
  // server sends none while a waiting machine stays the same.
  const BLUE_GRACE_MS = 1500;
  let blueSeen = 0;
  const blueLit = () =>
    (!!snap && !!snap.blue_light) ||
    performance.now() < blueSeen + BLUE_GRACE_MS;
  const TYPEWRITER_KEYS = { Enter: "\n", Backspace: "\b", ArrowRight: "→" };
  const typewriterKey = (ev) =>
    TYPEWRITER_KEYS[ev.key] ?? (ev.key.length === 1 ? ev.key : null);

  document.addEventListener("keydown", (ev) => {
    wakeAudio();
    if (window.R1Memoriam?.isOpen()) return;
    if (!operator || ev.ctrlKey || ev.metaKey || ev.altKey) return;
    if (ev.target.closest("input, textarea, select")) return;
    const typed = typewriterKey(ev);
    const crankKey = ev.target.closest("[data-crank]");
    if (typed !== null && blueLit() && !readInLit() && !crankKey) {
      ev.preventDefault();
      send({ type: "type_key", key: typed });
      return;
    }
    if (ev.repeat) return;
    if (!/^[0-7]$/.test(ev.key) || !readInLit()) return;
    ev.preventDefault();
    flash($(`.tw-keys [data-digit="${ev.key}"]`));
    send(keyAction(Number(ev.key)));
  });

  // ---------------------------------------------------------- bell

  let audio = null;

  // Browsers start sound only after a gesture on the page.
  function wakeAudio() {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!audio && Ctx) audio = new Ctx();
    if (audio && audio.state === "suspended") audio.resume();
  }

  // A small struck bell: a few inharmonic partials, each dying away.
  function ding() {
    if (!audio || audio.state !== "running") return;
    const t = audio.currentTime;
    const out = audio.createGain();
    out.gain.value = 0.22;
    out.connect(audio.destination);
    for (const [freq, level, decay] of [[1318, 1, 1.6], [3163, 0.4, 0.7], [5290, 0.15, 0.35]]) {
      const osc = audio.createOscillator();
      const env = audio.createGain();
      osc.frequency.value = freq;
      env.gain.setValueAtTime(0.0001, t);
      env.gain.exponentialRampToValueAtTime(level, t + 0.004);
      env.gain.exponentialRampToValueAtTime(0.0001, t + decay);
      osc.connect(env).connect(out);
      osc.start(t);
      osc.stop(t + decay + 0.05);
    }
  }

  // ---------------------------------------------------------- drawing

  function showLamps(values) {
    for (const [name, list] of Object.entries(lamps)) {
      const vs = values[name] || [];
      list.forEach((lamp, k) => {
        const v = vs[k] || 0;
        if (Math.abs(v - lamp.v) < 0.01) return;
        // A filament heats quickly and cools slowly; a lamp lit a small
        // fraction of the frame still shows a glow.
        lamp.glow.style.transitionDuration = v > lamp.v ? "40ms" : "170ms";
        lamp.glow.style.opacity = Math.pow(v, 0.6).toFixed(3);
        lamp.v = v;
      });
    }
  }

  function switchPos(t, sw) {
    const d = t.dataset;
    switch (d.switch) {
      case "toggle": return sw.toggles[d.reg][Number(d.light) - 1];
      case "field_switch": return sw.fields[d.field];
      case "continue_switch": return sw.continue;
      case "trap_switch": return sw.trap;
      case "many_one": return sw.many_one;
      default: return "neutral";
    }
  }

  function showSwitches(s) {
    const now = performance.now();
    for (const t of $$("[data-switch]")) {
      if (!(t.settle > now)) t.dataset.pos = switchPos(t, s.switches);
    }
    const th = $("#throttle");
    if (!(th.settle > now)) th.dataset.pos = s.real_speed ? "up" : "down";
  }

  // Redraw a paper only when its text changed; follow the newest line
  // unless the reader has scrolled back.
  function redraw(box, key, fill) {
    if (box.drawn === key) return;
    box.drawn = key;
    const follow = box.scrollTop + box.clientHeight >= box.scrollHeight - 40;
    box.replaceChildren(...fill());
    if (follow) box.scrollTop = box.scrollHeight;
  }

  function showTypewriter(lines) {
    const caret = readInLit();
    redraw($("#tw-paper"), JSON.stringify(lines) + caret, () => {
      const out = lines.map((l) => {
        const line = el("div", l.red ? "line red" : "line");
        line.textContent = l.text;
        return line;
      });
      if (caret) {
        if (!out.length) out.push(el("div", "line red"));
        out[out.length - 1].append(el("span", "caret"));
      }
      return out;
    });
  }

  function showPrinter(lines) {
    redraw($("#printer-paper"), lines.join("\n"), () =>
      lines.map((text) => {
        if (text === "\f") return el("div", "pg");
        const line = el("div");
        line.textContent = text || " ";
        return line;
      }),
    );
  }

  // The display scope is one of two tubes, by era (planner's calls
  // 146-148).  From 1968 a Tektronix 611 storage scope keeps its dots until
  // erased: they are fetched from /scope as the snapshot's count grows, and
  // drawn once, and a new generation (an erase, or the oldest dots
  // trimmed) clears the glass first.  Before then a lab scope's P11
  // phosphor glows and fades: its glowing dots come whole, with their
  // stamps on the fade clock, and the face is redrawn at each snapshot's
  // "now" (reconstructions scope-face and scope-phosphor).
  const face = $("#scope-face");
  const unit = face.closest(".scope-unit");
  const SCOPE_GRID = 4096;
  const FADE = 0.05 / Math.log(100); // seconds: P11 to 1% in 50 ms
  let tube = null;
  let scopeGeneration = -1;
  let scopeHave = 0;
  let scopeFetching = false;
  let scopeErasures = null;
  let glow = { dots: [], stamps: [] };

  // Where PLT's square sits on the face, in canvas pixels.
  const square = () => {
    if (tube === "611") {
      // The 611's screen is 21 x 16.3 cm; the square fills its height,
      // centred, the X gain set down so that plots stay square.
      const side = face.height * 0.98;
      return { left: (face.width - side) / 2, top: (face.height - side) / 2, side };
    }
    // The lab scope's tube is round, the square inscribed in the useful
    // circle, as the T5360's 8 x 8 cm graticule is in its 4.5 inches.
    const side = (face.width * 0.97) / Math.SQRT2;
    const rim = (face.width - side) / 2;
    return { left: rim, top: rim, side };
  };

  // The beam's spot, drawn once and stamped.  The 611 stores a dot of
  // even brightness, about 1/600 of the screen's height across (its 300
  // stored line pairs); the lab scope's P11 spot is a bright core 1/220
  // of the square across in a blue glow, so that close dots run into a
  // trace (reconstruction scope-face).
  const spotFor = (side) => {
    const c = document.createElement("canvas");
    let r;
    if (tube === "611") {
      const core = Math.max(0.9, (face.height / 600) * 0.75);
      r = Math.ceil(core * 1.8);
      c.width = c.height = 2 * r;
      const g = c.getContext("2d");
      const dot = g.createRadialGradient(r, r, 0, r, r, r);
      dot.addColorStop(0, "rgba(190, 255, 170, 1)");
      dot.addColorStop(core / r, "rgba(140, 240, 120, 0.9)");
      dot.addColorStop(1, "rgba(90, 200, 80, 0)");
      g.fillStyle = dot;
      g.fillRect(0, 0, 2 * r, 2 * r);
    } else {
      const core = (side / 220) / 2;
      r = Math.ceil(core * 2.6);
      c.width = c.height = 2 * r;
      const g = c.getContext("2d");
      const dot = g.createRadialGradient(r, r, 0, r, r, r);
      dot.addColorStop(0, "rgba(225, 235, 255, 1)");
      dot.addColorStop((core * 0.6) / r, "rgba(150, 180, 255, 0.95)");
      dot.addColorStop(core / r, "rgba(80, 120, 255, 0.55)");
      dot.addColorStop(1, "rgba(40, 70, 230, 0)");
      g.fillStyle = dot;
      g.fillRect(0, 0, 2 * r, 2 * r);
    }
    return { image: c, r };
  };
  let spot = null;

  function clearScope() {
    face.getContext("2d").clearRect(0, 0, face.width, face.height);
    scopeHave = 0;
  }

  // Put in the tube for this era: its face's shape and size, its spot, and
  // the ERASE button, which only the storage scope has.
  function setTube(t) {
    if (t === tube) return;
    tube = t;
    unit.dataset.tube = t || "";
    if (t === "611") {
      face.width = 840;
      face.height = 652;
    } else {
      face.width = face.height = 648;
    }
    spot = null;
    scopeGeneration = -1;
    scopeErasures = null;
    glow = { dots: [], stamps: [] };
    clearScope();
  }

  function drawDots(dots) {
    const ctx = face.getContext("2d");
    const { left, top, side } = square();
    const k = side / SCOPE_GRID;
    spot = spot || spotFor(side);
    const { image, r } = spot;
    for (let j = 0; j < dots.length; j += 2) {
      ctx.drawImage(image, left + dots[j] * k - r, top + dots[j + 1] * k - r);
    }
  }

  // A faint 10 x 10 graticule over the lab scope's square, as on a lab
  // scope of the day (planner's call 148; ours, not the sources').
  function drawGraticule(ctx) {
    const { left, top, side } = square();
    ctx.save();
    // About one screen pixel wide, however much the canvas is scaled.
    const shown = face.getBoundingClientRect().width || face.width;
    ctx.strokeStyle = "rgba(150, 175, 210, 0.16)";
    ctx.lineWidth = Math.max(1, face.width / shown);
    ctx.beginPath();
    for (let i = 0; i <= 10; i++) {
      const p = left + (side * i) / 10;
      const q = top + (side * i) / 10;
      ctx.moveTo(p, top);
      ctx.lineTo(p, top + side);
      ctx.moveTo(left, q);
      ctx.lineTo(left + side, q);
    }
    ctx.stroke();
    ctx.restore();
  }

  // Redraw the lab scope at fade-clock time NOW: each dot at exp(-age /
  // FADE), dots plotted again adding up.
  function drawGlow(now) {
    const ctx = face.getContext("2d");
    ctx.clearRect(0, 0, face.width, face.height);
    drawGraticule(ctx);
    if (now == null) return;
    const { left, top, side } = square();
    const k = side / SCOPE_GRID;
    spot = spot || spotFor(side);
    const { image, r } = spot;
    const { dots, stamps } = glow;
    ctx.save();
    ctx.globalCompositeOperation = "lighter";
    for (let j = 0; j < stamps.length; j++) {
      const b = Math.exp(-(now - stamps[j]) / FADE);
      if (b < 0.01) continue;
      ctx.globalAlpha = Math.min(1, b);
      ctx.drawImage(image, left + dots[2 * j] * k - r, top + dots[2 * j + 1] * k - r);
    }
    ctx.restore();
  }

  // The 611's erase: the whole screen flashes, and is ready again in half
  // a second (Service Scope 47, 1967).
  function flash() {
    unit.classList.remove("erasing");
    void unit.offsetWidth; // restart the animation
    unit.classList.add("erasing");
  }

  function showScope(scope) {
    const info = $("#scope-info");
    if (!scope) {
      info.textContent = "This machine has no display scope.";
      setTube(null);
      return;
    }
    setTube(scope.tube);
    info.textContent = scope.tube === "611" ? "Tektronix 611" : "";
    if (tube === "611") {
      if (scopeErasures !== null && scope.erasures > scopeErasures) flash();
      scopeErasures = scope.erasures;
    } else {
      drawGlow(scope.now);
    }
    if (scopeFetching) return;
    if (scope.generation === scopeGeneration && scope.dots <= scopeHave) return;
    scopeFetching = true;
    const wanted = tube;
    const from = tube === "611" ? scopeHave : 0;
    const generation = tube === "611" ? scopeGeneration : -1;
    fetch(`/scope?generation=${generation}&from=${from}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (!d || wanted !== tube) return;
        if (tube === "611") {
          if (d.generation !== scopeGeneration || d.from === 0) {
            clearScope();
            scopeGeneration = d.generation;
          }
          drawDots(d.dots);
          scopeHave = d.from + d.dots.length / 2;
        } else {
          glow = { dots: d.dots, stamps: d.stamps || [] };
          scopeGeneration = d.generation;
          scopeHave = d.dots.length / 2;
          if (snap && snap.scope) drawGlow(snap.scope.now);
        }
      })
      .catch(() => {})
      .finally(() => {
        scopeFetching = false;
        if (snap) setTimeout(() => showScope(snap.scope), 0);
      });
  }

  // Paper tape runs ten frames to the inch.
  function tapeLength(frames) {
    const inches = frames / 10;
    if (inches < 12) return `${Math.max(1, Math.round(inches))} in`;
    return `${Math.round(inches / 12)} ft`;
  }
  const tapeScale = (frames) => Math.min(1, Math.log10(1 + frames) / 6);

  let readerName = "";

  function showTapes(s) {
    const left = s.reader_frames_left;
    $("#reader-spool").style.setProperty("--fill", `${6 + 15 * tapeScale(left)}px`);
    $("#reader-tape").style.width = left ? "70%" : "0";
    $("#reader-info").textContent = left
      ? `${readerName || "A tape"} in the reader: ${tapeLength(left)} to go`
      : "The reader is empty.";
    if (!left) readerName = "";
    const punched = s.punch_frames;
    $("#punch-tape").style.width = punched ? `${8 + 90 * tapeScale(punched)}%` : "0";
    $("#punch-info").textContent = punched
      ? `${tapeLength(punched)} of tape punched`
      : "No tape punched.";
  }

  const tapePositions = {};

  function showMagTapes(tapes) {
    const box = $("#mt-units");
    const units = Object.keys(tapes);
    if (box.drawn !== units.join()) {
      box.drawn = units.join();
      box.replaceChildren();
      if (!units.length) {
        const none = el("div", "mt-empty");
        none.textContent = "No tapes are mounted.";
        box.append(none);
      }
      for (const u of units) {
        const unit = el("div", "mt-unit");
        unit.dataset.unit = u;
        const reels = el("div", "mt-reels");
        reels.append(el("div", "reel"), el("div", "reel"));
        const name = el("span", "engraved");
        name.textContent = `UNIT ${u}`;
        unit.append(reels, name);
        box.append(unit);
      }
    }
    for (const u of units) {
      const { items, position } = tapes[u];
      const unit = box.querySelector(`[data-unit="${u}"]`);
      const [supply, takeup] = $$(".reel", unit);
      const wound = items ? Math.min(1, position / items) : 0;
      const pack = (f) => `${items ? 7 + 14 * f : 6}px`;
      supply.style.setProperty("--pack", pack(1 - wound));
      takeup.style.setProperty("--pack", pack(wound));
      if (u in tapePositions && tapePositions[u] !== position) {
        supply.classList.add("spin");
        takeup.classList.add("spin");
        clearTimeout(unit.stop);
        unit.stop = setTimeout(() => {
          supply.classList.remove("spin");
          takeup.classList.remove("spin");
        }, 500);
      }
      tapePositions[u] = position;
    }
  }

  // The note card: the emulator's own stops, or a word from the desk.
  let deskWord = "";
  let deskWordUntil = 0;

  function tell(text, ms = 8000) {
    deskWord = text;
    deskWordUntil = ms ? performance.now() + ms : Infinity;
    showNote();
  }

  function showNote() {
    const word = performance.now() < deskWordUntil ? deskWord : "";
    const text = (snap && snap.note) || word;
    const note = $("#note");
    note.hidden = !text;
    note.textContent = text;
  }

  function setOperator(isOperator, free) {
    operator = isOperator;
    document.body.classList.toggle("watcher", !isOperator);
    $("#banner").hidden = isOperator;
    $("#banner-text").textContent = free ? FREE_TEXT : WATCHING_TEXT;
    $("#take-control").hidden = isOperator || !free;
    for (const c of $$("#reader-file, #tear-reader, #tear-download")) {
      c.disabled = !isOperator;
    }
  }

  function render(s) {
    snap = s;
    setOperator(s.you === "operator", s.control_free);
    if (s.blue_light) blueSeen = performance.now();
    showLamps(s.lamps);
    showSwitches(s);
    showTypewriter(s.typewriter);
    showPrinter(s.printer);
    showTapes(s);
    showMagTapes(s.mag_tapes);
    showScope(s.scope);
    showNote();
    window.R1Memoriam?.onSnapshot(s);
    // Ring when the count rises; a lower count is a restarted server.
    if (lastBell !== null && s.bell > lastBell) ding();
    lastBell = s.bell;
  }

  // ---------------------------------------------------------- desk

  function wireDesk() {
    $("#take-control").addEventListener("click", () => post("/take-control", ""));

    $("#reader-file").addEventListener("change", async (ev) => {
      const file = ev.target.files[0];
      ev.target.value = "";
      if (!file || !operator) return;
      const r = await post("/reader", await file.text());
      if (r.ok) {
        readerName = file.name;
      } else if (r.status !== 403) {
        tell(`The reader would not take ${file.name}: ${(await r.text()).trim()}`);
      }
    });

    $("#tear-reader").addEventListener("click", () =>
      send({ type: "tear_punch", to: "reader" }),
    );

    $("#tear-download").addEventListener("click", async () => {
      if (!operator) return;
      await queue;
      const r = await fetch("/punch");
      const tape = r.ok ? await r.blob() : null;
      if (!tape || !tape.size) {
        tell("There is no punched tape to tear off.", 4000);
        return;
      }
      // Throw away only what was downloaded; the punch may have gone on.
      const frames = Number(r.headers.get("X-Punch-Frames") ?? tape.size);
      const a = el("a");
      a.href = URL.createObjectURL(tape);
      a.download = "punched.tape";
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 10000);
      send({ type: "tear_punch", to: "discard", frames });
    });

    // The device drawer on small screens.
    for (const tab of $$(".tabs [data-tab]")) {
      tab.addEventListener("click", () => {
        for (const b of $$(".tabs [data-tab]")) b.classList.toggle("on", b === tab);
        for (const d of $$(".dev")) d.classList.toggle("shown", d.id === tab.dataset.tab);
      });
    }
  }

  // ---------------------------------------------------------- stream

  function connect() {
    const events = new EventSource("/events");
    events.addEventListener("state", (ev) => {
      if (document.body.classList.contains("offline")) {
        document.body.classList.remove("offline");
        tell("", 0);
      }
      render(JSON.parse(ev.data));
    });
    events.addEventListener("error", () => {
      document.body.classList.add("offline");
      lastBell = null; // the first state after reconnecting never rings
      tell("The line to the machine room is down; trying again.", 0);
      if (events.readyState === EventSource.CLOSED) {
        // Refused (too many viewers, say): the browser will not retry.
        setTimeout(connect, 5000);
      }
    });
  }

  buildLamps();
  buildToggles();
  buildRegisterButtons();
  wireDesk();
  connect();
})();

// Headless smoke test for drift/index.html — stubs just enough DOM to boot the app,
// drives animation frames, and fires every interactive path.
const fs = require("fs");
const vm = require("vm");
const path = require("path");

const html = fs.readFileSync(path.join(__dirname, "..", "index.html"), "utf8");
const m = html.match(/<script>([\s\S]*?)<\/script>/);
if (!m) { console.error("FAIL: no inline script found"); process.exit(1); }
const script = m[1];

// --- syntax check first ---
new vm.Script(script, { filename: "drift-inline.js" }); // throws on syntax error
console.log("ok: inline script parses");

// --- DOM stubs ---
function makeEl(tag) {
  const el = {
    tagName: (tag || "div").toUpperCase(),
    style: {}, dataset: {}, children: [], _listeners: {},
    _text: "", get textContent(){ return this._text; }, set textContent(v){ this._text = String(v); },
    _value: "", checked: false, title: "", _html: "",
    get value(){ return this._value; }, set value(v){ this._value = String(v); },
    classList: {
      _s: new Set(),
      add(...cs) { cs.forEach(c => this._s.add(c)); },
      remove(...cs) { cs.forEach(c => this._s.delete(c)); },
      contains(c) { return this._s.has(c); },
      toggle(c, f) {
        if (f === undefined) { this._s.has(c) ? this._s.delete(c) : this._s.add(c); return this._s.has(c); }
        f ? this._s.add(c) : this._s.delete(c); return !!f;
      },
    },
    addEventListener(t, f) { (this._listeners[t] = this._listeners[t] || []).push(f); },
    fire(t, ev) { (this._listeners[t] || []).forEach(f => f(ev || {})); },
    appendChild(c) { this.children.push(c); return c; },
    click() { this.fire("click", {}); },
    get innerHTML() { return this._html; },
    set innerHTML(v) { this._html = v; },
  };
  return el;
}
function makeCtx() {
  return new Proxy({}, {
    get(t, p) {
      if (p === Symbol.toPrimitive) return () => "";
      if (!(p in t)) t[p] = () => {};
      return t[p];
    },
    set(t, p, v) { t[p] = v; return true; },
  });
}
function makeCanvas() {
  const cv = makeEl("canvas");
  cv.getContext = () => makeCtx();
  cv.toDataURL = () => "data:image/png;base64,STUB";
  return cv;
}

let simTime = 0;

// --- boot harness: one fresh app instance per makeEnv call ---
function makeEnv(opts) {
  opts = opts || {};
  const hash = opts.hash || "";
  const iframe = !!opts.iframe;
  const elements = { c: makeCanvas() };
  const created = [];
  const documentStub = {
    getElementById(id) { return elements[id] || (elements[id] = makeEl("div")); },
    createElement(tag) { const el = makeEl(tag); if (tag === "canvas") { el.getContext = () => makeCtx(); el.toDataURL = () => "data:,"; } created.push(el); return el; },
    createTextNode(t) { return { nodeType: 3, textContent: t }; },
    querySelectorAll() { return []; },
    addEventListener() {},
    hidden: false,
    body: makeEl("body"),
  };
  const winListeners = {};
  let lastRaf = null, rafCount = 0, lastHash = "";
  const sandbox = {
    console, Math, JSON, Promise, Uint8Array, Float32Array, parseInt, parseFloat, isNaN,
    URLSearchParams,
    document: documentStub,
    performance: { now: () => simTime },
    requestAnimationFrame(cb) { lastRaf = cb; return ++rafCount; },
    cancelAnimationFrame() {},
    setTimeout: (f, ms) => setTimeout(f, 0),
    clearTimeout,
    history: { replaceState(a, b, h) { lastHash = h || ""; } },
    location: { hash, href: "http://localhost/drift" },
    navigator: { clipboard: { writeText: () => Promise.resolve() } },
    innerWidth: 1280, innerHeight: 720, devicePixelRatio: 1,
    addEventListener(t, f) { (winListeners[t] = winListeners[t] || []).push(f); },
  };
  sandbox.window = sandbox;
  sandbox.globalThis = sandbox;
  sandbox.self = sandbox;
  sandbox.top = iframe ? { isTop: false } : sandbox;
  vm.createContext(sandbox);
  vm.runInContext(script, sandbox, { filename: "drift-inline.js" });
  const frames = (n) => {
    for (let i = 0; i < n; i++) {
      const cb = lastRaf; lastRaf = null;
      if (!cb) throw new Error("rAF chain broken");
      simTime += 16.7;
      cb(simTime);
    }
  };
  const key = (k) => {
    (winListeners["keydown"] || []).forEach(f => f({ key: k, target: { tagName: "BODY" }, preventDefault() {} }));
  };
  return { sandbox, documentStub, elements, created, winListeners, frames, key, getHash: () => lastHash };
}

// --- boot the main instance (top-level window, no hash) ---
const env = makeEnv({});
const { documentStub, elements, created } = env;
const frames = env.frames;
const key = env.key;
console.log("ok: app booted without throwing");

// --- drive frames ---
frames(45);
console.log("ok: 45 animation frames ran");

const stats = elements["stats"].textContent;
if (!/fps/.test(stats)) throw new Error("stats never updated: " + JSON.stringify(stats));
console.log("ok: stats updating ->", stats);

// --- interactions ---
// (key/frames come from makeEnv above)

// palette chips
const chips = created.filter(e => e.dataset && e.dataset.pal);
if (chips.length !== 5) throw new Error("expected 5 palette chips, got " + chips.length);
chips.forEach(c => c.click());
console.log("ok: all 5 palette chips clickable");

// presets
const presetEls = created.filter(e => e.dataset && e.dataset.idx !== undefined);
if (presetEls.length !== 6) throw new Error("expected 6 presets, got " + presetEls.length);
presetEls.forEach(p => { p.click(); frames(3); });
console.log("ok: all 6 presets applied");

// slider input (particles)
const sParticles = elements["s-particles"];
sParticles.value = "1500";
sParticles.fire("input", { target: sParticles });
frames(5);
console.log("ok: particle slider accepted");

// toggles
const glow = elements["t-glow"], anim = elements["t-animate"];
glow.checked = false; glow.fire("change", { target: glow });
anim.checked = false; anim.fire("change", { target: anim });
glow.checked = true; glow.fire("change", { target: glow });
anim.checked = true; anim.fire("change", { target: anim });
console.log("ok: glow/animate toggles");

// keyboard: pause, regen, surprise, palettes, hide, export
key(" "); key(" "); key("r"); key("s");
for (const k of ["1", "2", "3", "4", "5"]) key(k);
key("h"); key("h"); key("e");
console.log("ok: keyboard shortcuts (space/r/s/1-5/h/e)");

// H hides all chrome via body class; P toggles panel only
key("h");
if (!documentStub.body.classList.contains("chrome-off")) throw new Error("chrome-off class not applied");
key("h");
if (documentStub.body.classList.contains("chrome-off")) throw new Error("chrome-off class not removed");
const panelEl = () => elements["panel"];
key("p");
if (!panelEl().classList.contains("hidden")) throw new Error("panel not hidden by P");
key("p");
if (panelEl().classList.contains("hidden")) throw new Error("panel not restored by P");
console.log("ok: H hides all chrome, P toggles panel");

// fps counter toggle: independent preference, overrides updates when off
const tStats = elements["t-stats"];
tStats.checked = false; tStats.fire("change", { target: tStats });
if (!elements["stats"].classList.contains("off")) throw new Error("stats not hidden by toggle");
const txtBefore = elements["stats"].textContent;
frames(20);
if (elements["stats"].textContent !== txtBefore) throw new Error("stats updated while toggle off");
tStats.checked = true; tStats.fire("change", { target: tStats });
if (elements["stats"].classList.contains("off")) throw new Error("stats not restored by toggle");
console.log("ok: fps counter toggle independent of hide-all keybind");

// keep-fps-while-hidden option
const tKeep = elements["t-keepstats"];
tKeep.checked = true; tKeep.fire("change", { target: tKeep });
if (!documentStub.body.classList.contains("keep-stats")) throw new Error("keep-stats class not applied");
key("h");
if (elements["stats"].classList.contains("off")) throw new Error("stats disabled while keep-stats on");
key("h");
tKeep.checked = false; tKeep.fire("change", { target: tKeep });
if (documentStub.body.classList.contains("keep-stats")) throw new Error("keep-stats class not removed");
console.log("ok: keep-fps-while-hidden option");

// embed mode + hotkey policy: flag, iframe auto-detect, defaults per mode, param survival
{
  const e1 = makeEnv({ hash: "#embed=1" });
  const b1 = e1.documentStub.body.classList;
  if (!b1.contains("embed")) throw new Error("embed=1: embed class not applied");
  if (!b1.contains("chrome-off")) throw new Error("embed=1: chrome not hidden");
  const h0 = e1.getHash();
  const p1 = e1.documentStub.getElementById("panel");
  e1.key("h"); e1.key("p"); e1.key("r"); e1.key(" "); e1.key("s");
  if (!b1.contains("chrome-off")) throw new Error("embed: H unlocked chrome");
  if (p1.classList.contains("hidden")) throw new Error("embed: P unlocked panel");
  if (e1.getHash() !== h0) throw new Error("embed: hotkeys fired without keys=1");

  const e2 = makeEnv({ iframe: true });
  const b2 = e2.documentStub.body.classList;
  if (!b2.contains("embed") || !b2.contains("chrome-off")) throw new Error("iframe: embed not auto-enabled");

  const e3 = makeEnv({ iframe: true, hash: "#embed=0" });
  const b3 = e3.documentStub.body.classList;
  if (b3.contains("embed")) throw new Error("embed=0 did not override iframe auto-detect");
  if (b3.contains("chrome-off")) throw new Error("embed=0: chrome hidden anyway");

  const e4 = makeEnv({});
  if (e4.documentStub.body.classList.contains("embed")) throw new Error("top-level window got embed mode");

  const e5 = makeEnv({ hash: "#embed=1&keys=1" });
  const h5 = e5.getHash();
  e5.key("r");
  if (e5.getHash() === h5) throw new Error("keys=1: R did not regenerate in embed");
  if (!/embed=1/.test(e5.getHash())) throw new Error("keys=1: pushState dropped embed param: " + e5.getHash());
  e5.key("h");
  if (e5.documentStub.body.classList.contains("chrome-off")) throw new Error("keys=1: H did not restore chrome");

  const e6 = makeEnv({ hash: "#keys=0" });
  const h6 = e6.getHash();
  e6.key("r"); e6.key("h");
  if (e6.getHash() !== h6) throw new Error("keys=0: hotkeys fired outside embed");
  if (e6.documentStub.body.classList.contains("chrome-off")) throw new Error("keys=0: H fired outside embed");
  console.log("ok: embed mode + hotkey policy (defaults per mode, keys flag, param survival)");
}

// bottom scrim: mirrors the topbar gradient so hotkeys/fps stay readable on
// light palettes; must not eat clicks and must hide together with chrome (H)
{
  if (!/<div id="bottomFade"/.test(html)) throw new Error("css: #bottomFade element missing");
  // dense near-black floor (.85 up to 40% of height): 11px dim text must hit
  // AA contrast over the blossom palette, not just over dark ones
  if (!/#bottomFade\{[^}]*linear-gradient\(to top,rgba\(4,6,10,\.85\),rgba\(4,6,10,\.85\) 40%,/.test(html)) throw new Error("css: #bottomFade lacks the dense dark floor gradient");
  if (!/#bottomFade\{[^}]*pointer-events:none/.test(html)) throw new Error("css: bottom scrim would block clicks");
  if (!/body\.chrome-off #bottomFade/.test(html)) throw new Error("css: bottom scrim not hidden in chrome-off mode");
  // kbd chips get their own dark backing so chip text never depends on the canvas
  if (!/#hint kbd,#restoreHint kbd\{[^}]*background:rgba\(10,13,20,\.55\)/.test(html)) throw new Error("css: kbd chips lack dark backing");
  // dual halo: tight shadow + wide glow separates glyphs from bright trails
  const halo = /text-shadow:0 1px 2px rgba\(0,0,0,\.85\),0 0 6px rgba\(0,0,0,\.45\)/;
  if (!/#hint\{[^}]*text-shadow/.test(html) || !halo.test(html.match(/#hint\{[^}]*\}/)[0])) throw new Error("css: hotkey hint lacks the dual text halo");
  if (!/#stats\{[^}]*text-shadow/.test(html) || !halo.test(html.match(/#stats\{[^}]*\}/)[0])) throw new Error("css: fps counter lacks the dual text halo");
  console.log("ok: bottom scrim (dense floor, click-through, chrome-off sync, chip backing, dual halos)");
}

// fps limit: cap clamps the RENDER rate (stats must show ~cap when driven at
// 60Hz), a cap above the refresh rate is a no-op, and the control round-trips
// through the URL/UI wiring
{
  const e1 = makeEnv({ hash: "#fpslimit=1&fpscap=30" });
  const g1 = id => e1.documentStub.getElementById(id);
  if (!g1("t-fpslimit").checked) throw new Error("fpslimit=1: checkbox not checked");
  if (g1("s-fpscap").value !== "30") throw new Error("fpscap=30: slider not synced");
  if (g1("o-fpscap").textContent !== "30") throw new Error("fpscap=30: output not synced");
  if (g1("c-fpscap").classList.contains("disabled")) throw new Error("fpslimit on: cap slider disabled");
  e1.frames(200); // 60Hz timestamps, cap 30 -> every other frame skipped
  const t = g1("stats").textContent;
  if (!/30 fps/.test(t)) throw new Error("cap 30: stats shows wrong rate: " + t);

  const e2 = makeEnv({ hash: "#fpslimit=1&fpscap=240" });
  e2.frames(60); // cap above refresh must not throttle
  if (!/60 fps/.test(e2.documentStub.getElementById("stats").textContent)) throw new Error("cap 240 on 60Hz: throttled: " + e2.documentStub.getElementById("stats").textContent);

  const e3 = makeEnv({ hash: "#fpslimit=0" });
  if (e3.documentStub.getElementById("t-fpslimit").checked) throw new Error("fpslimit=0: checkbox checked");
  if (!e3.documentStub.getElementById("c-fpscap").classList.contains("disabled")) throw new Error("fpslimit off: cap slider not dimmed");

  const e4 = makeEnv({});
  e4.key("r"); // pushState must carry the new params without losing them
  if (!/fpslimit=0/.test(e4.getHash()) || !/fpscap=60/.test(e4.getHash())) throw new Error("pushState dropped fps params: " + e4.getHash());

  // dt-scaled advection + replay parity are the speed-consistency contract
  if (!/const advK = dt\/16\.667;/.test(html)) throw new Error("js: step() advection is not dt-scaled");
  if (!/kHist\.push\(advK\)/.test(html) || !/kHist\[s\]/.test(html)) throw new Error("js: offline replay does not reuse per-step advK");
  console.log("ok: fps limit (cap throttles render, no-op above refresh, wiring, dt-scaled speed)");
}

// restore-hint countdown bar: drains across the hint's whole lifetime
{
  if (!/id="restoreHint">[\s\S]*?<span class="bar"/.test(html)) throw new Error("css: #restoreHint has no .bar element");
  if (!/#restoreHint\{[^}]*overflow:hidden/.test(html)) throw new Error("css: #restoreHint does not clip the bar");
  if (!/#restoreHint \.bar\{[^}]*transform-origin:left/.test(html)) throw new Error("css: bar does not drain from the left");
  if (!/body\.chrome-off #restoreHint \.bar\{animation:hintBar 6\.5s \.5s linear forwards\}/.test(html)) throw new Error("css: bar animation not synced with hintGone timing");
  if (!/@keyframes hintBar\{from\{transform:scaleX\(1\)\}to\{transform:scaleX\(0\)\}\}/.test(html)) throw new Error("css: hintBar keyframes missing");
  console.log("ok: restore-hint countdown bar (element, clip, drain, synced timing)");
}

// buttons
elements["b-regen"].click();
elements["b-random"].click();
elements["b-link"].click();
elements["b-pause"].click(); elements["b-pause"].click();
frames(5);
console.log("ok: action buttons");

// hi-res offline renderer (the heavy path) — runs inside a setTimeout callback
elements["b-hires"].click();

setTimeout(() => {
  const t = elements["toast"].textContent;
  if (!/saved/i.test(t)) throw new Error("hi-res export did not complete, toast says: " + t);
  console.log("ok: hi-res 2x offline render + download ->", t);
  console.log("ALL SMOKE TESTS PASSED");
}, 100);
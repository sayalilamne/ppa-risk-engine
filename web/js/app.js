// Dashboard state, pages and interactions.
/* global Charts, Engine, Plotly */

const STRATS = ["A", "B", "C", "D", "D24"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const SHARE_KEYS = ["solar_share", "wind_share", "swap_share"];

const S = {
  dash: null,
  inputs: null,        // current inputs (shares + terms)
  result: null,        // evaluation of the current inputs
  presetRes: null,     // presets evaluated at the current terms
  presetKey: "",
  target: "D",
  month: 7,
  page: "overview",
  dirty: new Set(),
};

// ------------------------------------------------------------------ formatting
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const M = (v, d = 0) => `${v < 0 ? "−" : ""}$${Math.abs(v / 1e6).toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d })}M`;
const Msigned = (v) => `${v >= 0 ? "+" : "−"}${M(Math.abs(v))}`;
const pct = (v, d = 0) => `${(v * 100).toFixed(d)}%`;
const usd = (v, d = 0) => `$${v.toFixed(d)}`;
const mw = (v) => `${Math.round(v).toLocaleString()} MW`;

const SLIDERS = {
  solar_share: { label: "Solar VPPA", min: 0, max: 1, step: 0.05, fmt: (v) => pct(v), hint: "Share of annual consumption matched by solar output",
    tip: "Size in MW = share × annual load ÷ MWh per MW of solar (about 2,820 MWh per MW-ac a year, a 32% AC capacity factor for a single-axis tracker). Pay-as-produced: the buyer settles every MWh the project makes." },
  wind_share: { label: "Wind VPPA", min: 0, max: 1, step: 0.05, fmt: (v) => pct(v), hint: "Share of annual consumption matched by wind output",
    tip: "Wind at a 28% net capacity factor produces more at night and in spring, so it matches a flat data center load better than solar." },
  swap_share: { label: "Fixed-price block swap", min: 0, max: 1, step: 0.05, fmt: (v) => pct(v), hint: "Flat MW every hour, as a share of average load",
    tip: "A financial swap on a flat block of MW, settled at the SP15 hub: (P_hub − K) × MW each hour. It fixes the price of that volume but brings no clean energy." },
  solar_strike: { label: "Solar strike", min: 10, max: 80, step: 1, fmt: (v) => `${usd(v)}/MWh`, tip: "Fixed price per MWh paid to the solar project. Illustrative, not a market quote." },
  wind_strike: { label: "Wind strike", min: 20, max: 90, step: 1, fmt: (v) => `${usd(v)}/MWh`, tip: "Fixed price per MWh paid to the wind project. Illustrative, not a market quote." },
  swap_strike: { label: "Block swap strike", min: 20, max: 70, step: 1, fmt: (v) => `${usd(v)}/MWh`, tip: "Fixed price of the flat block. Near the levelized escalated hub average by default." },
  strike_escalator: { label: "Strike escalator", min: 0, max: 0.03, step: 0.0025, fmt: (v) => `${pct(v, 2)}/yr`, tip: "Annual growth of every strike from contract year 1: K(y) = K × (1 + e)^(y − 1)." },
  price_escalation: { label: "Market price escalation", min: 0, max: 0.05, step: 0.0025, fmt: (v) => `${pct(v, 2)}/yr`, tip: "Growth of market prices from 2025: P(t, y) = P_2025(t) × (1 + g)^(year − 2025)." },
  discount_rate: { label: "Discount rate", min: 0.04, max: 0.12, step: 0.0025, fmt: (v) => pct(v, 2), tip: "Buyer's cost of capital used for present value: DF(y) = 1 / (1 + r)^y." },
};

// ------------------------------------------------------------------ icons
// Small grey line icons (24 grid, 1.7 strokes, round ends) that mark the key sections so a reader can scan.
// Same set and style as the grid-battery-dispatch dashboard. Decorative: each sits beside a text label.
const ICONS = {
  problem: '<path d="M12 3.5 2.6 19.8h18.8z"/><path d="M12 9.5v4.8"/><path d="M12 17.2h.01"/>',
  target: '<circle cx="12" cy="12" r="8.6"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.4" fill="currentColor"/>',
  answer: '<path d="M9.3 18h5.4M10.2 21h3.6"/><path d="M12 3a6 6 0 0 0-3.7 10.7c.7.6 1 1.3 1 2.1v.2h5.4v-.2c0-.8.3-1.5 1-2.1A6 6 0 0 0 12 3z"/>',
  memo: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 16.8h4"/>',
  options: '<path d="M9 6.5h11M9 12h11M9 17.5h11"/><path d="M4.5 6.5h.01M4.5 12h.01M4.5 17.5h.01"/>',
  recommend: '<circle cx="12" cy="12" r="9"/><path d="m8 12.4 2.7 2.7L16.2 9.6"/>',
  risk: '<path d="M2.2 12S5.7 5.5 12 5.5 21.8 12 21.8 12 18.3 18.5 12 18.5 2.2 12 2.2 12z"/><circle cx="12" cy="12" r="3"/>',
  watch: '<path d="M2.2 12S5.7 5.5 12 5.5 21.8 12 21.8 12 18.3 18.5 12 18.5 2.2 12 2.2 12z"/><circle cx="12" cy="12" r="3"/>',
  owners: '<circle cx="9" cy="8" r="3.4"/><path d="M2.8 20.5c0-3.4 2.8-6.1 6.2-6.1s6.2 2.7 6.2 6.1"/><path d="M16 4.7a3.4 3.4 0 0 1 0 6.6M21.2 20.5c0-2.8-1.8-5.1-4.4-5.9"/>',
  negotiate: '<path d="M4 20.5h16"/><path d="M14.6 4.4l3 3L8.2 16.8H5.2v-3z"/>',
  cost: '<rect x="2.5" y="6" width="19" height="12" rx="2.2"/><circle cx="12" cy="12" r="2.6"/><path d="M6 9.6v4.8M18 9.6v4.8"/>',
  downside: '<path d="M3 6.5l6 6 4-4 8 8"/><path d="M15 16.5h6v-6"/>',
  shield: '<path d="M12 3l7.5 3v5.5c0 4.6-3.2 8.3-7.5 9.5-4.3-1.2-7.5-4.9-7.5-9.5V6z"/><path d="m8.8 12.2 2.3 2.3 4.2-4.4"/>',
  tag: '<path d="M3.5 12.6V4.5a1 1 0 0 1 1-1h8.1l8 8a1.4 1.4 0 0 1 0 2l-7.1 7.1a1.4 1.4 0 0 1-2 0z"/><circle cx="8.3" cy="8.3" r="1.5"/>',
  clock: '<circle cx="12" cy="12" r="8.8"/><path d="M12 7.2V12l3.2 2"/>',
  lock: '<rect x="4.5" y="10.5" width="15" height="10" rx="2.2"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3"/>',
};
function ico(name, badge = false) {
  const svg = `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${ICONS[name] || ""}</svg>`;
  return badge ? `<span class="ico-badge" aria-hidden="true">${svg}</span>` : svg;
}
function hydrateIcons(root = document) {
  $$("[data-ico]", root).forEach((el) => { el.outerHTML = ico(el.dataset.ico, el.hasAttribute("data-badge")); });
}

// ------------------------------------------------------------------ boot
document.addEventListener("DOMContentLoaded", async () => {
  hydrateIcons();
  S.dash = await (await fetch("web/data/dashboard.json")).json();
  S.inputs = { ...S.dash.defaults };
  S.result = S.dash.results.D;
  S.presetRes = S.dash.results;
  S.presetKey = termsKey(S.inputs);
  buildControls();
  bindUI();
  route();
  Engine.onStatus = setStatus;
  Engine.boot().then(() => { if (Engine.ready) recompute(); });
});

function setStatus(kind, text) {
  const chip = $("#engine-chip");
  chip.classList.toggle("ready", kind === "ready");
  chip.classList.toggle("error", kind === "error");
  $("#engine-text").textContent = text;
  const enabled = kind === "ready";
  $$("input[type=range], [data-seg] button").forEach((el) => { el.disabled = !enabled; });
  $$("[data-slider]").forEach((el) => { el.title = enabled ? "" : "Available when the Python engine has loaded"; });
}

function termsKey(inp) {
  const t = { ...inp };
  SHARE_KEYS.forEach((k) => delete t[k]);
  return JSON.stringify(t);
}

// ------------------------------------------------------------------ controls
function buildControls() {
  $$("[data-slider]").forEach((host) => {
    const key = host.dataset.slider;
    const s = SLIDERS[key];
    host.className = "control";
    host.innerHTML = `<label for="sl-${key}"><span>${s.label} <span class="info" tabindex="0"></span></span><output id="out-${key}"></output></label>
      <input id="sl-${key}" type="range" min="${s.min}" max="${s.max}" step="${s.step}" disabled />
      ${s.hint ? `<div class="hint">${s.hint}</div>` : ""}`;
    $(".info", host).dataset.tip = s.tip;
    $(".info", host).textContent = "i";
    const input = $("input", host);
    input.addEventListener("input", () => {
      S.inputs[key] = parseFloat(input.value);
      syncControls();
      schedule();
    });
  });
  $$("[data-seg]").forEach((seg) => {
    $$("button", seg).forEach((b) => {
      b.disabled = true;
      b.addEventListener("click", () => {
        S.inputs[seg.dataset.seg] = b.dataset.v;
        syncControls();
        schedule();
      });
    });
  });
  const presets = $("#presets");
  STRATS.forEach((k) => {
    const p = S.dash.presets[k];
    const b = document.createElement("button");
    b.className = "preset";
    b.dataset.preset = k;
    b.innerHTML = `<span class="key" style="background:var(--s-${k})"></span><span></span>`;
    b.lastChild.textContent = `${k} · ${p.short}`;
    b.addEventListener("click", () => applyPreset(k));
    presets.appendChild(b);
  });
  const ms = $("#month-select");
  MONTHS.forEach((m, i) => { const o = new Option(m, i + 1); ms.add(o); });
  ms.value = S.month;
  ms.addEventListener("change", () => { S.month = +ms.value; renderHourly(); });
  syncControls();
}

function syncControls() {
  Object.keys(SLIDERS).forEach((key) => {
    const input = $(`#sl-${key}`);
    if (!input) return;
    const s = SLIDERS[key];
    input.value = S.inputs[key];
    input.style.setProperty("--fill", `${((S.inputs[key] - s.min) / (s.max - s.min)) * 100}%`);
    $(`#out-${key}`).textContent = s.fmt(S.inputs[key]);
  });
  $$("[data-seg]").forEach((seg) => {
    $$("button", seg).forEach((b) => b.setAttribute("aria-pressed", String(S.inputs[seg.dataset.seg] === b.dataset.v)));
  });
  const match = matchingPreset();
  $$(".preset").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.preset === match)));
}

function matchingPreset() {
  return STRATS.find((k) => SHARE_KEYS.every((s) => Math.abs(S.dash.presets[k][s] - S.inputs[s]) < 1e-6)) || null;
}

function applyPreset(k) {
  SHARE_KEYS.forEach((s) => { S.inputs[s] = S.dash.presets[k][s]; });
  syncControls();
  if (Engine.ready) schedule();
  else if (termsKey(S.inputs) === S.presetKey) { S.result = S.dash.results[k]; renderAll(); }
}

let timer = null;
function schedule() {
  clearTimeout(timer);
  $("#main").classList.add("busy");
  timer = setTimeout(recompute, 90);
}

function recompute() {
  if (!Engine.ready) return;
  const bins = S.dash.hist_bins;
  S.result = Engine.evaluate(S.inputs, bins);
  const key = termsKey(S.inputs);
  if (key !== S.presetKey) {
    const res = {};
    STRATS.forEach((k) => {
      const p = S.dash.presets[k];
      res[k] = Engine.evaluate({ ...S.inputs, solar_share: p.solar_share, wind_share: p.wind_share, swap_share: p.swap_share }, bins);
    });
    S.presetRes = res;
    S.presetKey = key;
  }
  $("#main").classList.remove("busy");
  renderAll();
}

// ------------------------------------------------------------------ routing and UI
function bindUI() {
  window.addEventListener("hashchange", route);
  document.addEventListener("click", (e) => {
    const g = e.target.closest("[data-go]");
    if (g) location.hash = `#${g.dataset.go}`;
  });
  window.addEventListener("resize", () => drawSteps(false));
  $$("#target-seg button").forEach((b) => b.addEventListener("click", () => {
    S.target = b.dataset.target;
    $$("#target-seg button").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    renderSummary();
  }));
  document.addEventListener("click", (e) => {
    const t = e.target.closest("[data-table-toggle]");
    if (!t) return;
    const card = t.closest(".card");
    const on = card.classList.toggle("show-table");
    t.textContent = on ? "Chart" : "Table";
    if (!on) $$(".js-plotly-plot", card).forEach((el) => Plotly.Plots.resize(el));
  });
  $("#reset-terms").addEventListener("click", () => {
    const shares = Object.fromEntries(SHARE_KEYS.map((k) => [k, S.inputs[k]]));
    S.inputs = { ...S.dash.defaults, ...shares };
    syncControls();
    schedule();
  });
  $("#assump-search").addEventListener("input", renderAssumptions);
}

// Sections in reading order. The full title wraps onto two lines when space is tight;
// short and tiny are only for narrow screens.
const STOPS = [
  { id: "overview", label: "Overview (Problem, target, & solution)", short: "Overview", tiny: "Intro" },
  { id: "summary", label: "Executive summary", short: "Summary", tiny: "Exec" },
  { id: "market", label: "Market intelligence assumptions", short: "Market", tiny: "Market" },
  { id: "contracts", label: "PPA contract builder", short: "Contracts", tiny: "PPAs" },
  { id: "portfolio", label: "Portfolio simulator", short: "Portfolio", tiny: "Mix" },
  { id: "risk", label: "Risk analysis results", short: "Risk", tiny: "Risk" },
  { id: "hourly", label: "Hourly energy analysis results", short: "Hourly", tiny: "Hourly" },
  { id: "delivery", label: "Recommendation & delivery", short: "Delivery", tiny: "Plan" },
  { id: "method", label: "Methodology & sources", short: "Method", tiny: "Method" },
];

function route() {
  let page = (location.hash || "#overview").slice(1);
  if (page === "instructions") page = "overview"; // old links
  S.page = $(`#page-${page}`) ? page : "overview";
  document.body.classList.toggle("full", S.page !== "overview");
  $("#lift").inert = S.page !== "overview";
  $$(".page").forEach((p) => p.classList.toggle("active", p.id === `page-${S.page}`));
  drawSteps();
  pageNav();
  renderPage(S.page);
  window.scrollTo({ top: 0 });
  revealCards();
}

// Boxes glide into place as they scroll into view.
const revealer = "IntersectionObserver" in window
  ? new IntersectionObserver((entries) => entries.forEach((e) => {
      if (e.isIntersecting) { e.target.classList.add("in"); revealer.unobserve(e.target); }
    }), { rootMargin: "0px 0px -6% 0px", threshold: 0.04 })
  : null;
// Height of the sticky header (section line, plus the context bar on dashboard pages).
function headerHeight() {
  const bar = $("#bar");
  return $("#steps").offsetHeight + (bar && getComputedStyle(bar).display !== "none" ? bar.offsetHeight : 0);
}
// Sections snap to sit just under the header; a section that has mostly slid behind it fades back.
let pastRaf = 0;
function markPast() {
  cancelAnimationFrame(pastRaf);
  pastRaf = requestAnimationFrame(() => {
    const H = headerHeight();
    document.documentElement.style.scrollPaddingTop = `${H + 16}px`;
    $$(".page.active .card").forEach((c) => {
      if (c.parentElement.closest(".card")) return;
      // Panels with controls (sliders, toggles) never fade: they stay fully readable while in use.
      if (c.classList.contains("sticky") || c.querySelector("input, .seg")) { c.classList.remove("past"); return; }
      const r = c.getBoundingClientRect();
      // A tall card (a memo, a long table) stays readable until less than half a screen of it is left.
      c.classList.toggle("past", H - r.top > Math.min(r.height * 0.4, 220) && r.bottom - H < window.innerHeight * 0.5);
    });
  });
}
window.addEventListener("scroll", markPast, { passive: true });
window.addEventListener("resize", markPast);

function revealCards() {
  markPast();
  if (!revealer) return;
  $$(".page.active .card").forEach((c) => {
    if (c.parentElement.closest(".card") || c.classList.contains("reveal")) return;
    c.classList.add("reveal");
    revealer.observe(c);
  });
}

// ------------------------------------------------------------------ section line
// A thin rule with one dot per section; a half circle lifts over the current one
// and glides to whichever section is hovered or opened.
const DOT = 9.5, ARC = 16, LY = 22, EASE = 4;
const steps = { x: null, w: 0, over: null, raf: 0 };
const linePath = (x, h, w) => {
  const r = ARC, y = LY - EASE * (h / r);
  return `M0,${LY}L${Math.max(0, x - r - EASE)},${LY}Q${x - r},${LY} ${x - r},${y}A${r},${h} 0 0 1 ${x + r},${y}Q${x + r},${LY} ${Math.min(w, x + r + EASE)},${LY}L${w},${LY}`;
};

function drawSteps() {
  const box = $("#steps-in");
  const w = box.clientWidth;
  if (!w) return;
  const n = STOPS.length;
  const at = (i) => (w * (i + 0.5)) / n;
  if (w !== steps.w) {
    steps.w = w;
    const narrow = w < 760;
    $("#steps").classList.toggle("narrow", narrow);
    const x0 = at(Math.max(0, STOPS.findIndex((s) => s.id === S.page)));
    box.innerHTML = `<svg width="${w}" height="${LY + DOT + 3}" aria-hidden="true"><path class="rule" pathLength="1" d="${linePath(x0, ARC, w)}"></path>`
      + STOPS.slice(1).map((_, i) => `<path d="M${(at(i) + at(i + 1)) / 2 - 3},${LY - 5}l5,5l-5,5"></path>`).join("")
      + STOPS.map((_, i) => `<circle cx="${at(i)}" cy="${LY}" r="${narrow ? 7.5 : DOT}"></circle>`).join("")
      + "</svg>"
      + STOPS.map((s, i) => `<button style="left:${at(i)}px;max-width:${Math.floor(w / n) - 6}px" data-i="${i}" aria-label="${s.label}">${w / n < 64 ? s.tiny : w / n < 118 ? s.short : s.label}</button>`).join("");
    $$("button", box).forEach((b) => {
      const i = +b.dataset.i;
      b.addEventListener("click", () => { steps.over = null; location.hash = `#${STOPS[i].id}`; });
      b.addEventListener("pointerenter", (e) => { if (e.pointerType !== "touch") { steps.over = i; glide(); } });
      b.addEventListener("focus", (e) => { if (e.target.matches(":focus-visible")) { steps.over = i; glide(); } });
      b.addEventListener("blur", () => { steps.over = null; glide(); });
    });
    box.onpointerleave = () => { steps.over = null; glide(); };
    steps.x = x0;
  }
  const cur = STOPS.findIndex((s) => s.id === S.page);
  $$("button", box).forEach((b, i) => (i === cur ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current")));
  glide();
}

function glide() {
  const box = $("#steps-in"), w = steps.w, n = STOPS.length;
  const path = $("path.rule", box);
  if (!path) return;
  const cur = STOPS.findIndex((s) => s.id === S.page);
  const target = steps.over ?? cur;
  $$("circle", box).forEach((c, i) => c.classList.toggle("on", i === cur || i === steps.over));
  const to = (w * (target + 0.5)) / n;
  const from = steps.x ?? to;
  const put = (x, h) => { steps.x = x; path.setAttribute("d", linePath(x, h, w)); };
  cancelAnimationFrame(steps.raf);
  if (Math.abs(to - from) < 1 || matchMedia("(prefers-reduced-motion: reduce)").matches) return put(to, ARC);
  const t0 = performance.now(), ms = Math.min(620, 340 + Math.abs(to - from) * 0.35);
  const tick = (now) => {
    const t = Math.max(0, Math.min(1, (now - t0) / ms));
    const e = t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2;
    put(from + (to - from) * e, ARC * (1 - 0.6 * Math.sin(Math.PI * e)));
    if (t < 1) steps.raf = requestAnimationFrame(tick);
  };
  steps.raf = requestAnimationFrame(tick);
}

function pageNav() {
  const i = STOPS.findIndex((s) => s.id === S.page);
  const prev = STOPS[i - 1], next = STOPS[i + 1];
  const nav = $("#page-nav");
  if (S.page === "overview") { nav.innerHTML = ""; return; }
  nav.innerHTML = (prev ? `<button class="btn" data-go="${prev.id}" aria-label="Back to ${prev.label}"><span aria-hidden="true">←</span> ${prev.short}</button>` : "<span></span>")
    + (next ? `<button class="btn primary" data-go="${next.id}" aria-label="Next: ${next.label}">${next.label} <span aria-hidden="true">→</span></button>` : "");
}

const RENDER = {
  overview: () => {}, delivery: () => {}, summary: () => renderSummary(), market: () => renderMarket(), contracts: () => renderContracts(),
  portfolio: () => renderPortfolio(), risk: () => renderRisk(), hourly: () => renderHourly(), method: () => renderMethod(),
};

function renderAll() {
  Object.keys(RENDER).forEach((p) => S.dirty.add(p));
  renderPage(S.page);
}

function renderPage(p) {
  if (!window.Plotly) { setTimeout(() => renderPage(p), 100); return; }
  RENDER[p]();
  S.dirty.delete(p);
}

// ------------------------------------------------------------------ shared pieces
function tile(label, value, delta = "", tip = "", icon = "") {
  const info = tip ? `<span class="info" tabindex="0" data-tip="${escapeAttr(tip)}">i</span>` : "";
  return `<div class="tile${icon ? " has-ico" : ""}"><div class="label">${icon ? ico(icon) : ""}${label}${info}</div><div class="value">${value}</div><div class="delta">${delta}</div></div>`;
}
function escapeAttr(s) { return s.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;"); }
function deltaSpan(v, goodWhenNegative = true, fmt = Msigned) {
  const good = goodWhenNegative ? v < 0 : v > 0;
  return `<span class="${good ? "good" : "bad"}">${fmt(v)}</span>`;
}
function stratName(k) { return k === "Custom" ? "Your portfolio" : `${k}. ${S.dash.presets[k].short}`; }
function T() { return Charts.tokens(); }
function isDefaultTerms() { return termsKey(S.inputs) === termsKey(S.dash.defaults); }

function mixParts(p) {
  const fixed = p.solar_share + p.wind_share + p.swap_share;
  return [
    { k: "Solar VPPA", v: p.solar_share, c: "var(--s-B)" },
    { k: "Wind VPPA", v: p.wind_share, c: "var(--s-C)" },
    { k: "Block swap", v: p.swap_share, c: "var(--s-D)" },
    { k: "Floating (market)", v: Math.max(0, 1 - fixed), c: "var(--s-float)" },
  ];
}
function mixBar(p) {
  const parts = mixParts(p).filter((x) => x.v > 0);
  const total = parts.reduce((a, b) => a + b.v, 0);
  return `<div class="mix" role="img" aria-label="${parts.map((x) => `${x.k} ${pct(x.v)}`).join(", ")}">${parts.map((x) => `<span style="width:${(x.v / total) * 100}%;background:${x.c}"></span>`).join("")}</div>
    <div class="mix-legend">${parts.map((x) => `<span><span class="key" style="background:${x.c}"></span>${x.k} ${pct(x.v)}</span>`).join("")}</div>`;
}

// ------------------------------------------------------------------ 1. summary
function renderSummary() {
  const R = S.presetRes;
  const k = S.target;
  const r = R[k], a = R.A, d = R.D, d24 = R.D24;
  const p = S.dash.presets[k];
  const cvarCut = a.risk.cvar95 - r.risk.cvar95;
  const premium = r.risk.expected - a.risk.expected;
  const mvGrid = S.dash.frontier.market_value;
  const mvA = mvGrid.find((g) => g.solar_share === 0 && g.wind_share === 0 && g.swap_share === 0);
  const mvPick = S.dash.picks.market_value[k === "D" ? "balanced" : "balanced_hourly_cfe_floor"];
  const sizes = r.sizes_mw;
  const parts = [];
  if (sizes.solar) parts.push(`a <span class="hi">${mw(sizes.solar)}</span> solar VPPA`);
  if (sizes.wind) parts.push(`a <span class="hi">${mw(sizes.wind)}</span> wind VPPA`);
  if (sizes.swap) parts.push(`a <span class="hi">${mw(sizes.swap)}</span> fixed-price block swap`);
  const headline = k === "D" ? "Strategy D: wind VPPA plus a fixed-price block swap" : "Strategy D24: solar and wind VPPAs plus a block swap";
  const termsNote = isDefaultTerms() ? "" : `<p class="note">Using your contract terms from the PPA contract builder.</p>`;
  $("#reco").innerHTML = `<div class="eyebrow">Recommendation${k === "D24" ? " · 24/7 clean target" : " · 50% annual clean target"}</div>
    <h2>${headline}</h2>
    <p>Sign ${parts.join(", ").replace(/, ([^,]*)$/, " and $1")}. Expected 15-year cost is <span class="hi">${M(r.risk.expected)}</span>, <span class="hi">${M(premium)}</span> more than buying everything from the market, but the worst-5% average falls from <span class="hi">${M(a.risk.cvar95)}</span> to <span class="hi">${M(r.risk.cvar95)}</span>: <b><span class="hi">${M(cvarCut)}</span> less downside</b>.</p>
    ${mixBar(p)}
    <ul>
      <li>Price risk falls by <span class="hi">${pct(r.risk.hedge_effectiveness)}</span> (standard deviation of 15-year cost vs strategy A).</li>
      <li>Clean energy: <span class="hi">${pct(r.matching.annual_matching)}</span> annual and <span class="hi">${pct(r.matching.hourly_cfe)}</span> hourly matching.</li>
      <li>Most of the premium is the assumed strike price, not the hedge: at market-value strikes this structure costs about <span class="hi">${M(mvPick.expected - mvA.expected)}</span> more than strategy A.</li>
      ${r.matching.fixed_price_share > 1.001 ? `<li>Fixed-price volume is <span class="hi">${pct(r.matching.fixed_price_share)}</span> of annual load. The flat swap covers calm hours, so in windy hours the position is over-hedged and the excess settles financially at the hub. The optimizer accepts that because wind output and prices tend to move in opposite directions.</li>` : ""}
      ${k === "D" ? `<li>A 24/7 target (D24) adds solar and costs <span class="hi">${M(d24.risk.expected - d.risk.expected)}</span> more in expected PV.</li>` : `<li>Versus D (50% annual), the 24/7 target costs <span class="hi">${M(r.risk.expected - d.risk.expected)}</span> more and lifts hourly matching from <span class="hi">${pct(d.matching.hourly_cfe)}</span> to <span class="hi">${pct(r.matching.hourly_cfe)}</span>.</li>`}
    </ul>${termsNote}`;

  $("#summary-tiles").innerHTML = [
    tile("Expected 15-year cost", M(r.risk.expected), `${deltaSpan(premium)} vs A`, "Mean present value of net cost across 2,000 simulated futures, 2027 to 2041.", "cost"),
    tile("Worst-5% average (CVaR 95)", M(r.risk.cvar95), `${deltaSpan(-cvarCut)} vs A`, "Average 15-year PV cost in the 100 worst of 2,000 futures. The budget-at-risk number a CFO cares about.", "downside"),
    tile("Price risk reduction", pct(r.risk.hedge_effectiveness), "Hedge effectiveness", "1 − sd(portfolio PV cost) / sd(strategy A PV cost).", "shield"),
    tile("Levelized cost", `${usd(r.deterministic.levelized, 1)}/MWh`, `A: ${usd(a.deterministic.levelized, 1)}/MWh`, "Base-case PV cost ÷ PV of MWh consumed.", "tag"),
    tile("Hourly clean match", pct(r.matching.hourly_cfe), `Annual ${pct(r.matching.annual_matching)}`, "Σ min(clean MWh, load) each hour ÷ consumption.", "clock"),
    tile("Fixed-price share", pct(r.matching.fixed_price_share), `Floating ${pct(Math.max(0, 1 - r.matching.fixed_price_share))}`, "(Solar MWh + wind MWh + swap MWh) ÷ consumption. Above 100% means over-hedged in some hours.", "lock"),
  ].join("");

  frontierChart();
  strategyTable();
  risksAndAsks();
  renderWhy();
}

function frontierChart() {
  const t = T();
  const g = S.dash.frontier.assumed;
  const tgt = S.dash.clean_target;
  const meets = g.filter((x) => x.annual_matching >= tgt - 1e-9);
  const below = g.filter((x) => x.annual_matching < tgt - 1e-9);
  const pt = (arr, name, color, size, extra = {}) => ({
    type: "scatter", mode: "markers", name, x: arr.map((x) => x.expected / 1e6), y: arr.map((x) => x.cvar95 / 1e6),
    marker: { color, size, opacity: 0.45 }, hovertemplate: "Solar %{customdata[0]} · Wind %{customdata[1]} · Swap %{customdata[2]}<br>Expected $%{x:,.0f}M · CVaR $%{y:,.0f}M<extra></extra>",
    customdata: arr.map((x) => [pct(x.solar_share), pct(x.wind_share), pct(x.swap_share)]), ...extra,
  });
  const base = S.dash.results; // markers at base-case terms, matching the grid
  const strat = STRATS.map((k) => ({
    type: "scatter", mode: "markers+text", name: stratName(k), x: [base[k].risk.expected / 1e6], y: [base[k].risk.cvar95 / 1e6],
    text: [k], textposition: "top right", textfont: { color: t.text, size: 12 }, cliponaxis: false,
    marker: { color: t.s[k], size: 13, line: { color: t.surface, width: 2 } },
    hovertemplate: `${stratName(k)}<br>Expected $%{x:,.0f}M · CVaR $%{y:,.0f}M<extra></extra>`, showlegend: false,
  }));
  const traces = [pt(below, "Below clean target", t.text2, 5), pt(meets, "Meets 50% annual target", t.s.D, 5), ...strat];
  if (isDefaultTerms() && !matchingPreset()) {
    traces.push({ type: "scatter", mode: "markers+text", name: "Your portfolio", x: [S.result.risk.expected / 1e6], y: [S.result.risk.cvar95 / 1e6],
      text: ["You"], textposition: "bottom right", textfont: { color: t.text },
      marker: { color: t.s.Custom, size: 13, symbol: "diamond", line: { color: t.surface, width: 2 } }, showlegend: false,
      hovertemplate: "Your portfolio<br>Expected $%{x:,.0f}M · CVaR $%{y:,.0f}M<extra></extra>" });
  }
  Charts.plot("ch-frontier", traces, {
    xaxis: { title: { text: "Expected 15-year PV cost ($M)" }, tickprefix: "$" },
    yaxis: { title: { text: "CVaR 95 ($M)" }, tickprefix: "$" }, margin: { t: 60 },
    annotations: isDefaultTerms() ? [] : [{ text: "Shown at base-case contract terms", xref: "paper", yref: "paper", x: 1, y: 0, xanchor: "right", yanchor: "bottom", showarrow: false, font: { color: t.text2, size: 11 } }],
  }, {
    columns: ["Strategy", "Expected PV $M", "CVaR 95 $M"],
    rows: STRATS.map((k) => [stratName(k), base[k].risk.expected / 1e6, base[k].risk.cvar95 / 1e6]),
  });
}

function strategyTable() {
  const R = S.presetRes;
  const rows = [...STRATS];
  const custom = !matchingPreset();
  const head = `<tr><th>Strategy</th><th>Solar / wind / swap</th><th>Expected PV</th><th>CVaR 95</th><th>Levelized</th><th>Risk cut</th><th>P(hedge loses)</th><th>Annual</th><th>Hourly</th></tr>`;
  const row = (k, r, p) => `<tr class="${k === S.target ? "hl" : ""}"><td><span class="key" style="background:var(--s-${k === "Custom" ? "custom" : k})"></span>${stratName(k)}</td>
    <td>${Math.round(p.solar_share * 100)} / ${Math.round(p.wind_share * 100)} / ${Math.round(p.swap_share * 100)}%</td>
    <td>${M(r.risk.expected)}</td><td>${M(r.risk.cvar95)}</td><td>${usd(r.deterministic.levelized, 1)}</td>
    <td>${k === "A" ? "–" : pct(r.risk.hedge_effectiveness)}</td><td>${k === "A" ? "–" : pct(r.risk.prob_hedge_loses)}</td>
    <td>${pct(r.matching.annual_matching)}</td><td>${pct(r.matching.hourly_cfe)}</td></tr>`;
  let html = rows.map((k) => row(k, R[k], S.dash.presets[k])).join("");
  if (custom) html += row("Custom", S.result, S.inputs);
  $("#strategy-table").innerHTML = `<table><thead>${head}</thead><tbody>${html}</tbody></table>`;
}

function renderWhy() {
  const k = S.target, e = (S.dash.explain || {})[k];
  if (!e) { $("#why-card").style.display = "none"; return; }
  const sel = e.selected;
  const share = (r) => `${Math.round(r.solar_share * 100)} / ${Math.round(r.wind_share * 100)} / ${Math.round(r.swap_share * 100)}%`;
  const sd = (v) => Math.abs(v) < 0.5e6 ? "±$0M" : `${v > 0 ? "+" : "−"}$${Math.round(Math.abs(v) / 1e6).toLocaleString()}M`;
  const lam = e.lambda;
  const cap = (x) => x.charAt(0).toUpperCase() + x.slice(1);
  const cname = { "Minimum annual matching": "Annual matching target", "Minimum hourly CFE": "Hourly (24/7) matching floor",
    "Maximum fixed-price share (solar + wind + swap)": "Fixed-price cap (solar + wind + swap)", "Solar share lower bound": "Solar share at zero",
    "Wind share lower bound": "Wind share at zero", "Swap share lower bound": "Swap at zero", "Solar share upper bound": "Solar share at its maximum",
    "Wind share upper bound": "Wind share at its maximum", "Swap share upper bound": "Swap at its maximum" };
  const binding = e.constraints.filter((c) => c.binding).map((c) => {
    const lim = `${c.sense === ">=" ? "≥" : "≤"} ${pct(c.limit)}`;
    let txt = `<b>${cname[c.name] || c.name}</b> (${pct(c.value)}, limit ${lim}).`;
    if (c.relax_one_step !== undefined) txt += ` Relaxing it 5 points would lower the objective by <span class="hi">${M(-c.relax_one_step)}</span>; tightening it 5 points would raise it by <span class="hi">${M(c.tighten_one_step)}</span>.`;
    else if (c.name.startsWith("Solar share lower")) txt += " At these strikes the optimizer would hold less than zero solar if it could: solar adds cost and tail risk.";
    else if (c.name.startsWith("Maximum fixed")) txt += " The optimizer wants more fixed-price cover than the cap allows.";
    return `<li>${txt}</li>`;
  }).join("");
  const rname = (n) => n.replace(" (same constraints)", "").replace("Best score ignoring the clean-energy constraint", "Best with no clean target");
  const rej = e.rejected.filter((r) => !r.name.startsWith("Lowest CVaR")).map((r) => `<tr><td class="wrap">${rname(r.name)}</td>
    <td>${share(r)}</td><td>${M(r.expected)}</td><td>${M(r.cvar95)}</td><td>${sd(r.d_score)}</td><td class="wrap">${cap(r.why_rejected)}</td></tr>`).join("");
  const mv = (m) => cap(m.replace("-", "−"));
  const marg = e.marginal.map((r) => r.available
    ? `<tr><td>${mv(r.move)}</td><td>${sd(r.d_expected)}</td><td>${sd(r.d_cvar95)}</td><td>${sd(r.d_score)}</td><td class="wrap">${cap(r.why_rejected)}</td></tr>`
    : `<tr><td>${mv(r.move)}</td><td>–</td><td>–</td><td>–</td><td class="wrap">${cap(r.note)}</td></tr>`).join("");
  $("#why-card").style.display = "";
  $("#why-card").innerHTML = `<div class="card-head"><div><h2>${ico("answer")}Why the optimizer chose ${k}</h2><p class="sub">At the assumed (base-case) strikes. Every number is a 15-year present value across 2,000 futures.</p></div></div>
    <div class="why-grid">
      <div>
        <h3>Objective</h3>
        <p class="formula">minimize E[cost] + ${lam} × (CVaR 95 − E[cost])</p>
        <p class="why-note">The CFO pays up to ${Math.round(lam * 100)} cents of expected cost to remove $1 of tail cost above the average. ${k} scores <span class="hi">${M(sel.score)}</span>, the lowest of the <span class="hi">${e.n_feasible.toLocaleString()}</span> mixes (of ${e.n_candidates.toLocaleString()} tried) that meet the clean-energy ${k === "D24" ? "constraints" : "constraint"}.</p>
        <h3>Selected portfolio</h3>
        <p class="why-note">Solar / wind / swap <span class="hi">${share(sel)}</span> of load: expected <span class="hi">${M(sel.expected)}</span>, CVaR 95 <span class="hi">${M(sel.cvar95)}</span>, <span class="hi">${pct(sel.annual_matching)}</span> annual and <span class="hi">${pct(sel.hourly_cfe)}</span> hourly matching.</p>
      </div>
      <div>
        <h3>Binding constraints</h3>
        <ul class="risk-list">${binding}</ul>
      </div>
    </div>
    <h3>Rejected alternatives</h3>
    <div class="table-wrap"><table><thead><tr><th>Alternative</th><th>Solar / wind / swap</th><th>Expected</th><th>CVaR 95</th><th>Objective vs ${k}</th><th class="wrap">Why rejected</th></tr></thead><tbody>${rej}</tbody></table></div>
    <h3>Marginal change from ${k}, one step at a time</h3>
    <div class="table-wrap"><table><thead><tr><th>Move</th><th>Expected</th><th>CVaR 95</th><th>Objective</th><th class="wrap">Result</th></tr></thead><tbody>${marg}</tbody></table></div>
    <p class="why-note">No single feasible step lowers the objective, so ${k} is the best mix on the search grid. Full detail in <a href="https://github.com/sayalilamne/ppa-risk-engine/blob/main/docs/optimizer_explained.md" target="_blank" rel="noopener">optimizer_explained.md</a>.</p>`;
}

function risksAndAsks() {
  const R = S.presetRes, r = R[S.target], a = R.A;
  const be = r.break_even;
  const tor = S.dash.tornado_D;
  const swing = (name) => (tor.find((x) => x.input.startsWith(name)) || { swing: 0 }).swing;
  const lowGap = r.deterministic.pv_low - a.deterministic.pv_low;
  const phys = S.dash.physical_vs_virtual.find((x) => x.strategy === S.target) || S.dash.physical_vs_virtual[0];
  $("#key-risks").innerHTML = [
    `<li><b>Prices stay low.</b> If market prices run 30% below forecast for 15 years, the hedge costs <span class="hi">${M(lowGap)}</span> more than buying from the market. That is the price of certainty.</li>`,
    S.inputs.wind_strike > be.wind + 1
      ? `<li><b>Strike premium.</b> The assumed wind strike (${usd(S.inputs.wind_strike)}) is ${usd(S.inputs.wind_strike - be.wind, 0)}/MWh above its break-even of <span class="hi">${usd(be.wind, 1)}/MWh</span>. Real offers must be benchmarked before signing.</li>`
      : `<li><b>Strike realism.</b> The wind strike (${usd(S.inputs.wind_strike)}) is at or below its break-even of <span class="hi">${usd(be.wind, 1)}/MWh</span>. Developers rarely accept that; check it against their minimum strike.</li>`,
    `<li><b>Wind volume.</b> If wind output runs 10% below P50 for all 15 years, D's 15-year cost moves by about <span class="hi">${M(swing("Wind output") / 2)}</span>. In the simulations calm years also tend to have higher prices (correlation −0.3), which the fixed-price swap absorbs.</li>`,
    `<li><b>Basis.</b> VPPAs settle at SP15 but the site pays SCE prices, on average <span class="hi">$${S.dash.market.basis.mean_basis.toFixed(2)}/MWh</span> higher. Virtual contracts leave that spread unhedged.</li>`,
    `<li><b>Not modeled:</b> counterparty credit, collateral, project delays, and changes to CAISO market rules.</li>`,
  ].join("");
  $("#contract-asks").innerHTML = [
    `<li><b>Wind strike.</b> Each ±$10/MWh is worth <span class="hi">${M(swing("Wind strike") / 2)}</span> in 15-year PV. The single biggest lever.</li>`,
    `<li><b>Swap strike.</b> Each ±$5/MWh moves cost by <span class="hi">${M(swing("Swap strike") / 2)}</span>. Shop it across several counterparties.</li>`,
    `<li><b>Negative-price clause.</b> For solar, suspending settlement in negative hours raises the break-even strike from <span class="hi">$${S.dash.results.D.break_even.solar.toFixed(0)}</span> to about <span class="hi">$28/MWh</span> in the buyer's favor. Ask for "suspend" or a $0 floor.</li>`,
    `<li><b>Physical delivery or a hub-to-load basis swap.</b> Physical delivery cuts strategy ${phys.strategy}'s expected cost by <span class="hi">${M(phys.virtual_expected - phys.physical_expected)}</span> by removing basis on matched hours.</li>`,
    `<li><b>Volume terms.</b> Pay-as-produced puts output risk on the buyer. Ask for a P90 production guarantee or a shaped block.</li>`,
  ].join("");
}

// ------------------------------------------------------------------ 2. market
function renderMarket() {
  const m = S.dash.market, hub = m.summary["SP15 hub"], t = T();
  $("#market-tiles").innerHTML = [
    tile("Average SP15 price", `${usd(hub.mean, 1)}/MWh`, `Median ${usd(hub.median, 1)}`, "Simple average of 8,760 day-ahead hourly LMPs at the SP15 trading hub, 2025."),
    tile("Negative-price hours", hub.negative_hours.toLocaleString(), `${pct(hub.negative_hours / 8760)} of the year`, "Hours with a day-ahead SP15 price below $0/MWh. Almost all at midday in spring."),
    tile("Solar capture price", `${usd(hub.solar_capture_price, 1)}/MWh`, `${pct(hub.solar_capture_rate)} of average`, "Σ price × solar output ÷ Σ solar output. What a solar MWh actually earns."),
    tile("Wind capture price", `${usd(hub.wind_capture_price, 1)}/MWh`, `${pct(hub.wind_capture_rate)} of average`, "Σ price × wind output ÷ Σ wind output."),
    tile("Load-zone basis", `+${usd(m.basis.mean_basis, 2)}/MWh`, `SCE above SP15 in ${pct(m.basis.share_hours_load_above_hub)} of hours`, "Basis = SCE load-zone price − SP15 hub price, mostly congestion and losses."),
  ].join("");

  const z = m.heat_hub, flat = z.flat(), zmin = Math.min(...flat), zmax = Math.max(...flat);
  const hours = [...Array(24).keys()];
  Charts.plot("ch-heat", [{
    type: "heatmap", z, x: hours, y: MONTHS, colorscale: Charts.diverging(zmin, zmax), zmin, zmax, xgap: 2, ygap: 2,
    colorbar: { title: { text: "$/MWh", side: "right" }, thickness: 10, outlinewidth: 0, tickfont: { color: t.text2 } },
    hovertemplate: "%{y}, %{x}:00<br>$%{z:.1f}/MWh<extra></extra>",
  }], { xaxis: { title: { text: "Hour of day (local)" }, dtick: 2, showgrid: false }, yaxis: { autorange: "reversed", showgrid: false } },
  { columns: ["Month", ...hours.map((h) => `${h}:00`)], rows: z.map((r, i) => [MONTHS[i], ...r]) });

  Charts.plot("ch-capture", [
    { type: "scatter", mode: "lines+markers", name: "Hub average", x: MONTHS, y: m.monthly_hub, line: { color: t.s.A, width: 2 }, marker: { size: 6 } },
    { type: "scatter", mode: "lines+markers", name: "Wind capture", x: MONTHS, y: m.monthly_capture.wind, line: { color: t.s.C, width: 2 }, marker: { size: 6 } },
    { type: "scatter", mode: "lines+markers", name: "Solar capture", x: MONTHS, y: m.monthly_capture.solar, line: { color: t.s.B, width: 2 }, marker: { size: 6 } },
  ], { yaxis: { title: { text: "$/MWh" }, tickprefix: "$" }, hovermode: "x unified", margin: { t: 36 } });

  Charts.plot("ch-duration", [{ type: "scatter", mode: "lines", name: "SP15 price", x: m.duration.pct, y: m.duration.price, line: { color: "#2166ac", width: 2 },
    fill: "tozeroy", fillcolor: "rgba(67,147,195,0.14)", hovertemplate: "%{x:.0f}% of hours above $%{y:.1f}/MWh<extra></extra>" }],
  { xaxis: { title: { text: "% of hours" }, ticksuffix: "%" }, yaxis: { title: { text: "$/MWh" }, tickprefix: "$" }, showlegend: false });

  Charts.plot("ch-neg", [{ type: "bar", name: "Negative hours", x: MONTHS, y: m.monthly_neg_hours, marker: { color: t.s.D },
    text: m.monthly_neg_hours.map((v) => (v ? v : "")), textposition: "outside", textfont: { color: t.text2 }, cliponaxis: false,
    hovertemplate: "%{x}: %{y} hours<extra></extra>" }],
  { yaxis: { title: { text: "Hours" } }, showlegend: false, bargap: 0.45, margin: { t: 20 } });

  $("#market-notes").innerHTML = `
    <p><b>Solar's MWh is worth <span class="hi">${pct(hub.solar_capture_rate)}</span> of an average MWh.</b> Solar produces when everyone else's solar does, so it sells into the cheapest hours. A solar PPA at a strike well above <span class="hi">${usd(hub.solar_capture_price, 0)}</span> pays a premium every year.</p>
    <p><b>Wind earns close to the average price</b> (<span class="hi">${pct(hub.wind_capture_rate)}</span>) because it produces at night and in the evening ramp.</p>
    <p><b>Negative prices are a contract term, not a footnote.</b> With <span class="hi">${hub.negative_hours}</span> negative hours, a VPPA that settles every hour makes the buyer pay more than the strike at midday in spring.</p>
    <p><b>The site pays a premium over the hub.</b> The SCE load zone averaged <span class="hi">$${m.basis.mean_basis.toFixed(2)}/MWh</span> above SP15; hub-settled contracts do not hedge it.</p>`;
}

// ------------------------------------------------------------------ 3. contracts
function renderContracts() {
  const r = S.result, be = r.break_even, inp = S.inputs, t = T();
  $("#contract-tiles").innerHTML = [
    tile("Solar break-even strike", `${usd(be.solar, 1)}/MWh`, `Your strike ${usd(inp.solar_strike)} (${deltaSpan(inp.solar_strike - be.solar, true, (v) => `${v >= 0 ? "+" : "−"}$${Math.abs(v).toFixed(1)}`)})`, "Strike at which the PV of the VPPA's settlements is zero, under the chosen negative-price rule."),
    tile("Wind break-even strike", `${usd(be.wind, 1)}/MWh`, `Your strike ${usd(inp.wind_strike)} (${deltaSpan(inp.wind_strike - be.wind, true, (v) => `${v >= 0 ? "+" : "−"}$${Math.abs(v).toFixed(1)}`)})`, "Same, for a wind VPPA."),
    tile("Fair block swap strike", `${usd(be.swap, 1)}/MWh`, `Your strike ${usd(inp.swap_strike)}`, "PV-weighted average escalated hub price: the strike at which a flat block swap is expected to break even."),
  ].join("");

  const names = ["Solar VPPA", "Wind VPPA", "Block swap"];
  const yours = [inp.solar_strike, inp.wind_strike, inp.swap_strike];
  const bev = [be.solar, be.wind, be.swap];
  Charts.plot("ch-breakeven", [
    ...names.map((n, i) => ({ type: "scatter", mode: "lines", x: [bev[i], yours[i]], y: [n, n], line: { color: t.base, width: 2 }, showlegend: false, hoverinfo: "skip" })),
    { type: "scatter", mode: "markers", name: "Break-even strike", x: bev, y: names, marker: { color: t.s.A, size: 12, line: { color: t.surface, width: 2 } }, hovertemplate: "%{y} break-even $%{x:.1f}/MWh<extra></extra>" },
    { type: "scatter", mode: "markers", name: "Your strike", x: yours, y: names, marker: { color: t.s.D, size: 12, line: { color: t.surface, width: 2 } }, hovertemplate: "%{y} your strike $%{x:.0f}/MWh<extra></extra>" },
  ], { xaxis: { title: { text: "$/MWh" }, tickprefix: "$", rangemode: "tozero" }, yaxis: { autorange: "reversed", showgrid: false }, margin: { l: 90, t: 44 } },
  { columns: ["Contract", "Break-even $/MWh", "Your strike $/MWh"], rows: names.map((n, i) => [n, bev[i], yours[i]]) });

  const w = S.dash.market.sample_week;
  const rule = inp.negative_price_rule;
  const K = inp.solar_strike;
  const settle = w.hub.map((p, i) => {
    const g = w.solar[i] * 100;
    if (rule === "suspend" && p < 0) return 0;
    const pr = rule === "floor_zero" ? Math.max(p, 0) : p;
    return ((pr - K) * g) / 1000;
  });
  Charts.plot("ch-week", [
    { type: "scatter", mode: "lines", name: "SP15 hub price", x: w.t, y: w.hub, line: { color: t.s.A, width: 2 }, yaxis: "y", hovertemplate: "$%{y:.1f}/MWh<extra>Hub</extra>" },
    { type: "scatter", mode: "lines", name: "Solar strike", x: [w.t[0], w.t[w.t.length - 1]], y: [K, K], line: { color: t.s.D, width: 2, dash: "dot" }, yaxis: "y", hoverinfo: "skip" },
    { type: "bar", name: "Buyer receives ($k, 100 MW)", x: w.t, y: settle.map((v) => (v > 0 ? v : 0)), marker: { color: t.s.D }, yaxis: "y2", hovertemplate: "%{y:.1f} $k<extra>Buyer receives</extra>" },
    { type: "bar", name: "Buyer pays", x: w.t, y: settle.map((v) => (v < 0 ? v : 0)), marker: { color: t.s.Custom }, yaxis: "y2", hovertemplate: "%{y:.1f} $k<extra>Buyer pays</extra>" },
  ], {
    grid: { rows: 2, columns: 1, roworder: "top to bottom" },
    yaxis: { domain: [0.55, 1], title: { text: "$/MWh" }, tickprefix: "$" },
    yaxis2: { domain: [0, 0.42], title: { text: "$k per hour" }, gridcolor: t.grid, tickfont: { color: t.text2 }, zerolinecolor: t.base },
    xaxis: { anchor: "y2", type: "date", tickformat: "%a %b %d" }, hovermode: "x unified", bargap: 0, barmode: "relative", margin: { t: 34 },
  }, { columns: ["Hour", "Hub $/MWh", "Settlement $k (100 MW)"], rows: w.t.map((x, i) => [x, w.hub[i], settle[i]]) });

  const comp = r.deterministic.components, sz = r.sizes_mw;
  const rows = [];
  const tech = (k, label, strike) => {
    if (!sz[k]) return;
    rows.push(`<tr><td>${label}</td><td class="wrap">${inp[`${k}_structure`] === "physical" ? "Physical, delivered" : "Virtual, pay-as-produced"}</td><td>SP15 hub</td><td>${mw(sz[k])}</td><td>${usd(strike)}</td><td>${Math.round(r.annual_mwh[k] / 1000).toLocaleString()} GWh</td><td>${usd(r.break_even[k], 1)}</td><td>${M(-comp[k][0], 1)}</td></tr>`);
  };
  tech("solar", "Solar PPA", inp.solar_strike);
  tech("wind", "Wind PPA", inp.wind_strike);
  if (sz.swap) rows.push(`<tr><td>Block swap</td><td class="wrap">Financial, flat MW every hour</td><td>SP15 hub</td><td>${mw(sz.swap)}</td><td>${usd(inp.swap_strike)}</td><td>${Math.round(r.annual_mwh.swap / 1000).toLocaleString()} GWh</td><td>${usd(r.break_even.swap, 1)}</td><td>${M(-comp.swap[0], 1)}</td></tr>`);
  $("#contract-table").innerHTML = rows.length
    ? `<table><thead><tr><th>Contract</th><th>Structure</th><th>Settles at</th><th>Size</th><th>Strike</th><th>Volume / yr</th><th>Break-even</th><th class="wrap">Year-1 settlement</th></tr></thead><tbody>${rows.join("")}</tbody></table>
       <p class="note">A negative settlement is a payment by the buyer. It is offset by the market value of the power the buyer still buys from the grid.</p>`
    : `<p class="note">No contracts: this portfolio buys everything at the market price. Add shares on the Portfolio simulator page.</p>`;
}

// ------------------------------------------------------------------ 4. portfolio
function renderPortfolio() {
  const r = S.result, a = S.presetRes.A, t = T(), inp = S.inputs;
  const sz = r.sizes_mw;
  $("#alloc-note").textContent = `Sizes: solar ${mw(sz.solar || 0)}, wind ${mw(sz.wind || 0)}, swap ${mw(sz.swap || 0)} flat. Fixed-price share ${pct(r.matching.fixed_price_share)}${r.matching.fixed_price_share > 1 ? " (over-hedged: some hours sell surplus back)" : ""}.`;
  $("#portfolio-tiles").innerHTML = [
    tile("Expected 15-year cost", M(r.risk.expected), `${deltaSpan(r.risk.expected - a.risk.expected)} vs A`),
    tile("Worst-5% average", M(r.risk.cvar95), `${deltaSpan(r.risk.cvar95 - a.risk.cvar95)} vs A`),
    tile("Levelized cost", `${usd(r.deterministic.levelized, 1)}/MWh`, `A: ${usd(a.deterministic.levelized, 1)}`),
    tile("Hourly clean match", pct(r.matching.hourly_cfe), `Annual ${pct(r.matching.annual_matching)}`),
  ].join("");

  const yrs = r.deterministic.years;
  const unitTr = [
    { type: "scatter", mode: "lines", name: "A. Market only", x: yrs, y: r.deterministic.unit_cost_A, line: { color: t.s.A, width: 2 } },
  ];
  STRATS.slice(1).forEach((k) => unitTr.push({ type: "scatter", mode: "lines", name: stratName(k), x: yrs, y: S.presetRes[k].deterministic.unit_cost, line: { color: t.s[k], width: 1.5 }, opacity: 0.5 }));
  unitTr.push({ type: "scatter", mode: "lines+markers", name: "Your portfolio", x: yrs, y: r.deterministic.unit_cost, line: { color: t.s.Custom, width: 3 }, marker: { size: 6 } });
  Charts.plot("ch-unit", unitTr, { yaxis: { title: { text: "$/MWh consumed" }, tickprefix: "$" }, hovermode: "x unified", margin: { t: 50 } });

  const cats = [...STRATS.map(stratName), "Your portfolio"];
  const fixedRaw = [...STRATS.map((k) => S.presetRes[k].matching.fixed_price_share), r.matching.fixed_price_share];
  const fixed = fixedRaw.map((v) => Math.min(1, v));
  Charts.plot("ch-fixed", [
    { type: "bar", orientation: "h", name: "Fixed price", y: cats, x: fixed.map((v) => v * 100), marker: { color: t.s.D }, text: fixedRaw.map((v) => (v > 1.001 ? `${pct(v)} (over-hedged)` : pct(v))), textposition: "inside", insidetextanchor: "start", textfont: { color: "#fff", size: 11 }, hovertemplate: "%{y}: %{x:.0f}% fixed<extra></extra>" },
    { type: "bar", orientation: "h", name: "Floating (market)", y: cats, x: fixed.map((v) => (1 - v) * 100), marker: { color: t.s.Float }, hovertemplate: "%{y}: %{x:.0f}% floating<extra></extra>" },
  ], { barmode: "stack", xaxis: { ticksuffix: "%", range: [0, 100] }, yaxis: { autorange: "reversed", showgrid: false }, margin: { l: 150, t: 44 }, bargap: 0.3 },
  { columns: ["Strategy", "Fixed %", "Floating %"], rows: cats.map((c, i) => [c, fixed[i] * 100, (1 - fixed[i]) * 100]) });

  const c = r.deterministic.components;
  const items = [["Grid", c.grid[0]], ["Solar PPA", c.solar ? c.solar[0] : 0], ["Wind PPA", c.wind ? c.wind[0] : 0], ["Swap", c.swap[0]]];
  if (c.surplus_basis[0]) items.push(["Basis", c.surplus_basis[0]]);
  const shown = items.filter(([, v]) => Math.abs(v) > 1);
  // Floating bars (a waterfall drawn by hand) so each component gets its own color.
  const compColor = { Grid: t.s.Float, "Solar PPA": t.s.B, "Wind PPA": t.s.C, Swap: t.s.D, Basis: t.s.A };
  let run = 0;
  const bars = shown.map(([k, v]) => { const m = v / 1e6, base = m >= 0 ? run : run + m; run += m; return { k, base, h: Math.abs(m), m }; });
  bars.push({ k: "Net", base: 0, h: c.net[0] / 1e6, m: c.net[0] / 1e6, total: true });
  Charts.plot("ch-components", [{
    type: "bar", x: bars.map((b) => b.k), base: bars.map((b) => b.base), y: bars.map((b) => b.h),
    marker: { color: bars.map((b) => (b.total ? t.s.D24 : compColor[b.k] || t.s.A)) },
    text: bars.map((b) => (b.total ? `$${b.m.toFixed(0)}M` : `${b.m >= 0 ? "+" : "−"}$${Math.abs(b.m).toFixed(0)}M`)),
    textposition: "outside", cliponaxis: false, textfont: { color: t.text2 },
    customdata: bars.map((b) => b.m), hovertemplate: "%{x}: %{customdata:,.1f} $M<extra></extra>",
  }], { yaxis: { title: { text: "$M, year 1" }, tickprefix: "$", rangemode: "tozero" }, showlegend: false, margin: { t: 24 }, bargap: 0.25 },
  { columns: ["Item", "Year-1 $M (cost +)"], rows: [...shown.map((x) => [x[0], x[1] / 1e6]), ["Net cost", c.net[0] / 1e6]] });

  const sc = [...STRATS.map((k) => [stratName(k), S.presetRes[k].deterministic, t.s[k]]), ["Your portfolio", r.deterministic, t.s.Custom]];
  Charts.plot("ch-scen", [
    ...sc.map(([n, d, col]) => ({ type: "scatter", mode: "lines", x: [d.pv_low / 1e6, d.pv_high / 1e6], y: [n, n], line: { color: col, width: 6 }, opacity: 0.35, showlegend: false, hoverinfo: "skip" })),
    { type: "scatter", mode: "markers", name: "Low (× 0.7)", x: sc.map((x) => x[1].pv_low / 1e6), y: sc.map((x) => x[0]), marker: { symbol: "line-ns-open", size: 14, color: t.text2, line: { width: 2 } }, hovertemplate: "%{y} low: $%{x:,.0f}M<extra></extra>" },
    { type: "scatter", mode: "markers", name: "Base", x: sc.map((x) => x[1].pv_cost / 1e6), y: sc.map((x) => x[0]), marker: { size: 11, color: sc.map((x) => x[2]), line: { color: t.surface, width: 2 } }, hovertemplate: "%{y} base: $%{x:,.0f}M<extra></extra>" },
    { type: "scatter", mode: "markers", name: "High (× 1.5)", x: sc.map((x) => x[1].pv_high / 1e6), y: sc.map((x) => x[0]), marker: { symbol: "line-ns-open", size: 14, color: t.text, line: { width: 2 } }, hovertemplate: "%{y} high: $%{x:,.0f}M<extra></extra>" },
  ], { xaxis: { title: { text: "15-year PV cost ($M)" }, tickprefix: "$" }, yaxis: { autorange: "reversed", showgrid: false }, margin: { l: 150, t: 30 } },
  { columns: ["Strategy", "Low $M", "Base $M", "High $M"], rows: sc.map(([n, d]) => [n, d.pv_low / 1e6, d.pv_cost / 1e6, d.pv_high / 1e6]) });
}

// ------------------------------------------------------------------ 5. risk
function renderRisk() {
  const r = S.result, a = S.presetRes.A, t = T();
  const rk = r.risk;
  $("#risk-tiles").innerHTML = [
    tile("Expected PV cost", M(rk.expected), `A: ${M(a.risk.expected)}`, "Mean of 2,000 simulated 15-year present values."),
    tile("VaR 95", M(rk.var95), `A: ${M(a.risk.var95)}`, "95th percentile of PV cost: 1 future in 20 costs more than this."),
    tile("CVaR 95", M(rk.cvar95), `${deltaSpan(rk.cvar95 - a.risk.cvar95)} vs A`, "Average PV cost of the worst 5% of futures (beyond VaR)."),
    tile("Hedge value", Msigned(rk.hedge_value_mean), `5th to 95th pct: ${Msigned(rk.hedge_value_p05)} to ${Msigned(rk.hedge_value_p95)}`, "PV cost of A − PV cost of this portfolio, path by path. Positive = the hedge saved money."),
    tile("Chance the hedge costs money", pct(rk.prob_hedge_loses), "Share of futures where A was cheaper", "Share of the 2,000 paths in which buying from the market would have been cheaper."),
    tile("Risk reduction", pct(rk.hedge_effectiveness), "vs standard deviation of A", "1 − sd(portfolio) / sd(A)."),
  ].join("");

  const bins = rk.hist_bins, mids = bins.slice(0, -1).map((b, i) => (b + bins[i + 1]) / 2e6);
  const n = rk.hist.reduce((x, y) => x + y, 0);
  const share = (h) => h.map((v) => (v / n) * 100);
  const ymax = Math.max(...share(rk.hist), ...share(rk.hist_A)) * 1.1;
  Charts.plot("ch-hist", [
    { type: "bar", name: "A. Market only", x: mids, y: share(rk.hist_A), marker: { color: t.s.A }, opacity: 0.85, hovertemplate: "$%{x:,.0f}M: %{y:.1f}% of futures<extra>A</extra>" },
    { type: "bar", name: "Your portfolio", x: mids, y: share(rk.hist), marker: { color: t.s.Custom }, opacity: 0.8, hovertemplate: "$%{x:,.0f}M: %{y:.1f}% of futures<extra>Yours</extra>" },
    { type: "scatter", mode: "lines+text", x: [a.risk.cvar95 / 1e6, a.risk.cvar95 / 1e6], y: [0, ymax], line: { color: t.text2, width: 1.5, dash: "dash" }, text: ["", "CVaR A"], textposition: "top center", textfont: { color: t.text2 }, showlegend: false, hoverinfo: "skip" },
    { type: "scatter", mode: "lines+text", x: [rk.cvar95 / 1e6, rk.cvar95 / 1e6], y: [0, ymax], line: { color: t.text, width: 1.5, dash: "dash" }, text: ["", "CVaR yours"], textposition: "top center", textfont: { color: t.text }, showlegend: false, hoverinfo: "skip" },
  ], { barmode: "overlay", bargap: 0.05, xaxis: { title: { text: "15-year PV cost ($M); the last bar includes every higher cost" }, tickprefix: "$" }, yaxis: { title: { text: "% of futures" }, ticksuffix: "%", range: [0, ymax * 1.08] }, margin: { t: 40 } },
  { columns: ["PV cost bin $M", "A % of futures", "Yours % of futures"], rows: mids.map((x, i) => [x, share(rk.hist_A)[i], share(rk.hist)[i]]) });

  const yrs = r.deterministic.years;
  const band = (res, col, name) => [
    { type: "scatter", mode: "lines", x: yrs, y: res.risk.annual_p95.map((v) => v / 1e6), line: { width: 0 }, showlegend: false, hoverinfo: "skip" },
    { type: "scatter", mode: "lines", x: yrs, y: res.risk.annual_p05.map((v) => v / 1e6), line: { width: 0 }, fill: "tonexty", fillcolor: hexA(col, 0.14), showlegend: false, hoverinfo: "skip" },
    { type: "scatter", mode: "lines", name, x: yrs, y: res.risk.annual_p50.map((v) => v / 1e6), line: { color: col, width: 2 }, customdata: yrs.map((_, i) => [res.risk.annual_p05[i] / 1e6, res.risk.annual_p95[i] / 1e6]), hovertemplate: `${name}: median $%{y:.0f}M (5–95%: $%{customdata[0]:.0f}M to $%{customdata[1]:.0f}M)<extra></extra>` },
  ];
  Charts.plot("ch-fan", [...band(a, t.s.A, "A. Market only"), ...band(r, t.s.Custom, "Your portfolio")],
    { yaxis: { title: { text: "Annual net cost ($M)" }, tickprefix: "$" }, hovermode: "x unified", margin: { t: 36 } },
    { columns: ["Year", "A p5", "A median", "A p95", "Yours p5", "Yours median", "Yours p95"], rows: yrs.map((y, i) => [String(y), a.risk.annual_p05[i] / 1e6, a.risk.annual_p50[i] / 1e6, a.risk.annual_p95[i] / 1e6, r.risk.annual_p05[i] / 1e6, r.risk.annual_p50[i] / 1e6, r.risk.annual_p95[i] / 1e6]) });

  const at = S.dash.attribution_std;
  const drivers = [["price", "Price", t.s.D24], ["volume", "Volume", t.s.B], ["basis", "Basis", t.s.C]];
  Charts.plot("ch-attr", drivers.map(([k, name, col]) => ({ type: "bar", name, x: at.map((x) => x.strategy), y: at.map((x) => x[k] / 1e6), marker: { color: col }, hovertemplate: `%{x} ${name}: $%{y:.1f}M<extra></extra>` })),
    { barmode: "group", bargap: 0.3, bargroupgap: 0.08, yaxis: { title: { text: "Std dev, $M" }, tickprefix: "$" }, margin: { t: 36 } },
    { columns: ["Strategy", "Price $M", "Volume $M", "Basis $M"], rows: at.map((x) => [x.strategy, x.price / 1e6, x.volume / 1e6, x.basis / 1e6]) });

  const tor = S.dash.tornado_D.filter((x) => x.swing > 1).slice().reverse();
  Charts.plot("ch-tornado", [
    { type: "bar", orientation: "h", name: "Input lower", y: tor.map((x) => x.input), x: tor.map((x) => x.low_case / 1e6), marker: { color: t.s.D }, hovertemplate: "%{y}, lower: %{x:+.0f} $M<extra></extra>" },
    { type: "bar", orientation: "h", name: "Input higher", y: tor.map((x) => x.input), x: tor.map((x) => x.high_case / 1e6), marker: { color: t.s.Custom }, hovertemplate: "%{y}, higher: %{x:+.0f} $M<extra></extra>" },
  ], { barmode: "overlay", xaxis: { title: { text: "Change in PV cost ($M)" }, zeroline: true }, yaxis: { showgrid: false }, margin: { l: 210, t: 36 }, bargap: 0.35 },
  { columns: ["Input", "Lower $M", "Higher $M", "Swing $M"], rows: tor.slice().reverse().map((x) => [x.input, x.low_case / 1e6, x.high_case / 1e6, x.swing / 1e6]) });

  const pv = S.dash.physical_vs_virtual;
  const xcat = [pv.flatMap((x) => [x.strategy, x.strategy]), pv.flatMap(() => ["Expected", "CVaR 95"])];
  Charts.plot("ch-phys", [
    { type: "bar", name: "Virtual", x: xcat, y: pv.flatMap((x) => [x.virtual_expected / 1e6, x.virtual_cvar95 / 1e6]), marker: { color: t.s.D24 }, hovertemplate: "Virtual %{x}: $%{y:,.0f}M<extra></extra>" },
    { type: "bar", name: "Physical", x: xcat, y: pv.flatMap((x) => [x.physical_expected / 1e6, x.physical_cvar95 / 1e6]), marker: { color: t.s.C }, hovertemplate: "Physical %{x}: $%{y:,.0f}M<extra></extra>" },
  ], { barmode: "group", bargap: 0.3, yaxis: { title: { text: "15-year PV ($M)" }, tickprefix: "$" }, margin: { t: 36 } },
  { columns: ["Strategy", "Virtual expected", "Physical expected", "Virtual CVaR 95", "Physical CVaR 95"], rows: pv.map((x) => [x.strategy, x.virtual_expected / 1e6, x.physical_expected / 1e6, x.virtual_cvar95 / 1e6, x.physical_cvar95 / 1e6]) });
}

function hexA(hex, a) {
  const h = hex.replace("#", "");
  const n = parseInt(h.length === 3 ? h.split("").map((c) => c + c).join("") : h, 16);
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
}

// ------------------------------------------------------------------ 6. hourly
function renderHourly() {
  const r = S.result, mt = r.matching, t = T();
  $("#hourly-tiles").innerHTML = [
    tile("Annual matching", pct(mt.annual_matching), "Clean MWh ÷ consumption", "Contracted solar and wind output over the year ÷ annual consumption."),
    tile("Hourly (24/7) matching", pct(mt.hourly_cfe), `${pct(Math.max(0, mt.annual_matching - mt.hourly_cfe))} lost to timing`, "Σ min(clean MWh, load) each hour ÷ consumption."),
    tile("Surplus clean energy", pct(mt.surplus_share), "Generated above load in its hour", "Clean MWh produced in hours when it exceeds the load. Counts for annual but not hourly matching."),
    tile("Unmatched load", pct(1 - mt.hourly_cfe), "Met by grid power in the same hour", "1 − hourly matching. Block swaps fix price but not carbon."),
  ].join("");

  const i = S.month - 1, hours = [...Array(24).keys()];
  const d = mt.avg_day;
  Charts.plot("ch-day", [
    { type: "scatter", mode: "lines", name: "Solar", x: hours, y: d.solar[i], stackgroup: "g", line: { color: t.s.B, width: 1 }, fillcolor: hexA(t.s.B, 0.55), hovertemplate: "%{y:.0f} MW<extra>Solar</extra>" },
    { type: "scatter", mode: "lines", name: "Wind", x: hours, y: d.wind[i], stackgroup: "g", line: { color: t.s.C, width: 1 }, fillcolor: hexA(t.s.C, 0.55), hovertemplate: "%{y:.0f} MW<extra>Wind</extra>" },
    { type: "scatter", mode: "lines", name: "Data center load", x: hours, y: d.load[i], line: { color: t.text, width: 2.5 }, hovertemplate: "%{y:.0f} MW<extra>Load</extra>" },
  ], { xaxis: { title: { text: `Hour of day (local), ${MONTHS[i]} average` }, dtick: 2 }, yaxis: { title: { text: "MW" }, rangemode: "tozero" }, hovermode: "x unified", margin: { t: 36 } });

  const z = mt.cfe_heat.map((row) => row.map((v) => v * 100));
  Charts.plot("ch-cfe", [{
    type: "heatmap", z, x: hours, y: MONTHS, colorscale: Charts.SEQ, zmin: 0, zmax: 100, xgap: 2, ygap: 2,
    colorbar: { title: { text: "% matched", side: "right" }, thickness: 10, outlinewidth: 0, ticksuffix: "%", tickfont: { color: t.text2 } },
    hovertemplate: "%{y}, %{x}:00<br>%{z:.0f}% of load matched<extra></extra>",
  }], { xaxis: { title: { text: "Hour of day (local)" }, dtick: 2, showgrid: false }, yaxis: { autorange: "reversed", showgrid: false } },
  { columns: ["Month", ...hours.map((h) => `${h}:00`)], rows: z.map((row, k) => [MONTHS[k], ...row]) });
}

// ------------------------------------------------------------------ 7. method
function renderMethod() {
  renderAssumptions();
  const dq = S.dash.data_quality.checks || [];
  const tbl = document.createElement("table");
  tbl.innerHTML = "<thead><tr><th>Check</th><th>Result</th><th class='wrap'>Detail</th></tr></thead>";
  const tb = tbl.createTBody();
  dq.forEach((c) => {
    const tr = tb.insertRow();
    tr.insertCell().textContent = c.name;
    tr.insertCell().textContent = c.passed ? "✓ Passed" : "✗ Failed";
    const td = tr.insertCell(); td.className = "wrap"; td.textContent = c.detail;
  });
  $("#dq-table").replaceChildren(tbl);
}

function renderAssumptions() {
  const q = ($("#assump-search").value || "").toLowerCase();
  const rows = S.dash.assumptions.filter((a) => !q || Object.values(a).join(" ").toLowerCase().includes(q));
  const tbl = document.createElement("table");
  tbl.className = "left";
  tbl.innerHTML = "<thead><tr><th>ID</th><th class='wrap'>Parameter</th><th>Value</th><th>Unit</th><th>Tag</th><th class='wrap'>Source</th></tr></thead>";
  const tb = tbl.createTBody();
  rows.forEach((a) => {
    const tr = tb.insertRow();
    [a.id, a.parameter, a.value, a.unit, a.tag, a.source].forEach((v, i) => {
      const td = tr.insertCell();
      td.textContent = v;
      if (i === 1 || i === 5) td.className = "wrap";
      if (i === 4) { td.textContent = ""; const s = document.createElement("span"); s.className = "tag"; s.textContent = v; td.appendChild(s); }
    });
  });
  $("#assump-table").replaceChildren(tbl);
}

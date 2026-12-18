// Plotly helpers styled from the CSS design tokens (editorial style: hairline grid, Inter labels, no chart junk).
// Every chart card can flip to a table view of the same numbers (accessibility).

const Charts = (() => {
  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

  function tokens() {
    return {
      surface: css("--surface"), text: css("--text"), text2: css("--text-2"),
      grid: css("--hairline"), base: css("--baseline"), accent: css("--accent"),
      font: css("--font"),
      s: { A: css("--s-A"), B: css("--s-B"), C: css("--s-C"), D: css("--s-D"), D24: css("--s-D24"), Custom: css("--s-custom"), Float: css("--s-float") },
    };
  }

  function layout(extra = {}) {
    const t = tokens();
    const axis = {
      gridcolor: t.grid, linecolor: t.base, zerolinecolor: t.base, tickcolor: t.base,
      tickfont: { color: t.text2, size: 12 }, title: { font: { color: t.text2, size: 12 } },
      automargin: true, ticks: "", showline: false,
    };
    const base = {
      font: { family: t.font, color: t.text, size: 12 },
      paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)",
      margin: { l: 56, r: 16, t: 8, b: 44 },
      title: { font: { family: t.font } },
      xaxis: { ...axis }, yaxis: { ...axis },
      legend: { orientation: "h", x: 0, y: 1.02, yanchor: "bottom", font: { color: t.text2, size: 12 }, bgcolor: "rgba(0,0,0,0)" },
      hoverlabel: { bgcolor: "#111", bordercolor: "#111", font: { color: "#fff", family: t.font, size: 12 } },
      bargap: 0.35, transition: { duration: 250, easing: "cubic-in-out" },
    };
    return deepMerge(base, extra);
  }

  function deepMerge(a, b) {
    const out = { ...a };
    for (const [k, v] of Object.entries(b)) {
      out[k] = v && typeof v === "object" && !Array.isArray(v) && a[k] && typeof a[k] === "object" ? deepMerge(a[k], v) : v;
    }
    return out;
  }

  const config = { displayModeBar: false, responsive: true };

  // el: element id. table: optional {columns: [...], rows: [[...]]} for the table view.
  function plot(id, traces, lay = {}, table = null) {
    const el = document.getElementById(id);
    if (!el) return;
    // eslint-disable-next-line no-undef
    Plotly.react(el, traces, layout(lay), config);
    const card = el.closest(".card");
    if (card) renderTable(card, table || autoTable(traces));
  }

  function autoTable(traces) {
    const xs = traces[0] && traces[0].x;
    if (!xs || traces.some((tr) => tr.type === "heatmap")) return null;
    const columns = ["", ...traces.filter((t) => t.showlegend !== false || t.name).map((t) => t.name || "value")];
    const rows = xs.map((x, i) => [x, ...traces.filter((t) => t.showlegend !== false || t.name).map((t) => (t.y ? t.y[i] : ""))]);
    return { columns, rows };
  }

  function renderTable(card, table) {
    const host = card.querySelector(".data-table");
    if (!host || !table) return;
    const tbl = document.createElement("table");
    const thead = tbl.createTHead().insertRow();
    table.columns.forEach((c) => { const th = document.createElement("th"); th.textContent = c; thead.appendChild(th); });
    const tb = tbl.createTBody();
    table.rows.forEach((r) => {
      const tr = tb.insertRow();
      r.forEach((v) => { tr.insertCell().textContent = typeof v === "number" ? fmtNum(v) : v; });
    });
    host.replaceChildren(tbl);
  }

  function fmtNum(v) {
    if (!isFinite(v)) return "";
    const a = Math.abs(v);
    if (a >= 1e6) return v.toLocaleString(undefined, { maximumFractionDigits: 0 });
    if (a >= 100) return v.toLocaleString(undefined, { maximumFractionDigits: 1 });
    return v.toLocaleString(undefined, { maximumFractionDigits: 3 });
  }

  // Sequential light-to-navy blue ramp and a red-white-blue diverging ramp centred on $0 (see docs/color_palette.md).
  const SEQ = [[0, "#f7f7f7"], [0.2, "#d1e5f0"], [0.45, "#92c5de"], [0.65, "#4393c3"], [0.85, "#2166ac"], [1, "#053061"]];
  function diverging(zmin, zmax) {
    const z0 = Math.max(0, Math.min(1, -zmin / (zmax - zmin)));
    return [[0, "#053061"], [z0 * 0.35, "#2166ac"], [z0 * 0.75, "#92c5de"], [z0, "#f7f7f7"], [z0 + (1 - z0) * 0.25, "#fddbc7"], [z0 + (1 - z0) * 0.55, "#f4a582"], [z0 + (1 - z0) * 0.8, "#d6604d"], [1, "#b2182b"]];
  }

  return { tokens, layout, plot, SEQ, diverging, renderTable };
})();

window.Charts = Charts;

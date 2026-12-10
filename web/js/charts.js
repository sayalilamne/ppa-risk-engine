// Plotly helpers styled from the CSS design tokens, so light and dark mode share one code path.
// Every chart card can flip to a table view of the same numbers (accessibility).

const Charts = (() => {
  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

  function tokens() {
    return {
      surface: css("--surface"), text: css("--text"), text2: css("--text-2"),
      grid: css("--hairline"), base: css("--baseline"), accent: css("--accent"),
      font: css("--font"),
      s: { A: css("--s-A"), B: css("--s-B"), C: css("--s-C"), D: css("--s-D"), D24: css("--s-D24"), Custom: css("--s-custom") },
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
      xaxis: { ...axis }, yaxis: { ...axis },
      legend: { orientation: "h", x: 0, y: 1.02, yanchor: "bottom", font: { color: t.text2, size: 12 }, bgcolor: "rgba(0,0,0,0)" },
      hoverlabel: { bgcolor: t.surface, bordercolor: t.grid, font: { color: t.text, family: t.font, size: 12 } },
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

  // Sequential blue ramp and a blue-gray-red diverging ramp (validated reference palette).
  const SEQ = [[0, "#cce3fd"], [0.25, "#84b9f3"], [0.5, "#338ced"], [0.75, "#1b64be"], [1, "#0e3d7e"]];
  function diverging(zmin, zmax, dark) {
    const mid = dark ? "#383838" : "#efefef";
    const z0 = Math.max(0, Math.min(1, -zmin / (zmax - zmin)));
    return [[0, "#1b64be"], [z0 * 0.5, "#84b9f3"], [z0, mid], [z0 + (1 - z0) * 0.5, "#f4a3a3"], [1, "#c62828"]];
  }

  return { tokens, layout, plot, SEQ, diverging, renderTable };
})();

window.Charts = Charts;

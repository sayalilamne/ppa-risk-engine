// Runs the project's own Python engine (src/ppa_engine) in the browser with Pyodide.
// The page shows precomputed results at once; the live engine loads in the background
// and then re-evaluates whenever an input changes.

const PYODIDE_VERSION = "0.26.4";
const PY_FILES = ["__init__.py", "contracts.py", "portfolio.py", "finance.py", "risk.py", "timeindex.py", "web.py"];

const Engine = {
  ready: false,
  py: null,
  evalFn: null,
  onStatus: () => {},

  async boot() {
    try {
      this.onStatus("loading", "Loading Python engine");
      await loadScript(`https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/pyodide.js`);
      // eslint-disable-next-line no-undef
      const py = await loadPyodide({ indexURL: `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/` });
      this.onStatus("loading", "Loading numpy and pandas");
      await py.loadPackage(["numpy", "pandas"]);
      this.onStatus("loading", "Mounting model code and data");
      py.FS.mkdirTree("/app/ppa_engine");
      py.FS.mkdirTree("/app/data");
      await Promise.all([
        ...PY_FILES.map((f) => mount(py, `src/ppa_engine/${f}`, `/app/ppa_engine/${f}`)),
        mount(py, "web/data/hourly_2025.csv", "/app/data/hourly.csv"),
        mount(py, "web/data/mc_aggregates.npz", "/app/data/mc.npz", true),
        mount(py, "web/data/meta.json", "/app/data/meta.json"),
      ]);
      py.runPython(`
import sys
sys.path.insert(0, "/app")
from ppa_engine import web
web.boot("/app/data/hourly.csv", "/app/data/mc.npz", "/app/data/meta.json")
`);
      this.evalFn = py.globals.get("web").evaluate_json;
      this.py = py;
      this.ready = true;
      this.onStatus("ready", "Live Python engine");
    } catch (err) {
      console.error(err);
      this.onStatus("error", "Engine offline: showing precomputed results");
    }
  },

  evaluate(inputs, bins) {
    if (!this.ready) return null;
    const out = this.evalFn(JSON.stringify(inputs), JSON.stringify(bins || null));
    return JSON.parse(out);
  },
};

function loadScript(src) {
  return new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = src;
    s.onload = resolve;
    s.onerror = () => reject(new Error(`could not load ${src}`));
    document.head.appendChild(s);
  });
}

async function mount(py, url, path, binary = false) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`fetch failed: ${url}`);
  const data = binary ? new Uint8Array(await res.arrayBuffer()) : await res.text();
  py.FS.writeFile(path, data);
}

window.Engine = Engine;

"""Step 4: export everything the dashboard needs to web/data/.

Usage: python scripts/build_dashboard_data.py   (run after run_risk.py)
Writes
  web/data/hourly_2025.csv     slim reference-year table for the in-browser engine
  web/data/mc_aggregates.npz   Monte Carlo building blocks (2,000 paths x 15 years)
  web/data/meta.json           finance inputs the blocks were built with, defaults
  web/data/dashboard.json      precomputed results: presets, market analysis, frontier,
                               attribution, tornado, assumptions, data quality
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from ppa_engine import market, risk, strategies, web  # noqa: E402
from ppa_engine.timeindex import add_local_fields  # noqa: E402
from run_risk import ASSUMPTIONS, risk_inputs  # noqa: E402

OUT = ROOT / "web/data"
PRESET_LABELS = {
    "A": ("Business as usual", "100% market purchases"),
    "B": ("Fixed-price solar", "Market + solar VPPA"),
    "C": ("Diversified", "Market + solar and wind VPPAs"),
    "D": ("Risk-optimized", "Optimizer pick, 50% annual clean target"),
    "D24": ("Risk-optimized 24/7", "Optimizer pick, 60% hourly clean target"),
}


def presets(a: dict) -> dict:
    s = lambda k: float(a[k])  # noqa: E731
    shares = {
        "A": (0, 0, 0), "B": (s("A35"), 0, 0), "C": (s("A36"), s("A37"), 0),
        "D": (s("A38"), s("A39"), s("A40")), "D24": (s("A57"), s("A58"), s("A59")),
    }
    return {k: {"name": k, "short": PRESET_LABELS[k][0], "label": PRESET_LABELS[k][1],
                "solar_share": v[0], "wind_share": v[1], "swap_share": v[2]} for k, v in shares.items()}


def market_block(df: pd.DataFrame, a: dict) -> dict:
    d = add_local_fields(df)
    summ = market.summary(d, float(a["A22"]))
    hm = market.hour_month_matrix(d)
    mp_hub = market.monthly_profile(d)
    mp_load = market.monthly_profile(d, "load_lmp")
    dc = market.duration_curve(d["hub_lmp"])
    idx = np.linspace(0, len(dc) - 1, 300).astype(int)
    neg_by_hour = d.assign(neg=d["hub_lmp"] < 0).groupby("hour_local")["neg"].sum()
    return {
        "summary": {k: {i: float(v) for i, v in col.items()} for k, col in summ.items()},
        "basis": market.basis_summary(d),
        "heat_hub": hm.T.round(2).values.tolist(),                    # 12 x 24
        "monthly_hub": mp_hub["mean"].round(2).tolist(),
        "monthly_load": mp_load["mean"].round(2).tolist(),
        "monthly_neg_hours": mp_hub["negative_hours"].astype(int).tolist(),
        "neg_hours_by_hour": neg_by_hour.astype(int).tolist(),
        "duration": {"pct": dc.index[idx].round(2).tolist(), "price": dc.values[idx].round(2).tolist()},
        "monthly_capture": {
            t: d.groupby("month").apply(lambda g, t=t: market.capture_price(g["hub_lmp"], g[f"{t}_mw_per_mw"]))
            .round(2).tolist() for t in ("solar", "wind")},
        "avg_day_hub": d.groupby("hour_local")["hub_lmp"].mean().round(2).tolist(),
        "avg_day_solar": d.groupby("hour_local")["solar_mw_per_mw"].mean().round(4).tolist(),
        "avg_day_wind": d.groupby("hour_local")["wind_mw_per_mw"].mean().round(4).tolist(),
        "sample_week": sample_week(d),
    }


def sample_week(d: pd.DataFrame) -> dict:
    """A spring week (many negative midday prices) for the settlement explainer."""
    w = d[(d["local_time"] >= "2025-04-07") & (d["local_time"] < "2025-04-14")]
    return {"t": w["local_time"].dt.strftime("%Y-%m-%d %H:00").tolist(),
            "hub": w["hub_lmp"].round(2).tolist(),
            "solar": w["solar_mw_per_mw"].round(4).tolist(),
            "wind": w["wind_mw_per_mw"].round(4).tolist()}


def main() -> None:
    a = strategies.load_assumptions(ASSUMPTIONS)
    df = pd.read_csv(ROOT / f"data/processed/hourly_{a['A01']}.csv", index_col=0, parse_dates=True)
    f = strategies.finance_inputs(a)
    r = risk_inputs(a)
    OUT.mkdir(parents=True, exist_ok=True)

    # ---- in-browser engine inputs
    cols = ["hub_lmp", "load_lmp", "solar_mw_per_mw", "wind_mw_per_mw", "load_mw"]
    df[cols].round(4).to_csv(OUT / f"hourly_{a['A01']}.csv")
    m = risk.Market(df)
    agg = risk.aggregates(m, f, risk.draw(r, f), f.adder, rules=web.RULES)
    np.savez_compressed(OUT / "mc_aggregates.npz", **web.pack_aggregates(agg))
    defaults_inputs = {
        "solar_share": float(a["A38"]), "wind_share": float(a["A39"]), "swap_share": float(a["A40"]),
        "solar_strike": float(a["A26"]), "wind_strike": float(a["A27"]), "swap_strike": float(a["A34"]),
        "strike_escalator": float(a["A28"]), "negative_price_rule": str(a["A33"]),
        "solar_structure": "virtual", "wind_structure": "virtual",
        "discount_rate": f.discount_rate, "price_escalation": f.price_escalation,
        "scenario_low": float(a["A41"]), "scenario_high": float(a["A42"]), "alpha": r.alpha,
    }
    meta = {"finance_inputs": f.__dict__,
            "defaults": {"solar_degradation": float(a["A31"]), "wind_degradation": float(a["A32"]),
                         "inputs": defaults_inputs},
            "n_paths": r.n_paths, "seed": r.seed}
    (OUT / "meta.json").write_text(json.dumps(meta, indent=1))

    # ---- precomputed results with the same engine (reloaded from the saved files)
    eng = web.Engine.from_files(str(OUT / f"hourly_{a['A01']}.csv"), str(OUT / "mc_aggregates.npz"),
                                str(OUT / "meta.json"))
    pre = presets(a)
    # Histogram bins shared by every portfolio: from below the cheapest path to the
    # 99th percentile of strategy A; anything above lands in the last bin.
    f_ = eng.finance(eng.defaults["inputs"])
    base = eng.base_pv(f_)
    lo = 0.6 * float(base.min())
    hi = float(np.quantile(base, 0.99)) * 1.15
    bins = np.linspace(lo, hi, 101).tolist()
    results = {k: eng.evaluate(v, bins) for k, v in pre.items()}

    rr = json.loads((ROOT / "outputs/risk/risk_results.json").read_text())
    reg = pd.read_csv(ASSUMPTIONS, dtype=str, keep_default_na=False)
    dq = json.loads((ROOT / f"data/processed/data_quality_{a['A01']}.json").read_text())
    dash = {
        "reference_year": int(a["A01"]),
        "defaults": defaults_inputs,
        "hist_bins": bins,
        "presets": pre,
        "results": results,
        "market": market_block(df, a),
        "frontier": {k: [{x: row[x] for x in ("solar_share", "wind_share", "swap_share", "expected",
                                              "cvar95", "annual_matching", "hourly_cfe", "efficient")}
                         for row in g] for k, g in rr["frontier"].items()},
        "picks": rr["picks"],
        "attribution_std": rr["attribution_std"],
        "physical_vs_virtual": rr["physical_vs_virtual"],
        "shape_cost": rr["shape_cost"],
        "tornado_D": rr["tornado_D"],
        "explain": json.loads((ROOT / "outputs/risk/optimizer_explained.json").read_text()),
        "strike_terms": rr["strike_terms"],
        "risk_inputs": rr["risk_inputs"],
        "clean_target": float(a["A53"]), "hourly_floor": float(a["A56"]),
        "assumptions": reg.to_dict(orient="records"),
        "data_quality": dq,
        "load": {"peak_mw": float(df["load_mw"].max()), "avg_mw": float(df["load_mw"].mean()),
                 "annual_mwh": float(df["load_mw"].sum())},
    }
    (OUT / "dashboard.json").write_text(json.dumps(dash, default=float, separators=(",", ":")))
    for k, v in results.items():
        print(k, round(v["deterministic"]["pv_cost"] / 1e6, 1), round(v["risk"]["expected"] / 1e6, 1),
              round(v["risk"]["cvar95"] / 1e6, 1), round(v["matching"]["hourly_cfe"], 3))
    for p in sorted(OUT.iterdir()):
        print(p.name, round(p.stat().st_size / 1e6, 2), "MB")


if __name__ == "__main__":
    main()

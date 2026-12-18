"""Step 3: Monte Carlo risk engine, physical vs virtual, risk attribution and optimizer.

Usage: python scripts/run_risk.py   (also re-runs step 2 so its outputs use the optimized D)
Reads  data/processed/hourly_<year>.csv, data/assumptions/assumptions.csv
Writes outputs/risk/*.csv, outputs/risk/risk_results.json, risk charts, and sets
       strategy D's shares (A38-A40) and D24's (A57-A59, with the hourly CFE floor) in the assumptions register to the optimizer's
       balanced choice, so step 2's cash flows use the optimized mix.
"""
from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from ppa_engine import excel_export, optimizer, risk, risk_charts, sensitivity, strategies  # noqa: E402
from ppa_engine.contracts import VPPA  # noqa: E402
from ppa_engine.finance import break_even_strike  # noqa: E402

ASSUMPTIONS = ROOT / "data/assumptions/assumptions.csv"


def risk_inputs(a: dict) -> risk.RiskInputs:
    return risk.RiskInputs(
        n_paths=int(a["A43"]), seed=int(a["A44"]), price_level_vol=float(a["A45"]),
        intraday_vol_sd=float(a["A46"]), erosion_rate_max=float(a["A47"]), basis_sd=float(a["A48"]),
        solar_volume_sd=float(a["A49"]), wind_volume_sd=float(a["A50"]),
        wind_price_corr=float(a["A51"]), alpha=float(a["A52"]))


def fair_swap_strike(m: risk.Market, f) -> float:
    num = sum(f.discount_factor(y) * m.hub.sum() * f.price_factor(y) for y in f.years())
    den = sum(f.discount_factor(y) * len(m.hub) for y in f.years())
    return num / den


def hist(x: np.ndarray, bins: np.ndarray) -> list[int]:
    return np.histogram(x, bins=bins)[0].tolist()


def main() -> None:
    a = strategies.load_assumptions(ASSUMPTIONS)
    df = pd.read_csv(ROOT / f"data/processed/hourly_{a['A01']}.csv", index_col=0, parse_dates=True)
    f = strategies.finance_inputs(a)
    r = risk_inputs(a)
    m = risk.Market(df)
    rule = str(a["A33"])

    d = risk.draw(r, f)
    agg = risk.aggregates(m, f, d, f.adder, rules=("none", "floor_zero", "suspend"))

    # ---------------- optimizer at assumed strikes and at market-value strikes
    assumed = optimizer.ContractTerms(float(a["A26"]), float(a["A27"]), float(a["A34"]), float(a["A28"]),
                                      float(a["A31"]), float(a["A32"]), rule)
    be_solar = break_even_strike(df, VPPA("solar", 1, 0, assumed.escalator, assumed.solar_degradation, rule), f)
    be_wind = break_even_strike(df, VPPA("wind", 1, 0, assumed.escalator, assumed.wind_degradation, rule), f)
    fair = replace(assumed, solar_strike=be_solar, wind_strike=be_wind, swap_strike=fair_swap_strike(m, f))
    shares = np.round(np.arange(0, 0.61, 0.05), 2)
    swaps = np.round(np.arange(0, 0.81, 0.1), 2)
    target, lam, cap = float(a["A53"]), float(a["A54"]), float(a["A55"])
    grids, picks = {}, {}
    for name, terms in (("assumed", assumed), ("market_value", fair)):
        g = optimizer.grid_search(agg, m, f, terms, shares, shares, swaps, cap, r.alpha)
        grids[name] = g
        picks[name] = {obj: optimizer.choose(g, obj, lam, target).to_dict()
                       for obj in ("min_cost", "min_risk", "balanced")}
        picks[name]["balanced_hourly_cfe_floor"] = optimizer.choose(g, "balanced", lam, target, float(a["A56"])).to_dict()
    best = picks["assumed"]["balanced"]

    # ---------------- write D's optimized shares back to the register
    reg = pd.read_csv(ASSUMPTIONS, dtype=str, keep_default_na=False)
    for rid, key in (("A38", "solar_share"), ("A39", "wind_share"), ("A40", "swap_share")):
        reg.loc[reg["id"] == rid, "value"] = f"{float(best[key]):.2f}"
        reg.loc[reg["id"] == rid, "source"] = "Optimizer: balanced objective with clean-energy target (step 3)"
        reg.loc[reg["id"] == rid, "tag"] = "model output"
    best24 = picks["assumed"]["balanced_hourly_cfe_floor"]
    for rid, key in (("A57", "solar_share"), ("A58", "wind_share"), ("A59", "swap_share")):
        reg.loc[reg["id"] == rid, "value"] = f"{float(best24[key]):.2f}"
    reg.to_csv(ASSUMPTIONS, index=False)
    a = strategies.load_assumptions(ASSUMPTIONS)
    ports = strategies.build(df, a)
    
    # ---------------- strategy risk metrics, virtual and physical
    pvs = {p.name: risk.pv(risk.portfolio_costs(agg, p, f), f) for p in ports}
    annual = {p.name: risk.portfolio_costs(agg, p, f) for p in ports}
    base = pvs["A"]
    metrics = pd.DataFrame({k: risk.risk_metrics(v, base, r.alpha) for k, v in pvs.items()}).T
    metrics["year1_p50"] = [float(np.median(annual[k][:, 0])) for k in metrics.index]
    metrics["year1_p95"] = [float(np.quantile(annual[k][:, 0], 0.95)) for k in metrics.index]
    metrics["worst_year_p95"] = [float(np.quantile(annual[k].max(axis=1), 0.95)) for k in metrics.index]

    phys_rows = {}
    for p in ports[1:]:
        x = risk.pv(risk.portfolio_costs(agg, p, f, physical=True, m=m), f)
        v = pvs[p.name]
        phys_rows[p.name] = {"virtual_expected": v.mean(), "virtual_cvar95": risk.var_cvar(v, r.alpha)[1],
                             "physical_expected": x.mean(), "physical_cvar95": risk.var_cvar(x, r.alpha)[1]}
    phys = pd.DataFrame(phys_rows).T

    # ---------------- attribution: one driver at a time
    attr = {}
    for drv, kw in (("price", dict(volume_on=False, basis_on=False)),
                    ("volume", dict(price_on=False, basis_on=False)),
                    ("basis", dict(price_on=False, volume_on=False))):
        dd = risk.draw(replace(r, **kw), f)
        aa = risk.aggregates(m, f, dd, f.adder)
        attr[drv] = {p.name: float(risk.pv(risk.portfolio_costs(aa, replace_rule(p), f), f).std()) for p in ports}
    attr = pd.DataFrame(attr)
    f1 = f.price_factor(1)
    shape_rows = [{"strategy": p.name, **risk.shape_cost(m, c, f1)} for p in ports for c in p.vppas]
    basis_rows = [{"strategy": p.name, "basis_cost_year1": risk.basis_cost(m, p, f1)} for p in ports]

    # ---------------- sensitivity for D
    torn = sensitivity.tornado(df, ports[3], f)

    # ---------------- outputs
    out = ROOT / "outputs/risk"
    out.mkdir(parents=True, exist_ok=True)
    metrics.round(2).to_csv(out / "risk_metrics.csv")
    phys.round(0).to_csv(out / "physical_vs_virtual.csv")
    attr.round(0).to_csv(out / "risk_attribution.csv")
    pd.DataFrame(shape_rows).round(2).to_csv(out / "shape_cost.csv", index=False)
    pd.DataFrame(basis_rows).round(0).to_csv(out / "basis_cost.csv", index=False)
    torn.round(0).to_csv(out / "tornado_D.csv", index=False)
    for k, g in grids.items():
        g.round(4).to_csv(out / f"optimizer_grid_{k}.csv", index=False)
    lo = min(v.min() for v in pvs.values())
    hi = max(v.max() for v in pvs.values())
    bins = np.linspace(lo, hi, 61)
    (out / "risk_results.json").write_text(json.dumps({
        "risk_inputs": r.__dict__,
        "strike_terms": {"assumed": assumed.__dict__, "market_value": fair.__dict__},
        "metrics": metrics.reset_index(names="strategy").to_dict(orient="records"),
        "physical_vs_virtual": phys.reset_index(names="strategy").to_dict(orient="records"),
        "attribution_std": attr.reset_index(names="strategy").to_dict(orient="records"),
        "shape_cost": shape_rows, "basis_cost": basis_rows,
        "tornado_D": torn.to_dict(orient="records"),
        "picks": picks,
        "histogram": {"bins": bins.tolist(), **{k: hist(v, bins) for k, v in pvs.items()}},
        "frontier": {k: g[["solar_share", "wind_share", "swap_share", "expected", "cvar95",
                           "annual_matching", "hourly_cfe", "efficient"]].to_dict(orient="records")
                     for k, g in grids.items()},
    }, indent=1, default=float))

    import run_finance
    run_finance.main()
    excel_export.add_risk_sheet(ROOT / "outputs/finance/ppa_financial_model.xlsx", metrics, phys, attr, picks)

    ch = ROOT / "outputs/charts"
    risk_charts.distributions(pvs, metrics, ch)
    pk = {k: (metrics.loc[k, "expected"], metrics.loc[k, "cvar95"]) for k in metrics.index}
    risk_charts.frontier(grids["assumed"], pk, ch, "frontier_assumed_strikes.png",
                         "Cost vs risk at assumed strikes: D is the lowest-risk mix meeting the clean target",
                         target)
    fv = picks["market_value"]
    pk2 = {"A": (grids["market_value"].query("solar_share==0 and wind_share==0 and swap_share==0")["expected"].iloc[0],
                 grids["market_value"].query("solar_share==0 and wind_share==0 and swap_share==0")["cvar95"].iloc[0]),
           "Balanced": (fv["balanced"]["expected"], fv["balanced"]["cvar95"])}
    if abs(fv["min_risk"]["expected"] - fv["balanced"]["expected"]) < 1:
        pk2["Balanced (also min risk)"] = pk2.pop("Balanced")
    else:
        pk2["Min risk"] = (fv["min_risk"]["expected"], fv["min_risk"]["cvar95"])
    risk_charts.frontier(grids["market_value"], pk2, ch, "frontier_market_value_strikes.png",
                         "Cost vs risk at market-value strikes: hedging cuts risk almost for free", target)
    risk_charts.hedge_value(base, pvs["D"], "D", ch)
    risk_charts.attribution(attr, ch)
    risk_charts.tornado(torn, "D", ch)
    import explain_optimizer
    explain_optimizer.main()
    excel_export.add_optimizer_sheet(ROOT / "outputs/finance/ppa_financial_model.xlsx",
                                     json.loads((out / "optimizer_explained.json").read_text()))
    risk_charts.physical_vs_virtual(phys, ch)

    pd.set_option("display.width", 200)
    print((metrics[["expected", "std", "var95", "cvar95", "hedge_value_mean", "prob_hedge_loses",
                    "hedge_effectiveness"]] / [1e6, 1e6, 1e6, 1e6, 1e6, 1, 1]).round(3))
    for k, pk_ in picks.items():
        for obj, row in pk_.items():
            print(k, obj, {x: round(row[x], 3) if x.endswith("share") or x in ("annual_matching", "hourly_cfe")
                           else round(row[x] / 1e6, 1) for x in ("solar_share", "wind_share", "swap_share",
                                                                 "expected", "cvar95", "annual_matching", "hourly_cfe")})
    print((phys / 1e6).round(1))
    print((attr / 1e6).round(1))
    print(torn.assign(swing=torn.swing / 1e6)[["input", "swing"]].round(1).to_string(index=False))


def replace_rule(p):
    """Attribution runs compute only the 'none' rule; map contracts onto it."""
    return replace(p, vppas=tuple(replace(c, negative_price_rule="none") for c in p.vppas))


if __name__ == "__main__":
    main()

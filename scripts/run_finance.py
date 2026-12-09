"""Step 2: settle strategies A-D hourly, build 15-year cash flows and export results.

Usage: python scripts/run_finance.py
Reads  data/processed/hourly_2025.csv, data/assumptions/assumptions.csv
Writes outputs/finance/strategy_summary.csv, annual_cashflows.csv,
       break_even_strikes.csv, results.json, ppa_financial_model.xlsx, charts
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402

from ppa_engine import excel_export, finance, finance_charts, strategies  # noqa: E402
from ppa_engine.contracts import VPPA  # noqa: E402
from ppa_engine.timeindex import add_local_fields  # noqa: E402


def main() -> None:
    a = strategies.load_assumptions(ROOT / "data/assumptions/assumptions.csv")
    df = pd.read_csv(ROOT / f"data/processed/hourly_{a['A01']}.csv", index_col=0, parse_dates=True)
    df = add_local_fields(df)
    f = strategies.finance_inputs(a)
    ports = strategies.build(df, a)
    scen = {"low": float(a["A41"]), "high": float(a["A42"])}
    summary, flows = finance.compare(df, ports, f, scen)

    be = []
    for p in ports:
        for c in p.vppas:
            for rule in ("none", "floor_zero", "suspend"):
                c2 = VPPA(c.technology, c.size_mw, c.strike, c.escalator, c.degradation, rule)
                be.append({"strategy": p.name, "technology": c.technology, "size_mw": c.size_mw,
                           "strike": c.strike, "negative_price_rule": rule,
                           "break_even_strike": finance.break_even_strike(df, c2, f)})
    be = pd.DataFrame(be)
    be_unique = be.drop_duplicates(["technology", "negative_price_rule"])[
        ["technology", "strike", "negative_price_rule", "break_even_strike"]]

    out = ROOT / "outputs/finance"
    out.mkdir(parents=True, exist_ok=True)
    summary.round(4).to_csv(out / "strategy_summary.csv")
    pd.concat(flows, names=["strategy"]).round(2).to_csv(out / "annual_cashflows.csv")
    be_unique.round(2).to_csv(out / "break_even_strikes.csv", index=False)
    contracts = [{"strategy": p.name, "technology": c.technology, "structure": c.structure,
                  "size_mw": round(c.size_mw, 1), "strike": c.strike,
                  "negative_price_rule": c.negative_price_rule} for p in ports for c in p.vppas]
    contracts += [{"strategy": p.name, "technology": "block swap", "structure": "financial swap",
                   "size_mw": round(p.swap.mw, 1), "strike": p.swap.strike} for p in ports if p.swap]
    pd.DataFrame(contracts).to_csv(out / "contracts.csv", index=False)
    (out / "results.json").write_text(json.dumps({
        "finance_inputs": f.__dict__, "scenarios": scen,
        "summary": summary.reset_index().to_dict(orient="records"),
        "contracts": contracts,
        "break_even_strikes": be_unique.to_dict(orient="records"),
        "annual": {k: v.reset_index().to_dict(orient="records") for k, v in flows.items()},
    }, indent=1, default=float))
    excel_export.write(out / "ppa_financial_model.xlsx", a, f, ports, flows, be_unique)
    finance_charts.all_charts(summary, flows, be_unique, df, ports, f, ROOT / "outputs/charts")
    cols = ["pv_cost", "levelized_cost", "pv_vs_A", "pv_cost_low", "pv_cost_high", "pv_range",
            "annual_matching", "hourly_cfe"]
    print(summary[cols].round(3).to_string())
    print(be_unique.round(2).to_string(index=False))


if __name__ == "__main__":
    main()

"""One-at-a-time sensitivity (tornado) on 15-year PV cost, base case."""
from __future__ import annotations

from dataclasses import replace

import pandas as pd

from .contracts import BlockSwap, VPPA
from .finance import FinanceInputs, annual_cashflows, summarize
from .portfolio import Portfolio


def _restrike(p: Portfolio, tech: str, delta: float) -> Portfolio:
    if tech == "swap":
        if p.swap is None:
            return p
        return replace(p, swap=replace(p.swap, strike=p.swap.strike + delta))
    return replace(p, vppas=tuple(replace(c, strike=c.strike + delta) if c.technology == tech else c
                                  for c in p.vppas))


def _rescale_gen(df: pd.DataFrame, tech: str, factor: float) -> pd.DataFrame:
    out = df.copy()
    out[f"{tech}_mw_per_mw"] = out[f"{tech}_mw_per_mw"] * factor
    return out


def tornado(df: pd.DataFrame, p: Portfolio, f: FinanceInputs) -> pd.DataFrame:
    base = summarize(annual_cashflows(df, p, f))["pv_cost"]
    cases = [
        ("Solar strike +/- $10/MWh", lambda s: (df, _restrike(p, "solar", 10 * s), f)),
        ("Wind strike +/- $10/MWh", lambda s: (df, _restrike(p, "wind", 10 * s), f)),
        ("Swap strike +/- $5/MWh", lambda s: (df, _restrike(p, "swap", 5 * s), f)),
        ("Market escalation +/- 1 pt", lambda s: (df, p, replace(f, price_escalation=f.price_escalation + 0.01 * s))),
        ("Discount rate +/- 1 pt", lambda s: (df, p, replace(f, discount_rate=f.discount_rate + 0.01 * s))),
        ("Price level +/- 20%", lambda s: (df, p, f, 1 + 0.2 * s)),
        ("Wind output +/- 10% (P50 vs P90-like)", lambda s: (_rescale_gen(df, "wind", 1 + 0.1 * s), p, f)),
        ("Solar output +/- 5%", lambda s: (_rescale_gen(df, "solar", 1 + 0.05 * s), p, f)),
    ]
    rows = []
    for name, fn in cases:
        vals = {}
        for s in (-1, 1):
            args = fn(s)
            scen = args[3] if len(args) == 4 else 1.0
            vals[s] = summarize(annual_cashflows(args[0], args[1], args[2], scen))["pv_cost"]
        rows.append({"input": name, "low_case": vals[-1] - base, "high_case": vals[1] - base,
                     "swing": abs(vals[1] - vals[-1])})
    return pd.DataFrame(rows).sort_values("swing", ascending=False).reset_index(drop=True)

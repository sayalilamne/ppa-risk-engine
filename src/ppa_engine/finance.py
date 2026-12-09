"""15-year cash flows, present value and levelized cost.

Future prices are the reference-year hourly shape scaled by escalation:
    P(t, y) = P_ref(t) x (1 + g) ^ (calendar_year(y) - reference_year)
Contract strikes escalate from contract year 1: K(y) = K x (1 + e) ^ (y - 1).
Cash flows are discounted at end of year: DF(y) = 1 / (1 + r) ^ y.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .contracts import VPPA
from .portfolio import Portfolio, matching, settle_year


@dataclass(frozen=True)
class FinanceInputs:
    reference_year: int = 2025
    start_year: int = 2027          # first contract (commercial operation) year
    term_years: int = 15
    discount_rate: float = 0.075
    price_escalation: float = 0.025
    adder: float = 0.0              # non-energy $/MWh, equal for all strategies

    def years(self) -> range:
        return range(1, self.term_years + 1)

    def price_factor(self, y: int, scenario: float = 1.0) -> float:
        calendar = self.start_year + y - 1
        return scenario * (1 + self.price_escalation) ** (calendar - self.reference_year)

    def discount_factor(self, y: int) -> float:
        return 1 / (1 + self.discount_rate) ** y


def annual_cashflows(df: pd.DataFrame, p: Portfolio, f: FinanceInputs, scenario: float = 1.0) -> pd.DataFrame:
    rows = []
    for y in f.years():
        h = settle_year(df, p, y, f.price_factor(y, scenario), f.adder)
        row = {
            "contract_year": y,
            "calendar_year": f.start_year + y - 1,
            "load_mwh": h["load_mwh"].sum(),
            "grid_cost": h["grid_cost"].sum(),
            "solar_vppa": h.get("solar_vppa", pd.Series(0.0)).sum(),
            "wind_vppa": h.get("wind_vppa", pd.Series(0.0)).sum(),
            "swap": h["swap_settlement"].sum(),
            "net_cost": h["net_cost"].sum(),
            "clean_gen_mwh": h["clean_gen_mwh"].sum(),
            "discount_factor": f.discount_factor(y),
        }
        if y == 1:
            row.update(matching(h))
        rows.append(row)
    cf = pd.DataFrame(rows).set_index("contract_year")
    cf["pv_net_cost"] = cf["net_cost"] * cf["discount_factor"]
    cf["unit_cost"] = cf["net_cost"] / cf["load_mwh"]
    return cf


def summarize(cf: pd.DataFrame) -> dict:
    pv_cost = float(cf["pv_net_cost"].sum())
    pv_mwh = float((cf["load_mwh"] * cf["discount_factor"]).sum())
    return {
        "pv_cost": pv_cost,
        "levelized_cost": pv_cost / pv_mwh,
        "year1_cost": float(cf["net_cost"].iloc[0]),
        "year1_unit_cost": float(cf["unit_cost"].iloc[0]),
        "nominal_15yr_cost": float(cf["net_cost"].sum()),
        "annual_matching": float(cf["annual_matching"].iloc[0]),
        "hourly_cfe": float(cf["hourly_cfe"].iloc[0]),
    }


def break_even_strike(df: pd.DataFrame, c: VPPA, f: FinanceInputs, scenario: float = 1.0) -> float:
    """Strike at which the PV of a VPPA's settlements is zero.

    Solves sum_y DF_y x sum_t (P_ref,t,y - K x (1+e)^(y-1)) x G_t,y = 0 for K.
    For a flat strike it is the PV-weighted capture price of the project.
    """
    from .contracts import reference_price
    num = den = 0.0
    for y in f.years():
        hub = df["hub_lmp"].to_numpy() * f.price_factor(y, scenario)
        p, settles = reference_price(hub, c.negative_price_rule)
        g = df[f"{c.technology}_mw_per_mw"].to_numpy() * c.output_factor(y) * settles
        num += f.discount_factor(y) * float((p * g).sum())
        den += f.discount_factor(y) * (1 + c.escalator) ** (y - 1) * float(g.sum())
    return num / den


def compare(df: pd.DataFrame, portfolios: list[Portfolio], f: FinanceInputs,
            scenarios: dict[str, float] | None = None) -> tuple[pd.DataFrame, dict[str, pd.DataFrame]]:
    """Summary table per strategy (base case + price scenarios) and the annual cash flows."""
    scenarios = scenarios or {}
    rows, flows = [], {}
    base = None
    for p in portfolios:
        cf = annual_cashflows(df, p, f)
        flows[p.name] = cf
        s = {"strategy": p.name, "label": p.label, **summarize(cf)}
        for sname, mult in scenarios.items():
            s[f"pv_cost_{sname}"] = summarize(annual_cashflows(df, p, f, mult))["pv_cost"]
        rows.append(s)
    out = pd.DataFrame(rows).set_index("strategy")
    base = out["pv_cost"].iloc[0]
    out["pv_vs_A"] = out["pv_cost"] - base
    for sname in scenarios:
        out[f"pv_vs_A_{sname}"] = out[f"pv_cost_{sname}"] - out[f"pv_cost_{sname}"].iloc[0]
    if scenarios:
        cols = [f"pv_cost_{s}" for s in scenarios] + ["pv_cost"]
        out["pv_range"] = out[cols].max(axis=1) - out[cols].min(axis=1)
    return out, flows

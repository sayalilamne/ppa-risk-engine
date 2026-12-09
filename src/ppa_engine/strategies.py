"""Build strategies A-D (and D24, the 24/7 variant of D) and finance inputs from the assumptions register."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from .contracts import BlockSwap, VPPA
from .finance import FinanceInputs
from .portfolio import Portfolio, size_for_share


def load_assumptions(path: Path) -> dict[str, str]:
    a = pd.read_csv(path).set_index("id")["value"]
    return a.to_dict()


def finance_inputs(a: dict) -> FinanceInputs:
    return FinanceInputs(
        reference_year=int(a["A01"]), start_year=int(a["A30"]), term_years=int(a["A23"]),
        discount_rate=float(a["A24"]), price_escalation=float(a["A25"]), adder=float(a["A29"]),
    )


def build(df: pd.DataFrame, a: dict) -> list[Portfolio]:
    load_mwh = float(df["load_mw"].sum())
    solar_yield = float(df["solar_mw_per_mw"].sum())
    wind_yield = float(df["wind_mw_per_mw"].sum())
    rule = str(a["A33"])

    def solar(share):
        return VPPA("solar", size_for_share(share, load_mwh, solar_yield), float(a["A26"]),
                    float(a["A28"]), float(a["A31"]), rule)

    def wind(share):
        return VPPA("wind", size_for_share(share, load_mwh, wind_yield), float(a["A27"]),
                    float(a["A28"]), float(a["A32"]), rule)

    def optimized(name, label, s_id, w_id, x_id):
        swap_mw = float(a[x_id]) * float(df["load_mw"].mean())
        return Portfolio(name, label,
                         tuple(c for c in (solar(float(a[s_id])), wind(float(a[w_id]))) if c.size_mw > 0),
                         BlockSwap(swap_mw, float(a["A34"]), float(a["A28"])) if swap_mw > 0 else None)

    ports = [
        Portfolio("A", "Business as usual: 100% market"),
        Portfolio("B", "Fixed-price solar: market + solar VPPA", (solar(float(a["A35"])),)),
        Portfolio("C", "Diversified: market + solar + wind VPPAs",
                  (solar(float(a["A36"])), wind(float(a["A37"])))),
        optimized("D", "Risk-optimized: VPPAs + block swap chosen by the optimizer (50% annual matching)",
                  "A38", "A39", "A40"),
    ]
    # D24: same optimizer, but also requiring the hourly (24/7) CFE floor in A56.
    if "A57" in a and float(a["A57"]) + float(a["A58"]) > 0:
        ports.append(optimized("D24", "Risk-optimized 24/7: also meets the hourly clean-energy floor",
                               "A57", "A58", "A59"))
    return ports

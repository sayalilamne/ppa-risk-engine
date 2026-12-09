"""Build strategies A-D and finance inputs from the assumptions register."""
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

    swap_mw = float(a["A40"]) * float(df["load_mw"].mean())
    return [
        Portfolio("A", "Business as usual: 100% market"),
        Portfolio("B", "Fixed-price solar: market + solar VPPA", (solar(float(a["A35"])),)),
        Portfolio("C", "Diversified: market + solar + wind VPPAs",
                  (solar(float(a["A36"])), wind(float(a["A37"])))),
        Portfolio("D", "Risk-optimized: VPPAs + block swap chosen by the optimizer",
                  tuple(c for c in (solar(float(a["A38"])), wind(float(a["A39"]))) if c.size_mw > 0),
                  BlockSwap(swap_mw, float(a["A34"]), float(a["A28"])) if swap_mw > 0 else None),
    ]

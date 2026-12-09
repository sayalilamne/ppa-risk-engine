"""Procurement portfolios (strategies) and the hourly settlement engine.

A portfolio buys ALL its energy from the market at the load-zone price and
holds financial contracts (VPPAs, a block swap) that settle at the hub.
Contract sizes are set from shares of annual consumption, so they scale with
the load profile.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .contracts import BlockSwap, VPPA, swap_settlement, vppa_settlement


@dataclass(frozen=True)
class Portfolio:
    name: str
    label: str
    vppas: tuple[VPPA, ...] = field(default_factory=tuple)
    swap: BlockSwap | None = None


def size_for_share(share: float, annual_load_mwh: float, mwh_per_mw: float) -> float:
    """MW of capacity whose annual output equals `share` of consumption."""
    return share * annual_load_mwh / mwh_per_mw


def settle_year(df: pd.DataFrame, p: Portfolio, year_index: int = 1,
                price_factor: float = 1.0, adder: float = 0.0) -> pd.DataFrame:
    """Hourly energy balance and cash flows for one contract year.

    price_factor scales the reference-year hub and load prices (escalation or a
    scenario). Returns one row per hour; costs positive, receipts negative in
    net_cost terms.
    """
    hub = df["hub_lmp"].to_numpy() * price_factor
    p_load = df["load_lmp"].to_numpy() * price_factor
    load = df["load_mw"].to_numpy()

    out = {"load_mwh": load, "hub_price": hub, "load_price": p_load,
           "grid_cost": load * (p_load + adder)}
    gen_total = np.zeros_like(load)
    vppa_total = np.zeros_like(load)
    for c in p.vppas:
        gen = df[f"{c.technology}_mw_per_mw"].to_numpy() * c.size_mw * c.output_factor(year_index)
        s = vppa_settlement(hub, gen, c.strike_in_year(year_index), c.negative_price_rule)
        out[f"{c.technology}_gen_mwh"] = out.get(f"{c.technology}_gen_mwh", 0) + gen
        out[f"{c.technology}_vppa"] = out.get(f"{c.technology}_vppa", 0) + s
        gen_total += gen
        vppa_total += s
    swap = np.zeros_like(load)
    if p.swap is not None and p.swap.mw > 0:
        swap = swap_settlement(hub, p.swap.mw, p.swap.strike_in_year(year_index))
    out.update({"clean_gen_mwh": gen_total, "vppa_settlement": vppa_total,
                "swap_settlement": swap,
                "net_cost": out["grid_cost"] - vppa_total - swap})
    return pd.DataFrame(out, index=df.index)


def matching(hourly: pd.DataFrame) -> dict:
    """Annual matching vs hourly CFE. Swaps are financial only and add no clean MWh."""
    load = hourly["load_mwh"].sum()
    gen = hourly["clean_gen_mwh"]
    return {
        "annual_matching": float(gen.sum() / load),
        "hourly_cfe": float(np.minimum(gen, hourly["load_mwh"]).sum() / load),
        "surplus_clean_mwh": float(np.maximum(gen - hourly["load_mwh"], 0).sum()),
    }

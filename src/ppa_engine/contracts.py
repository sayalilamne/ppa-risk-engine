"""Contract definitions and their hourly settlement formulas.

Sign convention (buyer's view): every settlement function returns the cash the
BUYER RECEIVES in each hour. A negative value is a payment by the buyer.

    VPPA:  (P_hub - K) x G        buyer receives when the hub price is above the strike
    Swap:  (P_hub - K) x Q        same, on a fixed hourly volume Q
    Physical PPA: buyer pays K x G for delivered energy (see physical_ppa_cost)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import numpy as np

NegativePriceRule = Literal["none", "floor_zero", "suspend"]


@dataclass(frozen=True)
class VPPA:
    """Pay-as-produced virtual PPA settled at the hub.

    size_mw: contracted nameplate capacity (MW-ac for solar, MW for wind).
    negative_price_rule:
      none        settle every hour, including negative prices (buyer pays K - P > K)
      floor_zero  the reference price is floored at $0 in settlement
      suspend     no settlement in hours when the hub price is below $0
    """
    technology: Literal["solar", "wind"]
    size_mw: float
    strike: float                       # $/MWh in contract year 1
    escalator: float = 0.0              # strike growth per year
    degradation: float = 0.0            # output loss per year (solar ~0.5%)
    negative_price_rule: NegativePriceRule = "none"
    structure: Literal["virtual"] = field(default="virtual", init=False)

    def strike_in_year(self, year_index: int) -> float:
        """year_index = 1 for the first contract year."""
        return self.strike * (1 + self.escalator) ** (year_index - 1)

    def output_factor(self, year_index: int) -> float:
        return (1 - self.degradation) ** (year_index - 1)


@dataclass(frozen=True)
class BlockSwap:
    """Fixed-price financial swap on a flat MW block every hour, settled at the hub."""
    mw: float
    strike: float
    escalator: float = 0.0

    def strike_in_year(self, year_index: int) -> float:
        return self.strike * (1 + self.escalator) ** (year_index - 1)


def reference_price(hub: np.ndarray, rule: NegativePriceRule) -> tuple[np.ndarray, np.ndarray]:
    """Return (price used in settlement, mask of hours that settle)."""
    hub = np.asarray(hub, float)
    if rule == "none":
        return hub, np.ones_like(hub, bool)
    if rule == "floor_zero":
        return np.maximum(hub, 0.0), np.ones_like(hub, bool)
    if rule == "suspend":
        return hub, hub >= 0
    raise ValueError(f"unknown negative_price_rule {rule!r}")


def vppa_settlement(hub: np.ndarray, gen_mwh: np.ndarray, strike: float,
                    rule: NegativePriceRule = "none") -> np.ndarray:
    """Cash to the buyer each hour: (P_ref - K) x G, on hours that settle."""
    p, settles = reference_price(hub, rule)
    return np.where(settles, (p - strike) * np.asarray(gen_mwh, float), 0.0)


def swap_settlement(hub: np.ndarray, volume_mwh: np.ndarray | float, strike: float) -> np.ndarray:
    """Cash to the buyer each hour: (P_hub - K) x Q."""
    hub = np.asarray(hub, float)
    return (hub - strike) * np.broadcast_to(volume_mwh, hub.shape)


def physical_ppa_cost(load_mwh: np.ndarray, gen_mwh: np.ndarray, strike: float,
                      p_load: np.ndarray, p_node: np.ndarray) -> np.ndarray:
    """Hourly cost of a physical PPA buyer (positive = cost).

    Pays K for all delivered energy, buys any shortfall at the load price and
    sells any surplus at the project node price.
    """
    load, gen = np.asarray(load_mwh, float), np.asarray(gen_mwh, float)
    shortfall = np.maximum(load - gen, 0)
    surplus = np.maximum(gen - load, 0)
    return strike * gen + shortfall * np.asarray(p_load) - surplus * np.asarray(p_node)

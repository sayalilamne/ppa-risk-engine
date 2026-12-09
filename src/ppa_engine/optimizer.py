"""Portfolio optimizer: search solar share, wind share and block-swap size.

For every candidate mix the engine reads off, across all Monte Carlo paths:
  expected PV cost, CVaR 95 of PV cost, and (base case) annual and hourly matching.
Three objectives:
  min_cost      lowest expected PV cost
  min_risk      lowest CVaR 95
  balanced      lowest  E[cost] + lambda x (CVaR95 - E[cost])
                (lambda = how much the CFO pays to cut $1 of tail cost above average)
Optional clean-energy constraints (minimum annual matching and/or minimum hourly CFE) apply to all three.
The mixes no other mix beats on both expected cost and CVaR form the efficient frontier.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import product

import numpy as np
import pandas as pd

from .contracts import BlockSwap, VPPA
from .finance import FinanceInputs
from .portfolio import Portfolio, size_for_share
from .risk import Aggregates, Market, portfolio_costs, pv, var_cvar


@dataclass(frozen=True)
class ContractTerms:
    solar_strike: float
    wind_strike: float
    swap_strike: float
    escalator: float = 0.0
    solar_degradation: float = 0.005
    wind_degradation: float = 0.0
    rule: str = "none"


def make_portfolio(name, label, m: Market, terms: ContractTerms, solar_share, wind_share, swap_share):
    load_mwh = m.load.sum()
    vppas = []
    if solar_share > 0:
        vppas.append(VPPA("solar", size_for_share(solar_share, load_mwh, m.profile["solar"].sum()),
                          terms.solar_strike, terms.escalator, terms.solar_degradation, terms.rule))
    if wind_share > 0:
        vppas.append(VPPA("wind", size_for_share(wind_share, load_mwh, m.profile["wind"].sum()),
                          terms.wind_strike, terms.escalator, terms.wind_degradation, terms.rule))
    swap = BlockSwap(swap_share * m.load.mean(), terms.swap_strike, terms.escalator) if swap_share > 0 else None
    return Portfolio(name, label, tuple(vppas), swap)


def matching_for(m: Market, solar_share: float, wind_share: float) -> tuple[float, float]:
    load = m.load
    gen = (solar_share * load.sum() / m.profile["solar"].sum()) * m.profile["solar"] \
        + (wind_share * load.sum() / m.profile["wind"].sum()) * m.profile["wind"]
    return float(gen.sum() / load.sum()), float(np.minimum(gen, load).sum() / load.sum())


def grid_search(a: Aggregates, m: Market, f: FinanceInputs, terms: ContractTerms,
                solar_grid, wind_grid, swap_grid, max_fixed_share: float = 1.2,
                alpha: float = 0.95) -> pd.DataFrame:
    rows = []
    for s, w, q in product(solar_grid, wind_grid, swap_grid):
        if s + w + q > max_fixed_share + 1e-9:
            continue
        p = make_portfolio("x", "x", m, terms, s, w, q)
        x = pv(portfolio_costs(a, p, f), f)
        var, cvar = var_cvar(x, alpha)
        am, cfe = matching_for(m, s, w)
        rows.append({"solar_share": s, "wind_share": w, "swap_share": q, "expected": float(x.mean()),
                     "std": float(x.std()), "var95": var, "cvar95": cvar,
                     "annual_matching": am, "hourly_cfe": cfe})
    df = pd.DataFrame(rows)
    df["efficient"] = efficient_mask(df["expected"].to_numpy(), df["cvar95"].to_numpy())
    return df


def efficient_mask(cost: np.ndarray, risk: np.ndarray) -> np.ndarray:
    """True where no other point has lower-or-equal cost AND risk with one strictly lower."""
    order = np.lexsort((risk, cost))
    mask = np.zeros(len(cost), bool)
    best_risk = np.inf
    for i in order:
        if risk[i] < best_risk - 1e-9:
            mask[i] = True
            best_risk = risk[i]
    return mask


def choose(grid: pd.DataFrame, objective: str, lam: float = 0.5, min_annual_matching: float = 0.0,
           min_hourly_cfe: float = 0.0) -> pd.Series:
    g = grid[(grid["annual_matching"] >= min_annual_matching - 1e-9) & (grid["hourly_cfe"] >= min_hourly_cfe - 1e-9)]
    if g.empty:
        raise ValueError("no mix meets the clean-energy constraint")
    if objective == "min_cost":
        score = g["expected"]
    elif objective == "min_risk":
        score = g["cvar95"]
    elif objective == "balanced":
        score = g["expected"] + lam * (g["cvar95"] - g["expected"])
    else:
        raise ValueError(objective)
    return g.loc[score.idxmin()]

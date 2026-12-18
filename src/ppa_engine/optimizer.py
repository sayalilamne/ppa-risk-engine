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


# ------------------------------------------------------------------ explanation
def score(grid: pd.DataFrame, objective: str, lam: float = 0.5) -> pd.Series:
    """The number the optimizer minimizes, for every row of a grid."""
    if objective == "min_cost":
        return grid["expected"]
    if objective == "min_risk":
        return grid["cvar95"]
    if objective == "balanced":
        return grid["expected"] + lam * (grid["cvar95"] - grid["expected"])
    raise ValueError(objective)


def explain(grid: pd.DataFrame, objective: str = "balanced", lam: float = 0.5,
            min_annual_matching: float = 0.0, min_hourly_cfe: float = 0.0,
            max_fixed_share: float = 1.2, bounds: dict | None = None, steps: dict | None = None,
            benchmarks: dict | None = None) -> dict:
    """Why the optimizer picked what it picked.

    Returns the selected mix and its objective value, every constraint with its
    slack (binding when the slack is under half a grid step), the shadow price of
    each clean-energy constraint (how much the objective improves if the target
    is relaxed by one grid step), the named benchmarks and best runners-up it
    rejected, and the marginal change from moving each decision by one step.
    """
    keys = ("solar_share", "wind_share", "swap_share")
    bounds = bounds or {k: (float(grid[k].min()), float(grid[k].max())) for k in keys}
    steps = steps or {k: float(np.diff(np.unique(grid[k])).min()) for k in keys}
    g = grid.copy()
    g["score"] = score(g, objective, lam)
    g["fixed_share"] = g["solar_share"] + g["wind_share"] + g["swap_share"]
    tol = 1e-9
    feasible = (g["annual_matching"] >= min_annual_matching - tol) & (g["hourly_cfe"] >= min_hourly_cfe - tol)
    g["feasible"] = feasible
    best = g[feasible].loc[g.loc[feasible, "score"].idxmin()]

    def row(r, why: str = "") -> dict:
        out = {k: float(r[k]) for k in (*keys, "expected", "cvar95", "std", "annual_matching", "hourly_cfe",
                                        "score", "fixed_share") if k in r}
        out.update({"feasible": bool(r["feasible"]),
                    "d_expected": float(r["expected"] - best["expected"]),
                    "d_cvar95": float(r["cvar95"] - best["cvar95"]),
                    "d_score": float(r["score"] - best["score"])})
        if why:
            out["why_rejected"] = why
        return out

    def reason(r) -> str:
        if not r["feasible"]:
            gaps = []
            if r["annual_matching"] < min_annual_matching - tol:
                gaps.append(f"annual matching {r['annual_matching']:.0%} is below the {min_annual_matching:.0%} target")
            if r["hourly_cfe"] < min_hourly_cfe - tol:
                gaps.append(f"hourly CFE {r['hourly_cfe']:.0%} is below the {min_hourly_cfe:.0%} floor")
            return "; ".join(gaps)
        de, dc = r["expected"] - best["expected"], r["cvar95"] - best["cvar95"]
        if de < 0 and dc > 0:
            return f"${-de / 1e6:,.0f}M cheaper on average but ${dc / 1e6:,.0f}M worse in the worst 5%"
        if de > 0 and dc < 0:
            return f"${-dc / 1e6:,.0f}M safer in the worst 5% but ${de / 1e6:,.0f}M more expensive on average"
        return f"worse on both: ${de / 1e6:,.0f}M on average and ${dc / 1e6:,.0f}M in the worst 5%"

    # ---- constraints and slack
    cons = [
        {"name": "Minimum annual matching", "value": float(best["annual_matching"]), "limit": min_annual_matching,
         "sense": ">=", "slack": float(best["annual_matching"] - min_annual_matching), "step": 0.05},
        {"name": "Maximum fixed-price share (solar + wind + swap)", "value": float(best["fixed_share"]),
         "limit": max_fixed_share, "sense": "<=", "slack": float(max_fixed_share - best["fixed_share"]),
         "step": min(steps.values())},
    ]
    if min_hourly_cfe > 0:
        cons.append({"name": "Minimum hourly CFE", "value": float(best["hourly_cfe"]), "limit": min_hourly_cfe,
                     "sense": ">=", "slack": float(best["hourly_cfe"] - min_hourly_cfe), "step": 0.05})
    for k in keys:
        lo, hi = bounds[k]
        cons.append({"name": f"{k.replace('_', ' ').capitalize()} lower bound", "value": float(best[k]),
                     "limit": lo, "sense": ">=", "slack": float(best[k] - lo), "step": steps[k]})
        cons.append({"name": f"{k.replace('_', ' ').capitalize()} upper bound", "value": float(best[k]),
                     "limit": hi, "sense": "<=", "slack": float(hi - best[k]), "step": steps[k]})
    for c in cons:
        c["binding"] = bool(c["slack"] < c["step"] / 2)

    # ---- shadow prices: move each clean-energy target by one step and re-optimize
    def best_score(ma, mh):
        ok = (g["annual_matching"] >= ma - tol) & (g["hourly_cfe"] >= mh - tol)
        return float(g.loc[ok, "score"].min()) if ok.any() else float("nan")
    for c in cons:
        if c["name"] == "Minimum annual matching":
            c["relax_one_step"] = best_score(min_annual_matching - c["step"], min_hourly_cfe) - float(best["score"])
            c["tighten_one_step"] = best_score(min_annual_matching + c["step"], min_hourly_cfe) - float(best["score"])
        elif c["name"] == "Minimum hourly CFE":
            c["relax_one_step"] = best_score(min_annual_matching, min_hourly_cfe - c["step"]) - float(best["score"])
            c["tighten_one_step"] = best_score(min_annual_matching, min_hourly_cfe + c["step"]) - float(best["score"])

    # ---- rejected alternatives: named benchmarks, other objectives, runners-up
    def at(s, w, q):
        hit = g[np.isclose(g["solar_share"], s) & np.isclose(g["wind_share"], w) & np.isclose(g["swap_share"], q)]
        return None if hit.empty else hit.iloc[0]
    rejected = []
    for name, (s, w, q) in (benchmarks or {}).items():
        r = at(s, w, q)
        if r is not None and not (np.isclose(r["score"], best["score"]) and r.name == best.name):
            rejected.append({"name": name, **row(r, reason(r))})
    for obj, label in (("min_cost", "Lowest expected cost"), ("min_risk", "Lowest CVaR 95")):
        r = g[feasible].loc[score(g[feasible], obj, lam).idxmin()]
        if r.name != best.name:
            rejected.append({"name": f"{label} (same constraints)", **row(r, reason(r))})
    r = g.loc[g["score"].idxmin()]
    if r.name != best.name:
        rejected.append({"name": "Best score ignoring the clean-energy constraint", **row(r, reason(r))})
    runners = g[feasible & (g.index != best.name)].nsmallest(3, "score")
    for i, (_, r) in enumerate(runners.iterrows(), 1):
        rejected.append({"name": f"Runner-up {i}", **row(r, reason(r))})

    # ---- marginal improvement: one grid step in each direction
    marginal = []
    for k in keys:
        for sign in (-1, 1):
            target = {kk: float(best[kk]) for kk in keys}
            target[k] = round(target[k] + sign * steps[k], 6)
            r = at(target["solar_share"], target["wind_share"], target["swap_share"])
            move = f"{k.replace('_share', '')} {'+' if sign > 0 else '-'}{steps[k]:.0%} of load"
            if r is None:
                lo, hi = bounds[k]
                if target[k] < lo - tol:
                    note = f"not possible: {k.replace('_share', '')} is already at its {lo:.0%} lower bound"
                elif target[k] > hi + tol:
                    note = f"not possible: {k.replace('_share', '')} is already at its {hi:.0%} upper bound"
                else:
                    note = f"not possible: would exceed the {max_fixed_share:.0%} fixed-price cap"
                marginal.append({"move": move, "available": False, "note": note})
            else:
                marginal.append({"move": move, "available": True, **row(r, reason(r))})

    formula = {"min_cost": "E[PV cost]", "min_risk": "CVaR95[PV cost]",
               "balanced": f"E[PV cost] + {lam:g} x (CVaR95[PV cost] - E[PV cost])"}[objective]
    return {
        "objective": objective, "lambda": lam, "formula": formula,
        "n_candidates": int(len(g)), "n_feasible": int(feasible.sum()),
        "selected": row(best),
        "constraints": cons,
        "rejected": rejected,
        "marginal": marginal,
    }

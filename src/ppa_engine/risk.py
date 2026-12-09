"""Monte Carlo risk engine.

Each simulation path is one possible 15-year future. In every contract year the
2025 hourly price shape is transformed by five random drivers:

  price level      S = F_y x Z_y         Z_y: lognormal random walk from 2025, mean 1
  volatility       P = S x (m_d + v x (P_ref - m_d)) - erosion
                   m_d = the day's average price; v scales intra-day swings
  capture erosion  midday prices fall as more solar is built:
                   erosion_t = S x mean(P_ref) x e_y x solar_shape_t,  e_y = min(r x y, cap)
  basis            P_load = P_hub' + S x b_y x basis_ref_t
  volume           solar and wind annual output x (1 + sd x eps); wind eps is
                   correlated with the price-level shock (calm years, higher prices)

Because every settlement is linear in contract size and output, the engine
reduces each (path, year) to a handful of aggregates (grid cost, per-MW
settlement value, per-MW swap value). Any portfolio's cost is then a cheap
linear combination, which is what makes the optimizer fast.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from .contracts import NegativePriceRule
from .finance import FinanceInputs
from .portfolio import Portfolio

TECHS = ("solar", "wind")


@dataclass(frozen=True)
class RiskInputs:
    n_paths: int = 2000
    seed: int = 42
    price_level_vol: float = 0.15     # annual sd of the log price level
    intraday_vol_sd: float = 0.25     # sd (log) of the intra-day swing multiplier
    erosion_rate_max: float = 0.03    # max yearly growth of midday erosion (share of mean price)
    erosion_cap: float = 0.50
    basis_sd: float = 0.40            # sd (log) of the basis multiplier
    solar_volume_sd: float = 0.04
    wind_volume_sd: float = 0.10
    wind_price_corr: float = -0.30
    alpha: float = 0.95
    # switches for risk attribution
    price_on: bool = True
    volume_on: bool = True
    basis_on: bool = True


@dataclass
class Draws:
    """Random factors, shape (n_paths, n_years)."""
    Z: np.ndarray
    v: np.ndarray
    e: np.ndarray
    b: np.ndarray
    f_solar: np.ndarray
    f_wind: np.ndarray


def draw(r: RiskInputs, f: FinanceInputs) -> Draws:
    rng = np.random.default_rng(r.seed)
    n, years = r.n_paths, f.term_years
    lead = f.start_year - f.reference_year            # years of drift before contract year 1
    steps = lead + years
    eps_p = rng.standard_normal((n, steps))
    logz = np.cumsum(r.price_level_vol * eps_p - 0.5 * r.price_level_vol ** 2, axis=1)
    Z = np.exp(logz[:, lead:])
    v = np.exp(r.intraday_vol_sd * rng.standard_normal((n, years)) - 0.5 * r.intraday_vol_sd ** 2)
    rate = rng.uniform(0, r.erosion_rate_max, (n, 1))
    e = np.minimum(rate * np.arange(1, years + 1), r.erosion_cap)
    b = np.exp(r.basis_sd * rng.standard_normal((n, years)) - 0.5 * r.basis_sd ** 2)
    eps_s = rng.standard_normal((n, years))
    eps_w_ind = rng.standard_normal((n, years))
    shock = eps_p[:, lead:]
    eps_w = r.wind_price_corr * shock + np.sqrt(1 - r.wind_price_corr ** 2) * eps_w_ind
    fs = np.clip(1 + r.solar_volume_sd * eps_s, 0, None)
    fw = np.clip(1 + r.wind_volume_sd * eps_w, 0, None)
    d = Draws(Z, v, e, b, fs, fw)
    ones = np.ones((n, years))
    if not r.price_on:
        d.Z, d.v, d.e = ones.copy(), ones.copy(), np.zeros((n, years))
    if not r.volume_on:
        d.f_solar, d.f_wind = ones.copy(), ones.copy()
    if not r.basis_on:
        d.b = ones.copy()
    return d


@dataclass
class Aggregates:
    """Per (path, year) building blocks. All arrays (n_paths, n_years)."""
    grid: np.ndarray                  # sum load x load price ($)
    swap_value: np.ndarray            # sum hub price over hours, per MW of block ($)
    hours: int
    rev: dict                         # (tech, rule) -> sum P_ref x g per MW at volume 1
    gen: dict                         # (tech, rule) -> sum g x settles per MW
    rev_load: dict                    # tech -> sum P_load x g per MW (physical PPA)
    draws: Draws


class Market:
    """The reference-year arrays the simulation transforms."""

    def __init__(self, df: pd.DataFrame):
        self.hub = df["hub_lmp"].to_numpy(float)
        self.basis = (df["load_lmp"] - df["hub_lmp"]).to_numpy(float)
        self.load = df["load_mw"].to_numpy(float)
        self.profile = {t: df[f"{t}_mw_per_mw"].to_numpy(float) for t in TECHS}
        day = pd.Series(df.index.tz_convert("America/Los_Angeles").date, index=df.index)
        self.day_mean = df["hub_lmp"].groupby(day).transform("mean").to_numpy(float)
        sol = self.profile["solar"]
        self.solar_shape = sol / sol.max()
        self.mean_hub = float(self.hub.mean())

    def prices(self, S, v, e, b):
        """Hub and load price matrices (paths x hours) for one year."""
        S, v, e, b = (x[:, None] for x in (S, v, e, b))
        hub = S * (self.day_mean + v * (self.hub - self.day_mean)) - S * self.mean_hub * e * self.solar_shape
        load = hub + S * b * self.basis
        return hub, load


def aggregates(m: Market, f: FinanceInputs, d: Draws, adder: float = 0.0,
               rules: tuple[NegativePriceRule, ...] = ("none",), chunk: int = 500) -> Aggregates:
    n, years = d.Z.shape
    grid = np.zeros((n, years))
    swap = np.zeros((n, years))
    rev = {(t, r): np.zeros((n, years)) for t in TECHS for r in rules}
    gen = {(t, r): np.zeros((n, years)) for t in TECHS for r in rules}
    rev_load = {t: np.zeros((n, years)) for t in TECHS}
    for y in range(years):
        F = f.price_factor(y + 1)
        for lo in range(0, n, chunk):
            sl = slice(lo, min(lo + chunk, n))
            hub, load_p = m.prices(F * d.Z[sl, y], d.v[sl, y], d.e[sl, y], d.b[sl, y])
            grid[sl, y] = (load_p + adder) @ m.load
            swap[sl, y] = hub.sum(axis=1)
            for t in TECHS:
                g = m.profile[t]
                rev_load[t][sl, y] = load_p @ g
                for r in rules:
                    if r == "none":
                        rev[(t, r)][sl, y] = hub @ g
                        gen[(t, r)][sl, y] = g.sum()
                    elif r == "floor_zero":
                        rev[(t, r)][sl, y] = np.maximum(hub, 0) @ g
                        gen[(t, r)][sl, y] = g.sum()
                    elif r == "suspend":
                        mask = hub >= 0
                        rev[(t, r)][sl, y] = (hub * mask) @ g
                        gen[(t, r)][sl, y] = mask @ g
    return Aggregates(grid, swap, len(m.hub), rev, gen, rev_load, d)


def portfolio_costs(a: Aggregates, p: Portfolio, f: FinanceInputs,
                    physical: bool = False, m: Market | None = None) -> np.ndarray:
    """Annual net cost per path and year (n_paths, n_years).

    Virtual:  grid - sum_i MW_i x f_i x deg_i x (R_i - K_i x G_i) - Q x (SumP - K_s x H)
    Physical: grid - sum_i MW_i x f_i x deg_i x (R_load_i - K_i x G_i) + surplus x basis
              (energy delivered at the strike displaces load-zone purchases;
               surplus is sold at the hub, so the buyer loses the basis on it)
    """
    n, years = a.grid.shape
    cost = a.grid.copy()
    vol = {"solar": a.draws.f_solar, "wind": a.draws.f_wind}
    yrs = np.arange(1, years + 1)
    for c in p.vppas:
        deg = np.array([c.output_factor(y) for y in yrs])
        K = np.array([c.strike_in_year(y) for y in yrs])
        scale = c.size_mw * vol[c.technology] * deg
        if physical:
            G = a.gen[(c.technology, "none")]
            cost -= scale * (a.rev_load[c.technology] - K * G)
        else:
            cost -= scale * (a.rev[(c.technology, c.negative_price_rule)]
                             - K * a.gen[(c.technology, c.negative_price_rule)])
    if physical and p.vppas:
        if m is None:
            raise ValueError("physical settlement needs the Market for the surplus term")
        cost += _surplus_basis(a, p, f, m)
    if p.swap is not None and p.swap.mw > 0:
        Ks = np.array([p.swap.strike_in_year(y) for y in yrs])
        cost -= p.swap.mw * (a.swap_value - Ks * a.hours)
    return cost


def _surplus_basis(a: Aggregates, p: Portfolio, f: FinanceInputs, m: Market) -> np.ndarray:
    """Sum over hours of surplus MWh x (P_load - P_hub) for a physical portfolio."""
    d = a.draws
    n, years = d.Z.shape
    out = np.zeros((n, years))
    vol = {"solar": d.f_solar, "wind": d.f_wind}
    for y in range(years):
        S = f.price_factor(y + 1) * d.Z[:, y]
        gen = np.zeros((n, len(m.load)))
        for c in p.vppas:
            gen += (c.size_mw * c.output_factor(y + 1) * vol[c.technology][:, y])[:, None] * m.profile[c.technology]
        surplus = np.maximum(gen - m.load, 0)
        out[:, y] = (surplus @ m.basis) * S * d.b[:, y]
    return out


def pv(costs: np.ndarray, f: FinanceInputs) -> np.ndarray:
    df = np.array([f.discount_factor(y) for y in f.years()])
    return costs @ df


def var_cvar(x: np.ndarray, alpha: float = 0.95) -> tuple[float, float]:
    """VaR = alpha-quantile of cost; CVaR = mean of costs at or above VaR."""
    x = np.asarray(x, float)
    var = float(np.quantile(x, alpha))
    return var, float(x[x >= var].mean())


def risk_metrics(pv_cost: np.ndarray, pv_base: np.ndarray, alpha: float = 0.95) -> dict:
    var, cvar = var_cvar(pv_cost, alpha)
    hv = pv_base - pv_cost
    return {
        "expected": float(pv_cost.mean()),
        "std": float(pv_cost.std()),
        "p05": float(np.quantile(pv_cost, 0.05)),
        "p50": float(np.median(pv_cost)),
        "var95": var,
        "cvar95": cvar,
        "hedge_value_mean": float(hv.mean()),
        "hedge_value_p05": float(np.quantile(hv, 0.05)),
        "hedge_value_p95": float(np.quantile(hv, 0.95)),
        "prob_hedge_loses": float((hv < 0).mean()),
        "hedge_effectiveness": float(1 - pv_cost.std() / pv_base.std()) if pv_base.std() > 0 else 0.0,
    }


def shape_cost(m: Market, c, year1_price_factor: float) -> dict:
    """Year-1 shape cost of a contract: (load-weighted price - capture price) x MWh."""
    g = m.profile[c.technology] * c.size_mw
    hub = m.hub * year1_price_factor
    lw = float((hub * m.load).sum() / m.load.sum())
    cap = float((hub * g).sum() / g.sum())
    return {"technology": c.technology, "load_weighted_price": lw, "capture_price": cap,
            "shape_cost_per_mwh": lw - cap, "shape_cost_year1": (lw - cap) * float(g.sum())}


def basis_cost(m: Market, p: Portfolio, year1_price_factor: float) -> float:
    """Year-1 basis paid on hedged MWh: sum (P_load - P_hub) x (generation + swap block)."""
    hedged = np.full_like(m.load, p.swap.mw if p.swap else 0.0)
    for c in p.vppas:
        hedged = hedged + m.profile[c.technology] * c.size_mw
    return float((m.basis * year1_price_factor * hedged).sum())


def with_switches(r: RiskInputs, **kw) -> RiskInputs:
    return replace(r, **kw)

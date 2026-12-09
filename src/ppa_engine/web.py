"""Browser entry point: evaluate any portfolio with the same engine the reports use.

The dashboard runs this module in the browser with Pyodide. It needs two files:

  hourly CSV      the reference-year table (prices, generation per MW, load)
  aggregates NPZ  the Monte Carlo building blocks from risk.aggregates(), saved by
                  scripts/build_dashboard_data.py (2,000 paths x 15 years)

Every settlement is linear in contract size, output and the price level, so any
mix of solar, wind and block swap, any strike, any negative-price rule, either
structure (virtual or physical) and any market escalation is a cheap linear
combination of those blocks:

  price terms scale with  F_new(y) / F_built(y)  when escalation changes
  PV uses the chosen discount rate directly

One approximation: for a physical contract, surplus energy (generation above load
in an hour) is sold at the hub, so the buyer loses the basis on it. That term is
computed at expected (P50) output, then scaled by each path's price level and
basis multiplier. Everything else is exact.
"""
from __future__ import annotations

import io
import json
from dataclasses import replace

import numpy as np
import pandas as pd

from .contracts import BlockSwap, VPPA
from .finance import FinanceInputs, break_even_strike
from .portfolio import Portfolio, size_for_share
from . import risk

RULES = ("none", "floor_zero", "suspend")
TECHS = risk.TECHS


# ------------------------------------------------------------------ packing
def pack_aggregates(a: risk.Aggregates) -> dict[str, np.ndarray]:
    """Arrays to save in the NPZ (float32 keeps the file small)."""
    out = {"grid": a.grid, "swap_value": a.swap_value, "hours": np.array([a.hours]),
           "Z": a.draws.Z, "b": a.draws.b, "f_solar": a.draws.f_solar, "f_wind": a.draws.f_wind}
    for t in TECHS:
        out[f"rev_load_{t}"] = a.rev_load[t]
        for r in RULES:
            out[f"rev_{t}_{r}"] = a.rev[(t, r)]
            out[f"gen_{t}_{r}"] = a.gen[(t, r)]
    return {k: (v.astype(np.float32) if v.dtype.kind == "f" else v) for k, v in out.items()}


def unpack_aggregates(z) -> risk.Aggregates:
    f64 = {k: np.asarray(z[k], float) for k in z.files}
    n, years = f64["grid"].shape
    d = risk.Draws(Z=f64["Z"], v=np.ones((n, years)), e=np.zeros((n, years)), b=f64["b"],
                   f_solar=f64["f_solar"], f_wind=f64["f_wind"])
    rev = {(t, r): f64[f"rev_{t}_{r}"] for t in TECHS for r in RULES}
    gen = {(t, r): f64[f"gen_{t}_{r}"] for t in TECHS for r in RULES}
    rev_load = {t: f64[f"rev_load_{t}"] for t in TECHS}
    return risk.Aggregates(f64["grid"], f64["swap_value"], int(f64["hours"][0]), rev, gen, rev_load, d)


def deterministic_draws(f: FinanceInputs) -> risk.Draws:
    one = np.ones((1, f.term_years))
    return risk.Draws(Z=one.copy(), v=one.copy(), e=np.zeros_like(one), b=one.copy(),
                      f_solar=one.copy(), f_wind=one.copy())


# ------------------------------------------------------------------ engine
class Engine:
    def __init__(self, df: pd.DataFrame, mc: risk.Aggregates, built: FinanceInputs, defaults: dict):
        self.df = df
        self.m = risk.Market(df)
        self.mc = mc
        self.built = built                       # finance inputs the aggregates were built with
        self.defaults = defaults
        self.det = risk.aggregates(self.m, built, deterministic_draws(built), built.adder, rules=RULES)
        self.load_mwh = float(df["load_mw"].sum())
        self.yield_ = {t: float(df[f"{t}_mw_per_mw"].sum()) for t in TECHS}
        self.avg_load = float(df["load_mw"].mean())
        local = df.index.tz_convert("America/Los_Angeles")
        self.month = np.asarray(local.month)
        self.hour = np.asarray(local.hour)
        self._base_pv_cache: dict = {}

    @classmethod
    def from_files(cls, hourly_csv: str, npz: str, meta_json: str) -> "Engine":
        df = pd.read_csv(hourly_csv, index_col=0)
        df.index = pd.to_datetime(df.index, utc=True)
        with open(npz, "rb") as fh:
            z = np.load(io.BytesIO(fh.read()))
            mc = unpack_aggregates(z)
        meta = json.load(open(meta_json))
        built = FinanceInputs(**meta["finance_inputs"])
        return cls(df, mc, built, meta["defaults"])

    # -------------------------------------------------------------- helpers
    def finance(self, inp: dict) -> FinanceInputs:
        return replace(self.built, discount_rate=float(inp["discount_rate"]),
                       price_escalation=float(inp["price_escalation"]))

    def ratio(self, f: FinanceInputs) -> np.ndarray:
        """Per-year scale on every price term when escalation differs from the build."""
        return np.array([f.price_factor(y) / self.built.price_factor(y) for y in f.years()])

    def portfolio(self, inp: dict) -> Portfolio:
        esc = float(inp.get("strike_escalator", 0.0))
        rule = inp.get("negative_price_rule", "none")
        vppas = []
        for t in TECHS:
            share = float(inp[f"{t}_share"])
            if share > 0:
                deg = float(self.defaults[f"{t}_degradation"])
                vppas.append(VPPA(t, size_for_share(share, self.load_mwh, self.yield_[t]),
                                  float(inp[f"{t}_strike"]), esc, deg, rule))
        swap_mw = float(inp["swap_share"]) * self.avg_load
        swap = BlockSwap(swap_mw, float(inp["swap_strike"]), esc) if swap_mw > 0 else None
        return Portfolio(inp.get("name", "Custom"), inp.get("label", "Your portfolio"), tuple(vppas), swap)

    def costs(self, a: risk.Aggregates, p: Portfolio, f: FinanceInputs, structures: dict,
              scenario: float = 1.0) -> dict[str, np.ndarray]:
        """Annual cost components (paths x years). Positive = cost to the buyer."""
        k = self.ratio(f) * scenario
        years = a.grid.shape[1]
        yrs = np.arange(1, years + 1)
        vol = {"solar": a.draws.f_solar, "wind": a.draws.f_wind}
        out = {"grid": a.grid * k}
        phys_gen = []
        for c in p.vppas:
            deg = np.array([c.output_factor(y) for y in yrs])
            K = np.array([c.strike_in_year(y) for y in yrs])
            scale = c.size_mw * vol[c.technology] * deg
            if structures.get(c.technology) == "physical":
                G = a.gen[(c.technology, "none")]
                # delivered energy at the strike replaces load-zone purchases
                out[c.technology] = -scale * (a.rev_load[c.technology] * k - K * G)
                phys_gen.append(c)
            else:
                r = c.negative_price_rule
                out[c.technology] = -scale * (a.rev[(c.technology, r)] * k - K * a.gen[(c.technology, r)])
        out["surplus_basis"] = np.zeros_like(a.grid)
        if phys_gen:
            sb = np.zeros(years)
            for i, y in enumerate(yrs):
                gen = sum(c.size_mw * c.output_factor(y) * self.m.profile[c.technology] for c in phys_gen)
                sb[i] = float(np.maximum(gen - self.m.load, 0) @ self.m.basis) * self.built.price_factor(y)
            out["surplus_basis"] = a.draws.Z * a.draws.b * sb * k
        out["swap"] = np.zeros_like(a.grid)
        if p.swap is not None and p.swap.mw > 0:
            Ks = np.array([p.swap.strike_in_year(y) for y in yrs])
            out["swap"] = -p.swap.mw * (a.swap_value * k - Ks * a.hours)
        out["net"] = sum(v for key, v in out.items() if key != "net")
        return out

    def pv(self, x: np.ndarray, f: FinanceInputs) -> np.ndarray:
        return x @ np.array([f.discount_factor(y) for y in f.years()])

    def matching(self, p: Portfolio) -> dict:
        load = self.m.load
        gen = {t: np.zeros_like(load) for t in TECHS}
        for c in p.vppas:
            gen[c.technology] = gen[c.technology] + c.size_mw * self.m.profile[c.technology]
        total = gen["solar"] + gen["wind"]
        matched = np.minimum(total, load)
        cfe = pd.DataFrame({"m": self.month, "h": self.hour, "matched": matched, "load": load,
                            "solar": gen["solar"], "wind": gen["wind"]})
        g = cfe.groupby(["m", "h"]).sum()
        heat = (g["matched"] / g["load"]).unstack("m").reindex(index=range(24), columns=range(1, 13))
        days = cfe.groupby(["m", "h"]).mean()
        profile = {key: days[key].unstack("m").reindex(index=range(24), columns=range(1, 13)).T.round(2).values.tolist()
                   for key in ("load", "solar", "wind")}
        hedge = total.sum() + (p.swap.mw * len(load) if p.swap else 0.0)
        return {
            "annual_matching": float(total.sum() / load.sum()),
            "hourly_cfe": float(matched.sum() / load.sum()),
            "surplus_share": float(np.maximum(total - load, 0).sum() / load.sum()),
            "fixed_price_share": float(min(hedge / load.sum(), 1.5)),
            "cfe_heat": heat.T.round(3).values.tolist(),          # 12 months x 24 hours
            "avg_day": profile,                                   # load / solar / wind, 12 x 24 MW
        }

    def base_pv(self, f: FinanceInputs) -> np.ndarray:
        key = (f.discount_rate, f.price_escalation)
        if key not in self._base_pv_cache:
            empty = Portfolio("A", "Business as usual")
            self._base_pv_cache[key] = self.pv(self.costs(self.mc, empty, f, {})["net"], f)
        return self._base_pv_cache[key]

    # -------------------------------------------------------------- main call
    def evaluate(self, inp: dict, bins: list | None = None) -> dict:
        """All dashboard numbers for one portfolio and set of terms."""
        inp = {**self.defaults["inputs"], **(inp or {})}
        f = self.finance(inp)
        p = self.portfolio(inp)
        structures = {t: inp.get(f"{t}_structure", "virtual") for t in TECHS}
        df_y = np.array([f.discount_factor(y) for y in f.years()])

        det = self.costs(self.det, p, f, structures)
        annual = {k: v[0] for k, v in det.items()}
        load_y = self.load_mwh
        pv_cost = float(annual["net"] @ df_y)
        pv_mwh = float(load_y * df_y.sum())
        scen = {}
        for name, mult in (("low", float(inp["scenario_low"])), ("high", float(inp["scenario_high"]))):
            scen[name] = float(self.costs(self.det, p, f, structures, mult)["net"][0] @ df_y)
        base_det = self.costs(self.det, Portfolio("A", ""), f, {})["net"][0]

        mc = self.costs(self.mc, p, f, structures)
        pv_paths = self.pv(mc["net"], f)
        base_paths = self.base_pv(f)
        metrics = risk.risk_metrics(pv_paths, base_paths, float(inp.get("alpha", 0.95)))
        q = np.quantile(mc["net"], [0.05, 0.5, 0.95], axis=0)
        if bins is None:
            lo = min(pv_paths.min(), base_paths.min())
            hi = max(pv_paths.max(), base_paths.max())
            bins = np.linspace(lo, hi, 61).tolist()
        clipped = np.clip(pv_paths, bins[0], bins[-1])

        be = {t: break_even_strike(self.df, VPPA(t, 1, 0, float(inp.get("strike_escalator", 0.0)),
                                                 float(self.defaults[f"{t}_degradation"]),
                                                 inp.get("negative_price_rule", "none")), f)
              for t in TECHS}
        swap_fair = float(sum(f.discount_factor(y) * self.m.hub.sum() * f.price_factor(y) for y in f.years())
                          / sum(f.discount_factor(y) * len(self.m.hub) for y in f.years()))

        return {
            "inputs": inp,
            "sizes_mw": {**{c.technology: c.size_mw for c in p.vppas}, "swap": p.swap.mw if p.swap else 0.0},
            "annual_mwh": {**{c.technology: c.size_mw * self.yield_[c.technology] for c in p.vppas},
                           "swap": (p.swap.mw if p.swap else 0.0) * len(self.m.load)},
            "deterministic": {
                "years": [f.start_year + y - 1 for y in f.years()],
                "components": {k: v.tolist() for k, v in annual.items()},
                "unit_cost": (annual["net"] / load_y).tolist(),
                "unit_cost_A": (base_det / load_y).tolist(),
                "pv_cost": pv_cost,
                "pv_cost_A": float(base_det @ df_y),
                "levelized": pv_cost / pv_mwh,
                "year1_cost": float(annual["net"][0]),
                "pv_low": scen["low"], "pv_high": scen["high"],
            },
            "risk": {
                **metrics,
                "base_expected": float(base_paths.mean()),
                "base_cvar95": risk.var_cvar(base_paths, float(inp.get("alpha", 0.95)))[1],
                "annual_p05": q[0].tolist(), "annual_p50": q[1].tolist(), "annual_p95": q[2].tolist(),
                "hist_bins": list(bins), "hist": np.histogram(clipped, bins=bins)[0].tolist(),
                "hist_A": np.histogram(np.clip(base_paths, bins[0], bins[-1]), bins=bins)[0].tolist(),
            },
            "matching": self.matching(p),
            "break_even": {"solar": be["solar"], "wind": be["wind"], "swap": swap_fair},
        }


_ENGINE: Engine | None = None


def boot(hourly_csv: str, npz: str, meta_json: str) -> None:
    global _ENGINE
    _ENGINE = Engine.from_files(hourly_csv, npz, meta_json)


def evaluate_json(inp_json: str, bins_json: str = "null") -> str:
    """JSON in, JSON out, so the browser needs no type conversion."""
    assert _ENGINE is not None, "call boot() first"
    return json.dumps(_ENGINE.evaluate(json.loads(inp_json), json.loads(bins_json)), default=float)

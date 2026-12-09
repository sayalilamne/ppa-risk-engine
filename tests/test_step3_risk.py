"""Tests for the Monte Carlo risk engine and optimizer (step 3)."""
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from ppa_engine import optimizer, risk
from ppa_engine.contracts import BlockSwap, VPPA, physical_ppa_cost
from ppa_engine.finance import FinanceInputs
from ppa_engine.portfolio import Portfolio, settle_year
from ppa_engine.timeindex import model_hours


@pytest.fixture(scope="module")
def market_df():
    idx = model_hours(2025)[: 24 * 14]          # two weeks keeps tests fast
    rng = np.random.default_rng(3)
    hour = idx.tz_convert("America/Los_Angeles").hour.to_numpy()
    solar = np.clip(np.sin((hour - 6) / 12 * np.pi), 0, None)
    hub = 45 - 40 * solar + rng.normal(0, 8, len(idx))
    return pd.DataFrame({"hub_lmp": hub, "load_lmp": hub + 2 + rng.normal(0, 1, len(idx)),
                         "load_mw": 200 + 10 * solar, "solar_mw_per_mw": solar,
                         "wind_mw_per_mw": np.clip(0.35 + 0.2 * np.cos(hour / 24 * 2 * np.pi), 0, 1)}, index=idx)


F = FinanceInputs(term_years=3, start_year=2027, reference_year=2025)


def test_var_cvar_known_values():
    x = np.arange(1, 101, dtype=float)              # 1..100
    var, cvar = risk.var_cvar(x, 0.95)
    assert var == pytest.approx(95.05)
    assert cvar == pytest.approx(np.mean(np.arange(96, 101)))
    assert cvar >= var


def test_draws_reproducible_and_mean_preserving():
    r = risk.RiskInputs(n_paths=20000, seed=7)
    d1, d2 = risk.draw(r, F), risk.draw(r, F)
    assert np.array_equal(d1.Z, d2.Z)
    assert d1.Z.mean() == pytest.approx(1.0, abs=0.02)
    assert d1.v.mean() == pytest.approx(1.0, abs=0.02)
    assert d1.b.mean() == pytest.approx(1.0, abs=0.02)
    assert d1.f_wind.mean() == pytest.approx(1.0, abs=0.01)


def test_wind_volume_correlates_with_price_shock():
    r = risk.RiskInputs(n_paths=20000, seed=1, wind_price_corr=-0.5)
    d = risk.draw(r, F)
    step = np.diff(np.log(d.Z), axis=1)            # this year's price shock (years 2..n)
    assert np.corrcoef(step.ravel(), d.f_wind[:, 1:].ravel())[0, 1] < -0.4


def test_switching_off_all_drivers_gives_deterministic_base_case(market_df):
    r = risk.RiskInputs(n_paths=5, price_on=False, volume_on=False, basis_on=False)
    m = risk.Market(market_df)
    a = risk.aggregates(m, F, risk.draw(r, F))
    p = Portfolio("A", "a")
    x = risk.pv(risk.portfolio_costs(a, p, F), F)
    assert np.allclose(x, x[0])
    expected = sum(F.discount_factor(y) * settle_year(market_df, p, y, F.price_factor(y))["net_cost"].sum()
                   for y in F.years())
    assert x[0] == pytest.approx(expected, rel=1e-9)


@pytest.mark.parametrize("rule", ["none", "floor_zero", "suspend"])
def test_aggregate_shortcut_matches_direct_hourly_settlement(market_df, rule):
    """The linear shortcut must equal settling every hour directly, path by path."""
    r = risk.RiskInputs(n_paths=4, seed=11)
    m = risk.Market(market_df)
    d = risk.draw(r, F)
    a = risk.aggregates(m, F, d, rules=(rule,))
    p = Portfolio("X", "x", (VPPA("solar", 120, 30, 0.01, 0.005, rule), VPPA("wind", 80, 45, 0, 0, rule)),
                  BlockSwap(50, 38, 0.02))
    fast = risk.portfolio_costs(a, p, F)
    for s in range(r.n_paths):
        for y in range(F.term_years):
            hub, load_p = m.prices(F.price_factor(y + 1) * d.Z[[s], y], d.v[[s], y], d.e[[s], y], d.b[[s], y])
            dfy = market_df.copy()
            dfy["hub_lmp"], dfy["load_lmp"] = hub[0], load_p[0]
            dfy["solar_mw_per_mw"] *= d.f_solar[s, y]
            dfy["wind_mw_per_mw"] *= d.f_wind[s, y]
            direct = settle_year(dfy, p, y + 1)["net_cost"].sum()
            assert fast[s, y] == pytest.approx(direct, rel=1e-9)


def test_physical_shortcut_matches_hourly_physical_cost(market_df):
    r = risk.RiskInputs(n_paths=3, seed=5)
    m = risk.Market(market_df)
    d = risk.draw(r, F)
    a = risk.aggregates(m, F, d)
    p = Portfolio("P", "p", (VPPA("solar", 400, 30),))     # big enough to create surplus hours
    fast = risk.portfolio_costs(a, p, F, physical=True, m=m)
    for s in range(r.n_paths):
        for y in range(F.term_years):
            hub, load_p = m.prices(F.price_factor(y + 1) * d.Z[[s], y], d.v[[s], y], d.e[[s], y], d.b[[s], y])
            gen = market_df["solar_mw_per_mw"].to_numpy() * 400 * d.f_solar[s, y]
            direct = physical_ppa_cost(m.load, gen, 30, load_p[0], hub[0]).sum()
            assert fast[s, y] == pytest.approx(direct, rel=1e-9)


def test_hedge_reduces_price_risk(market_df):
    r = risk.RiskInputs(n_paths=500, volume_on=False, basis_on=False)
    m = risk.Market(market_df)
    a = risk.aggregates(m, F, risk.draw(r, F))
    base = risk.pv(risk.portfolio_costs(a, Portfolio("A", "a"), F), F)
    hedged = risk.pv(risk.portfolio_costs(a, Portfolio("H", "h", swap=BlockSwap(200, 40)), F), F)
    met = risk.risk_metrics(hedged, base)
    assert hedged.std() < 0.2 * base.std()
    assert met["hedge_effectiveness"] > 0.8


def test_efficient_mask():
    cost = np.array([1, 2, 3, 2, 4.0])
    risk_ = np.array([5, 3, 1, 4, 2.0])
    assert optimizer.efficient_mask(cost, risk_).tolist() == [True, True, True, False, False]


def test_choose_respects_constraints():
    g = pd.DataFrame({"expected": [1.0, 2.0, 3.0], "cvar95": [9.0, 4.0, 3.0],
                      "annual_matching": [0.0, 0.6, 0.9], "hourly_cfe": [0.0, 0.4, 0.7]})
    assert optimizer.choose(g, "min_cost").name == 0
    assert optimizer.choose(g, "min_cost", min_annual_matching=0.5).name == 1
    assert optimizer.choose(g, "min_risk").name == 2
    assert optimizer.choose(g, "balanced", lam=0.5, min_hourly_cfe=0.6).name == 2
    with pytest.raises(ValueError):
        optimizer.choose(g, "min_cost", min_annual_matching=0.95)


def test_matching_for_shares(market_df):
    m = risk.Market(market_df)
    am, cfe = optimizer.matching_for(m, 0.3, 0.2)
    assert am == pytest.approx(0.5)
    assert cfe <= am


def test_shape_cost_positive_for_solar(market_df):
    m = risk.Market(market_df)
    s = risk.shape_cost(m, VPPA("solar", 100, 40), 1.0)
    assert s["capture_price"] < s["load_weighted_price"]
    assert s["shape_cost_year1"] > 0


def test_d24_built_only_when_shares_set(market_df):
    from ppa_engine import strategies
    df = market_df.assign(load_mw=100.0, solar_mw_per_mw=0.3, wind_mw_per_mw=0.3)
    a = {"A26": 55, "A27": 65, "A28": 0, "A31": 0.005, "A32": 0, "A33": "none", "A34": 40,
         "A35": 0.6, "A36": 0.35, "A37": 0.35, "A38": 0, "A39": 0.5, "A40": 0.6}
    assert [p.name for p in strategies.build(df, a)] == ["A", "B", "C", "D"]
    a.update({"A57": 0.3, "A58": 0.4, "A59": 0.5})
    ports = strategies.build(df, a)
    assert [p.name for p in ports] == ["A", "B", "C", "D", "D24"]
    d24 = ports[-1]
    assert {c.technology for c in d24.vppas} == {"solar", "wind"}
    assert d24.swap.mw == pytest.approx(50.0)

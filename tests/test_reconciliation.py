"""Reconciliation, edge-case and benchmark tests (audit pass).

1. The all-market strategy reconciles to the modeled market exposure.
2. A zero-volume PPA or swap produces no settlement.
3. A fixed-price hedge responds correctly to market price changes.
4. A zero-generation asset earns no generation-based settlement or clean credit.
5. Correlated market and generation scenarios behave as intended.
6. The optimized portfolio is checked against an independently calculated baseline.
Plus: physical vs virtual settlement, annual vs hourly cash flows, and reproducibility.
"""
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from ppa_engine import optimizer, risk
from ppa_engine.contracts import BlockSwap, VPPA, physical_ppa_cost, swap_settlement, vppa_settlement
from ppa_engine.finance import FinanceInputs, annual_cashflows, summarize
from ppa_engine.portfolio import Portfolio, matching, settle_year
from ppa_engine.timeindex import model_hours

F = FinanceInputs(term_years=3, start_year=2027, reference_year=2025)


@pytest.fixture(scope="module")
def df():
    idx = model_hours(2025)[: 24 * 14]
    rng = np.random.default_rng(21)
    hour = idx.tz_convert("America/Los_Angeles").hour.to_numpy()
    solar = np.clip(np.sin((hour - 6) / 12 * np.pi), 0, None)
    hub = 45 - 40 * solar + rng.normal(0, 8, len(idx))
    return pd.DataFrame({"hub_lmp": hub, "load_lmp": hub + 2 + rng.normal(0, 1, len(idx)),
                         "load_mw": 200 + 10 * solar, "solar_mw_per_mw": solar,
                         "wind_mw_per_mw": np.clip(0.35 + 0.2 * np.cos(hour / 24 * 2 * np.pi), 0, 1)}, index=idx)


# ------------------------------------------------- 1. all-market reconciles to exposure
def test_all_market_strategy_equals_load_times_load_price(df):
    """Strategy A's cost is exactly sum(load x load-zone price), every year, with no contract lines."""
    cf = annual_cashflows(df, Portfolio("A", "a"), F)
    for y in F.years():
        exposure = float((df["load_mw"] * df["load_lmp"]).sum()) * F.price_factor(y)
        assert cf.loc[y, "net_cost"] == pytest.approx(exposure, rel=1e-12)
        assert cf.loc[y, "grid_cost"] == pytest.approx(exposure, rel=1e-12)
    assert (cf[["solar_vppa", "wind_vppa", "swap", "clean_gen_mwh"]] == 0).all().all()


def test_all_market_monte_carlo_equals_grid_aggregate(df):
    """In every simulated future, A's cost is the simulated grid bill and nothing else."""
    m = risk.Market(df)
    d = risk.draw(risk.RiskInputs(n_paths=50, seed=3), F)
    a = risk.aggregates(m, F, d)
    cost = risk.portfolio_costs(a, Portfolio("A", "a"), F)
    np.testing.assert_allclose(cost, a.grid, rtol=0, atol=0)
    s, y = 7, 1
    _, load_p = m.prices(F.price_factor(y + 1) * d.Z[[s], y], d.v[[s], y], d.e[[s], y], d.b[[s], y])
    assert cost[s, y] == pytest.approx(float(load_p[0] @ m.load), rel=1e-9)


# ------------------------------------------------- 2. zero volume -> zero settlement
def test_zero_volume_contracts_settle_nothing(df):
    hub = df["hub_lmp"].to_numpy()
    for rule in ("none", "floor_zero", "suspend"):
        assert np.all(vppa_settlement(hub, np.zeros_like(hub), 55.0, rule) == 0)
    assert np.all(swap_settlement(hub, 0.0, 40.0) == 0)
    zero = Portfolio("Z", "z", (VPPA("solar", 0.0, 55.0), VPPA("wind", 0.0, 65.0)), BlockSwap(0.0, 40.0))
    h, base = settle_year(df, zero), settle_year(df, Portfolio("A", "a"))
    assert np.all(h["vppa_settlement"] == 0) and np.all(h["swap_settlement"] == 0)
    np.testing.assert_allclose(h["net_cost"], base["net_cost"])


def test_zero_volume_in_monte_carlo_matches_market_only(df):
    m = risk.Market(df)
    a = risk.aggregates(m, F, risk.draw(risk.RiskInputs(n_paths=40, seed=9), F))
    zero = Portfolio("Z", "z", (VPPA("solar", 0.0, 55.0), VPPA("wind", 0.0, 65.0)), BlockSwap(0.0, 40.0))
    np.testing.assert_allclose(risk.portfolio_costs(a, zero, F), a.grid)
    np.testing.assert_allclose(risk.portfolio_costs(a, zero, F, physical=True, m=m), a.grid)


# ------------------------------------------------- 3. fixed-price hedge vs price changes
@pytest.mark.parametrize("shift", [-30.0, -5.0, 10.0, 80.0])
def test_swap_settlement_moves_one_for_one_with_price(df, shift):
    """d(settlement)/d(price) = Q per hour: buyer receives more when prices rise."""
    hub = df["hub_lmp"].to_numpy()
    q = 120.0
    base = swap_settlement(hub, q, 40.0).sum()
    moved = swap_settlement(hub + shift, q, 40.0).sum()
    assert moved - base == pytest.approx(q * shift * len(hub), rel=1e-12)


@pytest.mark.parametrize("hedge_mw", [0.0, 100.0, 205.0, 300.0])
def test_cost_sensitivity_equals_unhedged_volume(df, hedge_mw):
    """Shift every hub and load price by $1: net cost changes by (load - swap volume) MWh.
    Fully hedged -> no change; over-hedged -> cost falls when prices rise."""
    p = Portfolio("H", "h", swap=BlockSwap(hedge_mw, 40.0) if hedge_mw else None)
    up = df.assign(hub_lmp=df["hub_lmp"] + 1.0, load_lmp=df["load_lmp"] + 1.0)
    d_cost = settle_year(up, p)["net_cost"].sum() - settle_year(df, p)["net_cost"].sum()
    assert d_cost == pytest.approx(df["load_mw"].sum() - hedge_mw * len(df), rel=1e-9)


def test_flat_load_fully_swapped_is_price_locked():
    """Flat load, flat swap of the same size, zero basis: cost = strike x MWh at any price level."""
    idx = model_hours(2025)[:48]
    for level in (-20.0, 0.0, 35.0, 250.0):
        d = pd.DataFrame({"hub_lmp": level + np.sin(np.arange(48)), "load_mw": 150.0,
                          "solar_mw_per_mw": 0.0, "wind_mw_per_mw": 0.0}, index=idx)
        d["load_lmp"] = d["hub_lmp"]
        h = settle_year(d, Portfolio("S", "s", swap=BlockSwap(150.0, 42.0)))
        assert h["net_cost"].sum() == pytest.approx(42.0 * 150.0 * 48)


# ------------------------------------------------- 4. zero generation -> no credits
def test_zero_generation_asset_earns_nothing(df):
    dark = df.assign(solar_mw_per_mw=0.0, wind_mw_per_mw=0.0)
    p = Portfolio("X", "x", (VPPA("solar", 300.0, 55.0), VPPA("wind", 200.0, 65.0)))
    h = settle_year(dark, p)
    assert np.all(h["vppa_settlement"] == 0)
    assert np.all(h["clean_gen_mwh"] == 0)
    mt = matching(h)
    assert mt["annual_matching"] == 0 and mt["hourly_cfe"] == 0 and mt["surplus_clean_mwh"] == 0
    np.testing.assert_allclose(h["net_cost"], settle_year(dark, Portfolio("A", "a"))["net_cost"])
    # physical PPA with no output: buyer pays nothing at the strike and buys all load at the load price
    phys = physical_ppa_cost(dark["load_mw"], np.zeros(len(dark)), 55.0, dark["load_lmp"], dark["hub_lmp"])
    np.testing.assert_allclose(phys, dark["load_mw"] * dark["load_lmp"])


def test_zero_volume_draw_removes_contract_settlement(df):
    """If a simulated year has zero output (volume factor 0), the VPPA settles nothing that year."""
    m = risk.Market(df)
    d = risk.draw(risk.RiskInputs(n_paths=10, seed=4), F)
    d.f_solar[:, 1] = 0.0
    a = risk.aggregates(m, F, d)
    p = Portfolio("S", "s", (VPPA("solar", 250.0, 55.0),))
    cost = risk.portfolio_costs(a, p, F)
    np.testing.assert_allclose(cost[:, 1], a.grid[:, 1])
    assert not np.allclose(cost[:, 0], a.grid[:, 0])


# ------------------------------------------------- 5. correlated scenarios
@pytest.mark.parametrize("rho", [-0.6, -0.3, 0.0, 0.4])
def test_wind_price_correlation_matches_input(rho):
    f = FinanceInputs(term_years=15, start_year=2027, reference_year=2025)
    r = risk.RiskInputs(n_paths=4000, seed=1, wind_price_corr=rho)
    d = risk.draw(r, f)
    lead = f.start_year - f.reference_year
    # the yearly log price shock is the increment of log Z; recover it from Z
    logz = np.log(d.Z)
    shock_y = np.diff(np.concatenate([np.zeros((r.n_paths, 1)), logz], axis=1), axis=1)[:, 1:]
    wind = d.f_wind[:, 1:]
    corr = np.corrcoef(shock_y.ravel(), wind.ravel())[0, 1]
    assert corr == pytest.approx(rho, abs=0.03)
    assert lead == 2


def test_correlation_changes_dependence_not_the_marginals():
    f = FinanceInputs(term_years=15, start_year=2027, reference_year=2025)
    a = risk.draw(risk.RiskInputs(n_paths=4000, seed=2, wind_price_corr=-0.3), f)
    b = risk.draw(risk.RiskInputs(n_paths=4000, seed=2, wind_price_corr=0.0), f)
    np.testing.assert_array_equal(a.Z, b.Z)                      # price paths untouched
    assert a.f_wind.mean() == pytest.approx(1.0, abs=0.01)
    assert a.f_wind.std() == pytest.approx(b.f_wind.std(), rel=0.03)
    assert np.corrcoef(a.f_solar.ravel(), a.f_wind.ravel())[0, 1] == pytest.approx(0, abs=0.03)


def test_low_wind_years_are_expensive_years():
    """Negative correlation: the lowest-wind decile of path-years sees higher price shocks."""
    f = FinanceInputs(term_years=15, start_year=2027, reference_year=2025)
    r = risk.RiskInputs(n_paths=4000, seed=5, wind_price_corr=-0.3)
    d = risk.draw(r, f)
    shock = np.diff(np.log(d.Z), axis=1).ravel()
    wind = d.f_wind[:, 1:].ravel()
    low = wind <= np.quantile(wind, 0.1)
    high = wind >= np.quantile(wind, 0.9)
    assert shock[low].mean() > 0 > shock[high].mean()


# ------------------------------------------------- 6. optimizer vs independent baselines
@pytest.fixture(scope="module")
def opt_setup(df):
    m = risk.Market(df)
    a = risk.aggregates(m, F, risk.draw(risk.RiskInputs(n_paths=300, seed=8), F))
    terms = optimizer.ContractTerms(30.0, 40.0, 38.0)
    shares = np.round(np.arange(0, 0.61, 0.1), 2)
    swaps = np.round(np.arange(0, 0.81, 0.2), 2)
    g = optimizer.grid_search(a, m, F, terms, shares, shares, swaps, 1.2)
    return m, a, terms, g


def test_optimizer_cost_matches_independent_hourly_recalculation(df, opt_setup):
    """Re-price the optimizer's pick from scratch, hour by hour, path by path, without the shortcut."""
    m, a, terms, g = opt_setup
    pick = optimizer.choose(g, "balanced", 0.5, 0.3)
    p = optimizer.make_portfolio("P", "p", m, terms, pick["solar_share"], pick["wind_share"], pick["swap_share"])
    d = a.draws
    dfs = np.array([F.discount_factor(y) for y in F.years()])
    independent = np.zeros(d.Z.shape[0])
    for s in range(d.Z.shape[0]):
        for y in range(F.term_years):
            hub, load_p = m.prices(F.price_factor(y + 1) * d.Z[[s], y], d.v[[s], y], d.e[[s], y], d.b[[s], y])
            dfy = df.assign(hub_lmp=hub[0], load_lmp=load_p[0],
                            solar_mw_per_mw=df["solar_mw_per_mw"] * d.f_solar[s, y],
                            wind_mw_per_mw=df["wind_mw_per_mw"] * d.f_wind[s, y])
            independent[s] += dfs[y] * settle_year(dfy, p, y + 1)["net_cost"].sum()
    assert independent.mean() == pytest.approx(pick["expected"], rel=1e-9)
    assert risk.var_cvar(independent)[1] == pytest.approx(pick["cvar95"], rel=1e-9)


def test_optimizer_beats_every_simple_benchmark_on_its_objective(opt_setup):
    """The pick must score no worse than market-only, solar-only, wind-only, 50/50 and swap-only
    benchmarks that meet the same constraint, and no feasible mix may beat it."""
    _, _, _, g = opt_setup
    lam, target = 0.5, 0.3
    pick = optimizer.choose(g, "balanced", lam, target)
    s = optimizer.score(g, "balanced", lam)
    pick_score = pick["expected"] + lam * (pick["cvar95"] - pick["expected"])
    feasible = g["annual_matching"] >= target - 1e-9
    assert pick_score == pytest.approx(s[feasible].min())
    for sol, wnd, swp in ((0, 0, 0), (0.6, 0, 0), (0, 0.6, 0), (0.3, 0.3, 0), (0, 0, 0.8), (0.3, 0, 0.4)):
        row = g[np.isclose(g.solar_share, sol) & np.isclose(g.wind_share, wnd) & np.isclose(g.swap_share, swp)]
        assert len(row) == 1
        if row["annual_matching"].iloc[0] >= target - 1e-9:
            assert pick_score <= s[row.index[0]] + 1e-6


def test_explain_reports_binding_constraints_and_rejections(opt_setup):
    _, _, _, g = opt_setup
    bench = {"A": (0, 0, 0), "Solar only": (0.6, 0, 0)}
    e = optimizer.explain(g, "balanced", 0.5, 0.3, 0.0, 1.2,
                          {"solar_share": (0, 0.6), "wind_share": (0, 0.6), "swap_share": (0, 0.8)},
                          {"solar_share": 0.1, "wind_share": 0.1, "swap_share": 0.2}, bench)
    sel = e["selected"]
    assert sel["d_score"] == 0 and sel["feasible"]
    assert e["n_feasible"] == int((g["annual_matching"] >= 0.3 - 1e-9).sum())
    # every feasible rejected alternative scores no better than the pick
    for r in e["rejected"]:
        if r["feasible"]:
            assert r["d_score"] >= -1e-6
        assert r["why_rejected"]
    # a binding clean-energy target has a non-negative cost of tightening
    c = next(c for c in e["constraints"] if c["name"] == "Minimum annual matching")
    if c["binding"]:
        assert c["tighten_one_step"] >= -1e-6 and c["relax_one_step"] <= 1e-6
    # each marginal move is either unavailable or no better than the pick (when feasible)
    for mv in e["marginal"]:
        if mv["available"] and mv["feasible"]:
            assert mv["d_score"] >= -1e-6


# ------------------------------------------------- physical vs virtual settlement
def test_physical_minus_virtual_equals_basis_on_matched_energy(df):
    """Hour by hour: virtual cost - physical cost = min(load, gen) x (P_load - P_hub).
    Physical delivery removes basis on matched energy; surplus is sold at the hub either way."""
    load = df["load_mw"].to_numpy()
    gen = df["solar_mw_per_mw"].to_numpy() * 400        # big enough for surplus hours
    hub, p_load, k = df["hub_lmp"].to_numpy(), df["load_lmp"].to_numpy(), 35.0
    virtual = load * p_load - vppa_settlement(hub, gen, k)
    physical = physical_ppa_cost(load, gen, k, p_load, hub)
    np.testing.assert_allclose(virtual - physical, np.minimum(load, gen) * (p_load - hub), atol=1e-6)
    assert (gen > load).any() and (gen < load).any()


def test_physical_vs_virtual_in_monte_carlo(df):
    """Same identity, summed over a year, through the simulation shortcut (virtual) and physical engine."""
    m = risk.Market(df)
    d = risk.draw(risk.RiskInputs(n_paths=5, seed=6), F)
    a = risk.aggregates(m, F, d)
    p = Portfolio("P", "p", (VPPA("solar", 400.0, 35.0),))
    diff = risk.portfolio_costs(a, p, F) - risk.portfolio_costs(a, p, F, physical=True, m=m)
    for s in range(5):
        for y in range(F.term_years):
            hub, load_p = m.prices(F.price_factor(y + 1) * d.Z[[s], y], d.v[[s], y], d.e[[s], y], d.b[[s], y])
            gen = m.profile["solar"] * 400 * d.f_solar[s, y]
            expect = float((np.minimum(m.load, gen) * (load_p[0] - hub[0])).sum())
            assert diff[s, y] == pytest.approx(expect, rel=1e-9, abs=1e-6)


# ------------------------------------------------- annual vs hourly cash flows
def test_annual_cashflows_reconcile_to_hourly_settlement(df):
    p = Portfolio("C", "c", (VPPA("solar", 150.0, 50.0, 0.01, 0.005), VPPA("wind", 120.0, 60.0)),
                  BlockSwap(80.0, 40.0, 0.02))
    cf = annual_cashflows(df, p, F)
    for y in F.years():
        h = settle_year(df, p, y, F.price_factor(y), F.adder)
        assert cf.loc[y, "net_cost"] == pytest.approx(h["net_cost"].sum(), rel=1e-12)
        assert cf.loc[y, "solar_vppa"] == pytest.approx(h["solar_vppa"].sum(), rel=1e-12)
        assert cf.loc[y, "wind_vppa"] == pytest.approx(h["wind_vppa"].sum(), rel=1e-12)
        assert cf.loc[y, "swap"] == pytest.approx(h["swap_settlement"].sum(), rel=1e-12)
    # the bridge: net = grid - solar - wind - swap, every year
    bridge = cf["grid_cost"] - cf["solar_vppa"] - cf["wind_vppa"] - cf["swap"]
    np.testing.assert_allclose(cf["net_cost"], bridge, rtol=1e-12)
    # PV and levelized cost from the annual table
    sm = summarize(cf)
    assert sm["pv_cost"] == pytest.approx(sum(cf.loc[y, "net_cost"] / (1 + F.discount_rate) ** y
                                              for y in F.years()), rel=1e-12)
    pv_mwh = sum(cf.loc[y, "load_mwh"] / (1 + F.discount_rate) ** y for y in F.years())
    assert sm["levelized_cost"] == pytest.approx(sm["pv_cost"] / pv_mwh, rel=1e-12)


def test_deterministic_simulation_equals_finance_engine(df):
    """With every random driver off, the Monte Carlo engine returns the step 2 cash flows exactly."""
    m = risk.Market(df)
    r = risk.RiskInputs(n_paths=2, price_on=False, volume_on=False, basis_on=False)
    a = risk.aggregates(m, F, risk.draw(r, F))
    p = Portfolio("C", "c", (VPPA("solar", 150.0, 50.0, 0.01, 0.005), VPPA("wind", 120.0, 60.0)),
                  BlockSwap(80.0, 40.0, 0.02))
    np.testing.assert_allclose(risk.portfolio_costs(a, p, F)[0], annual_cashflows(df, p, F)["net_cost"],
                               rtol=1e-9)


# ------------------------------------------------- reproducibility
def test_same_seed_same_results_different_seed_different_results(df):
    m = risk.Market(df)
    p = Portfolio("D", "d", (VPPA("wind", 150.0, 45.0),), BlockSwap(100.0, 40.0))

    def run(seed):
        a = risk.aggregates(m, F, risk.draw(risk.RiskInputs(n_paths=200, seed=seed), F))
        return risk.pv(risk.portfolio_costs(a, p, F), F)

    np.testing.assert_array_equal(run(42), run(42))
    assert not np.array_equal(run(42), run(43))


def test_aggregates_are_finite(df):
    """Guards the matmul RuntimeWarnings some BLAS builds emit: the numbers themselves must be finite."""
    m = risk.Market(df)
    a = risk.aggregates(m, F, risk.draw(risk.RiskInputs(n_paths=100, seed=1), F),
                        rules=("none", "floor_zero", "suspend"))
    for arr in (a.grid, a.swap_value, *a.rev.values(), *a.gen.values(), *a.rev_load.values()):
        assert np.isfinite(arr).all()

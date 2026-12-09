"""Formula tests for settlement, finance and matching (step 2)."""
import numpy as np
import pandas as pd
import pytest

from ppa_engine.contracts import (BlockSwap, VPPA, physical_ppa_cost, reference_price,
                                  swap_settlement, vppa_settlement)
from ppa_engine.finance import FinanceInputs, annual_cashflows, break_even_strike, summarize
from ppa_engine.portfolio import Portfolio, matching, settle_year, size_for_share


# ---------------------------------------------------------------- settlement signs
def test_vppa_buyer_pays_when_market_below_strike():
    # Worked example from the study guide: hub $20, strike $50, 150 MWh -> buyer pays $4,500.
    assert vppa_settlement(np.array([20.0]), np.array([150.0]), 50.0)[0] == pytest.approx(-4500)


def test_vppa_buyer_receives_when_market_above_strike():
    assert vppa_settlement(np.array([90.0]), np.array([150.0]), 50.0)[0] == pytest.approx(6000)


def test_net_cost_worked_example():
    # Load 212 MWh at $24, solar 150 MWh, strike $50, hub $20 -> net cost $9,588.
    df = pd.DataFrame({"hub_lmp": [20.0], "load_lmp": [24.0], "load_mw": [212.0],
                       "solar_mw_per_mw": [1.0], "wind_mw_per_mw": [0.0]})
    p = Portfolio("X", "x", (VPPA("solar", 150.0, 50.0),))
    h = settle_year(df, p)
    assert h["grid_cost"].iloc[0] == pytest.approx(5088)
    assert h["vppa_settlement"].iloc[0] == pytest.approx(-4500)
    assert h["net_cost"].iloc[0] == pytest.approx(9588)


def test_vppa_plus_grid_locks_price_when_basis_is_zero():
    # Load = generation and hub = load price: net cost per MWh equals the strike at any price.
    for price in (-30.0, 0.0, 35.0, 200.0):
        df = pd.DataFrame({"hub_lmp": [price], "load_lmp": [price], "load_mw": [100.0],
                           "solar_mw_per_mw": [1.0], "wind_mw_per_mw": [0.0]})
        h = settle_year(df, Portfolio("X", "x", (VPPA("solar", 100.0, 45.0),)))
        assert h["net_cost"].iloc[0] / 100 == pytest.approx(45.0)


# ---------------------------------------------------------------- negative prices
def test_negative_price_rules():
    hub = np.array([-20.0, 30.0])
    g = np.array([10.0, 10.0])
    assert vppa_settlement(hub, g, 50, "none").tolist() == [-700.0, -200.0]
    assert vppa_settlement(hub, g, 50, "floor_zero").tolist() == [-500.0, -200.0]
    assert vppa_settlement(hub, g, 50, "suspend").tolist() == [0.0, -200.0]
    with pytest.raises(ValueError):
        reference_price(hub, "bogus")


# ---------------------------------------------------------------- swap and physical PPA
def test_block_swap_settlement():
    s = swap_settlement(np.array([30.0, 60.0]), 50.0, 40.0)
    assert s.tolist() == [-500.0, 1000.0]


def test_physical_ppa_cost_surplus_and_shortfall():
    # Shortfall hour: pays strike on 60 MWh + buys 40 MWh at $30.
    # Surplus hour: pays strike on 150 MWh, sells 50 MWh surplus at node price $10.
    c = physical_ppa_cost(np.array([100.0, 100.0]), np.array([60.0, 150.0]), 50.0,
                          np.array([30.0, 30.0]), np.array([10.0, 10.0]))
    assert c.tolist() == [60 * 50 + 40 * 30, 150 * 50 - 50 * 10]


def test_physical_and_virtual_match_without_basis():
    load, gen, k = np.array([100.0, 100.0]), np.array([60.0, 150.0]), 50.0
    p = np.array([30.0, 10.0])
    phys = physical_ppa_cost(load, gen, k, p, p).sum()
    virt = (load * p).sum() - vppa_settlement(p, gen, k).sum()
    assert phys == pytest.approx(virt)


# ---------------------------------------------------------------- escalation, sizing, matching
def test_strike_escalator_and_degradation():
    c = VPPA("solar", 1, 50.0, escalator=0.02, degradation=0.005)
    assert c.strike_in_year(1) == 50.0
    assert c.strike_in_year(3) == pytest.approx(50 * 1.02 ** 2)
    assert c.output_factor(11) == pytest.approx(0.995 ** 10)
    assert BlockSwap(10, 40, 0.01).strike_in_year(2) == pytest.approx(40.4)


def test_size_for_share():
    assert size_for_share(0.5, 1_000_000, 2_500) == pytest.approx(200)


def test_matching_annual_vs_hourly():
    h = pd.DataFrame({"load_mwh": [100.0, 100.0], "clean_gen_mwh": [200.0, 0.0]})
    m = matching(h)
    assert m["annual_matching"] == pytest.approx(1.0)
    assert m["hourly_cfe"] == pytest.approx(0.5)
    assert m["surplus_clean_mwh"] == pytest.approx(100)


def test_swap_adds_no_clean_energy():
    df = pd.DataFrame({"hub_lmp": [30.0], "load_lmp": [30.0], "load_mw": [100.0],
                       "solar_mw_per_mw": [0.0], "wind_mw_per_mw": [0.0]})
    h = settle_year(df, Portfolio("X", "x", swap=BlockSwap(50, 40)))
    assert matching(h)["hourly_cfe"] == 0


# ---------------------------------------------------------------- finance
def _toy_df(n=48):
    rng = np.random.default_rng(1)
    hub = rng.normal(35, 15, n)
    return pd.DataFrame({"hub_lmp": hub, "load_lmp": hub + 2, "load_mw": np.full(n, 100.0),
                         "solar_mw_per_mw": np.tile(np.r_[np.zeros(6), np.full(12, 0.5), np.zeros(6)], n // 24),
                         "wind_mw_per_mw": np.full(n, 0.3)})


def test_discount_and_price_factors():
    f = FinanceInputs(reference_year=2025, start_year=2027, discount_rate=0.1, price_escalation=0.02)
    assert f.discount_factor(2) == pytest.approx(1 / 1.21)
    assert f.price_factor(1) == pytest.approx(1.02 ** 2)
    assert f.price_factor(1, scenario=1.5) == pytest.approx(1.5 * 1.02 ** 2)


def test_business_as_usual_pv_matches_hand_calc():
    df = _toy_df()
    f = FinanceInputs(term_years=3, discount_rate=0.08, price_escalation=0.0, start_year=2025)
    cf = annual_cashflows(df, Portfolio("A", "a"), f)
    yearly = (df["load_mw"] * df["load_lmp"]).sum()
    assert summarize(cf)["pv_cost"] == pytest.approx(sum(yearly / 1.08 ** y for y in (1, 2, 3)))


@pytest.mark.parametrize("rule", ["none", "floor_zero", "suspend"])
def test_break_even_strike_gives_zero_pv_settlement(rule):
    df = _toy_df()
    f = FinanceInputs(term_years=5, start_year=2027)
    c = VPPA("solar", 10.0, 0.0, escalator=0.01, degradation=0.005, negative_price_rule=rule)
    k = break_even_strike(df, c, f)
    c_be = VPPA("solar", 10.0, k, 0.01, 0.005, rule)
    cf_a = annual_cashflows(df, Portfolio("A", "a"), f)
    cf_be = annual_cashflows(df, Portfolio("X", "x", (c_be,)), f)
    assert summarize(cf_be)["pv_cost"] == pytest.approx(summarize(cf_a)["pv_cost"], rel=1e-9)


def test_hedge_narrows_cost_range():
    df = _toy_df()
    f = FinanceInputs(term_years=3)
    hedged = Portfolio("H", "h", swap=BlockSwap(100.0, 35.0))
    spread = lambda p: (summarize(annual_cashflows(df, p, f, 1.5))["pv_cost"]
                        - summarize(annual_cashflows(df, p, f, 0.7))["pv_cost"])
    assert spread(hedged) < spread(Portfolio("A", "a"))

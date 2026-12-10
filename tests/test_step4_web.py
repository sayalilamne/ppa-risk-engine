"""Step 4: the in-browser engine (web.py) must reproduce the step 2 and step 3 engines."""
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from ppa_engine import risk, web
from ppa_engine.finance import FinanceInputs, annual_cashflows
from ppa_engine.timeindex import model_hours

F = FinanceInputs(term_years=4, start_year=2027, reference_year=2025)
R = risk.RiskInputs(n_paths=300, seed=7)
INP = {"solar_share": 0.3, "wind_share": 0.4, "swap_share": 0.5, "solar_strike": 30.0, "wind_strike": 45.0,
       "swap_strike": 40.0, "strike_escalator": 0.01, "negative_price_rule": "none",
       "solar_structure": "virtual", "wind_structure": "virtual", "discount_rate": 0.075,
       "price_escalation": 0.025, "scenario_low": 0.7, "scenario_high": 1.5, "alpha": 0.95}


@pytest.fixture(scope="module")
def df():
    idx = model_hours(2025)[: 24 * 21]
    rng = np.random.default_rng(5)
    hour = idx.tz_convert("America/Los_Angeles").hour.to_numpy()
    solar = np.clip(np.sin((hour - 6) / 12 * np.pi), 0, None)
    hub = 40 - 45 * solar + rng.normal(0, 8, len(idx))
    return pd.DataFrame({"hub_lmp": hub, "load_lmp": hub + 2 + rng.normal(0, 1, len(idx)),
                         "load_mw": 200 + 10 * solar, "solar_mw_per_mw": solar * 0.9,
                         "wind_mw_per_mw": np.clip(0.35 + 0.2 * np.cos(hour / 24 * 2 * np.pi), 0, 1)}, index=idx)


def make_engine(df, f=F):
    m = risk.Market(df)
    agg = risk.aggregates(m, f, risk.draw(R, f), f.adder, rules=web.RULES)
    packed = web.pack_aggregates(agg)
    mc = web.unpack_aggregates(type("Z", (), {"files": list(packed), "__getitem__": lambda s, k: packed[k]})())
    defaults = {"solar_degradation": 0.005, "wind_degradation": 0.0, "inputs": INP}
    return web.Engine(df, mc, f, defaults), m


@pytest.mark.parametrize("rule", ["none", "floor_zero", "suspend"])
def test_deterministic_matches_step2_cashflows(df, rule):
    eng, _ = make_engine(df)
    inp = {**INP, "negative_price_rule": rule}
    p = eng.portfolio(inp)
    expected = annual_cashflows(df, p, F)["net_cost"].to_numpy()
    got = np.array(eng.evaluate(inp)["deterministic"]["components"]["net"])
    np.testing.assert_allclose(got, expected, rtol=1e-9)


def test_escalation_rescaling_matches_rebuilt_engine(df):
    """Changing escalation in the browser rescales prices; it must equal rebuilding at that escalation."""
    eng, _ = make_engine(df)
    f2 = replace(F, price_escalation=0.04)
    eng2, _ = make_engine(df, f2)
    inp = {**INP, "price_escalation": 0.04}
    a, b = eng.evaluate(inp), eng2.evaluate(inp)
    assert a["deterministic"]["pv_cost"] == pytest.approx(b["deterministic"]["pv_cost"], rel=1e-9)
    assert a["risk"]["expected"] == pytest.approx(b["risk"]["expected"], rel=1e-5)   # float32 storage
    assert a["risk"]["cvar95"] == pytest.approx(b["risk"]["cvar95"], rel=1e-5)


def test_monte_carlo_matches_step3_engine(df):
    eng, m = make_engine(df)
    p = eng.portfolio(INP)
    agg = risk.aggregates(m, F, risk.draw(R, F), F.adder)
    exact = risk.pv(risk.portfolio_costs(agg, p, F), F)
    got = eng.evaluate(INP)["risk"]
    assert got["expected"] == pytest.approx(exact.mean(), rel=1e-5)
    assert got["cvar95"] == pytest.approx(risk.var_cvar(exact)[1], rel=1e-5)


def test_physical_close_to_exact_hourly_surplus(df):
    """Physical surplus basis is taken at P50 output; check it stays within 0.5% of the exact engine."""
    eng, m = make_engine(df)
    inp = {**INP, "solar_share": 0.9, "solar_structure": "physical", "wind_structure": "physical"}
    p = eng.portfolio(inp)
    agg = risk.aggregates(m, F, risk.draw(R, F), F.adder)
    exact = risk.pv(risk.portfolio_costs(agg, p, F, physical=True, m=m), F)
    got = eng.evaluate(inp)["risk"]["expected"]
    assert got == pytest.approx(exact.mean(), rel=5e-3)


def test_fixed_share_and_matching(df):
    eng, _ = make_engine(df)
    out = eng.evaluate({**INP, "swap_share": 0.0})["matching"]
    assert out["annual_matching"] == pytest.approx(0.7, rel=1e-9)
    assert out["fixed_price_share"] == pytest.approx(0.7, rel=1e-9)
    assert 0 < out["hourly_cfe"] <= out["annual_matching"]
    assert len(out["cfe_heat"]) == 12 and len(out["cfe_heat"][0]) == 24


def test_json_round_trip(tmp_path, df):
    eng, _ = make_engine(df)
    web._ENGINE = eng
    import json
    out = json.loads(web.evaluate_json(json.dumps({"wind_share": 0.2})))
    assert out["inputs"]["wind_share"] == 0.2 and out["risk"]["cvar95"] > 0

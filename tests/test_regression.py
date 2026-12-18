"""Regression tests on the real 2025 data: every published number must be reproducible.

Re-runs the step 2 finance engine and the step 3 Monte Carlo (2,000 paths, seed 42)
from data/ and checks them against outputs/ and the dashboard's precomputed results,
so the README, the Excel model and the dashboard can never drift from the engine.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from ppa_engine import finance, risk, strategies  # noqa: E402

pytestmark = pytest.mark.skipif(not (ROOT / "data/processed/hourly_2025.csv").exists(),
                                reason="processed data not present")


@pytest.fixture(scope="module")
def model():
    from run_risk import ASSUMPTIONS, risk_inputs
    a = strategies.load_assumptions(ASSUMPTIONS)
    df = pd.read_csv(ROOT / f"data/processed/hourly_{a['A01']}.csv", index_col=0, parse_dates=True)
    f = strategies.finance_inputs(a)
    m = risk.Market(df)
    agg = risk.aggregates(m, f, risk.draw(risk_inputs(a), f), f.adder)
    ports = strategies.build(df, a)
    pvs = {p.name: risk.pv(risk.portfolio_costs(agg, p, f), f) for p in ports}
    return {"a": a, "df": df, "f": f, "ports": ports, "pvs": pvs}


def test_reference_year_is_complete_and_dst_safe(model):
    df = model["df"]
    assert len(df) == 8760 and df.index.is_unique
    assert (df.index.to_series().diff().dropna() == pd.Timedelta("1h")).all()
    per_day = pd.Series(1, index=df.index.tz_convert("America/Los_Angeles").date).groupby(level=0).sum()
    assert sorted(per_day.unique()) == [23, 24, 25]          # spring-forward and fall-back days
    assert (per_day == 23).sum() == 1 and (per_day == 25).sum() == 1


def test_step2_summary_reproduces(model):
    pub = pd.read_csv(ROOT / "outputs/finance/strategy_summary.csv", index_col=0)
    out, _ = finance.compare(model["df"], model["ports"], model["f"])
    for k in out.index:
        assert out.loc[k, "pv_cost"] == pytest.approx(pub.loc[k, "pv_cost"], rel=1e-9)
        assert out.loc[k, "hourly_cfe"] == pytest.approx(pub.loc[k, "hourly_cfe"], abs=1e-4)  # CSV rounds to 4 dp


def test_step3_risk_metrics_reproduce(model):
    pub = pd.read_csv(ROOT / "outputs/risk/risk_metrics.csv", index_col=0)
    base = model["pvs"]["A"]
    for k, x in model["pvs"].items():
        got = risk.risk_metrics(x, base)
        for col in ("expected", "std", "var95", "cvar95"):
            assert got[col] == pytest.approx(pub.loc[k, col], rel=1e-9), (k, col)


def test_dashboard_matches_python_engine(model):
    """The dashboard's precomputed results (float32 blocks, 4-dp hourly file) match the engine."""
    dash = json.loads((ROOT / "web/data/dashboard.json").read_text())
    pub = pd.read_csv(ROOT / "outputs/finance/strategy_summary.csv", index_col=0)
    for k, x in model["pvs"].items():
        r = dash["results"][k]
        assert r["risk"]["expected"] == pytest.approx(x.mean(), rel=1e-5), k
        assert r["risk"]["cvar95"] == pytest.approx(risk.var_cvar(x)[1], rel=1e-5), k
        assert r["deterministic"]["pv_cost"] == pytest.approx(pub.loc[k, "pv_cost"], rel=1e-5), k


def test_headline_numbers_quoted_in_the_readme(model):
    """The figures in README.md and the case study, in $M. Update the docs if this fails."""
    pvs = model["pvs"]
    m = lambda x: round(x / 1e6)  # noqa: E731
    assert m(pvs["A"].mean()) == 659 and m(risk.var_cvar(pvs["A"])[1]) == 1413
    assert m(pvs["D"].mean()) == 883 and m(risk.var_cvar(pvs["D"])[1]) == 912
    assert m(pvs["D24"].mean()) == 1036 and m(risk.var_cvar(pvs["D24"])[1]) == 1090
    assert 1 - pvs["D"].std() / pvs["A"].std() == pytest.approx(0.945, abs=0.001)


def test_optimizer_explanation_matches_the_strategies(model):
    ex = json.loads((ROOT / "outputs/risk/optimizer_explained.json").read_text())
    a = model["a"]
    for key, ids in (("D", ("A38", "A39", "A40")), ("D24", ("A57", "A58", "A59"))):
        sel = ex[key]["selected"]
        assert [sel["solar_share"], sel["wind_share"], sel["swap_share"]] == [float(a[i]) for i in ids]
        assert sel["expected"] == pytest.approx(model["pvs"][key].mean(), rel=1e-6)
    assert any(c["binding"] for c in ex["D"]["constraints"] if c["name"] == "Minimum annual matching")
    assert any(c["binding"] for c in ex["D24"]["constraints"] if c["name"] == "Minimum hourly CFE")
    assert np.isfinite([r["d_score"] for r in ex["D"]["rejected"]]).all()

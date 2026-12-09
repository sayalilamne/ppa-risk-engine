import numpy as np
import pandas as pd
import pytest

from ppa_engine import market, prices, profiles
from ppa_engine.timeindex import add_local_fields, model_hours


def test_model_year_has_8760_hours_and_handles_dst():
    idx = model_hours(2025)
    assert len(idx) == 8760
    assert idx.is_unique
    local = idx.tz_convert("America/Los_Angeles")
    assert local[0].strftime("%Y-%m-%d %H") == "2025-01-01 00"
    assert local[-1].strftime("%Y-%m-%d %H") == "2025-12-31 23"
    # Spring forward: local 02:00 on Mar 9 does not exist; fall back: 01:00 on Nov 2 appears twice.
    mar9 = local[(local.month == 3) & (local.day == 9)]
    nov2 = local[(local.month == 11) & (local.day == 2)]
    assert len(mar9) == 23 and len(nov2) == 25


def test_capture_price_is_generation_weighted():
    p = pd.Series([10.0, 100.0])
    g = pd.Series([3.0, 1.0])
    assert market.capture_price(p, g) == pytest.approx((30 + 100) / 4)


def test_capture_price_ignores_negative_generation():
    assert market.capture_price(pd.Series([10.0, 50.0]), pd.Series([1.0, -1.0])) == pytest.approx(10.0)


@pytest.mark.parametrize("v,expected", [(0, 0), (2.9, 0), (12, 1), (20, 1), (25, 0), (30, 0)])
def test_power_curve_regions(v, expected):
    assert profiles.power_curve(np.array([v]))[0] == pytest.approx(expected)


def test_power_curve_is_monotonic_between_cut_in_and_rated():
    v = np.linspace(3, 12, 50)
    assert np.all(np.diff(profiles.power_curve(v)) >= 0)


def test_wind_calibration_hits_target():
    rng = np.random.default_rng(0)
    v = rng.weibull(2.0, 8760) * 6.0
    d = profiles.WindDesign(target_net_cf=0.30)
    k = profiles.calibrate_speed_factor(v, d)
    cf = profiles.power_curve(v * k, d).mean() * (1 - d.losses)
    assert cf == pytest.approx(0.30, abs=1e-3)


def _raw_rows(year=2025, drop_hour=None, dup_hour=None):
    idx = model_hours(year)
    rows = []
    for i, t in enumerate(idx):
        if i == drop_hour:
            continue
        for node, base in [("TH_SP15_GEN-APND", 40.0), ("DLAP_SCE-APND", 42.0)]:
            comps = {"MCE": base - 1.0, "MCC": 0.5, "MCL": 0.5}
            comps["LMP"] = sum(comps.values())
            for typ, val in comps.items():
                rows.append({"INTERVALSTARTTIME_GMT": t.isoformat(), "NODE": node, "LMP_TYPE": typ, "MW": val})
                if i == dup_hour:
                    rows.append({"INTERVALSTARTTIME_GMT": t.isoformat(), "NODE": node, "LMP_TYPE": typ, "MW": val})
    return pd.DataFrame(rows)


def test_tidy_fills_gap_and_drops_duplicates():
    wide, q = prices.tidy(_raw_rows(drop_hour=100, dup_hour=200), 2025)
    assert len(wide) == 8760
    assert q["missing_hours_before_fill"]["hub_lmp"] == 1
    assert q["duplicate_values_dropped"] == 8
    assert wide.isna().sum().sum() == 0
    assert wide["basis"].iloc[0] == pytest.approx(2.0)


def test_add_local_fields_hours_range():
    df = add_local_fields(pd.DataFrame(index=model_hours(2025), data={"x": 1.0}))
    assert set(df["hour_local"]) == set(range(24))
    assert set(df["month"]) == set(range(1, 13))

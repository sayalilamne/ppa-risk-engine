"""Build the processed reference-year dataset, data-quality report and market charts.

Usage: python scripts/build_dataset.py --year 2025
Reads  data/raw/caiso/*.csv and data/raw/weather/*.json
Writes data/processed/hourly_<year>.csv
       data/processed/data_quality_<year>.json
       outputs/market_summary_<year>.csv
       outputs/charts/*.png
       docs/data_quality_report.md
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402

from ppa_engine import charts, market, prices, profiles  # noqa: E402
from ppa_engine.quality import check_hourly, write_report  # noqa: E402
from ppa_engine.timeindex import add_local_fields  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, default=2025)
    year = ap.parse_args().year

    raw = prices.load_raw(ROOT / "data/raw/caiso")
    px, price_q = prices.tidy(raw, year)

    wdir = ROOT / "data/raw/weather"
    solar = profiles.solar_profile(wdir / f"solar_{year}.json", year)
    wind, wind_info = profiles.wind_profile(wdir / f"wind_{year}.json", year)
    load = profiles.load_profile(wdir / f"solar_{year}.json", year)

    df = pd.concat([px, solar, wind, load], axis=1)
    df = add_local_fields(df)

    proc = ROOT / "data/processed"
    proc.mkdir(parents=True, exist_ok=True)
    df.drop(columns=["local_time"]).round(5).to_csv(proc / f"hourly_{year}.csv")

    checks = check_hourly(df)
    assumptions = pd.read_csv(ROOT / "data/assumptions/assumptions.csv").set_index("id")
    spike = float(assumptions.loc["A22", "value"])
    summary = market.summary(df, spike_threshold=spike)
    quality = {
        "year": year,
        "prices": price_q,
        "wind_calibration": wind_info,
        "checks": checks,
        "solar_capacity_factor_ac": float(solar.mean()),
        "load": {"peak_mw": float(load.max()), "mean_mw": float(load.mean()),
                 "min_mw": float(load.min()), "load_factor": float(load.mean() / load.max()),
                 "annual_mwh": float(load.sum())},
        "basis": market.basis_summary(df),
    }
    (proc / f"data_quality_{year}.json").write_text(json.dumps(quality, indent=2))

    out = ROOT / "outputs"
    summary.round(3).to_csv(out / f"market_summary_{year}.csv")
    paths = charts.all_charts(df, out / "charts")
    write_report(ROOT / "docs/data_quality_report.md", quality, summary, df, paths, ROOT)
    print(json.dumps({"hours": len(df), "checks_failed": [c["name"] for c in checks if not c["passed"]]}))


if __name__ == "__main__":
    main()

"""Download hourly weather for the solar and wind project sites from Open-Meteo.

Open-Meteo's historical archive serves ERA5 reanalysis (ECMWF / Copernicus) with no
API key. We use the SAME calendar year as the CAISO prices so that the hourly
correlation between weather, generation and price is preserved: a windy, cloudy
week shows up both in generation and in prices.

Sites (illustrative, chosen for where California utility-scale projects cluster):
  solar  35.00 N, -117.90 W   Antelope Valley / Rosamond, Kern County
  wind   35.05 N, -118.30 W   Tehachapi Pass wind resource area

Radiation values are averages over the PRECEDING hour (Open-Meteo convention).
All timestamps are UTC.

Usage: python scripts/fetch_weather.py --year 2025
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import requests

ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw" / "weather"

SITES = {
    "solar": {
        "latitude": 35.00,
        "longitude": -117.90,
        "hourly": "shortwave_radiation,direct_normal_irradiance,diffuse_radiation,temperature_2m,wind_speed_10m",
    },
    "wind": {
        "latitude": 35.05,
        "longitude": -118.30,
        "hourly": "wind_speed_100m,wind_speed_10m,temperature_2m",
    },
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, default=2025)
    args = ap.parse_args()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    for name, site in SITES.items():
        params = {
            **site,
            # Pad one day each side: the model year runs on Pacific-time
            # operating days, which start at 08:00 UTC on Jan 1.
            "start_date": f"{args.year - 1}-12-31",
            "end_date": f"{args.year + 1}-01-01",
            "timezone": "UTC",
            "wind_speed_unit": "ms",
        }
        r = requests.get(ARCHIVE, params=params, timeout=120)
        r.raise_for_status()
        out = RAW_DIR / f"{name}_{args.year}.json"
        out.write_text(json.dumps(r.json()))
        print(f"saved {out.name}: {len(r.json()['hourly']['time'])} hours")


if __name__ == "__main__":
    main()

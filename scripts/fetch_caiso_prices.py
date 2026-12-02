"""Download CAISO day-ahead hourly LMPs from OASIS for the reference year.

Nodes:
  TH_SP15_GEN-APND  SP15 trading hub (PPA / swap settlement point)
  DLAP_SCE-APND     SCE default load aggregation point (where the data center pays)

OASIS rejects long PRC_LMP queries and throttles rapid requests (it answers with
an error zip), so we pull 7-day windows with a pause between calls. Raw CSVs are kept unchanged in
data/raw/caiso/ so the processing step is auditable.

Usage: python scripts/fetch_caiso_prices.py --year 2025
"""
from __future__ import annotations

import argparse
import io
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

OASIS = "https://oasis.caiso.com/oasisapi/SingleZip"
NODES = ["TH_SP15_GEN-APND", "DLAP_SCE-APND"]
RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw" / "caiso"


def windows(year: int, days: int = 7):
    """Yield (start, end) UTC datetimes covering the Pacific-time year.

    OASIS takes GMT timestamps. Windows start at 07:00 UTC, one hour before
    midnight PST, so no hour is missed; processing trims to exact operating hours.
    """
    start = datetime(year, 1, 1, 7, tzinfo=timezone.utc)
    stop = datetime(year + 1, 1, 1, 9, tzinfo=timezone.utc)
    while start < stop:
        end = min(start + timedelta(days=days), stop)
        yield start, end
        start = end


def fetch(start: datetime, end: datetime, retries: int = 6) -> bytes:
    params = {
        "queryname": "PRC_LMP",
        "startdatetime": start.strftime("%Y%m%dT%H:%M-0000"),
        "enddatetime": end.strftime("%Y%m%dT%H:%M-0000"),
        "version": "12",
        "market_run_id": "DAM",
        "node": ",".join(NODES),
        "resultformat": "6",  # CSV
    }
    for attempt in range(retries):
        r = requests.get(OASIS, params=params, timeout=180)
        if r.ok and r.content[:2] == b"PK":
            z = zipfile.ZipFile(io.BytesIO(r.content))
            name = z.namelist()[0]
            if name.endswith(".csv"):
                return z.read(name)
        time.sleep(20 * (attempt + 1))
    raise RuntimeError(f"OASIS request failed for window starting {start:%Y-%m-%d}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, default=2025)
    args = ap.parse_args()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    for start, end in windows(args.year):
        out = RAW_DIR / f"prc_lmp_dam_{start:%Y%m%d}.csv"
        if out.exists():
            print(f"skip {out.name}")
            continue
        out.write_bytes(fetch(start, end))
        print(f"saved {out.name}")
        time.sleep(15)


if __name__ == "__main__":
    main()

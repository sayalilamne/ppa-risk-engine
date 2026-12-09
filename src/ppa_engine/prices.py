"""Turn raw CAISO OASIS PRC_LMP files into one clean hourly price table.

Output columns ($/MWh):
  hub_lmp     SP15 trading hub LMP (settlement price for PPAs and swaps)
  load_lmp    SCE DLAP LMP (price the data center is assumed to pay)
  hub_energy, hub_congestion, hub_loss   LMP components at the hub
  load_energy, load_congestion, load_loss  components at the load zone
  basis       load_lmp - hub_lmp
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from .timeindex import model_hours

NODE_PREFIX = {"TH_SP15_GEN-APND": "hub", "DLAP_SCE-APND": "load"}
COMPONENT = {"LMP": "lmp", "MCE": "energy", "MCC": "congestion", "MCL": "loss"}


def load_raw(raw_dir: Path) -> pd.DataFrame:
    files = sorted(raw_dir.glob("prc_lmp_dam_*.csv"))
    if not files:
        raise FileNotFoundError(f"No CAISO files in {raw_dir}")
    return pd.concat((pd.read_csv(f) for f in files), ignore_index=True)


def tidy(raw: pd.DataFrame, year: int) -> tuple[pd.DataFrame, dict]:
    """Pivot to one row per hour; return the table and data-quality counts."""
    df = raw[raw["NODE"].isin(NODE_PREFIX) & raw["LMP_TYPE"].isin(COMPONENT)].copy()
    df["hour_utc"] = pd.to_datetime(df["INTERVALSTARTTIME_GMT"], utc=True)
    df["col"] = df["NODE"].map(NODE_PREFIX) + "_" + df["LMP_TYPE"].map(COMPONENT)

    dupes = int(df.duplicated(["hour_utc", "col"]).sum())
    df = df.drop_duplicates(["hour_utc", "col"], keep="last")
    wide = df.pivot(index="hour_utc", columns="col", values="MW").sort_index()

    idx = model_hours(year)
    outside = int((~wide.index.isin(idx)).sum())
    wide = wide.reindex(idx)
    missing = {c: int(wide[c].isna().sum()) for c in wide.columns}

    # Fill isolated gaps by linear interpolation; long gaps would be flagged.
    wide = wide.interpolate(limit=3, limit_direction="both")
    wide["basis"] = wide["load_lmp"] - wide["hub_lmp"]

    quality = {
        "rows_raw": int(len(raw)),
        "duplicate_values_dropped": dupes,
        "hours_outside_model_year_dropped": outside,
        "missing_hours_before_fill": missing,
        "missing_hours_after_fill": {c: int(wide[c].isna().sum()) for c in wide.columns},
        "hours_in_model_year": int(len(idx)),
    }
    return wide, quality

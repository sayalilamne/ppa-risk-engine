"""The model's clock.

The model year is the set of CAISO operating hours for Jan 1 to Dec 31 of the
reference year, in Pacific prevailing time. We index every hourly series by the
UTC start of the hour, which has no daylight-saving gaps or repeats, and derive
local time only for reporting (hour of day, month).
"""
from __future__ import annotations

import pandas as pd

from . import TZ_LOCAL


def model_hours(year: int) -> pd.DatetimeIndex:
    start = pd.Timestamp(f"{year}-01-01", tz=TZ_LOCAL).tz_convert("UTC")
    end = pd.Timestamp(f"{year + 1}-01-01", tz=TZ_LOCAL).tz_convert("UTC")
    return pd.date_range(start, end, freq="h", inclusive="left", name="hour_utc")


def add_local_fields(df: pd.DataFrame) -> pd.DataFrame:
    local = df.index.tz_convert(TZ_LOCAL)
    out = df.copy()
    out["local_time"] = local
    out["month"] = local.month
    out["hour_local"] = local.hour
    return out

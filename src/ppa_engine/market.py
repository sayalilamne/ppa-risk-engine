"""Market analysis on the reference-year hourly table.

All functions take the processed hourly DataFrame (see build_dataset.py) and
return plain DataFrames / dicts, so the same numbers feed charts, reports and
the dashboard.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def capture_price(price: pd.Series, gen: pd.Series) -> float:
    """Generation-weighted average price: sum(P x G) / sum(G)."""
    g = gen.clip(lower=0)
    return float((price * g).sum() / g.sum())


def summary(df: pd.DataFrame, spike_threshold: float = 100.0) -> pd.DataFrame:
    rows = {}
    for col, label in [("hub_lmp", "SP15 hub"), ("load_lmp", "SCE load zone")]:
        p = df[col]
        daily = p.groupby(df["local_time"].dt.date).mean()
        rows[label] = {
            "mean": p.mean(),
            "median": p.median(),
            "p05": p.quantile(0.05),
            "p95": p.quantile(0.95),
            "min": p.min(),
            "max": p.max(),
            "std_hourly": p.std(),
            "std_daily_avg": daily.std(),
            "negative_hours": int((p < 0).sum()),
            "zero_or_negative_hours": int((p <= 0).sum()),
            "spike_hours": int((p > spike_threshold).sum()),
            "solar_capture_price": capture_price(p, df["solar_mw_per_mw"]),
            "wind_capture_price": capture_price(p, df["wind_mw_per_mw"]),
            "load_weighted_price": capture_price(p, df["load_mw"]),
        }
    out = pd.DataFrame(rows)
    out.loc["solar_capture_rate"] = out.loc["solar_capture_price"] / out.loc["mean"]
    out.loc["wind_capture_rate"] = out.loc["wind_capture_price"] / out.loc["mean"]
    return out


def hour_month_matrix(df: pd.DataFrame, col: str = "hub_lmp") -> pd.DataFrame:
    """Average price by local hour (rows 0-23) and month (columns 1-12)."""
    return df.pivot_table(index="hour_local", columns="month", values=col, aggfunc="mean")


def monthly_profile(df: pd.DataFrame, col: str = "hub_lmp") -> pd.DataFrame:
    g = df.groupby("month")[col]
    return pd.DataFrame({
        "mean": g.mean(), "median": g.median(), "max": g.max(),
        "negative_hours": g.apply(lambda s: int((s < 0).sum())),
    })


def duration_curve(series: pd.Series) -> pd.Series:
    """Values sorted high to low, indexed by % of hours (0-100)."""
    v = np.sort(series.values)[::-1]
    return pd.Series(v, index=np.linspace(0, 100, len(v)), name=series.name)


def basis_summary(df: pd.DataFrame) -> dict:
    b = df["basis"]
    return {
        "mean_basis": float(b.mean()),
        "std_basis": float(b.std()),
        "p05_basis": float(b.quantile(0.05)),
        "p95_basis": float(b.quantile(0.95)),
        "share_hours_load_above_hub": float((b > 0).mean()),
        "mean_congestion_diff": float((df["load_congestion"] - df["hub_congestion"]).mean()),
        "mean_loss_diff": float((df["load_loss"] - df["hub_loss"]).mean()),
    }


def correlations(df: pd.DataFrame) -> pd.DataFrame:
    cols = ["hub_lmp", "load_lmp", "solar_mw_per_mw", "wind_mw_per_mw", "load_mw"]
    return df[cols].corr()

"""Static PNG charts for the market analysis (step 1).

The step-4 dashboard redraws these interactively; these PNGs are for the README,
the data-quality report and review. Colors follow a colorblind-validated
categorical order: slot 1 blue = SP15 hub, slot 2 orange = SCE load zone,
slot 3 aqua = wind, slot 4 yellow = solar.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm

from . import market

BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": TEXT2,
    "xtick.color": TEXT2, "ytick.color": TEXT2, "axes.grid": True,
    "grid.color": GRID, "grid.linewidth": 0.8, "axes.spines.top": False,
    "axes.spines.right": False, "axes.titlesize": 12, "axes.titleweight": "bold",
    "axes.titlecolor": TEXT, "axes.titlelocation": "left", "legend.frameon": False,
    "figure.dpi": 100, "savefig.dpi": 200, "savefig.bbox": "tight",
    "text.parse_math": False,  # labels contain literal $ signs
})


def _save(fig, out: Path, name: str) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    p = out / name
    fig.savefig(p, facecolor="white")
    plt.close(fig)
    return p


def price_duration(df: pd.DataFrame, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8, 4.2))
    for col, label, c in [("hub_lmp", "SP15 hub", BLUE), ("load_lmp", "SCE load zone", ORANGE)]:
        d = market.duration_curve(df[col])
        ax.plot(d.index, d.values, color=c, lw=2, label=label)
    ax.axhline(0, color=TEXT2, lw=1)
    ax.set_xlabel("Share of hours in 2025 (%)")
    ax.set_ylabel("Day-ahead LMP ($/MWh)")
    ax.set_title("Price-duration curve, 2025: about 1 in 9 hours is priced below $0")
    ax.legend(loc="upper right")
    ax.set_xlim(0, 100)
    return _save(fig, out, "price_duration_curve.png")


def heatmap(df: pd.DataFrame, out: Path) -> Path:
    m = market.hour_month_matrix(df, "hub_lmp")
    cmap = LinearSegmentedColormap.from_list("div", ["#257de0", "#f5f5f5", "#f47230"])
    vmax = float(np.nanmax(np.abs(m.values)))
    norm = TwoSlopeNorm(vmin=min(-1.0, float(np.nanmin(m.values))), vcenter=0, vmax=vmax)
    fig, ax = plt.subplots(figsize=(8, 6))
    im = ax.imshow(m.values, aspect="auto", cmap=cmap, norm=norm)
    ax.set_xticks(range(12), MONTHS)
    ax.set_yticks(range(0, 24, 2), [f"{h:02d}:00" for h in range(0, 24, 2)])
    ax.set_ylabel("Hour of day (Pacific)")
    ax.grid(False)
    for i in range(m.shape[0]):
        for j in range(m.shape[1]):
            ax.text(j, i, f"{m.values[i, j]:.0f}", ha="center", va="center", fontsize=6.5, color=TEXT)
    cb = fig.colorbar(im, ax=ax, shrink=0.8)
    cb.set_label("Average SP15 LMP ($/MWh); blue = below $0", color=TEXT2)
    ax.set_title("SP15 hub price by hour and month, 2025: the duck curve")
    return _save(fig, out, "price_heatmap_hour_month.png")


def monthly(df: pd.DataFrame, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8, 4))
    x = np.arange(12)
    w = 0.38
    for k, (col, label, c) in enumerate([("hub_lmp", "SP15 hub", BLUE), ("load_lmp", "SCE load zone", ORANGE)]):
        mp = market.monthly_profile(df, col)
        ax.bar(x + (k - 0.5) * w, mp["mean"].values, width=w - 0.04, color=c, label=label)
    ax.set_xticks(x, MONTHS)
    ax.set_ylabel("Average day-ahead LMP ($/MWh)")
    ax.set_title("Average price by month, 2025")
    ax.legend(loc="upper left", ncol=2)
    ax.axhline(0, color=TEXT2, lw=1)
    return _save(fig, out, "monthly_price_profile.png")


def daily_shapes(df: pd.DataFrame, out: Path) -> Path:
    """Small multiples, one per season: price on top, generation shape below (no dual axis)."""
    seasons = {"Winter (Dec-Feb)": [12, 1, 2], "Spring (Mar-May)": [3, 4, 5],
               "Summer (Jun-Aug)": [6, 7, 8], "Fall (Sep-Nov)": [9, 10, 11]}
    fig, axes = plt.subplots(2, 4, figsize=(12, 5.5), sharex=True, sharey="row")
    for j, (name, months) in enumerate(seasons.items()):
        s = df[df["month"].isin(months)].groupby("hour_local")
        a0, a1 = axes[0, j], axes[1, j]
        a0.plot(s["hub_lmp"].mean(), color=BLUE, lw=2, label="SP15 price")
        a0.axhline(0, color=TEXT2, lw=1)
        a0.set_title(name, fontsize=10)
        a1.plot(s["solar_mw_per_mw"].mean(), color=YELLOW, lw=2, label="Solar")
        a1.plot(s["wind_mw_per_mw"].mean(), color=AQUA, lw=2, label="Wind")
        a1.plot(s["load_mw"].mean() / df["load_mw"].max(), color=TEXT2, lw=1.5, ls="--", label="Load (share of peak)")
        a1.set_xticks([0, 6, 12, 18, 23])
        a1.set_xlabel("Hour (Pacific)")
    axes[0, 0].set_ylabel("Avg price ($/MWh)")
    axes[1, 0].set_ylabel("Output per MW / load share")
    axes[1, 0].legend(loc="upper left", fontsize=8)
    fig.suptitle("Solar produces when power is cheapest; wind shifts toward evening and night",
                 x=0.01, ha="left", fontweight="bold", color=TEXT)
    fig.tight_layout()
    return _save(fig, out, "daily_shapes_by_season.png")


def capture(df: pd.DataFrame, out: Path) -> Path:
    s = market.summary(df)["SP15 hub"]
    items = [("Time-average price", s["mean"], TEXT2), ("Load-weighted (data center)", s["load_weighted_price"], ORANGE),
             ("Wind capture price", s["wind_capture_price"], AQUA), ("Solar capture price", s["solar_capture_price"], YELLOW)]
    fig, ax = plt.subplots(figsize=(8, 3.2))
    y = np.arange(len(items))[::-1]
    ax.barh(y, [v for _, v, _ in items], color=[c for *_, c in items], height=0.6)
    for yi, (lab, v, _) in zip(y, items):
        ax.text(v + 0.5, yi, f"${v:.1f}/MWh", va="center", color=TEXT, fontsize=9)
    ax.set_yticks(y, [lab for lab, *_ in items])
    ax.set_xlabel("SP15 hub, 2025 ($/MWh)")
    ax.grid(axis="y", visible=False)
    ax.set_title("What each MWh is worth: solar earns well below the average price")
    return _save(fig, out, "capture_prices.png")


def basis_hist(df: pd.DataFrame, out: Path) -> Path:
    b = df["basis"].clip(-30, 30)
    fig, ax = plt.subplots(figsize=(8, 3.6))
    ax.hist(b, bins=60, color=BLUE, edgecolor="white", linewidth=0.5)
    ax.axvline(0, color=TEXT2, lw=1)
    ax.axvline(df["basis"].mean(), color=ORANGE, lw=2, label=f"Mean {df['basis'].mean():+.2f} $/MWh")
    ax.set_xlabel("Basis = SCE load zone price - SP15 hub price ($/MWh, clipped at +/-30)")
    ax.set_ylabel("Hours")
    ax.set_title("Basis risk: the hedge settles at SP15, but the data center pays SCE")
    ax.legend()
    return _save(fig, out, "basis_distribution.png")


def all_charts(df: pd.DataFrame, out: Path) -> list[Path]:
    return [f(df, out) for f in (price_duration, heatmap, monthly, daily_shapes, capture, basis_hist)]

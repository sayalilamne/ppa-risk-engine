"""Step 2 charts: cost vs price-scenario range, unit cost over time, break-even strikes, matching."""
from __future__ import annotations

import textwrap
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .charts import AQUA, BLUE, ORANGE, TEXT, TEXT2, YELLOW, _save

STRAT_COLORS = {"A": TEXT2, "B": YELLOW, "C": AQUA, "D": BLUE, "D24": "#7b5cd6"}


def cost_range(summary: pd.DataFrame, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8.5, 4.6))
    x = np.arange(len(summary))
    for i, (k, r) in enumerate(summary.iterrows()):
        c = STRAT_COLORS[k]
        lo, mid, hi = r["pv_cost_low"] / 1e6, r["pv_cost"] / 1e6, r["pv_cost_high"] / 1e6
        ax.plot([i, i], [lo, hi], color=c, lw=2.5, solid_capstyle="round")
        ax.plot(i, mid, "o", color=c, ms=10, mec="white", mew=2)
        ax.text(i + 0.12, mid, f"${mid:,.0f}M", va="center", color=TEXT, fontsize=9)
        ax.annotate(f"range ${abs(hi - lo):,.0f}M", (i, max(lo, mid, hi)), xytext=(0, 9),
                    textcoords="offset points", ha="center", va="bottom", color=TEXT2, fontsize=8)
    ax.set_xticks(x, [f"{k}\n" + "\n".join(textwrap.wrap(r["label"].split(":")[0], 14))
                      for k, r in summary.iterrows()])
    ax.margins(y=0.12)
    ax.set_ylabel("15-year PV of net cost ($M)")
    ax.set_xlim(-0.5, len(summary) - 0.2)
    ax.set_title("Hedging trades a higher base cost for a narrower range\n"
                 "dot = base case, line = prices x0.7 to x1.5 for the whole term")
    return _save(fig, out, "strategy_cost_range.png")


def unit_cost_path(flows: dict[str, pd.DataFrame], out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8, 4))
    for k, cf in flows.items():
        ax.plot(cf["calendar_year"], cf["unit_cost"], color=STRAT_COLORS[k], lw=2, label=k)
        ax.text(cf["calendar_year"].iloc[-1] + 0.2, cf["unit_cost"].iloc[-1], k, va="center", color=TEXT)
    ax.set_ylabel("Net cost ($/MWh consumed)")
    ax.set_title("Base-case unit cost by year: fixed strikes stay flat while market prices escalate")
    return _save(fig, out, "unit_cost_by_year.png")


def break_even(be: pd.DataFrame, out: Path) -> Path:
    b = be[be["negative_price_rule"] == "none"]
    fig, ax = plt.subplots(figsize=(8, 3.2))
    y = np.arange(len(b))[::-1]
    for yi, r in zip(y, b.itertuples()):
        c = YELLOW if r.technology == "solar" else AQUA
        ax.barh(yi, r.break_even_strike, color=c, height=0.5)
        ax.plot(r.strike, yi, "D", color=ORANGE, ms=9, mec="white", mew=1.5)
        ax.text(r.break_even_strike + 1, yi - 0.32, f"break-even ${r.break_even_strike:.1f}", color=TEXT, fontsize=9)
        ax.text(r.strike + 1, yi + 0.12, f"assumed strike ${r.strike:.0f}", color=TEXT2, fontsize=9)
    ax.set_yticks(y, [f"{t.capitalize()} VPPA" for t in b["technology"]])
    ax.set_xlabel("$/MWh (flat strike, 15-year PV basis)")
    ax.grid(axis="y", visible=False)
    ax.set_xlim(0, max(b["strike"].max(), b["break_even_strike"].max()) * 1.35)
    ax.set_title("At 2025 price shapes, both VPPAs settle out of the money")
    return _save(fig, out, "break_even_strikes.png")


def matching_chart(summary: pd.DataFrame, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8, 3.6))
    x = np.arange(len(summary))
    w = 0.36
    ax.bar(x - w / 2, summary["annual_matching"] * 100, w - 0.03, color=BLUE, label="Annual matching")
    ax.bar(x + w / 2, summary["hourly_cfe"] * 100, w - 0.03, color=ORANGE, label="Hourly matching (CFE)")
    for i, (k, r) in enumerate(summary.iterrows()):
        ax.text(i - w / 2, r["annual_matching"] * 100 + 1, f"{r['annual_matching']:.0%}", ha="center", fontsize=8, color=TEXT)
        ax.text(i + w / 2, r["hourly_cfe"] * 100 + 1, f"{r['hourly_cfe']:.0%}", ha="center", fontsize=8, color=TEXT)
    ax.set_xticks(x, list(summary.index))
    ax.set_ylabel("% of consumption (contract year 1)")
    ax.set_ylim(0, 100)
    ax.legend(loc="upper left")
    ax.set_title("Annual vs hourly matching: adding wind closes more of the night-time gap")
    return _save(fig, out, "clean_energy_matching.png")


def all_charts(summary, flows, be, df, ports, f, out: Path) -> list[Path]:
    return [cost_range(summary, out), unit_cost_path(flows, out), break_even(be, out), matching_chart(summary, out)]

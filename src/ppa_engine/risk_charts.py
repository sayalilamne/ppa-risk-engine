"""Step 3 charts: cost distributions, frontier, hedge value, attribution, tornado, physical vs virtual."""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .charts import AQUA, BLUE, ORANGE, TEXT, TEXT2, YELLOW, _save

SC = {"A": TEXT2, "B": YELLOW, "C": AQUA, "D": BLUE, "D24": "#6a4ce2"}
GREY = "#c8c8c8"


def distributions(pvs: dict[str, np.ndarray], metrics: pd.DataFrame, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    names = list(pvs)
    for i, k in enumerate(names):
        y = len(names) - 1 - i
        x = pvs[k] / 1e6
        c = SC.get(k, BLUE)
        lo, p25, med, p75, hi = np.quantile(x, [0.05, 0.25, 0.5, 0.75, 0.95])
        ax.plot([lo, hi], [y, y], color=c, lw=2, solid_capstyle="round")
        ax.plot([p25, p75], [y, y], color=c, lw=9, solid_capstyle="round", alpha=0.85)
        ax.plot(med, y, "o", color="white", ms=5)
        cv = metrics.loc[k, "cvar95"] / 1e6
        ax.plot(cv, y, "v", color=ORANGE, ms=9, mec="white")
        tx = max(hi, cv) + 25
        ax.text(tx, y + 0.06, f"CVaR95 ${cv:,.0f}M", color=TEXT, fontsize=8.5, va="bottom")
        ax.text(tx, y - 0.06, f"mean ${x.mean():,.0f}M", color=TEXT2, fontsize=8.5, va="top")
    ax.set_yticks(range(len(names))[::-1], names)
    ax.set_ylim(-0.6, len(names) - 0.4)
    ax.set_xlim(right=max(max(np.quantile(v, 0.95), metrics.loc[k, "cvar95"]) for k, v in pvs.items()) / 1e6 + 260)
    ax.set_xlabel("15-year PV of net cost ($M); thick bar P25-P75, line P5-P95, triangle CVaR 95")
    ax.grid(axis="y", visible=False)
    ax.set_title("Simulated 15-year cost: hedging narrows the spread and lowers the worst case")
    return _save(fig, out, "risk_cost_distributions.png")


def frontier(grid: pd.DataFrame, picks: dict[str, tuple[float, float]], out: Path, name: str, title: str,
             min_matching: float = 0.0) -> Path:
    from .optimizer import efficient_mask
    fig, ax = plt.subplots(figsize=(8, 5.6))
    ok = grid["annual_matching"] >= min_matching - 1e-9
    ax.scatter(grid.loc[~ok, "expected"] / 1e6, grid.loc[~ok, "cvar95"] / 1e6, s=8, color=GREY,
               label=f"Mixes below the {min_matching:.0%} clean target")
    ax.scatter(grid.loc[ok, "expected"] / 1e6, grid.loc[ok, "cvar95"] / 1e6, s=8, color="#9cc3ef",
               label=f"Mixes meeting the {min_matching:.0%} clean target")
    e = grid[grid["efficient"]].sort_values("expected")
    ax.plot(e["expected"] / 1e6, e["cvar95"] / 1e6, color=TEXT2, lw=1.5, ls="--", label="Frontier, no clean target")
    g2 = grid[ok].copy()
    g2["eff"] = efficient_mask(g2["expected"].to_numpy(), g2["cvar95"].to_numpy())
    e2 = g2[g2["eff"]].sort_values("expected")
    ax.plot(e2["expected"] / 1e6, e2["cvar95"] / 1e6, color=BLUE, lw=2.2, label="Frontier with clean target")
    for k, (x, y) in picks.items():
        ax.plot(x / 1e6, y / 1e6, "o", color=SC.get(k[0], ORANGE), ms=10, mec="white", mew=1.5)
        ax.annotate(k, (x / 1e6, y / 1e6), xytext=(8, 4), textcoords="offset points", fontsize=9, color=TEXT)
    ax.set_xlabel("Expected 15-year PV cost ($M)")
    ax.set_ylabel("CVaR 95 of 15-year PV cost ($M)")
    ax.set_title(title)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.13), ncol=2, fontsize=8.5)
    return _save(fig, out, name)


def hedge_value(pv_base: np.ndarray, pv_x: np.ndarray, label: str, out: Path) -> Path:
    hv = (pv_base - pv_x) / 1e6
    fig, ax = plt.subplots(figsize=(8, 3.6))
    ax.hist(hv, bins=60, color=BLUE, edgecolor="white", linewidth=0.4)
    ax.axvline(0, color=TEXT2, lw=1)
    ax.axvline(hv.mean(), color=ORANGE, lw=2, label=f"Mean {hv.mean():+,.0f} $M")
    ax.set_xlabel(f"Hedge value = cost of A - cost of {label}, per simulated future ($M PV)")
    ax.set_ylabel("Paths")
    ax.set_title(f"Strategy {label}: the hedge pays off only when prices end up high "
                 f"({(hv > 0).mean():.0%} of futures)")
    ax.legend()
    return _save(fig, out, f"hedge_value_{label}.png")


def attribution(attr: pd.DataFrame, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8, 3.8))
    drivers = [("price", "Price", BLUE), ("volume", "Volume", AQUA), ("basis", "Basis", ORANGE)]
    x = np.arange(len(attr))
    w = 0.26
    for j, (col, lab, c) in enumerate(drivers):
        ax.bar(x + (j - 1) * w, attr[col] / 1e6, w - 0.03, color=c, label=lab)
    ax.set_xticks(x, attr.index)
    ax.set_ylabel("Std dev of 15-yr PV cost ($M)\nwhen only that driver varies")
    ax.legend(ncol=3)
    ax.set_title("Where each strategy's risk comes from")
    return _save(fig, out, "risk_attribution.png")


def tornado(t: pd.DataFrame, label: str, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8, 4.2))
    y = np.arange(len(t))[::-1]
    ax.barh(y, t["low_case"] / 1e6, color=AQUA, height=0.6, label="Input lower")
    ax.barh(y, t["high_case"] / 1e6, color=ORANGE, height=0.6, label="Input higher")
    ax.axvline(0, color=TEXT2, lw=1)
    ax.set_yticks(y, t["input"])
    ax.set_xlabel("Change in 15-year PV cost ($M)")
    ax.grid(axis="y", visible=False)
    ax.legend(loc="lower right")
    ax.set_title(f"Strategy {label}: which inputs move the cost most")
    return _save(fig, out, f"tornado_{label}.png")


def physical_vs_virtual(pv_table: pd.DataFrame, out: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8, 3.8))
    x = np.arange(len(pv_table))
    w = 0.2
    series = [("virtual_expected", "Virtual: expected", BLUE, 1.0), ("physical_expected", "Physical: expected", AQUA, 1.0),
              ("virtual_cvar95", "Virtual: CVaR 95", BLUE, 0.45), ("physical_cvar95", "Physical: CVaR 95", AQUA, 0.45)]
    for j, (col, lab, c, a) in enumerate(series):
        ax.bar(x + (j - 1.5) * w, pv_table[col] / 1e6, w - 0.02, color=c, alpha=a, label=lab)
    ax.set_xticks(x, pv_table.index)
    ax.set_ylabel("15-year PV cost ($M)")
    ax.legend(ncol=2, fontsize=8, loc="upper right")
    ax.set_ylim(0, pv_table[["virtual_cvar95", "physical_cvar95"]].max().max() / 1e6 * 1.25)
    ax.set_title("Physical delivery removes basis on matched energy, lowering cost and tail risk")
    return _save(fig, out, "physical_vs_virtual.png")

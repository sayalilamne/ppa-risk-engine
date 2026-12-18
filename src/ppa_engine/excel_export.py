"""Excel financial model: inputs, contracts, annual cash flows with live formulas, summary.

Hourly settlement is computed in Python (8,760 x 15 rows would make the workbook
unwieldy); the workbook takes the annual settlement totals and does the
discounting, net cost, PV and levelized cost with Excel formulas, so a reviewer
can audit and change the discount rate in one cell.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

HEAD = Font(bold=True, color="FFFFFF")
HEAD_FILL = PatternFill("solid", fgColor="1F4E79")
INPUT_FILL = PatternFill("solid", fgColor="FFF2CC")
MONEY = '#,##0;[Red](#,##0)'
UNIT = '0.00'


def _header(ws, row, values):
    for j, v in enumerate(values, 1):
        c = ws.cell(row=row, column=j, value=v)
        c.font, c.fill = HEAD, HEAD_FILL
        c.alignment = Alignment(wrap_text=True, vertical="center")


def _widths(ws, widths):
    for j, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(j)].width = w


def write(path: Path, a: dict, f, portfolios, flows: dict[str, pd.DataFrame], be: pd.DataFrame) -> None:
    wb = Workbook()

    # ---------------- Inputs
    ws = wb.active
    ws.title = "Inputs"
    ws["A1"] = "Key finance inputs (yellow cells drive the formulas)"
    ws["A1"].font = Font(bold=True, size=13)
    key = [("Discount rate", f.discount_rate, "0.0%"), ("Price escalation", f.price_escalation, "0.0%"),
           ("Reference year", f.reference_year, "0"), ("First contract year", f.start_year, "0"),
           ("Term (years)", f.term_years, "0")]
    for i, (k, v, fmt) in enumerate(key, 3):
        ws.cell(row=i, column=1, value=k)
        c = ws.cell(row=i, column=2, value=v)
        c.fill, c.number_format = INPUT_FILL, fmt
    wb.defined_names["DiscountRate"] = __import__("openpyxl").workbook.defined_name.DefinedName(
        "DiscountRate", attr_text="Inputs!$B$3")
    ws["A10"] = "Full assumptions register"
    ws["A10"].font = Font(bold=True)
    reg = pd.read_csv(Path(__file__).resolve().parents[2] / "data/assumptions/assumptions.csv")
    _header(ws, 11, list(reg.columns))
    for i, row in enumerate(reg.itertuples(index=False), 12):
        for j, v in enumerate(row, 1):
            ws.cell(row=i, column=j, value=None if pd.isna(v) else v)
    _widths(ws, [8, 38, 22, 12, 14, 40, 10, 18, 60])

    # ---------------- Contracts
    wc = wb.create_sheet("Contracts")
    _header(wc, 1, ["Strategy", "Instrument", "Structure", "Size (MW)", "Strike yr 1 ($/MWh)",
                    "Escalator", "Negative-price rule"])
    r = 2
    for p in portfolios:
        for c in p.vppas:
            vals = [p.name, f"{c.technology} VPPA", "Virtual, pay-as-produced, settled at SP15",
                    round(c.size_mw, 1), c.strike, c.escalator, c.negative_price_rule]
            for j, v in enumerate(vals, 1):
                wc.cell(row=r, column=j, value=v)
            r += 1
        if p.swap:
            vals = [p.name, "Block swap", "Financial, flat MW every hour, settled at SP15",
                    round(p.swap.mw, 1), p.swap.strike, p.swap.escalator, "n/a"]
            for j, v in enumerate(vals, 1):
                wc.cell(row=r, column=j, value=v)
            r += 1
    r += 1
    wc.cell(row=r, column=1, value="Break-even strike: the strike at which the PV of settlements is zero").font = Font(bold=True)
    _header(wc, r + 1, ["Technology", "Assumed strike", "Negative-price rule", "Break-even strike"])
    for i, row in enumerate(be.itertuples(index=False), r + 2):
        for j, v in enumerate(row, 1):
            cell = wc.cell(row=i, column=j, value=round(v, 2) if isinstance(v, float) else v)
    _widths(wc, [12, 16, 44, 12, 18, 10, 20])

    # ---------------- One sheet per strategy, formulas for net cost and PV
    cols = ["Contract year", "Calendar year", "Load (MWh)", "Grid purchases ($)", "Solar VPPA to buyer ($)",
            "Wind VPPA to buyer ($)", "Swap to buyer ($)", "Net cost ($)", "Discount factor",
            "PV net cost ($)", "Unit cost ($/MWh)", "PV load (MWh)"]
    summary_refs = {}
    for p in portfolios:
        cf = flows[p.name]
        wsx = wb.create_sheet(f"Strategy {p.name}")
        wsx["A1"] = p.label
        wsx["A1"].font = Font(bold=True, size=12)
        wsx["A2"] = "Settlement columns are cash received by the buyer (negative = buyer pays). Net cost = grid - VPPAs - swap."
        _header(wsx, 4, cols)
        first = 5
        for i, (y, row) in enumerate(cf.iterrows(), first):
            wsx.cell(row=i, column=1, value=int(y))
            wsx.cell(row=i, column=2, value=int(row["calendar_year"]))
            wsx.cell(row=i, column=3, value=round(row["load_mwh"], 1))
            wsx.cell(row=i, column=4, value=round(row["grid_cost"], 0))
            wsx.cell(row=i, column=5, value=round(row["solar_vppa"], 0))
            wsx.cell(row=i, column=6, value=round(row["wind_vppa"], 0))
            wsx.cell(row=i, column=7, value=round(row["swap"], 0))
            wsx.cell(row=i, column=8, value=f"=D{i}-E{i}-F{i}-G{i}")
            wsx.cell(row=i, column=9, value=f"=1/(1+DiscountRate)^A{i}")
            wsx.cell(row=i, column=10, value=f"=H{i}*I{i}")
            wsx.cell(row=i, column=11, value=f"=H{i}/C{i}")
            wsx.cell(row=i, column=12, value=f"=C{i}*I{i}")
            for j in (4, 5, 6, 7, 8, 10):
                wsx.cell(row=i, column=j).number_format = MONEY
            wsx.cell(row=i, column=9).number_format = "0.0000"
            wsx.cell(row=i, column=11).number_format = UNIT
        last = first + len(cf) - 1
        t = last + 1
        wsx.cell(row=t, column=1, value="Total").font = Font(bold=True)
        for j in (3, 4, 5, 6, 7, 8, 10, 12):
            L = get_column_letter(j)
            c = wsx.cell(row=t, column=j, value=f"=SUM({L}{first}:{L}{last})")
            c.font = Font(bold=True)
            c.number_format = MONEY
        summary_refs[p.name] = (wsx.title, t)
        _widths(wsx, [10, 10, 14, 16, 16, 16, 14, 16, 10, 16, 12, 14])

    # ---------------- Summary
    s = wb.create_sheet("Summary", 0)
    s["A1"] = "Data center power procurement: 15-year comparison (base case)"
    s["A1"].font = Font(bold=True, size=13)
    s["A2"] = "Illustrative contract prices; not market quotes. Change the discount rate on the Inputs sheet."
    _header(s, 4, ["Strategy", "Description", "PV net cost ($)", "Levelized cost ($/MWh)",
                   "PV vs A ($)", "Nominal 15-yr cost ($)"])
    for i, p in enumerate(portfolios, 5):
        title, t = summary_refs[p.name]
        ref = f"'{title}'"
        s.cell(row=i, column=1, value=p.name)
        s.cell(row=i, column=2, value=p.label)
        s.cell(row=i, column=3, value=f"={ref}!J{t}").number_format = MONEY
        s.cell(row=i, column=4, value=f"={ref}!J{t}/{ref}!L{t}").number_format = UNIT
        s.cell(row=i, column=5, value=f"=C{i}-$C$5").number_format = MONEY
        s.cell(row=i, column=6, value=f"={ref}!H{t}").number_format = MONEY
    _widths(s, [10, 60, 18, 20, 18, 20])
    wb.save(path)


def add_risk_sheet(path: Path, metrics: pd.DataFrame, phys: pd.DataFrame, attr: pd.DataFrame, picks: dict) -> None:
    """Add (or replace) a 'Risk' sheet with Monte Carlo results. Values, not formulas:
    the simulation runs in Python."""
    from openpyxl import load_workbook
    if not path.exists():
        return
    wb = load_workbook(path)
    if "Risk" in wb.sheetnames:
        del wb["Risk"]
    ws = wb.create_sheet("Risk", 1)
    ws["A1"] = "Monte Carlo risk results (15-year PV of net cost, $)"
    ws["A1"].font = Font(bold=True, size=13)
    cols = ["expected", "std", "p05", "p50", "var95", "cvar95", "hedge_value_mean",
            "prob_hedge_loses", "hedge_effectiveness", "year1_p95"]
    _header(ws, 3, ["Strategy"] + cols)
    for i, (k, row) in enumerate(metrics[cols].iterrows(), 4):
        ws.cell(row=i, column=1, value=k)
        for j, c in enumerate(cols, 2):
            cell = ws.cell(row=i, column=j, value=float(row[c]))
            cell.number_format = "0%" if c in ("prob_hedge_loses", "hedge_effectiveness") else MONEY
    r = 5 + len(metrics)
    ws.cell(row=r, column=1, value="Physical vs virtual").font = Font(bold=True)
    _header(ws, r + 1, ["Strategy"] + list(phys.columns))
    for i, (k, row) in enumerate(phys.iterrows(), r + 2):
        ws.cell(row=i, column=1, value=k)
        for j, v in enumerate(row.values, 2):
            ws.cell(row=i, column=j, value=float(v)).number_format = MONEY
    r = r + 3 + len(phys)
    ws.cell(row=r, column=1, value="Risk attribution: std dev of PV cost when only one driver varies").font = Font(bold=True)
    _header(ws, r + 1, ["Strategy"] + list(attr.columns))
    for i, (k, row) in enumerate(attr.iterrows(), r + 2):
        ws.cell(row=i, column=1, value=k)
        for j, v in enumerate(row.values, 2):
            ws.cell(row=i, column=j, value=float(v)).number_format = MONEY
    r = r + 3 + len(attr)
    ws.cell(row=r, column=1, value="Optimizer picks").font = Font(bold=True)
    keys = ["solar_share", "wind_share", "swap_share", "expected", "cvar95", "annual_matching", "hourly_cfe"]
    _header(ws, r + 1, ["Strikes", "Objective"] + keys)
    i = r + 2
    for strikes, objs in picks.items():
        for obj, row in objs.items():
            ws.cell(row=i, column=1, value=strikes)
            ws.cell(row=i, column=2, value=obj)
            for j, k in enumerate(keys, 3):
                c = ws.cell(row=i, column=j, value=float(row[k]))
                c.number_format = MONEY if k in ("expected", "cvar95") else "0%"
            i += 1
    _widths(ws, [16, 26] + [16] * 10)
    wb.save(path)


def add_optimizer_sheet(path: Path, explain: dict) -> None:
    """Add (or replace) an 'Optimizer' sheet: why D and D24 were chosen (values from Python)."""
    from openpyxl import load_workbook
    if not path.exists():
        return
    wb = load_workbook(path)
    if "Optimizer" in wb.sheetnames:
        del wb["Optimizer"]
    ws = wb.create_sheet("Optimizer", 2)
    ws["A1"] = "How the optimizer chose D and D24 (15-year PV, $, across 2,000 futures)"
    ws["A1"].font = Font(bold=True, size=13)
    titles = {"D": "Strategy D: 50% annual clean target, assumed strikes",
              "D24": "Strategy D24: 60% hourly floor, assumed strikes",
              "D_market_value": "Strategy D re-run at market-value strikes"}
    shares = ["solar_share", "wind_share", "swap_share"]
    r = 3
    for key, e in explain.items():
        s = e["selected"]
        ws.cell(row=r, column=1, value=titles.get(key, key)).font = Font(bold=True, size=12)
        ws.cell(row=r + 1, column=1, value="Objective")
        ws.cell(row=r + 1, column=2, value=e["formula"])
        ws.cell(row=r + 2, column=1, value="Feasible / candidate mixes")
        ws.cell(row=r + 2, column=2, value=f"{e['n_feasible']} of {e['n_candidates']}")
        r += 4
        _header(ws, r, ["Selected", "Solar", "Wind", "Swap", "Expected", "CVaR 95", "Objective",
                        "Annual match", "Hourly CFE"])
        ws.cell(row=r + 1, column=1, value=key)
        for j, v in enumerate([s[k] for k in shares], 2):
            ws.cell(row=r + 1, column=j, value=v).number_format = "0%"
        for j, k in enumerate(["expected", "cvar95", "score"], 5):
            ws.cell(row=r + 1, column=j, value=s[k]).number_format = MONEY
        for j, k in enumerate(["annual_matching", "hourly_cfe"], 8):
            ws.cell(row=r + 1, column=j, value=s[k]).number_format = "0%"
        r += 3
        _header(ws, r, ["Constraint", "Value", "Limit", "Binding", "Objective if relaxed one step",
                        "Objective if tightened one step"])
        for c in e["constraints"]:
            r += 1
            ws.cell(row=r, column=1, value=c["name"])
            ws.cell(row=r, column=2, value=c["value"]).number_format = "0%"
            ws.cell(row=r, column=3, value=f"{c['sense']} {c['limit']:.0%}")
            ws.cell(row=r, column=4, value="yes" if c["binding"] else "no")
            for j, k in ((5, "relax_one_step"), (6, "tighten_one_step")):
                if k in c:
                    ws.cell(row=r, column=j, value=c[k]).number_format = MONEY
        r += 2
        _header(ws, r, ["Rejected alternative", "Solar", "Wind", "Swap", "Expected", "CVaR 95",
                        "Objective vs pick", "Why rejected"])
        for x in e["rejected"]:
            r += 1
            ws.cell(row=r, column=1, value=x["name"])
            for j, k in enumerate(shares, 2):
                ws.cell(row=r, column=j, value=x[k]).number_format = "0%"
            for j, k in ((5, "expected"), (6, "cvar95"), (7, "d_score")):
                ws.cell(row=r, column=j, value=x[k]).number_format = MONEY
            ws.cell(row=r, column=8, value=x["why_rejected"])
        r += 2
        _header(ws, r, ["One-step move", "Change in expected", "Change in CVaR 95", "Change in objective", "Result"])
        for x in e["marginal"]:
            r += 1
            ws.cell(row=r, column=1, value=x["move"])
            if x["available"]:
                for j, k in ((2, "d_expected"), (3, "d_cvar95"), (4, "d_score")):
                    ws.cell(row=r, column=j, value=x[k]).number_format = MONEY
                ws.cell(row=r, column=5, value=x["why_rejected"])
            else:
                ws.cell(row=r, column=5, value=x["note"])
        r += 3
    _widths(ws, [44, 16, 16, 16, 18, 18, 18, 60, 14])
    wb.save(path)

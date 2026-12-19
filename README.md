# Data Center Power Procurement & PPA Risk Engine

[![Data Center Power Procurement & PPA Risk Engine: the executive summary of the live dashboard](docs/cover.png)](https://sayalilamne.com/ppa-risk-engine/)

**[Open the live dashboard](https://sayalilamne.com/ppa-risk-engine/)** · [Case study](docs/case_study.md) · [Methodology](docs/methodology.md) · [Excel model](outputs/finance/ppa_financial_model.xlsx)

A buyer-side decision-making tool for **energy procurement and finance teams**, built around a hypothetical **250 MW AI data center in California** choosing how to buy electricity for **15 years (2027 to 2041)**. It prices five procurement strategies hour by hour on real 2025 CAISO market data, stress-tests them across 2,000 simulated futures, and recommends the mix with the best trade-off between expected cost, downside risk and clean energy.

**The answer:** sign a **371 MW wind VPPA plus a 125 MW fixed-price block swap**. Expected 15-year cost rises from $659M (all market) to $883M, but the worst-5% average falls from $1,413M to $912M, and 95% of price risk is removed. Most of that premium is the assumed strike price: at market-value strikes the same structure costs only about $9M more than the market.

---

## 1. Business problem

A 250 MW AI campus uses about **1.8 TWh a year**. Electricity is one of its largest operating costs, and California's wholesale prices swing hard: 976 negative-price hours in 2025, evening spikes, and a midday "duck curve" that makes solar energy worth 41% of the average price. The CFO wants a predictable budget; the sustainability team wants clean energy, ideally hour by hour (24/7).

**Question:** how should the data center procure electricity over 15 years while managing cost, volatility and clean-energy targets?

## 2. Use case

| Who | Decision the model supports |
|---|---|
| CFO / finance | How much expected cost to pay for a narrower budget range (CVaR, hedge effectiveness, levelized $/MWh) |
| Energy procurement | Which contracts to sign, at what size, and which terms to negotiate hardest |
| Sustainability | Annual (100% renewable style) vs hourly (24/7 CFE) matching, and what each costs |
| Infrastructure leadership | Whether power cost supports the site's economics across good and bad futures |

Five strategies are compared:

| Strategy | Structure |
|---|---|
| A. Business as usual | 100% market purchases at the SCE load-zone price |
| B. Fixed-price solar | Market + solar VPPA (60% of annual load) |
| C. Diversified | Market + solar and wind VPPAs (35% each) |
| D. Risk-optimized | VPPAs + fixed-price block swap chosen by the optimizer, 50% annual clean target |
| D24. Risk-optimized 24/7 | Same optimizer, also requiring at least 60% hourly clean matching |

## 3. Methodology

1. **Hourly settlement (one reference year, 8,760 hours).** Buyer's sign convention: settlement = (hub price − strike) × MWh, positive when the buyer receives cash. Virtual PPAs and the block swap settle at the SP15 hub; the data center buys all its energy at the SCE load zone. Physical PPAs, three negative-price rules (settle, $0 floor, suspend), strike escalators and degradation are supported.
2. **15-year finance.** Prices escalate 2.5% a year from 2025; cash flows are discounted at 7.5%; levelized cost = PV(cost) ÷ PV(MWh). Break-even strikes show what each contract is worth.
3. **Monte Carlo (2,000 paths, seed 42).** Five drivers per path and year: a lognormal price-level random walk (σ = 15% a year), intra-day volatility, solar-driven midday price erosion, basis, and solar and wind volume. Wind volume is correlated −0.3 with price (calm years are expensive). Full distributions and correlations: [methodology](docs/methodology.md#1-monte-carlo-design).
4. **Optimizer.** A grid search over 1,091 solar / wind / swap mixes minimizes **E[cost] + 0.5 × (CVaR 95 − E[cost])** subject to the clean-energy target and a 120% cap on fixed-price volume. The optimizer [explains its pick](docs/optimizer_explained.md): binding constraints and their shadow prices, rejected alternatives and the marginal change from each one-step move.
5. **Sensitivity and attribution.** One-at-a-time tornado on strategy D, and a re-run with one risk driver at a time.

## 4. Data sources

| Data | Source | Tag |
|---|---|---|
| Day-ahead LMP (with energy, congestion and loss components) at the SP15 hub and SCE load zone, 2025 | [CAISO OASIS](https://oasis.caiso.com) `PRC_LMP` | Observed |
| Hourly weather (irradiance, temperature, 100 m wind) at Mojave and Tehachapi sites, 2025 | [Open-Meteo archive](https://open-meteo.com/en/docs/historical-weather-api) (ERA5 reanalysis) | Observed |
| Solar output per MW (single-axis tracker) | [pvlib](https://pvlib-python.readthedocs.io), cross-checked against [PVGIS](https://re.jrc.ec.europa.eu/pvg_tools/en/) within 3% | Modeled |
| Wind output per MW | Generic power curve on ERA5 wind, calibrated to a 28% capacity factor | Modeled |
| Data center load | 250 MW peak, IT load × temperature-driven PUE, 83% load factor | Illustrative |
| Contract strikes ($55 solar, $65 wind, $40 swap), discount rate, escalation | Assumptions register | Illustrative |

Prices and weather come from the **same calendar year**, so the hourly link between sun, wind and price is real. Every input carries a value, unit, source and tag in the [assumptions register](data/assumptions/assumptions.csv). Contract prices are illustrative, not market quotes.

## 5. Technical architecture

```
CAISO OASIS ─┐                                   ┌─ outputs/finance  (cash flows, Excel model)
Open-Meteo ──┼─ scripts/build_dataset.py ─ 8,760-hour table ─ src/ppa_engine ─┼─ outputs/risk     (metrics, frontier, explanation)
pvlib/PVGIS ─┘   (UTC index, DST-safe,        (settlement, finance,           └─ web/data         (Monte Carlo blocks, results)
                  quality checks)               risk, optimizer)                        │
                                                                   index.html + Pyodide: the same Python engine in the browser
```

- **Python package** `src/ppa_engine`: data, settlement, finance, Monte Carlo, optimizer, sensitivity, Excel export.
- **Aggregate shortcut:** settlement is linear in contract size and output, so each simulated path-year is reduced to a few sums. Any portfolio is then a weighted sum, which lets the optimizer score 1,091 mixes × 2,000 paths in seconds and the dashboard re-price in about 20 ms.
- **Dashboard:** a static site on GitHub Pages. It runs the tested Python engine in the visitor's browser through Pyodide, with Plotly charts. No server.
- **Excel model:** generated with live formulas for the annual cash flows, discounting and summary, so a finance reviewer can audit it.

## 6. Results

| Strategy | Expected PV cost | CVaR 95 | Price risk removed | Annual / hourly clean match |
|---|---|---|---|---|
| A. 100% market | $659M | $1,413M | n/a | 0% / 0% |
| B. Solar VPPA | $1,052M | $1,674M | 18% | 60% / 43% |
| C. Solar + wind | $1,037M | $1,464M | 44% | 70% / 62% |
| **D. Wind 50% + swap 60%** | **$883M** | **$912M** | **95%** | 50% / 40% |
| D24. Solar 30% + wind 40% + swap 50% | $1,036M | $1,090M | 93% | 70% / 60% |

Key findings:

- **Solar is a weak hedge in California.** It earns 41% of the average price because it produces in the cheapest hours; its break-even strike is about $16/MWh against the assumed $55. The optimizer leaves it out of D.
- **The premium is the strike, not the structure.** D costs $224M more than A in expectation, but at market-value strikes the same structure costs about $9M more.
- **24/7 has a price.** Raising hourly matching from 40% to 60% (D24) costs about $152M at the assumed strikes, and only about $8M at market-value strikes.
- **The wind strike is the biggest lever:** each ±$10/MWh moves D's cost by $80M.
- **Physical delivery beats virtual** by $17M to $27M, because it removes basis on matched energy.

## 7. Validation

**89 automated tests** (`python -m pytest`), including:

| Area | What is checked |
|---|---|
| Formulas | Settlement signs, the worked examples, negative-price rules, NPV, break-even strikes |
| Reconciliation | All-market cost equals load × load-zone price; annual cash flows equal the sum of hourly settlement; virtual − physical = basis on matched energy, hour by hour and path by path |
| Edge cases | Zero-volume PPA or swap settles nothing; zero-generation asset earns no settlement or clean credit; a fully swapped flat load costs exactly the strike at any price |
| Hedge behavior | A $1 price move changes cost by exactly the unhedged MWh; over-hedged portfolios gain when prices fall |
| Monte Carlo | Wind-price correlation reproduced for several inputs; correlation changes dependence but not marginals; aggregate shortcut equals settling every hour directly |
| Optimizer | Its pick, re-priced from scratch without the shortcut, matches to 1e-9; it beats market-only, solar-only, wind-only, 50/50 and swap-only benchmarks |
| Reproducibility | Re-running on the real 2025 data reproduces every published number; the dashboard's results match the Python engine to 1e-5 |
| Data | 8,760 unique UTC hours; 23- and 25-hour days at the 2025 clock changes; 10 data-quality checks ([report](docs/data_quality_report.md)) |

The Excel workbook was also recalculated independently in LibreOffice and matches the Python engine to the dollar.

## 8. Limitations

- **One historical year** supplies the hourly shape; future years are scenarios on top of it, not forecasts.
- **Monte Carlo drivers are calibrated by judgment**, not fitted to a long price history; results rank strategies rather than give precise probabilities.
- The buyer pays the **wholesale load-zone price**; most California customers pay utility tariffs or use Direct Access.
- **Strikes are illustrative.** Break-even strikes and the market-value re-run show how much the conclusions depend on them.
- Not modeled: batteries, capacity costs, credit and collateral, curtailment rules, VPPA derivative accounting, load growth risk.

## 9. Live demo

**[sayalilamne.com/ppa-risk-engine](https://sayalilamne.com/ppa-risk-engine/)**: nine pages from an overview (problem, target and solution) through the executive summary, market intelligence, a PPA contract builder, a portfolio simulator, risk analysis, hourly clean-energy matching, a recommendation and delivery plan (decision memo, options, owners and timelines) and sources. Change any strike, share, negative-price rule or discount rate and every page re-prices across all 2,000 futures.

To run locally:

```bash
pip install -r requirements.txt
python -m pytest
python -m http.server 8000        # then open http://localhost:8000
```

To rebuild everything from raw public data:

```bash
python scripts/fetch_caiso_prices.py --year 2025   # about 20 minutes; CAISO throttles requests
python scripts/fetch_weather.py --year 2025
python scripts/build_dataset.py --year 2025
python scripts/run_risk.py               # Monte Carlo, optimizer and its explanation; refreshes step 2
python scripts/build_dashboard_data.py   # dashboard data in web/data
```

## 10. Future roadmap

1. **Fit the Monte Carlo to data:** multi-year CAISO history and forward curves instead of judgment-based volatilities.
2. **Batteries and firm clean power** to close the 24/7 gap that solar and wind cannot.
3. **Real offers and tariffs:** replace illustrative strikes with quotes, add utility tariffs, capacity and transmission costs.
4. **Node-level basis** for specific project sites, and hub-to-load basis swaps as an instrument.
5. **Carbon-weighted matching** using CAISO hourly emissions.
6. **Continuous optimizer** (SciPy) on top of the grid search, and a CFO-facing λ slider.
7. **Credit and accounting:** collateral, counterparty limits and mark-to-market of VPPAs.

---

### Documents

| Document | What it answers |
|---|---|
| [Case study](docs/case_study.md) | The recommendation memo: what to sign, trade-offs, what to negotiate |
| [Methodology](docs/methodology.md) | Data, formulas, Monte Carlo distributions, optimizer, limitations |
| [How the optimizer chose D and D24](docs/optimizer_explained.md) | Objective, binding constraints, rejected alternatives, marginal moves |
| [Requirements (PRD)](docs/requirements.md) | Scope, questions, functional requirements, milestones |
| [Decision log](docs/decision_log.md) | Each modeling choice, the options and why |
| [Risk register](docs/risk_register.md) | Procurement risks, evidence, mitigation and owner |
| [Data-quality report](docs/data_quality_report.md) | Gaps, duplicates, DST handling and checks on the raw data |

### Repository layout

```
data/raw/            downloaded files, never edited
data/processed/      hourly_2025.csv (8,760 rows) and quality metrics
data/assumptions/    assumptions register
src/ppa_engine/      Python package; web.py is the browser entry point
scripts/             fetch, build, finance, risk, explanation and dashboard-data commands
outputs/             finance results, Excel model, risk results and charts
index.html, web/     the dashboard (static site; web/data is generated)
docs/                case study, methodology, PRD, decision log, risk register, reports
tests/               pytest suite (89 tests)
```

Built by Sayali Lamne as a portfolio project. It follows the [BYOG Energy Mix Decision Matrix](https://github.com/sayalilamne/energy-market-analysis).

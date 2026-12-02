# Requirements: Data Center Power Procurement & PPA Financial Risk Engine

| | |
|---|---|
| Owner | Sayali Lamne |
| Status | v1 scope agreed, December 2026 |
| Audience | CFO, energy procurement lead, infrastructure leadership (fictional client) |

## 1. Problem

A company is building a **250 MW (peak) AI data center in Southern California** (SCE territory, CAISO market). It must decide how to buy electricity for the first **15 years** of operation. The board wants three things that pull against each other:

1. **Low cost**: power is the largest operating cost of an AI data center.
2. **Cost certainty**: a CFO needs a budget that will not double in a heat wave or a gas price shock.
3. **Clean energy**: a public commitment to renewable energy, with growing pressure to match consumption hour by hour (24/7 carbon-free energy), not only annually.

The tool answers one primary question:

> **What combination of grid electricity, solar PPAs, wind PPAs and financial hedges gives the best balance of expected cost, downside risk and clean-energy performance over 15 years?**

## 2. Users and decisions

| User | Decision they make with the tool |
|---|---|
| CFO | Approve a procurement strategy and a risk budget |
| Energy procurement lead | Which contracts to sign, at what size, and which terms to negotiate |
| Sustainability lead | Whether the portfolio meets annual and hourly clean-energy goals |
| Infrastructure leadership | Whether power cost and risk support the site economics |

## 3. Questions the analysis must answer

| # | Category | Question |
|---|---|---|
| Q1 | Cost | What is the expected annual electricity cost under each strategy? |
| Q2 | Cost | What is the 15-year present value of procurement cost, and the levelized $/MWh? |
| Q3 | Contracting | How much consumption should fixed-price contracts cover? |
| Q4 | Contracting | Is a solar-only PPA or a solar + wind portfolio more valuable? |
| Q5 | Hedging | How much does the hedge reduce exposure to higher market prices? |
| Q6 | Hedging | How much does the hedge cost when market prices fall? |
| Q7 | Market risk | How much do negative prices, price spikes and seasonality affect each portfolio? |
| Q8 | Volume risk | What happens when solar or wind output is below expectations (P90)? |
| Q9 | Basis risk | What happens when the hub settlement price and the data center's price diverge? |
| Q10 | Financial risk | What is the 95th-percentile (VaR 95) cost, and the CVaR 95? |
| Q11 | Sustainability | What share of consumption is matched annually and hourly by clean energy? |
| Q12 | Decision | Which portfolio should the company choose, and what trade-offs does it accept? |

## 4. Strategies compared

| Strategy | Structure | What it tests |
|---|---|---|
| A. Business as usual | 100% market purchases at the SCE load zone price | Unhedged market exposure (the baseline) |
| B. Fixed-price solar | Market purchases + solar VPPA | Price certainty with a midday-only shape |
| C. Diversified | Market purchases + solar VPPA + wind VPPA | Technology diversity, better hourly matching |
| D. Risk-optimized | Market purchases + solar + wind VPPAs + fixed-price block swap | Cost, risk and coverage balance chosen by the optimizer |

Contract shares are user inputs (share of annual consumption). Strategy D's mix is chosen by the optimizer.

## 5. Contract structures

The tool always labels which structure it is evaluating.

| Structure | How it is modeled | In v1 |
|---|---|---|
| Virtual PPA (VPPA), pay-as-produced | Financial contract for differences settled at the SP15 hub on actual project output. Buyer receives RECs. | Yes (default) |
| Physical PPA | Buyer pays strike for delivered energy, settles surplus and shortfall at market | Yes, for comparison |
| Fixed-price block swap | Financial swap on a flat MW volume every hour, settled at SP15 | Yes (Strategy D) |
| Fixed-price retail supply | Retailer bears market risk | No: limited availability in California (Direct Access cap); noted as out of scope |
| Options (caps, collars) | | No: v2 candidate |

### Sign convention (buyer's view)

Settlement **received by the buyer** in hour *t*:

```
VPPA_t = (P_hub_t - Strike) x Generation_t
Swap_t = (P_hub_t - Strike_swap) x BlockVolume_t
NetCost_t = Load_t x P_load_t - VPPA_t - Swap_t + OtherCosts_t
```

When the hub price is below the strike, the settlement is negative and the buyer pays the developer.

## 6. Data requirements

| Data | Source | Resolution | Tag |
|---|---|---|---|
| Day-ahead LMP, SP15 hub (TH_SP15_GEN-APND) and SCE DLAP (DLAP_SCE-APND), with energy, congestion and loss components | CAISO OASIS, PRC_LMP | Hourly, 2025 | Observed |
| Solar weather (irradiance, temperature, wind) at Antelope Valley | Open-Meteo archive (ERA5 reanalysis) | Hourly, 2025 | Observed (reanalysis) |
| Solar output per MW-ac, single-axis tracker | pvlib model on the weather above; cross-checked against PVGIS | Hourly | Modeled |
| Wind speed at 100 m, Tehachapi | Open-Meteo archive (ERA5) | Hourly, 2025 | Observed (reanalysis) |
| Wind output per MW | Generic power curve, speeds calibrated to a 28% net capacity factor | Hourly | Modeled, calibrated |
| Data center load | IT load x temperature-driven PUE, 250 MW peak | Hourly | Illustrative |
| Strike prices, escalators, discount rate, term | User inputs with documented defaults | Annual | Illustrative |

Prices, weather and generation all use the **same calendar year (2025)**, so correlations between weather, output and price are real, not stitched together from different years.

## 7. Functional requirements

| ID | Requirement | Step |
|---|---|---|
| F1 | Reproducible scripts download every raw dataset; raw files are never edited | 1 |
| F2 | One clean hourly table (8,760 rows) with prices, generation per MW and load | 1 |
| F3 | Assumptions register: value, unit, source, tag (observed / modeled / illustrative) | 1 |
| F4 | Data-quality report: missing, duplicate and out-of-range hours and their treatment | 1 |
| F5 | Market analysis: price-duration curve, hour x month heatmap, monthly profile, negative and spike hours, capture prices, basis | 1 |
| F6 | Hourly settlement engine for VPPA, physical PPA and block swap | 2 |
| F7 | 15-year cash flows with escalation, NPV and levelized $/MWh | 2 |
| F8 | Annual matching and hourly CFE metrics, reported separately | 2 |
| F9 | Unit tests for every financial formula, including sign and negative-price cases | 2 |
| F10 | Excel export of inputs, annual cash flows and summary | 2 |
| F11 | Monte Carlo over price level, volatility, generation (P50/P90), basis, capture-price erosion | 3 |
| F12 | VaR 95, CVaR 95, hedge value per scenario, hedge effectiveness | 3 |
| F13 | Optimizer for lowest expected cost, lowest CVaR, and a balanced objective; cost-vs-risk frontier | 3 |
| F14 | Seven-page dashboard and a written recommendation | 4 |

## 8. Non-functional requirements

- **Auditable**: every number on the dashboard traces to a script, an input and a formula.
- **Reproducible**: fixed random seeds; a single command rebuilds the processed data.
- **Honest**: illustrative values are labeled; historical data is never invented or edited.
- **Cheap to host**: static GitHub Pages site, Python in the browser via Pyodide for light recalculation, heavy simulation precomputed.

## 9. Out of scope for v1

- Battery storage dispatch and on-site generation.
- Developer-side project finance (debt sizing, tax equity).
- Live data feeds and price forecasting.
- Utility retail tariffs and demand charges (the buyer is modeled at the wholesale load zone price plus a flat adder).
- Real-time market settlement (day-ahead only).

## 10. Key modeling decision: one reference year

Nobody can observe the next 15 years of hourly prices. The model uses **2025 as a reference year** for the hourly shape (the duck curve, spikes, negative prices, basis) and builds future years as **scenarios** around it: escalation, random price-level shocks, volatility scaling and generation variation. Results are scenario analysis, not forecasts.

## 11. Milestones

| Step | Output | Done when |
|---|---|---|
| 1. Spec and data foundation | This PRD, processed hourly dataset, assumptions register, data-quality report, market charts | Dataset passes quality checks; charts reviewed |
| 2. Settlement and finance engine | Hourly settlement, 15-year cash flows, NPV, matching metrics, Excel export | Formula tests pass; four strategies compared in the base case |
| 3. Risk engine and optimizer | Monte Carlo, VaR/CVaR, hedge value, frontier | Results reproducible from seed; frontier reviewed |
| 4. Dashboard and case study | Seven-page site, recommendation, case study, decision log | Published on GitHub Pages |

## 12. Risks to the analysis

| Risk | Effect | Mitigation |
|---|---|---|
| One reference year is unrepresentative (e.g., unusual hydro or gas prices in 2025) | Biased capture prices and spreads | Report the reference year's context; stress-test with scenarios; option to add more years |
| Reanalysis weather smooths local wind resource | Understated wind output | Calibrate to a fleet capacity factor; flag as estimated |
| Illustrative strike prices are off-market | Wrong ranking of strategies | Show sensitivity to strike; show break-even strike for each contract |
| Wholesale price used as buyer's price | Ignores tariff structure | State clearly; add a flat adder equal across strategies so the comparison is fair |

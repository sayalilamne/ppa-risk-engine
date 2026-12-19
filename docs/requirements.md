# Requirements: Power Procurement & PPA Risk Engine

**Deliverable:** an interactive procurement strategy and risk optimization engine.

**Boundary:** this is a **buyer-side** procurement model. It answers what the data center pays, what it receives or owes under its contracts, and how much risk remains. Developer-side project finance (project capex, debt sizing, tax equity, developer returns) belongs to a separate project finance engine and is not modeled here.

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

**Business question:**

> **How should a 250 MW data center procure electricity over 15 years while managing cost, volatility and clean-energy targets?**

Equivalent framing used in the portfolio: **how should a data center procure electricity and manage long-term energy price risk?**

In practice: what combination of grid electricity, solar and wind PPAs (physical or virtual) and fixed-price hedges gives the best balance of expected cost, downside risk and clean-energy performance?

## 1a. Scope coverage

Every feature in the module brief, where it lives in the model, and when it is built.

| Feature | How the model covers it | Step | Status |
|---|---|---|---|
| Grid electricity exposure | All load bought hourly at the SCE load-zone price; strategy A is fully unhedged | 1, 2 | Built |
| Solar and wind PPAs | Hourly profiles from 2025 weather; contracts sized as a share of annual load | 1, 2 | Built |
| Fixed vs floating pricing | Floating = grid purchases at the hourly market price. Fixed = VPPA strike, physical PPA strike or block-swap strike, with optional escalator. The dashboard shows each strategy's fixed vs floating share of consumption | 2, 4 | Built (engine); share display in step 4 |
| Physical vs virtual PPAs | Both settlement formulas built and tested. Step 3 adds a physical/virtual switch per contract so strategies can be compared both ways | 2, 3 | Formulas built; switch in step 3 |
| Market settlement calculations | Hourly VPPA, physical PPA and swap settlement with negative-price rules; buyer-side sign convention | 2 | Built |
| Market price exposure | Hourly price exposure by strategy; deterministic price scenarios now, stochastic in step 3 | 2, 3 | Partly built |
| Price risk | Monte Carlo on price level and volatility | 3 | Planned |
| Volume risk | Generation drawn around P50 with a P90 calibration | 3 | Planned |
| Shape risk | Cost of the gap between when projects generate and when the data center consumes, reported per contract (see 5a) | 3 | Planned |
| Basis risk | SCE load-zone minus SP15 hub spread; measured in step 1, simulated in step 3 | 1, 3 | Measured; simulation planned |
| Monte Carlo simulation | Thousands of 15-year paths with a fixed seed | 3 | Planned |
| VaR and CVaR | VaR 95 and CVaR 95 of 15-year PV cost and of annual cost | 3 | Planned |
| Procurement portfolio optimization | Search over solar share, wind share and swap size for lowest expected cost, lowest CVaR and a balanced objective; cost-vs-risk frontier | 3 | Planned |
| Hourly clean-energy matching | Hourly CFE reported beside annual matching for every strategy | 2 | Built |
| 15-year procurement analysis | Contract years 2027 to 2041, escalation, NPV and levelized cost | 2 | Built |
| Price scenarios | Deterministic x0.7 / x1.5 now; stochastic paths in step 3 | 2, 3 | Partly built |
| Interactive dashboard | Seven pages with Google- and Apple-inspired design (section 8a), adjustable inputs, hosted on GitHub Pages | 4 | Planned |

## 1b. Where this module sits in the portfolio

Three projects, one story: **what to build, how to buy it, and how the seller finances it.**

| Layer | Project | Perspective | Question it answers |
|---|---|---|---|
| 1 | [BYOG Energy Mix Decision Matrix](https://github.com/sayalilamne/energy-market-analysis) | Data center planner | Which energy mix fits this site, workload and carbon goal? |
| 2 | **This module: Power Procurement & PPA Risk Engine** | **Buyer (offtaker)** | How should the data center contract for that energy, and how much price and volume risk remains? |
| 3 | Renewable project finance engine (planned, separate repo, built from the course's solar project finance model) | Seller (developer and investors) | What PPA price does a solar project need to meet its lenders' and investors' targets? |

**How the layers connect:**

- **Layer 1 to 2:** both models describe the same campus. BYOG's default is 175 MW of IT load in CAISO, about 245 MW at the meter at PUE 1.4; this module calls it 250 MW because it uses the hourly peak. BYOG's region (CAISO), technologies (solar, wind) and PPA preference (virtual or physical) become this module's default strategy settings. The dashboard links back to BYOG.
- **Layer 2 to 3:** the two models meet at the **PPA strike price**. The developer model gives the *lowest* strike the project can accept (the price that hits its target equity IRR and debt coverage). This module gives the *highest* strike worth paying (the break-even strike plus the value the buyer puts on certainty and RECs). The gap between them is the **negotiation zone**, and a dashboard panel will show it once layer 3 exists.
- **Shared contract terms:** term, strike, escalation, pay-as-produced vs fixed volume, share of output contracted and REC/certificate treatment use the same names in both models, so a contract can be passed between them as one JSON record.

**What stays out of this module:** construction costs, depreciation, debt sculpting, DSCR covenants, reserve accounts, tax and equity returns. Those are the developer engine's job. This module treats the developer as a counterparty that offers a strike.

## 1c. Delivery format

| Part | Role |
|---|---|
| Python package (`src/ppa_engine`) | The calculation engine: data, settlement, finance, risk, optimization. Fully tested |
| Excel model | Auditable financial model with live formulas, for reviewers who think in spreadsheets |
| GitHub Pages dashboard | A link anyone can open. Users adjust inputs (shares, strikes, physical/virtual, negative-price rule, discount rate, price scenario) and results update in the browser. Light calculations run in the browser with Pyodide; Monte Carlo results are precomputed and loaded as data |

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
| Floating (index) supply | Buyer pays the hourly load-zone market price for every MWh not covered by a fixed price | Yes (the grid exposure in every strategy) |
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

## 5a. Risk decomposition

The model separates the reasons a hedged portfolio's cost differs from its plan. Here G is contracted generation, L is load, and the 'expected' values come from the base case.

| Risk | What causes it | How it is measured |
|---|---|---|
| Price risk | The whole market price level moves | Cost change from simulated price paths on unhedged volume |
| Volume risk | Projects generate more or less than expected | (Actual G - expected G) x (hub price - strike), plus the extra or missing hedge on load |
| Shape risk | Generation does not line up with consumption hour by hour | (Load-weighted price - generation-weighted capture price) x contracted MWh |
| Basis risk | The contract settles at SP15 but the data center pays SCE | Sum over hedged hours of (P_load - P_hub) x hedged MWh |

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
| F14 | Seven-page dashboard and a written recommendation (later extended: an overview page and a Recommendation & delivery page with owners and timelines) | 4 |
| F15 | Physical/virtual switch per contract; strategies comparable under both structures | 3 |
| F16 | Shape, volume and basis risk reported separately per contract and strategy (section 5a) | 3 |
| F17 | Fixed vs floating share of consumption shown for every strategy | 4 |

## 8. Non-functional requirements

- **Auditable**: every number on the dashboard traces to a script, an input and a formula.
- **Reproducible**: fixed random seeds; a single command rebuilds the processed data.
- **Honest**: illustrative values are labeled; historical data is never invented or edited.
- **Cheap to host**: static GitHub Pages site, Python in the browser via Pyodide for light recalculation, heavy simulation precomputed.

## 8a. Dashboard design requirements

The dashboard should feel like a polished consumer product, inspired by Google's Material Design and Apple's Human Interface Guidelines. It takes their principles, not their logos, fonts or brand assets.

- **Layout:** card-based, generous white space, one clear headline number per card, a simple top navigation for the pages (an overview page with the problem, target and solution, seven analysis pages and a Recommendation & delivery page).
- **Typography:** a clean system font stack (system-ui, which renders as SF Pro on Apple devices and Roboto on Android, falling back to Inter), with a clear size hierarchy.
- **Color:** a calm neutral base with a small, colorblind-safe accent palette. One fixed color per strategy everywhere. Light and dark mode.
- **Charts:** thin lines, rounded bars, direct labels, hover tooltips, no chart junk. The cost-vs-risk frontier is the hero chart.
- **Interaction:** sliders and toggles (solar share, wind share, swap size, physical/virtual, negative-price rule) that update results smoothly; short animated transitions.
- **Explainability:** every number has an info tooltip with its formula and data source, like the BYOG project.
- **Responsive and accessible:** works on a phone, keyboard navigable, WCAG AA contrast.

## 9. Out of scope for v1

- Battery storage dispatch and on-site generation.
- Developer-side project finance (project capex, debt sizing, tax equity, developer returns). This belongs to a separate project finance engine.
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

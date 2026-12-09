# Methodology: step 1 (data foundation)

This note explains how the reference-year dataset is built. Formulas for settlement, finance and risk are added in steps 2 and 3.

## 1. The model clock

- The **reference year is 2025**, as CAISO operating days in Pacific prevailing time (Jan 1 00:00 to Dec 31 23:00 local).
- Every hourly series is indexed by the **UTC start of the hour**. UTC has no daylight-saving jumps, so the year always has exactly 8,760 rows. Local hour and month are derived only for reporting.
- CAISO reports the hour by its start time in GMT. Open-Meteo reports each hourly average at the **end** of the hour, so weather timestamps are shifted back one hour before joining.

## 2. Prices

- Source: CAISO OASIS `PRC_LMP`, day-ahead market, version 12, downloaded in 7-day windows by `scripts/fetch_caiso_prices.py`.
- Two price points:
  - **SP15 trading hub** (`TH_SP15_GEN-APND`): where the VPPAs and the block swap settle.
  - **SCE default load aggregation point** (`DLAP_SCE-APND`): the price the data center is assumed to pay.
- Each LMP is stored with its components: LMP = energy + congestion + losses. The **basis** is load zone LMP minus hub LMP; its congestion and loss parts explain where basis comes from.
- Gaps of up to 3 hours are filled by linear interpolation. The data-quality report lists every gap.

## 3. Solar output

- Weather: ERA5 reanalysis for 2025 from the Open-Meteo archive at 35.00 N, 117.90 W (Antelope Valley): global, direct-normal and diffuse irradiance, air temperature and wind speed.
- Model (pvlib):
  1. Solar position at the middle of each hour.
  2. Single-axis tracker, north-south axis, plus or minus 60 degrees, backtracking at a 0.35 ground coverage ratio.
  3. Plane-of-array irradiance (isotropic sky model).
  4. Cell temperature (Faiman model), DC power with a -0.35%/degC temperature coefficient (PVWatts).
  5. 14% system losses, DC/AC ratio 1.30, 96% inverter efficiency, clipped at 1 MW-ac.
- Output is MW per MW-ac, so a contract of any size is a simple multiple.
- Cross-check: the EU JRC's PVGIS tool, for the same site and design (PVGIS-ERA5, 2023), gives about 2,880 MWh per MW-ac a year. The model must be within 10%.

## 4. Wind output

- Weather: ERA5 100 m wind speed for 2025 at 35.05 N, 118.30 W (Tehachapi Pass).
- Generic power curve: zero below 3 m/s, cubic ramp to rated power at 12 m/s, full output to 25 m/s cut-out. 15% losses for wakes, availability and electrical losses.
- **Calibration:** ERA5's ~30 km grid smooths the mountain pass, so raw speeds give an unrealistically low capacity factor. The model scales wind speeds by a single factor so the net capacity factor equals 28%, roughly the California wind fleet average. Scaling the speeds, not the output, keeps the hourly shape and the power curve physical. This is a standard bias correction, and the profile is tagged **estimated**.

## 5. Data center load

- 250 MW is the **annual peak** facility demand, not the demand in every hour.
- Facility load = IT load x PUE.
  - IT load is 78% of peak, with a plus or minus 3% daily swing (inference traffic peaking in the afternoon). AI training runs close to flat.
  - PUE (power usage effectiveness) is 1.12 in cool weather and rises 0.01 per degree C above 18 degrees C, because cooling works harder on hot afternoons.
- The series is scaled so its maximum is exactly 250 MW. The resulting load factor is about 83%.
- Temperature comes from the Antelope Valley weather point as a proxy for an inland SCE site. All load values are **illustrative**.

## 6. Why one weather and price year

Prices, solar and wind all come from the same calendar year. A cloudy week or a calm, hot evening therefore shows up in generation and in prices at the same time, so the correlations that drive capture prices and hedge performance are real, not stitched together from different years. Future years are built as scenarios on this reference year (steps 2 and 3).

## 7. Known limitations

- One year may not be typical. For example, hydro conditions and gas prices in 2025 set the price level.
- ERA5 weather is coarse; site-specific measurements would change output by several percent.
- Hub and load zone prices are wholesale prices. Real California customers pay utility tariffs with more parts.
- Day-ahead prices only. Real-time deviations are out of scope for v1.

---

# Methodology: step 2 (settlement and finance engine)

Run with `python scripts/run_finance.py`. Results land in `outputs/finance/`.

## 1. What the buyer does each hour

The data center buys **all** of its energy from the market at the SCE load zone price. Its contracts are **financial** and settle at the SP15 hub. This is how most corporate virtual PPAs work.

Sign convention: every settlement is the cash the **buyer receives**. Negative means the buyer pays.

| Item | Formula (hour t, contract year y) |
|---|---|
| Grid purchases | Load(t) x (P_load(t, y) + adder) |
| VPPA settlement | (P_ref(t, y) - K(y)) x G(t, y) |
| Block swap settlement | (P_hub(t, y) - K_swap(y)) x Q |
| Net cost | Grid - VPPA settlements - swap settlement |

Worked example (unit-tested): load 212 MWh at $24, solar 150 MWh, strike $50, hub $20. Grid $5,088. VPPA (20 - 50) x 150 = -$4,500, so the buyer pays $4,500. Net cost $9,588.

A test also proves the core hedging idea: when generation equals load and the hub price equals the load price, net cost per MWh equals the strike at **any** market price.

## 2. Contract terms modeled

| Term | Options |
|---|---|
| Structure | Virtual (default), physical (for comparison), block swap |
| Volume | Pay-as-produced. Size is set so the project's annual output equals a share of annual consumption: MW = share x annual load / annual MWh per MW |
| Strike escalator | % per year from contract year 1 |
| Degradation | Solar output falls 0.5% a year |
| Negative-price rule | `none`: settle every hour. `floor_zero`: reference price floored at $0. `suspend`: no settlement when the hub price is below $0 |

**Physical PPA** (`physical_ppa_cost`): the buyer pays the strike for delivered energy, buys any shortfall at the load price, and sells any surplus at the project's node price. A test shows that with no basis it costs exactly the same as a VPPA plus grid purchases. The differences in practice are basis, scheduling and accounting.

## 3. From one year to fifteen

- Contract years run 2027 to 2041.
- Prices: the 2025 hourly shape scaled by escalation, P(t, y) = P_2025(t) x (1 + g)^(calendar year - 2025), with g = 2.5%.
- Strikes: K(y) = K x (1 + e)^(y - 1).
- Discounting at the end of each year: DF(y) = 1 / (1 + r)^y, with r = 7.5%.
- **PV cost** = sum of net cost x DF. **Levelized cost** = PV cost / PV of MWh consumed.

## 4. Break-even strike

The strike at which the PV of a VPPA's settlements is zero, so the contract neither costs nor saves money in the base case:

K* = sum_y DF(y) x sum_t P(t, y) x G(t, y) / sum_y DF(y) x (1 + e)^(y-1) x sum_t G(t, y)

For a flat strike this is the project's PV-weighted capture price. Any strike above it is a **premium** the buyer pays for price certainty, RECs and additionality. A test checks that a contract at the break-even strike leaves PV cost unchanged.

## 5. Price scenarios (preview of step 3)

Step 2 runs two deterministic scenarios on top of the base case: all prices x 0.7 and x 1.5 for the whole term. The gap between them is a first, simple measure of price risk. Step 3 replaces this with Monte Carlo simulation, VaR and CVaR.

## 6. Clean-energy matching

| Metric | Formula |
|---|---|
| Annual matching | Sum of contracted clean MWh / sum of load |
| Hourly CFE | Sum of min(clean MWh, load) per hour / sum of load |

The block swap is a price hedge only and adds no clean MWh.

## 7. Excel model

`outputs/finance/ppa_financial_model.xlsx` has the inputs, every contract, and one sheet per strategy. Hourly settlement is summed in Python. Net cost, discount factors, PV and levelized cost are **live Excel formulas** driven by the discount rate cell on the Inputs sheet. The workbook recalculates to the same results as the Python engine.

## 8. Limitations of step 2

- One price shape for every year. Price shapes will shift as more solar and storage are built, which step 3 handles with capture-price erosion scenarios.
- Strategy D's mix is provisional. The step 3 optimizer chooses it.
- Strikes are illustrative. The break-even strikes show how far each one is from the 2025 market value.

---

# Methodology: step 3 (risk engine and optimizer)

Run with `python scripts/run_risk.py`. It also re-runs step 2, so the step 2 outputs use the optimized strategy D. Results land in `outputs/risk/`.

## 1. Monte Carlo design

The model simulates 2,000 paths (seed 42). Each path is one possible 15-year future. In each contract year, the 2025 hourly shape is transformed by five random drivers:

| Driver | Formula | Default |
|---|---|---|
| Price level | Z_y = Z_(y-1) x exp(sigma x eps - sigma^2 / 2), starting in 2025; S = escalation factor x Z | sigma = 15% a year |
| Intra-day volatility | P = S x (day average + v x (P_2025 - day average)) | log sd of v = 0.25 |
| Capture-price erosion | Subtract S x mean price x e_y x solar shape, with e_y = min(r x y, 50%) and r drawn from 0 to 3% a year per path | Midday prices sink as more solar is built |
| Basis | P_load = P_hub + S x b x basis_2025 | log sd of b = 0.40 |
| Volume | Solar output x (1 + 0.04 eps), wind output x (1 + 0.10 eps). Wind eps is correlated -0.3 with the price shock | Wind P90 is about 13% below P50 |

Every random multiplier has a mean of 1, so the average path stays close to the step 2 base case. The spread is the risk.

## 2. Why it is fast: the aggregate shortcut

Settlement is linear in contract size and output. So for each path and year, the engine stores a few sums: grid cost, the hub price weighted by generation (per MW, for each technology and negative-price rule), generation, and the sum of hub prices for the swap. Any portfolio's cost is then

cost = grid - sum_i MW_i x volume_i x degradation_i x (R_i - K_i x G_i) - Q x (sum of P_hub - K_swap x hours)

A test checks this shortcut against settling every hour directly, path by path, for all three negative-price rules. The two agree to the dollar. This shortcut is what lets the optimizer score about 1,300 mixes across 2,000 paths in seconds.

## 3. Risk metrics

| Metric | Definition |
|---|---|
| Expected cost | Mean 15-year PV cost across paths |
| VaR 95 | 95th percentile of PV cost |
| CVaR 95 | Mean PV cost of paths at or above VaR 95 (the worst 5%) |
| Hedge value | Cost of strategy A minus cost of the strategy, path by path |
| Probability hedge loses | Share of paths where the hedge value is below zero |
| Hedge effectiveness | 1 - std(strategy cost) / std(strategy A cost) |
| Year-1 P95 | 95th percentile of the first contract year's cost (the budget question) |

## 4. Physical vs virtual

A physical contract delivers energy at the strike. That energy displaces purchases at the load-zone price, and any surplus is sold at the hub:

physical cost = grid - sum_i MW_i x volume_i x degradation_i x (R_load,i - K_i x G_i) + sum over hours of surplus x (P_load - P_hub)

So physical delivery removes basis on matched energy, but gives some back on surplus hours. A test checks this against the hourly physical PPA formula from step 2.

## 5. Risk attribution

The model re-runs the simulation with only one driver switched on at a time and reports the standard deviation of PV cost:

- **Price:** level, volatility and erosion together.
- **Volume:** solar and wind output.
- **Basis:** the SCE minus SP15 spread.

Two deterministic year-1 measures complete the picture:

- **Shape cost** per contract = (load-weighted price - capture price) x contracted MWh.
- **Basis cost** = sum of (P_load - P_hub) x hedged MWh.

A virtual hedge settles at the hub, so it does **not** reduce basis risk. Basis risk is the same for every virtual strategy.

## 6. Optimizer

The optimizer runs a grid search over solar share (0 to 60%), wind share (0 to 60%) and block swap (0 to 80% of average load), in 5% and 10% steps. Total fixed-price share is capped at 120% of load.

| Objective | Picks |
|---|---|
| min_cost | Lowest expected PV cost |
| min_risk | Lowest CVaR 95 |
| balanced | Lowest E[cost] + lambda x (CVaR 95 - E[cost]), lambda = 0.5 |

All three objectives must meet the clean-energy constraint of at least 50% annual matching. A second run also requires at least 60% hourly CFE, to show what 24/7 ambitions cost. The search is repeated at **market-value strikes** (the break-even strikes and a fair swap strike). This separates the price of the premium from the risk structure itself.

Strategy D is the balanced pick at the assumed strikes. It is written back to the assumptions register (A38 to A40).

Strategy **D24** (the 24/7 variant) is the balanced pick that also meets the 60% hourly CFE floor (A56). It is written to A57 to A59 and runs through the same finance, Excel and risk outputs as A to D, so the dashboard can show both clean-energy targets side by side.

| | D (50% annual) | D24 (60% hourly) |
|---|---|---|
| Mix (solar / wind / swap) | 0% / 50% / 60% | 30% / 40% / 50% |
| Expected PV cost | $883M | $1,036M |
| CVaR 95 | $912M | $1,090M |
| Hedge effectiveness | 95% | 93% |
| Annual / hourly matching | 50% / 40% | 70% / 60% |

The 24/7 target costs about $152M more in PV at the assumed strikes. At market-value strikes the same step up costs only about $8M, so most of the gap is the strike premium, not the 24/7 target itself.

## 7. Sensitivity

The tornado chart moves one input at a time on strategy D's base-case PV cost: strikes, escalation, discount rate, price level and output.

## 8. Limitations

- The drivers are stylized and calibrated by judgment, not fitted to a long price history. Results show how the strategies rank and why, not precise probabilities.
- There is one load shape, and load growth carries no risk.
- The physical PPA uses the hub as the project node. A real project's node adds its own basis.
- Counterparty credit risk, collateral and accounting treatment are out of scope.

# Step 4: Interactive dashboard

## 1. How the dashboard calculates

The dashboard is a static site (`index.html`, `web/`). It runs the project's own Python package in the browser with [Pyodide](https://pyodide.org), so the numbers on screen come from the same tested code as the reports.

`scripts/build_dashboard_data.py` writes four files to `web/data/`:

| File | Content | Size |
|---|---|---|
| `hourly_2025.csv` | Hub and load prices, solar and wind output per MW, load (8,760 rows) | 0.5 MB |
| `mc_aggregates.npz` | The Monte Carlo building blocks for 2,000 paths x 15 years (float32) | 1.7 MB |
| `meta.json` | Finance inputs the blocks were built with, default inputs | small |
| `dashboard.json` | Precomputed results for A to D24, market analysis, frontier, attribution, tornado, assumptions | 0.5 MB |

`src/ppa_engine/web.py` turns any set of inputs into results. Because every settlement is linear in contract size, output and the price level, any mix, strike, negative-price rule, structure or escalation is a linear combination of the saved blocks:

```
price terms x F_new(y) / F_built(y)     when market escalation changes
PV with DF(y) = 1 / (1 + r)^y            at the chosen discount rate
```

One approximation: for a physical contract, the basis lost on surplus energy is computed at expected (P50) output and then scaled by each path's price level and basis multiplier. It is within 0.1% of the exact engine on the project data (tested in `tests/test_step4_web.py`).

Each update takes about 20 ms in the browser. Precomputed results appear immediately; sliders unlock when the engine has loaded (about 5 to 15 seconds on first visit).

## 2. Pages

| Page | Answers |
|---|---|
| 1. Executive summary | Recommendation for a 50% annual or 60% hourly target, KPIs, cost-vs-risk frontier, comparison table, key risks, contract asks |
| 2. Market intelligence | Hour-by-month prices, capture prices, duration curve, negative hours |
| 3. PPA contract builder | Strikes, escalator, negative-price rule, physical or virtual, break-even strikes, an hourly settlement example |
| 4. Portfolio simulator | Solar, wind and swap shares; cost path, fixed vs floating share, cost components, price scenarios |
| 5. Risk analysis | Cost distribution, VaR and CVaR, annual fan chart, risk attribution, tornado, physical vs virtual |
| 6. Hourly energy | Average day of load vs clean generation, hourly matching heatmap |
| 7. Methodology and sources | Formulas, data sources, assumptions register, data-quality checks, links to the write-ups |

## 3. Design

Material and Human Interface Guidelines principles, with no brand assets: cards, the system font, one accent color, light and dark mode, and motion kept short. Each strategy has one fixed color on every chart. The palette was checked for color-vision deficiency. Every chart has a table view, and every headline number has a tooltip with its formula.


# Decision log

Each major modeling choice, the options considered, and why one was chosen. Newest decisions are at the bottom of each section.

## Scope

| # | Decision | Options considered | Choice and reason |
|---|---|---|---|
| D1 | Whose view to model | Buyer, developer, both | **Buyer only.** The developer view (debt sizing, DSCR, equity IRR) is a separate project (layer 3). The two meet at the PPA strike. |
| D2 | Market | CAISO, ERCOT, PJM | **CAISO.** Deep solar penetration makes shape risk, negative prices and capture-price erosion visible, which is the core lesson. Public hourly data via OASIS. |
| D3 | What v1 leaves out | Batteries, retail tariffs, capacity, credit | **All out of v1.** Each is a real cost, but none changes the ranking of the energy-hedging strategies. Listed as limitations. |
| D4 | Clean-energy target that defines the recommendation | 50% annual, 60% hourly, show both | **Show both** (decided by the project owner). D is the 50% annual pick; D24 adds a 60% hourly floor. The dashboard toggles between them. |

## Data

| # | Decision | Options considered | Choice and reason |
|---|---|---|---|
| D5 | Price history | Multi-year history, one reference year | **One reference year (2025), varied by simulation.** Hourly correlations between price, weather and load are real only within the same year. A 15-year hourly forecast would be invented data. |
| D6 | Settlement point | Project node, hub | **SP15 hub** for virtual contracts, as most VPPAs settle. The load pays the SCE load zone; the difference is basis risk, reported separately. |
| D7 | Solar and wind profiles | NREL SAM / Wind Toolkit, modeled from weather | **Modeled from ERA5 weather with pvlib and a power curve.** NREL hosts were not reachable from the build environment; ERA5 is the same year as the prices, so weather and price move together. Solar is cross-checked with PVGIS (within 3%). |
| D8 | Time index | Local time, UTC | **UTC hour start.** No daylight-saving gaps or duplicates; local time is derived only for charts. |

## Contracts and finance

| # | Decision | Options considered | Choice and reason |
|---|---|---|---|
| D9 | Sign convention | Developer's view, buyer's view | **Buyer's view: settlement = (P_hub − K) × G.** The source plan had the sign backwards; fixed and tested in step 2. |
| D10 | Default structure | Physical PPA, virtual PPA | **Virtual by default, physical as a switch.** VPPAs are the common corporate structure in CAISO. Physical removes basis on matched hours but needs delivery and scheduling. |
| D11 | Negative prices | Settle all hours, floor at $0, suspend | **All three modeled; "settle all hours" by default** as the most conservative for the buyer. The clause is shown as a negotiation lever. |
| D12 | Fixed-price block | None, block swap, fixed retail supply | **Block swap.** Fixed retail supply is limited in California (Direct Access cap). A swap is a financial hedge any buyer can sign. |
| D13 | Strikes | Market quotes, illustrative | **Illustrative ($55 solar, $65 wind, $40 swap), with break-even strikes next to them.** Real quotes are not public. Showing the break-even strike makes the premium explicit. |
| D14 | Excel | Static export, live formulas | **Live formulas** with a named discount rate, so a reviewer can change inputs in Excel. Results match Python to the dollar. |

## Risk

| # | Decision | Options considered | Choice and reason |
|---|---|---|---|
| D15 | Price model | Historical bootstrap, fitted stochastic model, scenario drivers | **Five interpretable drivers** (price level random walk, intra-day swing, midday erosion, basis multiplier, output). Each maps to a risk a procurement team can name and hedge. |
| D16 | Paths | 500, 2,000, 10,000 | **2,000 paths, seed 42.** CVaR 95 averages 100 paths, which is stable to about 1%. Fixed seed makes every result reproducible. |
| D17 | Speed | Settle every hour of every path, linear shortcut | **Linear shortcut:** each path and year reduces to a few sums, so any portfolio is a linear combination. Tested against direct hourly settlement. This makes the optimizer and the live dashboard possible. |
| D18 | Risk metric | Std dev, VaR, CVaR | **CVaR 95 as the headline,** VaR 95 and std dev alongside. CVaR describes how bad the bad cases are, which is what a budget owner needs. |

## Optimizer

| # | Decision | Options considered | Choice and reason |
|---|---|---|---|
| D19 | Method | Linear programming, grid search | **Grid search** (1,091 mixes). Three decision variables; a grid shows the whole cost-risk frontier, which is the most useful picture for executives. |
| D20 | Objective | Min cost, min risk, weighted | **Balanced: E[cost] + 0.5 × (CVaR − E[cost])**, with min cost and min risk shown too. |
| D21 | Strike assumption | Assumed strikes only, also market value | **Both.** Re-running at break-even strikes separates the cost of the premium from the cost of hedging. |

## Dashboard

| # | Decision | Options considered | Choice and reason |
|---|---|---|---|
| D22 | Hosting | Streamlit / server, static site | **Static GitHub Pages**, same as the Energy Mix project. Free, no server, opens from a link. |
| D23 | Live calculation | Precomputed results only, JavaScript rewrite, Python in the browser | **The project's own Python engine in the browser (Pyodide)**, with the Monte Carlo building blocks precomputed (1.7 MB). One code path, already tested; about 20 ms per update. Precomputed results show while the engine loads. |
| D24 | Physical surplus in the browser | Exact hourly per path, expected output | **Expected (P50) output** for the surplus-basis term. Exact per path would need 2,000 × 8,760 hourly arrays per year. Tested within 0.1% of the exact engine on the project data. |
| D25 | Visual style | Custom brand, Material / HIG principles | **Editorial style shared with the author's website**: Raleway headings and text, Inter for numbers, bordered section cards, one coral accent for result figures. Strategies use a red-to-blue (RdBu-based) palette with one fixed color each, documented in [color_palette.md](color_palette.md); every chart has a table view. |

## Audit and validation

| # | Decision | Options considered | Choice and reason |
|---|---|---|---|
| D26 | Clock and daylight saving | Local time, UTC | **UTC start of hour, local fields for reporting only.** Re-audited against the raw CAISO files: the 23-hour and 25-hour days at the 2025 clock changes are kept as real operating hours, with no gaps or duplicates. |
| D27 | How to show the optimizer's reasoning | Report the pick only, full explanation | **Full explanation** (`optimizer.explain`): objective value, binding constraints with shadow prices, rejected benchmarks and runners-up, and the change from every one-step move. A reviewer can see why D wins, not just that it does. |
| D28 | How to prove the numbers | Unit tests only, add reconciliation and regression | **Both.** Reconciliation tests (market-only exposure, annual vs hourly, physical vs virtual), edge cases (zero volume, zero generation), benchmark portfolios priced independently, and a regression run on the real data that must reproduce every published figure and the dashboard. |
| D29 | Spurious matmul warnings | Investigate as a model bug, filter | **Filter, with a guard test.** NumPy 2 on macOS's Accelerate BLAS raises floating-point flags on clean, finite inputs; a test asserts every simulation aggregate is finite. |

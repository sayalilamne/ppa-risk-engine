# Case study: buying power for a 250 MW AI data center

**Power Procurement & PPA Risk Engine.** A decision memo for the CFO, the energy procurement lead and the sustainability lead of a hypothetical 250 MW (peak) data center in Southern California. It covers 15 years of contracts, 2027 to 2041.

> Contract prices in this study are illustrative, not market quotes. Market data is public CAISO 2025 day-ahead data. Every number can be reproduced with the scripts in this repository and explored in the [interactive dashboard](https://sayalilamne.com/ppa-risk-engine/).

## 1. The question

How should the data center buy about 1.82 TWh of electricity a year for 15 years while managing **cost**, **volatility** and **clean-energy targets**?

The site pays the hourly SCE load-zone price for every MWh. Contracts are tools to fix part of that price and to buy clean energy.

## 2. Recommendation

**Strategy D: a 371 MW wind VPPA (50% of annual load) plus a 125 MW fixed-price block swap (60% of average load).**

| | A. Market only | D. Recommended | Change |
|---|---|---|---|
| Expected 15-year PV cost | $659M | $883M | +$224M |
| Worst-5% average (CVaR 95) | $1,413M | $912M | **−$501M** |
| Std dev of PV cost | $274M | $15M | −95% |
| Levelized cost | $41.5/MWh | $55.0/MWh | +$13.5 |
| Annual / hourly clean matching | 0% / 0% | 50% / 40% | |

**The trade:** D pays about $224M more in an average future to remove about $501M of downside in the worst futures. Its 15-year cost is nearly locked in: the middle 90% of futures fall between $859M and $905M, compared with $324M to $1,171M for buying from the market.

**If the company has a 24/7 (hourly) clean-energy goal,** choose **D24** instead: 194 MW solar + 297 MW wind VPPAs + a 104 MW swap. It reaches 60% hourly matching (70% annual) for $1,036M expected and $1,090M CVaR 95, about $152M more than D.

### Why not the other strategies?

- **A. Market only** is cheapest on average but has the worst tail: 1 future in 20 costs more than $1,171M. The budget is exposed to any lasting rise in California power prices.
- **B. Solar VPPA (60%)** is the most expensive and the riskiest. Solar earns only 41% of the average price in CAISO, because it produces when every other solar farm does. At a $55 strike against a $16 break-even, it loses money in almost every future (100%) and still leaves night-time prices unhedged.
- **C. Solar + wind (35% each)** reaches 62% hourly matching but costs $1,037M with a $1,464M tail. Its contracts cover only the hours they produce, so most price risk remains.
- **D and D24** add a flat **block swap**, which hedges every hour, including the evening peak that renewables miss. This is what cuts risk by more than 90%.

### Why the optimizer landed on D

The optimizer minimizes expected cost + 0.5 × (CVaR 95 − expected cost) over 1,091 mixes, subject to the clean-energy target and a 120% cap on fixed-price volume. Its [full reasoning](optimizer_explained.md) is published:

- **The binding constraint is the 50% clean target.** Relaxing it to 45% would lower the objective by $25M; raising it to 55% would add $17M. Without any clean target, the best mix is an 80% swap and no PPAs.
- **Solar sits at zero** because at a $55 strike it adds both cost and tail risk: one 5% step of solar adds $35M to the objective.
- **The swap size is a balance.** 50% instead of 60% saves $2M on average but adds $16M to the worst-5% average; 70% adds $33M to it.
- **The closest runner-up** (0% solar, 50% wind, 50% swap) is $7M worse on the objective.

## 3. Most of the premium is the strike price, not the hedge

The assumed strikes ($65 wind, $40 swap) are above what the contracts are worth at 2025 prices: break-even is $39.0/MWh for wind and $39.2/MWh for the swap. When the optimizer is re-run at **market-value strikes**, a similar mix (5% solar, 45% wind, 60% swap) costs only **$9M** more than buying from the market while still cutting CVaR from $1,413M to about $683M.

So the real decision is **what strike to accept**. The hedge structure itself is almost free; an above-market strike is what costs money. This is the interface with the developer-side model (layer 3): the developer's minimum acceptable strike and the buyer's maximum define the negotiation zone.

## 4. What D gives up

- **Low-price futures.** If prices stay 30% below forecast for all 15 years, D costs $891M against $467M for market purchases. In 83% of simulated futures, buying from the market would have been cheaper. A hedge is insurance; most years it "loses".
- **Slight over-hedge.** D fixes the price of 110% of consumption (wind output plus the flat block). In a low-price world it pays a little more, and in a high-price world it saves a little more ($872M at 1.5× prices). Trimming the swap to about 50% would make it closer to neutral.
- **Hourly clean energy.** 50% annual matching is only 40% hourly, because wind output does not follow the load hour by hour. The swap brings no clean MWh.

## 5. What to negotiate

From the sensitivity analysis on D (one input at a time, 15-year PV):

| Term | Effect | Ask |
|---|---|---|
| Wind strike | ±$10/MWh = ±$80M | The biggest lever. Bid against the $39 break-even plus a realistic premium; run a competitive RFP. |
| Swap strike | ±$5/MWh = ±$48M | Get quotes from several counterparties; compare with the forward curve. |
| Discount rate | ±1 point = about $55M | Not negotiable, but state it in the board paper. |
| Wind output | ±10% for all 15 years (a P90-like stress) = ±$21M | Ask for a P90 production guarantee or settle a shaped block instead of pay-as-produced. |
| Negative-price clause | For solar, "suspend" lifts the break-even strike from $16 to $28/MWh | Ask for suspension or a $0 floor on any solar contract. |
| Delivery | Physical delivery saves $17M (D) to $26M (D24) by removing basis on matched hours | Ask for physical delivery to the SCE load zone, or a hub-to-load basis swap. |

## 6. What it would take

Who owns each workstream if the company signs strategy D, and what it depends on. Timelines are typical ranges, not quotes. The dashboard's **Recommendation & delivery** page shows the same plan next to the decision memo and the options.

| Workstream | Owner | What it involves | Time | Dependencies |
|---|---|---|---|---|
| Approve the hedge policy | CFO and board | A risk budget for the expected premium, the hedge ratio and a CVaR limit | 1 to 3 months | This model's results; the board calendar |
| Wind VPPA | Procurement lead, legal | RFP to wind developers; strike benchmarked against the $39 break-even; a "suspend" or $0 floor in negative hours; P90 or shaped-volume terms | 6 to 12 months | Projects able to start delivering by 2027; developer offers |
| Block swap | Treasury | ISDA master agreement and credit support annex; quotes for a 125 MW flat swap at SP15 from several banks | 2 to 4 months | Credit lines and collateral; forward prices |
| Accounting and settlement | Controller | Derivative or hedge-accounting treatment for the VPPA and swap; monthly settlement reconciliation | Before first settlement | Auditor sign-off |
| Clean-energy claims | Sustainability lead | Renewable energy certificates (RECs) delivered and retired in WREGIS; annual and hourly matching reported | From first delivery | REC terms in the contract; metered load and output |
| Monitoring | Energy risk analyst | Re-run the model each quarter with real quotes, forward prices and actual output; track CVaR against the limit | Ongoing | Market data and metering feeds |

**What to watch after signing:** offers against the break-even strike; low-price years, when the hedge pays out (the market is cheaper in 83% of simulated futures, so report the hedge as insurance, not savings); wind output against P50; and the SP15-to-SCE basis (+$2.19/MWh in 2025).

## 7. Risks and limitations

See the [risk register](risk_register.md). The main limitations of the model:

- One reference year (2025) shapes all 15 years. The Monte Carlo varies it (price level, intra-day swings, midday price erosion, basis and output) but does not forecast structural change.
- The driver volatilities are judgment-based, not fitted to a long history. Use the results to rank strategies and understand why, not as precise probabilities.
- Counterparty credit, collateral, project delays, capacity costs and retail charges are out of scope.

## 8. How the answer was built

1. **Data:** CAISO OASIS day-ahead prices at the SP15 hub and SCE load zone (8,760 hours of 2025), ERA5 weather, modeled solar and wind output, a temperature-driven data center load.
2. **Settlement engine:** hourly VPPA, physical PPA and block-swap settlements, with three negative-price rules, rolled into 15-year cash flows, NPV and levelized cost. Checked against a live-formula Excel model to the dollar.
3. **Risk engine:** 2,000 simulated 15-year futures, VaR and CVaR at 95%, hedge value, hedge effectiveness, and risk split into price, volume and basis.
4. **Optimizer:** a grid search of 1,091 mixes of solar, wind and swap, scored on expected cost and CVaR with a clean-energy constraint, with its binding constraints, rejected alternatives and marginal moves reported.
5. **Dashboard:** the same Python engine runs in the browser with Pyodide, so every slider re-settles the portfolio across all 2,000 futures.
6. **Validation:** 89 automated tests, including reconciliation (market-only cost, annual vs hourly cash flows, physical vs virtual), edge cases (zero volume, zero generation), benchmark portfolios, and a regression run that reproduces every published number from the raw data.

See the [decision log](decision_log.md) for why each modeling choice was made.

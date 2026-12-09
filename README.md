# Module 2: Data Center Power Procurement & Risk Engine

A decision engine for a hypothetical **250 MW AI data center in California** that has to choose how to buy electricity over a **15-year horizon**. It compares grid purchases, solar and wind virtual PPAs and a fixed-price hedge on expected cost, downside risk and clean-energy matching, then makes a recommendation a CFO can act on.

**Business question:** how should a 250 MW data center procure electricity over 15 years while managing cost, volatility and clean-energy targets?

This is a **buyer-side** procurement model, kept separate from developer-side project finance.

Built as a portfolio project by Sayali Lamne. It follows the [BYOG Energy Mix Decision Matrix](https://github.com/sayalilamne/energy-market-analysis).

## Status

| Step | Scope | Status |
|---|---|---|
| 1. Spec and data foundation | [Requirements](docs/requirements.md), public hourly data for 2025, assumptions, data quality, market analysis | Done |
| 2. Settlement and finance engine | Hourly VPPA, physical PPA and swap settlement, 15-year cash flows, NPV, break-even strikes, annual and hourly matching, [Excel model](outputs/finance/ppa_financial_model.xlsx) | Done |
| 3. Risk engine and optimizer | Monte Carlo, VaR and CVaR, price, volume, shape and basis risk, physical/virtual switch, cost-versus-risk frontier | In review |
| 4. Interactive dashboard | Seven-page site with Google- and Apple-inspired design and a written recommendation | Planned |

## The strategies

| Strategy | Structure |
|---|---|
| A. Business as usual | 100% market purchases |
| B. Fixed-price solar | Market + solar VPPA |
| C. Diversified | Market + solar VPPA + wind VPPA |
| D. Risk-optimized | Market + VPPAs + fixed-price block swap, chosen by the optimizer with a 50% annual clean-energy target |
| D24. Risk-optimized 24/7 | Same optimizer, also requiring at least 60% hourly clean-energy matching (CFE) |

## Data (all public, reproducible)

| Data | Source |
|---|---|
| Day-ahead LMP at the SP15 hub and the SCE load zone, 2025 | [CAISO OASIS](https://oasis.caiso.com) |
| Hourly weather for the solar and wind sites, 2025 | [Open-Meteo archive](https://open-meteo.com/en/docs/historical-weather-api) (ERA5 reanalysis) |
| Solar model | [pvlib](https://pvlib-python.readthedocs.io), cross-checked against [PVGIS](https://re.jrc.ec.europa.eu/pvg_tools/en/) |

Every input is tagged observed, modeled, estimated or illustrative in the [assumptions register](data/assumptions/assumptions.csv). Contract prices are illustrative inputs, not market quotes.

## Reproduce

```bash
pip install -r requirements.txt
python scripts/fetch_caiso_prices.py --year 2025   # about 20 minutes; CAISO throttles requests
python scripts/fetch_weather.py --year 2025
python scripts/build_dataset.py --year 2025
python scripts/run_risk.py        # Monte Carlo + optimizer; also refreshes step 2 outputs
python -m pytest
```

## Repository layout

```
data/raw/            downloaded files, never edited
data/processed/      hourly_2025.csv (8,760 rows) and quality metrics
data/assumptions/    assumptions register
src/ppa_engine/      Python package: prices, profiles, market analysis, quality checks, charts
scripts/             fetch and build commands
outputs/             market summary, finance results, Excel model and charts
docs/                requirements, methodology, data-quality report
tests/               pytest suite
```

## Documents

- [Requirements (PRD)](docs/requirements.md)
- [Methodology](docs/methodology.md)
- [Data-quality report](docs/data_quality_report.md)

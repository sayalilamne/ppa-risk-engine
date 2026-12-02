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

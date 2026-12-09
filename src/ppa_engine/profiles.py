"""Hourly generation and load profiles for the representative year.

Every profile is returned per unit of size:
  solar_mw_per_mw   AC output of 1 MW-ac single-axis tracking PV
  wind_mw_per_mw    net output of 1 MW of wind capacity
so contracts can be scaled to any size later.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import pvlib

from .timeindex import model_hours


def _weather(path: Path, year: int) -> pd.DataFrame:
    h = json.loads(path.read_text())["hourly"]
    df = pd.DataFrame(h)
    # Open-Meteo stamps each value at the END of the hour it averages.
    end = pd.to_datetime(df.pop("time"), utc=True)
    df.index = pd.DatetimeIndex(end - pd.Timedelta(hours=1), name="hour_utc")
    return df.reindex(model_hours(year))


# ---------------------------------------------------------------- solar
@dataclass(frozen=True)
class SolarDesign:
    latitude: float = 35.00
    longitude: float = -117.90
    dc_ac_ratio: float = 1.30      # typical utility-scale inverter loading ratio
    gcr: float = 0.35              # ground coverage ratio of tracker rows
    max_angle: float = 60.0        # tracker rotation limit, degrees
    system_losses: float = 0.14    # soiling, wiring, mismatch, availability (PVWatts default)
    gamma_pdc: float = -0.0035     # module power temperature coefficient, 1/degC


def solar_profile(weather_path: Path, year: int, d: SolarDesign = SolarDesign()) -> pd.Series:
    w = _weather(weather_path, year)
    # Solar position at the middle of each hour, matching hourly-average irradiance.
    times = w.index + pd.Timedelta(minutes=30)
    loc = pvlib.location.Location(d.latitude, d.longitude)
    sun = loc.get_solarposition(times)

    track = pvlib.tracking.singleaxis(
        sun["apparent_zenith"], sun["azimuth"], axis_azimuth=180,
        max_angle=d.max_angle, backtrack=True, gcr=d.gcr,
    )
    poa = pvlib.irradiance.get_total_irradiance(
        surface_tilt=track["surface_tilt"].fillna(0),
        surface_azimuth=track["surface_azimuth"].fillna(180),
        solar_zenith=sun["apparent_zenith"], solar_azimuth=sun["azimuth"],
        dni=w["direct_normal_irradiance"].values, ghi=w["shortwave_radiation"].values,
        dhi=w["diffuse_radiation"].values, model="isotropic",
    )
    poa_global = poa["poa_global"].fillna(0).clip(lower=0).values
    cell_t = pvlib.temperature.faiman(poa_global, w["temperature_2m"].values, w["wind_speed_10m"].values)

    pdc0 = d.dc_ac_ratio  # MW-dc per MW-ac
    pdc = pvlib.pvsystem.pvwatts_dc(poa_global, cell_t, pdc0, d.gamma_pdc) * (1 - d.system_losses)
    pac = pvlib.inverter.pvwatts(pdc, pdc0=1.0 / 0.96, eta_inv_nom=0.96)  # 1 MW-ac clip
    s = pd.Series(np.clip(np.nan_to_num(pac), 0, 1.0), index=w.index, name="solar_mw_per_mw")
    return s


# ---------------------------------------------------------------- wind
@dataclass(frozen=True)
class WindDesign:
    cut_in: float = 3.0            # m/s
    rated: float = 12.0            # m/s
    cut_out: float = 25.0          # m/s
    losses: float = 0.15           # wake, availability, electrical
    target_net_cf: float = 0.28    # calibration target, see docs/methodology


def power_curve(v: np.ndarray, d: WindDesign = WindDesign()) -> np.ndarray:
    """Generic normalized turbine curve: cubic from cut-in to rated, flat to cut-out."""
    v = np.asarray(v, float)
    ramp = (v**3 - d.cut_in**3) / (d.rated**3 - d.cut_in**3)
    out = np.where((v >= d.cut_in) & (v < d.rated), ramp, 0.0)
    return np.where((v >= d.rated) & (v < d.cut_out), 1.0, out)


def calibrate_speed_factor(v: np.ndarray, d: WindDesign = WindDesign()) -> float:
    """Find the wind-speed multiplier that makes net CF hit the target.

    ERA5 is a ~30 km grid and smooths the Tehachapi Pass, so raw speeds understate
    the resource. Scaling speeds (not output) keeps the hourly shape physical.
    """
    lo, hi = 0.8, 2.0
    for _ in range(60):
        mid = (lo + hi) / 2
        cf = power_curve(v * mid, d).mean() * (1 - d.losses)
        lo, hi = (mid, hi) if cf < d.target_net_cf else (lo, mid)
    return (lo + hi) / 2


def wind_profile(weather_path: Path, year: int, d: WindDesign = WindDesign()) -> tuple[pd.Series, dict]:
    w = _weather(weather_path, year)
    v = w["wind_speed_100m"].values
    k = calibrate_speed_factor(v, d)
    out = power_curve(v * k, d) * (1 - d.losses)
    info = {
        "raw_net_cf": float(power_curve(v, d).mean() * (1 - d.losses)),
        "speed_scale_factor": float(k),
        "calibrated_net_cf": float(out.mean()),
        "mean_speed_100m_raw_ms": float(np.mean(v)),
    }
    return pd.Series(out, index=w.index, name="wind_mw_per_mw"), info


# ---------------------------------------------------------------- load
@dataclass(frozen=True)
class LoadDesign:
    peak_mw: float = 250.0         # facility peak demand (the "250 MW")
    it_share_of_peak: float = 0.78 # IT load as a share of facility peak
    pue_base: float = 1.12         # power usage effectiveness in cool weather
    pue_per_degc: float = 0.010    # extra cooling per degC above the threshold
    pue_threshold_c: float = 18.0
    it_daily_swing: float = 0.03   # +/- swing in IT load across the day (inference traffic)


def load_profile(weather_path: Path, year: int, d: LoadDesign = LoadDesign()) -> pd.Series:
    """Facility load = IT load x PUE(temperature), scaled so the annual max = peak_mw.

    AI training clusters run near-flat; inference adds a mild daytime bump.
    Cooling (PUE) rises on hot afternoons, which is what sets the annual peak.
    """
    w = _weather(weather_path, year)
    local_hour = w.index.tz_convert("America/Los_Angeles").hour
    it = d.it_share_of_peak * (1 + d.it_daily_swing * np.sin((local_hour - 9) / 24 * 2 * np.pi))
    pue = d.pue_base + d.pue_per_degc * np.clip(w["temperature_2m"].values - d.pue_threshold_c, 0, None)
    raw = it * pue
    mw = raw / raw.max() * d.peak_mw
    return pd.Series(mw, index=w.index, name="load_mw")

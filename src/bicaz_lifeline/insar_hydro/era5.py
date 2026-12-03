"""ERA5-Land daily precipitation and soil moisture retrieval & S1 temporal alignment."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pandas as pd
import requests

ERA5Source = Literal["open_meteo", "cds"]

OPEN_METEO_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"

# Representative locations spanning the full DN15 corridor (Toplița -> Bicaz -> Piatra Neamț)
DN15_CORRIDOR_POINTS: tuple[tuple[str, float, float], ...] = (
    ("Toplita_West", 46.952, 25.365),
    ("Borsec_Tulghes", 46.965, 25.630),
    ("Poiana_Largului", 47.108, 25.967),
    ("Hangu_Buhalnita", 47.025, 26.035),
    ("Bicaz_Dam", 46.942, 26.098),
    ("Piatra_Neamt_East", 46.928, 26.330),
)
BICAZ_CORRIDOR_POINTS: tuple[tuple[str, float, float], ...] = DN15_CORRIDOR_POINTS


def _points_for_bbox(
    bbox_wgs84: tuple[float, float, float, float],
) -> list[tuple[str, float, float]]:
    west, south, east, north = bbox_wgs84
    inside = [
        pt for pt in DN15_CORRIDOR_POINTS if south <= pt[1] <= north and west <= pt[2] <= east
    ]
    if inside:
        return inside
    c_lat = 0.5 * (south + north)
    c_lon = 0.5 * (west + east)
    return [("AOI_Center", c_lat, c_lon)]


def fetch_era5_land_openmeteo(
    bbox_wgs84: tuple[float, float, float, float],
    start_date: str = "2020-01-01",
    end_date: str = "2025-12-31",
    output_dir: Path | str = "data/raw/era5",
    points: Sequence[tuple[str, float, float]] | None = None,
    timeout_s: int = 45,
) -> Path:
    """Download ERA5-Land daily precip & soil moisture via Open-Meteo Historical Weather API."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    station_list = list(points) if points is not None else _points_for_bbox(bbox_wgs84)

    station_frames: list[pd.DataFrame] = []
    for name, lat, lon in station_list:
        params = {
            "latitude": round(float(lat), 4),
            "longitude": round(float(lon), 4),
            "start_date": start_date,
            "end_date": end_date,
            "daily": ["precipitation_sum"],
            "hourly": [
                "soil_moisture_0_to_7cm",
                "soil_moisture_7_to_28cm",
                "soil_moisture_28_to_100cm",
            ],
            "models": "era5_seamless",
            "timezone": "UTC",
        }
        resp = requests.get(OPEN_METEO_ARCHIVE_URL, params=params, timeout=timeout_s)
        resp.raise_for_status()
        payload = resp.json()

        daily_raw = payload.get("daily", {})
        hourly_raw = payload.get("hourly", {})
        if not daily_raw.get("time"):
            raise ValueError(f"Open-Meteo returned empty daily ERA5-Land data for {name}")

        daily_df = pd.DataFrame(
            {
                "date": pd.to_datetime(daily_raw["time"]),
                "precip_mm": pd.to_numeric(daily_raw["precipitation_sum"], errors="coerce"),
            }
        )

        if hourly_raw.get("time"):
            hourly_df = pd.DataFrame(
                {
                    "date": pd.to_datetime(hourly_raw["time"]).normalize(),
                    "soil_moisture_l1": pd.to_numeric(
                        hourly_raw.get("soil_moisture_0_to_7cm"), errors="coerce"
                    ),
                    "soil_moisture_l2": pd.to_numeric(
                        hourly_raw.get("soil_moisture_7_to_28cm"), errors="coerce"
                    ),
                    "soil_moisture_l3": pd.to_numeric(
                        hourly_raw.get("soil_moisture_28_to_100cm"), errors="coerce"
                    ),
                }
            )
            sm_daily = hourly_df.groupby("date", as_index=False).mean(numeric_only=True)
            daily_df = daily_df.merge(sm_daily, on="date", how="left")

        daily_df["station"] = name
        daily_df["grid_lat"] = payload.get("latitude", lat)
        daily_df["grid_lon"] = payload.get("longitude", lon)
        station_frames.append(daily_df)

    all_stations = pd.concat(station_frames, ignore_index=True)
    stations_path = out_dir / f"bicaz_era5_land_stations_{start_date[:4]}_{end_date[:4]}.csv"
    all_stations.to_csv(stations_path, index=False)

    corridor_mean = (
        all_stations.groupby("date", as_index=False)[
            ["precip_mm", "soil_moisture_l1", "soil_moisture_l2", "soil_moisture_l3"]
        ]
        .mean()
        .sort_values("date")
    )
    corridor_mean["date"] = corridor_mean["date"].dt.strftime("%Y-%m-%d")

    out_path = out_dir / f"bicaz_era5_land_{start_date[:4]}_{end_date[:4]}.csv"
    corridor_mean.to_csv(out_path, index=False)
    return out_path


def fetch_era5_land_cds(
    bbox_wgs84: tuple[float, float, float, float],
    start_date: str = "2020-01-01",
    end_date: str = "2025-12-31",
    output_dir: Path | str = "data/raw/era5",
) -> Path:
    """Download ERA5-Land NetCDF via Copernicus Climate Data Store (requires ``cdsapi``)."""
    try:
        import cdsapi
    except ImportError as exc:
        raise RuntimeError(
            "cdsapi is not installed. Install .[insar] or use source='open_meteo'."
        ) from exc

    west, south, east, north = bbox_wgs84
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"era5_land_cds_{start_date[:4]}_{end_date[:4]}.nc"

    years = [str(y) for y in range(int(start_date[:4]), int(end_date[:4]) + 1)]
    client = cdsapi.Client()
    client.retrieve(
        "reanalysis-era5-land",
        {
            "variable": [
                "total_precipitation",
                "volumetric_soil_water_layer_1",
                "volumetric_soil_water_layer_2",
            ],
            "year": years,
            "month": [f"{m:02d}" for m in range(1, 13)],
            "day": [f"{d:02d}" for d in range(1, 32)],
            "time": ["00:00", "06:00", "12:00", "18:00"],
            "area": [north, west, south, east],
            "data_format": "netcdf",
        },
        str(target),
    )
    return target


def fetch_era5_land_daily(
    bbox_wgs84: tuple[float, float, float, float],
    start_date: str = "2020-01-01",
    end_date: str = "2025-12-31",
    output_dir: Path | str = "data/raw/era5",
    source: ERA5Source = "open_meteo",
) -> Path:
    """Download ERA5-Land daily precipitation and soil moisture using the chosen backend."""
    if source == "open_meteo":
        return fetch_era5_land_openmeteo(bbox_wgs84, start_date, end_date, output_dir)
    if source == "cds":
        return fetch_era5_land_cds(bbox_wgs84, start_date, end_date, output_dir)
    raise ValueError(f"Unsupported ERA5 source '{source}'. Expected 'open_meteo' or 'cds'.")


def load_era5_series(path: Path | str) -> pd.DataFrame:
    """Load daily ERA5-Land precipitation (mm/day) and volumetric soil moisture series."""
    src = Path(path)
    if not src.exists():
        raise FileNotFoundError(f"ERA5-Land file not found: {src}")

    lower = src.name.lower()
    if lower.endswith(".parquet"):
        df = pd.read_parquet(src)
    elif lower.endswith((".nc", ".nc4")):
        try:
            import xarray as xr
        except ImportError as exc:
            raise ImportError("xarray is required to load ERA5 NetCDF files.") from exc
        ds = xr.open_dataset(src)
        spatial_dims = [d for d in ds.dims if d in ("latitude", "longitude", "lat", "lon")]
        if spatial_dims:
            ds = ds.mean(dim=spatial_dims)
        df = ds.to_dataframe().reset_index()
    else:
        df = pd.read_csv(src)

    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"])
        df = df.set_index("date")
    elif "time" in df.columns:
        df["date"] = pd.to_datetime(df["time"]).dt.normalize()
        df = df.set_index("date")
    elif not isinstance(df.index, pd.DatetimeIndex):
        df.index = pd.to_datetime(df.index)
        df.index.name = "date"

    df = df.sort_index()
    df.index.name = "date"

    # Standardize CDS variable aliases if needed
    rename_map = {
        "tp": "precip_mm",
        "total_precipitation": "precip_mm",
        "precipitation_sum": "precip_mm",
        "swvl1": "soil_moisture_l1",
        "volumetric_soil_water_layer_1": "soil_moisture_l1",
        "swvl2": "soil_moisture_l2",
        "volumetric_soil_water_layer_2": "soil_moisture_l2",
        "swvl3": "soil_moisture_l3",
    }
    df = df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns})
    for col in ("precip_mm", "soil_moisture_l1", "soil_moisture_l2", "soil_moisture_l3"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def align_rainfall_to_revisits(
    era5_daily: pd.DataFrame,
    s1_timestamps: pd.DatetimeIndex,
    windows_days: Sequence[int] = (7, 14, 30, 60, 90),
) -> pd.DataFrame:
    """Compute causal antecedent cumulative rainfall & soil moisture at Sentinel-1 dates."""
    if era5_daily.empty:
        raise ValueError("era5_daily is empty.")

    s1_idx = pd.DatetimeIndex(s1_timestamps, name="date").sort_values()
    s1_norm = s1_idx.normalize()

    daily = era5_daily.copy()
    daily.index = pd.DatetimeIndex(daily.index).normalize()
    full_cal = pd.date_range(daily.index.min(), daily.index.max(), freq="D", name="date")
    daily = daily.reindex(full_cal)

    daily["precip_mm"] = daily["precip_mm"].fillna(0.0)
    for sm_col in ("soil_moisture_l1", "soil_moisture_l2", "soil_moisture_l3"):
        if sm_col in daily.columns:
            daily[sm_col] = daily[sm_col].interpolate(method="linear", limit_direction="both")

    features = pd.DataFrame(index=daily.index)
    features["precip_mm"] = daily["precip_mm"]
    if "soil_moisture_l1" in daily.columns:
        features["soil_moisture_l1"] = daily["soil_moisture_l1"]
        features["sm_l1_anom"] = daily["soil_moisture_l1"] - daily["soil_moisture_l1"].mean()
    if "soil_moisture_l2" in daily.columns:
        features["soil_moisture_l2"] = daily["soil_moisture_l2"]

    for w in windows_days:
        w_int = int(w)
        features[f"rain_cum_{w_int}d"] = daily["precip_mm"].rolling(
            window=w_int, min_periods=1
        ).sum()
        if "soil_moisture_l1" in daily.columns:
            features[f"sm_l1_mean_{w_int}d"] = daily["soil_moisture_l1"].rolling(
                window=w_int, min_periods=1
            ).mean()
        if "soil_moisture_l2" in daily.columns:
            features[f"sm_l2_mean_{w_int}d"] = daily["soil_moisture_l2"].rolling(
                window=w_int, min_periods=1
            ).mean()

    aligned = features.reindex(s1_norm, method="ffill").copy()
    aligned.index = s1_idx

    # Exact inter-acquisition rainfall since previous Sentinel-1 pass
    inter_rain = np.zeros(len(s1_norm), dtype=float)
    for i, cur_dt in enumerate(s1_norm):
        if i == 0:
            val = daily.loc[cur_dt, "precip_mm"] if cur_dt in daily.index else 0.0
            inter_rain[i] = float(val)
        else:
            prev_dt = s1_norm[i - 1]
            mask = (daily.index > prev_dt) & (daily.index <= cur_dt)
            inter_rain[i] = float(daily.loc[mask, "precip_mm"].sum())
    aligned["rain_since_prev_s1"] = inter_rain
    return aligned


def summarize_era5_hydrology(era5_daily: pd.DataFrame) -> dict[str, Any]:
    """Compute annual precipitation, extreme 30-day episodes, and soil moisture stats."""
    df = era5_daily.sort_index().copy()
    annual = df["precip_mm"].groupby(df.index.year).sum().to_dict()
    annual_rounded = {int(k): round(float(v), 1) for k, v in annual.items()}

    max_day_idx = df["precip_mm"].idxmax()
    rain_30 = df["precip_mm"].rolling(30, min_periods=1).sum()

    # Select top 5 non-overlapping 30-day cumulative rainfall peaks (>= 30 days apart)
    episodes: list[dict[str, Any]] = []
    candidates = rain_30.sort_values(ascending=False)
    for dt, val in candidates.items():
        if any(abs((dt - pd.Timestamp(ep["end_date"])).days) < 30 for ep in episodes):
            continue
        sm_val = (
            float(df.loc[dt, "soil_moisture_l1"]) if "soil_moisture_l1" in df.columns else np.nan
        )
        episodes.append(
            {
                "end_date": dt.strftime("%Y-%m-%d"),
                "rain_30d_mm": round(float(val), 1),
                "soil_moisture_l1": round(sm_val, 3) if np.isfinite(sm_val) else None,
            }
        )
        if len(episodes) >= 5:
            break

    sm_l1 = df["soil_moisture_l1"] if "soil_moisture_l1" in df.columns else None
    max_sm_idx = sm_l1.idxmax() if sm_l1 is not None and sm_l1.notna().any() else None

    return {
        "start_date": df.index.min().strftime("%Y-%m-%d"),
        "end_date": df.index.max().strftime("%Y-%m-%d"),
        "n_days": int(len(df)),
        "annual_precip_mm": annual_rounded,
        "mean_annual_precip_mm": round(float(np.mean(list(annual.values()))), 1),
        "max_daily_precip_mm": round(float(df["precip_mm"].max()), 1),
        "max_daily_precip_date": max_day_idx.strftime("%Y-%m-%d"),
        "mean_soil_moisture_l1": round(float(sm_l1.mean()), 3) if sm_l1 is not None else None,
        "max_soil_moisture_l1": round(float(sm_l1.max()), 3) if sm_l1 is not None else None,
        "max_soil_moisture_l1_date": max_sm_idx.strftime("%Y-%m-%d") if max_sm_idx else None,
        "top_wet_30d_episodes": episodes,
    }


def load_era5_station_series(
    stations_csv: Path | str,
) -> dict[str, tuple[float, float, pd.DataFrame]]:
    """Load per-station daily ERA5-Land time series keyed by station name."""
    src = Path(stations_csv)
    if not src.exists():
        return {}
    df = pd.read_csv(src)
    if df.empty or "station" not in df.columns or "date" not in df.columns:
        return {}
    df["date"] = pd.to_datetime(df["date"])

    station_map: dict[str, tuple[float, float, pd.DataFrame]] = {}
    val_cols = [
        c
        for c in ("precip_mm", "soil_moisture_l1", "soil_moisture_l2", "soil_moisture_l3")
        if c in df.columns
    ]
    for name, grp in df.groupby("station", sort=True):
        sub = grp.sort_values("date").set_index("date")[val_cols].copy()
        sub.index.name = "date"
        for col in val_cols:
            sub[col] = pd.to_numeric(sub[col], errors="coerce")
        lat = float(pd.to_numeric(grp["grid_lat"], errors="coerce").dropna().iloc[0])
        lon = float(pd.to_numeric(grp["grid_lon"], errors="coerce").dropna().iloc[0])
        station_map[str(name)] = (lat, lon, sub)
    return station_map


def select_nearest_station_hydro(
    slope_meta: pd.DataFrame,
    station_map: dict[str, tuple[float, float, pd.DataFrame]],
    s1_timestamps: pd.DatetimeIndex,
    windows_days: Sequence[int] = (7, 14, 30, 60, 90),
) -> dict[str, pd.DataFrame]:
    """Align each ERA5-Land station to S1 revisits and match each slope_id to its nearest one."""
    if not station_map or slope_meta.empty:
        return {}

    aligned_by_station = {
        name: align_rainfall_to_revisits(daily_df, s1_timestamps, windows_days=windows_days)
        for name, (_, _, daily_df) in station_map.items()
    }
    cos_lat = float(np.cos(np.radians(47.0)))

    out: dict[str, pd.DataFrame] = {}
    for _, row in slope_meta.iterrows():
        sid = str(row["slope_id"])
        lon = float(row["centroid_lon"])
        lat = float(row["centroid_lat"])
        best_station = min(
            station_map.keys(),
            key=lambda st: float(
                np.hypot((lon - station_map[st][1]) * cos_lat, lat - station_map[st][0])
            ),
        )
        out[sid] = aligned_by_station[best_station]
    return out

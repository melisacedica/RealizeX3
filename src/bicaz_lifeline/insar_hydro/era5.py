"""ERA5-Land daily precipitation and soil moisture retrieval & S1 temporal alignment."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pandas as pd


def fetch_era5_land_daily(
    bbox_wgs84: tuple[float, float, float, float],
    start_date: str = "2020-01-01",
    end_date: str = "2025-12-31",
    output_dir: Path | str = "data/raw/era5",
) -> Path:
    """Download ERA5-Land daily precipitation and soil moisture via CDS API."""
    raise NotImplementedError("TODO (Person 1): Implement ERA5-Land CDS retrieval.")


def load_era5_series(path: Path | str) -> pd.DataFrame:
    """Load daily ERA5-Land precipitation (mm/day) and volumetric soil moisture series."""
    raise NotImplementedError("TODO (Person 1): Implement ERA5-Land NetCDF/Parquet loader.")


def align_rainfall_to_revisits(
    era5_daily: pd.DataFrame,
    s1_timestamps: pd.DatetimeIndex,
    windows_days: Sequence[int] = (7, 14, 30, 60, 90),
) -> pd.DataFrame:
    """Compute antecedent cumulative rainfall & mean soil moisture aligned to Sentinel-1 dates."""
    raise NotImplementedError(
        "TODO (Person 1): Align cumulative ERA5-Land windows to Sentinel-1 revisit timestamps."
    )

"""Sentinel-1 EGMS Level 2B (LOS) & Level 3 (Vertical / East-West) ingestion and QA filtering."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import pandas as pd

EGMSProduct = Literal["L2B_LOS", "L3_VERTICAL", "L3_EAST_WEST"]


@dataclass(frozen=True)
class EGMSQualityConfig:
    """Quality-filtering thresholds for EGMS persistent/distributed scatterers."""

    min_coherence: float = 0.70
    min_valid_epochs: int = 100
    max_rmse_mm: float = 5.0
    start_date: str = "2020-01-01"
    end_date: str = "2025-12-31"


def load_egms_points(
    path: Path | str,
    product: EGMSProduct = "L2B_LOS",
    bbox_wgs84: tuple[float, float, float, float] | None = None,
) -> pd.DataFrame:
    """Load EGMS displacement CSV/Parquet/GeoPackage and clip to the Bicaz AOI."""
    raise NotImplementedError("TODO (Person 1): Implement EGMS L2B/L3 loader and AOI clip.")


def quality_filter_egms(
    df: pd.DataFrame,
    qa: EGMSQualityConfig | None = None,
) -> pd.DataFrame:
    """Filter EGMS scatterers by coherence, RMSE, epoch completeness, and 2020-2025 span."""
    raise NotImplementedError("TODO (Person 1): Implement EGMS quality-filtering pipeline.")

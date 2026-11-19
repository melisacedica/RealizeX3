"""Slope-unit temporal aggregation and Hazard Models B, C, and D.

- Model B: Mean InSAR velocity per ``slope_id``
- Model C: Piecewise-linear velocity change-points & seasonal regression
- Model D: Lagged rainfall correlation & Wavelet Transform Coherence (WTC / XWT)
"""

from __future__ import annotations

import pandas as pd


def aggregate_by_slope_unit(
    egms_points: pd.DataFrame,
    slope_units: pd.DataFrame,
) -> pd.DataFrame:
    """Spatially join EGMS scatterers to Person 2's ``slope_id`` polygons and aggregate signals."""
    raise NotImplementedError("TODO (Person 1): Aggregate EGMS time series per slope_id.")


def compute_model_b_velocity(slope_ts: pd.DataFrame) -> pd.DataFrame:
    """Model B: Estimate mean displacement velocity and normalized hazard score ``H_B``."""
    raise NotImplementedError("TODO (Person 1): Implement Model B (mean velocity).")


def compute_model_c_changepoints(slope_ts: pd.DataFrame) -> pd.DataFrame:
    """Model C: Piecewise-linear velocity change-points & seasonal regression -> ``H_C``."""
    raise NotImplementedError(
        "TODO (Person 1): Implement Model C (piecewise-linear change-points + seasonal fit)."
    )


def compute_model_d_hydro_wtc(
    slope_ts: pd.DataFrame,
    aligned_hydro: pd.DataFrame,
    max_lag_days: int = 90,
) -> pd.DataFrame:
    """Model D: Lagged rainfall correlation & Wavelet Transform Coherence (WTC) -> ``H_D``."""
    raise NotImplementedError(
        "TODO (Person 1): Implement Model D (lagged correlation + WTC/XWT)."
    )

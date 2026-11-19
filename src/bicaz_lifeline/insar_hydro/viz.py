"""Visualizations for Person 1 (EGMS point map & dual-axis displacement vs. rainfall plots)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd


def plot_egms_point_map(
    egms_points: pd.DataFrame,
    output_path: Path | str,
) -> Path:
    """Render EGMS spatial coverage and velocity map around Bicaz Lake & DN15."""
    raise NotImplementedError("TODO (Person 1): Implement Week 1 EGMS point map.")


def plot_dual_axis_displacement_rainfall(
    displacement_ts: pd.DataFrame,
    rainfall_ts: pd.DataFrame,
    title: str,
    output_path: Path | str,
) -> Path:
    """Render a dual-axis plot of InSAR cumulative displacement (mm) vs. ERA5 rainfall (mm)."""
    raise NotImplementedError(
        "TODO (Person 1): Implement dual-axis displacement vs. rainfall plot."
    )

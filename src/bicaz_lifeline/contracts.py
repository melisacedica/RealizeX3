"""Shared interface contracts (`slope_id` and `edge_id`) across Persons 1, 2, and 3.

See ``docs/INTERFACES.md`` for full human-readable documentation.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pandas as pd

from bicaz_lifeline.config import ProjectPaths

# Canonical primary / foreign join keys
SLOPE_ID_COL: Final[str] = "slope_id"
EDGE_ID_COL: Final[str] = "edge_id"

# Hazard score columns produced for Models A–D
MODEL_HAZARD_COLS: Final[tuple[str, ...]] = ("H_A", "H_B", "H_C", "H_D")

# Explicit exposure uncertainty categories defined by Person 2
UNCERTAINTY_CATEGORIES: Final[frozenset[str]] = frozenset(
    {"direct", "probable", "indirect_or_uncertain"}
)

# Minimum required columns per shared handoff artifact
REQUIRED_SLOPE_UNITS_COLS: Final[frozenset[str]] = frozenset({SLOPE_ID_COL, "H_A", "geometry"})
REQUIRED_SLOPE_HAZARDS_COLS: Final[frozenset[str]] = frozenset(
    {SLOPE_ID_COL, "n_egms_points", *MODEL_HAZARD_COLS}
)
REQUIRED_ROAD_EDGES_COLS: Final[frozenset[str]] = frozenset(
    {EDGE_ID_COL, "u", "v", "length_m", "travel_time_s", "geometry"}
)
REQUIRED_SLOPE_EDGE_LINKS_COLS: Final[frozenset[str]] = frozenset(
    {SLOPE_ID_COL, EDGE_ID_COL, "uncertainty_category"}
)
REQUIRED_LII_RANKINGS_COLS: Final[frozenset[str]] = frozenset(
    {EDGE_ID_COL, "lii", "risk_A", "risk_B", "risk_C", "risk_D"}
)


@dataclass(frozen=True)
class SharedArtifacts:
    """Canonical file paths inside ``data/shared/`` for cross-team handoffs."""

    shared_dir: Path = ProjectPaths().shared

    @property
    def slope_units(self) -> Path:
        """Person 2 -> Person 1: Hillslope polygons (slope_id) + Model A baseline."""
        return self.shared_dir / "slope_units.gpkg"

    @property
    def slope_hazards(self) -> Path:
        """Person 1 -> Person 3: Per-slope hazard scores (H_A to H_D)."""
        return self.shared_dir / "slope_hazards.parquet"

    @property
    def road_edges(self) -> Path:
        """Person 3 -> Person 2: Directed travel-time-weighted road edges (edge_id)."""
        return self.shared_dir / "road_edges.gpkg"

    @property
    def slope_edge_links(self) -> Path:
        """Person 2 -> Person 3: Downslope exposure links (slope_id -> edge_id)."""
        return self.shared_dir / "slope_edge_links.parquet"

    @property
    def lii_rankings(self) -> Path:
        """Person 3 output: Lifeline Isolation Index & Models A-D road criticality ranking."""
        return self.shared_dir / "lii_rankings.parquet"


class ContractValidationError(ValueError):
    """Raised when a cross-team handoff table violates its interface schema."""


def _check_required_columns(df: pd.DataFrame, required: frozenset[str], name: str) -> None:
    missing = sorted(required - set(df.columns))
    if missing:
        raise ContractValidationError(f"{name} missing required columns: {missing}")


def _check_unique_key(df: pd.DataFrame, key: str, name: str) -> None:
    if df[key].isna().any():
        raise ContractValidationError(f"{name} contains null values in key column '{key}'")
    if df[key].duplicated().any():
        raise ContractValidationError(f"{name} contains duplicate values in key column '{key}'")


def validate_slope_hazards(df: pd.DataFrame, allow_null_ha: bool = True) -> None:
    """Validate Person 1 -> Person 3 slope hazard table (`slope_hazards.parquet`)."""
    _check_required_columns(df, REQUIRED_SLOPE_HAZARDS_COLS, "slope_hazards")
    _check_unique_key(df, SLOPE_ID_COL, "slope_hazards")

    for col in MODEL_HAZARD_COLS:
        series = df[col].dropna() if (col == "H_A" and allow_null_ha) else df[col]
        if series.isna().any():
            raise ContractValidationError(f"slope_hazards column '{col}' contains null values")
        if ((series < 0.0) | (series > 1.0)).any():
            raise ContractValidationError(
                f"slope_hazards column '{col}' must be normalized to [0, 1]"
            )


def validate_slope_edge_links(df: pd.DataFrame) -> None:
    """Validate Person 2 -> Person 3 exposure links (`slope_edge_links.parquet`)."""
    _check_required_columns(df, REQUIRED_SLOPE_EDGE_LINKS_COLS, "slope_edge_links")
    if df[SLOPE_ID_COL].isna().any() or df[EDGE_ID_COL].isna().any():
        raise ContractValidationError("slope_edge_links contains null slope_id or edge_id")

    invalid_cats = set(df["uncertainty_category"].dropna().unique()) - UNCERTAINTY_CATEGORIES
    if invalid_cats or df["uncertainty_category"].isna().any():
        raise ContractValidationError(
            f"Invalid uncertainty_category values: {sorted(invalid_cats)}. "
            f"Allowed: {sorted(UNCERTAINTY_CATEGORIES)}"
        )


def validate_lii_rankings(df: pd.DataFrame) -> None:
    """Validate Person 3 final criticality rankings (`lii_rankings.parquet`)."""
    _check_required_columns(df, REQUIRED_LII_RANKINGS_COLS, "lii_rankings")
    _check_unique_key(df, EDGE_ID_COL, "lii_rankings")
    if (df["lii"] < 0.0).any():
        raise ContractValidationError("lii_rankings column 'lii' must be non-negative")

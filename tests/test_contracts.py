"""Tests for configuration loading and shared cross-team interface contracts."""

from __future__ import annotations

import pandas as pd
import pytest

from bicaz_lifeline.config import ProjectPaths, load_config
from bicaz_lifeline.contracts import (
    ContractValidationError,
    SharedArtifacts,
    validate_lii_rankings,
    validate_slope_edge_links,
    validate_slope_hazards,
)


def test_load_study_area_config() -> None:
    cfg = load_config()
    assert cfg["project"]["name"] == "bicaz-lifeline"
    assert len(cfg["spatial"]["aoi_bbox_wgs84"]) == 4
    assert cfg["temporal"]["start_date"] == "2020-01-01"
    assert cfg["temporal"]["end_date"] == "2025-12-31"


def test_shared_artifact_paths() -> None:
    paths = ProjectPaths()
    artifacts = SharedArtifacts(paths.shared)
    assert artifacts.slope_units.name == "slope_units.gpkg"
    assert artifacts.slope_hazards.name == "slope_hazards.parquet"
    assert artifacts.road_edges.name == "road_edges.gpkg"
    assert artifacts.slope_edge_links.name == "slope_edge_links.parquet"
    assert artifacts.lii_rankings.name == "lii_rankings.parquet"


def test_validate_slope_hazards_valid() -> None:
    df = pd.DataFrame(
        {
            "slope_id": ["SU_0001", "SU_0002"],
            "n_egms_points": [24, 11],
            "H_A": [0.75, None],
            "H_B": [0.40, 0.85],
            "H_C": [0.55, 0.90],
            "H_D": [0.62, 0.94],
        }
    )
    validate_slope_hazards(df, allow_null_ha=True)


def test_validate_slope_hazards_rejects_out_of_range() -> None:
    df = pd.DataFrame(
        {
            "slope_id": ["SU_0001"],
            "n_egms_points": [12],
            "H_A": [0.5],
            "H_B": [1.5],
            "H_C": [0.3],
            "H_D": [0.4],
        }
    )
    with pytest.raises(ContractValidationError, match="normalized"):
        validate_slope_hazards(df)


def test_validate_slope_edge_links_valid_and_invalid() -> None:
    good = pd.DataFrame(
        {
            "slope_id": ["SU_0001", "SU_0002"],
            "edge_id": ["E_001", "E_001"],
            "uncertainty_category": ["direct", "probable"],
        }
    )
    validate_slope_edge_links(good)

    bad = pd.DataFrame(
        {
            "slope_id": ["SU_0001"],
            "edge_id": ["E_001"],
            "uncertainty_category": ["maybe_ish"],
        }
    )
    with pytest.raises(ContractValidationError, match="Invalid uncertainty_category"):
        validate_slope_edge_links(bad)


def test_validate_lii_rankings_valid_and_invalid() -> None:
    good = pd.DataFrame(
        {
            "edge_id": ["E_001", "E_002"],
            "lii": [0.82, 0.15],
            "risk_A": [0.50, 0.10],
            "risk_B": [0.40, 0.12],
            "risk_C": [0.60, 0.11],
            "risk_D": [0.78, 0.09],
        }
    )
    validate_lii_rankings(good)

    bad = good.copy()
    bad.loc[0, "lii"] = -0.1
    with pytest.raises(ContractValidationError, match="non-negative"):
        validate_lii_rankings(bad)

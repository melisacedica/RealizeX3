"""Adapt Person 2's geometric crosswalk without inventing model hazard scores."""

from __future__ import annotations

from numbers import Integral

import geopandas as gpd
import numpy as np
import pandas as pd

from bicaz_lifeline.contracts import UNCERTAINTY_CATEGORIES, validate_slope_edge_links

EXPOSURE_POLICY = {
    "formula": "clip(exp(-dist_to_edge_m / 100) * (0.4 + 0.6 * contact_ratio), 0.01, 1)",
    "distance_scale_m": 100.0,
    "minimum_weight": 0.01,
    "category_policy": "Preserve producer contract categories. Legacy low/medium/high "
    "confidence labels use indirect_or_uncertain without inferring physical exposure.",
    "review_status": "pending_physical_exposure_review",
    "source_confidence_used_in_weight": False,
    "source_hazard_used_in_weight": False,
    "interpretation": "Provisional geometry proxy; not runout evidence or failure probability.",
}


def string_slope_ids(values: pd.Series) -> pd.Series:
    """Keep string IDs verbatim; convert integer IDs without prefixes or renumbering."""
    def convert(value):
        if isinstance(value, str) and value.strip() and value == value.strip():
            return value
        if isinstance(value, Integral) and not isinstance(value, (bool, np.bool_)):
            return str(value)
        raise ValueError("slope_id must be a nonempty unpadded string or an integer.")

    return values.map(convert).astype("str")


def _required(frame: pd.DataFrame, columns: set[str], name: str) -> None:
    missing = columns - set(frame.columns)
    if missing:
        raise ValueError(f"{name} missing columns: {sorted(missing)}")
    if frame.empty:
        raise ValueError(f"{name} must not be empty.")


def _numeric(frame: pd.DataFrame, column: str, low: float, high: float) -> None:
    if frame[column].map(lambda value: isinstance(value, (bool, np.bool_))).any():
        raise ValueError(f"{column} must be numeric, not boolean.")
    values = pd.to_numeric(frame[column], errors="raise")
    if (values.isna().any() or not np.isfinite(values).all()
            or not values.between(low, high).all()):
        raise ValueError(f"{column} must be finite in [{low}, {high}].")
    frame[column] = values


def _edge_ids(frame: pd.DataFrame, name: str) -> None:
    if not frame.edge_id.map(
        lambda value: isinstance(value, str) and bool(value.strip()) and value == value.strip()
    ).all():
        raise ValueError(f"{name} edge_id values must be nonempty unpadded strings.")


def prepare_slope_links(
    source: pd.DataFrame, slopes: gpd.GeoDataFrame, roads: gpd.GeoDataFrame,
) -> tuple[pd.DataFrame, gpd.GeoDataFrame]:
    """Preserve source evidence and build a contract-compatible, provisional local table.

    Producer contract categories pass through unchanged. Legacy confidence labels cannot
    establish physical exposure mechanisms and use indirect_or_uncertain. The proxy removes
    the source's mixed terrain/InSAR hazard factor before H_model * exposure is calculated.
    No direction, runout, static H_A, or other model score is inferred from proximity.
    """
    source, catalog = source.copy(), slopes.copy()
    _required(source, {"slope_id", "edge_id", "u", "v", "key", "uncertainty_category",
                       "exposure_weight", "dist_to_edge_m", "contact_ratio"}, "Crosswalk")
    _required(catalog, {"slope_id", "geometry"}, "Slope catalog")
    _required(roads, {"edge_id", "u", "v", "key"}, "Road snapshot")
    if catalog.crs is None or catalog.geometry.isna().any() or (
        catalog.geometry.is_empty.any() or not catalog.geometry.is_valid.all()
        or not catalog.geometry.geom_type.isin(["Polygon", "MultiPolygon"]).all()
    ):
        raise ValueError("Slope catalog requires a CRS and valid nonempty polygon geometries.")
    # Refuse already-adapted inputs and ambiguous producer column names.
    reserved = {"source_slope_id", "source_uncertainty_category", "source_exposure_weight",
                "source_hazard_score_100", "exposure_review_status", "category_origin"}
    if reserved & set(source.columns) or "source_slope_id" in catalog:
        raise ValueError("Reserved adapter columns already exist; use the original source inputs.")
    for frame in (source, catalog):
        frame["source_slope_id"] = frame.slope_id
        frame["slope_id"] = string_slope_ids(frame.slope_id)
    if catalog.slope_id.duplicated().any():
        raise ValueError("Slope catalog contains duplicate IDs after string conversion.")
    _edge_ids(source, "Crosswalk")
    _edge_ids(roads, "Road snapshot")
    if roads.edge_id.duplicated().any():
        raise ValueError("Road snapshot contains duplicate edge_id values.")
    if source.duplicated(["slope_id", "edge_id"]).any():
        raise ValueError("Crosswalk contains duplicate slope_id/edge_id pairs.")
    if set(source.slope_id) - set(catalog.slope_id):
        raise ValueError("Crosswalk references slope IDs outside the source catalog.")
    if set(source.edge_id) - set(roads.edge_id):
        raise ValueError("Crosswalk references edge IDs outside the shared road snapshot.")
    expected = roads.set_index("edge_id").loc[source.edge_id]
    for column in ("u", "v", "key"):
        # Current producer and frozen graph use integer topology identifiers.
        for frame in (source, expected):
            if not frame[column].map(
                lambda value: isinstance(value, Integral)
                and not isinstance(value, (bool, np.bool_))
            ).all():
                raise ValueError(f"{column} must contain integer topology identifiers.")
        if not np.array_equal(source[column].to_numpy(), expected[column].to_numpy()):
            raise ValueError(f"Crosswalk {column} differs from its canonical edge_id.")
    if source.uncertainty_category.isna().any():
        raise ValueError("Source uncertainty_category must not contain null values.")
    categories = set(source.uncertainty_category)
    if categories <= UNCERTAINTY_CATEGORIES:
        category_origin = "producer_contract"
    elif categories <= {"low", "medium", "high"}:
        category_origin = "legacy_conservative_fallback"
    else:
        raise ValueError("Source categories must use either the contract vocabulary or legacy "
                         "low/medium/high confidence labels; mixed vocabularies are ambiguous.")
    _numeric(source, "dist_to_edge_m", 0, np.inf)
    _numeric(source, "contact_ratio", 0, 1)
    _numeric(source, "exposure_weight", 0, 1)
    if source.exposure_weight.le(0).any():
        raise ValueError("Source exposure_weight must be positive.")
    source = source.rename(columns={
        "uncertainty_category": "source_uncertainty_category",
        "exposure_weight": "source_exposure_weight",
        "hazard_score_100": "source_hazard_score_100",
    })
    source["exposure_weight"] = (
        np.exp(-source.dist_to_edge_m / EXPOSURE_POLICY["distance_scale_m"])
        * (0.4 + 0.6 * source.contact_ratio)
    ).clip(EXPOSURE_POLICY["minimum_weight"], 1)
    source["uncertainty_category"] = (
        source.source_uncertainty_category if category_origin == "producer_contract"
        else "indirect_or_uncertain"
    )
    source["category_origin"] = category_origin
    source["exposure_review_status"] = EXPOSURE_POLICY["review_status"]
    validate_slope_edge_links(source)
    # Preserve the old P2 segmentation separately from canonical road IDs.
    if "edge_id" in catalog:
        if "p2_segment_id" in catalog:
            raise ValueError("Slope catalog has ambiguous edge_id and p2_segment_id columns.")
        catalog = catalog.rename(columns={"edge_id": "p2_segment_id"})
    if "uncertainty_category" in catalog:
        if "source_uncertainty_category" in catalog:
            raise ValueError("Slope catalog has ambiguous uncertainty columns.")
        catalog = catalog.rename(columns={"uncertainty_category": "source_uncertainty_category"})
    return (source.sort_values(["slope_id", "edge_id"]).reset_index(drop=True),
            catalog.sort_values("slope_id").reset_index(drop=True))


def join_slope_consequences(
    links: pd.DataFrame, catalog: gpd.GeoDataFrame, roads: gpd.GeoDataFrame,
    metrics: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Audit all roads and slopes; join only individually simulated directed edges.

    Unmapped slopes and unsimulated roads remain explicit. Missing consequences are
    never filled with zero, and this join computes no hazard or risk rankings.
    """
    metrics = metrics.copy()
    _required(metrics, {"edge_id", "scenario_id", "kind", "lii"}, "Consequence metrics")
    _edge_ids(metrics, "Consequence metrics")
    if metrics.edge_id.duplicated().any() or not metrics.kind.eq("single_link").all():
        raise ValueError("Consequences require unique directed edges from single-link closures.")
    _numeric(metrics, "lii", 0, 1)
    if set(metrics.edge_id) - set(roads.edge_id):
        raise ValueError("Consequence metrics reference edges outside the shared snapshot.")
    assessed = links.merge(metrics, on="edge_id", how="inner", validate="many_to_one")
    if len(assessed.columns) != len(set(links.columns) | set(metrics.columns)):
        raise ValueError("Crosswalk and consequences have ambiguous overlapping columns.")
    coverage_columns = [name for name in ("edge_id", "road_ref") if name in roads]
    edge_coverage = roads[coverage_columns].copy()
    edge_coverage["linked_slopes"] = edge_coverage.edge_id.map(
        links.groupby("edge_id").slope_id.nunique()
    ).fillna(0).astype(int)
    edge_coverage = edge_coverage.merge(metrics, on="edge_id", how="left", validate="one_to_one")
    edge_coverage["consequence_status"] = np.where(
        edge_coverage.edge_id.isin(metrics.edge_id), "simulated", "not_simulated"
    )
    edge_coverage["mapping_status"] = np.where(
        edge_coverage.linked_slopes.gt(0), "provisional_mapping", "no_mapping"
    )
    slope_coverage = catalog[["slope_id", "source_slope_id"]].copy()
    slope_coverage["linked_edges"] = slope_coverage.slope_id.map(
        links.groupby("slope_id").edge_id.nunique()
    ).fillna(0).astype(int)
    slope_coverage["assessed_edges"] = slope_coverage.slope_id.map(
        assessed.groupby("slope_id").edge_id.nunique()
    ).fillna(0).astype(int)
    slope_coverage["mapping_status"] = np.select(
        [slope_coverage.assessed_edges.gt(0), slope_coverage.linked_edges.gt(0)],
        ["mapped_to_assessed_edges", "linked_outside_assessed_edges"], default="no_mapping",
    )
    return (edge_coverage.sort_values("edge_id").reset_index(drop=True),
            slope_coverage.sort_values("slope_id").reset_index(drop=True), assessed)

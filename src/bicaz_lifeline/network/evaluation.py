"""Join observed team inputs to single-link consequences and compare Models A–D."""

from __future__ import annotations

import math
from itertools import combinations

import numpy as np
import pandas as pd

from bicaz_lifeline.contracts import (
    MODEL_HAZARD_COLS,
    UNCERTAINTY_CATEGORIES,
    validate_lii_rankings,
    validate_slope_edge_links,
    validate_slope_hazards,
)

DEFAULT_UNCERTAINTY_WEIGHTS = {"direct": 1.0, "probable": 0.5, "indirect_or_uncertain": 0.25}


def _string_ids(frame: pd.DataFrame, column: str) -> None:
    if column not in frame or not frame[column].map(
        lambda value: isinstance(value, str) and bool(value.strip())
    ).all():
        raise ValueError(f"{column} must contain nonempty string IDs.")


def build_rankings(
    edge_metrics: pd.DataFrame, hazards: pd.DataFrame, links: pd.DataFrame,
    road_edge_ids: set[str], *, aggregation: str = "max",
    uncertainty_weights: dict[str, float] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Risk_m(e) = LII(e) × aggregate_s(H_m(s) × exposure × uncertainty weight).

    Missing exposure mapping means unassessed, not zero hazard. Unknown foreign keys,
    duplicate exposure pairs, incomplete model scores and missing LII fail explicitly.
    Rows without mapping are excluded from rankings and retained in coverage diagnostics.
    """
    if aggregation not in {"max", "sum_capped"}:
        raise ValueError("Hazard aggregation must be max or sum_capped.")
    weights = DEFAULT_UNCERTAINTY_WEIGHTS if uncertainty_weights is None else uncertainty_weights
    if set(weights) != UNCERTAINTY_CATEGORIES or any(
        not math.isfinite(weight) or not 0 <= weight <= 1 for weight in weights.values()
    ):
        raise ValueError("Uncertainty weights must cover all categories and be in [0, 1].")
    metrics, hazards, links = edge_metrics.copy(), hazards.copy(), links.copy()
    for frame, column in ((metrics, "edge_id"), (hazards, "slope_id"),
                          (links, "edge_id"), (links, "slope_id")):
        _string_ids(frame, column)
    if metrics.empty or metrics.edge_id.duplicated().any() or "lii" not in metrics:
        raise ValueError("Per-edge metrics need unique edge_id values and population-based LII.")
    if "kind" in metrics and not metrics.kind.eq("single_link").all():
        raise ValueError("Per-edge rankings may only use single physical-link consequences.")
    metrics["lii"] = pd.to_numeric(metrics.lii, errors="raise")
    if (metrics.lii.isna().any() or not np.isfinite(metrics.lii).all()
            or not metrics.lii.between(0, 1).all()):
        raise ValueError("Per-edge LII must be finite in [0, 1]; supply population first.")
    for frame in (metrics, links):
        if set(frame.edge_id) - road_edge_ids:
            raise ValueError("Input references road edge IDs outside the shared snapshot.")
    for column in MODEL_HAZARD_COLS:
        if column in hazards:
            hazards[column] = pd.to_numeric(hazards[column], errors="raise")
    validate_slope_hazards(hazards)
    counts = pd.to_numeric(hazards.n_egms_points, errors="raise")
    if (counts.isna().any() or not np.isfinite(counts).all() or (counts < 0).any()
            or not counts.eq(np.floor(counts)).all()):
        raise ValueError("n_egms_points must contain non-negative integer counts.")
    validate_slope_edge_links(links)
    if links.duplicated(["slope_id", "edge_id"]).any():
        raise ValueError("Exposure links contain duplicate slope_id/edge_id pairs.")
    if set(links.slope_id) - set(hazards.slope_id):
        raise ValueError("Exposure links reference slope IDs missing from slope_hazards.")
    if "exposure_weight" not in links:
        links["exposure_weight"] = 1.0
    links["exposure_weight"] = pd.to_numeric(links.exposure_weight, errors="raise")
    if links.exposure_weight.isna().any() or not np.isfinite(links.exposure_weight).all() or not (
        (links.exposure_weight > 0) & (links.exposure_weight <= 1)
    ).all():
        raise ValueError("Exposure weights must be finite in (0, 1].")
    joined = links.merge(hazards, on="slope_id", how="left", validate="many_to_one")
    if not np.isfinite(joined[list(MODEL_HAZARD_COLS)].to_numpy(
        dtype=float, na_value=np.nan
    )).all():
        raise ValueError("Every exposed slope needs all four model scores, including H_A.")
    effective = joined.exposure_weight * joined.uncertainty_category.map(weights)
    for column in MODEL_HAZARD_COLS:
        joined[column] = joined[column] * effective
    grouped = joined.groupby("edge_id")[list(MODEL_HAZARD_COLS)]
    edge_hazards = grouped.max() if aggregation == "max" else grouped.sum().clip(upper=1)
    ranked_ids = set(metrics.edge_id) & set(edge_hazards.index)
    if not ranked_ids:
        raise ValueError("No simulated edges have exposure mapping; no rankings can be produced.")
    columns = ["edge_id", "lii"] + [
        name for name in ("isolated_pop", "mean_delay_min") if name in metrics
    ]
    rankings = metrics[metrics.edge_id.isin(ranked_ids)][columns].merge(
        edge_hazards, on="edge_id", validate="one_to_one"
    )
    for model in "ABCD":
        rankings[f"risk_{model}"] = rankings[f"H_{model}"] * rankings.lii
        rankings[f"rank_{model}"] = rankings[f"risk_{model}"].rank(
            ascending=False, method="min"
        ).astype(int)
    rankings = rankings.drop(columns=list(MODEL_HAZARD_COLS)).sort_values("edge_id")
    validate_lii_rankings(rankings)
    coverage = pd.DataFrame([
        dict(edge_id=identity, status=(
            "ranked" if identity in ranked_ids else "no_exposure_mapping"
        )) for identity in sorted(set(metrics.edge_id))
    ] + [
        dict(edge_id=identity, status="not_simulated")
        for identity in sorted(set(links.edge_id) - set(metrics.edge_id))
    ])
    return rankings.reset_index(drop=True), coverage


def ranking_sensitivity(
    edge_metrics: pd.DataFrame, hazards: pd.DataFrame, links: pd.DataFrame,
    road_edge_ids: set[str], *, top_k: int = 10,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compare default, direct-only, equal-uncertainty and capped-sum assumptions."""
    if top_k < 1:
        raise ValueError("top_k must be positive.")
    variants = {
        "baseline": ("max", DEFAULT_UNCERTAINTY_WEIGHTS),
        "direct_only": ("max", {category: float(category == "direct")
                                 for category in UNCERTAINTY_CATEGORIES}),
        "equal_uncertainty": ("max", {category: 1.0 for category in UNCERTAINTY_CATEGORIES}),
        "sum_capped": ("sum_capped", DEFAULT_UNCERTAINTY_WEIGHTS),
    }
    tables, comparisons = [], []
    baseline = None
    for variant, (aggregation, weights) in variants.items():
        rankings, _ = build_rankings(
            edge_metrics, hazards, links, road_edge_ids,
            aggregation=aggregation, uncertainty_weights=weights,
        )
        if baseline is None:
            baseline = rankings.set_index("edge_id")
        tables.append(rankings.assign(variant=variant))
        current = rankings.set_index("edge_id").reindex(baseline.index)
        for model in "ABCD":
            column = f"rank_{model}"
            comparisons.append(dict(
                variant=variant, model=model,
                **_rank_similarity(baseline[column], current[column], top_k),
            ))
    return pd.concat(tables, ignore_index=True), pd.DataFrame(comparisons)


def _rank_similarity(left: pd.Series, right: pd.Series, top_k: int) -> dict:
    right = right.reindex(left.index)
    if top_k < 1 or left.empty or right.isna().any():
        raise ValueError("Rank comparison requires common assessed edges and positive top_k.")
    # Re-rank with average ties to compute Spearman correlation correctly.
    lhs, rhs = left.rank(), right.rank()
    correlation = (float(lhs.corr(rhs)) if len(lhs) > 1
                   and lhs.nunique() > 1 and rhs.nunique() > 1 else None)
    n = min(top_k, len(left))
    left_top = left.sort_index().sort_values(kind="stable").head(n).index
    right_top = right.sort_index().sort_values(kind="stable").head(n).index
    return dict(
        spearman=correlation, top_k=n, top_k_overlap=len(set(left_top) & set(right_top)) / n
    )


def compare_models(rankings: pd.DataFrame, *, top_k: int = 10) -> pd.DataFrame:
    """Compare all six model pairs, including the research question's C versus D."""
    indexed = rankings.set_index("edge_id")
    return pd.DataFrame([
        dict(model_left=left, model_right=right,
             **_rank_similarity(indexed[f"rank_{left}"], indexed[f"rank_{right}"], top_k))
        for left, right in combinations("ABCD", 2)
    ])

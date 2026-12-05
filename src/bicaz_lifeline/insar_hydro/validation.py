"""Historical landslide validation (Cimpoesu, 2025) & 2019 rehabilitation sector L2B check."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from bicaz_lifeline.contracts import MODEL_HAZARD_COLS, SLOPE_ID_COL


def _load_impacts_table(matched_impacts: pd.DataFrame | Path | str) -> pd.DataFrame:
    df = (
        matched_impacts.copy()
        if isinstance(matched_impacts, pd.DataFrame)
        else pd.read_csv(matched_impacts)
    )
    if SLOPE_ID_COL in df.columns:
        df[SLOPE_ID_COL] = df[SLOPE_ID_COL].astype(str).str.strip()
    return df


def evaluate_historical_validation(
    hazards_df: pd.DataFrame,
    matched_impacts: pd.DataFrame | Path | str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Benchmark Models A-D against georeferenced Cimpoesu (2025) DN15 landslide impacts."""
    impacts = _load_impacts_table(matched_impacts)
    counts = (
        impacts.groupby(SLOPE_ID_COL, as_index=False)
        .agg(
            n_impacts=("point_id", "count"),
            min_km=("km_dn15", "min") if "km_dn15" in impacts.columns else ("point_id", "count"),
            max_km=("km_dn15", "max") if "km_dn15" in impacts.columns else ("point_id", "count"),
        )
    )
    counts[SLOPE_ID_COL] = counts[SLOPE_ID_COL].astype(str).str.strip()

    merged = hazards_df.copy()
    merged[SLOPE_ID_COL] = merged[SLOPE_ID_COL].astype(str).str.strip()
    merged = merged.merge(counts[[SLOPE_ID_COL, "n_impacts"]], on=SLOPE_ID_COL, how="left")
    merged["n_impacts"] = pd.to_numeric(merged["n_impacts"], errors="coerce").fillna(0).astype(int)
    merged["has_historical_impact"] = merged["n_impacts"] > 0

    scopes = [
        ("all_slopes", merged),
        ("egms_observed", merged[merged["n_egms_points"] > 0].copy()),
    ]
    rows: list[dict[str, Any]] = []
    for scope_name, frame in scopes:
        n_slopes = int(len(frame))
        n_pos_slopes = int(frame["has_historical_impact"].sum())
        n_neg_slopes = n_slopes - n_pos_slopes
        total_impacts = int(frame["n_impacts"].sum())
        if n_slopes < 2 or n_pos_slopes == 0 or n_neg_slopes == 0:
            continue

        for model_col in MODEL_HAZARD_COLS:
            if model_col not in frame.columns:
                continue
            pos_vals = (
                frame.loc[frame["has_historical_impact"], model_col].dropna().to_numpy(float)
            )
            neg_vals = (
                frame.loc[~frame["has_historical_impact"], model_col].dropna().to_numpy(float)
            )
            if len(pos_vals) == 0 or len(neg_vals) == 0:
                continue

            mw = stats.mannwhitneyu(pos_vals, neg_vals, alternative="greater")
            auc = float(mw.statistic / (len(pos_vals) * len(neg_vals)))

            ranked = frame.sort_values([model_col, SLOPE_ID_COL], ascending=[False, True])
            top6 = ranked.head(min(6, n_slopes))
            top10 = ranked.head(min(10, n_slopes))
            top6_hits = int(top6["has_historical_impact"].sum())
            top10_hits = int(top10["has_historical_impact"].sum())
            top6_cap = (
                100.0 * float(top6["n_impacts"].sum()) / max(total_impacts, 1)
            )
            top10_cap = (
                100.0 * float(top10["n_impacts"].sum()) / max(total_impacts, 1)
            )

            scores = frame[model_col].to_numpy(dtype=float)
            imp_cnt = frame["n_impacts"].to_numpy(dtype=float)
            if np.std(scores) > 1e-12 and np.std(imp_cnt) > 1e-12:
                sp = stats.spearmanr(scores, imp_cnt)
                rho = float(sp.statistic)
                rho_p = float(sp.pvalue)
            else:
                rho, rho_p = np.nan, np.nan

            rows.append(
                {
                    "scope": scope_name,
                    "model": model_col,
                    "n_slopes": n_slopes,
                    "n_impacted_slopes": n_pos_slopes,
                    "total_impacts": total_impacts,
                    "roc_auc": round(auc, 4),
                    "mann_whitney_p": round(float(mw.pvalue), 5),
                    "top6_slope_hits": top6_hits,
                    "top6_impact_capture_pct": round(top6_cap, 2),
                    "top10_slope_hits": top10_hits,
                    "top10_impact_capture_pct": round(top10_cap, 2),
                    "spearman_rho_count": round(rho, 4) if np.isfinite(rho) else np.nan,
                    "spearman_p_count": round(rho_p, 5) if np.isfinite(rho_p) else np.nan,
                    "mean_score_impacted": round(float(np.mean(pos_vals)), 4),
                    "mean_score_unimpacted": round(float(np.mean(neg_vals)), 4),
                }
            )

    return pd.DataFrame(rows), merged


def evaluate_rehab_corridor_l2b(
    matched_impacts: pd.DataFrame | Path | str,
    l2b_by_track: dict[str, pd.DataFrame],
    radius_m: float = 250.0,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Measure 2020-2025 EGMS L2B deformation near the 73 Cimpoesu (2025) DN15 impact points."""
    import geopandas as gpd
    from shapely.strtree import STRtree

    impacts = _load_impacts_table(matched_impacts)
    imp_gdf = gpd.GeoDataFrame(
        impacts,
        geometry=gpd.points_from_xy(impacts["lon"], impacts["lat"]),
        crs="EPSG:4326",
    ).to_crs("EPSG:3844")

    meta_cols = [
        "pid",
        "lon",
        "lat",
        "mean_velocity",
        "temporal_coherence",
        "rmse",
        "track",
        "orbit",
    ]
    pts_parts: list[pd.DataFrame] = []
    for tr, df_tr in sorted(l2b_by_track.items()):
        if df_tr.empty:
            continue
        keep = [c for c in meta_cols if c in df_tr.columns]
        sub = df_tr[keep].copy()
        if "track" not in sub.columns:
            sub["track"] = tr
        pts_parts.append(sub)

    if not pts_parts:
        empty_pts = impacts.copy()
        for col in (
            "n_l2b_pts",
            "n_tracks",
            "median_abs_vel_mm_yr",
            "p90_abs_vel_mm_yr",
            "max_abs_vel_mm_yr",
            "median_coherence",
            "active_creep_3mm",
            "active_creep_5mm",
        ):
            empty_pts[col] = 0 if col.startswith(("n_", "active_")) else np.nan
        return empty_pts, pd.DataFrame()

    all_pts = pd.concat(pts_parts, ignore_index=True)
    pts_gdf = gpd.GeoDataFrame(
        all_pts,
        geometry=gpd.points_from_xy(all_pts["lon"], all_pts["lat"]),
        crs="EPSG:4326",
    ).to_crs("EPSG:3844")

    pts_tree = STRtree(pts_gdf.geometry.values)
    buffers = imp_gdf.geometry.buffer(float(radius_m))
    buf_idx, pt_idx = pts_tree.query(buffers.values, predicate="intersects")

    grouped_pts: dict[int, list[int]] = {}
    for b_i, p_i in zip(buf_idx.tolist(), pt_idx.tolist(), strict=True):
        grouped_pts.setdefault(b_i, []).append(p_i)

    abs_vel_arr = pd.to_numeric(all_pts["mean_velocity"], errors="coerce").abs().to_numpy(float)
    coh_arr = (
        pd.to_numeric(all_pts["temporal_coherence"], errors="coerce").to_numpy(float)
        if "temporal_coherence" in all_pts.columns
        else np.full(len(all_pts), np.nan)
    )
    track_arr = all_pts["track"].astype(str).to_numpy()

    pt_rows: list[dict[str, Any]] = []
    for i, r in impacts.iterrows():
        idxs = grouped_pts.get(i, [])
        row_dict = r.to_dict()
        if not idxs:
            row_dict.update(
                {
                    "n_l2b_pts": 0,
                    "n_tracks": 0,
                    "median_abs_vel_mm_yr": np.nan,
                    "p90_abs_vel_mm_yr": np.nan,
                    "max_abs_vel_mm_yr": np.nan,
                    "median_coherence": np.nan,
                    "active_creep_3mm": False,
                    "active_creep_5mm": False,
                }
            )
        else:
            v_sub = abs_vel_arr[idxs]
            v_sub = v_sub[np.isfinite(v_sub)]
            c_sub = coh_arr[idxs]
            c_sub = c_sub[np.isfinite(c_sub)]
            p90_v = float(np.percentile(v_sub, 90)) if len(v_sub) else np.nan
            row_dict.update(
                {
                    "n_l2b_pts": int(len(idxs)),
                    "n_tracks": int(len(set(track_arr[idxs].tolist()))),
                    "median_abs_vel_mm_yr": (
                        round(float(np.median(v_sub)), 2) if len(v_sub) else np.nan
                    ),
                    "p90_abs_vel_mm_yr": round(p90_v, 2) if np.isfinite(p90_v) else np.nan,
                    "max_abs_vel_mm_yr": round(float(np.max(v_sub)), 2) if len(v_sub) else np.nan,
                    "median_coherence": round(float(np.median(c_sub)), 3) if len(c_sub) else np.nan,
                    "active_creep_3mm": bool(np.isfinite(p90_v) and p90_v >= 3.0),
                    "active_creep_5mm": bool(np.isfinite(p90_v) and p90_v >= 5.0),
                }
            )
        pt_rows.append(row_dict)

    point_l2b_df = pd.DataFrame(pt_rows)

    def _agg_sector(sub: pd.DataFrame, name: str) -> dict[str, Any]:
        with_l2b = sub[sub["n_l2b_pts"] > 0]
        km_min = float(sub["km_dn15"].min()) if "km_dn15" in sub.columns else np.nan
        km_max = float(sub["km_dn15"].max()) if "km_dn15" in sub.columns else np.nan
        rehab_pct = (
            100.0 * float(sub["rehab_2019_sector"].astype(bool).mean())
            if "rehab_2019_sector" in sub.columns
            else np.nan
        )
        return {
            "sector": name,
            "n_impact_points": int(len(sub)),
            "km_range": f"{km_min:.1f}-{km_max:.1f}" if np.isfinite(km_min) else "N/A",
            "rehab_2019_pct": round(rehab_pct, 1) if np.isfinite(rehab_pct) else np.nan,
            "points_with_l2b": int(len(with_l2b)),
            "mean_l2b_pts_per_site": round(float(sub["n_l2b_pts"].mean()), 1),
            "median_p90_vel_mm_yr": (
                round(float(with_l2b["p90_abs_vel_mm_yr"].median()), 2)
                if not with_l2b.empty
                else np.nan
            ),
            "max_vel_mm_yr": (
                round(float(with_l2b["max_abs_vel_mm_yr"].max()), 2)
                if not with_l2b.empty
                else np.nan
            ),
            "pct_sites_gt_3mm_yr": round(100.0 * float(sub["active_creep_3mm"].mean()), 1),
            "pct_sites_gt_5mm_yr": round(100.0 * float(sub["active_creep_5mm"].mean()), 1),
        }

    sec_rows: list[dict[str, Any]] = []
    if "location_name" in point_l2b_df.columns:
        for sec, grp in point_l2b_df.groupby("location_name", sort=False):
            sec_rows.append(_agg_sector(grp, str(sec)))
    sec_rows.append(_agg_sector(point_l2b_df, "ALL_73_POINTS"))
    sector_l2b_df = pd.DataFrame(sec_rows)
    return point_l2b_df, sector_l2b_df

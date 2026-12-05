"""Slope-unit temporal aggregation and Hazard Models B, C, and D.

- Model B: Mean InSAR velocity per ``slope_id``
- Model C: Piecewise-linear velocity change-points & seasonal regression
- Model D: Lagged rainfall correlation & Wavelet Transform Coherence (WTC / XWT)
"""

from __future__ import annotations

from collections.abc import Sequence
from itertools import combinations
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats
from scipy.cluster.hierarchy import fclusterdata

from bicaz_lifeline.contracts import (
    MODEL_HAZARD_COLS,
    SLOPE_ID_COL,
    validate_slope_hazards,
)
from bicaz_lifeline.insar_hydro.egms import split_egms_metadata_and_timeseries
from bicaz_lifeline.insar_hydro.era5 import align_rainfall_to_revisits

_BICAZ_LOCALITIES: tuple[tuple[str, float, float], ...] = (
    ("Toplița / Valea Bistricioarei", 25.350, 46.950),
    ("Borsec / Corbu", 25.625, 46.970),
    ("Tulgheș / Grințieș", 25.810, 47.027),
    ("Poiana Largului", 25.967, 47.108),
    ("Ceahlău / Schitu", 25.975, 47.039),
    ("Hangu / Ruginești", 26.067, 47.034),
    ("Buhalnița / Potoci", 26.049, 46.998),
    ("Chirițeni / E. Shore", 26.096, 46.999),
    ("Izvorul Alb", 26.074, 46.968),
    ("Bicaz Dam", 26.098, 46.942),
    ("Bicaz / Tașca", 26.020, 46.905),
    ("Bicaz Valley E.", 26.175, 46.945),
    ("Alexandru cel Bun / Bistrița", 26.235, 46.924),
    ("Piatra Neamț", 26.395, 46.910),
)


def _nearest_locality(lon: float, lat: float) -> str:
    cos_lat = float(np.cos(np.radians(47.0)))
    best_name, best_dist = "Bicaz AOI", float("inf")
    for name, lx, ly in _BICAZ_LOCALITIES:
        d = float(np.hypot((lon - lx) * cos_lat, lat - ly))
        if d < best_dist:
            best_dist = d
            best_name = name
    return best_name


def assign_provisional_hotspot_units(
    egms_points: pd.DataFrame,
    min_vel_mm_yr: float = 5.0,
    cluster_dist_m: float = 1500.0,
    min_cluster_pts: int = 3,
    max_hotspots: int = 8,
) -> pd.DataFrame:
    """Cluster active deformation pixels into kinematic ``SU_HS_*`` units + a control unit."""
    if egms_points.empty:
        return egms_points.copy()

    vel_mag = (
        pd.to_numeric(egms_points["vel_2d"], errors="coerce").abs()
        if "vel_2d" in egms_points.columns
        else pd.to_numeric(egms_points["mean_velocity"], errors="coerce").abs()
    )
    active = egms_points.loc[vel_mag >= min_vel_mm_yr].copy()
    if len(active) < min_cluster_pts:
        return assign_provisional_corridor_units(egms_points)

    coords = active[["easting", "northing"]].to_numpy(dtype=float)
    raw_labels = fclusterdata(coords, t=cluster_dist_m, criterion="distance", method="complete")
    active["_raw_cluster"] = raw_labels
    active["_vel_mag"] = vel_mag.loc[active.index]

    grp_stats = (
        active.groupby("_raw_cluster")
        .agg(
            n=("pid", "count"),
            mean_v=("_vel_mag", "mean"),
            lon=("lon", "mean"),
            lat=("lat", "mean"),
        )
        .query("n >= @min_cluster_pts")
        .copy()
    )
    if grp_stats.empty:
        return assign_provisional_corridor_units(egms_points)

    grp_stats["score"] = grp_stats["n"] * grp_stats["mean_v"]
    grp_stats = grp_stats.sort_values(["score", "mean_v"], ascending=False).head(max_hotspots)

    kept_parts: list[pd.DataFrame] = []
    used_pids: set[str] = set()
    for rank, (cl_id, cl_row) in enumerate(grp_stats.iterrows(), start=1):
        sub = active.loc[active["_raw_cluster"] == cl_id].drop(
            columns=["_raw_cluster", "_vel_mag"]
        )
        sub[SLOPE_ID_COL] = f"SU_HS_{rank:02d}"
        sub["slope_label"] = _nearest_locality(float(cl_row["lon"]), float(cl_row["lat"]))
        kept_parts.append(sub)
        used_pids.update(sub["pid"].astype(str).tolist())

    # Add a stable low-velocity control unit near the DN15 corridor
    quiet = egms_points.loc[~egms_points["pid"].astype(str).isin(used_pids)].copy()
    if not quiet.empty:
        quiet["_abs_v"] = vel_mag.loc[quiet.index]
        quiet["_rmse"] = (
            pd.to_numeric(quiet["rmse"], errors="coerce").fillna(2.0)
            if "rmse" in quiet.columns
            else 1.0
        )
        ctrl = quiet.sort_values(["_abs_v", "_rmse"]).head(25).drop(columns=["_abs_v", "_rmse"])
        ctrl[SLOPE_ID_COL] = "SU_CTRL_01"
        ctrl["slope_label"] = "Stable Corridor Control"
        kept_parts.append(ctrl)

    return pd.concat(kept_parts, ignore_index=True)


def assign_provisional_corridor_units(
    egms_points: pd.DataFrame,
    n_units: int = 5,
) -> pd.DataFrame:
    """Assign along-corridor ``slope_id`` bins when hillslope polygons are not supplied."""
    out = egms_points.copy()
    if SLOPE_ID_COL in out.columns and out[SLOPE_ID_COL].notna().all():
        out[SLOPE_ID_COL] = out[SLOPE_ID_COL].astype(str)
        return out

    if out.empty:
        out[SLOPE_ID_COL] = pd.Series(dtype="object")
        return out

    # Project along DN15 NW->SE axis: Poiana Largului (25.967, 47.108) -> Bicaz Dam (26.098, 46.942)
    lon = pd.to_numeric(out["lon"], errors="coerce").to_numpy(dtype=float)
    lat = pd.to_numeric(out["lat"], errors="coerce").to_numpy(dtype=float)
    dlon = 26.098 - 25.967
    dlat = 46.942 - 47.108
    proj = (lon - 25.967) * dlon + (lat - 47.108) * dlat

    k = min(max(1, int(n_units)), len(out))
    ranks = pd.Series(proj).rank(method="first").to_numpy()
    bins = np.floor((ranks - 1.0) * k / len(out)).astype(int) + 1
    bins = np.clip(bins, 1, k)
    out[SLOPE_ID_COL] = [f"SU_PROV_{b:02d}" for b in bins]
    return out


def load_slope_units(
    slope_units: pd.DataFrame | Path | str,
    layer: str | None = None,
) -> Any:
    """Load hillslope polygon units, normalize ``slope_id`` to str, and resolve static ``H_A``."""
    try:
        import geopandas as gpd
    except ImportError as exc:
        raise ImportError(
            "geopandas is required to load a hillslope units GeoPackage."
        ) from exc

    if isinstance(slope_units, (Path, str)):
        su_path = Path(slope_units)
        chosen_layer = layer
        if chosen_layer is None:
            layers_df = gpd.list_layers(su_path)
            names = layers_df["name"].astype(str).tolist()
            if "slope_units" in names:
                chosen_layer = "slope_units"
            elif "candidate_slopes" in names:
                chosen_layer = "candidate_slopes"
            else:
                poly_rows = layers_df[
                    layers_df["geometry_type"].astype(str).str.contains("Polygon", case=False)
                ]
                chosen_layer = str(poly_rows["name"].iloc[0]) if not poly_rows.empty else names[0]
        su_gdf = gpd.read_file(su_path, layer=chosen_layer)
    elif hasattr(slope_units, "geometry"):
        su_gdf = slope_units.copy()
    else:
        raise TypeError("slope_units must be a GeoDataFrame or GeoPackage path.")

    if SLOPE_ID_COL not in su_gdf.columns:
        raise ValueError(f"Hillslope units layer is missing required column '{SLOPE_ID_COL}'.")

    su_gdf = su_gdf.copy()
    su_gdf[SLOPE_ID_COL] = su_gdf[SLOPE_ID_COL].astype(str).str.strip()

    if "H_A" in su_gdf.columns:
        su_gdf["H_A"] = pd.to_numeric(su_gdf["H_A"], errors="coerce").clip(0.0, 1.0)
    elif "morpho_index" in su_gdf.columns:
        su_gdf["H_A"] = pd.to_numeric(su_gdf["morpho_index"], errors="coerce").clip(0.0, 1.0)
    elif "susceptibility_index" in su_gdf.columns:
        su_gdf["H_A"] = pd.to_numeric(su_gdf["susceptibility_index"], errors="coerce").clip(
            0.0, 1.0
        )
    else:
        su_gdf["H_A"] = np.nan

    return su_gdf


def compute_slope_units_bbox_wgs84(
    slope_units: pd.DataFrame | Path | str,
    pad_deg: float = 0.01,
) -> tuple[float, float, float, float]:
    """Compute the WGS84 bounding box ``(west, south, east, north)`` covering hillslope units."""
    su_gdf = load_slope_units(slope_units)
    su_wgs84 = su_gdf.to_crs("EPSG:4326") if su_gdf.crs is not None else su_gdf
    minx, miny, maxx, maxy = su_wgs84.total_bounds
    return (
        float(minx - pad_deg),
        float(miny - pad_deg),
        float(maxx + pad_deg),
        float(maxy + pad_deg),
    )


def _spatial_join_slope_units(
    egms_points: pd.DataFrame,
    slope_units: pd.DataFrame | Path | str,
    boundary_buffer_m: float = 50.0,
) -> tuple[pd.DataFrame, dict[str, float], pd.DataFrame | None]:
    """Spatially join EGMS scatterers onto hillslope polygons and extract static ``H_A`` scores."""
    ha_map: dict[str, float] = {}

    if (
        isinstance(slope_units, pd.DataFrame)
        and not hasattr(slope_units, "geometry")
        and SLOPE_ID_COL in slope_units.columns
    ):
        su_tbl = slope_units.copy()
        su_tbl[SLOPE_ID_COL] = su_tbl[SLOPE_ID_COL].astype(str).str.strip()
        if "H_A" in su_tbl.columns:
            ha_map = {
                str(r[SLOPE_ID_COL]): float(r["H_A"])
                for _, r in su_tbl.iterrows()
                if pd.notna(r["H_A"])
            }
        if SLOPE_ID_COL in egms_points.columns:
            out_pts = egms_points.copy()
            out_pts[SLOPE_ID_COL] = out_pts[SLOPE_ID_COL].astype(str).str.strip()
            return out_pts, ha_map, None
        raise ValueError("Non-spatial slope_units passed, but egms_points lacks slope_id.")

    try:
        import geopandas as gpd
    except ImportError as exc:
        raise ImportError("geopandas is required for spatial join with slope_units.") from exc

    su_gdf = load_slope_units(slope_units)
    su_metric = (
        su_gdf.to_crs("EPSG:3844")
        if (su_gdf.crs is None or su_gdf.crs.is_geographic)
        else su_gdf.copy()
    )
    centroids_wgs84 = gpd.GeoSeries(su_metric.geometry.centroid, crs=su_metric.crs).to_crs(
        "EPSG:4326"
    )

    unit_rows: list[dict[str, Any]] = []
    for idx, r in su_metric.iterrows():
        sid = str(r[SLOPE_ID_COL])
        ha_val = float(r["H_A"]) if pd.notna(r["H_A"]) else np.nan
        if np.isfinite(ha_val):
            ha_map[sid] = ha_val
        c_pt = centroids_wgs84.loc[idx]
        c_lon, c_lat = float(c_pt.x), float(c_pt.y)
        unit_rows.append(
            {
                SLOPE_ID_COL: sid,
                "centroid_lon": c_lon,
                "centroid_lat": c_lat,
                "slope_label": _nearest_locality(c_lon, c_lat),
                "H_A": ha_val,
            }
        )
    all_units_meta = pd.DataFrame(unit_rows).drop_duplicates(subset=[SLOPE_ID_COL])

    pts_clean = egms_points.drop(columns=[SLOPE_ID_COL], errors="ignore").copy()
    if "pid" not in pts_clean.columns:
        pts_clean["pid"] = [f"EGMS_{i:06d}" for i in range(len(pts_clean))]
    pts_clean["pid"] = pts_clean["pid"].astype(str)

    pts_gdf = gpd.GeoDataFrame(
        pts_clean,
        geometry=gpd.points_from_xy(pts_clean["lon"], pts_clean["lat"]),
        crs="EPSG:4326",
    ).to_crs(su_metric.crs)

    from shapely import get_num_coordinates

    keep_su = su_metric[[SLOPE_ID_COL, "geometry"]].copy()
    if int(get_num_coordinates(keep_su.geometry).sum()) > 50_000:
        keep_su["geometry"] = keep_su.geometry.simplify(5.0, preserve_topology=True)

    # Stage 1: exact interior matches (each scatterer assigned at most once)
    in_join = gpd.sjoin(pts_gdf, keep_su, how="inner", predicate="within")
    in_join = in_join.drop_duplicates(subset=["pid"], keep="first")

    # Stage 2: boundary snap within half an EGMS L3 cell (50 m) for unassigned scatterers
    matched_pids = set(in_join["pid"].astype(str))
    unmatched = pts_gdf.loc[~pts_gdf["pid"].astype(str).isin(matched_pids)]
    if not unmatched.empty and boundary_buffer_m > 0.0:
        near_join = gpd.sjoin_nearest(
            unmatched,
            keep_su,
            how="inner",
            max_distance=float(boundary_buffer_m),
        )
        near_join = near_join.drop_duplicates(subset=["pid"], keep="first")
        joined_gdf = pd.concat([in_join, near_join], ignore_index=True)
    else:
        joined_gdf = in_join

    joined = pd.DataFrame(
        joined_gdf.drop(columns=["geometry", "index_right", "distance"], errors="ignore")
    )
    if SLOPE_ID_COL in joined.columns:
        joined[SLOPE_ID_COL] = joined[SLOPE_ID_COL].astype(str).str.strip()
    return joined, ha_map, all_units_meta


def _select_kinematic_core(
    grp: pd.DataFrame,
    min_active_vel: float = 5.0,
    cluster_dist_m: float = 1500.0,
    min_cluster_pts: int = 3,
    small_unit_threshold: int = 15,
) -> pd.DataFrame:
    """Select the representative kinematic core inside a large hillslope unit to avoid dilution."""
    if len(grp) <= small_unit_threshold:
        return grp

    if "vel_2d" in grp.columns and grp["vel_2d"].notna().any():
        vel_mag = pd.to_numeric(grp["vel_2d"], errors="coerce").abs().fillna(0.0)
    elif "mean_velocity" in grp.columns and grp["mean_velocity"].notna().any():
        vel_mag = pd.to_numeric(grp["mean_velocity"], errors="coerce").abs().fillna(0.0)
    else:
        return grp

    active = grp.loc[vel_mag >= min_active_vel].copy()
    if len(active) >= min_cluster_pts and {"easting", "northing"}.issubset(active.columns):
        coords = active[["easting", "northing"]].to_numpy(dtype=float)
        if np.all(np.isfinite(coords)):
            labels = fclusterdata(
                coords, t=cluster_dist_m, criterion="distance", method="complete"
            )
            active["_cl"] = labels
            active["_vm"] = vel_mag.loc[active.index]
            cl_stats = (
                active.groupby("_cl")
                .agg(n=("pid", "count"), mean_v=("_vm", "mean"))
                .query("n >= @min_cluster_pts")
            )
            if not cl_stats.empty:
                cl_stats["score"] = cl_stats["n"] * cl_stats["mean_v"]
                best_cl = cl_stats.sort_values(["score", "mean_v"], ascending=False).index[0]
                return active.loc[active["_cl"] == best_cl].drop(columns=["_cl", "_vm"])

        # Fragmented active scatterers: take top moving subset
        top_k = min(12, len(grp))
        return grp.loc[vel_mag.nlargest(top_k).index]

    # No >= 5 mm/yr cluster: take upper 10% tail (bounded in [5, 15])
    top_k = min(15, max(5, int(np.ceil(0.10 * len(grp)))))
    return grp.loc[vel_mag.nlargest(top_k).index]


def aggregate_by_slope_unit(
    egms_points: pd.DataFrame,
    slope_units: pd.DataFrame | Path | str | None = None,
    boundary_buffer_m: float = 50.0,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Aggregate QA-filtered EGMS scatterer time series by ``slope_id``.

    Returns ``(slope_meta_df, slope_ts_df)`` where ``slope_ts_df`` has ``DatetimeIndex`` rows
    and one column per InSAR-observed ``slope_id``, zero-referenced to each slope's first valid
    epoch. When hillslope polygons are provided, canopy-occluded units with zero scatterers are
    retained in ``slope_meta_df`` with ``n_egms_points = 0`` for static-prior fallback.
    """
    if egms_points.empty:
        raise ValueError("Cannot aggregate an empty EGMS points DataFrame.")

    ha_map: dict[str, float] = {}
    all_units_meta: pd.DataFrame | None = None
    use_kinematic_core = False

    if slope_units is not None:
        pts_with_id, ha_map, all_units_meta = _spatial_join_slope_units(
            egms_points, slope_units, boundary_buffer_m=boundary_buffer_m
        )
        use_kinematic_core = all_units_meta is not None
    elif SLOPE_ID_COL in egms_points.columns and egms_points[SLOPE_ID_COL].notna().all():
        pts_with_id = egms_points.copy()
        pts_with_id[SLOPE_ID_COL] = pts_with_id[SLOPE_ID_COL].astype(str)
    elif len(egms_points) >= 200:
        pts_with_id = assign_provisional_hotspot_units(egms_points)
    else:
        pts_with_id = assign_provisional_corridor_units(egms_points)

    if pts_with_id.empty and all_units_meta is None:
        raise ValueError("No EGMS points matched any slope unit.")

    slope_series: dict[str, pd.Series] = {}
    meta_rows: list[dict[str, Any]] = []
    matched_sids: set[str] = set()

    if not pts_with_id.empty:
        meta_df, ts_df = split_egms_metadata_and_timeseries(pts_with_id)
        meta_df[SLOPE_ID_COL] = meta_df[SLOPE_ID_COL].astype(str)

        if "rmse" in meta_df.columns and meta_df["rmse"].notna().any():
            rmse_vals = pd.to_numeric(meta_df["rmse"], errors="coerce").fillna(3.0).to_numpy()
            weights_all = 1.0 / np.maximum(rmse_vals, 0.5) ** 2
        else:
            weights_all = np.ones(len(meta_df), dtype=float)
        meta_df["_agg_weight"] = weights_all

        unit_label_map = (
            dict(zip(all_units_meta[SLOPE_ID_COL], all_units_meta["slope_label"], strict=True))
            if all_units_meta is not None
            else {}
        )

        for sid, grp in meta_df.groupby(SLOPE_ID_COL, sort=True):
            sid_str = str(sid)
            matched_sids.add(sid_str)
            core_grp = _select_kinematic_core(grp) if use_kinematic_core else grp

            pids = core_grp["pid"].astype(str).tolist()
            sub_ts = ts_df[pids].to_numpy(dtype=float)
            w = core_grp["_agg_weight"].to_numpy(dtype=float)

            valid_mask = np.isfinite(sub_ts)
            w_mat = np.where(valid_mask, w[None, :], 0.0)
            w_sum = w_mat.sum(axis=1)
            weighted_sum = np.nansum(sub_ts * w_mat, axis=1)
            agg = np.where(w_sum > 0, weighted_sum / np.maximum(w_sum, 1e-12), np.nan)

            first_idx = np.flatnonzero(np.isfinite(agg))
            if len(first_idx):
                agg = agg - agg[first_idx[0]]

            slope_series[sid_str] = pd.Series(agg, index=ts_df.index, name=sid_str)

            coh_mean = (
                float(pd.to_numeric(core_grp["temporal_coherence"], errors="coerce").mean())
                if "temporal_coherence" in core_grp.columns
                else np.nan
            )
            rmse_mean = (
                float(pd.to_numeric(core_grp["rmse"], errors="coerce").mean())
                if "rmse" in core_grp.columns
                else np.nan
            )
            core_lon = float(pd.to_numeric(core_grp["lon"], errors="coerce").mean())
            core_lat = float(pd.to_numeric(core_grp["lat"], errors="coerce").mean())
            if "slope_label" in grp.columns and grp["slope_label"].notna().any():
                label = str(grp["slope_label"].iloc[0])
            elif use_kinematic_core:
                label = _nearest_locality(core_lon, core_lat)
            else:
                label = unit_label_map.get(sid_str, sid_str)

            unit_vel_mean = (
                round(float(pd.to_numeric(grp["mean_velocity"], errors="coerce").mean()), 2)
                if "mean_velocity" in grp.columns
                else np.nan
            )
            vel_mag_col = "vel_2d" if "vel_2d" in grp.columns else "mean_velocity"
            max_vel_mag = (
                round(float(pd.to_numeric(grp[vel_mag_col], errors="coerce").abs().max()), 2)
                if vel_mag_col in grp.columns
                else np.nan
            )

            meta_rows.append(
                {
                    SLOPE_ID_COL: sid_str,
                    "slope_label": label,
                    "n_egms_points": int(len(grp)),
                    "n_core_points": int(len(core_grp)),
                    "insar_coverage": "egms_observed",
                    "centroid_lon": core_lon,
                    "centroid_lat": core_lat,
                    "mean_coherence": round(coh_mean, 3) if np.isfinite(coh_mean) else np.nan,
                    "mean_rmse_mm": round(rmse_mean, 3) if np.isfinite(rmse_mean) else np.nan,
                    "vel_u_mm_yr": (
                        round(float(pd.to_numeric(core_grp["vel_u"], errors="coerce").mean()), 2)
                        if "vel_u" in core_grp.columns
                        else np.nan
                    ),
                    "vel_e_mm_yr": (
                        round(float(pd.to_numeric(core_grp["vel_e"], errors="coerce").mean()), 2)
                        if "vel_e" in core_grp.columns
                        else np.nan
                    ),
                    "unit_mean_vel_mm_yr": unit_vel_mean,
                    "max_vel_mm_yr": max_vel_mag,
                    "H_A": ha_map.get(sid_str, np.nan),
                }
            )
        ts_index = ts_df.index
    else:
        _, ts_empty = split_egms_metadata_and_timeseries(egms_points.head(1))
        ts_index = ts_empty.index

    if all_units_meta is not None:
        for _, urow in all_units_meta.iterrows():
            sid_str = str(urow[SLOPE_ID_COL])
            if sid_str in matched_sids:
                continue
            meta_rows.append(
                {
                    SLOPE_ID_COL: sid_str,
                    "slope_label": str(urow["slope_label"]),
                    "n_egms_points": 0,
                    "n_core_points": 0,
                    "insar_coverage": "prior_fallback",
                    "centroid_lon": float(urow["centroid_lon"]),
                    "centroid_lat": float(urow["centroid_lat"]),
                    "mean_coherence": np.nan,
                    "mean_rmse_mm": np.nan,
                    "vel_u_mm_yr": np.nan,
                    "vel_e_mm_yr": np.nan,
                    "unit_mean_vel_mm_yr": np.nan,
                    "max_vel_mm_yr": np.nan,
                    "H_A": ha_map.get(sid_str, np.nan),
                }
            )

    slope_meta = pd.DataFrame(meta_rows).sort_values(SLOPE_ID_COL).reset_index(drop=True)
    slope_ts = pd.DataFrame(slope_series, index=ts_index)
    return slope_meta, slope_ts


def _years_from_index(dates: pd.DatetimeIndex) -> np.ndarray:
    secs = dates.to_numpy(dtype="datetime64[s]").astype(np.int64)
    return (secs - secs[0]) / (365.25 * 86400.0)


def compute_model_b_velocity(slope_ts: pd.DataFrame) -> pd.DataFrame:
    """Model B: Estimate mean displacement velocity and normalized hazard score ``H_B``."""
    rows: list[dict[str, Any]] = []
    for sid in slope_ts.columns:
        series = slope_ts[sid].dropna()
        if len(series) < 3:
            rows.append(
                {
                    SLOPE_ID_COL: str(sid),
                    "mean_vel_mm_yr": 0.0,
                    "robust_vel_mm_yr": 0.0,
                    "vel_se_mm_yr": np.nan,
                    "vel_r2": 0.0,
                    "H_B": 0.0,
                }
            )
            continue

        t_yr = _years_from_index(pd.DatetimeIndex(series.index))
        y = series.to_numpy(dtype=float)

        lin = stats.linregress(t_yr, y)
        ts_res = stats.theilslopes(y, t_yr)
        vel = float(lin.slope)
        abs_v = abs(vel)
        h_b = float(np.clip(abs_v / (abs_v + 8.0), 0.0, 1.0))

        rows.append(
            {
                SLOPE_ID_COL: str(sid),
                "mean_vel_mm_yr": round(vel, 3),
                "robust_vel_mm_yr": round(float(ts_res.slope), 3),
                "vel_se_mm_yr": round(float(lin.stderr), 3),
                "vel_r2": round(float(lin.rvalue**2), 3),
                "H_B": round(h_b, 4),
            }
        )
    return pd.DataFrame(rows)


def _design_matrix(t_yr: np.ndarray, knots_yr: list[float], include_semiannual: bool) -> np.ndarray:
    cols = [
        np.ones_like(t_yr),
        t_yr,
        np.cos(2.0 * np.pi * t_yr),
        np.sin(2.0 * np.pi * t_yr),
    ]
    if include_semiannual:
        cols.extend([np.cos(4.0 * np.pi * t_yr), np.sin(4.0 * np.pi * t_yr)])
    for tau in knots_yr:
        cols.append(np.maximum(t_yr - tau, 0.0))
    return np.column_stack(cols)


def _fit_ols_bic(
    x: np.ndarray, y: np.ndarray, n_knots: int
) -> tuple[np.ndarray, np.ndarray, float]:
    beta, _, _, _ = np.linalg.lstsq(x, y, rcond=None)
    yhat = x @ beta
    sse = float(np.sum((y - yhat) ** 2))
    n = len(y)
    # Use modified BIC penalty (2.0 * ln(n) per extra knot) to suppress spurious splits
    eff_p = x.shape[1] + n_knots
    bic = n * float(np.log(max(sse / n, 1e-12))) + eff_p * float(np.log(max(n, 2)))
    return beta, yhat, bic


def fit_piecewise_seasonal_series(
    dates: pd.DatetimeIndex,
    disp: np.ndarray,
    min_segment_days: int = 180,
) -> dict[str, Any]:
    """Fit joint piecewise-linear velocity + harmonic seasonality with 0, 1, or 2 changepoints."""
    t_yr = _years_from_index(dates)
    y = np.asarray(disp, dtype=float)
    n = len(y)
    include_semi = n >= 30

    x0 = _design_matrix(t_yr, [], include_semi)
    beta0, yhat0, bic0 = _fit_ols_bic(x0, y, n_knots=0)

    best_k = 0
    best_knots: list[float] = []
    best_beta = beta0
    best_yhat = yhat0
    best_bic = bic0

    min_seg_yr = min_segment_days / 365.25
    t_min, t_max = float(t_yr[0]), float(t_yr[-1])
    if (t_max - t_min) > 2.2 * min_seg_yr:
        candidates = np.arange(t_min + min_seg_yr, t_max - min_seg_yr, 30.0 / 365.25)

        best_tau1: float | None = None
        best_bic1 = np.inf
        best_fit1: tuple[np.ndarray, np.ndarray] | None = None

        for tau in candidates:
            x1 = _design_matrix(t_yr, [float(tau)], include_semi)
            b1, yh1, bic1 = _fit_ols_bic(x1, y, n_knots=1)
            if bic1 < best_bic1:
                best_bic1 = bic1
                best_tau1 = float(tau)
                best_fit1 = (b1, yh1)

        if best_tau1 is not None and best_bic1 < best_bic and best_fit1 is not None:
            best_k = 1
            best_knots = [best_tau1]
            best_beta, best_yhat = best_fit1
            best_bic = best_bic1

        # Greedy second knot (with minimum separation)
        if best_tau1 is not None:
            best_tau2: float | None = None
            best_bic2 = np.inf
            best_fit2: tuple[np.ndarray, np.ndarray] | None = None
            for tau2 in candidates:
                if abs(float(tau2) - best_tau1) < min_seg_yr:
                    continue
                pair = sorted([best_tau1, float(tau2)])
                x2 = _design_matrix(t_yr, pair, include_semi)
                b2, yh2, bic2 = _fit_ols_bic(x2, y, n_knots=2)
                if bic2 < best_bic2:
                    best_bic2 = bic2
                    best_tau2 = float(tau2)
                    best_fit2 = (b2, yh2)

            if best_tau2 is not None and best_bic2 < best_bic and best_fit2 is not None:
                best_k = 2
                best_knots = sorted([best_tau1, best_tau2])
                best_beta, best_yhat = best_fit2
                best_bic = best_bic2

    n_base = 6 if include_semi else 4
    v0 = float(best_beta[1])
    knot_deltas = [float(d) for d in best_beta[n_base:]]
    post_vel = float(v0 + sum(knot_deltas))
    delta_vel = float(post_vel - v0)
    seasonal_amp = float(np.hypot(best_beta[2], best_beta[3]))

    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    ss_res = float(np.sum((y - best_yhat) ** 2))
    r2 = 1.0 - ss_res / max(ss_tot, 1e-12)

    knot_dates = [
        (dates[0] + pd.Timedelta(days=int(round(tau * 365.25)))).strftime("%Y-%m-%d")
        for tau in best_knots
    ]
    primary_date = None
    if best_k >= 1:
        primary_idx = int(np.argmax(np.abs(knot_deltas)))
        primary_date = knot_dates[primary_idx]

    return {
        "n_changepoints": best_k,
        "changepoint_date": primary_date,
        "changepoint_dates": knot_dates,
        "pre_vel_mm_yr": round(v0, 3),
        "post_vel_mm_yr": round(post_vel, 3),
        "delta_vel_mm_yr": round(delta_vel, 3),
        "seasonal_amp_mm": round(seasonal_amp, 3),
        "bic_improvement": round(max(0.0, bic0 - best_bic), 2),
        "model_c_r2": round(float(np.clip(r2, 0.0, 1.0)), 3),
        "fitted": best_yhat,
    }


def compute_model_c_changepoints(
    slope_ts: pd.DataFrame,
    min_segment_days: int = 180,
) -> tuple[pd.DataFrame, dict[str, pd.Series]]:
    """Model C: Piecewise-linear velocity change-points & seasonal regression -> ``H_C``."""
    rows: list[dict[str, Any]] = []
    fitted_curves: dict[str, pd.Series] = {}

    for sid in slope_ts.columns:
        series = slope_ts[sid].dropna()
        if len(series) < 12:
            rows.append(
                {
                    SLOPE_ID_COL: str(sid),
                    "n_changepoints": 0,
                    "changepoint_date": None,
                    "pre_vel_mm_yr": 0.0,
                    "post_vel_mm_yr": 0.0,
                    "delta_vel_mm_yr": 0.0,
                    "seasonal_amp_mm": 0.0,
                    "bic_improvement": 0.0,
                    "model_c_r2": 0.0,
                    "H_C": 0.0,
                }
            )
            fitted_curves[str(sid)] = series
            continue

        dates = pd.DatetimeIndex(series.index)
        fit = fit_piecewise_seasonal_series(
            dates, series.to_numpy(dtype=float), min_segment_days=min_segment_days
        )
        fitted_curves[str(sid)] = pd.Series(fit["fitted"], index=dates, name=str(sid))

        eff_vel = max(abs(fit["post_vel_mm_yr"]), abs(fit["pre_vel_mm_yr"])) + 0.75 * abs(
            fit["delta_vel_mm_yr"]
        )
        vel_term = eff_vel / (eff_vel + 8.0)
        cp_boost = (
            0.25
            * (1.0 - np.exp(-fit["bic_improvement"] / 25.0))
            * (abs(fit["delta_vel_mm_yr"]) / (abs(fit["delta_vel_mm_yr"]) + 5.0))
        )
        h_c = float(np.clip(vel_term + cp_boost * (1.0 - vel_term), 0.0, 1.0))

        rows.append(
            {
                SLOPE_ID_COL: str(sid),
                "n_changepoints": fit["n_changepoints"],
                "changepoint_date": fit["changepoint_date"],
                "pre_vel_mm_yr": fit["pre_vel_mm_yr"],
                "post_vel_mm_yr": fit["post_vel_mm_yr"],
                "delta_vel_mm_yr": fit["delta_vel_mm_yr"],
                "seasonal_amp_mm": fit["seasonal_amp_mm"],
                "bic_improvement": fit["bic_improvement"],
                "model_c_r2": fit["model_c_r2"],
                "H_C": round(h_c, 4),
            }
        )

    return pd.DataFrame(rows), fitted_curves


def morlet_cwt(
    x: np.ndarray,
    dt: float,
    dj: float = 0.125,
    omega0: float = 6.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Compute Continuous Wavelet Transform (Morlet) and Cone of Influence via FFT."""
    arr = np.asarray(x, dtype=float)
    n = len(arr)
    std = float(np.std(arr))
    norm = (arr - float(np.mean(arr))) / (std if std > 1e-12 else 1.0)

    n_pad = 1 << int(np.ceil(np.log2(max(2 * n, 8))))
    padded = np.zeros(n_pad, dtype=float)
    padded[:n] = norm
    x_fft = np.fft.fft(padded)

    freqs = np.fft.fftfreq(n_pad, d=dt)
    omega = 2.0 * np.pi * freqs
    pos_mask = omega > 0.0

    fourier_factor = (4.0 * np.pi) / (omega0 + np.sqrt(2.0 + omega0**2))
    s0 = 2.0 * dt
    max_scale = max(s0 * 2.0, (n * dt) / (2.0 * np.sqrt(2.0)))
    j_max = max(4, int(np.floor(np.log2(max_scale / s0) / dj)))
    scales = s0 * (2.0 ** (np.arange(j_max + 1) * dj))
    periods = scales * fourier_factor

    wave = np.zeros((len(scales), n), dtype=np.complex128)
    for idx, s in enumerate(scales):
        expnt = -0.5 * ((s * omega - omega0) ** 2)
        norm_const = np.sqrt(2.0 * np.pi * s / dt) * (np.pi**-0.25)
        daughter = np.where(pos_mask, norm_const * np.exp(expnt), 0.0)
        conv = np.fft.ifft(x_fft * daughter)
        wave[idx, :] = conv[:n]

    # Distance to edges in time units (Torrence & Compo 1998)
    edge_dist = np.minimum(np.arange(n) + 0.5, n - 0.5 - np.arange(n)) * dt
    coi_periods = fourier_factor * (edge_dist / np.sqrt(2.0))
    return wave, scales, periods, coi_periods


def _smooth_wavelet(
    arr: np.ndarray,
    scales: np.ndarray,
    dt: float,
    dj: float,
    c_delta_scale: float = 0.6,
) -> np.ndarray:
    """Smooth wavelet power/cross-spectrum in time (Gaussian) and scale (boxcar)."""
    n_scales, n_t = arr.shape
    time_smoothed = np.empty_like(arr)

    ones_vec = np.ones(n_t, dtype=float)
    for j, s in enumerate(scales):
        sigma_samples = max(s / dt, 0.5)
        half_w = min(n_t - 1, int(np.ceil(3.0 * sigma_samples)))
        k_grid = np.arange(-half_w, half_w + 1, dtype=float) * dt
        kernel = np.exp(-0.5 * (k_grid / max(s, dt)) ** 2)
        kernel /= kernel.sum()

        sl = slice(half_w, half_w + n_t)
        ones_s = np.convolve(ones_vec, kernel, mode="full")[sl]
        if np.iscomplexobj(arr):
            real_s = np.convolve(arr[j].real, kernel, mode="full")[sl]
            imag_s = np.convolve(arr[j].imag, kernel, mode="full")[sl]
            time_smoothed[j] = (real_s + 1j * imag_s) / np.maximum(ones_s, 1e-12)
        else:
            val_s = np.convolve(arr[j], kernel, mode="full")[sl]
            time_smoothed[j] = val_s / np.maximum(ones_s, 1e-12)

    scale_width = max(1, int(round(c_delta_scale / dj)))
    if scale_width <= 1:
        return time_smoothed

    out = np.empty_like(time_smoothed)
    half_s = scale_width // 2
    for j in range(n_scales):
        lo = max(0, j - half_s)
        hi = min(n_scales, j + half_s + 1)
        out[j] = np.mean(time_smoothed[lo:hi], axis=0)
    return out


def _ar1_alpha(x: np.ndarray) -> float:
    arr = np.asarray(x, dtype=float)
    if len(arr) < 4 or np.std(arr) < 1e-12:
        return 0.0
    corr = float(np.corrcoef(arr[:-1], arr[1:])[0, 1])
    if not np.isfinite(corr):
        return 0.0
    return float(np.clip(corr, -0.95, 0.95))


def _simulate_ar1(n: int, alpha: float, rng: np.random.Generator) -> np.ndarray:
    eps = rng.normal(0.0, 1.0, size=n)
    out = np.empty(n, dtype=float)
    out[0] = eps[0]
    scale = float(np.sqrt(max(1.0 - alpha**2, 1e-6)))
    for i in range(1, n):
        out[i] = alpha * out[i - 1] + scale * eps[i]
    return out


def wavelet_transform_coherence(
    x: np.ndarray,
    y: np.ndarray,
    dt: float = 6.0,
    dj: float = 0.125,
    omega0: float = 6.0,
    n_surrogates: int = 40,
    seed: int = 42,
) -> dict[str, Any]:
    """Compute Grinsted et al. (2004) Wavelet Transform Coherence (WTC) between x and y."""
    x_arr = np.asarray(x, dtype=float)
    y_arr = np.asarray(y, dtype=float)
    if len(x_arr) != len(y_arr):
        raise ValueError("Input arrays for WTC must have identical lengths.")

    wx, scales, periods, coi = morlet_cwt(x_arr, dt=dt, dj=dj, omega0=omega0)
    wy, _, _, _ = morlet_cwt(y_arr, dt=dt, dj=dj, omega0=omega0)

    wxy = wx * np.conj(wy)
    inv_s = 1.0 / scales[:, None]

    s_xy = _smooth_wavelet(inv_s * wxy, scales, dt, dj)
    s_xx = np.maximum(_smooth_wavelet(inv_s * (np.abs(wx) ** 2), scales, dt, dj), 1e-12)
    s_yy = np.maximum(_smooth_wavelet(inv_s * (np.abs(wy) ** 2), scales, dt, dj), 1e-12)

    wtc = np.clip((np.abs(s_xy) ** 2) / (s_xx * s_yy), 0.0, 1.0)
    phase = np.angle(s_xy)

    # AR(1) Monte Carlo 95% significance threshold per scale
    ax = _ar1_alpha(x_arr)
    ay = _ar1_alpha(y_arr)
    n = len(x_arr)
    rng = np.random.default_rng(seed)

    if n_surrogates > 0:
        surr_wtc = np.empty((n_surrogates, len(scales), n), dtype=float)
        for k in range(n_surrogates):
            sx = _simulate_ar1(n, ax, rng)
            sy = _simulate_ar1(n, ay, rng)
            wsx, _, _, _ = morlet_cwt(sx, dt=dt, dj=dj, omega0=omega0)
            wsy, _, _, _ = morlet_cwt(sy, dt=dt, dj=dj, omega0=omega0)
            wsxy = _smooth_wavelet(inv_s * (wsx * np.conj(wsy)), scales, dt, dj)
            wsxx = np.maximum(
                _smooth_wavelet(inv_s * (np.abs(wsx) ** 2), scales, dt, dj), 1e-12
            )
            wsyy = np.maximum(
                _smooth_wavelet(inv_s * (np.abs(wsy) ** 2), scales, dt, dj), 1e-12
            )
            surr_wtc[k] = np.clip((np.abs(wsxy) ** 2) / (wsxx * wsyy), 0.0, 1.0)
        sig95_per_scale = np.percentile(surr_wtc, 95, axis=(0, 2))
    else:
        sig95_per_scale = np.full(len(scales), 0.70, dtype=float)

    sig95 = sig95_per_scale[:, None]
    in_coi = periods[:, None] <= coi[None, :]
    band_mask = (periods >= 14.0) & (periods <= min(540.0, 0.45 * n * dt))
    if not np.any(band_mask):
        band_mask = np.ones(len(periods), dtype=bool)
    valid_mask = in_coi & band_mask[:, None]

    if not np.any(valid_mask):
        valid_mask = in_coi if np.any(in_coi) else np.ones_like(wtc, dtype=bool)

    sig_mask = valid_mask & (wtc >= sig95)
    valid_vals = wtc[valid_mask]
    max_coherence = float(np.percentile(valid_vals, 98)) if len(valid_vals) else 0.0
    sig_frac = float(np.sum(sig_mask) / max(np.sum(valid_mask), 1))

    # Dominant period & causal lag where x leads y
    target_mask = sig_mask if np.any(sig_mask) else valid_mask
    masked_wtc = np.where(target_mask, wtc, -1.0)
    peak_s, peak_t = np.unravel_index(int(np.argmax(masked_wtc)), wtc.shape)
    dom_period = float(periods[peak_s])

    # Circular mean phase across significant cells near peak scale
    near_peak = target_mask & (np.abs(np.log2(periods[:, None] / dom_period)) <= 0.5)
    mean_ang = float(np.angle(np.mean(np.exp(1j * phase[near_peak]))))
    # Map phase in (-pi, pi] to positive lag in [0, T/2] when aligned, or |phase|*T/(2*pi)
    lag_days = float((mean_ang % (2.0 * np.pi)) * dom_period / (2.0 * np.pi))
    if lag_days > 0.5 * dom_period:
        lag_days = dom_period - lag_days

    return {
        "wtc": wtc,
        "xwt_power": np.abs(wxy),
        "phase": phase,
        "scales": scales,
        "periods": periods,
        "coi": coi,
        "sig95": sig95_per_scale,
        "in_coi": in_coi,
        "max_wtc_coherence": round(max_coherence, 4),
        "wtc_sig_area_frac": round(sig_frac, 4),
        "dominant_period_days": round(dom_period, 1),
        "dominant_lag_days": round(lag_days, 1),
    }


def lagged_hydro_correlation(
    disp_rate: np.ndarray,
    hydro_series: np.ndarray,
    max_lag_days: int = 90,
    dt_days: int = 6,
) -> dict[str, Any]:
    """Compute causal lagged Pearson & Spearman correlation (hydro leads displacement rate)."""
    r = np.asarray(disp_rate, dtype=float)
    h = np.asarray(hydro_series, dtype=float)
    max_k = min(max(0, int(max_lag_days // dt_days)), max(0, len(r) - 10))

    best_abs = -1.0
    best_r = 0.0
    best_rho = 0.0
    best_lag_days = 0
    curve: list[tuple[int, float]] = []

    for k in range(0, max_k + 1):
        h_lag = h[: len(h) - k] if k > 0 else h
        r_cur = r[k:] if k > 0 else r
        if np.std(h_lag) < 1e-12 or np.std(r_cur) < 1e-12:
            pearson_r = 0.0
            spearman_r = 0.0
        else:
            pearson_r = float(np.corrcoef(h_lag, r_cur)[0, 1])
            spearman_r = float(stats.spearmanr(h_lag, r_cur).statistic)
        if not np.isfinite(pearson_r):
            pearson_r = 0.0
        if not np.isfinite(spearman_r):
            spearman_r = 0.0
        curve.append((k * dt_days, pearson_r))
        if abs(pearson_r) > best_abs:
            best_abs = abs(pearson_r)
            best_r = pearson_r
            best_rho = spearman_r
            best_lag_days = k * dt_days

    return {
        "best_lag_corr": round(best_r, 4),
        "best_spearman_rho": round(best_rho, 4),
        "best_lag_days": int(best_lag_days),
        "lag_curve": curve,
    }


def compute_model_d_hydro_wtc(
    slope_ts: pd.DataFrame,
    aligned_hydro: pd.DataFrame | dict[str, pd.DataFrame],
    max_lag_days: int = 90,
    n_surrogates: int = 40,
    dt_days: int = 6,
    hydro_col: str | None = None,
) -> tuple[pd.DataFrame, dict[str, dict[str, Any]]]:
    """Model D: Lagged rainfall correlation & Wavelet Transform Coherence (WTC) -> ``H_D``."""
    if slope_ts.empty or len(slope_ts.columns) == 0:
        empty_df = pd.DataFrame(
            columns=[
                SLOPE_ID_COL,
                "max_wtc_coherence",
                "wtc_sig_area_frac",
                "dominant_period_days",
                "dominant_lag_days",
                "best_lag_corr",
                "best_lag_days",
                "H_D",
            ]
        )
        return empty_df, {}

    is_per_slope = isinstance(aligned_hydro, dict)
    default_hydro = (
        next(iter(aligned_hydro.values()))
        if (is_per_slope and aligned_hydro)
        else aligned_hydro
    )

    def _reg_hydro_series(df_h: pd.DataFrame) -> pd.Series:
        col = (
            hydro_col
            if (hydro_col is not None and hydro_col in df_h.columns)
            else ("rain_cum_30d" if "rain_cum_30d" in df_h.columns else "precip_mm")
        )
        return df_h[col]

    hydro_cache: dict[int, pd.Series] = {}
    rows: list[dict[str, Any]] = []
    details: dict[str, dict[str, Any]] = {}

    for sid in slope_ts.columns:
        sid_str = str(sid)
        h_df = (
            aligned_hydro.get(sid_str, default_hydro)
            if is_per_slope
            else aligned_hydro
        )
        cache_key = id(h_df)
        if cache_key not in hydro_cache:
            hydro_cache[cache_key] = _reg_hydro_series(h_df)
        h_series = hydro_cache[cache_key]

        s_raw = slope_ts[sid].dropna()
        if len(s_raw) < 18:
            rows.append(
                {
                    SLOPE_ID_COL: sid_str,
                    "max_wtc_coherence": 0.0,
                    "wtc_sig_area_frac": 0.0,
                    "dominant_period_days": np.nan,
                    "dominant_lag_days": 0.0,
                    "best_lag_corr": 0.0,
                    "best_lag_days": 0,
                    "H_D": 0.0,
                }
            )
            continue

        s_reg_dates = pd.date_range(
            s_raw.index.min(), s_raw.index.max(), freq=f"{dt_days}D", name="date"
        )
        hydro_reg = (
            h_series.reindex(s_reg_dates.union(h_series.index))
            .interpolate(method="time", limit_direction="both")
            .reindex(s_reg_dates)
            .to_numpy(dtype=float)
        )
        s_reg = (
            s_raw.reindex(s_reg_dates.union(s_raw.index))
            .interpolate(method="time", limit_direction="both")
            .reindex(s_reg_dates)
            .to_numpy(dtype=float)
        )

        # Orient displacement along primary motion direction and compute smoothed creep rate
        sign = -1.0 if (s_reg[-1] - s_reg[0]) <= 0.0 else 1.0
        oriented = sign * s_reg
        # Smooth 3-sample (~18-day) velocity in mm/yr + detrended residual for reversible heave
        rate = np.gradient(oriented, dt_days / 365.25)
        rate_smooth = pd.Series(rate).rolling(3, center=True, min_periods=1).mean().to_numpy()

        lag_rate = lagged_hydro_correlation(rate_smooth, hydro_reg, max_lag_days, dt_days)
        wtc_rate = wavelet_transform_coherence(
            hydro_reg, rate_smooth, dt=float(dt_days), n_surrogates=n_surrogates
        )

        # Also evaluate detrended reversible hydro-elastic response; retain stronger signal
        t_idx = np.arange(len(oriented), dtype=float)
        coef = np.polyfit(t_idx, oriented, 1)
        detrended = oriented - np.polyval(coef, t_idx)
        lag_disp = lagged_hydro_correlation(detrended, hydro_reg, max_lag_days, dt_days)
        wtc_disp = wavelet_transform_coherence(
            hydro_reg, detrended, dt=float(dt_days), n_surrogates=n_surrogates
        )

        use_disp = (
            wtc_disp["wtc_sig_area_frac"] > wtc_rate["wtc_sig_area_frac"]
            and abs(lag_disp["best_lag_corr"]) > abs(lag_rate["best_lag_corr"])
        )
        best_wtc = wtc_disp if use_disp else wtc_rate
        best_lag = lag_disp if use_disp else lag_rate

        # Calibrated Model D score combining significant WTC area, peak WTC, and lagged corr
        coh_score = best_wtc["max_wtc_coherence"]
        sig_score = min(1.0, best_wtc["wtc_sig_area_frac"] / 0.35)
        corr_score = abs(best_lag["best_lag_corr"])
        # Gate by displacement amplitude so pure noise on stable zero-motion slopes stays low
        disp_range = float(np.percentile(np.abs(oriented - oriented[0]), 95))
        activity_gate = float(disp_range / (disp_range + 4.0))

        raw_hydro = 0.40 * coh_score + 0.35 * sig_score + 0.25 * corr_score
        h_d = float(np.clip(raw_hydro * (0.35 + 0.65 * activity_gate), 0.0, 1.0))

        details[sid_str] = {
            **best_wtc,
            "dates": s_reg_dates,
            "lag_info": best_lag,
            "mode": "detrended_elastic" if use_disp else "creep_rate",
        }
        rows.append(
            {
                SLOPE_ID_COL: sid_str,
                "max_wtc_coherence": best_wtc["max_wtc_coherence"],
                "wtc_sig_area_frac": best_wtc["wtc_sig_area_frac"],
                "dominant_period_days": best_wtc["dominant_period_days"],
                "dominant_lag_days": best_wtc["dominant_lag_days"],
                "best_lag_corr": best_lag["best_lag_corr"],
                "best_lag_days": best_lag["best_lag_days"],
                "H_D": round(h_d, 4),
            }
        )

    return pd.DataFrame(rows), details


def build_slope_hazards_table(
    slope_meta: pd.DataFrame,
    model_b: pd.DataFrame,
    model_c: pd.DataFrame,
    model_d: pd.DataFrame,
    allow_null_ha: bool = True,
) -> pd.DataFrame:
    """Assemble and contract-validate the shared ``slope_hazards`` table."""
    meta = slope_meta.copy()
    meta[SLOPE_ID_COL] = meta[SLOPE_ID_COL].astype(str).str.strip()

    def _prep_mod(df_m: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
        if df_m.empty or SLOPE_ID_COL not in df_m.columns:
            return pd.DataFrame(columns=[SLOPE_ID_COL, *cols])
        out = df_m.copy()
        out[SLOPE_ID_COL] = out[SLOPE_ID_COL].astype(str).str.strip()
        return out

    mb = _prep_mod(model_b, ["mean_vel_mm_yr", "H_B"])
    mc = _prep_mod(model_c, ["n_changepoints", "changepoint_date", "delta_vel_mm_yr", "H_C"])
    md = _prep_mod(model_d, ["max_wtc_coherence", "dominant_lag_days", "H_D"])

    merged = (
        meta.merge(mb, on=SLOPE_ID_COL, how="left")
        .merge(mc, on=SLOPE_ID_COL, how="left")
        .merge(md, on=SLOPE_ID_COL, how="left")
    )
    if "H_A" not in merged.columns:
        merged["H_A"] = np.nan
    merged["n_egms_points"] = (
        pd.to_numeric(merged["n_egms_points"], errors="coerce").fillna(0).astype(int)
    )
    if "insar_coverage" not in merged.columns:
        merged["insar_coverage"] = np.where(
            merged["n_egms_points"] > 0, "egms_observed", "prior_fallback"
        )

    # Canopy-occluded units (n_egms_points == 0) retain static terrain prior H_A for Models B-D
    prior = pd.to_numeric(merged["H_A"], errors="coerce").fillna(0.0).clip(0.0, 1.0)
    for col in ("H_B", "H_C", "H_D"):
        merged[col] = pd.to_numeric(merged[col], errors="coerce").fillna(prior).round(4)

    if "n_changepoints" in merged.columns:
        merged["n_changepoints"] = (
            pd.to_numeric(merged["n_changepoints"], errors="coerce").fillna(0).astype(int)
        )

    front_cols = [
        SLOPE_ID_COL,
        "slope_label",
        "n_egms_points",
        "insar_coverage",
        *MODEL_HAZARD_COLS,
        "mean_vel_mm_yr",
        "max_wtc_coherence",
        "dominant_lag_days",
    ]
    other_cols = [c for c in merged.columns if c not in set(front_cols)]
    ordered = merged[[c for c in front_cols if c in merged.columns] + other_cols].copy()

    ordered["_has_egms"] = (ordered["n_egms_points"] > 0).astype(int)
    ordered = (
        ordered.sort_values(
            by=["_has_egms", "H_D", "H_C", "H_A", SLOPE_ID_COL],
            ascending=[False, False, False, False, True],
        )
        .drop(columns=["_has_egms"])
        .reset_index(drop=True)
    )

    validate_slope_hazards(ordered, allow_null_ha=allow_null_ha)
    return ordered


def _pairwise_rank_stats(
    df: pd.DataFrame,
    left_col: str,
    right_col: str,
    top_k: int = 5,
) -> dict[str, Any]:
    sub = df[[SLOPE_ID_COL, left_col, right_col]].dropna()
    n = len(sub)
    if n < 2:
        return {
            "n_slopes": n,
            "spearman_rho": np.nan,
            "kendall_tau": np.nan,
            "top_k": n,
            "top_k_overlap": np.nan,
        }

    lhs = sub[left_col].to_numpy(dtype=float)
    rhs = sub[right_col].to_numpy(dtype=float)
    if np.std(lhs) < 1e-12 or np.std(rhs) < 1e-12:
        rho = np.nan
        tau = np.nan
    else:
        rho = round(float(stats.spearmanr(lhs, rhs).statistic), 4)
        tau = round(float(stats.kendalltau(lhs, rhs).statistic), 4)

    k = min(top_k, n)
    top_l = set(
        sub.sort_values([left_col, SLOPE_ID_COL], ascending=[False, True]).head(k)[SLOPE_ID_COL]
    )
    top_r = set(
        sub.sort_values([right_col, SLOPE_ID_COL], ascending=[False, True]).head(k)[SLOPE_ID_COL]
    )
    overlap = round(len(top_l & top_r) / float(k), 4)
    return {
        "n_slopes": n,
        "spearman_rho": rho,
        "kendall_tau": tau,
        "top_k": k,
        "top_k_overlap": overlap,
    }


def evaluate_model_sensitivity(
    slope_ts: pd.DataFrame,
    era5_daily: pd.DataFrame,
    hazards_df: pd.DataFrame,
    windows_days: Sequence[int] = (7, 14, 30, 60, 90),
    n_surrogates: int = 20,
    max_lag_days: int = 90,
    hydro_by_slope: dict[str, pd.DataFrame] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compare Models A-D rank agreement and evaluate Model D rainfall-window sensitivity."""
    obs_df = hazards_df.loc[hazards_df["n_egms_points"] > 0].copy()
    comp_rows: list[dict[str, Any]] = []
    scopes = [("egms_observed", obs_df), ("all_slopes", hazards_df)]
    for scope_name, frame in scopes:
        for left, right in combinations(MODEL_HAZARD_COLS, 2):
            if left not in frame.columns or right not in frame.columns:
                continue
            row_stats = _pairwise_rank_stats(frame, left, right, top_k=5)
            comp_rows.append(
                {
                    "scope": scope_name,
                    "model_left": left,
                    "model_right": right,
                    **row_stats,
                }
            )
    model_comparison = pd.DataFrame(comp_rows)

    if slope_ts.empty or len(slope_ts.columns) == 0:
        empty_sens = pd.DataFrame(
            columns=[
                "window_days",
                SLOPE_ID_COL,
                "H_D",
                "max_wtc_coherence",
                "dominant_lag_days",
                "spearman_vs_30d",
                "mean_window_h_d",
            ]
        )
        return model_comparison, empty_sens

    if hydro_by_slope is not None and hydro_by_slope:
        hydro_input: pd.DataFrame | dict[str, pd.DataFrame] = hydro_by_slope
    else:
        hydro_input = align_rainfall_to_revisits(
            era5_daily, pd.DatetimeIndex(slope_ts.index), windows_days=windows_days
        )

    per_window_tables: dict[int, pd.DataFrame] = {}
    for w in windows_days:
        w_int = int(w)
        mod_d_w, _ = compute_model_d_hydro_wtc(
            slope_ts,
            hydro_input,
            max_lag_days=max_lag_days,
            n_surrogates=n_surrogates,
            hydro_col=f"rain_cum_{w_int}d",
        )
        per_window_tables[w_int] = mod_d_w.set_index(SLOPE_ID_COL)

    base_w = 30 if 30 in per_window_tables else int(windows_days[0])
    base_hd = per_window_tables[base_w]["H_D"]

    sens_rows: list[dict[str, Any]] = []
    for w_int, df_w in per_window_tables.items():
        cur_hd = df_w["H_D"].reindex(base_hd.index)
        if len(cur_hd) >= 2 and cur_hd.std() > 1e-12 and base_hd.std() > 1e-12:
            rho_vs_base = round(float(stats.spearmanr(base_hd, cur_hd).statistic), 4)
        else:
            rho_vs_base = 1.0 if w_int == base_w else np.nan
        mean_hd = round(float(cur_hd.mean()), 4)
        for sid, row in df_w.iterrows():
            sens_rows.append(
                {
                    "window_days": w_int,
                    SLOPE_ID_COL: str(sid),
                    "H_D": float(row["H_D"]),
                    "max_wtc_coherence": float(row["max_wtc_coherence"]),
                    "wtc_sig_area_frac": float(row["wtc_sig_area_frac"]),
                    "dominant_lag_days": float(row["dominant_lag_days"]),
                    "spearman_vs_30d": rho_vs_base,
                    "mean_window_h_d": mean_hd,
                }
            )

    window_sensitivity = pd.DataFrame(sens_rows)
    return model_comparison, window_sensitivity


def aggregate_l2b_multitrack_by_slope_unit(
    l2b_by_track: dict[str, pd.DataFrame],
    slope_units: pd.DataFrame | Path | str,
    boundary_buffer_m: float = 50.0,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Aggregate per-track EGMS L2B scatterers onto hillslope units without mixing orbits."""
    su_gdf = load_slope_units(slope_units)
    su_metric = (
        su_gdf.to_crs("EPSG:3844")
        if (su_gdf.crs is None or su_gdf.crs.is_geographic)
        else su_gdf.copy()
    )
    all_sids = su_metric[SLOPE_ID_COL].astype(str).str.strip().tolist()

    per_track_meta: dict[str, pd.DataFrame] = {}
    per_track_ts: dict[str, pd.DataFrame] = {}
    track_comp_rows: list[dict[str, Any]] = []

    for track in sorted(l2b_by_track.keys()):
        df_tr = l2b_by_track[track]
        if df_tr.empty:
            continue
        orbit = (
            str(df_tr["orbit"].iloc[0])
            if "orbit" in df_tr.columns and df_tr["orbit"].notna().any()
            else "UNKNOWN"
        )
        meta_tr, ts_tr = aggregate_by_slope_unit(
            df_tr, slope_units=su_metric, boundary_buffer_m=boundary_buffer_m
        )
        per_track_meta[track] = meta_tr.set_index(SLOPE_ID_COL)
        per_track_ts[track] = ts_tr

        for sid in ts_tr.columns:
            sid_str = str(sid)
            s_valid = ts_tr[sid].dropna()
            if len(s_valid) < 3:
                core_vel = 0.0
            else:
                t_yr = _years_from_index(pd.DatetimeIndex(s_valid.index))
                core_vel = float(stats.linregress(t_yr, s_valid.to_numpy(dtype=float)).slope)
            mrow = per_track_meta[track].loc[sid_str]
            track_comp_rows.append(
                {
                    SLOPE_ID_COL: sid_str,
                    "track": track,
                    "orbit": orbit,
                    "n_points": int(mrow["n_egms_points"]),
                    "n_core_points": int(mrow["n_core_points"]),
                    "core_vel_mm_yr": round(core_vel, 3),
                    "unit_mean_vel_mm_yr": (
                        float(mrow["unit_mean_vel_mm_yr"])
                        if pd.notna(mrow["unit_mean_vel_mm_yr"])
                        else np.nan
                    ),
                    "max_vel_mm_yr": (
                        float(mrow["max_vel_mm_yr"]) if pd.notna(mrow["max_vel_mm_yr"]) else np.nan
                    ),
                    "mean_coherence": (
                        float(mrow["mean_coherence"])
                        if pd.notna(mrow["mean_coherence"])
                        else np.nan
                    ),
                    "mean_rmse_mm": (
                        float(mrow["mean_rmse_mm"]) if pd.notna(mrow["mean_rmse_mm"]) else np.nan
                    ),
                    "n_epochs": int(len(s_valid)),
                }
            )

    track_comp_df = pd.DataFrame(track_comp_rows)
    if not track_comp_df.empty:
        track_comp_df = track_comp_df.sort_values(
            [SLOPE_ID_COL, "n_points", "track"], ascending=[True, False, True]
        ).reset_index(drop=True)

    # Select representative track per slope_id
    selected_series: dict[str, pd.Series] = {}
    meta_rows: list[dict[str, Any]] = []

    base_meta = next(iter(per_track_meta.values())).copy() if per_track_meta else None
    if base_meta is None:
        empty_ts = pd.DataFrame(index=pd.DatetimeIndex([], name="date"))
        return pd.DataFrame(), empty_ts, track_comp_df

    for sid in all_sids:
        cand = (
            track_comp_df[track_comp_df[SLOPE_ID_COL] == sid].copy()
            if not track_comp_df.empty
            else pd.DataFrame()
        )
        if cand.empty:
            brow = base_meta.loc[sid]
            meta_rows.append(
                {
                    SLOPE_ID_COL: sid,
                    "slope_label": str(brow["slope_label"]),
                    "n_egms_points": 0,
                    "n_core_points": 0,
                    "insar_coverage": "prior_fallback",
                    "centroid_lon": float(brow["centroid_lon"]),
                    "centroid_lat": float(brow["centroid_lat"]),
                    "mean_coherence": np.nan,
                    "mean_rmse_mm": np.nan,
                    "vel_u_mm_yr": np.nan,
                    "vel_e_mm_yr": np.nan,
                    "unit_mean_vel_mm_yr": np.nan,
                    "max_vel_mm_yr": np.nan,
                    "H_A": float(brow["H_A"]) if pd.notna(brow["H_A"]) else np.nan,
                    "l2b_best_track": None,
                    "l2b_orbit": None,
                    "l2b_n_tracks": 0,
                    "l2b_vel_mm_yr": np.nan,
                }
            )
            continue

        well_supported = cand[cand["n_points"] >= 3]
        pool = well_supported if not well_supported.empty else cand
        pool = pool.copy()
        pool["_abs_vel"] = pool["core_vel_mm_yr"].abs()
        pool["_rmse_sort"] = pool["mean_rmse_mm"].fillna(99.0)
        if float(pool["_abs_vel"].max()) >= 3.0:
            pool = pool.sort_values(
                ["_abs_vel", "n_points", "_rmse_sort"], ascending=[False, False, True]
            )
        else:
            pool = pool.sort_values(
                ["n_points", "_rmse_sort", "_abs_vel"], ascending=[False, True, False]
            )
        winner = pool.iloc[0]
        win_track = str(winner["track"])
        wrow = per_track_meta[win_track].loc[sid]

        selected_series[sid] = per_track_ts[win_track][sid].dropna()
        meta_rows.append(
            {
                SLOPE_ID_COL: sid,
                "slope_label": str(wrow["slope_label"]),
                "n_egms_points": int(cand["n_points"].sum()),
                "n_core_points": int(wrow["n_core_points"]),
                "insar_coverage": "egms_l2b_los",
                "centroid_lon": float(wrow["centroid_lon"]),
                "centroid_lat": float(wrow["centroid_lat"]),
                "mean_coherence": (
                    float(wrow["mean_coherence"]) if pd.notna(wrow["mean_coherence"]) else np.nan
                ),
                "mean_rmse_mm": (
                    float(wrow["mean_rmse_mm"]) if pd.notna(wrow["mean_rmse_mm"]) else np.nan
                ),
                "vel_u_mm_yr": np.nan,
                "vel_e_mm_yr": np.nan,
                "unit_mean_vel_mm_yr": (
                    float(wrow["unit_mean_vel_mm_yr"])
                    if pd.notna(wrow["unit_mean_vel_mm_yr"])
                    else np.nan
                ),
                "max_vel_mm_yr": (
                    float(cand["max_vel_mm_yr"].max())
                    if cand["max_vel_mm_yr"].notna().any()
                    else np.nan
                ),
                "H_A": float(wrow["H_A"]) if pd.notna(wrow["H_A"]) else np.nan,
                "l2b_best_track": win_track,
                "l2b_orbit": str(winner["orbit"]),
                "l2b_n_tracks": int(len(cand)),
                "l2b_vel_mm_yr": round(float(winner["core_vel_mm_yr"]), 3),
            }
        )

    l2b_meta = pd.DataFrame(meta_rows).sort_values(SLOPE_ID_COL).reset_index(drop=True)
    l2b_ts = pd.DataFrame(selected_series).sort_index()
    l2b_ts.index.name = "date"
    return l2b_meta, l2b_ts, track_comp_df


def build_hybrid_l3_l2b_inputs(
    l3_meta: pd.DataFrame,
    l3_ts: pd.DataFrame,
    l2b_meta: pd.DataFrame,
    l2b_ts: pd.DataFrame,
    min_l3_points: int = 10,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Fuse L3 2D slope coverage with ~20 m L2B densification on L3-occluded/sparse units."""
    l3_idx = l3_meta.copy()
    l3_idx[SLOPE_ID_COL] = l3_idx[SLOPE_ID_COL].astype(str)
    l3_idx = l3_idx.set_index(SLOPE_ID_COL)

    l2b_idx = l2b_meta.copy()
    l2b_idx[SLOPE_ID_COL] = l2b_idx[SLOPE_ID_COL].astype(str)
    l2b_idx = l2b_idx.set_index(SLOPE_ID_COL)

    hybrid_rows: list[dict[str, Any]] = []
    hybrid_series: dict[str, pd.Series] = {}
    comp_rows: list[dict[str, Any]] = []

    for sid in l3_idx.index:
        r3 = l3_idx.loc[sid]
        has_l2b_row = sid in l2b_idx.index
        r2 = l2b_idx.loc[sid] if has_l2b_row else None

        n_l3 = int(r3["n_egms_points"])
        n_l2b = int(r2["n_egms_points"]) if r2 is not None else 0

        l3_core_vel = np.nan
        if sid in l3_ts.columns:
            s3 = l3_ts[sid].dropna()
            if len(s3) >= 3:
                t3 = _years_from_index(pd.DatetimeIndex(s3.index))
                l3_core_vel = round(float(stats.linregress(t3, s3.to_numpy(dtype=float)).slope), 3)

        l2b_vel = (
            float(r2["l2b_vel_mm_yr"])
            if r2 is not None and pd.notna(r2.get("l2b_vel_mm_yr"))
            else np.nan
        )
        l2b_track = r2.get("l2b_best_track") if r2 is not None else None
        l2b_orbit = r2.get("l2b_orbit") if r2 is not None else None
        l2b_n_tracks = int(r2.get("l2b_n_tracks") or 0) if r2 is not None else 0

        if n_l3 >= min_l3_points and sid in l3_ts.columns:
            row = r3.to_dict()
            row[SLOPE_ID_COL] = sid
            row["insar_coverage"] = "egms_l3_2d"
            row["primary_egms_product"] = "L3_COMBINED_2D"
            hybrid_series[sid] = l3_ts[sid].dropna()
        elif n_l2b > 0 and sid in l2b_ts.columns:
            row = r2.to_dict()
            row[SLOPE_ID_COL] = sid
            row["insar_coverage"] = "egms_l2b_densified"
            row["primary_egms_product"] = f"L2B_LOS_T{l2b_track}_{l2b_orbit}"
            hybrid_series[sid] = l2b_ts[sid].dropna()
        elif n_l3 > 0 and sid in l3_ts.columns:
            row = r3.to_dict()
            row[SLOPE_ID_COL] = sid
            row["insar_coverage"] = "egms_l3_2d"
            row["primary_egms_product"] = "L3_COMBINED_2D"
            hybrid_series[sid] = l3_ts[sid].dropna()
        else:
            row = r3.to_dict()
            row[SLOPE_ID_COL] = sid
            row["insar_coverage"] = "prior_fallback"
            row["primary_egms_product"] = "NONE_PRIOR_FALLBACK"

        row["n_l3_points"] = n_l3
        row["n_l2b_points"] = n_l2b
        row["l2b_best_track"] = l2b_track
        row["l2b_orbit"] = l2b_orbit
        row["l2b_n_tracks"] = l2b_n_tracks
        row["l2b_vel_mm_yr"] = l2b_vel
        hybrid_rows.append(row)

        comp_rows.append(
            {
                SLOPE_ID_COL: sid,
                "slope_label": str(row.get("slope_label") or sid),
                "H_A": float(row["H_A"]) if pd.notna(row.get("H_A")) else np.nan,
                "n_l3_points": n_l3,
                "l3_core_vel_mm_yr": l3_core_vel,
                "n_l2b_points": n_l2b,
                "l2b_n_tracks": l2b_n_tracks,
                "l2b_best_track": l2b_track,
                "l2b_orbit": l2b_orbit,
                "l2b_core_vel_mm_yr": l2b_vel,
                "selected_source": row["insar_coverage"],
            }
        )

    hybrid_meta = pd.DataFrame(hybrid_rows).sort_values(SLOPE_ID_COL).reset_index(drop=True)
    hybrid_ts = pd.DataFrame(hybrid_series).sort_index()
    hybrid_ts.index.name = "date"
    l2b_vs_l3_df = pd.DataFrame(comp_rows).sort_values(
        ["n_l2b_points", "n_l3_points"], ascending=[False, False]
    ).reset_index(drop=True)
    return hybrid_meta, hybrid_ts, l2b_vs_l3_df

"""Slope-unit temporal aggregation and Hazard Models B, C, and D.

- Model B: Mean InSAR velocity per ``slope_id``
- Model C: Piecewise-linear velocity change-points & seasonal regression
- Model D: Lagged rainfall correlation & Wavelet Transform Coherence (WTC / XWT)
"""

from __future__ import annotations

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

_BICAZ_LOCALITIES: tuple[tuple[str, float, float], ...] = (
    ("Poiana Largului", 25.967, 47.108),
    ("Ceahlău / Schitu", 25.975, 47.039),
    ("Hangu / Ruginești", 26.067, 47.034),
    ("Buhalnița / Potoci", 26.049, 46.998),
    ("Chirițeni / E. Shore", 26.096, 46.999),
    ("Izvorul Alb", 26.074, 46.968),
    ("Bicaz Dam", 26.098, 46.942),
    ("Bicaz / Tașca", 26.020, 46.905),
    ("Bicaz Valley E.", 26.175, 46.945),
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
    """Cluster active deformation pixels into provisional ``SU_HS_*`` units + a control unit."""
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
    """Assign provisional DN15 corridor ``slope_id`` bins before Person 2's polygons arrive."""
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


def _spatial_join_slope_units(
    egms_points: pd.DataFrame,
    slope_units: pd.DataFrame | Path | str,
) -> tuple[pd.DataFrame, dict[str, float]]:
    """Join EGMS points onto Person 2's slope polygons and extract optional H_A scores."""
    ha_map: dict[str, float] = {}

    if isinstance(slope_units, (Path, str)):
        try:
            import geopandas as gpd
        except ImportError as exc:
            raise ImportError(
                "geopandas is required to spatially join EGMS points with a slope_units GeoPackage."
            ) from exc
        su_gdf = gpd.read_file(slope_units)
    elif hasattr(slope_units, "geometry"):
        su_gdf = slope_units
    elif isinstance(slope_units, pd.DataFrame) and SLOPE_ID_COL in slope_units.columns:
        if "H_A" in slope_units.columns:
            ha_map = {
                str(r[SLOPE_ID_COL]): float(r["H_A"])
                for _, r in slope_units.iterrows()
                if pd.notna(r["H_A"])
            }
        if SLOPE_ID_COL in egms_points.columns:
            return egms_points.copy(), ha_map
        raise ValueError("Non-spatial slope_units passed, but egms_points lacks slope_id.")
    else:
        raise TypeError("slope_units must be a GeoDataFrame, GeoPackage path, or DataFrame.")

    try:
        import geopandas as gpd
    except ImportError as exc:
        raise ImportError("geopandas is required for spatial join with slope_units.") from exc

    if "H_A" in su_gdf.columns:
        ha_map = {
            str(r[SLOPE_ID_COL]): float(r["H_A"])
            for _, r in su_gdf.iterrows()
            if pd.notna(r["H_A"])
        }

    pts_gdf = gpd.GeoDataFrame(
        egms_points.copy(),
        geometry=gpd.points_from_xy(egms_points["lon"], egms_points["lat"]),
        crs="EPSG:4326",
    )
    if su_gdf.crs is not None and pts_gdf.crs != su_gdf.crs:
        pts_gdf = pts_gdf.to_crs(su_gdf.crs)

    keep_cols = [SLOPE_ID_COL, "geometry"]
    joined = gpd.sjoin(pts_gdf, su_gdf[keep_cols], how="inner", predicate="within")
    joined = pd.DataFrame(joined.drop(columns=["geometry", "index_right"], errors="ignore"))
    return joined, ha_map


def aggregate_by_slope_unit(
    egms_points: pd.DataFrame,
    slope_units: pd.DataFrame | Path | str | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Aggregate QA-filtered EGMS scatterer time series by ``slope_id``.

    Returns ``(slope_meta_df, slope_ts_df)`` where ``slope_ts_df`` has ``DatetimeIndex`` rows
    and one column per ``slope_id``, zero-referenced to each slope's first valid epoch.
    """
    if egms_points.empty:
        raise ValueError("Cannot aggregate an empty EGMS points DataFrame.")

    ha_map: dict[str, float] = {}
    if slope_units is not None:
        pts_with_id, ha_map = _spatial_join_slope_units(egms_points, slope_units)
    elif SLOPE_ID_COL in egms_points.columns and egms_points[SLOPE_ID_COL].notna().all():
        pts_with_id = egms_points.copy()
        pts_with_id[SLOPE_ID_COL] = pts_with_id[SLOPE_ID_COL].astype(str)
    elif len(egms_points) >= 200:
        pts_with_id = assign_provisional_hotspot_units(egms_points)
    else:
        pts_with_id = assign_provisional_corridor_units(egms_points)

    if pts_with_id.empty:
        raise ValueError("No EGMS points matched any slope unit.")

    meta_df, ts_df = split_egms_metadata_and_timeseries(pts_with_id)
    meta_df[SLOPE_ID_COL] = meta_df[SLOPE_ID_COL].astype(str)

    if "rmse" in meta_df.columns and meta_df["rmse"].notna().any():
        rmse_vals = pd.to_numeric(meta_df["rmse"], errors="coerce").fillna(3.0).to_numpy()
        weights_all = 1.0 / np.maximum(rmse_vals, 0.5) ** 2
    else:
        weights_all = np.ones(len(meta_df), dtype=float)
    meta_df["_agg_weight"] = weights_all

    slope_series: dict[str, pd.Series] = {}
    meta_rows: list[dict[str, Any]] = []

    for sid, grp in meta_df.groupby(SLOPE_ID_COL, sort=True):
        pids = grp["pid"].astype(str).tolist()
        sub_ts = ts_df[pids].to_numpy(dtype=float)
        w = grp["_agg_weight"].to_numpy(dtype=float)

        valid_mask = np.isfinite(sub_ts)
        w_mat = np.where(valid_mask, w[None, :], 0.0)
        w_sum = w_mat.sum(axis=1)
        weighted_sum = np.nansum(sub_ts * w_mat, axis=1)
        agg = np.where(w_sum > 0, weighted_sum / np.maximum(w_sum, 1e-12), np.nan)

        first_idx = np.flatnonzero(np.isfinite(agg))
        if len(first_idx):
            agg = agg - agg[first_idx[0]]

        slope_series[str(sid)] = pd.Series(agg, index=ts_df.index, name=str(sid))

        coh_mean = (
            float(pd.to_numeric(grp["temporal_coherence"], errors="coerce").mean())
            if "temporal_coherence" in grp.columns
            else np.nan
        )
        rmse_mean = (
            float(pd.to_numeric(grp["rmse"], errors="coerce").mean())
            if "rmse" in grp.columns
            else np.nan
        )
        label = (
            str(grp["slope_label"].iloc[0])
            if "slope_label" in grp.columns and grp["slope_label"].notna().any()
            else str(sid)
        )
        meta_rows.append(
            {
                SLOPE_ID_COL: str(sid),
                "slope_label": label,
                "n_egms_points": int(len(grp)),
                "centroid_lon": float(pd.to_numeric(grp["lon"], errors="coerce").mean()),
                "centroid_lat": float(pd.to_numeric(grp["lat"], errors="coerce").mean()),
                "mean_coherence": round(coh_mean, 3) if np.isfinite(coh_mean) else np.nan,
                "mean_rmse_mm": round(rmse_mean, 3) if np.isfinite(rmse_mean) else np.nan,
                "vel_u_mm_yr": (
                    round(float(pd.to_numeric(grp["vel_u"], errors="coerce").mean()), 2)
                    if "vel_u" in grp.columns
                    else np.nan
                ),
                "vel_e_mm_yr": (
                    round(float(pd.to_numeric(grp["vel_e"], errors="coerce").mean()), 2)
                    if "vel_e" in grp.columns
                    else np.nan
                ),
                "H_A": ha_map.get(str(sid), np.nan),
            }
        )

    slope_meta = pd.DataFrame(meta_rows).sort_values(SLOPE_ID_COL).reset_index(drop=True)
    slope_ts = pd.DataFrame(slope_series, index=ts_df.index)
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
    aligned_hydro: pd.DataFrame,
    max_lag_days: int = 90,
    n_surrogates: int = 40,
    dt_days: int = 6,
) -> tuple[pd.DataFrame, dict[str, dict[str, Any]]]:
    """Model D: Lagged rainfall correlation & Wavelet Transform Coherence (WTC) -> ``H_D``."""
    reg_dates = pd.date_range(
        slope_ts.index.min(), slope_ts.index.max(), freq=f"{dt_days}D", name="date"
    )
    hydro_col = "rain_cum_30d" if "rain_cum_30d" in aligned_hydro.columns else "precip_mm"
    hydro_reg = (
        aligned_hydro[hydro_col]
        .reindex(reg_dates.union(aligned_hydro.index))
        .interpolate(method="time", limit_direction="both")
        .reindex(reg_dates)
        .to_numpy(dtype=float)
    )

    rows: list[dict[str, Any]] = []
    details: dict[str, dict[str, Any]] = {}

    for sid in slope_ts.columns:
        s_raw = slope_ts[sid].dropna()
        if len(s_raw) < 18:
            rows.append(
                {
                    SLOPE_ID_COL: str(sid),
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

        s_reg = (
            s_raw.reindex(reg_dates.union(s_raw.index))
            .interpolate(method="time", limit_direction="both")
            .reindex(reg_dates)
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

        details[str(sid)] = {
            **best_wtc,
            "dates": reg_dates,
            "lag_info": best_lag,
            "mode": "detrended_elastic" if use_disp else "creep_rate",
        }
        rows.append(
            {
                SLOPE_ID_COL: str(sid),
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
    merged = (
        slope_meta.merge(model_b, on=SLOPE_ID_COL, how="inner")
        .merge(model_c, on=SLOPE_ID_COL, how="inner")
        .merge(model_d, on=SLOPE_ID_COL, how="inner")
    )
    if "H_A" not in merged.columns:
        merged["H_A"] = np.nan

    front_cols = [
        SLOPE_ID_COL,
        "slope_label",
        "n_egms_points",
        *MODEL_HAZARD_COLS,
        "mean_vel_mm_yr",
        "max_wtc_coherence",
        "dominant_lag_days",
    ]
    other_cols = [c for c in merged.columns if c not in set(front_cols)]
    ordered = merged[[c for c in front_cols if c in merged.columns] + other_cols]

    validate_slope_hazards(ordered, allow_null_ha=allow_null_ha)
    return ordered.sort_values("H_D", ascending=False).reset_index(drop=True)

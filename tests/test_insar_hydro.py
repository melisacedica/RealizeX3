"""Unit and integration tests for InSAR & hydrological signal processing."""

from __future__ import annotations

import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from bicaz_lifeline.contracts import validate_slope_hazards
from bicaz_lifeline.insar_hydro.egms import (
    EGMSQualityConfig,
    combine_l3_vertical_east_west,
    compute_egms_tiles_for_bbox,
    epsg3035_to_wgs84,
    infer_l2b_track_and_orbit,
    load_egms_by_product,
    load_egms_points,
    load_l2b_tracks_for_geometries,
    quality_filter_egms,
    wgs84_to_epsg3035,
)
from bicaz_lifeline.insar_hydro.era5 import align_rainfall_to_revisits, summarize_era5_hydrology
from bicaz_lifeline.insar_hydro.feasibility import (
    evaluate_bicaz_feasibility,
    write_feasibility_report,
)
from bicaz_lifeline.insar_hydro.models import (
    aggregate_by_slope_unit,
    aggregate_l2b_multitrack_by_slope_unit,
    assign_provisional_hotspot_units,
    build_hybrid_l3_l2b_inputs,
    build_slope_hazards_table,
    compute_model_b_velocity,
    compute_model_c_changepoints,
    compute_model_d_hydro_wtc,
    evaluate_model_sensitivity,
    load_slope_units,
)
from bicaz_lifeline.insar_hydro.validation import (
    evaluate_historical_validation,
    evaluate_rehab_corridor_l2b,
)
from bicaz_lifeline.insar_hydro.viz import (
    plot_dual_axis_displacement_rainfall,
    plot_egms_point_map,
    plot_era5_hydrology_overview,
    plot_model_comparison_summary,
    plot_wtc_scalogram,
)


def _make_synthetic_era5(start: str = "2020-01-01", end: str = "2024-12-31") -> pd.DataFrame:
    dates = pd.date_range(start, end, freq="D", name="date")
    t = np.arange(len(dates), dtype=float)
    # Seasonal storm peaks + intermittent spikes
    precip = np.maximum(0.0, 2.5 + 3.0 * np.sin(2.0 * np.pi * t / 365.25))
    precip[(t % 45) < 4] += 18.0
    sm1 = 0.28 + 0.06 * np.sin(2.0 * np.pi * (t - 20.0) / 365.25)
    sm2 = 0.30 + 0.04 * np.sin(2.0 * np.pi * (t - 35.0) / 365.25)
    return pd.DataFrame(
        {
            "precip_mm": precip,
            "soil_moisture_l1": sm1,
            "soil_moisture_l2": sm2,
            "soil_moisture_l3": sm2,
        },
        index=dates,
    )


def test_epsg3035_roundtrip_and_bicaz_tiles() -> None:
    lons = np.array([25.85, 26.035, 26.20])
    lats = np.array([46.88, 47.025, 47.18])
    e_vals, n_vals = wgs84_to_epsg3035(lons, lats)
    lon_back, lat_back = epsg3035_to_wgs84(e_vals, n_vals)

    assert np.max(np.abs(lon_back - lons)) < 1e-6
    assert np.max(np.abs(lat_back - lats)) < 1e-6

    tiles = compute_egms_tiles_for_bbox((25.85, 46.88, 26.20, 47.18))
    assert tiles == ["E55N27", "E55N28"]


def test_load_egms_csv_zip_clip_and_qa_filter(tmp_path: Path) -> None:
    dates = pd.date_range("2020-01-04", "2024-12-20", freq="12D")
    date_cols = [d.strftime("%Y%m%d") for d in dates]

    e_in, n_in = wgs84_to_epsg3035(np.array([26.02, 26.05, 24.50]), np.array([47.01, 47.03, 46.0]))
    rows = []
    specs = [
        ("P_GOOD", e_in[0], n_in[0], 0.85, 1.8),
        ("P_LOW_COH", e_in[1], n_in[1], 0.45, 2.0),
        ("P_OUT_AOI", e_in[2], n_in[2], 0.92, 1.0),
    ]
    for pid, e_v, n_v, coh, rmse in specs:
        row = {
            "pid": pid,
            "easting": e_v,
            "northing": n_v,
            "mean_velocity": -6.5,
            "temporal_coherence": coh,
            "rmse": rmse,
        }
        for i, dc in enumerate(date_cols):
            row[dc] = -0.2 * i
        rows.append(row)

    df = pd.DataFrame(rows)
    csv_path = tmp_path / "EGMS_L2b_E55N27.csv"
    df.to_csv(csv_path, index=False)

    zip_path = tmp_path / "EGMS_L3_UD_E55N27.zip"
    df_l3 = df.drop(columns=["temporal_coherence"]).copy()
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("inner_l3.csv", df_l3.to_csv(index=False))

    bbox = (25.85, 46.88, 26.20, 47.18)
    loaded_l2b = load_egms_points(csv_path, bbox_wgs84=bbox, chunksize=2)
    assert set(loaded_l2b["pid"]) == {"P_GOOD", "P_LOW_COH"}

    qa = EGMSQualityConfig(min_coherence=0.70, min_valid_epochs=100, max_rmse_mm=5.0)
    filt_l2b = quality_filter_egms(loaded_l2b, qa=qa)
    assert list(filt_l2b["pid"]) == ["P_GOOD"]

    # L3 Ortho lacks temporal_coherence column -> should not crash or drop valid points
    loaded_l3 = load_egms_points(zip_path, bbox_wgs84=bbox, chunksize=2)
    assert loaded_l3["product"].iloc[0] == "L3_VERTICAL"
    filt_l3 = quality_filter_egms(loaded_l3, qa=qa)
    assert set(filt_l3["pid"]) == {"P_GOOD", "P_LOW_COH"}


def test_align_rainfall_causal_windows() -> None:
    dates = pd.date_range("2022-01-01", "2022-01-31", freq="D")
    precip = np.arange(1, len(dates) + 1, dtype=float)
    era5 = pd.DataFrame(
        {
            "precip_mm": precip,
            "soil_moisture_l1": np.full(len(dates), 0.30),
            "soil_moisture_l2": np.full(len(dates), 0.32),
        },
        index=dates,
    )
    revisits = pd.DatetimeIndex(["2022-01-10", "2022-01-22"])
    aligned = align_rainfall_to_revisits(era5, revisits, windows_days=(7, 14))

    # Jan 4..10 => values 4+5+6+7+8+9+10 = 49 (no future leakage from Jan 11+)
    assert np.isclose(aligned.loc[pd.Timestamp("2022-01-10"), "rain_cum_7d"], 49.0)
    # Inter-acquisition Jan 11..22 => sum(11..22) = 12 * 33 / 2 = 198
    assert np.isclose(aligned.loc[pd.Timestamp("2022-01-22"), "rain_since_prev_s1"], 198.0)


def test_models_b_c_d_recovery_and_contract_validation(tmp_path: Path) -> None:
    era5 = _make_synthetic_era5("2020-01-01", "2024-12-31")
    s1_dates = pd.date_range("2020-01-04", "2024-12-26", freq="6D", name="date")
    t_yr = (s1_dates - s1_dates[0]).days.to_numpy(dtype=float) / 365.25

    aligned = align_rainfall_to_revisits(era5, s1_dates, windows_days=(7, 14, 30, 60))
    rain_30 = aligned["rain_cum_30d"].to_numpy(dtype=float)
    rain_lag18 = np.roll(rain_30, 3)
    rain_lag18[:3] = rain_30[0]

    # Build 3 slopes directly via slope_ts:
    # 1. SU_LIN: pure -12.0 mm/yr linear trend
    # 2. SU_ACC: -2.0 mm/yr until t=2.5yr (~2022-07-04), then -18.0 mm/yr + lagged rainfall pulses
    # 3. SU_NOISE: zero-mean uncorrelated noise
    rng = np.random.default_rng(7)
    cp_true_yr = 2.5
    rain_excess = np.maximum(rain_lag18 - np.percentile(rain_lag18, 55), 0.0)
    hydro_pulse = np.cumsum(rain_excess) * (6.0 / 365.25) / 25.0

    y_lin = -12.0 * t_yr + rng.normal(0.0, 0.25, size=len(t_yr))
    y_acc = (
        -2.0 * t_yr
        - 16.0 * np.maximum(t_yr - cp_true_yr, 0.0)
        - 2.2 * hydro_pulse
        + 1.5 * np.sin(2.0 * np.pi * t_yr)
        + rng.normal(0.0, 0.3, size=len(t_yr))
    )
    y_noise = rng.normal(0.0, 0.8, size=len(t_yr))

    slope_ts = pd.DataFrame(
        {"SU_LIN": y_lin, "SU_ACC": y_acc, "SU_NOISE": y_noise},
        index=s1_dates,
    )
    slope_meta = pd.DataFrame(
        {
            "slope_id": ["SU_LIN", "SU_ACC", "SU_NOISE"],
            "slope_label": ["Linear", "Accelerating Hydro", "Stable Noise"],
            "n_egms_points": [12, 15, 10],
            "centroid_lon": [26.05, 26.07, 25.97],
            "centroid_lat": [47.00, 46.97, 47.10],
            "H_A": [0.5, 0.8, 0.1],
        }
    )

    mod_b = compute_model_b_velocity(slope_ts).set_index("slope_id")
    assert abs(mod_b.loc["SU_LIN", "mean_vel_mm_yr"] - (-12.0)) < 0.25

    mod_c, curves = compute_model_c_changepoints(slope_ts)
    mod_c_idx = mod_c.set_index("slope_id")
    assert mod_c_idx.loc["SU_ACC", "n_changepoints"] >= 1
    assert mod_c_idx.loc["SU_ACC", "delta_vel_mm_yr"] < -10.0
    detected_cp = pd.Timestamp(mod_c_idx.loc["SU_ACC", "changepoint_date"])
    expected_cp = s1_dates[0] + pd.Timedelta(days=int(cp_true_yr * 365.25))
    assert abs((detected_cp - expected_cp).days) <= 45

    mod_d, wtc_details = compute_model_d_hydro_wtc(
        slope_ts, aligned, max_lag_days=90, n_surrogates=20
    )
    mod_d_idx = mod_d.set_index("slope_id")
    assert mod_d_idx.loc["SU_ACC", "max_wtc_coherence"] > 0.65
    assert mod_d_idx.loc["SU_ACC", "H_D"] > mod_d_idx.loc["SU_NOISE", "H_D"] + 0.15

    hazards = build_slope_hazards_table(
        slope_meta, mod_b.reset_index(), mod_c, mod_d, allow_null_ha=False
    )
    validate_slope_hazards(hazards, allow_null_ha=False)

    # Visualization + report smoke checks
    pts_df = pd.DataFrame(
        {
            "pid": ["P1", "P2", "P3"],
            "slope_id": ["SU_LIN", "SU_ACC", "SU_NOISE"],
            "lon": [26.05, 26.07, 25.97],
            "lat": [47.00, 46.97, 47.10],
            "mean_velocity": [-12.0, -10.5, 0.2],
            "temporal_coherence": [0.88, 0.85, 0.92],
            "rmse": [1.5, 1.8, 0.9],
        }
    )
    map_png = plot_egms_point_map(
        pts_df, tmp_path / "map.png", html_output_path=tmp_path / "map.html"
    )
    dual_png = plot_dual_axis_displacement_rainfall(
        slope_ts["SU_ACC"],
        aligned,
        "SU_ACC Test",
        tmp_path / "dual.png",
        model_c_fit=curves["SU_ACC"],
        model_b_vel=float(mod_b.loc["SU_ACC", "mean_vel_mm_yr"]),
        changepoint_date=str(mod_c_idx.loc["SU_ACC", "changepoint_date"]),
    )
    wtc_png = plot_wtc_scalogram(
        wtc_details["SU_ACC"], wtc_details["SU_ACC"]["dates"], "WTC Test", tmp_path / "wtc.png"
    )
    hydro_png = plot_era5_hydrology_overview(era5, tmp_path / "era5.png")

    era5_sum = summarize_era5_hydrology(era5)
    qa_sum = {"n_raw_points": 3, "n_filtered_points": 3, "retention_pct": 100.0, "n_epochs": 300}
    report = write_feasibility_report(
        evaluate_bicaz_feasibility(qa_sum, hazards, era5_sum, is_synthetic_demo=False),
        tmp_path / "verdict.md",
    )

    for artifact in (map_png, tmp_path / "map.html", dual_png, wtc_png, hydro_png, report):
        assert artifact.exists() and artifact.stat().st_size > 100


def test_provisional_slope_aggregation() -> None:
    dates = pd.date_range("2021-01-01", "2021-06-01", freq="12D")
    rows = []
    for i, lon in enumerate([25.97, 26.01, 26.05, 26.09]):
        row = {"pid": f"PT_{i}", "lon": lon, "lat": 47.10 - 0.04 * i, "rmse": 1.2}
        for k, d in enumerate(dates):
            row[d.strftime("%Y%m%d")] = -0.5 * k
        rows.append(row)
    pts = pd.DataFrame(rows)
    meta, ts = aggregate_by_slope_unit(pts)
    assert len(meta) >= 2
    assert ts.shape[0] == len(dates)


def test_l3_product_loading_tile_filter_and_2d_combine(tmp_path: Path) -> None:
    dates = pd.date_range("2021-01-01", "2024-01-01", freq="30D")
    dcols = [d.strftime("%Y%m%d") for d in dates]
    t_yr = (dates - dates[0]).days.to_numpy(dtype=float) / 365.25

    e_val, n_val = wgs84_to_epsg3035(26.06, 47.03)
    # Matching Vertical (U) and East-West (E) tiles inside E55N27, plus E54N27 outside AOI
    u_row = {
        "pid": "PX_1",
        "easting": float(e_val),
        "northing": float(n_val),
        "height_ortho": 620.0,
        "rmse_ts": 1.4,
        "mean_velocity": -3.0,
        "acceleration": 0.2,
    }
    e_row = {
        "pid": "PX_1",
        "easting": float(e_val),
        "northing": float(n_val),
        "height_ortho": 620.0,
        "rmse_ts": 1.9,
        "mean_velocity": 4.0,
        "acceleration": -0.5,
    }
    for dc, t in zip(dcols, t_yr, strict=True):
        u_row[dc] = round(-3.0 * t, 2)
        e_row[dc] = round(4.0 * t, 2)

    pd.DataFrame([u_row]).to_csv(tmp_path / "EGMS_L3_E55N27_100km_U_2020_2025_1.csv", index=False)
    pd.DataFrame([e_row]).to_csv(tmp_path / "EGMS_L3_E55N27_100km_E_2020_2025_1.csv", index=False)
    # Malformed file on skipped tile E54N27 should never be opened when clipping to Bicaz AOI
    (tmp_path / "EGMS_L3_E54N27_100km_U_2020_2025_1.csv").write_text("CORRUPT_SKIPPED_TILE")

    bbox = (25.85, 46.88, 26.20, 47.18)
    by_prod = load_egms_by_product(tmp_path, bbox_wgs84=bbox)
    assert set(by_prod.keys()) == {"L3_VERTICAL", "L3_EAST_WEST"}
    assert "rmse" in by_prod["L3_VERTICAL"].columns
    assert "height" in by_prod["L3_VERTICAL"].columns

    comb = combine_l3_vertical_east_west(by_prod["L3_VERTICAL"], by_prod["L3_EAST_WEST"])
    assert comb["product"].iloc[0] == "L3_COMBINED_2D"
    assert np.isclose(comb["vel_2d"].iloc[0], 5.0)
    assert np.isclose(comb["mean_velocity"].iloc[0], -5.0)
    assert comb["dominant_component"].iloc[0] == "E"
    # Final along-motion cumulative displacement should reflect ~ -5.0 * 3 yrs = -15 mm
    assert comb[dcols[-1]].iloc[0] < -13.0


def test_provisional_hotspot_clustering() -> None:
    pts_rows = []
    # Cluster 1 around (26.067, 47.034), 4 active points
    for i in range(4):
        e_v, n_v = wgs84_to_epsg3035(26.067 + 0.001 * i, 47.034)
        pts_rows.append(
            {
                "pid": f"A1_{i}",
                "easting": float(e_v),
                "northing": float(n_v),
                "lon": 26.067 + 0.001 * i,
                "lat": 47.034,
                "vel_2d": 9.0,
                "mean_velocity": -9.0,
                "rmse": 1.5,
            }
        )
    # Cluster 2 around (26.012, 46.905), 3 active points
    for i in range(3):
        e_v, n_v = wgs84_to_epsg3035(26.012 + 0.001 * i, 46.905)
        pts_rows.append(
            {
                "pid": f"A2_{i}",
                "easting": float(e_v),
                "northing": float(n_v),
                "lon": 26.012 + 0.001 * i,
                "lat": 46.905,
                "vel_2d": 7.0,
                "mean_velocity": -7.0,
                "rmse": 1.8,
            }
        )
    # 5 quiet background points
    for i in range(5):
        e_v, n_v = wgs84_to_epsg3035(25.98 + 0.002 * i, 47.08)
        pts_rows.append(
            {
                "pid": f"Q_{i}",
                "easting": float(e_v),
                "northing": float(n_v),
                "lon": 25.98 + 0.002 * i,
                "lat": 47.08,
                "vel_2d": 0.4,
                "mean_velocity": -0.4,
                "rmse": 0.9,
            }
        )
    out = assign_provisional_hotspot_units(pd.DataFrame(pts_rows))
    assert set(out["slope_id"]) == {"SU_HS_01", "SU_HS_02", "SU_CTRL_01"}
    assert out.loc[out["slope_id"] == "SU_HS_01", "slope_label"].iloc[0] == "Hangu / Ruginești"


def test_load_slope_units_gpkg_spatial_join_and_forest_fallback(tmp_path: Path) -> None:
    import geopandas as gpd
    from shapely.geometry import LineString, box

    # Build multi-layer GeoPackage in EPSG:3844 with road layer first to verify layer resolution
    gpkg_path = tmp_path / "dn15_slopes_3844.gpkg"
    roads = gpd.GeoDataFrame(
        {"edge_id": [1]},
        geometry=[LineString([(580000.0, 610000.0), (585000.0, 610000.0)])],
        crs="EPSG:3844",
    )
    roads.to_file(gpkg_path, layer="dn15_road_segments", driver="GPKG")

    # Poly 1: 4 km x 4 km (large basin), Poly 2: 200 m x 200 m (narrow), Poly 3: forested (0 pts)
    polys = gpd.GeoDataFrame(
        {
            "slope_id": [1, 2, 3],
            "morpho_index": [0.42, 0.55, 0.68],
        },
        geometry=[
            box(580000.0, 610000.0, 584000.0, 614000.0),
            box(586000.0, 610000.0, 586200.0, 610200.0),
            box(590000.0, 610000.0, 591000.0, 611000.0),
        ],
        crs="EPSG:3844",
    )
    polys.to_file(gpkg_path, layer="candidate_slopes", driver="GPKG")

    loaded_su = load_slope_units(gpkg_path)
    assert list(loaded_su["slope_id"]) == ["1", "2", "3"]
    assert np.allclose(loaded_su["H_A"].to_numpy(), [0.42, 0.55, 0.68])

    # Build EGMS scatterers in EPSG:3844 and convert to WGS84 + EPSG:3035
    dates = pd.date_range("2021-01-01", "2024-01-01", freq="12D")
    dcols = [d.strftime("%Y%m%d") for d in dates]
    t_yr = (dates - dates[0]).days.to_numpy(dtype=float) / 365.25

    pt_specs: list[tuple[str, float, float, float]] = []
    # 20 quiet points + 4 clustered -10 mm/yr active landslide points inside Poly 1
    for i in range(20):
        pt_specs.append((f"Q_{i}", 580500.0 + 150.0 * i, 611000.0, -0.3))
    for i in range(4):
        pt_specs.append((f"ACT_{i}", 581000.0 + 60.0 * i, 613000.0, -10.0))
    # 1 interior + 1 boundary point 30 m east of Poly 2 (within 50 m L3 half-cell snap)
    pt_specs.append(("N_IN", 586100.0, 610100.0, -4.0))
    pt_specs.append(("N_EDGE", 586230.0, 610100.0, -4.0))
    # 1 far point outside all polygons (> 50 m away)
    pt_specs.append(("FAR", 588000.0, 615000.0, -2.0))

    pts_3844 = gpd.GeoDataFrame(
        {"pid": [p[0] for p in pt_specs], "vel": [p[3] for p in pt_specs]},
        geometry=gpd.points_from_xy([p[1] for p in pt_specs], [p[2] for p in pt_specs]),
        crs="EPSG:3844",
    ).to_crs("EPSG:4326")

    rows = []
    for _, r in pts_3844.iterrows():
        lon, lat = float(r.geometry.x), float(r.geometry.y)
        e_v, n_v = wgs84_to_epsg3035(lon, lat)
        v = float(r["vel"])
        row = {
            "pid": str(r["pid"]),
            "easting": float(e_v),
            "northing": float(n_v),
            "lon": lon,
            "lat": lat,
            "vel_2d": abs(v),
            "mean_velocity": v,
            "rmse": 1.2,
        }
        for dc, t in zip(dcols, t_yr, strict=True):
            row[dc] = round(v * t, 2)
        rows.append(row)

    egms_df = pd.DataFrame(rows)
    slope_meta, slope_ts = aggregate_by_slope_unit(egms_df, slope_units=gpkg_path)
    meta_idx = slope_meta.set_index("slope_id")

    assert set(meta_idx.index) == {"1", "2", "3"}
    assert int(meta_idx.loc["1", "n_egms_points"]) == 24
    assert int(meta_idx.loc["1", "n_core_points"]) == 4
    assert int(meta_idx.loc["2", "n_egms_points"]) == 2
    assert int(meta_idx.loc["3", "n_egms_points"]) == 0
    assert meta_idx.loc["3", "insar_coverage"] == "prior_fallback"

    era5 = _make_synthetic_era5("2020-12-01", "2024-02-01")
    aligned = align_rainfall_to_revisits(era5, pd.DatetimeIndex(slope_ts.index))
    mod_b = compute_model_b_velocity(slope_ts)
    mod_c, _ = compute_model_c_changepoints(slope_ts)
    mod_d, _ = compute_model_d_hydro_wtc(slope_ts, aligned, n_surrogates=10)
    hazards = build_slope_hazards_table(slope_meta, mod_b, mod_c, mod_d, allow_null_ha=False)
    validate_slope_hazards(hazards, allow_null_ha=False)

    h_idx = hazards.set_index("slope_id")
    # Kinematic core avoids washing out Poly 1's -10 mm/yr cluster with 20 quiet points
    assert h_idx.loc["1", "mean_vel_mm_yr"] < -7.0
    # Forested 0-scatterer Poly 3 retains static terrain prior H_A=0.68 across Models B-D
    assert np.isclose(h_idx.loc["3", "H_A"], 0.68)
    assert np.isclose(h_idx.loc["3", "H_B"], 0.68)
    assert np.isclose(h_idx.loc["3", "H_C"], 0.68)
    assert np.isclose(h_idx.loc["3", "H_D"], 0.68)
    assert pd.isna(h_idx.loc["3", "mean_vel_mm_yr"])


def test_model_sensitivity_and_parquet_export(tmp_path: Path) -> None:
    era5 = _make_synthetic_era5("2020-01-01", "2023-12-31")
    s1_dates = pd.date_range("2020-02-01", "2023-12-20", freq="6D", name="date")
    t_yr = (s1_dates - s1_dates[0]).days.to_numpy(dtype=float) / 365.25
    aligned = align_rainfall_to_revisits(era5, s1_dates, windows_days=(7, 14, 30, 60))
    rain_30 = aligned["rain_cum_30d"].to_numpy(dtype=float)
    pulse = np.cumsum(np.maximum(rain_30 - np.percentile(rain_30, 55), 0.0)) * (6.0 / 365.25) / 25.0

    rng = np.random.default_rng(11)
    slope_ts = pd.DataFrame(
        {
            "1": -8.0 * t_yr - 2.0 * pulse + rng.normal(0.0, 0.25, size=len(t_yr)),
            "2": -5.0 * t_yr + rng.normal(0.0, 0.30, size=len(t_yr)),
            "3": rng.normal(0.0, 0.50, size=len(t_yr)),
        },
        index=s1_dates,
    )
    slope_meta = pd.DataFrame(
        {
            "slope_id": ["1", "2", "3", "4"],
            "slope_label": ["Hangu", "Bicaz", "Control", "Forest"],
            "n_egms_points": [20, 10, 15, 0],
            "insar_coverage": ["egms_observed", "egms_observed", "egms_observed", "prior_fallback"],
            "centroid_lon": [26.06, 26.02, 25.97, 26.08],
            "centroid_lat": [47.03, 46.94, 47.10, 46.96],
            "H_A": [0.55, 0.45, 0.30, 0.72],
        }
    )

    mod_b = compute_model_b_velocity(slope_ts)
    mod_c, _ = compute_model_c_changepoints(slope_ts)
    mod_d, _ = compute_model_d_hydro_wtc(slope_ts, aligned, n_surrogates=10)
    hazards = build_slope_hazards_table(slope_meta, mod_b, mod_c, mod_d, allow_null_ha=False)

    comp_df, sens_df = evaluate_model_sensitivity(
        slope_ts, era5, hazards, windows_days=(7, 14, 30, 60), n_surrogates=8
    )
    assert set(comp_df["scope"]) == {"egms_observed", "all_slopes"}
    assert len(comp_df[comp_df["scope"] == "egms_observed"]) == 6
    assert set(sens_df["window_days"].unique()) == {7, 14, 30, 60}

    fig_path = plot_model_comparison_summary(hazards, sens_df, tmp_path / "model_comp.png")
    assert fig_path.exists() and fig_path.stat().st_size > 100

    pq_path = tmp_path / "slope_hazards.parquet"
    hazards.to_parquet(pq_path, index=False)
    reloaded = pd.read_parquet(pq_path)
    assert all(isinstance(v, str) for v in reloaded["slope_id"])
    validate_slope_hazards(reloaded, allow_null_ha=False)


def test_l2b_streaming_multitrack_hybrid_and_validation(tmp_path: Path) -> None:
    import geopandas as gpd
    from shapely.geometry import box

    # Build 2 slope polygons in EPSG:3844: "1" (L3-rich) and "2" (L3-occluded, L2B-recovered)
    polys = gpd.GeoDataFrame(
        {
            "slope_id": ["1", "2"],
            "morpho_index": [0.40, 0.65],
        },
        geometry=[
            box(580000.0, 610000.0, 582000.0, 612000.0),
            box(584000.0, 610000.0, 586000.0, 612000.0),
        ],
        crs="EPSG:3844",
    )

    tr_desc, orb_desc = infer_l2b_track_and_orbit(
        "EGMS_L2b_007_0792_IW1_VV_2020_2025_1.zip",
        pd.DataFrame({"los_east": [0.51]}),
    )
    tr_asc, orb_asc = infer_l2b_track_and_orbit(
        "EGMS_L2b_058_0275_IW1_VV_2020_2025_1.zip",
        pd.DataFrame({"los_east": [-0.52]}),
    )
    assert (tr_desc, orb_desc) == ("007", "DESC")
    assert (tr_asc, orb_asc) == ("058", "ASC")

    pts_3844 = gpd.GeoDataFrame(
        {
            "pid": ["P1_A", "P1_B", "P2_A", "P2_B", "P2_C", "P_FAR"],
            "vel_007": [-2.0, -2.5, -1.0, -1.2, -1.1, -9.0],
            "vel_058": [-2.2, -2.1, -8.5, -9.0, -8.8, -9.0],
        },
        geometry=gpd.points_from_xy(
            [581000.0, 581200.0, 585000.0, 585100.0, 585200.0, 595000.0],
            [611000.0, 611100.0, 611000.0, 611050.0, 611100.0, 620000.0],
        ),
        crs="EPSG:3844",
    ).to_crs("EPSG:4326")

    dates_007 = pd.date_range("2021-01-03", "2023-12-25", freq="12D")
    dates_058 = pd.date_range("2021-01-06", "2023-12-28", freq="12D")

    def _write_l2b_zip(name: str, tr_dates: pd.DatetimeIndex, vel_col: str, los_e: float) -> None:
        t_yr = (tr_dates - tr_dates[0]).days.to_numpy(dtype=float) / 365.25
        dcols = [d.strftime("%Y%m%d") for d in tr_dates]
        rows = []
        for _, r in pts_3844.iterrows():
            v = float(r[vel_col])
            e_v, n_v = wgs84_to_epsg3035(float(r.geometry.x), float(r.geometry.y))
            row = {
                "pid": f"{vel_col}_{r['pid']}",
                "longitude": float(r.geometry.x),
                "latitude": float(r.geometry.y),
                "easting": float(e_v),
                "northing": float(n_v),
                "los_east": los_e,
                "los_north": -0.11,
                "los_up": 0.84,
                "temporal_coherence": 0.88,
                "rmse_ts": 1.4,
                "mean_velocity": v,
            }
            for dc, t in zip(dcols, t_yr, strict=True):
                row[dc] = round(v * t, 2)
            rows.append(row)
        zp = tmp_path / "egms" / name
        zp.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zp, "w") as zf:
            zf.writestr(name.replace(".zip", ".csv"), pd.DataFrame(rows).to_csv(index=False))

    _write_l2b_zip("EGMS_L2b_007_0792_IW1_VV_2020_2025_1.zip", dates_007, "vel_007", 0.51)
    _write_l2b_zip("EGMS_L2b_058_0275_IW1_VV_2020_2025_1.zip", dates_058, "vel_058", -0.52)

    qa = EGMSQualityConfig(min_coherence=0.70, min_valid_epochs=20, max_rmse_mm=5.0)
    cache_dir = tmp_path / "cache"
    l2b_tracks, scan_sum = load_l2b_tracks_for_geometries(
        tmp_path / "egms",
        polys,
        bbox_wgs84=(25.8, 46.8, 26.5, 47.2),
        qa=qa,
        cache_dir=cache_dir,
    )
    assert set(l2b_tracks.keys()) == {"007", "058"}
    assert not scan_sum["cache_hit"]
    assert scan_sum["n_kept_near_geometries"] == 10  # 5 inside polygons per track, P_FAR dropped

    # Second call hits cache
    l2b_cached, scan_cached = load_l2b_tracks_for_geometries(
        tmp_path / "egms",
        polys,
        bbox_wgs84=(25.8, 46.8, 26.5, 47.2),
        qa=qa,
        cache_dir=cache_dir,
    )
    assert scan_cached["cache_hit"]
    assert set(l2b_cached.keys()) == {"007", "058"}

    l2b_meta, l2b_ts, track_comp = aggregate_l2b_multitrack_by_slope_unit(l2b_tracks, polys)
    assert set(track_comp["track"]) == {"007", "058"}
    # Poly "2" should prefer track 058 (-8.8 mm/yr) over 007 (-1.1 mm/yr)
    meta_idx = l2b_meta.set_index("slope_id")
    assert meta_idx.loc["2", "l2b_best_track"] == "058"

    # Build synthetic L3 where Poly "1" has 12 points and Poly "2" has 0 points
    l3_dates = pd.date_range("2021-01-01", "2023-12-25", freq="12D")
    l3_ts = pd.DataFrame(
        {"1": -3.0 * ((l3_dates - l3_dates[0]).days.to_numpy(float) / 365.25)},
        index=l3_dates,
    )
    l3_meta = pd.DataFrame(
        [
            {
                "slope_id": "1",
                "slope_label": "Unit 1",
                "n_egms_points": 12,
                "n_core_points": 12,
                "insar_coverage": "egms_observed",
                "centroid_lon": 26.0,
                "centroid_lat": 47.0,
                "H_A": 0.40,
            },
            {
                "slope_id": "2",
                "slope_label": "Unit 2",
                "n_egms_points": 0,
                "n_core_points": 0,
                "insar_coverage": "prior_fallback",
                "centroid_lon": 26.1,
                "centroid_lat": 47.0,
                "H_A": 0.65,
            },
        ]
    )
    hyb_meta, hyb_ts, l2b_vs_l3 = build_hybrid_l3_l2b_inputs(l3_meta, l3_ts, l2b_meta, l2b_ts)
    hyb_idx = hyb_meta.set_index("slope_id")
    assert hyb_idx.loc["1", "insar_coverage"] == "egms_l3_2d"
    assert hyb_idx.loc["2", "insar_coverage"] == "egms_l2b_densified"
    assert len(l2b_vs_l3) == 2

    era5 = _make_synthetic_era5("2020-12-01", "2024-01-15")
    aligned = align_rainfall_to_revisits(era5, pd.DatetimeIndex(hyb_ts.index))
    mod_b = compute_model_b_velocity(hyb_ts)
    mod_c, _ = compute_model_c_changepoints(hyb_ts)
    mod_d, _ = compute_model_d_hydro_wtc(hyb_ts, aligned, n_surrogates=6)
    hazards = build_slope_hazards_table(hyb_meta, mod_b, mod_c, mod_d, allow_null_ha=False)
    validate_slope_hazards(hazards, allow_null_ha=False)

    # Historical validation & rehab sector check
    p2_pt = pts_3844.loc[pts_3844["pid"] == "P2_A"].iloc[0]
    impacts = pd.DataFrame(
        [
            {
                "point_id": "CIM_1",
                "location_name": "Test Sector",
                "km_dn15": 250.0,
                "lat": float(p2_pt.geometry.y),
                "lon": float(p2_pt.geometry.x),
                "slope_id": "2",
                "rehab_2019_sector": True,
            }
        ]
    )
    val_df, _ = evaluate_historical_validation(hazards, impacts)
    assert set(val_df["model"]) == {"H_A", "H_B", "H_C", "H_D"}
    assert float(val_df.loc[val_df["model"] == "H_B", "roc_auc"].iloc[0]) == 1.0

    pt_l2b, sec_l2b = evaluate_rehab_corridor_l2b(impacts, l2b_tracks, radius_m=250.0)
    assert int(pt_l2b["n_l2b_pts"].iloc[0]) >= 2
    assert bool(pt_l2b["active_creep_5mm"].iloc[0])
    assert "ALL_73_POINTS" in set(sec_l2b["sector"])

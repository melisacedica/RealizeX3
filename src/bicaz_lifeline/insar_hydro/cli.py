"""Command-line entrypoint for InSAR & ERA5-Land hydrological hazard modeling."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
import requests

from bicaz_lifeline.config import ProjectPaths, load_config
from bicaz_lifeline.contracts import SharedArtifacts
from bicaz_lifeline.insar_hydro.egms import (
    EGMSQualityConfig,
    _infer_product_from_name,
    combine_l3_vertical_east_west,
    compute_egms_tiles_for_bbox,
    discover_egms_files,
    generate_demo_egms_dataset,
    load_egms_by_product,
    load_l2b_tracks_for_geometries,
    quality_filter_egms,
    summarize_egms_qa,
)
from bicaz_lifeline.insar_hydro.era5 import (
    align_rainfall_to_revisits,
    fetch_era5_land_daily,
    load_era5_series,
    load_era5_station_series,
    select_nearest_station_hydro,
    summarize_era5_hydrology,
)
from bicaz_lifeline.insar_hydro.feasibility import (
    evaluate_bicaz_feasibility,
    write_feasibility_report,
)
from bicaz_lifeline.insar_hydro.models import (
    aggregate_by_slope_unit,
    aggregate_l2b_multitrack_by_slope_unit,
    build_hybrid_l3_l2b_inputs,
    build_slope_hazards_table,
    compute_model_b_velocity,
    compute_model_c_changepoints,
    compute_model_d_hydro_wtc,
    compute_slope_units_bbox_wgs84,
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
    plot_historical_validation,
    plot_model_comparison_summary,
    plot_wtc_scalogram,
)


def _save_table(
    df: pd.DataFrame,
    parquet_path: Path,
    csv_fallback: Path,
    require_parquet: bool = False,
) -> list[Path]:
    written: list[Path] = []
    csv_fallback.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_fallback, index=False)
    written.append(csv_fallback)
    try:
        parquet_path.parent.mkdir(parents=True, exist_ok=True)
        df.to_parquet(parquet_path, index=False)
        written.append(parquet_path)
    except ImportError:
        if require_parquet:
            raise
    return written


def _resolve_slope_units_path(
    slope_units_path: Path | str | None,
    paths: ProjectPaths,
    shared: SharedArtifacts,
) -> Path | None:
    if slope_units_path is not None:
        return Path(slope_units_path)
    if shared.slope_units.exists():
        return shared.slope_units
    geomorph_gpkg = paths.processed / "p2_geomorph" / "dn15_geomorphology_hazard_3844.gpkg"
    if geomorph_gpkg.exists():
        return geomorph_gpkg
    return None


def _union_bboxes(
    a: tuple[float, float, float, float],
    b: tuple[float, float, float, float],
) -> tuple[float, float, float, float]:
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))


def run_pipeline(
    fetch_era5: bool = False,
    egms_dir: Path | str | None = None,
    slope_units_path: Path | str | None = None,
    demo: bool = False,
    config_path: Path | str | None = None,
    product_mode: str = "auto",
) -> dict[str, Path]:
    """Execute the InSAR & ERA5-Land hazard workflow (Models B-D) and return output paths."""
    cfg = load_config(config_path)
    paths = ProjectPaths()
    shared = SharedArtifacts(paths.shared)

    bbox = tuple(float(v) for v in cfg["spatial"]["aoi_bbox_wgs84"])
    start_date = str(cfg["temporal"]["start_date"])
    end_date = str(cfg["temporal"]["end_date"])
    p1_cfg = cfg["insar_hydro"]
    qa_cfg = EGMSQualityConfig(
        min_coherence=float(p1_cfg["qa"]["min_coherence"]),
        min_valid_epochs=int(p1_cfg["qa"]["min_valid_epochs"]),
        max_rmse_mm=float(p1_cfg["qa"]["max_rmse_mm"]),
        start_date=start_date,
        end_date=end_date,
    )

    su_arg = _resolve_slope_units_path(slope_units_path, paths, shared)
    su_gdf = None
    su_source_label: str | None = None
    if su_arg is not None and not demo:
        su_gdf = load_slope_units(su_arg)
        try:
            su_source_label = str(su_arg.relative_to(paths.root))
        except ValueError:
            su_source_label = str(su_arg)
        su_bbox = compute_slope_units_bbox_wgs84(su_gdf, pad_deg=0.01)
        bbox = _union_bboxes(bbox, su_bbox)
        print(
            f"[insar_hydro] Loaded {len(su_gdf)} hillslope units from {su_source_label}; "
            f"expanded bbox={tuple(round(v, 3) for v in bbox)}"
        )

    era5_dir = paths.raw / "era5"
    era5_csv = era5_dir / f"bicaz_era5_land_{start_date[:4]}_{end_date[:4]}.csv"
    era5_stations_csv = era5_dir / f"bicaz_era5_land_stations_{start_date[:4]}_{end_date[:4]}.csv"

    should_fetch_era5 = fetch_era5 or not era5_csv.exists()
    if not should_fetch_era5 and su_gdf is not None and era5_stations_csv.exists():
        existing_stations = load_era5_station_series(era5_stations_csv)
        if len(existing_stations) < 5:
            should_fetch_era5 = True

    if should_fetch_era5:
        print(f"[insar_hydro] Fetching ERA5-Land daily hydrology ({start_date}..{end_date})...")
        try:
            era5_csv = fetch_era5_land_daily(
                bbox, start_date=start_date, end_date=end_date, output_dir=era5_dir
            )
        except requests.RequestException as exc:
            if not era5_csv.exists():
                raise
            print(f"[insar_hydro] ERA5-Land refresh failed ({exc}); using cached {era5_csv}.")

    era5_daily = load_era5_series(era5_csv)
    era5_summary = summarize_era5_hydrology(era5_daily)
    station_map = load_era5_station_series(era5_stations_csv) if era5_stations_csv.exists() else {}

    era5_plot = plot_era5_hydrology_overview(
        era5_daily, paths.figures / f"p1_era5_bicaz_{start_date[:4]}_{end_date[:4]}.png"
    )
    outputs: dict[str, Path] = {"era5_csv": era5_csv, "era5_plot": era5_plot}

    egms_root = Path(egms_dir) if egms_dir is not None else paths.raw / "egms"
    real_files = discover_egms_files(egms_root)
    tiles = compute_egms_tiles_for_bbox(bbox)

    impacts_csv = paths.processed / "p2_geomorph" / "matched_historical_impacts.csv"
    impacts_gdf = None
    if impacts_csv.exists() and not demo:
        import geopandas as gpd

        imp_df = pd.read_csv(impacts_csv)
        if {"lon", "lat"}.issubset(imp_df.columns) and not imp_df.empty:
            impacts_gdf = gpd.GeoDataFrame(
                imp_df,
                geometry=gpd.points_from_xy(imp_df["lon"], imp_df["lat"]),
                crs="EPSG:4326",
            )

    extra_maps: list[tuple[str, pd.DataFrame, str, str, str]] = []
    products_present: list[str] = []
    l2b_by_track: dict[str, pd.DataFrame] = {}
    l2b_summary: dict[str, object] | None = None
    track_comp_df = pd.DataFrame()
    l2b_vs_l3_df = pd.DataFrame()

    if real_files:
        inferred_prods = {_infer_product_from_name(p, "L2B_LOS") for p in real_files}
        has_l3 = "L3_VERTICAL" in inferred_prods and "L3_EAST_WEST" in inferred_prods
        has_l2b = "L2B_LOS" in inferred_prods
        mode = product_mode.lower()
        if mode == "auto":
            if has_l3 and has_l2b and su_gdf is not None:
                mode = "hybrid"
            elif has_l3:
                mode = "l3"
            else:
                mode = "l2b"

        print(f"[insar_hydro] Loading EGMS files from {egms_root} (mode={mode}, tiles={tiles})...")
        is_demo = False

        if mode in ("hybrid", "l3"):
            l3_prods = ["L3_VERTICAL", "L3_EAST_WEST"] if has_l3 else None
            raw_by_prod = load_egms_by_product(egms_root, bbox_wgs84=bbox, products=l3_prods)
            filt_by_prod = {
                prod: quality_filter_egms(df_p, qa=qa_cfg) for prod, df_p in raw_by_prod.items()
            }
            products_present = sorted(filt_by_prod.keys())
            if "L3_VERTICAL" in filt_by_prod and "L3_EAST_WEST" in filt_by_prod:
                raw_egms = raw_by_prod["L3_VERTICAL"]
                filt_u = filt_by_prod["L3_VERTICAL"]
                filt_e = filt_by_prod["L3_EAST_WEST"]
                filt_egms = combine_l3_vertical_east_west(filt_u, filt_e)
                extra_maps.append(
                    (
                        "egms_l3_vertical_map",
                        filt_u,
                        "p1_egms_l3_vertical_map.png",
                        "DN15 & Bicaz Corridor — EGMS L3 Vertical Velocity (Up/Down, mm/yr)",
                        "Vertical Velocity (mm/yr; +Up / -Down)",
                    )
                )
                extra_maps.append(
                    (
                        "egms_l3_eastwest_map",
                        filt_e,
                        "p1_egms_l3_eastwest_map.png",
                        "DN15 & Bicaz Corridor — EGMS L3 East-West Velocity (+East / -West, mm/yr)",
                        "East-West Velocity (mm/yr; +East / -West)",
                    )
                )
            else:
                primary_prod = "L2B_LOS" if "L2B_LOS" in filt_by_prod else products_present[0]
                raw_egms = raw_by_prod[primary_prod]
                filt_egms = filt_by_prod[primary_prod]

            qa_summary = summarize_egms_qa(raw_egms, filt_egms, bbox_wgs84=bbox)
            l3_meta, l3_ts = aggregate_by_slope_unit(
                filt_egms, slope_units=su_gdf if su_gdf is not None else None
            )

            if mode == "hybrid" and has_l2b and su_gdf is not None:
                l2b_by_track, l2b_summary = load_l2b_tracks_for_geometries(
                    egms_root,
                    su_gdf,
                    bbox_wgs84=bbox,
                    qa=qa_cfg,
                    boundary_buffer_m=50.0,
                    extra_points_gdf=impacts_gdf,
                    extra_buffer_m=250.0,
                    cache_dir=paths.interim / "p1_insar_hydro",
                )
                if l2b_by_track:
                    products_present = sorted(set(products_present) | {"L2B_LOS"})
                    l2b_meta, l2b_ts, track_comp_df = aggregate_l2b_multitrack_by_slope_unit(
                        l2b_by_track, su_gdf, boundary_buffer_m=50.0
                    )
                    slope_meta, slope_ts, l2b_vs_l3_df = build_hybrid_l3_l2b_inputs(
                        l3_meta, l3_ts, l2b_meta, l2b_ts, min_l3_points=10
                    )
                    l2b_keep_cols = (
                        "pid",
                        "lon",
                        "lat",
                        "mean_velocity",
                        "temporal_coherence",
                        "rmse",
                        "track",
                        "orbit",
                    )
                    l2b_pts_meta = pd.concat(
                        [
                            df_tr[[c for c in l2b_keep_cols if c in df_tr.columns]]
                            for df_tr in l2b_by_track.values()
                        ],
                        ignore_index=True,
                    )
                    extra_maps.append(
                        (
                            "egms_l2b_density_map",
                            l2b_pts_meta,
                            "p1_egms_l2b_density_map.png",
                            "DN15 & Bicaz — EGMS L2B (~20 m) Scatterer Coverage & Velocity",
                            "LOS Velocity (mm/yr; +Toward / -Away)",
                        )
                    )
                else:
                    slope_meta, slope_ts = l3_meta, l3_ts
            else:
                slope_meta, slope_ts = l3_meta, l3_ts
        else:
            # L2B-only mode
            if su_gdf is not None:
                l2b_by_track, l2b_summary = load_l2b_tracks_for_geometries(
                    egms_root,
                    su_gdf,
                    bbox_wgs84=bbox,
                    qa=qa_cfg,
                    boundary_buffer_m=50.0,
                    extra_points_gdf=impacts_gdf,
                    extra_buffer_m=250.0,
                    cache_dir=paths.interim / "p1_insar_hydro",
                )
                products_present = ["L2B_LOS"]
                slope_meta, slope_ts, track_comp_df = aggregate_l2b_multitrack_by_slope_unit(
                    l2b_by_track, su_gdf, boundary_buffer_m=50.0
                )
                filt_egms = pd.concat(list(l2b_by_track.values()), ignore_index=True)
                raw_egms = filt_egms
                qa_summary = summarize_egms_qa(raw_egms, filt_egms, bbox_wgs84=bbox)
            else:
                raw_by_prod = load_egms_by_product(egms_root, bbox_wgs84=bbox, products=["L2B_LOS"])
                raw_egms = raw_by_prod["L2B_LOS"]
                filt_egms = quality_filter_egms(raw_egms, qa=qa_cfg)
                products_present = ["L2B_LOS"]
                qa_summary = summarize_egms_qa(raw_egms, filt_egms, bbox_wgs84=bbox)
                slope_meta, slope_ts = aggregate_by_slope_unit(filt_egms, slope_units=None)
    elif demo:
        print(
            "[insar_hydro] No real EGMS files found; running watermarked synthetic demo + ERA5."
        )
        raw_egms = generate_demo_egms_dataset(era5_daily, start_date=start_date, end_date=end_date)
        filt_egms = quality_filter_egms(raw_egms, qa=qa_cfg)
        products_present = ["SYNTHETIC_DEMO_L2B"]
        is_demo = True
        qa_summary = summarize_egms_qa(raw_egms, filt_egms, bbox_wgs84=bbox)
        slope_meta, slope_ts = aggregate_by_slope_unit(
            filt_egms, slope_units=su_gdf if su_gdf is not None else None
        )
    else:
        raise FileNotFoundError(
            f"No EGMS files found in {egms_root}. Download tiles {tiles} from "
            "https://egms.land.copernicus.eu/ or pass --demo to test with synthetic InSAR signals."
        )
    rain_windows = p1_cfg["cumulative_rain_windows_days"]
    aligned_corridor = align_rainfall_to_revisits(
        era5_daily, pd.DatetimeIndex(slope_ts.index), rain_windows
    )
    hydro_by_slope = (
        select_nearest_station_hydro(
            slope_meta, station_map, pd.DatetimeIndex(slope_ts.index), rain_windows
        )
        if station_map
        else {}
    )
    hydro_for_model_d: pd.DataFrame | dict[str, pd.DataFrame] = (
        hydro_by_slope if hydro_by_slope else aligned_corridor
    )

    mod_b = compute_model_b_velocity(slope_ts)
    mod_c, mod_c_curves = compute_model_c_changepoints(slope_ts)
    mod_d, wtc_details = compute_model_d_hydro_wtc(
        slope_ts, hydro_for_model_d, max_lag_days=int(p1_cfg["max_lag_days"])
    )
    allow_null_ha = True if su_gdf is None else not bool(su_gdf["H_A"].notna().all())
    hazards_df = build_slope_hazards_table(
        slope_meta, mod_b, mod_c, mod_d, allow_null_ha=allow_null_ha
    )

    model_comp_df, window_sens_df = evaluate_model_sensitivity(
        slope_ts,
        era5_daily,
        hazards_df,
        windows_days=rain_windows,
        max_lag_days=int(p1_cfg["max_lag_days"]),
        hydro_by_slope=hydro_by_slope if hydro_by_slope else None,
    )

    watermark = "SYNTHETIC DEMO (REAL ERA5-LAND)" if is_demo else None
    sfx = "_demo" if is_demo else ""

    map_png = paths.maps / f"p1_egms_point_map{sfx}.png"
    map_html = paths.maps / f"p1_egms_point_map{sfx}.html"
    use_2d = "vel_2d" in filt_egms.columns
    plot_egms_point_map(
        filt_egms,
        map_png,
        title=(
            "DN15 & Bicaz Corridor — Sentinel-1 EGMS L3 2D Deformation Speed"
            if use_2d
            else "DN15 & Bicaz Corridor — Sentinel-1 EGMS Mean Velocity"
        ),
        watermark=watermark,
        html_output_path=map_html,
        vel_col="vel_2d" if use_2d else "mean_velocity",
        cbar_label=("2D Deformation Speed √(U² + E²) (mm/yr)" if use_2d else None),
        hotspots_df=hazards_df,
        slope_units_gdf=su_gdf,
    )
    outputs["egms_map_png"] = map_png
    outputs["egms_map_html"] = map_html

    for key, comp_df, fname, comp_title, comp_cbar in extra_maps:
        comp_path = paths.maps / fname
        plot_egms_point_map(
            comp_df,
            comp_path,
            title=comp_title,
            cbar_label=comp_cbar,
            hotspots_df=hazards_df,
            slope_units_gdf=su_gdf,
        )
        outputs[key] = comp_path

    # Select up to 5 InSAR-observed slopes ordered by Model D score for dual-axis plots & top 3 WTC
    obs_hazards = hazards_df[hazards_df["n_egms_points"] > 0].reset_index(drop=True)
    for idx, row in obs_hazards.head(5).iterrows():
        sid = str(row["slope_id"])
        file_tag = sid if sid.startswith("SU_") else f"SU_{sid}"
        label = str(row.get("slope_label") or sid)
        fig_path = paths.figures / f"p1_dual_axis{sfx}_{file_tag}.png"
        cp_raw = row.get("changepoint_date")
        cp_date = str(cp_raw) if pd.notna(cp_raw) else None
        slope_hydro = hydro_by_slope.get(sid, aligned_corridor)
        plot_dual_axis_displacement_rainfall(
            slope_ts[sid],
            slope_hydro,
            title=f"{file_tag} ({label}) — Displacement vs. ERA5-Land Rainfall",
            output_path=fig_path,
            model_c_fit=mod_c_curves.get(sid),
            model_b_vel=float(row["mean_vel_mm_yr"]),
            changepoint_date=cp_date,
            watermark=watermark,
        )
        outputs[f"dual_axis_{file_tag}"] = fig_path

        if idx < 3 and sid in wtc_details:
            wtc_path = paths.figures / f"p1_wtc{sfx}_{file_tag}.png"
            plot_wtc_scalogram(
                wtc_details[sid],
                wtc_details[sid]["dates"],
                title=f"{file_tag} ({label}) — Rainfall ↔ Creep Rate Wavelet Coherence",
                output_path=wtc_path,
                watermark=watermark,
            )
            outputs[f"wtc_{file_tag}"] = wtc_path

    comp_fig = plot_model_comparison_summary(
        hazards_df,
        window_sens_df,
        paths.figures / f"p1_model_bcd_comparison{sfx}.png",
        watermark=watermark,
    )
    outputs["model_comparison_fig"] = comp_fig

    proc_dir = paths.processed / "p1_insar_hydro"
    proc_dir.mkdir(parents=True, exist_ok=True)
    prefix = "demo_" if is_demo else ""
    _save_table(
        hazards_df,
        proc_dir / f"{prefix}slope_hazards.parquet",
        proc_dir / f"{prefix}slope_hazards.csv",
        require_parquet=not is_demo,
    )
    model_comp_path = proc_dir / f"{prefix}model_comparison.csv"
    window_sens_path = proc_dir / f"{prefix}hydro_window_sensitivity.csv"
    model_comp_df.to_csv(model_comp_path, index=False)
    window_sens_df.to_csv(window_sens_path, index=False)
    outputs["model_comparison_csv"] = model_comp_path
    outputs["window_sensitivity_csv"] = window_sens_path

    if not track_comp_df.empty:
        tc_path = proc_dir / f"{prefix}l2b_track_comparison.csv"
        track_comp_df.to_csv(tc_path, index=False)
        outputs["l2b_track_comparison_csv"] = tc_path
    if not l2b_vs_l3_df.empty:
        lv_path = proc_dir / f"{prefix}l2b_vs_l3_comparison.csv"
        l2b_vs_l3_df.to_csv(lv_path, index=False)
        outputs["l2b_vs_l3_comparison_csv"] = lv_path

    val_models_df = pd.DataFrame()
    sector_l2b_df = pd.DataFrame()
    point_l2b_df = pd.DataFrame()
    if not is_demo and impacts_csv.exists():
        val_models_df, _ = evaluate_historical_validation(hazards_df, impacts_csv)
        if not val_models_df.empty:
            hm_path = proc_dir / "historical_validation_models.csv"
            val_models_df.to_csv(hm_path, index=False)
            outputs["historical_validation_models_csv"] = hm_path
        if l2b_by_track:
            point_l2b_df, sector_l2b_df = evaluate_rehab_corridor_l2b(
                impacts_csv, l2b_by_track, radius_m=250.0
            )
            hp_path = proc_dir / "historical_rehab_l2b_points.csv"
            hs_path = proc_dir / "historical_rehab_l2b_by_sector.csv"
            point_l2b_df.to_csv(hp_path, index=False)
            sector_l2b_df.to_csv(hs_path, index=False)
            outputs["historical_rehab_l2b_points_csv"] = hp_path
            outputs["historical_rehab_l2b_by_sector_csv"] = hs_path
        if not val_models_df.empty or not point_l2b_df.empty:
            val_fig = plot_historical_validation(
                val_models_df,
                point_l2b_df,
                paths.figures / "p1_historical_validation_cimpoesu2025.png",
                watermark=watermark,
            )
            outputs["historical_validation_fig"] = val_fig

    if not is_demo:
        shared_written = _save_table(
            hazards_df,
            shared.slope_hazards,
            paths.shared / "slope_hazards.csv",
            require_parquet=True,
        )
        outputs["shared_slope_hazards_csv"] = shared_written[0]
        if len(shared_written) > 1:
            outputs["shared_slope_hazards_parquet"] = shared_written[1]

    assessment = evaluate_bicaz_feasibility(
        qa_summary,
        hazards_df,
        era5_summary,
        recommended_tiles=tiles,
        is_synthetic_demo=is_demo,
        products_present=products_present,
        model_comparison=model_comp_df,
        window_sensitivity=window_sens_df,
        slope_units_source=su_source_label,
        l2b_summary=l2b_summary,
        l2b_vs_l3=l2b_vs_l3_df if not l2b_vs_l3_df.empty else None,
        historical_validation=val_models_df if not val_models_df.empty else None,
        rehab_sector_summary=sector_l2b_df if not sector_l2b_df.empty else None,
    )
    report_path = write_feasibility_report(
        assessment, paths.reports / "p1_insar_hazard_report.md"
    )
    outputs["hazard_report"] = report_path
    return outputs


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run InSAR & ERA5-Land hydrological hazard pipeline for Bicaz Lake & DN15."
    )
    parser.add_argument(
        "--fetch-era5",
        action="store_true",
        help="Download/refresh 2020-2025 ERA5-Land daily precip & soil moisture.",
    )
    parser.add_argument(
        "--egms-dir",
        type=Path,
        default=None,
        help="Directory containing downloaded EGMS L2B/L3 files (defaults to data/raw/egms).",
    )
    parser.add_argument(
        "--slope-units",
        type=Path,
        default=None,
        help=(
            "Hillslope units GeoPackage path (defaults to data/shared/slope_units.gpkg "
            "or data/processed/p2_geomorph/dn15_geomorphology_hazard_3844.gpkg)."
        ),
    )
    parser.add_argument(
        "--product-mode",
        choices=["auto", "hybrid", "l3", "l2b"],
        default="auto",
        help="EGMS product strategy: auto (hybrid L3+L2B when both exist), hybrid, l3, or l2b.",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Use watermarked synthetic EGMS data with real ERA5-Land if EGMS files are absent.",
    )
    args = parser.parse_args()

    out = run_pipeline(
        fetch_era5=args.fetch_era5,
        egms_dir=args.egms_dir,
        slope_units_path=args.slope_units,
        demo=args.demo,
        product_mode=args.product_mode,
    )
    print(f"[insar_hydro] Generated {len(out)} artifact(s):")
    for k, p in out.items():
        print(f"  - {k}: {p}")


if __name__ == "__main__":
    main()

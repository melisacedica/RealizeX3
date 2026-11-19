"""Command-line entrypoint for Person 1 (InSAR & Hydrological Signal Processing)."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from bicaz_lifeline.config import ProjectPaths, load_config
from bicaz_lifeline.contracts import SharedArtifacts
from bicaz_lifeline.insar_hydro.egms import (
    EGMSQualityConfig,
    compute_egms_tiles_for_bbox,
    discover_egms_files,
    generate_demo_egms_dataset,
    load_egms_points,
    quality_filter_egms,
    summarize_egms_qa,
)
from bicaz_lifeline.insar_hydro.era5 import (
    align_rainfall_to_revisits,
    fetch_era5_land_daily,
    load_era5_series,
    summarize_era5_hydrology,
)
from bicaz_lifeline.insar_hydro.feasibility import (
    evaluate_bicaz_feasibility,
    write_feasibility_report,
)
from bicaz_lifeline.insar_hydro.models import (
    aggregate_by_slope_unit,
    build_slope_hazards_table,
    compute_model_b_velocity,
    compute_model_c_changepoints,
    compute_model_d_hydro_wtc,
)
from bicaz_lifeline.insar_hydro.viz import (
    plot_dual_axis_displacement_rainfall,
    plot_egms_point_map,
    plot_era5_hydrology_overview,
    plot_wtc_scalogram,
)


def _save_table(df: pd.DataFrame, parquet_path: Path, csv_fallback: Path) -> list[Path]:
    written: list[Path] = []
    csv_fallback.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_fallback, index=False)
    written.append(csv_fallback)
    try:
        parquet_path.parent.mkdir(parents=True, exist_ok=True)
        df.to_parquet(parquet_path, index=False)
        written.append(parquet_path)
    except ImportError:
        pass
    return written


def run_pipeline(
    fetch_era5: bool = False,
    egms_dir: Path | str | None = None,
    slope_units_path: Path | str | None = None,
    demo: bool = False,
    config_path: Path | str | None = None,
) -> dict[str, Path]:
    """Execute Person 1 Week 1 & Models B-D workflow and return output artifact paths."""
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

    era5_dir = paths.raw / "era5"
    era5_csv = era5_dir / f"bicaz_era5_land_{start_date[:4]}_{end_date[:4]}.csv"
    if fetch_era5 or not era5_csv.exists():
        print(f"[Person 1] Fetching real ERA5-Land daily hydrology ({start_date}..{end_date})...")
        era5_csv = fetch_era5_land_daily(
            bbox, start_date=start_date, end_date=end_date, output_dir=era5_dir
        )
    era5_daily = load_era5_series(era5_csv)
    era5_summary = summarize_era5_hydrology(era5_daily)

    era5_plot = plot_era5_hydrology_overview(
        era5_daily, paths.figures / f"p1_era5_bicaz_{start_date[:4]}_{end_date[:4]}.png"
    )
    outputs: dict[str, Path] = {"era5_csv": era5_csv, "era5_plot": era5_plot}

    egms_root = Path(egms_dir) if egms_dir is not None else paths.raw / "egms"
    real_files = discover_egms_files(egms_root)
    tiles = compute_egms_tiles_for_bbox(bbox)

    if real_files:
        print(f"[Person 1] Loading {len(real_files)} real EGMS file(s) from {egms_root}...")
        raw_egms = load_egms_points(egms_root, bbox_wgs84=bbox)
        is_demo = False
    elif demo:
        print(
            "[Person 1] No real EGMS files found; running watermarked synthetic demo + real ERA5."
        )
        raw_egms = generate_demo_egms_dataset(era5_daily, start_date=start_date, end_date=end_date)
        is_demo = True
    else:
        raise FileNotFoundError(
            f"No EGMS files found in {egms_root}. Download tiles {tiles} from "
            "https://egms.land.copernicus.eu/ or pass --demo to test with synthetic InSAR signals."
        )

    filt_egms = quality_filter_egms(raw_egms, qa=qa_cfg)
    qa_summary = summarize_egms_qa(raw_egms, filt_egms, bbox_wgs84=bbox)

    su_arg: Path | None = None
    if slope_units_path is not None:
        su_arg = Path(slope_units_path)
    elif shared.slope_units.exists():
        su_arg = shared.slope_units

    slope_meta, slope_ts = aggregate_by_slope_unit(filt_egms, slope_units=su_arg)
    aligned_hydro = align_rainfall_to_revisits(
        era5_daily, pd.DatetimeIndex(slope_ts.index), p1_cfg["cumulative_rain_windows_days"]
    )

    mod_b = compute_model_b_velocity(slope_ts)
    mod_c, mod_c_curves = compute_model_c_changepoints(slope_ts)
    mod_d, wtc_details = compute_model_d_hydro_wtc(
        slope_ts, aligned_hydro, max_lag_days=int(p1_cfg["max_lag_days"])
    )
    hazards_df = build_slope_hazards_table(slope_meta, mod_b, mod_c, mod_d, allow_null_ha=True)

    watermark = "SYNTHETIC DEMO (REAL ERA5-LAND)" if is_demo else None
    sfx = "_demo" if is_demo else ""

    map_png = paths.maps / f"p1_egms_point_map{sfx}.png"
    map_html = paths.maps / f"p1_egms_point_map{sfx}.html"
    plot_egms_point_map(
        filt_egms,
        map_png,
        title="Bicaz Lake & DN15 — Sentinel-1 EGMS Mean Velocity",
        watermark=watermark,
        html_output_path=map_html,
    )
    outputs["egms_map_png"] = map_png
    outputs["egms_map_html"] = map_html

    # Select up to 5 slopes ordered by Model D score for dual-axis plots & top 3 for WTC
    for idx, row in hazards_df.head(5).iterrows():
        sid = str(row["slope_id"])
        label = str(row.get("slope_label") or sid)
        fig_path = paths.figures / f"p1_dual_axis{sfx}_{sid}.png"
        cp_raw = row.get("changepoint_date")
        cp_date = str(cp_raw) if pd.notna(cp_raw) else None
        plot_dual_axis_displacement_rainfall(
            slope_ts[sid],
            aligned_hydro,
            title=f"{sid} ({label}) — Displacement vs. ERA5-Land Rainfall",
            output_path=fig_path,
            model_c_fit=mod_c_curves.get(sid),
            model_b_vel=float(row["mean_vel_mm_yr"]),
            changepoint_date=cp_date,
            watermark=watermark,
        )
        outputs[f"dual_axis_{sid}"] = fig_path

        if idx < 3 and sid in wtc_details:
            wtc_path = paths.figures / f"p1_wtc{sfx}_{sid}.png"
            plot_wtc_scalogram(
                wtc_details[sid],
                wtc_details[sid]["dates"],
                title=f"{sid} ({label}) — Rainfall ↔ Creep Rate Wavelet Coherence",
                output_path=wtc_path,
                watermark=watermark,
            )
            outputs[f"wtc_{sid}"] = wtc_path

    proc_dir = paths.processed / "p1_insar_hydro"
    prefix = "demo_" if is_demo else ""
    _save_table(
        hazards_df,
        proc_dir / f"{prefix}slope_hazards.parquet",
        proc_dir / f"{prefix}slope_hazards.csv",
    )
    if not is_demo:
        _save_table(hazards_df, shared.slope_hazards, paths.shared / "slope_hazards.csv")

    assessment = evaluate_bicaz_feasibility(
        qa_summary, hazards_df, era5_summary, recommended_tiles=tiles, is_synthetic_demo=is_demo
    )
    report_path = write_feasibility_report(
        assessment, paths.reports / "p1_bicaz_feasibility_verdict.md"
    )
    outputs["feasibility_report"] = report_path
    return outputs


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run Person 1 InSAR & ERA5-Land hydrology pipeline for Bicaz Lake & DN15."
    )
    parser.add_argument(
        "--fetch-era5",
        action="store_true",
        help="Download/refresh real 2020-2025 ERA5-Land daily precip & soil moisture.",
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
        help="Optional Person 2 slope_units.gpkg path (defaults to data/shared/slope_units.gpkg).",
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
    )
    print(f"[Person 1] Generated {len(out)} artifact(s):")
    for k, p in out.items():
        print(f"  - {k}: {p}")


if __name__ == "__main__":
    main()

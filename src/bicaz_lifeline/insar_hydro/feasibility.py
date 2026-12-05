"""InSAR & hydrological coverage assessment and Markdown report generation."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


def _fmt_num(value: Any, fmt: str) -> str:
    if value is None or pd.isna(value):
        return "—"
    return format(float(value), fmt)


def evaluate_bicaz_feasibility(
    qa_summary: dict[str, Any],
    hazards_df: pd.DataFrame,
    era5_summary: dict[str, Any],
    recommended_tiles: list[str] | None = None,
    is_synthetic_demo: bool = False,
    products_present: list[str] | None = None,
    model_comparison: pd.DataFrame | None = None,
    window_sensitivity: pd.DataFrame | None = None,
    slope_units_source: str | None = None,
    l2b_summary: dict[str, Any] | None = None,
    l2b_vs_l3: pd.DataFrame | None = None,
    historical_validation: pd.DataFrame | None = None,
    rehab_sector_summary: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """Evaluate spatial/temporal InSAR coverage and hydro-deformation detectability."""
    n_pts = int(qa_summary.get("n_filtered_points") or 0)
    density = float(qa_summary.get("density_pts_per_km2") or 0.0)
    n_epochs = int(qa_summary.get("n_epochs") or 0)
    revisit = float(qa_summary.get("median_revisit_days") or 999.0)

    has_active_vel = (
        bool((hazards_df["mean_vel_mm_yr"].dropna().abs() >= 5.0).any())
        if not hazards_df.empty and "mean_vel_mm_yr" in hazards_df.columns
        else False
    )
    has_wtc_signal = (
        bool((hazards_df["max_wtc_coherence"].dropna() >= 0.65).any())
        if not hazards_df.empty and "max_wtc_coherence" in hazards_df.columns
        else False
    )

    criteria = {
        "sufficient_scatterers": n_pts >= 250 or density >= 0.5,
        "minimum_scatterers": n_pts >= 50,
        "temporal_continuity": n_epochs >= 100 and revisit <= 18.0,
        "signal_detectability": has_active_vel or has_wtc_signal,
    }

    if is_synthetic_demo:
        verdict = "PENDING REAL EGMS DATA — PIPELINE DRY-RUN"
        rationale = (
            "ERA5-Land 2020-2025 hydrological forcing is real, while InSAR time series were "
            "synthesized to validate QA filtering, Models B/C/D, and plotting end-to-end. "
            "Drop real EGMS L2B/L3 tiles into data/raw/egms/ and re-run for real hazard scores."
        )
    elif criteria["sufficient_scatterers"] and criteria["temporal_continuity"]:
        if criteria["signal_detectability"]:
            verdict = "GO"
            rationale = (
                "High scatterer density, >=100 Sentinel-1 epochs, and detectable deformation / "
                "hydro-mechanical coherence support full DN15 hillslope hazard scoring."
            )
        else:
            verdict = "CONDITIONAL GO"
            rationale = (
                "EGMS coverage and temporal continuity meet QA targets, but few active slopes "
                "exceeded velocity/WTC thresholds; check L3 Ortho & steep slope aspect masking."
            )
    elif criteria["minimum_scatterers"] and n_epochs >= 60:
        verdict = "CONDITIONAL GO"
        rationale = (
            "Moderate/sparse scatterer density (expected on forested Carpathian slopes); "
            "supplement L2B LOS with L3 Ortho / rockfall-prone road-cut points."
        )
    else:
        verdict = "NO-GO"
        rationale = (
            "Insufficient QA-filtered EGMS scatterers or acquisition epochs over the DN15 AOI; "
            "verify tile coverage, relax coherence threshold carefully, or pivot to Sentinel-1 GRD."
        )

    return {
        "verdict": verdict,
        "rationale": rationale,
        "is_synthetic_demo": is_synthetic_demo,
        "products_present": products_present or [],
        "criteria": criteria,
        "qa_summary": qa_summary,
        "era5_summary": era5_summary,
        "hazards_table": hazards_df.copy(),
        "recommended_tiles": recommended_tiles or ["E55N27", "E55N28"],
        "model_comparison": model_comparison.copy() if model_comparison is not None else None,
        "window_sensitivity": (
            window_sensitivity.copy() if window_sensitivity is not None else None
        ),
        "slope_units_source": slope_units_source,
        "l2b_summary": l2b_summary,
        "l2b_vs_l3": l2b_vs_l3.copy() if l2b_vs_l3 is not None else None,
        "historical_validation": (
            historical_validation.copy() if historical_validation is not None else None
        ),
        "rehab_sector_summary": (
            rehab_sector_summary.copy() if rehab_sector_summary is not None else None
        ),
    }


def write_feasibility_report(
    assessment: dict[str, Any],
    output_path: Path | str,
) -> Path:
    """Write Bicaz Lake & DN15 InSAR/hydrology hazard and coverage report as Markdown."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    qa = assessment["qa_summary"]
    era5 = assessment["era5_summary"]
    hazards: pd.DataFrame = assessment["hazards_table"]
    tiles = ", ".join(f"`{t}`" for t in assessment["recommended_tiles"])
    mode_tag = "SYNTHETIC DEMO + REAL ERA5-LAND" if assessment["is_synthetic_demo"] else "REAL EGMS"
    su_src = assessment.get("slope_units_source")

    lines = [
        "# Bicaz Lake & DN15 Corridor — InSAR & Hydrological Hazard Report",
        "",
        f"> **Coverage & Signal Status**: **{assessment['verdict']}** (`{mode_tag}`)",
        "",
        assessment["rationale"],
        "",
        "---",
        "",
        "## 1. ERA5-Land Hydrological Forcing (2020–2025)",
        "",
        f"- **Date Span**: `{era5.get('start_date')}` to `{era5.get('end_date')}` "
        f"({era5.get('n_days')} days)",
        f"- **Mean Annual Precipitation**: `{era5.get('mean_annual_precip_mm')} mm/yr`",
        f"- **Peak Daily Rainfall**: `{era5.get('max_daily_precip_mm')} mm` "
        f"on `{era5.get('max_daily_precip_date')}`",
        f"- **Soil Moisture (0–7 cm)**: mean `{era5.get('mean_soil_moisture_l1')} m³/m³`, "
        f"peak `{era5.get('max_soil_moisture_l1')} m³/m³` "
        f"on `{era5.get('max_soil_moisture_l1_date')}`",
        "",
        "### Annual Precipitation Totals (Corridor Mean)",
        "",
        "| Year | Total Precipitation (mm) |",
        "| :---: | ---: |",
    ]

    for yr, tot in sorted(era5.get("annual_precip_mm", {}).items()):
        lines.append(f"| {yr} | {tot:.1f} |")

    lines.extend(
        [
            "",
            "### Top 5 Wettest Non-Overlapping 30-Day Antecedent Windows",
            "",
            "| 30-Day Window End | 30-Day Cumulative Rain (mm) | Surface Soil Moisture (m³/m³) |",
            "| :---: | ---: | ---: |",
        ]
    )
    for ep in era5.get("top_wet_30d_episodes", []):
        sm_val = ep.get("soil_moisture_l1")
        sm_str = f"{sm_val:.3f}" if sm_val is not None else "N/A"
        lines.append(f"| {ep['end_date']} | {ep['rain_30d_mm']:.1f} | {sm_str} |")

    egms_note = " *(Synthetic Demo Scatterers)*" if assessment["is_synthetic_demo"] else ""
    prods = assessment.get("products_present") or []
    prod_str = ", ".join(f"`{p}`" for p in prods) if prods else "`L2B_LOS`"
    coh_val = qa.get("median_coherence")
    coh_str = str(coh_val) if coh_val is not None else "N/A (L3 Ortho uses `rmse_ts`)"

    n_total_units = int(len(hazards))
    n_obs_units = int((hazards["n_egms_points"] > 0).sum()) if "n_egms_points" in hazards else 0
    n_prior_units = n_total_units - n_obs_units

    lines.extend(
        [
            "",
            "---",
            "",
            f"## 2. Sentinel-1 EGMS Coverage & QA Summary{egms_note}",
            "",
            "| Metric | Value |",
            "| :--- | :--- |",
            f"| EGMS product(s) analyzed | {prod_str} |",
            f"| Raw scatterers in corridor | {qa.get('n_raw_points')} |",
            (
                f"| QA-filtered scatterers | {qa.get('n_filtered_points')} "
                f"({qa.get('retention_pct')}%) |"
            ),
            f"| Analyzed area / point density | {qa.get('aoi_area_km2')} km² / "
            f"{qa.get('density_pts_per_km2')} pts/km² |",
            f"| Acquisition epochs | {qa.get('n_epochs')} ({qa.get('start_date')} → "
            f"{qa.get('end_date')}) |",
            f"| Median revisit interval | {qa.get('median_revisit_days')} days |",
            f"| Median temporal coherence | {coh_str} |",
            f"| Median model RMSE | {qa.get('median_rmse_mm')} mm |",
            f"| Hillslope units scored | {n_total_units} ({n_obs_units} InSAR-observed, "
            f"{n_prior_units} canopy-occluded prior fallback) |",
        ]
    )
    if su_src:
        lines.append(f"| Hillslope units source | `{su_src}` |")

    l2b_summary: dict[str, Any] | None = assessment.get("l2b_summary")
    if l2b_summary and l2b_summary.get("n_files", 0) > 0:
        has_cov = "insar_coverage" in hazards
        n_l3_obs = int((hazards["insar_coverage"] == "egms_l3_2d").sum()) if has_cov else 0
        n_l2b_dens = (
            int((hazards["insar_coverage"] == "egms_l2b_densified").sum()) if has_cov else 0
        )
        tracks_desc = ", ".join(
            f"`{t}` ({d.get('orbit')})"
            for t, d in sorted(l2b_summary.get("tracks", {}).items())
        )
        lines.extend(
            [
                "",
                "### 2B. Sentinel-1 EGMS Level 2B (~20 m Calibrated LOS) Densification",
                "",
                f"- **L2B archives scanned**: `{l2b_summary.get('n_files')}` zip files across "
                f"tracks {tracks_desc}",
                f"- **Corridor L2B scatterers**: `{l2b_summary.get('n_raw_bbox'):,}` raw in bbox → "
                f"`{l2b_summary.get('n_qa_bbox'):,}` QA-filtered "
                f"(`coherence >= 0.70`, `RMSE <= 5.0 mm`) → "
                f"`{l2b_summary.get('n_kept_near_geometries'):,}` within hillslopes / 250 m DN15",
                f"- **Hybrid coverage split**: `{n_l3_obs}` units scored with L3 2D (`U+E`), "
                f"`{n_l2b_dens}` units newly recovered/densified via L2B LOS, "
                f"`{n_prior_units}` remaining canopy-occluded prior fallback",
                "",
                "| Track | Orbit | Kept Scatterers | Epochs | Date Span | "
                "Median Coherence | Median RMSE (mm) |",
                "| :---: | :---: | ---: | ---: | :---: | ---: | ---: |",
            ]
        )
        for tr, tinfo in sorted(l2b_summary.get("tracks", {}).items()):
            lines.append(
                f"| `{tr}` | {tinfo.get('orbit')} | {int(tinfo.get('n_points_kept', 0)):,} | "
                f"{tinfo.get('n_epochs')} | {tinfo.get('start_date')} → {tinfo.get('end_date')} | "
                f"{_fmt_num(tinfo.get('median_coherence'), '.3f')} | "
                f"{_fmt_num(tinfo.get('median_rmse_mm'), '.3f')} |"
            )

    has_ha = "H_A" in hazards.columns and hazards["H_A"].notna().any()
    obs_df = hazards[hazards["n_egms_points"] > 0] if "n_egms_points" in hazards else hazards
    prior_df = (
        hazards[hazards["n_egms_points"] == 0]
        if "n_egms_points" in hazards
        else hazards.iloc[0:0]
    )

    has_src = "insar_coverage" in hazards.columns
    src_hdr = " Source |" if has_src else ""
    src_sep = " :--- |" if has_src else ""
    ha_hdr = " `H_A` |" if has_ha else ""
    ha_sep = " ---: |" if has_ha else ""
    sep_row = (
        f"| :--- | :--- |{src_sep} ---: | ---: | :---: | ---: | ---: | ---: |"
        f"{ha_sep} ---: | ---: | ---: |"
    )
    lines.extend(
        [
            "",
            "---",
            "",
            f"## 3. Slope-Unit Hazard Scoring (Models A–D){egms_note}",
            "",
            "### 3A. InSAR-Observed Hillslope Units (`n_egms_points > 0`)",
            "",
            f"| `slope_id` | Locality |{src_hdr} Pts | Mean Vel (mm/yr) | "
            f"Changepoint | ΔVel (mm/yr) | Peak WTC | Lag (d) |{ha_hdr} `H_B` | `H_C` | `H_D` |",
            sep_row,
        ]
    )

    for _, row in obs_df.iterrows():
        cp_raw = row.get("changepoint_date")
        cp = str(cp_raw) if pd.notna(cp_raw) else "—"
        loc = str(row.get("slope_label") or row["slope_id"])
        src_val = str(row.get("insar_coverage", ""))
        src_cell = f" `{src_val}` |" if has_src else ""
        ha_cell = f" {_fmt_num(row.get('H_A'), '.3f')} |" if has_ha else ""
        lines.append(
            f"| `{row['slope_id']}` | {loc} |{src_cell} {int(row['n_egms_points'])} | "
            f"{_fmt_num(row.get('mean_vel_mm_yr'), '+.2f')} | {cp} | "
            f"{_fmt_num(row.get('delta_vel_mm_yr'), '+.2f')} | "
            f"{_fmt_num(row.get('max_wtc_coherence'), '.3f')} | "
            f"{_fmt_num(row.get('dominant_lag_days'), '.1f')} |{ha_cell} "
            f"{_fmt_num(row.get('H_B'), '.3f')} | {_fmt_num(row.get('H_C'), '.3f')} | "
            f"{_fmt_num(row.get('H_D'), '.3f')} |"
        )

    if not prior_df.empty:
        lines.extend(
            [
                "",
                "### 3B. Canopy-Occluded Forest Hillslope Units (`n_egms_points = 0`)",
                "",
                f"{len(prior_df)} forested hillslope units had zero C-band EGMS scatterers due "
                "to canopy decorrelation. Rather than treating radar occlusion as zero hazard, "
                "`H_B`, `H_C`, and `H_D` retain the static geomorphology prior `H_A` "
                "(`insar_coverage = prior_fallback`).",
                "",
                "| `slope_id` | Locality | `n_egms_points` | `H_A` (Prior) | "
                "`H_B` / `H_C` / `H_D` |",
                "| :--- | :--- | ---: | ---: | ---: |",
            ]
        )
        for _, row in prior_df.iterrows():
            loc = str(row.get("slope_label") or row["slope_id"])
            lines.append(
                f"| `{row['slope_id']}` | {loc} | 0 | "
                f"{_fmt_num(row.get('H_A'), '.3f')} | {_fmt_num(row.get('H_D'), '.3f')} |"
            )

    comp_df: pd.DataFrame | None = assessment.get("model_comparison")
    if comp_df is not None and not comp_df.empty:
        obs_comp = comp_df[comp_df["scope"] == "egms_observed"]
        if not obs_comp.empty:
            lines.extend(
                [
                    "",
                    "### 3C. Model A–D Rank Agreement (InSAR-Observed Units)",
                    "",
                    "| Pair | Units | Spearman ρ | Kendall τ | Top-k Overlap |",
                    "| :---: | ---: | ---: | ---: | ---: |",
                ]
            )
            for _, crow in obs_comp.iterrows():
                lines.append(
                    f"| `{crow['model_left']}` vs `{crow['model_right']}` | "
                    f"{int(crow['n_slopes'])} | {_fmt_num(crow['spearman_rho'], '.3f')} | "
                    f"{_fmt_num(crow['kendall_tau'], '.3f')} | "
                    f"{_fmt_num(crow['top_k_overlap'], '.2f')} (k={int(crow['top_k'])}) |"
                )

    sens_df: pd.DataFrame | None = assessment.get("window_sensitivity")
    if sens_df is not None and not sens_df.empty:
        w_sum = (
            sens_df.groupby("window_days", as_index=False)
            .agg(
                mean_h_d=("H_D", "mean"),
                mean_wtc=("max_wtc_coherence", "mean"),
                spearman_vs_30d=("spearman_vs_30d", "first"),
            )
            .sort_values("window_days")
        )
        lines.extend(
            [
                "",
                "### 3D. Model D Antecedent Rainfall Window Sensitivity",
                "",
                "| Window (days) | Mean `H_D` | Mean Peak WTC | Spearman ρ vs 30d |",
                "| :---: | ---: | ---: | ---: |",
            ]
        )
        for _, wrow in w_sum.iterrows():
            rho_v = wrow["spearman_vs_30d"]
            rho_s = _fmt_num(rho_v, ".3f") if np.isfinite(rho_v) else "—"
            lines.append(
                f"| {int(wrow['window_days'])} | {wrow['mean_h_d']:.3f} | "
                f"{wrow['mean_wtc']:.3f} | {rho_s} |"
            )

    hist_val: pd.DataFrame | None = assessment.get("historical_validation")
    if hist_val is not None and not hist_val.empty:
        lines.extend(
            [
                "",
                "### 3E. Historical Landslide Validation (73 Cimpoeșu 2025 DN15 Impacts)",
                "",
                "| Scope | Model | Slopes (Impacted) | ROC-AUC | MWU p-val | "
                "Top-6 Hits | Top-6 Capture (%) | Top-10 Capture (%) | Count Spearman ρ |",
                "| :--- | :---: | :---: | ---: | ---: | :---: | ---: | ---: | ---: |",
            ]
        )
        for _, hrow in hist_val.iterrows():
            lines.append(
                f"| `{hrow['scope']}` | `{hrow['model']}` | "
                f"{int(hrow['n_slopes'])} ({int(hrow['n_impacted_slopes'])}) | "
                f"{_fmt_num(hrow['roc_auc'], '.3f')} | "
                f"{_fmt_num(hrow['mann_whitney_p'], '.4f')} | "
                f"{int(hrow['top6_slope_hits'])}/6 | "
                f"{_fmt_num(hrow['top6_impact_capture_pct'], '.1f')}% | "
                f"{_fmt_num(hrow['top10_impact_capture_pct'], '.1f')}% | "
                f"{_fmt_num(hrow['spearman_rho_count'], '.3f')} |"
            )

    rehab_sec: pd.DataFrame | None = assessment.get("rehab_sector_summary")
    if rehab_sec is not None and not rehab_sec.empty:
        lines.extend(
            [
                "",
                "### 3F. Post-2019 Rehabilitation Monitoring (2020–2025 EGMS L2B within 250 m)",
                "",
                "| DN15 Sector | Impact Pts | km Span | Pts w/ L2B | Mean L2B Pts/Site | "
                "Median P90 |Vel| (mm/yr) | Max |Vel| (mm/yr) | Sites >=3 mm/yr | "
                "Sites >=5 mm/yr |",
                "| :--- | ---: | :---: | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for _, rrow in rehab_sec.iterrows():
            lines.append(
                f"| {rrow['sector']} | {int(rrow['n_impact_points'])} | {rrow['km_range']} | "
                f"{int(rrow['points_with_l2b'])} | "
                f"{_fmt_num(rrow['mean_l2b_pts_per_site'], '.1f')} | "
                f"{_fmt_num(rrow['median_p90_vel_mm_yr'], '.2f')} | "
                f"{_fmt_num(rrow['max_vel_mm_yr'], '.2f')} | "
                f"{_fmt_num(rrow['pct_sites_gt_3mm_yr'], '.1f')}% | "
                f"{_fmt_num(rrow['pct_sites_gt_5mm_yr'], '.1f')}% |"
            )

    if assessment["is_synthetic_demo"]:
        checklist = [
            "1. Log in to [EGMS Explorer](https://egms.land.copernicus.eu/) with your EU Login.",
            f"2. Download **Level 2B (Calibrated LOS)** and/or **Level 3 (Ortho UD/EW)** "
            f"for 100 km tile(s): {tiles}.",
            "3. Save the downloaded `.csv`, `.csv.gz`, or `.zip` files into `data/raw/egms/`.",
            "4. Run the real pipeline (omitting `--demo`):",
            "   ```bash",
            "   .venv/bin/python -m bicaz_lifeline.insar_hydro.cli",
            "   ```",
        ]
    else:
        has_l2b = "L2B_LOS" in prods
        l2b_note = (
            "Level 2B (LOS) scatterers are included in this run."
            if has_l2b
            else (
                "Optional densification: add **EGMS Level 2B (Calibrated LOS)** tiles for "
                f"{tiles} into `data/raw/egms/` for ~20 m scatterer resolution along narrow "
                "DN15 road cuts."
            )
        )
        if su_src:
            handoff_note = (
                f"Contract-validated hazard scores (`H_A`–`H_D`) for all {n_total_units} "
                "geomorphological hillslope units have been exported to "
                "`data/shared/slope_hazards.parquet` (and `.csv`) for downstream road-network "
                "LII criticality ranking."
            )
        else:
            handoff_note = (
                "Pass `--slope-units <path/to/slope_units.gpkg>` to aggregate EGMS scatterers "
                "onto geomorphological hillslope polygons and attach static `H_A` scores."
            )
        checklist = [f"- {handoff_note}", f"- {l2b_note}"]

    lines.extend(["", "---", "", "## 4. Handoff & Recommendations", "", *checklist, ""])

    out.write_text("\n".join(lines), encoding="utf-8")
    return out

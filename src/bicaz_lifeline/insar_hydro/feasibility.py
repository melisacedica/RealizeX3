"""Week 1 Go/No-Go feasibility assessment and Markdown report generation for Bicaz."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd


def evaluate_bicaz_feasibility(
    qa_summary: dict[str, Any],
    hazards_df: pd.DataFrame,
    era5_summary: dict[str, Any],
    recommended_tiles: list[str] | None = None,
    is_synthetic_demo: bool = False,
    products_present: list[str] | None = None,
) -> dict[str, Any]:
    """Evaluate spatial/temporal InSAR coverage and hydro-deformation detectability."""
    n_pts = int(qa_summary.get("n_filtered_points") or 0)
    density = float(qa_summary.get("density_pts_per_km2") or 0.0)
    n_epochs = int(qa_summary.get("n_epochs") or 0)
    revisit = float(qa_summary.get("median_revisit_days") or 999.0)

    has_active_vel = (
        bool((hazards_df["mean_vel_mm_yr"].abs() >= 5.0).any())
        if not hazards_df.empty and "mean_vel_mm_yr" in hazards_df.columns
        else False
    )
    has_wtc_signal = (
        bool((hazards_df["max_wtc_coherence"] >= 0.65).any())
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
            "Drop real EGMS L2B/L3 tiles into data/raw/egms/ and re-run for the final verdict."
        )
    elif criteria["sufficient_scatterers"] and criteria["temporal_continuity"]:
        if criteria["signal_detectability"]:
            verdict = "GO"
            rationale = (
                "High scatterer density, >=100 Sentinel-1 epochs, and detectable deformation / "
                "hydro-mechanical coherence support proceeding directly to full DN15 scoring."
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
            "Insufficient QA-filtered EGMS scatterers or acquisition epochs over Bicaz AOI; "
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
    }


def write_feasibility_report(
    assessment: dict[str, Any],
    output_path: Path | str,
) -> Path:
    """Write Person 1 Week 1 Go/No-Go feasibility report as Markdown."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    qa = assessment["qa_summary"]
    era5 = assessment["era5_summary"]
    hazards: pd.DataFrame = assessment["hazards_table"]
    tiles = ", ".join(f"`{t}`" for t in assessment["recommended_tiles"])
    mode_tag = "SYNTHETIC DEMO + REAL ERA5-LAND" if assessment["is_synthetic_demo"] else "REAL EGMS"

    lines = [
        "# Person 1 — Week 1 Bicaz Lake & DN15 Feasibility Report",
        "",
        f"> **Status / Verdict**: **{assessment['verdict']}** (`{mode_tag}`)",
        "",
        assessment["rationale"],
        "",
        "---",
        "",
        "## 1. Real ERA5-Land Hydrological Forcing (2020–2025)",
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
        "### Annual Precipitation Totals (Bicaz Corridor Mean)",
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
            f"| Raw scatterers in AOI | {qa.get('n_raw_points')} |",
            (
                f"| QA-filtered scatterers | {qa.get('n_filtered_points')} "
                f"({qa.get('retention_pct')}%) |"
            ),
            f"| AOI area / point density | {qa.get('aoi_area_km2')} km² / "
            f"{qa.get('density_pts_per_km2')} pts/km² |",
            f"| Acquisition epochs | {qa.get('n_epochs')} ({qa.get('start_date')} → "
            f"{qa.get('end_date')}) |",
            f"| Median revisit interval | {qa.get('median_revisit_days')} days |",
            f"| Median temporal coherence | {coh_str} |",
            f"| Median model RMSE | {qa.get('median_rmse_mm')} mm |",
            "",
            "---",
            "",
            f"## 3. Slope-Unit Hazard Scoring Preview (Models B, C, D){egms_note}",
            "",
            "| `slope_id` | Locality | Pts | Mean Vel (mm/yr) | Changepoint | ΔVel (mm/yr) | "
            "Peak WTC | Lag (d) | `H_B` | `H_C` | `H_D` |",
            "| :--- | :--- | ---: | ---: | :---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )

    for _, row in hazards.iterrows():
        cp_raw = row.get("changepoint_date")
        cp = str(cp_raw) if pd.notna(cp_raw) else "—"
        dv = row.get("delta_vel_mm_yr", 0.0)
        loc = str(row.get("slope_label") or row["slope_id"])
        lines.append(
            f"| `{row['slope_id']}` | {loc} | {int(row['n_egms_points'])} | "
            f"{row['mean_vel_mm_yr']:+.2f} | {cp} | {dv:+.2f} | "
            f"{row['max_wtc_coherence']:.3f} | {row['dominant_lag_days']:.1f} | "
            f"{row['H_B']:.3f} | {row['H_C']:.3f} | {row['H_D']:.3f} |"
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
            "Level 2B (LOS) is already included."
            if has_l2b
            else (
                "Optional enhancement: add **EGMS Level 2B (Calibrated LOS)** tiles for "
                f"{tiles} into `data/raw/egms/` for finer ~20 m scatterer density along DN15 "
                "road cuts."
            )
        )
        checklist = [
            f"- {l2b_note}",
            "- Once Person 2 delivers `data/shared/slope_units.gpkg`, re-run with "
            "`--slope-units data/shared/slope_units.gpkg` so `data/shared/slope_hazards.*` "
            "aligns 1:1 with Person 2's hillslope polygons.",
        ]

    lines.extend(["", "---", "", "## 4. Next Steps & Recommendations", "", *checklist, ""])

    out.write_text("\n".join(lines), encoding="utf-8")
    return out

# InSAR & Hydrological Signal Processing (`insar_hydro`)

Temporal deformation and hydro-meteorological hazard modeling for the Bicaz Lake & DN15 corridor (`2020–2025`), combining Sentinel-1 EGMS ground motion time series with ERA5-Land daily precipitation and soil moisture.

**Walkthrough & Roadmap**: See [`docs/INSAR_HYDRO_WALKTHROUGH.md`](../../../docs/INSAR_HYDRO_WALKTHROUGH.md) for the end-to-end implementation walkthrough, project milestones, and general end goal, and [`docs/PERSON1_TUTORIAL.md`](../../../docs/PERSON1_TUTORIAL.md) for the deeper radar-physics and DSP equations.

## Modules

- `egms.py` — Multi-tile Sentinel-1 EGMS Level 2B (LOS) and Level 3 (Vertical & East-West) ingestion, EPSG:3035 geodesy, 2D along-motion projection, and QA filtering.
- `era5.py` — Multi-station ERA5-Land daily precipitation and 3-layer soil moisture retrieval, causal antecedent rainfall windows, and nearest-station matching by hillslope centroid.
- `models.py` — Multi-layer hillslope GeoPackage loading, non-duplicating two-stage spatial join (`within` + 50 m boundary snap), sub-catchment kinematic core extraction, forest canopy static-prior fallback, Models B/C/D hazard scoring, and sensitivity analysis:
  - **Model B (`H_B`)**: OLS and Theil-Sen mean deformation velocity
  - **Model C (`H_C`)**: Piecewise-linear velocity changepoints & harmonic seasonal regression (mBIC)
  - **Model D (`H_D`)**: Causal lagged rainfall correlation & Morlet Wavelet Transform Coherence (WTC) with AR(1) significance
- `viz.py` — Corridor velocity maps (PNG + interactive Leaflet HTML with hillslope overlays), dual-axis displacement-rainfall series, WTC scalograms, and Models A–D comparison figures.
- `feasibility.py` — Coverage assessment, QA diagnostics, and Markdown hazard report generation.
- `cli.py` — End-to-end command-line runner.

## Usage

```bash
# Run full corridor hazard scoring against delineated hillslope units
python -m bicaz_lifeline.insar_hydro.cli

# Refresh multi-station 2020-2025 ERA5-Land data and specify a custom GeoPackage
python -m bicaz_lifeline.insar_hydro.cli --fetch-era5 --slope-units data/shared/slope_units.gpkg
```

## Shared Interface Handoffs

- **Consumes**: `data/shared/slope_units.gpkg` (or `data/processed/p2_geomorph/dn15_geomorphology_hazard_3844.gpkg`, layer `candidate_slopes`)
- **Produces**:
  - `data/shared/slope_hazards.parquet` & `data/shared/slope_hazards.csv` (contract-validated `slope_id`, `n_egms_points`, `H_A`, `H_B`, `H_C`, `H_D` across all hillslope units)
  - `data/processed/p1_insar_hydro/model_comparison.csv` & `hydro_window_sensitivity.csv`
  - `outputs/maps/p1_egms_*.png|.html`, `outputs/figures/p1_*.png`, `outputs/reports/p1_insar_hazard_report.md`

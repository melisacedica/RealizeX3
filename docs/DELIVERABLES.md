# Project Deliverables & Workstream Tracker

> Tracks real repository deliverables across all three workstreams toward the final **Models A–D DN15 road-criticality ranking** (`data/shared/lii_rankings.parquet`), historical validation, and research deliverable. See [`TEAM_ROLES_AND_NEXT_STEPS.md`](TEAM_ROLES_AND_NEXT_STEPS.md) for detailed per-role action items.

---

## Person 1 — InSAR & Hydrological Signal Processing (`src/bicaz_lifeline/insar_hydro/`)

- [x] Ingested & QA-filtered **20,925** Sentinel-1 EGMS L3 (`U` + `E`) scatterers (`99.95%` retention, `303` epochs `2020–2025`, `6.0 d` revisit, `1.7 mm` median RMSE) across 4 intersecting 100 km tiles (`E54N27`, `E54N28`, `E55N27`, `E55N28`) with 2D along-motion projection.
- [x] Retrieved **6-station** ERA5-Land daily precipitation & 3-layer volumetric soil moisture (`2020–2025`, `2,192` days) with zero-leakage causal antecedent windows (`7–90 d`) matched spatially per hillslope centroid.
- [x] Performed two-stage `EPSG:3844` spatial join onto all **38** DN15 hillslope units (`14` InSAR-observed via sub-catchment kinematic core anti-dilution + `24` canopy-occluded forest units via static-prior fallback `H_A`).
- [x] Computed **Model B** (OLS & Theil-Sen velocity `H_B`), **Model C** (piecewise-linear changepoints & harmonic seasonality via mBIC `H_C`), **Model D** (causal lagged correlation & Morlet Wavelet Transform Coherence `H_D` with 40 AR(1) red-noise surrogates), plus `A–D` rank & rainfall-window sensitivity diagnostics (`data/processed/p1_insar_hydro/`).
- [x] **Shared Handoff & Outputs**:
  - Contract-validated [`data/shared/slope_hazards.parquet`](../data/shared/slope_hazards.parquet) & `.csv` (`38` units, zero nulls in `H_A–H_D`).
  - Corridor velocity maps (`outputs/maps/p1_egms_*.png`), dual-axis displacement-rainfall plots, WTC scalograms & Model A–D comparison figure (`outputs/figures/p1_*.png`).
  - Hazard & sensitivity report ([`outputs/reports/p1_insar_hazard_report.md`](../outputs/reports/p1_insar_hazard_report.md)) and executed analysis notebook ([`notebooks/01_insar_hydro/01_insar_hydro_analysis.ipynb`](../notebooks/01_insar_hydro/01_insar_hydro_analysis.ipynb)).
- [ ] *(Optional precision upgrade)* Add EGMS Level 2B (~20 m Calibrated LOS) tiles for narrow DN15 road-cut densification & finalize manuscript DSP/case-study sections.

---

## Person 2 — Geomorphology, Terrain & Historical Validation (`src/bicaz_lifeline/geomorph/`, `01_*.py`–`05_*.py`)

- [x] Mosaicked 30 m Copernicus DEM (GLO-30) in `EPSG:3844` and derived Priority-Flood + D8 hydrology, slope steepness, aspect, TPI, and TWI (`01_prepare_data.py`, `02_terrain_and_slopes.py`).
- [x] Delineated **38** hillslope units (`candidate_slopes` with static geomorphology `morpho_index` baseline `H_A`) and generated DN15 geomorphology & susceptibility maps (`data/processed/p2_geomorph/dn15_geomorphology_hazard_3844.gpkg`, `harta_geomorfologica_risc_dn15.png`, `dn15_validation_table.csv`).
- [x] Built runout-buffer road exposure crosswalk (`05_slope_to_road_crosswalk.py` → `outputs/slope_edge_links.parquet`, `10,817` links across `20` corridor hillslopes + `outputs/harta_verificare_crosswalk.png`).
- [ ] Normalize `slope_edge_links.parquet` to the shared contract (`direct` / `probable` / `indirect_or_uncertain`, string `slope_id`, geometric `exposure_weight`) and publish to `data/shared/slope_edge_links.parquet` & `data/shared/slope_units.gpkg`.
- [ ] Georeference and populate the 73 documented DN15 historical landslide impact points (Cimpoeșu, 2025) in `data/processed/p2_geomorph/cimpoesu_2025_points.csv` for historical model validation.

---

## Person 3 — Road Network Topology, LII & 4-Model Prioritization (`src/bicaz_lifeline/network/`)

- [x] Built directed, travel-time-weighted OSMnx/NetworkX road graph (`5,993` nodes, `13,422` directed edges) and exported `data/shared/road_edges.gpkg` + `road_edges.manifest.json`.
- [x] Allocated GHSL 2020 population (`23,208` assigned residents across `961` road nodes), generated `outputs/maps/p3_network_population_map.png`, and computed initial single-link & 250 m footprint LII closure scenarios (`outputs/reports/p3_lii_scenarios.csv`; see [`NETWORK_POPULATION_RESULTS.md`](NETWORK_POPULATION_RESULTS.md)).
- [x] Implemented the `Models A–D` composite risk ranking, pairwise model comparison (`C` vs `D`), and uncertainty/aggregation sensitivity engine (`src/bicaz_lifeline/network/evaluation.py`).
- [ ] Expand single-link closure sweep across exposed DN15 corridor links, verify provisional hospital entrance pins & detour passability, and run `python -m bicaz_lifeline.network rank --overwrite` once `data/shared/slope_edge_links.parquet` is finalized to publish `data/shared/lii_rankings.parquet`.

---

## Joint Final Synthesis & End Goal

- [ ] Cross-validate `H_A–H_D` and `risk_A–risk_D` against georeferenced Cimpoeșu (2025) historical DN15 impact locations and the 2019 rehabilitation sector.
- [ ] Finalize comparative `Model A → B → C → D` tables, flagship bottleneck case studies, methodological limitations, research manuscript, and defense presentation.

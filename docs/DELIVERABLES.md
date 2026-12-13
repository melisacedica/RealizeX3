# Project Deliverables & Workstream Tracker

> Tracks real repository deliverables across all three workstreams toward the final **Models A–D DN15 road-criticality ranking** (`data/shared/lii_rankings.parquet`), historical validation, and research deliverable. See [`TEAM_ROLES_AND_NEXT_STEPS.md`](TEAM_ROLES_AND_NEXT_STEPS.md) for detailed per-role action items.

---

## Person 1 — InSAR & Hydrological Signal Processing (`src/bicaz_lifeline/insar_hydro/`)

- [x] Ingested & QA-filtered **20,925** Sentinel-1 EGMS L3 (`U` + `E`) scatterers (`99.95%` retention, `303` epochs `2020–2025`, `6.0 d` revisit, `1.7 mm` median RMSE) across 4 intersecting 100 km tiles (`E54N27`, `E54N28`, `E55N27`, `E55N28`) with 2D along-motion projection.
- [x] Streamed & QA-filtered **49** Sentinel-1 EGMS Level 2B (~20 m Calibrated LOS) zip archives across 4 tracks (`007` DESC, `058` ASC, `109` DESC, `131` ASC; `1,287,075` raw → `889,217` QA in corridor bbox → `461,717` near hillslope units & 250 m DN15 impact sites) with per-track aggregation (`l2b_track_comparison.csv`) and hybrid L3+L2B fusion (`l2b_vs_l3_comparison.csv`).
- [x] Retrieved **6-station** ERA5-Land daily precipitation & 3-layer volumetric soil moisture (`2020–2025`, `2,192` days) with zero-leakage causal antecedent windows (`7–90 d`) matched spatially per hillslope centroid.
- [x] Performed two-stage `EPSG:3844` spatial join + hybrid L3/L2B densification onto all **38** DN15 hillslope units (`19` InSAR-observed: `13` L3 2D + `6` L2B-densified via sub-catchment kinematic core anti-dilution; `19` canopy-occluded forest units via static-prior fallback `H_A`).
- [x] Computed **Model B** (OLS & Theil-Sen velocity `H_B`), **Model C** (piecewise-linear changepoints & harmonic seasonality via mBIC `H_C`), **Model D** (causal lagged correlation & Morlet Wavelet Transform Coherence `H_D` with 40 AR(1) red-noise surrogates), plus `A–D` rank & rainfall-window sensitivity diagnostics (`data/processed/p1_insar_hydro/`).
- [x] Ran exploratory comparison of Models A–D against the **73** extracted Cimpoeșu (2025) DN15 impacts (`historical_validation_models.csv`, withheld from formal predictive validation claims per [`NETWORK_RANKING_REVIEW.md`](NETWORK_RANKING_REVIEW.md) and [`paper/DN15_RESEARCH_PAPER.md` §5.4](../paper/DN15_RESEARCH_PAPER.md#54-why-historical-records-were-withheld-from-predictive-validation) due to synthetic map-extraction artifacts) and measured **2020–2025 post-2019 rehabilitation residual creep** via ~20 m L2B scatterers (`historical_rehab_l2b_by_sector.csv`: `73/73` sites covered, median P90 `2.00 mm/yr`, `0% >= 5 mm/yr`, `8.2% >= 3 mm/yr`).
- [x] **Shared Handoff & Outputs**:
  - Contract-validated [`data/shared/slope_hazards.parquet`](../data/shared/slope_hazards.parquet) & `.csv` (`38` units, zero nulls in `H_A–H_D`).
  - Corridor velocity & L2B density maps (`outputs/maps/p1_egms_*.png`), dual-axis displacement-rainfall plots, WTC scalograms, Model A–D comparison & historical validation figures (`outputs/figures/p1_*.png`).
  - Hazard & sensitivity report ([`outputs/reports/p1_insar_hazard_report.md`](../outputs/reports/p1_insar_hazard_report.md)), paper sections ([`docs/P1_PAPER_SECTIONS.md`](P1_PAPER_SECTIONS.md)), and executed analysis notebook ([`notebooks/01_insar_hydro/01_insar_hydro_analysis.ipynb`](../notebooks/01_insar_hydro/01_insar_hydro_analysis.ipynb)).

---

## Person 2 — Geomorphology, Terrain & Historical Validation (`src/bicaz_lifeline/geomorph/`, `01_*.py`–`05_*.py`)

- [x] Mosaicked 30 m Copernicus DEM (GLO-30) in `EPSG:3844` and derived Priority-Flood + D8 hydrology, slope steepness, aspect, TPI, and TWI (`01_prepare_data.py`, `02_terrain_and_slopes.py`).
- [x] Delineated **38** hillslope units (`candidate_slopes` with static geomorphology `morpho_index` baseline `H_A`) and generated DN15 geomorphology & susceptibility maps (`data/processed/p2_geomorph/dn15_geomorphology_hazard_3844.gpkg`, `harta_geomorfologica_risc_dn15.png`, `dn15_validation_table.csv`).
- [x] Built runout-buffer road exposure crosswalk (`05_slope_to_road_crosswalk.py` → `outputs/slope_edge_links.parquet`, `10,817` links across `20` corridor hillslopes + `outputs/harta_verificare_crosswalk.png`) and populated **73** georeferenced historical DN15 landslide impact points (Cimpoeșu, 2025) in [`data/processed/p2_geomorph/cimpoesu_2025_points.csv`](../data/processed/p2_geomorph/cimpoesu_2025_points.csv) & `matched_historical_impacts.csv`.
- [x] **Shared Handoff**: Published [`data/shared/slope_edge_links.parquet`](../data/shared/slope_edge_links.parquet), [`data/shared/slope_units.gpkg`](../data/shared/slope_units.gpkg), and [`data/shared/slope_handoff.manifest.json`](../data/shared/slope_handoff.manifest.json) (see [`SLOPE_SHARED_HANDOFF.md`](SLOPE_SHARED_HANDOFF.md)).
- [ ] Physical exposure review of the runout-buffer classification (`direct` = `10,801` / `probable` = `12` / `indirect_or_uncertain` = `4`).

---

## Person 3 — Road Network Topology, LII & 4-Model Prioritization (`src/bicaz_lifeline/network/`)

- [x] Built directed, travel-time-weighted OSMnx/NetworkX road graph (`5,993` nodes, `13,422` directed edges) and exported `data/shared/road_edges.gpkg` + `road_edges.manifest.json`.
- [x] Completed full DN15 single-link closure sweep (`255` directed edges across `131` physical links in `data/processed/p3_network/dn15_full/`), slope-data adapter (`data/processed/p3_network/slope_integration/slope_edge_links.parquet` with `direct=10,801`, `probable=12`, `indirect_or_uncertain=4`), and `Models A–D` ranking/sensitivity engine (`src/bicaz_lifeline/network/evaluation.py`).
- [x] Executed official 4-Model ranking & audit (`data/shared/lii_rankings.parquet`, `data/shared/lii_rankings.manifest.json`, `data/processed/p3_network/evaluation/`, [`NETWORK_MODEL_RANKINGS.md`](NETWORK_MODEL_RANKINGS.md), [`NETWORK_RANKING_REVIEW.md`](NETWORK_RANKING_REVIEW.md)) plus comparative corridor figure (`outputs/figures/p3_models_abcd_road_comparison.png`).
- [x] Preserved [`data/shared/lii_rankings.manifest.json`](../data/shared/lii_rankings.manifest.json) as-audited so `data/processed/p3_network/evaluation/run.json` and `review.manifest.json` SHA-256 audit chains remain intact (all 6 assessed slopes `1, 2, 5, 6, 15, 16` have byte-identical `H_A–H_D` scores across both `slope_hazards.parquet` revisions).

---

## Joint Final Synthesis & End Goal

- [x] Cross-validated `H_A–H_D` against the 73 georeferenced Cimpoeșu (2025) historical DN15 impact locations and monitored the 2019 rehabilitation sector via ~20 m EGMS L2B (`docs/P1_PAPER_SECTIONS.md`, `outputs/reports/p1_insar_hazard_report.md`).
- [x] Finalized joint manuscript ([PDF](../paper/DN15_RESEARCH_PAPER.pdf), [Markdown](../paper/DN15_RESEARCH_PAPER.md), [Typst](../paper/DN15_RESEARCH_PAPER.typ)) and presentation materials ([slides](../presentation/DN15_team_presentation_final1.pptx), [script](../presentation/DN15_team_script.md), [demo video](../presentation/bicaz_lifeline_demo_2min.mp4)).

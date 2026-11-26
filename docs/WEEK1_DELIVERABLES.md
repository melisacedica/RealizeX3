# Week 1 Deliverables & Go/No-Go Tracker

## Person 1 — InSAR & Hydrological Signal Processing (Time-Series & DSP Lead)
- [ ] Acquire & QA-filter Sentinel-1 EGMS L2B (LOS) and L3 (Vertical / East-West) points (2020–2025) around Bicaz Lake & DN15.
- [ ] Retrieve ERA5-Land daily precipitation & soil moisture (2020–2025) and align cumulative rainfall windows to Sentinel-1 revisit timestamps.
- [ ] **Deliverable 1.1**: EGMS point coverage & velocity map (`outputs/maps/p1_egms_point_map.*`).
- [ ] **Deliverable 1.2**: 3–5 dual-axis time-series plots (displacement vs. rainfall) (`outputs/figures/p1_dual_axis_*.png`).
- [ ] **Deliverable 1.3**: Go/No-Go Feasibility Verdict for Bicaz (`outputs/reports/p1_bicaz_feasibility_verdict.md`), assessing:
  - Spatial density of coherent EGMS scatterers along vegetated / forested DN15 slopes.
  - Temporal continuity & noise floor (2020–2025).
  - Detectability of seasonal / rainfall-driven non-linear deformation signals.

---

## Person 2 — Geomorphology, Terrain & Historical Validation (Spatial GIS Lead)
- [ ] Process 30m Copernicus DEM (GLO-30) for slope steepness, aspect, and terrain geometry.
- [ ] Extract & georeference the 73 documented DN15 impact points (Cimpoeșu, 2025) and regional susceptibility baseline (Model A).
- [ ] **Deliverable 2.1**: Terrain and landslide overview map (`outputs/maps/p2_terrain_landslide_map.*`).
- [ ] **Deliverable 2.2**: GeoPackage of candidate slope polygons (`slope_id`) and historical impact points (`data/shared/slope_units.gpkg`).
- [ ] **Deliverable 2.3**: Validation dataset summary table (`outputs/reports/p2_validation_table.csv`).

---

## Person 3 — Road Network Topology & Population Exposure (Network Science Lead)
- [x] Build directed, travel-time-weighted OSMnx/NetworkX road graph extending beyond the lake catchment for realistic detours.
- [x] Overlay settlements, emergency facilities, and GHSL (GHS-POP) population grids.
- [x] **Deliverable 3.1**: Working NetworkX graph & exported `edge_id` layer (`data/shared/road_edges.gpkg`).
- [x] **Deliverable 3.2**: Population-weighted road network map (`outputs/maps/p3_network_population_map.*`).
- [x] **Deliverable 3.3**: Preliminary DN15 road-closure simulation & initial LII metrics (`outputs/reports/p3_preliminary_closure_sim.*`).

Computed on the saved pilot graph using GHSL 2020. See
[Person 3 population results](NETWORK_POPULATION_RESULTS.md) for the ten scenarios,
allocation exclusions and LII sensitivity. These are preliminary artifacts;
larger-extent detours, passability, service locations and scenario assumptions
still require validation. Final Models A–D rankings await the team hazard/exposure inputs.

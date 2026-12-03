# Team Responsibilities, Shared Handoffs & Remaining Action Plan

This document maps out **what each team member has already completed**, **what each person needs to do next**, and the **exact cross-team contract alignment** required to produce the final `Models A–D` road-criticality rankings (`data/shared/lii_rankings.parquet`), historical validation, and research deliverable.

---

## 1. Team Overview & Shared Handoff Status

| Role | Owned Code & Workspace | Canonical Shared Outputs | Current Status |
| :--- | :--- | :--- | :--- |
| **Person 1** — *Time-Series & DSP Lead* | `src/bicaz_lifeline/insar_hydro/`, `tests/test_insar_hydro.py` | `data/shared/slope_hazards.parquet` & `.csv` | Generated locally & contract-validated (`38` units, zero nulls); ready to commit & push |
| **Person 2** — *Spatial GIS & Geomorphology Lead* | `src/bicaz_lifeline/geomorph/`, `src/bicaz_lifeline/01_*.py`–`05_*.py` | `data/shared/slope_units.gpkg`, `data/shared/slope_edge_links.parquet` | `candidate_slopes` & `outputs/slope_edge_links.parquet` built; needs schema normalization into `data/shared/` + historical points |
| **Person 3** — *Road Network & Lifeline Science Lead* | `src/bicaz_lifeline/network/`, `tests/test_network*.py` | `data/shared/road_edges.gpkg`, `data/shared/lii_rankings.parquet` | `road_edges.gpkg`, GHSL population & `rank` engine complete; needs expanded DN15 sweep + final `rank` run |

```mermaid
flowchart LR
    P2_SU["P2: slope_units.gpkg (38 polygons, H_A)"]
    P1_HZ["P1: slope_hazards.parquet (H_A to H_D, READY)"]
    P3_ED["P3: road_edges.gpkg (13,422 edges, ON MAIN)"]
    P2_LK["P2: slope_edge_links.parquet (Normalize + move to data/shared/)"]
    P3_SW["P3: Expanded DN15 Closure Sweep (edge_metrics.csv)"]
    P3_RK["P3: network rank -> lii_rankings.parquet"]
    VAL["Joint: Historical Validation (Cimpoesu 2025) and Final Paper"]

    P2_SU --> P1_HZ
    P2_SU --> P2_LK
    P3_ED --> P2_LK
    P1_HZ --> P3_RK
    P2_LK --> P3_RK
    P3_SW --> P3_RK
    P3_RK --> VAL
```

---

## 2. Person 1 — InSAR & Hydrological Signal Processing

**Scope**: All 1D temporal signals, Sentinel-1 EGMS displacement ingestion, ERA5-Land precipitation & soil moisture forcing, Models B/C/D, and `data/shared/slope_hazards.parquet`.

### Already Completed
- Built the complete `insar_hydro` pipeline ([egms.py](../src/bicaz_lifeline/insar_hydro/egms.py), [era5.py](../src/bicaz_lifeline/insar_hydro/era5.py), [models.py](../src/bicaz_lifeline/insar_hydro/models.py), [viz.py](../src/bicaz_lifeline/insar_hydro/viz.py), [feasibility.py](../src/bicaz_lifeline/insar_hydro/feasibility.py), [cli.py](../src/bicaz_lifeline/insar_hydro/cli.py)).
- Processed **20,925** QA-filtered real EGMS L3 scatterers (`U` + `E`, 303 epochs `2020–2025`) and **6-station** DN15 ERA5-Land daily hydrology (`2,192` days).
- Spatially joined EGMS scatterers onto all **38** geomorphological hillslope units (`14` InSAR-observed via sub-catchment kinematic core extraction + `24` forest-occluded units via static-prior fallback `H_A`).
- Exported contract-validated `data/shared/slope_hazards.parquet` & `.csv` (`validate_slope_hazards(allow_null_ha=False)` PASS), Model A–D rank comparisons, and 7d–90d rainfall-window sensitivity diagnostics.

### What Person 1 Needs to Do Next
1. **Publish the shared hazard handoff on a `p1/*` branch & merge to `main`**:
   - Commit the updated `insar_hydro` code, tests, and docs, and force-add the gitignored shared handoff so Person 3 can consume it directly:
     ```bash
     git add -f data/shared/slope_hazards.parquet data/shared/slope_hazards.csv
     ```
2. **Optional precision upgrade — EGMS Level 2B (~20 m Calibrated LOS)**:
   - Download EGMS L2B calibrated ascending/descending tiles (`E54N27`, `E54N28`, `E55N27`, `E55N28`) into `data/raw/egms/` and re-run `.venv/bin/python -m bicaz_lifeline.insar_hydro.cli` to test whether ~20 m scatterers (guardrails, bridges, retaining walls) recover deformation signals on narrow DN15 road cuts missed by 100 m L3 cells.
3. **Re-run once if Person 2 refines hillslope polygons**:
   - If Person 2 splits large semi-basins or publishes a revised `data/shared/slope_units.gpkg`, re-run `.venv/bin/python -m bicaz_lifeline.insar_hydro.cli` (one command automatically picks up `data/shared/slope_units.gpkg` and regenerates `slope_hazards.parquet`).
4. **Lead the physical hazard & DSP paper/presentation sections**:
   - Write up Sentinel-1 radar geometry, causal ERA5-Land alignment, Models B/C/D methodology, physical case studies (`S1`/`S2` Hangu-Ruginești 2025 acceleration, `S16` Alexandru cel Bun 77-day WTC lag, `S32` Piatra Neamț), rainfall-window stability, and honest SAR limitations (C-band forest decorrelation, N–S polar orbit insensitivity, 5–6 year period ceiling).

---

## 3. Person 2 — Spatial GIS, Geomorphology & Historical Validation

**Scope**: Copernicus GLO-30 DEM derivatives, hillslope polygon delineation (`slope_id`), static geomorphological baseline (`H_A`), downslope road exposure crosswalk (`slope_edge_links.parquet`), and historical DN15 impact inventory (Cimpoeșu, 2025).

### Already Completed
- Mosaicked 30 m Copernicus DEM in `EPSG:3844` and derived slope, aspect, TPI, TWI, and Priority-Flood + D8 hydrology (`01_prepare_data.py`, `02_terrain_and_slopes.py`).
- Delineated **38** hillslope units (`candidate_slopes` in `data/processed/p2_geomorph/dn15_geomorphology_hazard_3844.gpkg`) with static geomorphology (`morpho_index`) and regional susceptibility maps (`03_susceptibility_and_risk.py`, `04_historical_validation.py`).
- Built `05_slope_to_road_crosswalk.py`, matching **20** plausible hillslopes onto `data/shared/road_edges.gpkg` (`outputs/slope_edge_links.parquet`, `10,817` links).

### What Person 2 Needs to Do Next
1. **Normalize `slope_edge_links.parquet` to the shared contract & publish to `data/shared/`** *(Immediate unblocker for Person 3's `network rank`)*:
   - **Map `uncertainty_category` to the contract vocabulary** ([contracts.py](../src/bicaz_lifeline/contracts.py#L24-L26) & [INTERFACES.md](INTERFACES.md#L71)):
     - `"low"` → `"direct"`
     - `"medium"` → `"probable"`
     - `"high"` → `"indirect_or_uncertain"`
   - **Store `slope_id` and `edge_id` as strings (`str`)**: cast `links_df["slope_id"] = links_df["slope_id"].astype(str)` and `links_df["edge_id"] = links_df["edge_id"].astype(str)` before writing Parquet (required by `network/evaluation.py`).
   - **Check `exposure_weight` independence from hazard scores**: in `05_slope_to_road_crosswalk.py` (lines 105–108), `exposure_weight = prox_w * haz_w * contact_w` currently includes `hazard_score_100 / 100` (which already contains static terrain + EGMS velocity). Because Person 3 computes `H_m(s) * exposure_weight * uncertainty_weight` for each model `m ∈ {A, B, C, D}`, removing `haz_w` (keeping purely geometric exposure `prox_w * contact_w`) avoids double-counting Model A/B inside Models C and D! Confirm this choice with Person 3.
   - **Publish to `data/shared/slope_edge_links.parquet`** and validate against `validate_slope_edge_links`:
     ```bash
     git add -f data/shared/slope_edge_links.parquet
     ```
2. **Publish canonical `data/shared/slope_units.gpkg` (and optional semi-basin refinement)**:
   - Export `candidate_slopes` as layer `slope_units` in `data/shared/slope_units.gpkg` with string `slope_id`, `H_A = morpho_index`, and `has_historical_impact`.
   - *Optional refinement*: `slope_id` `1`, `2`, `15`, and `16` currently cover `60–184 km²` along the main Bistrița / Bicaz Lake stem. Subdividing them into smaller (~1–5 km²) valley-wall sub-units (if time permits) will give finer spatial localization along DN15; if kept as-is, document the semi-basin delineation scale explicitly.
3. **Populate the 73 Documented Historical Impact Points (Cimpoeșu, 2025)**:
   - `data/processed/p2_geomorph/cimpoesu_2025_points.csv` is currently an empty 0-row template (`historical_impact_points` layer has `0` features).
   - Georeference the documented DN15 landslide impact points (lat/lon or `km_dn15`) plus the 2019 DN15 rehabilitation sector, re-run `04_historical_validation.py`, and export matched `(point_id, slope_id, edge_id)` so the team can validate Models A–D against real road damage events.
4. **Lead the geomorphology, exposure crosswalk & historical validation paper/presentation sections**:
   - Document DEM terrain indices, slope-unit delineation, runout-buffer exposure rules, uncertainty classification, and historical impact validation hit rates.

---

## 4. Person 3 — Road Network Topology, LII & 4-Model Prioritization

**Scope**: Directed travel-time OSMnx road graph (`edge_id`), GHSL population allocation, road-closure simulations, Lifeline Isolation Index (`LII`), and comparative `Models A–D` road criticality ranking (`data/shared/lii_rankings.parquet`).

### Already Completed
- Built the modular `network` package (`graph.py`, `population.py`, `scenarios.py`, `consequences.py`, `evaluation.py`, `analysis.py`, `workflows.py`, `viz.py`, `cli.py`) with 39 passing tests.
- Exported `data/shared/road_edges.gpkg` (`5,993` nodes, `13,422` directed edges) and allocated GHSL 2020 population (`23,208` residents across `961` road nodes).
- Ran initial 5 single-link + 5 250 m footprint closure scenarios (`edge_metrics.csv`, `lii_sensitivity.csv`) and built the full `rank`, sensitivity, and `compare_models` framework.

### What Person 3 Needs to Do Next
1. **Expand DN15 single-link closure simulations across exposed corridor segments**:
   - Currently `scenarios.json` / `edge_metrics.csv` evaluates **5** sampled physical DN15 links (`9` directed edges), leaving `5,259` crosswalk-exposed edges in `not_simulated` status.
   - Expand `scenarios` + `sweep` (`--max-links` or targeting all DN15 physical links intersecting `slope_edge_links.parquet` within the study corridor) so the final `Model A–D` comparison evaluates a comprehensive sample of DN15 segments rather than 5 pilot links.
   - Verify whether `network_bbox_wgs84` adequately captures detours for all evaluated segments, and confirm vehicle-entrance coordinates for the two provisional hospital access proxies (Bicaz & Târgu Neamț) plus seasonal road-passability caveats.
2. **Execute the official 4-Model Risk Ranking (`network rank`)**:
   - Once `data/shared/slope_hazards.parquet` (P1) and contract-normalized `data/shared/slope_edge_links.parquet` (P2) are merged into `main`, run:
     ```bash
     MPLBACKEND=Agg .venv/bin/python -m bicaz_lifeline.network rank --overwrite
     ```
   - Inspect and commit the official outputs:
     - `data/shared/lii_rankings.parquet` & `data/shared/lii_rankings.manifest.json`
     - `data/processed/p3_network/evaluation/model_comparison.csv` (all 6 pairwise comparisons, especially **`C` vs `D`**)
     - `sensitivity_rankings.csv`, `sensitivity_comparison.csv` (`baseline`, `direct_only`, `equal_uncertainty`, `sum_capped`), and `coverage.csv`.
3. **Create final comparative criticality maps & lead the network/prioritization synthesis**:
   - Produce corridor maps comparing `rank_A`, `rank_B`, `rank_C`, and `rank_D` (highlighting links whose priority shifts under `Model C` and `Model D`, e.g., high-LII links under rainfall-coupled slopes).
   - Author the network modeling, LII formulation, sensitivity, and 4-model prioritization results sections of the paper and slides.

---

## 5. Joint Team Execution Sequence (To Final Deliverable)

Follow this exact order to avoid merge conflicts, stale graph checksums, or contract mismatches:

1. **Person 1** merges `p1/*` branch containing updated `insar_hydro/` and `data/shared/slope_hazards.parquet`.
2. **Person 2** merges `p2/*` branch containing contract-normalized `data/shared/slope_edge_links.parquet` (`direct`/`probable`/`indirect_or_uncertain`, string `slope_id`, geometric `exposure_weight`), `data/shared/slope_units.gpkg`, and populated `cimpoesu_2025_points.csv` *(if polygons change, Person 1 re-runs `insar_hydro.cli` in 1 minute to refresh `slope_hazards.parquet`)*.
3. **Person 3** runs expanded DN15 `scenarios` + `sweep` + `rank --overwrite` and merges `data/shared/lii_rankings.parquet` + `evaluation/` diagnostics.
4. **All 3 Leads** cross-validate top-ranked links and slopes (`H_A..H_D`, `risk_A..risk_D`) against the georeferenced Cimpoeșu (2025) impact inventory and select 2–3 flagship DN15 bottleneck case studies.
5. **All 3 Leads** assemble the final paper, publication figures, limitations discussion, and defense presentation deck (target: **11 December**).

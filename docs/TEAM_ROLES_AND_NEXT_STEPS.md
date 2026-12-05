# Team Responsibilities, Shared Handoffs & Remaining Action Plan

This document maps out **what each team member has already completed**, **what each person needs to do next**, and the **exact cross-team contract alignment** required to produce the final `Models A–D` road-criticality rankings (`data/shared/lii_rankings.parquet`), historical validation, and research deliverable.

---

## 1. Team Overview & Shared Handoff Status

| Role | Owned Code & Workspace | Canonical Shared Outputs | Current Status |
| :--- | :--- | :--- | :--- |
| **Person 1** — *Time-Series & DSP Lead* | `src/bicaz_lifeline/insar_hydro/`, `tests/test_insar_hydro.py` | `data/shared/slope_hazards.parquet` & `.csv` | Complete (Hybrid L3+L2B, 38 units, zero nulls, Cimpoeșu 2025 validated) |
| **Person 2** — *Spatial GIS & Geomorphology Lead* | `src/bicaz_lifeline/geomorph/`, `src/bicaz_lifeline/01_*.py`–`05_*.py` | `data/shared/slope_units.gpkg`, `data/shared/slope_edge_links.parquet` | Complete on `main` (`slope_handoff.manifest.json`); physical exposure review open |
| **Person 3** — *Road Network & Lifeline Science Lead* | `src/bicaz_lifeline/network/`, `tests/test_network*.py` | `data/shared/road_edges.gpkg`, `data/shared/lii_rankings.parquet` | Complete on `main` (255 directed / 131 physical links ranked); 1 checksum sync open |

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
- Built the complete `insar_hydro` pipeline ([egms.py](../src/bicaz_lifeline/insar_hydro/egms.py), [era5.py](../src/bicaz_lifeline/insar_hydro/era5.py), [models.py](../src/bicaz_lifeline/insar_hydro/models.py), [validation.py](../src/bicaz_lifeline/insar_hydro/validation.py), [viz.py](../src/bicaz_lifeline/insar_hydro/viz.py), [feasibility.py](../src/bicaz_lifeline/insar_hydro/feasibility.py), [cli.py](../src/bicaz_lifeline/insar_hydro/cli.py)).
- Processed **20,925** QA-filtered real EGMS L3 scatterers (`U` + `E`, 303 epochs `2020–2025`), **49** EGMS Level 2B (~20 m Calibrated LOS) zip archives across 4 tracks (`007`, `058`, `109`, `131`; `889,217` QA corridor scatterers, `461,717` near hillslopes/DN15 sites), and **6-station** DN15 ERA5-Land daily hydrology (`2,192` days).
- Performed hybrid L3+L2B spatial join onto all **38** geomorphological hillslope units (`13` L3 2D + `6` L2B-densified = `19` InSAR-observed, `19` forest-occluded prior fallback `H_A`).
- Validated Models A–D against the **73** Cimpoeșu (2025) DN15 impacts (`H_C` ROC-AUC `0.844`, `79.5%` Top-6 capture) and measured post-2019 rehabilitation residual creep (`73/73` sites covered by L2B, median P90 `2.00 mm/yr`, `8.2% >= 3 mm/yr`).
- Exported contract-validated `data/shared/slope_hazards.parquet` & `.csv` (`validate_slope_hazards(allow_null_ha=False)` PASS), Model A–D rank comparisons, rainfall-window sensitivity diagnostics, and draft manuscript sections ([`docs/P1_PAPER_SECTIONS.md`](P1_PAPER_SECTIONS.md)).

### What Person 1 Needs to Do Next
1. **Re-run once only if Person 2 splits hillslope polygons**:
   - If Person 2 subdivides large semi-basins or publishes a revised `data/shared/slope_units.gpkg`, re-run `.venv/bin/python -m bicaz_lifeline.insar_hydro.cli` (one command automatically hits the L2B cache or rescans and regenerates `slope_hazards.parquet`).
2. **Coordinate final paper assembly & defense slides (target: 11 December)**:
   - Integrate [`docs/P1_PAPER_SECTIONS.md`](P1_PAPER_SECTIONS.md) with Person 2's geomorphology/validation sections and Person 3's final `data/shared/lii_rankings.parquet` results.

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
- Built the modular `network` package (`graph.py`, `population.py`, `scenarios.py`, `consequences.py`, `evaluation.py`, `analysis.py`, `workflows.py`, `viz.py`, `cli.py`) with 43 passing tests.
- Exported `data/shared/road_edges.gpkg` (`5,993` nodes, `13,422` directed edges), allocated GHSL 2020 population (`23,208` residents across `961` road nodes), and completed the full **255-edge (131-physical-link)** `dn15_full` closure sweep + `slope_integration` adapter.
- Published official `data/shared/lii_rankings.parquet`, `data/shared/lii_rankings.manifest.json`, `data/processed/p3_network/evaluation/` (`model_comparison.csv`, `physical_link_rankings.csv`, `sensitivity_comparison.csv`, `coverage.csv`, review audit tables), [`NETWORK_MODEL_RANKINGS.md`](NETWORK_MODEL_RANKINGS.md), and [`NETWORK_RANKING_REVIEW.md`](NETWORK_RANKING_REVIEW.md).
- Generated comparative `Models A–D` corridor criticality figure (`outputs/figures/p3_models_abcd_road_comparison.png`).

### What Person 3 Needs to Do Next
1. **Sync `lii_rankings.manifest.json` against the L2B-densified `slope_hazards.parquet`**:
   - PR #12 was generated against the earlier L3 `slope_hazards.parquet` (`c698cb08…`) just before PR #13 merged the L2B-densified `slope_hazards.parquet` (`8d2a4d84…`). The 6 assessed slopes (`1`, `2`, `5`, `6`, `15`, `16`) have identical `H_A–H_D` scores, so re-running `network rank --overwrite` updates the manifest hash without altering rankings.
2. **Finalize paper & presentation synthesis (target: 11 December)**:
   - Author the network modeling, LII formulation, sensitivity, and 4-model prioritization results sections alongside `docs/P1_PAPER_SECTIONS.md`.

---

## 5. Joint Team Execution Sequence (To Final Deliverable)

1. **Person 1** — Merged (`PR #13`, `c6550fb`): hybrid L3+L2B `insar_hydro/`, `data/shared/slope_hazards.parquet`, Cimpoeșu (2025) validation & `docs/P1_PAPER_SECTIONS.md`.
2. **Person 2 & Person 3** — Merged (`PR #12`, `6db16b2`): `data/shared/slope_units.gpkg`, `data/shared/slope_edge_links.parquet`, `data/shared/lii_rankings.parquet`, and `evaluation/` audit tables.
3. **Final Sync & Defense Prep (Target: 11 December)** — Sync `lii_rankings.manifest.json` checksum, complete physical exposure review on `direct`/`probable`/`indirect_or_uncertain`, and assemble final manuscript & defense slides.

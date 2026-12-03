# InSAR & Hydrological Signal Processing — Implementation Walkthrough, Milestones & End Goal

This guide documents **everything implemented in `src/bicaz_lifeline/insar_hydro/`**, explains how each stage transforms raw Sentinel-1 EGMS radar archives and ERA5-Land weather records into contract-validated hazard scores (`data/shared/slope_hazards.parquet`), and lays out the **milestones leading to the project's final end goal**.

---

## 1. General End Goal

### The Core Scientific Problem
Mountain transport corridors such as **DN15 (Toplița – Bicaz Lake / Izvorul Muntelui – Piatra Neamț)** combine steep Carpathian flysch slopes with scarce detour capacity. Landslide criticality along a lifeline road is therefore a **coupled physical + infrastructure problem**:

- A slow-moving slope above the sole access road to a valley community can isolate hundreds of residents from emergency hospital care.
- A faster slope above a road with low-cost redundant detours carries far lower societal disruption.

### Central Research Question
> **Does incorporating non-stationary deformation dynamics (`Model C`) and hydro-mechanical rainfall–deformation coupling (`Model D`) meaningfully change or improve road-segment prioritization compared to static geomorphological susceptibility (`Model A`) or simple linear average InSAR velocity (`Model B`)?**

A clear quantitative answer — showing *where* rankings diverge, *why* they diverge physically, and *how stable* they remain across sensitivity assumptions — is the primary scientific contribution of `bicaz-lifeline`.

### End-State Architecture & Final Deliverable
The project converges at a single reproducible multi-model ranking formula evaluated across every exposed road edge `e`:

$$\text{Risk}_m(e) = \text{LII}(e) \times \max_{s \in \mathcal{S}(e)} \Big( H_m(s) \cdot w_{\text{exposure}}(s, e) \cdot w_{\text{uncertainty}}(s, e) \Big), \qquad m \in \{A, B, C, D\}$$

```mermaid
flowchart LR
    subgraph G["Spatial GIS and Geomorphology"]
        DEM["Copernicus DEM GLO-30"]
        SU["38 Hillslope Polygons (slope_id, H_A)"]
        LINKS["Downslope Crosswalk (slope_edge_links.parquet)"]
        DEM --> SU
        SU --> LINKS
    end

    subgraph I["InSAR and Hydrology (insar_hydro)"]
        EGMS["Sentinel-1 EGMS L3 U and E (2020-2025)"]
        ERA5["ERA5-Land 6-Station Daily Rain and Soil Moisture"]
        JOIN["2-Stage Spatial Join and Kinematic Core"]
        MOD["Models B, C, D and Sensitivity Diagnostics"]
        HZ["Shared Handoff (data/shared/slope_hazards.parquet)"]
        EGMS --> JOIN
        SU --> JOIN
        JOIN --> MOD
        ERA5 --> MOD
        MOD --> HZ
    end

    subgraph N["Road Network and Population Exposure"]
        OSM["OSMnx Directed Road Graph (road_edges.gpkg)"]
        GHSL["GHSL Population and Hospital Proxies"]
        LII["Closure Simulations and LII"]
        RANK["4-Model Ranking (data/shared/lii_rankings.parquet)"]
        OSM --> LII
        GHSL --> LII
        OSM --> LINKS
        HZ --> RANK
        LINKS --> RANK
        LII --> RANK
    end
```

By the final deliverable, the repository produces:
1. A reproducible, tested end-to-end Python pipeline connecting `slope_id` and `edge_id` via strict schema contracts ([contracts.py](../src/bicaz_lifeline/contracts.py)).
2. Corridor-wide ground-motion maps, hydrological alignment plots, Wavelet Coherence scalograms, and Models A–D sensitivity diagnostics.
3. Official `data/shared/lii_rankings.parquet` comparing Models A, B, C, and D across DN15 closure scenarios.
4. Historical validation against documented DN15 landslide impacts (Cimpoeșu, 2025; 2019 rehabilitation sector), plus final manuscript figures and presentation defense materials.

---

## 2. Implementation Walkthrough (`src/bicaz_lifeline/insar_hydro/`)

### Module Map

| File | Responsibility | Key Entry Points |
| :--- | :--- | :--- |
| [egms.py](../src/bicaz_lifeline/insar_hydro/egms.py) | GRS80 `EPSG:3035` geodesy, 100 km tile prefiltering, chunked ZIP/CSV streaming, L3 `U+E` 2D projection, QA screening | `compute_egms_tiles_for_bbox`, `load_egms_by_product`, `combine_l3_vertical_east_west`, `quality_filter_egms` |
| [era5.py](../src/bicaz_lifeline/insar_hydro/era5.py) | 6-station DN15 ERA5-Land retrieval (Open-Meteo / CDS), strictly causal antecedent rainfall windows, nearest-station hillslope matching | `fetch_era5_land_daily`, `align_rainfall_to_revisits`, `load_era5_station_series`, `select_nearest_station_hydro` |
| [models.py](../src/bicaz_lifeline/insar_hydro/models.py) | Multi-layer hillslope GeoPackage loader, two-stage spatial join, sub-catchment kinematic core extraction, canopy static-prior fallback, Models B/C/D, sensitivity diagnostics, contract validation | `load_slope_units`, `aggregate_by_slope_unit`, `compute_model_b_velocity`, `compute_model_c_changepoints`, `compute_model_d_hydro_wtc`, `build_slope_hazards_table`, `evaluate_model_sensitivity` |
| [viz.py](../src/bicaz_lifeline/insar_hydro/viz.py) | Corridor velocity maps (PNG + interactive Leaflet HTML) with hillslope polygon overlays, dual-axis hydro-displacement curves, WTC scalograms, and Models A–D comparison plots | `plot_egms_point_map`, `plot_dual_axis_displacement_rainfall`, `plot_wtc_scalogram`, `plot_model_comparison_summary` |
| [feasibility.py](../src/bicaz_lifeline/insar_hydro/feasibility.py) | Coverage/signal quality gates and Markdown hazard & sensitivity report generation | `evaluate_bicaz_feasibility`, `write_feasibility_report` |
| [cli.py](../src/bicaz_lifeline/insar_hydro/cli.py) | End-to-end pipeline orchestrator from raw EGMS/ERA5 + hillslope polygons to `data/shared/slope_hazards.parquet`, CSV diagnostics, figures, and reports | `run_pipeline`, `main` |
| [test_insar_hydro.py](../tests/test_insar_hydro.py) | Automated unit, synthetic truth-recovery, multi-layer GeoPackage join, dilution resistance, forest fallback, sensitivity, and Parquet contract tests | 9 test suites (41 total repo tests with `test_contracts.py` & `test_network*.py`) |

---

### Stage 2.1 — Multi-Tile Radar Geodesy, Streaming Clip & 2D Projection (`egms.py`)

1. **Exact Dependency-Light Geodesy**: `wgs84_to_epsg3035` and `epsg3035_to_wgs84` implement the exact GRS80 Lambert Azimuthal Equal-Area (`EPSG:3035`) projection and Snyder's inverse authalic series (`< 10⁻⁶°` roundtrip accuracy).
2. **Tile Prefiltering & Chunked Streaming**: Given the expanded corridor bounding box `(25.289°E, 46.857°N, 26.432°E, 47.180°N)`, `compute_egms_tiles_for_bbox` identifies the intersecting 100 km tiles (`E54N27`, `E54N28`, `E55N27`, `E55N28`), skips non-intersecting archives (`E56N27`), and streams CSVs straight out of `.zip` files in 50,000-row chunks clipped immediately to the corridor.
3. **QA Screening (`quality_filter_egms`)**: Retains **`20,925` of `20,935`** real EGMS Level 3 scatterers (**99.95%**) across **`303` epochs** (`2020-12-09` to `2025-11-25`, **6.0-day** median revisit, **1.7 mm** median RMSE, **6.746 pts/km²** across 3,102 km²).
4. **2D Along-Motion Vector Projection (`combine_l3_vertical_east_west`)**: Joins matched Vertical (`U`) and East-West (`E`) pixels on `pid` and projects epoch-by-epoch displacement onto each active pixel's 2D motion unit vector (`vel_2d >= 1.0 mm/yr`), oriented negative (downslope/away convention):

   $$d_{\parallel}(t) = -\frac{v_U d_U(t) + v_E d_E(t)}{\sqrt{v_U^2 + v_E^2}}, \qquad v_{\text{mean}} = -\sqrt{v_U^2 + v_E^2}$$

   This ensures both East-facing and West-facing slopes along DN15 share a consistent physical sign for Models B, C, and D while preserving quiet background noise around zero.

![DN15 Corridor EGMS L3 2D Deformation Speed with Hillslope Outlines](assets/p1/p1_corridor_egms_map.png)

---

### Stage 2.2 — Multi-Station ERA5-Land Forcing & Causal Alignment (`era5.py`)

1. **Corridor-Spanning Hydrology (`DN15_CORRIDOR_POINTS`)**: Fetches `2020-01-01` to `2025-12-31` (`2,192` days) of daily precipitation and 3-layer volumetric soil moisture (`0–7 cm`, `7–28 cm`, `28–100 cm`) via Open-Meteo `era5_seamless` across **6 stations** spanning the 90 km Toplița–Bicaz–Piatra Neamț orographic gradient (`813.0 mm/yr` corridor mean, wettest 30-day episodes: **`209.4 mm`** ending `2020-06-23` and **`194.7 mm`** ending `2025-05-29`). Cached local CSVs provide graceful offline fallback.
2. **Zero-Leakage Causal Alignment (`align_rainfall_to_revisits`)**: Computes strictly backward-looking cumulative sums over `7, 14, 30, 60, 90` days plus exact inter-acquisition rainfall (`rain_since_prev_s1`) at Sentinel-1 revisit timestamps.
3. **Nearest-Station Spatial Matching (`select_nearest_station_hydro`)**: Pairs each hillslope unit's centroid with its closest ERA5-Land station so western mountain-pass slopes (Toplița/Borsec) and eastern sub-Carpathian slopes (Piatra Neamț) receive localized hydrological forcing.

---

### Stage 2.3 — Geomorphological Hillslope Integration, Anti-Dilution & Canopy Fallback (`models.py`)

1. **Multi-Layer GeoPackage Loading (`load_slope_units`)**: Explicitly resolves polygon layers (`slope_units` -> `candidate_slopes` -> first polygon layer) from `data/processed/p2_geomorph/dn15_geomorphology_hazard_3844.gpkg` (38 units in `EPSG:3844`), casts `slope_id` to clean strings (`"1"`..`"38"`), and extracts pure static DEM susceptibility `H_A = morpho_index` (`[0, 1]`) without InSAR leakage so Model A stays strictly static.
2. **Two-Stage Non-Duplicating Spatial Join (`_spatial_join_slope_units`)**:
   - **Stage 1 (`predicate="within"`)** assigns interior EGMS points to their containing polygon.
   - **Stage 2 (`sjoin_nearest`, `max_distance=50 m`)** snaps remaining boundary points within half an EGMS L3 100 m cell without assigning any `pid` to more than one polygon.
3. **Sub-Catchment Kinematic Core Extraction (`_select_kinematic_core`)**: Several DN15 semi-basins span `60–184 km²` (`1,063–2,497` scatterers), where >95% of pixels sit on stable valley floors. Rather than washing out localized `-8` to `-10 mm/yr` landslides into `-0.8 mm/yr`, polygons with `> 15` scatterers record their full whole-polygon `n_egms_points` count while extracting the dominant coherent active cluster (`1,500 m` complete-linkage diameter in `EPSG:3035`, or the top 10% moving tail if no `>= 5 mm/yr` cluster exists) aggregated via inverse-`RMSE²` weights ($w_i = 1/\max(\text{RMSE}_i, 0.5)^2$).
4. **Canopy-Occluded Static Prior Fallback (`build_slope_hazards_table`)**: Dense spruce forests block C-band radar across `24/38` hillslope units (`n_egms_points = 0`). Instead of dropping these slopes (which would break foreign-key joins with `slope_edge_links.parquet`) or scoring them `0.0` (false safety), they retain `H_B = H_C = H_D = H_A` with `insar_coverage = "prior_fallback"` and `NaN` radar kinematics.

---

### Stage 2.4 — Progressive Time-Series & Wavelet Hazard Models (`models.py`)

- **Model B — Mean Deformation Velocity (`compute_model_b_velocity`)**:
  - Fits both Ordinary Least Squares (`mean_vel_mm_yr`, `vel_se_mm_yr`, `vel_r2`) and robust Theil-Sen (`robust_vel_mm_yr`), normalized via a calibrated Michaelis-Menten curve ($v_{1/2} = 8.0\text{ mm/yr}$):
    $$H_B = \frac{|v|}{|v| + 8.0} \in [0, 1)$$
- **Model C — Piecewise-Linear Changepoints & Seasonal Harmonics (`compute_model_c_changepoints`)**:
  - Simultaneously fits linear trend, annual (`2πt`) + semi-annual (`4πt`) Fourier harmonics, and $K \in \{0, 1, 2\}$ continuous hinge knots $\max(0, t - \tau_k)$ (`min_segment_days = 180`), selecting model order via Modified BIC ($\text{mBIC} = n \ln(\text{SSE}/n) + (p+K)\ln n$).
  - Real corridor example: **`S2` (Hangu / Ruginești)** accelerates at `2025-02-16` from `-14.2` to **`-21.5 mm/yr`** (`ΔVel = -7.31 mm/yr`, `ΔBIC = 511.0`, `R² = 0.996`, **`H_C = 0.805`**), while **`S1` (Hangu / Ruginești)** shifts at `2025-01-17` to `-13.5 mm/yr` (**`H_C = 0.682`**).

![S1 Hangu Ruginesti Cumulative Displacement vs ERA5-Land Antecedent Rainfall](assets/p1/p1_dual_axis_SU_1.png)

- **Model D — Lagged Hydrological Correlation & Wavelet Transform Coherence (`compute_model_d_hydro_wtc`)**:
  - Evaluates causal lagged Pearson/Spearman correlation (`0–90 d`) and FFT Morlet Continuous Wavelet Transform (`ω₀ = 6`) + time/scale-smoothed Grinsted Wavelet Transform Coherence (`WTC`) tested against **40 AR(1) red-noise Monte Carlo surrogates** inside the Cone of Influence.
  - Tests both irreversible visco-plastic creep rate (`-dd/dt`) and reversible detrended hydro-elastic response, gated by displacement amplitude (`activity_gate = disp_range / (disp_range + 4.0)`) so sub-millimeter bedrock noise never outranks active landslides.
  - Real corridor examples: **`S32` (Piatra Neamț)** achieves `Peak WTC = 0.973` (`31.5 d` lag, **`H_D = 0.573`**) and **`S16` (Alexandru cel Bun / Bistrița)** achieves `Peak WTC = 0.959` (`77.4 d` lag, **`H_D = 0.547`**).

![S16 Alexandru cel Bun Rainfall to Creep Rate Wavelet Coherence Scalogram](assets/p1/p1_wtc_SU_16.png)

---

### Stage 2.5 — Model Sensitivity, Rank Shifts & Contract Export (`models.py`, `viz.py`, `cli.py`)

![Models A-D Hazard Comparison and Rainfall-Window Sensitivity](assets/p1/p1_model_bcd_comparison.png)

Key quantitative findings from the real 38-unit DN15 run (`data/processed/p1_insar_hydro/model_comparison.csv` & `hydro_window_sensitivity.csv`):

| Comparison (14 InSAR-Observed Units) | Spearman $\rho$ | Kendall $\tau$ | Top-5 Overlap | Interpretation |
| :--- | ---: | ---: | ---: | :--- |
| `H_A` vs `H_B` | `0.108` | `0.055` | `0.40` | Static topography alone misses where active creep is concentrated |
| `H_B` vs `H_C` | `0.578` | `0.451` | `0.80` | Changepoints preserve fast sliders while promoting late-accelerating units (`S2`, `S10`) |
| `H_C` vs `H_D` | **`0.156`** | `0.121` | `0.40` | Rainfall-coupled slopes (`S32`, `S16`) rank differently from pure trend-break slopes (`S2`, `S8`) |

- **Rainfall-Window Rank Stability (`H_D` vs 30-day baseline)**: Spearman $\rho = \mathbf{0.956}$ (60d), $\mathbf{0.903}$ (90d), $\mathbf{0.811}$ (14d), and $\mathbf{0.789}$ (7d) — confirming Model D rankings are robust across hydrological integration timescales.
- **Downstream Road-Network Compatibility Check**: Validated `data/shared/slope_hazards.parquet` (`38 × 35`, all `slope_id` as `str`, zero nulls in `H_A..H_D`) against `validate_slope_hazards(allow_null_ha=False)` and ran an in-memory verification with `bicaz_lifeline.network.evaluation.build_rankings` across all 9 simulated DN15 road edges: edge `2262498377_2550938274_0` (`LII = 0.0910`, exposed to `S16`) moves from **Rank #5 under Models B & C** to **Rank #1 under Model D** (road-level `C` vs `D` Spearman $\rho = 0.586$).

---

## 3. Milestones & Roadmap to the End Goal

For the full breakdown of what **Person 1, Person 2, and Person 3** each need to complete next (including exact schema sync steps), see [`docs/TEAM_ROLES_AND_NEXT_STEPS.md`](TEAM_ROLES_AND_NEXT_STEPS.md).

```mermaid
flowchart TD
    M1["Milestone 1 (Done): EGMS L3 and ERA5-Land Ingestion and Bicaz GO Verdict"]
    M2["Milestone 2 (Done): Models B, C, D (Velocity, mBIC Changepoints, Morlet WTC)"]
    M3["Milestone 3 (Done): 38-Unit Hillslope Join, Sensitivity and slope_hazards.parquet"]
    M4["Milestone 4 (Next): Cross-Team Contract Sync and Official lii_rankings.parquet"]
    M5["Milestone 5 (Upcoming): EGMS L2B (20m) Densification and Historical Validation"]
    M6["Milestone 6 (End Goal): Final 4-Model Synthesis, Paper Figures and Defense"]

    M1 --> M2 --> M3 --> M4 --> M5 --> M6
```

| Milestone | Status | Concrete Scope & Deliverables | Exit Criteria |
| :--- | :---: | :--- | :--- |
| **M1 — Data Acquisition & Feasibility** | **Done** | Automated EGMS L3 streaming/QA (`egms.py`), ERA5-Land causal alignment (`era5.py`), initial Bicaz maps & dual-axis plots | Quantitative `GO` verdict (`> 5 pts/km²`, `303` epochs, `6 d` revisit) |
| **M2 — Non-Stationary & Hydro DSP Engine** | **Done** | Models B (OLS/Theil-Sen), C (piecewise hinge + harmonic mBIC), and D (lagged corr + Morlet WTC + AR(1) significance) + synthetic truth-recovery tests | Synthetic velocity (`±0.25 mm/yr`), changepoint (`±45 d`), and WTC recovery tests green |
| **M3 — Hillslope Integration & Shared Handoff** | **Done** | Full 5-tile corridor expansion (`20,925` scatterers), 38-unit `EPSG:3844` two-stage spatial join, kinematic core anti-dilution, forest canopy prior fallback, 6-station ERA5 matching, `A–D` sensitivity diagnostics, and `data/shared/slope_hazards.parquet` | `validate_slope_hazards(allow_null_ha=False)` PASS; `41` pytest tests & `ruff` clean; in-memory `build_rankings` PASS |
| **M4 — Cross-Team Sync & Full 4-Model LII Ranking** | **Next** | Publish `data/shared/slope_hazards.parquet` via `p1/*` PR; coordinate normalization of `slope_edge_links.parquet` `uncertainty_category` (`direct` / `probable` / `indirect_or_uncertain`) into `data/shared/`; expand DN15 closure simulations across all exposed corridor segments and run `python -m bicaz_lifeline.network rank` | Official `data/shared/lii_rankings.parquet`, `coverage.csv`, `model_comparison.csv`, and `sensitivity_comparison.csv` generated with zero schema errors |
| **M5 — Fine-Scale Densification & Historical Validation** | **Upcoming** | Optionally drop **EGMS Level 2B (~20 m Calibrated LOS)** tiles (`E54N27..E55N28`) into `data/raw/egms/` (already supported by `egms.py`) to test road-cut scatterer recovery; validate Models A–D against the 73 documented DN15 impacts (Cimpoeșu, 2025) and the 2019 rehabilitation sector | Quantitative hit-rate / rank comparison of Models A–D against independent historical DN15 damage locations |
| **M6 — Final Research Synthesis & Defense** | **End Goal** | Compile final `Model A -> B -> C -> D` comparative tables and case studies (`S2`/`S1` Hangu 2025 acceleration, `S16` Alexandru cel Bun 77d WTC, `S32` Piatra Neamț), document explicit limitations (C-band forest decorrelation, N–S polar SAR insensitivity, 6-year period ceiling), and finalize paper & slides | Reproducible release tag, publication-ready figures, and completed research manuscript & presentation |

---

## 4. Quick Reproduction & Verification Commands

```bash
# 1. Run full DN15 corridor hazard pipeline (refreshes 6-station ERA5-Land & writes slope_hazards.parquet)
MPLBACKEND=Agg .venv/bin/python -m bicaz_lifeline.insar_hydro.cli --fetch-era5

# 2. Run the entire repository test suite (contracts + insar_hydro + network)
MPLBACKEND=Agg .venv/bin/pytest -v

# 3. Run linter across src/ and tests/
.venv/bin/ruff check src tests
```

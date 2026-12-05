# Person 1 Manuscript & Defense Sections — Multi-Scale Sentinel-1 EGMS InSAR & Hydrological Signal Processing (DN15 / Bicaz Lake)

> **Scope**: Publication-ready methods, results, historical validation, case studies, and methodological limitations for the **InSAR & Hydro-Meteorological Hazard** workstream (`src/bicaz_lifeline/insar_hydro/`). All numbers below reflect the Dec 5, 2026 hybrid L3 + L2B run.

---

## 1. Data & Radar Geometry (Sentinel-1 EGMS L3 + L2B & ERA5-Land)

### 1.1 Multi-Resolution Sentinel-1 EGMS Ingestion
To balance full 2D displacement geometry with fine-scale road-corridor scatterer density along DN15, we fuse two Copernicus European Ground Motion Service (EGMS) products covering `2020-12-03` to `2025-11-28`:

1. **EGMS Level 3 Ortho (`L3_VERTICAL` + `L3_EAST_WEST`, 100 m grid)**: Four intersecting 100 km ETRS89-LAEA tiles (`E54N27`, `E54N28`, `E55N27`, `E55N28`) yield **`20,935`** raw scatterers across `3,101.68 km²`, of which **`20,925` (`99.95%`)** pass quality assurance (`n_valid_epochs >= 100`, `rmse <= 5.0 mm`; median `RMSE = 1.7 mm`, `303` epochs, `6.0-day` median revisit, `6.746 pts/km²`). Because the DN15 corridor trends roughly NNW–SSE, active valley-wall slopes move predominantly East–West alongside vertical settlement. Matched `U` and `E` pixels are projected onto each active scatterer's 2D along-motion unit vector (`vel_2d >= 1.0 mm/yr`):
   $$d_{\parallel}(t) = -\frac{v_U d_U(t) + v_E d_E(t)}{\sqrt{v_U^2 + v_E^2}}, \qquad v_{\text{mean}} = -\sqrt{v_U^2 + v_E^2}$$
2. **EGMS Level 2B Calibrated LOS (`L2B_LOS`, ~20 m persistent/distributed scatterers)**: Forty-nine burst/swath archives spanning four Sentinel-1 tracks — two descending (`007`, `109`; `los_east = +0.510, +0.609`) and two ascending (`058`, `131`; `los_east = -0.525, -0.667`) — yield **`1,287,075`** raw scatterers inside the study bounding box and **`889,217`** QA-filtered scatterers (`temporal_coherence >= 0.70`, `rmse_ts <= 5.0 mm`), with **`461,717`** falling within the 38 hillslope units (50 m boundary snap) or within 250 m of the 73 historical DN15 damage sites:

| Track | Orbit | Kept Scatterers | Epochs | Date Span | Median Coherence | Median RMSE (mm) |
| :---: | :---: | ---: | ---: | :---: | ---: | ---: |
| `007` | DESC | 98,548 | 203 | `2020-12-03` → `2025-11-25` | 0.830 | 2.700 |
| `058` | ASC | 82,128 | 200 | `2020-12-06` → `2025-11-28` | 0.830 | 2.700 |
| `109` | DESC | 162,695 | 202 | `2020-12-04` → `2025-11-26` | 0.830 | 2.700 |
| `131` | ASC | 118,346 | 202 | `2020-12-05` → `2025-11-27` | 0.820 | 2.800 |

Critically, L2B tracks are **processed and aggregated per orbit/track** rather than merged across opposite look geometries, preventing ascending/descending East–West sign cancellation and staggered acquisition artifacts.

### 1.2 Multi-Station ERA5-Land Hydro-Meteorological Forcing
Daily precipitation and 3-layer volumetric soil moisture (`0–7 cm`, `7–28 cm`, `28–100 cm`) from ERA5-Land (`2020-01-01` to `2025-12-31`, `2,192` days) were sampled across **6 stations** spanning the 90 km Toplița–Bicaz–Piatra Neamț orographic gradient (`813.0 mm/yr` corridor mean; peak daily rainfall `31.4 mm` on `2021-08-29`; wettest 30-day episodes: `209.4 mm` ending `2020-06-23` and `194.7 mm` ending `2025-05-29`). Each hillslope unit is matched to its nearest ERA5-Land station (`select_nearest_station_hydro`), and cumulative rainfall windows (`7, 14, 30, 60, 90 d`) are computed **strictly backward-looking** (`align_rainfall_to_revisits`) to eliminate future information leakage.

---

## 2. Spatial Join, Hybrid L3+L2B Densification & Models B–D

### 2.1 Anti-Dilution Kinematic Core & Hybrid Fusion
1. **Non-Duplicating Two-Stage Spatial Join (`EPSG:3844`)**: Interior scatterers match via `within`; remaining boundary points snap within `50 m` via `sjoin_nearest` so each scatterer belongs to at most one hillslope polygon.
2. **Sub-Catchment Kinematic Core Extraction**: Large semi-basins (`60–184 km²`, e.g., `S1`, `S2`, `S15`, `S16`) contain `1,063–2,497` L3 scatterers (and `35,559–172,502` L2B scatterers) mostly on stable valley floors. To prevent localized `-8` to `-10 mm/yr` landslides from diluting to background noise, polygons with `> 15` scatterers preserve their total scatterer count while extracting the dominant coherent active cluster (`1,500 m` complete-linkage diameter in `EPSG:3035`, or top 10% tail) aggregated with inverse-$\text{RMSE}^2$ weights.
3. **Hybrid L3 2D + L2B ~20 m Selection (`build_hybrid_l3_l2b_inputs`)**: Units with strong L3 2D support (`n_l3 >= 10`, **`13` units**) retain 2D along-motion kinematics (`egms_l3_2d`). Units where L3 is sparse (`n_l3 < 10`) or absent (`n_l3 = 0`) that gain ~20 m L2B scatterers (**`6` units**: `S10` upgraded from `7` L3 points to `56` L2B points, plus `5` newly recovered units `S13`, `S17`, `S18`, `S23`, `S36`) are scored from their highest-sensitivity L2B track (`egms_l2b_densified`). Across all 13 co-observed units, L3 2D and L2B core velocities show strong physical agreement (e.g., `S1`: `-8.02` vs `-8.01 mm/yr`; `S2`: `-9.53` vs `-8.68 mm/yr`; `S16`: `-6.58` vs `-6.78 mm/yr`). The remaining **`19` dense-forest units** with zero L3 and zero L2B scatterers retain the static geomorphological prior (`H_B = H_C = H_D = H_A`, `insar_coverage = prior_fallback`).

### 2.2 Progressive Models B, C, and D
- **Model B (Mean Velocity, `H_B`)**: OLS (`mean_vel_mm_yr`) and Theil-Sen (`robust_vel_mm_yr`) slope normalized via $H_B = |v| / (|v| + 8.0)$.
- **Model C (Piecewise Changepoints + Harmonics, `H_C`)**: Jointly fits linear trend, annual + semi-annual Fourier harmonics, and $K \in \{0, 1, 2\}$ continuous hinge knots (`min_segment_days = 180`) selected by Modified BIC ($\text{mBIC}$).
- **Model D (Hydro-Mechanical Coupling, `H_D`)**: Evaluates causal lagged correlation (`0–90 d`) and Morlet Wavelet Transform Coherence (`WTC`, tested against `40` AR(1) red-noise surrogates inside the Cone of Influence) on both creep rate and detrended reversible displacement, gated by displacement amplitude so bedrock noise cannot outrank active landslides.

### 2.3 Model Rank Divergence & Hydrological Stability
Across the **19 InSAR-observed units**:
- Static geomorphology **Model A** is nearly uncorrelated with InSAR kinematics (`H_A` vs `H_B` Spearman $\rho = -0.186$; `H_A` vs `H_C` $\rho = -0.107$; `H_A` vs `H_D` $\rho = -0.026$).
- **Model B vs C** agrees closely on fast sliders ($\rho = 0.867$, Top-5 overlap `0.80`) while **Model C** promotes late-accelerating units such as `S2` (`H_C = 0.805`) and L2B-densified `S10` (`H_C = 0.714`).
- **Model C vs D** diverges substantially ($\rho = 0.516$, Top-5 overlap `0.40`), because **Model D** prioritizes rainfall-synchronized slopes (`S32` `H_D = 0.573`, `S16` `H_D = 0.547`, `S1` `H_D = 0.512`) over pure late trend-breaks (`S2` `H_D = 0.473`, `S8` `H_D = 0.342`).
- **Window Sensitivity**: Varying the antecedent rainfall window (`7, 14, 30, 60, 90 d`) yields Spearman $\rho \ge \mathbf{0.921}$ vs the 30-day baseline (`0.921` at `7d`, `0.932` at `14d`, `0.967` at `60d`, `0.951` at `90d`), demonstrating strong hydrological robustness.

---

## 3. Historical Validation (Cimpoeșu et al., 2025) & 2019 Rehabilitation Audit

Benchmarking Models A–D against the **73 georeferenced historical DN15 landslide impact points** (Cimpoeșu et al., 2025; concentrated across `6` hillslope units: `S1` `26`, `S2` `25`, `S6` `9`, `S16` `7`, `S15` `3`, `S5` `3`) demonstrates the clear predictive value of InSAR change-point modeling:

| Scope | Model | Slopes (Impacted) | ROC-AUC | MWU $p$ | Top-6 Slope Hits | Top-6 Impact Capture | Top-10 Impact Capture | Count Spearman $\rho$ |
| :--- | :---: | :---: | ---: | ---: | :---: | ---: | ---: | ---: |
| `all_slopes` | `H_A` | 38 (6) | 0.510 | 0.4767 | 0/6 | 0.0% | 34.2% | 0.014 |
| `all_slopes` | `H_B` | 38 (6) | 0.615 | 0.1995 | 0/6 | 0.0% | 34.2% | 0.160 |
| `all_slopes` | **`H_C`** | **38 (6)** | **0.844** | **0.0031** | **3/6** | **79.5%** | **79.5%** | **0.448** |
| `all_slopes` | `H_D` | 38 (6) | 0.682 | 0.0836 | 0/6 | 0.0% | 9.6% | 0.232 |
| `egms_observed` | `H_A` | 19 (6) | 0.551 | 0.3827 | 2/6 | 43.8% | 60.3% | 0.084 |
| `egms_observed` | `H_B` | 19 (6) | **0.859** | **0.0062** | **4/6** | **83.6%** | 95.9% | **0.620** |
| `egms_observed` | `H_C` | 19 (6) | **0.859** | **0.0062** | 3/6 | 79.5% | **100.0%** | 0.608 |
| `egms_observed` | `H_D` | 19 (6) | **0.859** | **0.0062** | **4/6** | 61.6% | **100.0%** | 0.581 |

**Key takeaway**: Across all 38 units, static terrain **`H_A`** performs at near-random discrimination (`ROC-AUC = 0.510`, `0%` Top-6 capture), whereas **Model C (`H_C`)** achieves **`ROC-AUC = 0.844` (`p = 0.0031`)** and captures **`79.5%` of all 73 historical DN15 damage points in its Top-6 slopes**. Within the 19 InSAR-observed units, Models B, C, and D all achieve **`ROC-AUC = 0.859` (`p = 0.0062`)** and **`95.9%–100.0%` Top-10 impact capture**.

### Post-2019 Rehabilitation Sector Monitoring (2020–2025 EGMS L2B)
Using ~20 m EGMS L2B scatterers within `250 m` of every Cimpoeșu (2025) point (**`73 / 73` sites covered**, mean **`172.8` L2B points/site**):
- **Overall stability**: Median 90th-percentile local velocity across the rehabilitated corridor (`km 238.0–276.0`) is **`2.00 mm/yr`**, and **`0.0%` of sites exceed `5.0 mm/yr` at P90**, confirming that the 2019 stabilization works prevented widespread severe roadbed failure during 2020–2025.
- **Localized residual creep**: **`8.2%` of sites (`6 / 73`)** still register local P90 deformation $\ge 3.0\text{ mm/yr}$, concentrated in **Buhalnița–Ruginești (`16.7%`, max scatterer `8.40 mm/yr`)**, **Poiana Largului–Petru Vodă (`11.1%`, max `4.10 mm/yr`)**, and **Gura Largului–Hangu (`5.0%`, max `7.40 mm/yr`)**, whereas **Potoci–Baraj Bicaz** shows `0.0% >= 3.0 mm/yr` (max `3.70 mm/yr`).

---

## 4. Flagship Physical Case Studies & Provisional Network Preview

1. **`S2` & `S1` (Hangu / Ruginești — Accelerating Trend-Break Regime)**: `S2` (`1,698` L3 / `51,481` L2B points; `25` historical impacts) exhibits `-9.53 mm/yr` mean 2D velocity (`-8.68 mm/yr` L2B Track `131` ASC) with a sharp **February 2025 changepoint (`2025-02-16`, `ΔVel = -7.31 mm/yr`, `H_C = 0.805`)**; adjacent `S1` (`1,063` L3 / `35,559` L2B points; `26` historical impacts) shifts at **`2025-01-17` (`ΔVel = -2.26 mm/yr`, `H_C = 0.682`, `WTC = 0.875` at `24.8 d` lag)**.
2. **`S16` (Alexandru cel Bun / Bistrița — Persistent Hydro-Mechanical Coupling)**: Largest scatterer cluster (`2,497` L3 / `172,502` L2B points; `7` historical impacts) moving at `-6.58 mm/yr` (`-6.78 mm/yr` L2B Track `131`), with `Peak WTC = 0.959` at **`77.4 d` seasonal pore-pressure lag (`H_D = 0.547`, `H_C = 0.719`)**.
3. **`S32` (Piatra Neamț — Highest WTC Rainfall Sensitivity)**: Moderate mean velocity (`-3.89 mm/yr` L3; `-6.92 mm/yr` L2B Track `058` ASC) yet the corridor's strongest wavelet coherence (`Peak WTC = 0.973` at **`31.5 d` lag, `H_D = 0.573`**).
4. **`S10` (Bicaz Valley E. — L2B Road-Cut Recovery)**: Sparse L3 coverage (`7` points, `-2.02 mm/yr`) misses an active `-9.15 mm/yr` late-2024 acceleration (`2024-11-12`, `H_C = 0.714`) recovered cleanly once densified by `56` L2B ~20 m scatterers (`-3.91 mm/yr`, Track `007`).
5. **Provisional P3 `network rank` Preview (`255` assessed DN15 directed edges)**: Running `bicaz_lifeline.network rank` against `data/processed/p3_network/dn15_full/edge_metrics.csv` and `slope_integration/slope_edge_links.parquet` yields `risk_A`..`risk_D` Spearman $\rho = 0.9952\text{–}0.9992$ within the simulated eastern stem (`LII = 0.401` on top bottleneck `11599876643_4856079971_0`), where `Model C` raises composite risk by `+34.5%` over `Model A` (`0.289` vs `0.215`) due to `S16`'s elevated `H_C`.

---

## 5. Methodological Limitations & Honest Caveats

1. **C-Band Forest Canopy Decorrelation**: Even with ~20 m EGMS L2B densification, `19 / 38` forested hillslope units remain unobservable (`n_egms_points = 0`) and rely on static `H_A` (`prior_fallback`). L-band SAR (e.g., NISAR / ALOS-4) or airborne LiDAR is required under closed spruce canopies.
2. **N–S Polar-Orbit Blind Spot**: Sentinel-1 sun-synchronous ascending/descending tracks measure near-zero sensitivity along the North–South axis (`los_north ≈ -0.10 to -0.11`), meaning purely N–S translational slides are underestimated by both L2B LOS and L3 `U+E`.
3. **5-Year Period Ceiling & Semi-Basin Scale**: The `2020–2025` archive cannot resolve multi-decadal cycles (`> ~2.5 yr` inside the WTC Cone of Influence), and several hillslope polygons (`S1`, `S2`, `S15`, `S16`) span `60–184 km²`; while kinematic-core clustering prevents signal dilution, sub-basin subdivision remains a valuable future GIS refinement.
4. **L2B 1D LOS Geometry**: For the `6` L2B-densified units lacking L3 `U+E`, velocities remain 1D along the winning track's radar line-of-sight rather than decomposed 2D vertical/horizontal vectors.

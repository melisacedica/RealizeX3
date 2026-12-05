# Bicaz Lake & DN15 Corridor — InSAR & Hydrological Hazard Report

> **Coverage & Signal Status**: **GO** (`REAL EGMS`)

High scatterer density, >=100 Sentinel-1 epochs, and detectable deformation / hydro-mechanical coherence support full DN15 hillslope hazard scoring.

---

## 1. ERA5-Land Hydrological Forcing (2020–2025)

- **Date Span**: `2020-01-01` to `2025-12-31` (2192 days)
- **Mean Annual Precipitation**: `813.0 mm/yr`
- **Peak Daily Rainfall**: `31.4 mm` on `2021-08-29`
- **Soil Moisture (0–7 cm)**: mean `0.35 m³/m³`, peak `0.425 m³/m³` on `2023-02-19`

### Annual Precipitation Totals (Corridor Mean)

| Year | Total Precipitation (mm) |
| :---: | ---: |
| 2020 | 814.9 |
| 2021 | 784.4 |
| 2022 | 839.2 |
| 2023 | 809.0 |
| 2024 | 822.3 |
| 2025 | 808.2 |

### Top 5 Wettest Non-Overlapping 30-Day Antecedent Windows

| 30-Day Window End | 30-Day Cumulative Rain (mm) | Surface Soil Moisture (m³/m³) |
| :---: | ---: | ---: |
| 2020-06-23 | 209.4 | 0.417 |
| 2025-05-29 | 194.7 | 0.413 |
| 2021-06-21 | 169.8 | 0.393 |
| 2022-09-04 | 160.0 | 0.393 |
| 2022-07-31 | 146.5 | 0.411 |

---

## 2. Sentinel-1 EGMS Coverage & QA Summary

| Metric | Value |
| :--- | :--- |
| EGMS product(s) analyzed | `L2B_LOS`, `L3_EAST_WEST`, `L3_VERTICAL` |
| Raw scatterers in corridor | 20935 |
| QA-filtered scatterers | 20925 (99.95%) |
| Analyzed area / point density | 3101.68 km² / 6.746 pts/km² |
| Acquisition epochs | 303 (2020-12-09 → 2025-11-25) |
| Median revisit interval | 6.0 days |
| Median temporal coherence | N/A (L3 Ortho uses `rmse_ts`) |
| Median model RMSE | 1.7 mm |
| Hillslope units scored | 38 (19 InSAR-observed, 19 canopy-occluded prior fallback) |
| Hillslope units source | `data/processed/p2_geomorph/dn15_geomorphology_hazard_3844.gpkg` |

### 2B. Sentinel-1 EGMS Level 2B (~20 m Calibrated LOS) Densification

- **L2B archives scanned**: `49` zip files across tracks `007` (DESC), `058` (ASC), `109` (DESC), `131` (ASC)
- **Corridor L2B scatterers**: `1,287,075` raw in bbox → `889,217` QA-filtered (`coherence >= 0.70`, `RMSE <= 5.0 mm`) → `461,717` within hillslope units / 250 m DN15 impact sites
- **Hybrid coverage split**: `13` units scored with L3 2D (`U+E`), `6` units newly recovered/densified via L2B LOS, `19` remaining canopy-occluded prior fallback

| Track | Orbit | Kept Scatterers | Epochs | Date Span | Median Coherence | Median RMSE (mm) |
| :---: | :---: | ---: | ---: | :---: | ---: | ---: |
| `007` | DESC | 98,548 | 203 | 2020-12-03 → 2025-11-25 | 0.830 | 2.700 |
| `058` | ASC | 82,128 | 200 | 2020-12-06 → 2025-11-28 | 0.830 | 2.700 |
| `109` | DESC | 162,695 | 202 | 2020-12-04 → 2025-11-26 | 0.830 | 2.700 |
| `131` | ASC | 118,346 | 202 | 2020-12-05 → 2025-11-27 | 0.820 | 2.800 |

---

## 3. Slope-Unit Hazard Scoring (Models A–D)

### 3A. InSAR-Observed Hillslope Units (`n_egms_points > 0`)

| `slope_id` | Locality | Source | Pts | Mean Vel (mm/yr) | Changepoint | ΔVel (mm/yr) | Peak WTC | Lag (d) | `H_A` | `H_B` | `H_C` | `H_D` |
| :--- | :--- | :--- | ---: | ---: | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `32` | Piatra Neamț | `egms_l3_2d` | 367 | -3.89 | 2024-03-23 | +1.22 | 0.973 | 31.5 | 0.514 | 0.327 | 0.389 | 0.573 |
| `16` | Alexandru cel Bun / Bistrița | `egms_l3_2d` | 2497 | -6.58 | 2021-06-07 | +4.93 | 0.959 | 77.4 | 0.535 | 0.451 | 0.719 | 0.547 |
| `1` | Hangu / Ruginești | `egms_l3_2d` | 1063 | -8.02 | 2025-01-17 | -2.26 | 0.875 | 24.8 | 0.374 | 0.501 | 0.682 | 0.512 |
| `15` | Piatra Neamț | `egms_l3_2d` | 1603 | -6.18 | 2021-10-05 | +1.78 | 0.914 | 40.9 | 0.389 | 0.436 | 0.577 | 0.497 |
| `6` | Chirițeni / E. Shore | `egms_l3_2d` | 94 | -5.76 | 2024-08-20 | -2.20 | 0.900 | 26.3 | 0.481 | 0.419 | 0.565 | 0.483 |
| `7` | Toplița / Valea Bistricioarei | `egms_l3_2d` | 359 | -5.99 | 2021-07-07 | -0.66 | 0.935 | 125.8 | 0.419 | 0.428 | 0.314 | 0.480 |
| `37` | Piatra Neamț | `egms_l3_2d` | 68 | -4.04 | 2023-11-24 | -0.72 | 0.870 | 10.2 | 0.229 | 0.336 | 0.406 | 0.475 |
| `2` | Hangu / Ruginești | `egms_l3_2d` | 1698 | -9.53 | 2025-02-16 | -7.31 | 0.861 | 7.1 | 0.551 | 0.544 | 0.805 | 0.473 |
| `38` | Piatra Neamț | `egms_l3_2d` | 51 | -5.95 | 2021-11-04 | -5.39 | 0.837 | 30.0 | 0.448 | 0.427 | 0.598 | 0.449 |
| `5` | Bicaz Dam | `egms_l3_2d` | 34 | -3.29 | 2021-07-07 | -4.73 | 0.874 | 5.0 | 0.458 | 0.292 | 0.486 | 0.449 |
| `23` | Izvorul Alb | `egms_l2b_densified` | 1 | +0.80 | 2021-06-01 | +0.65 | 0.962 | 36.7 | 0.571 | 0.091 | 0.140 | 0.416 |
| `9` | Bicaz Valley E. | `egms_l3_2d` | 11 | -2.42 | 2024-06-21 | -3.37 | 0.923 | 170.8 | 0.339 | 0.232 | 0.560 | 0.395 |
| `10` | Bicaz Valley E. | `egms_l2b_densified` | 56 | -3.91 | 2024-11-12 | -9.15 | 0.849 | 4.7 | 0.450 | 0.328 | 0.714 | 0.365 |
| `36` | Toplița / Valea Bistricioarei | `egms_l2b_densified` | 6 | +0.24 | — | +0.00 | 0.887 | 6.0 | 0.707 | 0.030 | 0.030 | 0.349 |
| `8` | Toplița / Valea Bistricioarei | `egms_l3_2d` | 576 | -6.66 | 2025-04-17 | -3.30 | 0.795 | 14.2 | 0.421 | 0.454 | 0.621 | 0.342 |
| `17` | Borsec / Corbu | `egms_l2b_densified` | 6 | +1.53 | — | +0.00 | 0.835 | 5.2 | 0.412 | 0.161 | 0.162 | 0.332 |
| `31` | Piatra Neamț | `egms_l3_2d` | 230 | -2.67 | 2025-05-17 | +1.40 | 0.768 | 0.3 | 0.470 | 0.250 | 0.301 | 0.310 |
| `18` | Borsec / Corbu | `egms_l2b_densified` | 7 | -0.81 | 2025-04-11 | -0.86 | 0.813 | 14.3 | 0.532 | 0.092 | 0.255 | 0.268 |
| `13` | Borsec / Corbu | `egms_l2b_densified` | 1 | -0.56 | — | +0.00 | 0.719 | 7.5 | 0.399 | 0.065 | 0.072 | 0.252 |

### 3B. Canopy-Occluded Forest Hillslope Units (`n_egms_points = 0`)

19 forested hillslope units had zero C-band EGMS scatterers due to canopy decorrelation. Rather than treating radar occlusion as zero hazard, `H_B`, `H_C`, and `H_D` retain the static geomorphology prior `H_A` (`insar_coverage = prior_fallback`).

| `slope_id` | Locality | `n_egms_points` | `H_A` (Prior) | `H_B` / `H_C` / `H_D` |
| :--- | :--- | ---: | ---: | ---: |
| `20` | Izvorul Alb | 0 | 0.639 | 0.639 |
| `24` | Izvorul Alb | 0 | 0.616 | 0.616 |
| `19` | Bicaz Dam | 0 | 0.606 | 0.606 |
| `34` | Toplița / Valea Bistricioarei | 0 | 0.601 | 0.601 |
| `28` | Toplița / Valea Bistricioarei | 0 | 0.593 | 0.593 |
| `22` | Izvorul Alb | 0 | 0.547 | 0.547 |
| `21` | Izvorul Alb | 0 | 0.544 | 0.544 |
| `26` | Toplița / Valea Bistricioarei | 0 | 0.514 | 0.514 |
| `35` | Toplița / Valea Bistricioarei | 0 | 0.510 | 0.510 |
| `4` | Hangu / Ruginești | 0 | 0.432 | 0.432 |
| `29` | Toplița / Valea Bistricioarei | 0 | 0.426 | 0.426 |
| `14` | Borsec / Corbu | 0 | 0.402 | 0.402 |
| `27` | Toplița / Valea Bistricioarei | 0 | 0.395 | 0.395 |
| `11` | Borsec / Corbu | 0 | 0.392 | 0.392 |
| `30` | Toplița / Valea Bistricioarei | 0 | 0.378 | 0.378 |
| `3` | Hangu / Ruginești | 0 | 0.365 | 0.365 |
| `12` | Borsec / Corbu | 0 | 0.365 | 0.365 |
| `25` | Toplița / Valea Bistricioarei | 0 | 0.356 | 0.356 |
| `33` | Toplița / Valea Bistricioarei | 0 | 0.148 | 0.148 |

### 3C. Model A–D Rank Agreement (InSAR-Observed Units)

| Pair | Units | Spearman ρ | Kendall τ | Top-k Overlap |
| :---: | ---: | ---: | ---: | ---: |
| `H_A` vs `H_B` | 19 | -0.186 | -0.170 | 0.40 (k=5) |
| `H_A` vs `H_C` | 19 | -0.107 | -0.064 | 0.40 (k=5) |
| `H_A` vs `H_D` | 19 | -0.026 | -0.029 | 0.20 (k=5) |
| `H_B` vs `H_C` | 19 | 0.867 | 0.731 | 0.80 (k=5) |
| `H_B` vs `H_D` | 19 | 0.635 | 0.485 | 0.60 (k=5) |
| `H_C` vs `H_D` | 19 | 0.516 | 0.357 | 0.40 (k=5) |

### 3D. Model D Antecedent Rainfall Window Sensitivity

| Window (days) | Mean `H_D` | Mean Peak WTC | Spearman ρ vs 30d |
| :---: | ---: | ---: | ---: |
| 7 | 0.394 | 0.866 | 0.921 |
| 14 | 0.412 | 0.869 | 0.932 |
| 30 | 0.418 | 0.871 | 1.000 |
| 60 | 0.427 | 0.875 | 0.967 |
| 90 | 0.440 | 0.879 | 0.951 |

### 3E. Historical Landslide Validation (73 Cimpoeșu 2025 DN15 Impacts)

| Scope | Model | Slopes (Impacted) | ROC-AUC | MWU p-val | Top-6 Hits | Top-6 Capture (%) | Top-10 Capture (%) | Count Spearman ρ |
| :--- | :---: | :---: | ---: | ---: | :---: | ---: | ---: | ---: |
| `all_slopes` | `H_A` | 38 (6) | 0.510 | 0.4767 | 0/6 | 0.0% | 34.2% | 0.014 |
| `all_slopes` | `H_B` | 38 (6) | 0.615 | 0.1995 | 0/6 | 0.0% | 34.2% | 0.160 |
| `all_slopes` | `H_C` | 38 (6) | 0.844 | 0.0031 | 3/6 | 79.5% | 79.5% | 0.448 |
| `all_slopes` | `H_D` | 38 (6) | 0.682 | 0.0836 | 0/6 | 0.0% | 9.6% | 0.232 |
| `egms_observed` | `H_A` | 19 (6) | 0.551 | 0.3827 | 2/6 | 43.8% | 60.3% | 0.084 |
| `egms_observed` | `H_B` | 19 (6) | 0.859 | 0.0062 | 4/6 | 83.6% | 95.9% | 0.620 |
| `egms_observed` | `H_C` | 19 (6) | 0.859 | 0.0062 | 3/6 | 79.5% | 100.0% | 0.608 |
| `egms_observed` | `H_D` | 19 (6) | 0.859 | 0.0062 | 4/6 | 61.6% | 100.0% | 0.581 |

### 3F. Post-2019 Rehabilitation Sector Monitoring (2020–2025 EGMS L2B within 250 m)

| DN15 Sector | Impact Pts | km Span | Pts w/ L2B | Mean L2B Pts/Site | Median P90 |Vel| (mm/yr) | Max |Vel| (mm/yr) | Sites >=3 mm/yr | Sites >=5 mm/yr |
| :--- | ---: | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Poiana Largului - Petru Voda | 18 | 238.0-247.0 | 18 | 3.7 | 2.10 | 4.10 | 11.1% | 0.0% |
| Gura Largului - Hangu | 20 | 247.5-257.5 | 20 | 346.5 | 2.00 | 7.40 | 5.0% | 0.0% |
| Buhalnita - Ruginesti | 18 | 258.1-267.0 | 18 | 167.8 | 2.40 | 8.40 | 16.7% | 0.0% |
| Potoci - Baraj Bicaz | 17 | 267.6-276.0 | 17 | 152.7 | 1.70 | 3.70 | 0.0% | 0.0% |
| ALL_73_POINTS | 73 | 238.0-276.0 | 73 | 172.8 | 2.00 | 8.40 | 8.2% | 0.0% |

---

## 4. Handoff & Recommendations

- Contract-validated hazard scores (`H_A`–`H_D`) for all 38 geomorphological hillslope units have been exported to `data/shared/slope_hazards.parquet` (and `.csv`) for downstream road-network LII criticality ranking.
- Level 2B (LOS) scatterers are included in this run.

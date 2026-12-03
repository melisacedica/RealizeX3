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
| EGMS product(s) analyzed | `L3_EAST_WEST`, `L3_VERTICAL` |
| Raw scatterers in corridor | 20935 |
| QA-filtered scatterers | 20925 (99.95%) |
| Analyzed area / point density | 3101.68 km² / 6.746 pts/km² |
| Acquisition epochs | 303 (2020-12-09 → 2025-11-25) |
| Median revisit interval | 6.0 days |
| Median temporal coherence | N/A (L3 Ortho uses `rmse_ts`) |
| Median model RMSE | 1.7 mm |
| Hillslope units scored | 38 (14 InSAR-observed, 24 canopy-occluded prior fallback) |
| Hillslope units source | `data/processed/p2_geomorph/dn15_geomorphology_hazard_3844.gpkg` |

---

## 3. Slope-Unit Hazard Scoring (Models A–D)

### 3A. InSAR-Observed Hillslope Units (`n_egms_points > 0`)

| `slope_id` | Locality | Pts | Mean Vel (mm/yr) | Changepoint | ΔVel (mm/yr) | Peak WTC | Lag (d) | `H_A` | `H_B` | `H_C` | `H_D` |
| :--- | :--- | ---: | ---: | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `32` | Piatra Neamț | 367 | -3.89 | 2024-03-23 | +1.22 | 0.973 | 31.5 | 0.514 | 0.327 | 0.389 | 0.573 |
| `16` | Alexandru cel Bun / Bistrița | 2497 | -6.58 | 2021-06-07 | +4.93 | 0.959 | 77.4 | 0.535 | 0.451 | 0.719 | 0.547 |
| `1` | Hangu / Ruginești | 1063 | -8.02 | 2025-01-17 | -2.26 | 0.875 | 24.8 | 0.374 | 0.501 | 0.682 | 0.512 |
| `15` | Piatra Neamț | 1603 | -6.18 | 2021-10-05 | +1.78 | 0.914 | 40.9 | 0.389 | 0.436 | 0.577 | 0.497 |
| `6` | Chirițeni / E. Shore | 94 | -5.76 | 2024-08-20 | -2.20 | 0.900 | 26.3 | 0.481 | 0.419 | 0.565 | 0.483 |
| `7` | Toplița / Valea Bistricioarei | 359 | -5.99 | 2021-07-07 | -0.66 | 0.935 | 125.8 | 0.419 | 0.428 | 0.314 | 0.480 |
| `37` | Piatra Neamț | 68 | -4.04 | 2023-11-24 | -0.72 | 0.870 | 10.2 | 0.229 | 0.336 | 0.406 | 0.475 |
| `2` | Hangu / Ruginești | 1698 | -9.53 | 2025-02-16 | -7.31 | 0.861 | 7.1 | 0.551 | 0.544 | 0.805 | 0.473 |
| `38` | Piatra Neamț | 51 | -5.95 | 2021-11-04 | -5.39 | 0.837 | 30.0 | 0.448 | 0.427 | 0.598 | 0.449 |
| `5` | Bicaz Dam | 34 | -3.29 | 2021-07-07 | -4.73 | 0.874 | 5.0 | 0.458 | 0.292 | 0.486 | 0.449 |
| `10` | Bicaz Valley E. | 7 | -2.02 | 2024-03-23 | -5.55 | 0.964 | 173.9 | 0.450 | 0.202 | 0.632 | 0.446 |
| `9` | Bicaz Valley E. | 11 | -2.42 | 2024-06-21 | -3.37 | 0.923 | 170.8 | 0.339 | 0.232 | 0.560 | 0.395 |
| `8` | Toplița / Valea Bistricioarei | 576 | -6.66 | 2025-04-17 | -3.30 | 0.795 | 14.2 | 0.421 | 0.454 | 0.621 | 0.342 |
| `31` | Piatra Neamț | 230 | -2.67 | 2025-05-17 | +1.40 | 0.768 | 0.3 | 0.470 | 0.250 | 0.301 | 0.310 |

### 3B. Canopy-Occluded Forest Hillslope Units (`n_egms_points = 0`)

24 forested hillslope units had zero C-band EGMS scatterers due to canopy decorrelation. Rather than treating radar occlusion as zero hazard, `H_B`, `H_C`, and `H_D` retain the static geomorphology prior `H_A` (`insar_coverage = prior_fallback`).

| `slope_id` | Locality | `n_egms_points` | `H_A` (Prior) | `H_B` / `H_C` / `H_D` |
| :--- | :--- | ---: | ---: | ---: |
| `36` | Toplița / Valea Bistricioarei | 0 | 0.707 | 0.707 |
| `20` | Izvorul Alb | 0 | 0.639 | 0.639 |
| `24` | Izvorul Alb | 0 | 0.616 | 0.616 |
| `19` | Bicaz Dam | 0 | 0.606 | 0.606 |
| `34` | Toplița / Valea Bistricioarei | 0 | 0.601 | 0.601 |
| `28` | Toplița / Valea Bistricioarei | 0 | 0.593 | 0.593 |
| `23` | Izvorul Alb | 0 | 0.571 | 0.571 |
| `22` | Izvorul Alb | 0 | 0.547 | 0.547 |
| `21` | Izvorul Alb | 0 | 0.544 | 0.544 |
| `18` | Borsec / Corbu | 0 | 0.532 | 0.532 |
| `26` | Toplița / Valea Bistricioarei | 0 | 0.514 | 0.514 |
| `35` | Toplița / Valea Bistricioarei | 0 | 0.510 | 0.510 |
| `4` | Hangu / Ruginești | 0 | 0.432 | 0.432 |
| `29` | Toplița / Valea Bistricioarei | 0 | 0.426 | 0.426 |
| `17` | Borsec / Corbu | 0 | 0.412 | 0.412 |
| `14` | Borsec / Corbu | 0 | 0.402 | 0.402 |
| `13` | Borsec / Corbu | 0 | 0.399 | 0.399 |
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
| `H_A` vs `H_B` | 14 | 0.108 | 0.055 | 0.40 (k=5) |
| `H_A` vs `H_C` | 14 | 0.222 | 0.165 | 0.40 (k=5) |
| `H_A` vs `H_D` | 14 | 0.165 | 0.077 | 0.60 (k=5) |
| `H_B` vs `H_C` | 14 | 0.578 | 0.451 | 0.80 (k=5) |
| `H_B` vs `H_D` | 14 | 0.411 | 0.319 | 0.60 (k=5) |
| `H_C` vs `H_D` | 14 | 0.156 | 0.121 | 0.40 (k=5) |

### 3D. Model D Antecedent Rainfall Window Sensitivity

| Window (days) | Mean `H_D` | Mean Peak WTC | Spearman ρ vs 30d |
| :---: | ---: | ---: | ---: |
| 7 | 0.428 | 0.882 | 0.789 |
| 14 | 0.449 | 0.882 | 0.811 |
| 30 | 0.457 | 0.889 | 1.000 |
| 60 | 0.466 | 0.896 | 0.956 |
| 90 | 0.479 | 0.897 | 0.903 |

---

## 4. Handoff & Recommendations

- Contract-validated hazard scores (`H_A`–`H_D`) for all 38 geomorphological hillslope units have been exported to `data/shared/slope_hazards.parquet` (and `.csv`) for downstream road-network LII criticality ranking.
- Optional densification: add **EGMS Level 2B (Calibrated LOS)** tiles for `E54N27`, `E54N28`, `E55N27`, `E55N28` into `data/raw/egms/` for ~20 m scatterer resolution along narrow DN15 road cuts.

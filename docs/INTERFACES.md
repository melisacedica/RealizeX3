# Shared Data Interfaces (`slope_id` & `edge_id`)

All cross-team handoffs live in `data/shared/` and are validated by [`src/bicaz_lifeline/contracts.py`](../src/bicaz_lifeline/contracts.py).
Each teammate is free to choose their own internal tools and file formats inside `data/interim/` and `data/processed/`, as long as the handoff files below adhere to these contracts.

---

## 1. `slope_id` Interface (Person 2 → Person 1 → Person 3)

### 1A. Hillslope Units GeoPackage — `data/shared/slope_units.gpkg`
- **Producer**: Person 2 (Spatial GIS Lead)
- **Consumers**: Person 1 (spatial aggregation of EGMS & ERA5), Person 3 (visualization/validation)
- **Layer name**: `slope_units`
- **CRS**: `EPSG:32635` (UTM 35N) or `EPSG:4326` (explicitly stored in GeoPackage metadata; consumers reproject as needed)

| Column | Type | Required | Description |
| :--- | :--- | :---: | :--- |
| `slope_id` | `str` | Yes | Unique stable hillslope unit ID (e.g., `"SU_0001"`). Primary key. |
| `geometry` | `Polygon / MultiPolygon` | Yes | Hillslope unit boundary. |
| `mean_slope_deg` | `float` | Recommended | Mean terrain slope from Copernicus GLO-30 (degrees). |
| `mean_aspect_deg` | `float` | Recommended | Mean terrain aspect (0–360°). |
| `area_m2` | `float` | Recommended | Polygon area in square meters. |
| `H_A` | `float` | Yes (Model A) | Regional susceptibility / static geomorphology score (normalized `[0, 1]`). |
| `has_historical_impact` | `bool` | Recommended | Whether unit contains ≥1 documented DN15 impact point (Cimpoeșu, 2025). |

> **Standalone Mode**: When `slope_units.gpkg` is omitted, `insar_hydro` automatically clusters active scatterers into kinematic hotspot units and switches to hillslope polygons once a GeoPackage is provided.

### 1B. Slope Hazard Scores Table — `data/shared/slope_hazards.parquet`
- **Producer**: Person 1 (Time-Series & DSP Lead; passes through Person 2's `H_A`)
- **Consumer**: Person 3 (Model A–D comparative ranking & risk scoring)

| Column | Type | Required | Description |
| :--- | :--- | :---: | :--- |
| `slope_id` | `str` | Yes | Foreign key matching `slope_units.gpkg`. |
| `n_egms_points` | `int` | Yes | Number of QA-filtered EGMS measurement points inside the slope unit. |
| `H_A` | `float` | Yes | Model A — Static geomorphology / susceptibility baseline (`[0, 1]`, from Person 2; nullable during early prototyping). |
| `H_B` | `float` | Yes | Model B — Mean InSAR velocity hazard score (`[0, 1]`). |
| `H_C` | `float` | Yes | Model C — Piecewise-linear velocity change-point & seasonal regression hazard score (`[0, 1]`). |
| `H_D` | `float` | Yes | Model D — Lagged rainfall correlation & Wavelet Transform Coherence (WTC) hazard score (`[0, 1]`). |
| `mean_vel_mm_yr` | `float` | Recommended | Raw aggregated mean LOS/vertical velocity (mm/yr) for interpretability. |
| `max_wtc_coherence` | `float` | Recommended | Peak statistically significant WTC coherence between displacement & rainfall. |
| `dominant_lag_days` | `float` | Recommended | Estimated hydro-mechanical phase lag (days). |

---

## 2. `edge_id` Interface (Person 3 ↔ Person 2 → Person 3)

### 2A. Road Network Edges GeoPackage — `data/shared/road_edges.gpkg`
- **Producer**: Person 3 (Network Science Lead)
- **Consumer**: Person 2 (downslope exposure mapping)
- **Layer name**: `road_edges`

| Column | Type | Required | Description |
| :--- | :--- | :---: | :--- |
| `edge_id` | `str` | Yes | Unique stable directed road segment ID (e.g., `"E_000123"` or `"{u}_{v}_{key}"`). Primary key. |
| `u` | `int / str` | Yes | Source node ID in NetworkX graph. |
| `v` | `int / str` | Yes | Target node ID in NetworkX graph. |
| `road_ref` | `str` | Recommended | Road identifier (e.g., `"DN15"`, `"DJ155F"`). |
| `length_m` | `float` | Yes | Edge length in meters. |
| `travel_time_s` | `float` | Yes | Free-flow travel time in seconds. |
| `geometry` | `LineString` | Yes | Road segment geometry. |

### 2B. Slope-to-Edge Exposure Links — `data/shared/slope_edge_links.parquet`
- **Producer**: Person 2 (Spatial GIS Lead)
- **Consumer**: Person 3 (Multiplies slope hazard scores `H_A–H_D` by LII to rank critical links)

| Column | Type | Required | Description |
| :--- | :--- | :---: | :--- |
| `slope_id` | `str` | Yes | Foreign key matching `slope_units.gpkg`. |
| `edge_id` | `str` | Yes | Foreign key matching `road_edges.gpkg`. |
| `uncertainty_category` | `str` | Yes | Explicit exposure uncertainty class: `"direct"`, `"probable"`, or `"indirect_or_uncertain"`. |
| `exposure_weight` | `float` | Recommended | Optional numeric weight in `(0, 1]` used in sensitivity analysis. |

### 2C. Critical Link Ranking Output — `data/shared/lii_rankings.parquet`
- **Producer**: Person 3 (Network Science Lead)

| Column | Type | Required | Description |
| :--- | :--- | :---: | :--- |
| `edge_id` | `str` | Yes | Road segment ID. |
| `lii` | `float` | Yes | Lifeline Isolation Index (from single/multi-link closure simulation). |
| `isolated_pop` | `float` | Recommended | Estimated isolated population (GHSL GHS-POP). |
| `mean_delay_min` | `float` | Recommended | Detour travel-time delay (minutes). |
| `risk_A` .. `risk_D` | `float` | Yes | Composite risk `Hazard(model) × LII` for Models A, B, C, and D. |
| `rank_A` .. `rank_D` | `int` | Yes | Comparative criticality rank under each model. |

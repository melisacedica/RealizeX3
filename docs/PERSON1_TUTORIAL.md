# Bicaz Lifeline Masterclass: From Satellite Radar Physics to Non-Stationary Landslide Hazard Scoring

Welcome to your complete guide to the **`bicaz-lifeline`** project and everything inside **InSAR & Hydrological Signal Processing (`insar_hydro`)**.

By the end of this tutorial, you will not only know **where every line of code lives**, you will understand **the radar physics, geodesy, hydrology, statistics, and wavelet DSP** behind every decision — and you will be able to defend every plot, equation, and threshold in front of a technical jury or project team.

> [!NOTE]
> Every figure, coordinate, velocity, and hydrological statistic in this tutorial comes from the **real 2020–2025 Bicaz Lake & DN15 datasets** you just downloaded and processed (`5,361` QA-filtered EGMS Level 3 pixels across `303` Sentinel-1 epochs + `2,192` days of ERA5-Land hydrology).

---

## Table of Contents

1. [Part 1 — The Big Picture & Repository Architecture](#part-1--the-big-picture--repository-architecture)
2. [Part 2 — Radar Geodesy & Sentinel-1 EGMS (`egms.py`)](#part-2--radar-geodesy--sentinel-1-egms-egmspy)
3. [Part 3 — Hydrological Forcing & Causal Alignment (`era5.py`)](#part-3--hydrological-forcing--causal-alignment-era5py)
4. [Part 4 — From Pixels to Hillslope Units (`models.py`)](#part-4--from-pixels-to-hillslope-units-modelspy)
5. [Part 5 — Model B: Linear & Robust Velocity (`compute_model_b_velocity`)](#part-5--model-b-linear--robust-velocity-compute_model_b_velocity)
6. [Part 6 — Model C: Piecewise-Linear Changepoints & Seasonal Regression](#part-6--model-c-piecewise-linear-changepoints--seasonal-regression)
7. [Part 7 — Model D: Lagged Correlation & Wavelet Transform Coherence (WTC)](#part-7--model-d-lagged-correlation--wavelet-transform-coherence-wtc)
8. [Part 8 — Reading the Spatial Maps & Quantitative `GO` Verdict (`viz.py`, `feasibility.py`)](#part-8--reading-the-spatial-maps--quantitative-go-verdict-vizpy-feasibilitypy)
9. [Part 9 — Hands-On Lab: 5 Guided Experiments to Master the Code](#part-9--hands-on-lab-5-guided-experiments-to-master-the-code)
10. [Part 10 — Defense & Presentation Q&A Cheat Sheet](#part-10--defense--presentation-qa-cheat-sheet)

---

## Part 1 — The Big Picture & Repository Architecture

### 1.1 The Scientific Problem We Are Solving

National Road **DN15** winds along the steep, flysch-dominated banks of **Bicaz Lake (Izvorul Muntelui)** in Neamț County, Romania. For several mountain communities, DN15 is a **lifeline corridor**: if a slow-moving slope above the road accelerates into a failure after a wet spring, emergency access is severed and detours add tens of kilometers.

Most regional landslide risk maps rely only on **Model A**: static topography (slope steepness, geology, historical scars). Static maps tell you *which hillsides look steep*, not *which hillside is creeping right now* or *which hillside wakes up 20–50 days after heavy snowmelt and rain*.

That is why the project is split across **three specialized leads** running a four-model scientific progression (`Model A` → `Model B` → `Model C` → `Model D`):

```mermaid
flowchart LR
    subgraph P2["Person 2 - Spatial GIS Lead"]
        DEM["Copernicus DEM GLO-30"]
        HIST["73 DN15 Impacts - Cimpoesu 2025"]
        SU["Hillslope Polygons - slope_id and H_A"]
        LINK["Downslope Exposure - slope_id to edge_id"]
        DEM --> SU
        HIST --> SU
        SU --> LINK
    end

    subgraph P1["Person 1 - Time-Series and DSP Lead"]
        EGMS["Sentinel-1 EGMS L2B and L3 - 2020 to 2025"]
        ERA5["ERA5-Land Daily Rain and Soil Moisture"]
        MODELS["Models B, C, D - H_B, H_C, H_D"]
        EGMS --> MODELS
        ERA5 --> MODELS
    end

    subgraph P3["Person 3 - Network Science Lead"]
        OSM["OSMnx Directed Road Graph - edge_id"]
        POP["GHSL Population and Facilities"]
        LII["Closure Sim - Lifeline Isolation Index"]
        RANK["4-Model Critical Link Ranking"]
        OSM --> LII
        POP --> LII
        LII --> RANK
    end

    SU -- "slope_units.gpkg" --> MODELS
    OSM -- "road_edges.gpkg" --> LINK
    MODELS -- "slope_hazards.csv / .parquet" --> RANK
    LINK -- "slope_edge_links.parquet" --> RANK
```

### 1.2 Why the Repo Is Structured This Way

If three people write scripts into one messy folder, two things happen by Week 2: merge conflicts everywhere, and broken column names (`SlopeID` vs `slope_id`) when combining files. Our `bicaz-lifeline` repository skeleton prevents both:

1. **The `src/` package layout + optional extras** ([pyproject.toml](../pyproject.toml)):
   - Keeping code under `src/bicaz_lifeline/` forces clean package imports (`from bicaz_lifeline.insar_hydro import ...`) instead of fragile relative path hacks.
   - Base dependencies stay lean (`numpy`, `pandas`, `pyyaml`), while each teammate installs only their own optional stack: `.[insar]`, `.[gis]`, or `.[network]`. Notice how Person 1 ran purely on `numpy`, `pandas`, `scipy`, `matplotlib`, `requests`, and `tqdm` without blocking on heavy system C-libraries like GDAL.
2. **Explicit Data Contracts** ([contracts.py](../src/bicaz_lifeline/contracts.py#L45-L127) and [INTERFACES.md](../docs/INTERFACES.md)):
   - `SharedArtifacts` defines exact filenames inside `data/shared/`.
   - `validate_slope_hazards`, `validate_slope_edge_links`, and `validate_lii_rankings` fail fast with `ContractValidationError` if a key column has duplicates, nulls, or hazard scores outside $[0, 1]$.
3. **Single Source of Truth Config** ([study_area.yaml](../configs/study_area.yaml) & [config.py](../src/bicaz_lifeline/config.py)):
   - Everyone shares the same Bicaz bounding box (`[25.85, 46.88, 26.20, 47.18]`), temporal span (`2020-01-01` to `2025-12-31`), and QA defaults.
4. **Git Discipline & Breathing Room**:
   - `data/` and `outputs/` are **gitignored** ([.gitignore](../.gitignore)) so large raw ZIP archives never bloat Git history.
   - Each workstream (`insar_hydro/`, `geomorph/`, `network/`) remains cleanly decoupled behind `data/shared/` contracts (`slope_id` and `edge_id`).

### 1.3 Module File Map

| Module | What It Owns | Entry Functions |
| :--- | :--- | :--- |
| [egms.py](../src/bicaz_lifeline/insar_hydro/egms.py) | Geodesy (EPSG:3035), chunked ZIP/CSV loading, L3 U+E 2D projection, QA filtering | `load_egms_by_product`, `combine_l3_vertical_east_west`, `quality_filter_egms` |
| [era5.py](../src/bicaz_lifeline/insar_hydro/era5.py) | Multi-station Open-Meteo / CDS retrieval, causal antecedent rainfall & nearest-station alignment | `fetch_era5_land_openmeteo`, `align_rainfall_to_revisits`, `select_nearest_station_hydro` |
| [models.py](../src/bicaz_lifeline/insar_hydro/models.py) | Hillslope polygon join, kinematic core extraction, Models B/C/D (CWT/WTC), sensitivity & contract export | `load_slope_units`, `aggregate_by_slope_unit`, `compute_model_b_velocity`, `compute_model_c_changepoints`, `compute_model_d_hydro_wtc`, `evaluate_model_sensitivity` |
| [viz.py](../src/bicaz_lifeline/insar_hydro/viz.py) | PNG & Leaflet HTML maps with hillslope overlays, dual-axis plots, WTC scalograms & A–D comparison plots | `plot_egms_point_map`, `plot_dual_axis_displacement_rainfall`, `plot_wtc_scalogram`, `plot_model_comparison_summary` |
| [feasibility.py](../src/bicaz_lifeline/insar_hydro/feasibility.py) | Quantitative coverage gates & Markdown hazard report generator | `evaluate_bicaz_feasibility`, `write_feasibility_report` |
| [cli.py](../src/bicaz_lifeline/insar_hydro/cli.py) | Orchestrates the end-to-end pipeline from raw files + hillslope polygons to Parquet handoff & reports | `run_pipeline`, `main` |
| [test_insar_hydro.py](../tests/test_insar_hydro.py) | Automated unit, spatial-join, forest-fallback, and synthetic recovery tests | Full pytest suite with [test_contracts.py](../tests/test_contracts.py) |

---

## Part 2 — Radar Geodesy & Sentinel-1 EGMS (`egms.py`)

### 2.1 How InSAR Measures Millimeter Motion from Space

Sentinel-1 is a C-band Synthetic Aperture Radar (SAR) satellite orbiting ~693 km above Earth, firing microwave pulses of wavelength $\lambda \approx 5.55\text{ cm}$ side-looking toward the ground. Unlike optical cameras that measure brightness, radar records both **amplitude** and **phase** $\phi \in [0, 2\pi)$.

If a building roof, road guardrail, or rock outcrop shifts closer to or farther from the satellite along the **Line-of-Sight (LOS)** by distance $\Delta r$ between two passes (every **6 days** with two satellites or **12 days** with one), the round-trip radar path changes by $2\Delta r$, producing a phase shift:

$$\Delta \phi = \frac{4\pi}{\lambda}\,\Delta r$$

Because $\lambda / 2 \approx 2.8\text{ cm}$, a tiny $2.8\text{ mm}$ surface creep produces a clean $36^{\circ}$ phase change — after Multi-Temporal InSAR (MT-InSAR) algorithms strip out topography, orbital error, and atmospheric water vapor delays.

> [!WARNING]
> **Why forests are blind spots in C-band InSAR:** Leaves and branches sway in the wind and grow seasonally. At $\lambda = 5.55\text{ cm}$, canopy scattering scrambles the radar phase between passes (**temporal decorrelation**). That is why in the EGMS Explorer map of Bicaz, green/red measurement points trace **villages, roads, bridges, valley floors, and bare/rocky slopes**, while dense spruce forests on high ridges remain empty!

### 2.2 EGMS Product Tiers: Why L3 Has `U` + `E` (and No `N`!)

The European Ground Motion Service (EGMS) distributes three tiers:

| Tier | Geometry | Spatial Resolution | Quality Column | What It Gives You |
| :--- | :--- | :--- | :--- | :--- |
| **L2a (Basic)** | Single-track LOS (relative to local ref point) | Individual PS/DS (~20 m) | `temporal_coherence`, `rmse` | Local relative deformation; best resolution near roads |
| **L2b (Calibrated)** | Single-track LOS tied to GNSS network | Individual PS/DS (~20 m) | `temporal_coherence`, `rmse` | Absolute LOS motion along one satellite track (`Ascending` or `Descending`) |
| **L3 (Ortho)** | Combined Asc + Desc decomposed into **Vertical (`U`)** and **East-West (`E`)** | **100 m × 100 m grid** | `rmse_ts` | True orthogonal Up/Down and East/West motion components (`2020_2025` has `303` epochs!) |

Why is there **no North-South (`N`)** L3 product?
Sentinel-1 flies in a near-polar sun-synchronous orbit (inclination $\approx 98.2^{\circ}$), traveling almost straight North-South while looking **sideways** (East on Ascending passes, West on Descending passes). Its LOS unit vector has almost zero projection onto the North-South axis ($|\text{los\_north}| \approx 0.1$). Mathematically, inverting two tracks (`Asc` + `Desc`) gives a well-conditioned $2 \times 2$ linear system for $(v_U, v_E)$, while $v_N$ is almost invisible to C-band polar SAR!

Now look at Bicaz Lake's geography: **DN15 runs NNW–SSE**, meaning most valley slopes face **West-Southwest** or **East-Northeast**!
- A slope sliding down toward Bicaz Lake moves predominantly **East or West** (`E`) alongside vertical settlement (`U`).
- In our real Bicaz L3 data, **`L3_EAST_WEST` has `75` active pixels (`>= 5 mm/yr`, up to `-11.4 mm/yr`), more than double `L3_VERTICAL`'s `33` active pixels!** Had we looked only at Vertical (`U`), we would have missed the strongest active slope at **Hangu / Ruginești** (`vel_e = -8.23 mm/yr` vs `vel_u = -2.53 mm/yr`).

### 2.3 Exact Coordinate Math & Tile Prefiltering (`egms.py`)

EGMS does not distribute CSVs in WGS84 latitude/longitude (`EPSG:4326`). All EGMS coordinates use **ETRS89-LAEA (`EPSG:3035`)** in meters, partitioned into **100 km × 100 km tiles**:

$$\text{Tile ID} = \text{E}\left\lfloor\frac{\text{easting}}{100{,}000}\right\rfloor\text{N}\left\lfloor\frac{\text{northing}}{100{,}000}\right\rfloor$$

For example, pixel `40Y1afcYED` at Hangu / Ruginești (`26.0651°E, 47.0346°N`) projects to `easting ≈ 5,532,400 m`, `northing ≈ 2,790,100 m` $\implies$ `55` and `27` $\implies$ tile **`E55N27`**.

Instead of requiring GDAL/PROJs just to filter coordinates, [`wgs84_to_epsg3035`](../src/bicaz_lifeline/insar_hydro/egms.py#L63-L85) and [`epsg3035_to_wgs84`](../src/bicaz_lifeline/insar_hydro/egms.py#L88-L121) implement the exact **GRS80 ellipsoidal Lambert Azimuthal Equal-Area** equations using authalic latitude $\beta$ and Snyder's 3-term inverse series (accurate to `< 10⁻⁶` degrees, tested in [`test_insar_hydro.py`](../tests/test_insar_hydro.py#L61-L70)).

Look at how [`compute_egms_tiles_for_bbox`](../src/bicaz_lifeline/insar_hydro/egms.py#L124-L140) and [`_filter_files_for_bbox`](../src/bicaz_lifeline/insar_hydro/egms.py#L199-L212) saved us time when you dropped 10 ZIP files (`303 MB`) into `data/raw/egms/`:
1. It sampled a $7 \times 7$ grid inside Bicaz's AOI `[25.85, 46.88, 26.20, 47.18]` and computed the intersecting tile IDs: `['E55N27', 'E55N28']`.
2. `_filter_files_for_bbox` immediately skipped `E54N27`, `E54N28`, and `E56N27` without decompressing a single byte!
3. Inside [`_read_csv_stream_clipped`](../src/bicaz_lifeline/insar_hydro/egms.py#L303-L318), `pd.read_csv(..., chunksize=50_000)` reads each 100 km CSV directly out of the `.zip` archive (`zipfile.ZipFile`) in 50k-row chunks and immediately clips rows to Bicaz's bounding box in [`_clip_chunk_to_bbox`](../src/bicaz_lifeline/insar_hydro/egms.py#L255-L300). That keeps RAM tiny even on multi-gigabyte L2B files.

### 2.4 Combining `U` and `E` into Along-Motion 2D Vectors

In [`load_egms_by_product`](../src/bicaz_lifeline/insar_hydro/egms.py#L389-L422), `_U_` files load as `L3_VERTICAL` and `_E_` files load as `L3_EAST_WEST` so orthogonal components never accidentally average together.

Then [`combine_l3_vertical_east_west`](../src/bicaz_lifeline/insar_hydro/egms.py#L425-L492) joins each pixel's Vertical and East-West time series on `pid` (matching all `5,363` Bicaz pixels across `303` common epochs):

1. Compute the 2D speed magnitude:
   $$v_{2\text{D}} = \sqrt{v_U^2 + v_E^2}$$
2. For active pixels ($v_{2\text{D}} \ge 1.0\text{ mm/yr}$), project the epoch-by-epoch 2D displacement vector $(d_U(t), d_E(t))$ onto the unit motion axis oriented **negative** (matching the geophysical InSAR convention where downslope/subsidence movement is negative):
   $$d_{\parallel}(t) = -\frac{v_U \, d_U(t) + v_E \, d_E(t)}{v_{2\text{D}}}, \qquad \text{mean\_velocity} = -v_{2\text{D}}$$

**Worked real example — `SU_HS_01` (Hangu / Ruginești):**
- Average Vertical velocity: $v_U = -2.53\text{ mm/yr}$ (sinking)
- Average East-West velocity: $v_E = -8.23\text{ mm/yr}$ (sliding West toward Bicaz Lake)
- 2D speed: $v_{2\text{D}} = \sqrt{(-2.53)^2 + (-8.23)^2} = \mathbf{8.61\text{ mm/yr}}$ (cluster average across 10 pixels with inverse-RMSE weighting gives `-8.83 mm/yr`!)
- Notice what would happen on **Tașca (`SU_HS_02`)** without this projection: `SU_HS_02` moves East ($v_E = +6.64\text{ mm/yr}$) and down ($v_U = -2.93\text{ mm/yr}$). Projecting along $-(v_U, v_E)/v_{2\text{D}}$ automatically orients **both** West-facing and East-facing landslides consistently so Models B, C, and D see true downslope acceleration!
- For quiet background pixels ($v_{2\text{D}} < 1.0\text{ mm/yr}$), we keep raw $d_U(t)$ and $v_U$ so stable noise stays centered around $0$ rather than picking up an artificial negative sign.

### 2.5 Quality Assurance Filtering (`quality_filter_egms`)

[`quality_filter_egms`](../src/bicaz_lifeline/insar_hydro/egms.py#L495-L538) enforces the thresholds from `configs/study_area.yaml`:
- `n_valid_epochs >= 100` (we got **`303`**!)
- `rmse <= 5.0 mm` (alias `rmse_ts` $\rightarrow$ `rmse`; our median is **`1.8 mm`**!)
- `temporal_coherence >= 0.70` **when present** (crucial for L2B; skipped gracefully for L3 Ortho products because EEA pre-screened L3 grid cells and omitted the `temporal_coherence` column).

Only **2 out of 5,363** pixels (`0.04%`) had `rmse_ts > 5.0 mm` in East-West, leaving **`5,361` pixels (`99.96%`)**.

> [!TIP]
> **Pandas 3.x Subtlety You'll Spot in `egms.py`:** In [`_dates_to_days_diff`](../src/bicaz_lifeline/insar_hydro/egms.py#L55-L60) and [`_years_from_index`](../src/bicaz_lifeline/insar_hydro/models.py#L303-L305), we cast timestamps with `dates.to_numpy(dtype="datetime64[s]").astype(np.int64)` instead of `dates.asi8`. Why? In pandas 3.1 (installed in `.venv`), parsed datetimes can default to microsecond (`datetime64[us]`) or second precision rather than nanoseconds (`datetime64[ns]`), which would silently break hardcoded `1e9` divisions!

---

## Part 3 — Hydrological Forcing & Causal Alignment (`era5.py`)

### 3.1 Why Reanalysis + Why `era5_seamless`

Weather stations in mountain valleys are sparse and sit at valley bottoms; rain gauges also fail during snow or power outages. **ERA5-Land** (from ECMWF / Copernicus) is a physically consistent **~9 km hourly land-surface reanalysis** driven by global observations and hydrological physics.

Why does [`fetch_era5_land_openmeteo`](../src/bicaz_lifeline/insar_hydro/era5.py#L39-L122) query Open-Meteo with `"models": "era5_seamless"` (while [`fetch_era5_land_cds`](../src/bicaz_lifeline/insar_hydro/era5.py#L125-L163) stays ready for official `cdsapi` NetCDFs)?
- Open-Meteo requires **no API key**, answers in seconds, and covers `2020-01-01` through `2025-12-31`.
- During testing, we discovered that Open-Meteo's raw `models=era5_land` returns `null` for `precipitation_sum`, whereas **`models=era5_seamless`** cleanly merges **9 km ERA5-Land 3-layer soil moisture** (`0–7 cm`, `7–28 cm`, `28–100 cm`) with **ERA5 daily precipitation**.
- We sample **three stations** spanning the corridor (`Poiana_Largului` `47.108°N`, `Hangu_Buhalnita` `47.025°N`, `Bicaz_Dam` `46.942°N`) and compute the daily corridor mean in `data/raw/era5/bicaz_era5_land_2020_2025.csv`.

### 3.2 Reading Bicaz's Real 2020–2025 Hydro-Climate

![Bicaz Lake and DN15 Real ERA5-Land Hydrological Forcing 2020-2025](assets/p1/p1_era5_bicaz_2020_2025.png)

Look closely at the real Bicaz hydrology plot above generated by [`plot_era5_hydrology_overview`](../src/bicaz_lifeline/insar_hydro/viz.py#L576-L622):

1. **Top panel (Precipitation):** Light blue bars show daily rainfall (`max = 31.7 mm` on `2021-08-29`). The dark navy curve shows the **30-day rolling cumulative sum** — look at the massive summer convective/wet-season spikes:
   - **June 2020**: `206.7 mm` over 30 days (wettest episode in the entire 6-year record, ending `2020-06-23`).
   - **June 2021**: `181.1 mm` (ending `2021-06-24`).
   - **2022**: wettest calendar year overall (`800.6 mm` vs `754.0 mm/yr` 6-year mean), with two distinct summer surges (`151.0 mm` July, `154.8 mm` Sept).
   - **May 2025**: **`183.8 mm`** (ending `2025-05-29`) — keep this spike in mind when we inspect **`SU_HS_01`** in Part 6!
2. **Bottom panel (Soil Moisture across depth):**
   - **Layer 1 (`0–7 cm`, teal)** spikes and dries rapidly after every storm (`mean = 0.350 m³/m³`, peak `0.431 m³/m³` on `2023-02-19` during late-winter snowmelt/rain).
   - **Layer 2 (`7–28 cm`, blue)** tracks wetting fronts more smoothly.
   - **Layer 3 (`28–100 cm`, dashed slate)** acts as a **low-pass hydrological integrator**: notice how deep soil moisture peaks **weeks to months later** and stays dry longer into late-2023 and late-2024 autumns! That physical time lag between surface rainfall and deep pore-water pressure at a landslide slip plane ($2\text{–}15\text{ m}$ depth) is the exact physical reason we build **Model D** with lagged correlation and Wavelet Coherence.

### 3.3 Causal Alignment: Zero Future Leakage (`align_rainfall_to_revisits`)

Sentinel-1 passes Bicaz every **6 days** (`2020-12-09`, `2020-12-15`, ..., `2025-11-25`), whereas ERA5-Land is **daily**. If you mistakenly use pandas' default centered rolling window or `ffill`/`bfill` carelessly, tomorrow's rain leaks into today's InSAR point.

[`align_rainfall_to_revisits`](../src/bicaz_lifeline/insar_hydro/era5.py#L234-L292) solves this cleanly:
1. Reindexes ERA5 onto an unbroken daily calendar (`freq="D"`).
2. Computes strictly **backward-looking** rolling sums (`rolling(window=w, min_periods=1).sum()`) for windows `7, 14, 30, 60, 90` days, so `rain_cum_30d` on Sentinel-1 date $t$ equals $\sum_{d=t-29}^{t} P(d)$ — **zero future days**.
3. Computes `rain_since_prev_s1`: exact rainfall strictly between `(prev_s1_date, cur_s1_date]`.

---

## Part 4 — From Pixels to Hillslope Units (`models.py`)

### 4.1 Hillslope Polygon Spatial Join, Dilution Prevention & Canopy Fallback

When geomorphological hillslope polygons are supplied (`data/shared/slope_units.gpkg` or `data/processed/p2_geomorph/dn15_geomorphology_hazard_3844.gpkg`, layer `candidate_slopes`), [`load_slope_units`](../src/bicaz_lifeline/insar_hydro/models.py) normalizes `slope_id` to string IDs, extracts static terrain susceptibility `H_A` (`morpho_index` in `[0, 1]`), and [`_spatial_join_slope_units`](../src/bicaz_lifeline/insar_hydro/models.py) performs a two-stage non-duplicating match:

1. **Exact interior join (`predicate="within"`)** assigns interior scatterers to their containing polygon.
2. **Half-cell boundary snap (`max_distance=50 m`)** captures unassigned 100 m EGMS L3 cell centroids straddling narrow road-cut slopes without double-counting any `pid` across adjacent valley walls.
3. **Sub-catchment kinematic core extraction (`_select_kinematic_core`)**: Large semi-basins along DN15 span tens of km² where >95% of pixels sit on stable valley terraces. Averaging 10 active landslide pixels with 2,500 stable town pixels would wash out a `-9 mm/yr` slope into `-0.1 mm/yr`. For polygons with `> 15` scatterers, `aggregate_by_slope_unit` records the full whole-polygon scatterer count `n_egms_points`, while extracting the dominant coherent active cluster (`1,500 m` complete-linkage diameter in EPSG:3035) to represent the slope's displacement time series cleanly.
4. **Forest canopy static-prior fallback**: Dense spruce forest blocks C-band radar (`n_egms_points = 0`). Rather than scoring radar-blind slopes as `0.0` (false safety), `build_slope_hazards_table` retains all hillslope units and sets `H_B = H_C = H_D = H_A` with `insar_coverage = "prior_fallback"`, leaving velocity/WTC diagnostics as `NaN`.

When no hillslope GeoPackage is provided, [`assign_provisional_hotspot_units`](../src/bicaz_lifeline/insar_hydro/models.py) automatically clusters active pixels (`vel_2d >= 5.0 mm/yr`) into `1,500 m` kinematic clusters (`SU_HS_01`..`SU_HS_08`) plus a stable zero-motion control group (`SU_CTRL_01`).

### 4.2 Inverse-RMSE² Weighted Aggregation (`aggregate_by_slope_unit`)

Inside [`aggregate_by_slope_unit`](../src/bicaz_lifeline/insar_hydro/models.py#L204-L300), not all pixels within a slope unit are equally trustworthy: a pixel with `RMSE = 1.2 mm` carries far cleaner phase information than a noisy vegetated edge pixel with `RMSE = 3.8 mm`.

Each pixel $i$ gets weight:

$$w_i = \frac{1}{\max(\text{RMSE}_i,\, 0.5)^2}$$

At every epoch $t$, the slope-unit displacement is the weighted average over pixels having valid observations at $t$:

$$\bar{d}(t) = \frac{\sum_{i \in S} w_i(t)\, d_i(t)}{\sum_{i \in S} w_i(t)}$$

Finally, we subtract $\bar{d}(t_0)$ so every slope starts cleanly at **$0.0\text{ mm}$** on its first acquisition (`2020-12-09`). Notice that for our 10-pixel `SU_HS_01` cluster, averaging 10 pixels suppresses uncorrelated speckle noise by roughly $\sqrt{10} \approx 3.2\times$, letting the crisp seasonal and hydrological steps jump right out of the curve!

---

## Part 5 — Model B: Linear & Robust Velocity (`compute_model_b_velocity`)

[`compute_model_b_velocity`](../src/bicaz_lifeline/insar_hydro/models.py#L308-L345) represents the **standard InSAR baseline** you see in almost every civil-engineering screening report: fit a straight line $d(t) = \beta_0 + v \cdot t$ (with $t$ in years) to each slope unit.

We compute **two** velocity estimators per slope:
1. **Ordinary Least Squares (`scipy.stats.linregress`)**: gives `mean_vel_mm_yr`, standard error `vel_se_mm_yr`, and `vel_r2`.
2. **Theil-Sen Robust Estimator (`scipy.stats.theilslopes`)**: takes the **median** of pairwise slopes $\frac{d(t_j) - d(t_i)}{t_j - t_i}$ across all $i < j$. Why compute both? If a single winter snow epoch causes a $15\text{ mm}$ unwrapping glitch near the end of a series, OLS bends wildly toward the outlier, whereas Theil-Sen ignores up to 29% outliers completely! On `SU_HS_01`, OLS (`-8.83 mm/yr`) and Theil-Sen (`-8.58 mm/yr`) closely agree — confirming the deformation is real, not an outlier artifact.

### Why Normalize with $H_B = \frac{|v|}{|v| + v_{1/2}}$?

Remember [`contracts.py`](../src/bicaz_lifeline/contracts.py#L93-L105) requires every hazard score `H_A..H_D` to lie in $[0, 1]$ so **Person 3** can compare and rank models fairly.

If you used naive min-max normalization `(v - v_min)/(v_max - v_min)`:
- The slowest slope always gets `0.0` and the fastest always gets `1.0`, **even if the entire region is dead still at `0.1 mm/yr`**, AND adding one new slope later changes every existing slope's score!

Instead, we use a **calibrated Michaelis-Menten saturating curve** with half-saturation $v_{1/2} = 8.0\text{ mm/yr}$:

$$H_B = \frac{|v|}{|v| + 8.0} \in [0, 1)$$

| Velocity $\|v\|$ (`mm/yr`) | Interpretation | $H_B$ Score |
| :---: | :--- | :---: |
| `0.0` | Stable control (`SU_CTRL_01`) | `0.000` |
| `2.0` | Very slow / background noise floor | `0.200` |
| `8.0` | Half-saturation threshold (`SU_HS_01` at `8.83 mm/yr`) | `0.525` |
| `15.0` | Rapid chronic landslide creep | `0.652` |
| `30.0` | Severe movement approaching $2.8\text{ cm}$ radar ambiguity | `0.789` |

**Where Model B fails:** If a slope sat quiet at `-1 mm/yr` for 4 years and suddenly accelerated to `-18 mm/yr` in Year 5, Model B averages all 5 years together into a misleading `-4.4 mm/yr` (`H_B = 0.35`). That motivates **Model C**.

---

## Part 6 — Model C: Piecewise-Linear Changepoints & Seasonal Regression

### 6.1 The Joint Parametric Equation

Real slopes rarely move on a straight line. They expand and contract seasonally (frost heave, clay shrink-swell, reservoir water-level loading, thermal expansion of concrete/rock) **and** they undergo sudden velocity changes (activation or reactivation after wet years or road undercutting).

If you run a naive changepoint detector on raw displacement without removing seasonality first, the detector mistakes *every single spring/autumn swing* for a landslide changepoint!

[`fit_piecewise_seasonal_series`](../src/bicaz_lifeline/insar_hydro/models.py#L375-L471) solves both **simultaneously** by fitting a joint linear + harmonic + piecewise hinge regression:

$$d(t) = \beta_0 + v_0 t + \underbrace{\sum_{k=1}^{K} \Delta v_k \max(0,\, t - \tau_k)}_{\text{piecewise slope changes at knots }\tau_k} + \underbrace{a_1 \cos(2\pi t) + b_1 \sin(2\pi t) + a_2 \cos(4\pi t) + b_2 \sin(4\pi t)}_{\text{annual + semi-annual seasonality}}$$

Look closely at the hinge basis function $\max(0, t - \tau_k)$ built in [`_design_matrix`](../src/bicaz_lifeline/insar_hydro/models.py#L348-L359):
- Before $\tau_k$, $\max(0, t - \tau_k) = 0$, so velocity is $v_0$.
- After $\tau_k$, the term turns on linearly with slope $\Delta v_k$, so the post-knot velocity smoothly bends to $v_0 + \Delta v_k$ **without tearing a discontinuous jump in cumulative displacement**!
- Because the $2\pi t$ (1-year) and $4\pi t$ (6-month asymmetric snowmelt) Fourier harmonics stay inside the same linear least-squares matrix `X`, ordinary linear algebra (`np.linalg.lstsq`) solves all parameters simultaneously in microseconds.

### 6.2 How We Prevent Overfitting: `min_segment_days` & Modified BIC

We test $K \in \{0, 1, 2\}$ changepoint knots spaced every ~30 days across the interior of the time series, subject to a **minimum segment duration of `180 days`** (so a noisy 2-week squiggle at the edge can never masquerade as a trend shift).

How do we decide whether adding knot $\tau_k$ truly improves the physics vs just fitting noise? We minimize a **Modified Bayesian Information Criterion (mBIC)** in [`_fit_ols_bic`](../src/bicaz_lifeline/insar_hydro/models.py#L362-L372):

$$\text{mBIC} = n \ln\!\left(\frac{\text{SSE}}{n}\right) + (p + K)\ln n$$

Why $(p + K)\ln n$ instead of standard $p \ln n$? Searching over ~45 candidate knot dates introduces a *look-elsewhere* multiple-testing bias; the extra $K \ln n$ penalty per knot enforces strong statistical evidence before accepting $K=1$ or $K=2$.

### 6.3 Calibrated Hazard Score `H_C`

In [`compute_model_c_changepoints`](../src/bicaz_lifeline/insar_hydro/models.py#L474-L534), we combine peak segment velocity, acceleration jump $|\Delta v|$, and statistical confidence $\Delta\text{BIC} = \text{mBIC}_0 - \text{mBIC}_{\text{best}}$:

$$\text{eff\_vel} = \max(|v_{\text{pre}}|, |v_{\text{post}}|) + 0.75\,|\Delta v|$$
$$\text{vel\_term} = \frac{\text{eff\_vel}}{\text{eff\_vel} + 8.0}, \qquad \text{cp\_boost} = 0.25\left(1 - e^{-\Delta\text{BIC}/25}\right)\frac{|\Delta v|}{|\Delta v| + 5.0}$$
$$H_C = \text{vel\_term} + \text{cp\_boost}\,(1 - \text{vel\_term}) \in [0, 1]$$

Notice the mathematical beauty of $\text{vel\_term} + \text{cp\_boost}(1 - \text{vel\_term})$: it guarantees $H_C \le 1.0$ smoothly without hard clipping distortion, equals Model B when there is no changepoint ($\Delta v = 0$), and decisively promotes slopes experiencing real statistical acceleration!

### 6.4 Real Bicaz Case Study: Reading `SU_HS_01` (Hangu / Ruginești)

![SU_HS_01 Hangu Ruginesti Displacement vs ERA5-Land Rainfall](assets/p1/p1_dual_axis_SU_HS_01.png)

Look at the real curve for **`SU_HS_01`** above — **this is one of the clearest real landslide signatures you could hope to see in satellite data**:

1. **Gray dashed line (Model B)**: `-8.8 mm/yr` straight line. Look how it misses the curvature and staircase pulses!
2. **Black dots (Real EGMS L3 2D displacement)**: Look at the **step-like pulses** in summers **2021**, **2022**, **2024**, and **2025** — flat winter plateaus followed by steep downward drops right as the blue 30-day antecedent rainfall bars peak! Over 5 years (`2020-12-09` → `2025-11-25`), the slope moved **~50 mm**.
3. **Red curve + dotted vertical line (Model C)**: achieves **$R^2 = 0.997$** and detects a **2025-02-16 changepoint** ($\Delta\text{BIC} = 474.3$) where creep accelerates from `-12.9 mm/yr` to **`-18.1 mm/yr`** (`ΔVel = -5.21 mm/yr`), lifting `H_C = 0.768`! Notice the steepest drop immediately follows the **May 2025 (`183.8 mm`)** rainfall surge visible in the blue bars right after the red vertical line.

---

## Part 7 — Model D: Lagged Correlation & Wavelet Transform Coherence (WTC)

Remember the project's original hypothesis note:
> *"The Core Hypothesis: Landslides are non-stationary processes. A slope might stay dormant during four wet winters and suddenly accelerate on the fifth. Standard Pearson correlation fails because the phase lag $\Delta\tau$ between rainfall and slope creep changes over time as pore-water pressure builds or fissures open."*

**Model D** turns that exact hypothesis into working, statistically tested DSP code.

### 7.1 Why Global Pearson & Classical Fourier Fail

- **Global Pearson Correlation $r$** compresses 5 years into one number. If a slope moves rapidly during 3 summer storm episodes (`+0.8` local coupling) and sits locked in frozen/dry periods (`0.0`) the rest of the year, the global average gets diluted, and a changing lag ($15\text{ d} \to 45\text{ d}$ as snowmelt infiltrates deeper) smears peak correlation across lags.
- **Classical FFT** tells you *what frequencies exist* (e.g., "there is a 60-day oscillation"), **but destroys all information about WHEN it happened**! Did that 60-day pulse occur in 2021, 2023, or right now in 2025? An FFT cannot tell.

### 7.2 Step 1 — The Morlet Continuous Wavelet Transform (`morlet_cwt`)

Instead of infinitely long sine waves, a **wavelet** $\psi(t)$ is a localized wave packet that grows and decays quickly in time. Our [`morlet_cwt`](../src/bicaz_lifeline/insar_hydro/models.py#L537-L576) uses the **complex Morlet wavelet** with dimensionless frequency $\omega_0 = 6.0$ — a Gaussian-windowed complex sinusoid:

$$\psi_0(\eta) = \pi^{-1/4}\, e^{i\omega_0 \eta}\, e^{-\eta^2 / 2}$$

Why $\omega_0 = 6$ and complex?
- Complex wavelets preserve both **amplitude** (strength of oscillation) and **phase** (timing/lag)!
- At $\omega_0 = 6$, the admissibility condition is satisfied accurately and the conversion between wavelet scale $s$ and equivalent Fourier period $T$ is nearly 1-to-1:
  $$T = \lambda s, \qquad \lambda = \frac{4\pi}{\omega_0 + \sqrt{2 + \omega_0^2}} \approx 1.0330$$

To keep computation blazingly fast ($O(N\log N)$), `morlet_cwt` standardizes $x$ to zero mean / unit variance, zero-pads to the next power of 2 (`>= 2*N`) to prevent circular wrap-around artifacts, and evaluates the convolution in Fourier space via `np.fft.fft` / `np.fft.ifft` across scales from $s_0 = 2\,\Delta t = 12\text{ days}$ up to $\sim 550\text{ days}$ in steps of $dj = 0.125$ (`8` scales per octave).

### 7.3 Step 2 — Cross-Wavelet & Wavelet Coherence (`wavelet_transform_coherence`)

Given rainfall forcing $X(t)$ (`rain_cum_30d` on a uniform 6-day grid) and creep signal $Y(t)$, we compute both CWTs $W_n^X(s)$ and $W_n^Y(s)$ and form the **Cross-Wavelet Transform**:

$$W_n^{XY}(s) = W_n^X(s)\, \overline{W_n^Y(s)}$$

Now look at the **Grinsted et al. (2004) Wavelet Transform Coherence (WTC)** formula implemented in [`wavelet_transform_coherence`](../src/bicaz_lifeline/insar_hydro/models.py#L641-L736):

$$R_n^2(s) = \frac{\left|\,S\!\left(s^{-1} W_n^{XY}(s)\right)\right|^2}{S\!\left(s^{-1} |W_n^X(s)|^2\right) \cdot S\!\left(s^{-1} |W_n^Y(s)|^2\right)} \in [0, 1]$$

> [!IMPORTANT]
> **Crucial Math Check — Why `S(...)` Smoothing Is Mandatory:**
> Look what happens if you forget the smoothing operator $S$: $|W_n^X \overline{W_n^Y}|^2 = |W_n^X|^2 |W_n^Y|^2$, so the ratio simplifies to **$R_n^2(s) \equiv 1.0$ identically everywhere**, even for two completely unrelated random signals!
> Just like classical correlation requires averaging over multiple samples, wavelet coherence requires a local smoothing window $S$ in both **time** and **scale** ([`_smooth_wavelet`](../src/bicaz_lifeline/insar_hydro/models.py#L579-L618)):
> - **Time smoothing:** Gaussian kernel $\exp(-t^2/(2s^2))$ whose width scales naturally with $s$ (narrow at 16 days, wide at 365 days), normalized at edges via `mode="full"` slicing.
> - **Scale smoothing:** Boxcar moving average of width $\approx 0.6/dj = 5$ scale bins.
> By the Cauchy-Schwarz inequality, normalized smoothing guarantees $0 \le R_n^2(s) \le 1$ — measuring *local phase consistency* between rainfall and slope creep at time $n$ and period $s$!

### 7.4 Step 3 — AR(1) Red-Noise Monte Carlo Significance (`_ar1_alpha`, `_simulate_ar1`)

High coherence alone can still happen by chance when two slow time series both wander gradually (soil moisture and cumulative rainfall have strong autocorrelation — i.e., **red noise**, not white noise!). Testing against white noise gives way too many false positives.

So [`wavelet_transform_coherence`](../src/bicaz_lifeline/insar_hydro/models.py#L670-L692) estimates each series' lag-1 autocorrelation $\alpha_1$ via [`_ar1_alpha`](../src/bicaz_lifeline/insar_hydro/models.py#L621-L628), generates `n_surrogates = 40` independent pairs of matching **AR(1) red-noise surrogates** ($z_t = \alpha z_{t-1} + \sqrt{1 - \alpha^2}\,\epsilon_t$), runs WTC on every surrogate pair, and takes the **95th percentile per scale (`sig95`)** as the white significance contour!

### 7.5 Step 4 — Cone of Influence (COI) & Phase-Lag Decoding

1. **Cone of Influence (COI)**: Near the start (`2021`) and end (`2025`) of the dataset, long-period wavelets (like `256–512 days`) extend past the boundaries of the available time series and feel the zero-padding. The dashed white curve and hatched black region mask out every cell where edge padding exceeds $e^{-2}$ power ($\text{period} > \lambda\, d_i / \sqrt{2}$). **Only inside the unshaded bowl is coherence edge-artifact-free!**
2. **Phase Arrows**: At any significant cell, $\phi_n(s) = \arg\!\left(S(s^{-1} W_n^{XY}(s))\right)$ shows the phase offset between $X$ (rainfall) and $Y$ (creep rate):
   - **Pointing right ($\rightarrow$, $\phi = 0$)**: in-phase (creep accelerates simultaneously with the 30-day rainfall peak).
   - **Pointing up ($\uparrow$, $\phi = +\pi/2$)**: rainfall leads creep rate by $1/4$ period ($T/4$).
   - **Lag conversion**: $\Delta\tau = \frac{\phi}{2\pi}\,T$ days!

### 7.6 How `compute_model_d_hydro_wtc` Handles Two Landslide Regimes

Inside [`compute_model_d_hydro_wtc`](../src/bicaz_lifeline/insar_hydro/models.py#L784-L889), slopes can couple to rainfall in two physically valid ways:
1. **Irreversible Visco-Plastic Creep Rate** (`rate_smooth`): smoothed downslope velocity $-dd/dt$ accelerates after rainfall surges (e.g., `SU_HS_01`).
2. **Reversible Hydro-Elastic Swell/Shrinkage** (`detrended`): linear trend removed, displacement itself rises/falls reversibly with soil moisture/pore pressure (evaluated alongside `rate_smooth`, retaining the stronger significant signal).

Next, [`lagged_hydro_correlation`](../src/bicaz_lifeline/insar_hydro/models.py#L739-L781) evaluates causal Pearson & Spearman correlation across lags `0..90 days`. Finally, `H_D` blends peak WTC coherence (`40%`), significant WTC time-period area (`35%`), and peak lagged correlation (`25%`), multiplied by an **`activity_gate`** $= \frac{\text{disp\_range}}{\text{disp\_range} + 4.0}$ so tiny `0.2 mm` seasonal noise on stable bedrock (`SU_CTRL_01`) stays low (`H_D = 0.193`) instead of ranking above real landslides!

### 7.7 Reading the Real `SU_HS_01` WTC Scalogram

![SU_HS_01 Wavelet Coherence Scalogram](assets/p1/p1_wtc_SU_HS_01.png)

Here is how to read every feature of `SU_HS_01`'s real Wavelet Coherence scalogram above:
- **Y-axis (`16d` to `512d`, inverted log₂ scale)**: fast storm cycles at the top (`16–64 days`), seasonal/annual cycles toward the bottom (`256–365 days`).
- **X-axis (`2021` to `2026`)**: calendar time.
- **Color (`0.0` dark purple to `0.95` bright yellow)**: Wavelet Coherence $R^2$.
- **White contours**: patches exceeding the 95% AR(1) red-noise Monte Carlo threshold!
- **Three real physical patches jump out inside the clear COI bowl:**
  1. **Annual band (`256d–400d`, bright yellow strip across `2022–2024`)**: persistent seasonal wet-season acceleration year after year, with arrows pointing down-right ($\searrow$) indicating a consistent ~`40–60 day` hydro-mechanical lag (`dominant_lag_days = 47.6 days`).
  2. **2021–2022 multi-month island (`128d–200d`, `R² ≈ 0.85`)**: intense rainfall-creep coupling during the wet `2021–2022` years (remember `2022` was Bicaz's wettest year at `800.6 mm`!).
  3. **2025 emergence (`40d–80d` white contour near `2025.3–2025.8`, `R² > 0.85`)**: a brand-new **sub-seasonal ~60-day storm-response island** lighting up right as `SU_HS_01` accelerated after the `2025-02-16` changepoint and May 2025 `183.8 mm` deluge! Look at your original non-stationary hypothesis: **this is literally a time-localized 2025 storm regime appearing in the WTC plot that static Model B could never see.**

---

## Part 8 — Reading the Spatial Maps & Quantitative `GO` Verdict (`viz.py`, `feasibility.py`)

### 8.1 Combined 2D Deformation Speed vs. East-West Direction

![Bicaz Lake and DN15 EGMS L3 2D Deformation Speed](assets/p1/p1_egms_point_map.png)

![Bicaz Lake and DN15 EGMS L3 East-West Velocity](assets/p1/p1_egms_l3_eastwest_map.png)

Notice two smart design choices in [`plot_egms_point_map`](../src/bicaz_lifeline/insar_hydro/viz.py#L182-L346):
- **Z-order sorting (`df.sort_values("_abs_vel", ascending=True)`)**: When plotting `5,361` overlapping points, plotting fast points last ensures active hotspots (`SU_HS_01`, `03`, `04`, `05`, `07`, `08`) are **never buried** under quiet pale-yellow dots.
- **Side-by-side physical check (2D Speed vs East-West):**
  - On the East shore above Bicaz Lake (**`HS_01` Hangu / Ruginești** and **`HS_03` Chirițeni**), pixels glow **deep blue** (`-8` to `-11 mm/yr` East-West) — meaning the eastern hillsides are creeping **Westward, downslope toward the reservoir**.
  - Down in the southwest valley (**Tașca / `HS_02`** near `46.90°N, 26.01°E`), pixels glow **deep red** (`+6` to `+8.8 mm/yr` East-West) — creeping **Eastward down the opposite valley wall**.
  - At **Buhalnița / Potoci (`HS_07`)**, pixels sit pale in East-West (`-1.5 mm/yr`) while sinking vertically (`-5.97 mm/yr` Vertical).

And [`_write_leaflet_map`](../src/bicaz_lifeline/insar_hydro/viz.py#L80-L179) builds a standalone interactive HTML map (`p1_egms_point_map.html`) with popups showing `pid`, `slope_id`, 2D speed, `vel_u`, `vel_e`, and `rmse` — keeping 100% of active pixels (`|v| >= 3 mm/yr`) plus strided background points so it loads smoothly in any browser.

### 8.2 How the `GO` Verdict Is Computed (`feasibility.py`)

[`evaluate_bicaz_feasibility`](../src/bicaz_lifeline/insar_hydro/feasibility.py#L11-L86) evaluates four explicit, auditable gates rather than guessing:

| Criterion | Threshold | Real Bicaz L3 Result | Status |
| :--- | :--- | :--- | :---: |
| `sufficient_scatterers` | `n_filtered >= 250` or `density >= 0.5 pts/km²` | **`5,361` pts (`6.085 pts/km²`)** | PASS |
| `temporal_continuity` | `n_epochs >= 100` and `revisit <= 18 days` | **`303` epochs (`6.0 day` median)** | PASS |
| `signal_detectability` | `>= 1` slope with `\|mean_vel\| >= 5 mm/yr` or `max_wtc >= 0.65` | **8 active hotspot clusters (`up to -8.83 mm/yr`, WTC `0.921`)** | PASS |
| `is_synthetic_demo` | Must be `False` | **`False` (Real EGMS L3 `U` + `E`)** | PASS |

Result written to `outputs/reports/p1_bicaz_feasibility_verdict.md`: **`GO` (`REAL EGMS`)**.

---

## Part 9 — Hands-On Lab: 5 Guided Experiments to Master the Code

Open a terminal at the repository root (`bicaz-lifeline/`) and try these five quick experiments using `.venv/bin/python` — nothing modifies saved code unless you want it to!

### Experiment 1 — Inspect the Fastest Real Pixel at Hangu / Ruginești (`40Y1afcYED`)
Check the raw Vertical (`U`) and East-West (`E`) measurements of the single fastest pixel inside `SU_HS_01`:
```bash
# From repository root (bicaz-lifeline/):
.venv/bin/python - <<'EOF'
import pandas as pd
from bicaz_lifeline.insar_hydro.egms import load_egms_by_product, combine_l3_vertical_east_west

bbox = (25.85, 46.88, 26.20, 47.18)
prods = load_egms_by_product("data/raw/egms", bbox_wgs84=bbox)
comb = combine_l3_vertical_east_west(prods["L3_VERTICAL"], prods["L3_EAST_WEST"])
px = comb.loc[comb["pid"] == "40Y1afcYED"].iloc[0]
print(f"Pixel {px['pid']} at ({px['lat']:.4f}N, {px['lon']:.4f}E), elev={px['height']} m")
print(f"vel_u={px['vel_u']} mm/yr, vel_e={px['vel_e']} mm/yr -> 2D speed={px['vel_2d']} mm/yr")
print(f"RMSE_U={px['rmse_u']} mm, RMSE_E={px['rmse_e']} mm, dominant={px['dominant_component']}")
EOF
```

### Experiment 2 — Watch Model C Respond to `min_segment_days`
See how changing the minimum segment length changes Model C's changepoint detection on `SU_HS_01`:
```bash
.venv/bin/python - <<'EOF'
import pandas as pd
from bicaz_lifeline.insar_hydro.egms import load_egms_by_product, combine_l3_vertical_east_west, quality_filter_egms
from bicaz_lifeline.insar_hydro.models import aggregate_by_slope_unit, fit_piecewise_seasonal_series

bbox = (25.85, 46.88, 26.20, 47.18)
prods = load_egms_by_product("data/raw/egms", bbox_wgs84=bbox)
comb = combine_l3_vertical_east_west(quality_filter_egms(prods["L3_VERTICAL"]), quality_filter_egms(prods["L3_EAST_WEST"]))
_, slope_ts = aggregate_by_slope_unit(comb)
s = slope_ts["SU_HS_01"].dropna()

for min_d in [90, 180, 365, 720]:
    res = fit_piecewise_seasonal_series(pd.DatetimeIndex(s.index), s.to_numpy(), min_segment_days=min_d)
    print(f"min_seg={min_d:3d}d -> K={res['n_changepoints']} cp={res['changepoint_date']} "
          f"pre={res['pre_vel_mm_yr']:+.2f} post={res['post_vel_mm_yr']:+.2f} bic_imp={res['bic_improvement']}")
EOF
```

### Experiment 3 — Prove Why WTC Needs Smoothing (Cauchy-Schwarz Sanity Check)
Verify numerically that without smoothing (`_smooth_wavelet`), raw $|W_X W_Y^*|^2 / (|W_X|^2 |W_Y|^2)$ collapses to `1.0` even for independent white noise:
```bash
.venv/bin/python - <<'EOF'
import numpy as np
from bicaz_lifeline.insar_hydro.models import morlet_cwt, wavelet_transform_coherence

rng = np.random.default_rng(0)
x, y = rng.normal(size=256), rng.normal(size=256)
wx, *_ = morlet_cwt(x, dt=6.0)
wy, *_ = morlet_cwt(y, dt=6.0)
unsmoothed = (np.abs(wx * np.conj(wy)) ** 2) / ((np.abs(wx) ** 2) * (np.abs(wy) ** 2))
wtc_res = wavelet_transform_coherence(x, y, dt=6.0, n_surrogates=10)
print(f"Unsmoothed noise coherence min={unsmoothed.min():.4f}, max={unsmoothed.max():.4f}")
print(f"Smoothed WTC noise median={np.median(wtc_res['wtc']):.4f}, 98th pct={wtc_res['max_wtc_coherence']:.4f}")
EOF
```

### Experiment 4 — Open the Interactive Map & Compare with OpenStreetMap Terrain
Open `outputs/maps/p1_egms_point_map.html` in Brave (`xdg-open outputs/maps/p1_egms_point_map.html`) and click on the bright red circles east of Hangu (`SU_HS_01`) and at Buhalnița (`SU_HS_07`) to see exact village roads, slopes, and individual pixel `pid`s.

### Experiment 5 — Run & Read the Test Suite
Run `pytest -v` and open [`test_insar_hydro.py`](../tests/test_insar_hydro.py) to see how every function is tested against known planted truths (`-12.0 mm/yr` velocity, injected changepoint within `±45 days`, and zero future-rainfall leakage):
```bash
.venv/bin/pytest -v
```

---

## Part 10 — Defense & Presentation Q&A Cheat Sheet

**Q1: Why did you analyze EGMS Level 3 (`U` and `E`) instead of only Level 2B (LOS)?**
> **A:** Sentinel-1 orbits near-polar, looking side-ways (East/West), and **DN15 runs NNW–SSE**. Most Bicaz slopes therefore slide predominantly **East or West** (`75` active pixels in `L3_EAST_WEST` vs `33` in `L3_VERTICAL`). L3 decomposes Ascending and Descending tracks onto an absolute, GNSS-calibrated 100 m grid in `U` and `E`, removing single-track foreshortening bias. We also support L2B LOS (`egms.py` handles both seamlessly) so adding L2B later improves spatial density to ~20 m along narrow road cuts.

**Q2: Why can't Sentinel-1 detect North-South slope movement directly?**
> **A:** Because the satellite flight path is nearly North-South ($\approx 98.2^{\circ}$ inclination) and the radar looks perpendicular to flight, $|\text{los\_north}| \approx 0.1$. Any North-South component maps almost orthogonally to the radar beam. This is a known physical limitation of polar SAR — which is why combining `U` and `E` plus Person 2's terrain aspect helps identify any N/S-facing slopes needing caution.

**Q3: On `SU_HS_01`, why is Model C's changepoint (`2025-02-16`) three months *before* the May 2025 (`183.8 mm`) rainfall peak?**
> **A:** Look closely at [`p1_dual_axis_SU_HS_01.png`](assets/p1/p1_dual_axis_SU_HS_01.png): Model C fits **piecewise-linear segments**, and winter `2024–2025` already ended its flat plateau early (wet snowmelt/rain in late winter 2025 with surface soil moisture peaking at `~0.40 m³/m³`), so the knot sits at the hinge where downward creep resumed, followed by steep sliding right through the May 2025 `183.8 mm` deluge. Remember also that `min_segment_days = 180` restricts how close a knot can be placed to the end of the dataset (`2025-11-25 - 180d ≈ 2025-05-29`).

**Q4: Why does `SU_CTRL_01` (Stable Control) still show `max_wtc_coherence = 0.807`?**
> **A:** Because Wavelet Coherence is scale-normalized (like correlation, independent of amplitude!), even a tiny `0.1 mm` seasonal thermal expansion of concrete or bridges oscillates at a `64d` or `365d` period with small random alignment to rainfall — notice its `wtc_sig_area_frac` is tiny (`0.046` vs `0.114` for `SU_HS_01` and `0.460` in strongly elastic demo slopes). That is exactly why `H_D` includes `activity_gate = disp_range / (disp_range + 4.0)`, keeping `SU_CTRL_01`'s final `H_D = 0.193` (and `H_B = 0.000`) well below real active landslides (`0.49–0.52`).

**Q5: Why do we extract a kinematic core inside large hillslope polygons instead of averaging every pixel in a 100 km² catchment?**
> **A:** Across DN15 semi-basins, >95% of L3 pixels sit on stable valley floors and towns. Averaging 10 active landslide pixels with 2,500 stable pixels would wash out `-8.8 mm/yr` into `-0.1 mm/yr`. Complete-linkage metric clustering (`1,500 m` diameter in EPSG:3035) inside polygons with `> 15` scatterers preserves localized landslide kinematics while still reporting the exact whole-polygon scatterer count (`n_egms_points`).

**Q6: How does Open-Meteo `era5_seamless` compare to official Copernicus CDS `reanalysis-era5-land`?**
> **A:** It serves the exact ECMWF ERA5-Land 9 km volumetric soil moisture layers (`0–7`, `7–28`, `28–100 cm`) blended seamlessly with ERA5 precipitation, without requiring CDS queue wait times or API tokens. And [`fetch_era5_land_cds`](../src/bicaz_lifeline/insar_hydro/era5.py#L125-L163) is already built in [`era5.py`](../src/bicaz_lifeline/insar_hydro/era5.py) if we want native NetCDFs later.

**Q7: How do InSAR hazard outputs feed into downstream road-network criticality ranking?**
> **A:** The pipeline exports `data/shared/slope_hazards.parquet` (and `.csv`, validated by [`validate_slope_hazards`](../src/bicaz_lifeline/contracts.py#L93-L105)) containing normalized `[0, 1]` hazard scores `H_A`, `H_B`, `H_C`, `H_D` keyed on string `slope_id` for every geomorphological hillslope unit (including static-prior fallback on `0`-scatterer forested slopes). Combined with `slope_edge_links.parquet` (`slope_id -> edge_id` exposure mapping) and road-network **Lifeline Isolation Index (LII)** consequences, the ranking engine directly compares Models A, B, C, and D.

**Q8: What is one real limitation of our current L3 + DEM hillslope result that we should be honest about?**
> **A:** Two things: (1) EGMS L3 Ortho is gridded at **100 m** and loses coherence over dense spruce canopies (`24/38` forested hillslope units rely on static terrain prior `H_A`), so narrow road-cut rockfalls right on the DN15 asphalt benefit from adding **L2B (20 m)** scatterers + documented historical impact locations (`Cimpoeșu, 2025`); (2) several semi-basin polygons span large valley walls, so sub-catchment kinematic core extraction is essential to avoid diluting localized creep signals.

---

### Quick Command Reference

```bash
# Run full unit & contract test suite
.venv/bin/pytest -v

# Run full corridor hazard pipeline against delineated DN15 hillslope units
.venv/bin/python -m bicaz_lifeline.insar_hydro.cli

# Refresh multi-station ERA5-Land forcing and score a custom GeoPackage
.venv/bin/python -m bicaz_lifeline.insar_hydro.cli --fetch-era5 --slope-units data/shared/slope_units.gpkg
```

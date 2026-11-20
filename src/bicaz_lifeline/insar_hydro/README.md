# Person 1 — InSAR & Hydrological Signal Processing (`insar_hydro`)

**Role**: Time-Series & DSP Lead  
**Focus**: All 1D temporal signals — Sentinel-1 EGMS displacement + ERA5-Land rainfall and soil moisture (2020–2025) around Bicaz Lake & DN15.  
**Deep-Dive Guide**: See [`docs/PERSON1_TUTORIAL.md`](../../../docs/PERSON1_TUTORIAL.md) for the full physics, math (Models B/C/D & WTC), and code walkthrough.

## Modules

- `egms.py` — Acquire, load, and quality-filter Sentinel-1 EGMS Level 2B (Line-of-Sight) and Level 3 (Vertical & East-West) displacement time series.
- `era5.py` — Retrieve ERA5-Land daily precipitation and soil-moisture records (2020–2025) and align cumulative rainfall windows to Sentinel-1 revisit timestamps.
- `models.py` — Aggregate EGMS points by `slope_id` and compute:
  - **Model B**: Mean velocity (`H_B`)
  - **Model C**: Piecewise-linear velocity change-points & seasonal regression (`H_C`)
  - **Model D**: Lagged rainfall correlation & Wavelet Transform Coherence / XWT (`H_D`)
- `viz.py` — EGMS point map, dual-axis time-series plots (displacement vs. rainfall), and WTC scalograms.

## Shared Interface Handoffs

- **Consumes**: `data/shared/slope_units.gpkg` (`slope_id` polygons + `H_A` from Person 2)
- **Produces**: `data/shared/slope_hazards.parquet` (`slope_id`, `n_egms_points`, `H_A`, `H_B`, `H_C`, `H_D`)

## Week 1 Deliverable

1. EGMS point map (`outputs/maps/`)
2. 3–5 dual-axis time-series plots: displacement vs. rainfall (`outputs/figures/`)
3. Go/no-go feasibility verdict for Bicaz (`outputs/reports/p1_bicaz_feasibility_verdict.md`)

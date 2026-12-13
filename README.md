# Bicaz Lifeline — Multi-Hazard Landslide & Road Corridor Risk (DN15)

[![CI](https://github.com/melisacedica/RealizeX3/actions/workflows/ci.yml/badge.svg)](https://github.com/melisacedica/RealizeX3/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![Code style: ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

Coupling **Sentinel-1 EGMS InSAR ground deformation**, **ERA5-Land hydro-meteorological forcing**, **Copernicus DEM geomorphology**, and **OSMnx / GHSL road-network lifeline analysis** to identify and rank landslide-critical segments along **DN15 & Bicaz Lake (Izvorul Muntelui, Romania)**.

---

## Final Deliverables

- **Research Paper**: [PDF](paper/DN15_RESEARCH_PAPER.pdf) · [Markdown](paper/DN15_RESEARCH_PAPER.md) · [Typst source](paper/DN15_RESEARCH_PAPER.typ) · [Figures & generator](paper/figures/build_figures.py)
- **Presentation & Demo**: [Slide deck (PPTX)](presentation/DN15_team_presentation_final1.pptx) · [Speaker script](presentation/DN15_team_script.md) · [2-min demo video](presentation/bicaz_lifeline_demo_2min.mp4)
- **Companion Interactive Dashboard**: [`Myserytale/rx3-rospin-apps`](https://github.com/Myserytale/rx3-rospin-apps) (runs locally via `docker compose up --build`; the ROSPIN Azure dev deployment was archived after the presentation)

---

## Architecture & Team Interfaces

Three independent workstreams meet cleanly at two versioned data contracts — **`slope_id`** and **`edge_id`** — so each lead can iterate in parallel without stepping on the others' code.

```mermaid
flowchart LR
    subgraph P2["Person 2 · Spatial GIS Lead"]
        DEM["Copernicus DEM<br/>(GLO-30)"]
        HIST["73 DN15 Impacts<br/>(Cimpoeșu, 2025)"]
        SU["Hillslope Units<br/>(slope_id) + Model A"]
        LINK["Downslope Exposure<br/>(slope_id → edge_id)"]
        DEM --> SU
        HIST --> SU
        SU --> LINK
    end

    subgraph P1["Person 1 · Time-Series & DSP Lead"]
        EGMS["Sentinel-1 EGMS<br/>L2B (LOS) & L3 (V/EW)<br/>2020–2025"]
        ERA5["ERA5-Land Daily<br/>Precip & Soil Moisture"]
        MOD["Models B, C, D<br/>Vel · Change-Points · WTC"]
        EGMS --> MOD
        ERA5 --> MOD
    end

    subgraph P3["Person 3 · Network Science Lead"]
        OSM["OSMnx / NetworkX<br/>Directed Road Graph<br/>(edge_id)"]
        POP["GHSL (GHS-POP) &<br/>Emergency Facilities"]
        LII["Closure Simulations &<br/>Lifeline Isolation Index"]
        RANK["4-Model Ranking<br/>(Models A–D) & Sensitivity"]
        OSM --> LII
        POP --> LII
        LII --> RANK
    end

    SU -- "slope_id polygons<br/>(shared/slope_units.gpkg)" --> MOD
    OSM -- "edge_id road graph<br/>(shared/road_edges.gpkg)" --> LINK
    MOD -- "Hazard scores H_A–H_D<br/>(shared/slope_hazards.parquet)" --> RANK
    LINK -- "Exposure table + uncertainty<br/>(shared/slope_edge_links.parquet)" --> RANK
```

---

## Roles & Ownership

| Role | Focus | Owned Package | Notebooks | Branch Prefix |
| :--- | :--- | :--- | :--- | :--- |
| **Person 1** — *Time-Series & DSP Lead* | 1D temporal signals: Sentinel-1 EGMS L2B/L3, ERA5-Land precip & soil moisture, Models B/C/D | [`src/bicaz_lifeline/insar_hydro/`](src/bicaz_lifeline/insar_hydro/) | [`notebooks/01_insar_hydro/`](notebooks/01_insar_hydro/) | `p1/*` |
| **Person 2** — *Spatial GIS Lead* | Static 2D/3D rasters, Copernicus GLO-30 DEM, 73 DN15 impacts (Cimpoeșu, 2025), Model A, `slope_id` delineation & downslope links | [`src/bicaz_lifeline/geomorph/`](src/bicaz_lifeline/geomorph/) | [`notebooks/02_geomorph/`](notebooks/02_geomorph/) | `p2/*` |
| **Person 3** — *Network Science Lead* | OSMnx/NetworkX directed road graph, GHSL population & emergency overlays, closure simulations, LII, Models A–D ranking | [`src/bicaz_lifeline/network/`](src/bicaz_lifeline/network/) | [`notebooks/03_network/`](notebooks/03_network/) | `p3/*` |

See [`docs/INTERFACES.md`](docs/INTERFACES.md) for the exact `slope_id` and `edge_id` file schemas and [`docs/DELIVERABLES.md`](docs/DELIVERABLES.md) for project deliverables & workstream status.

---

## Four-Model Progression

| Model | Owner | Signal / Mechanism | Output Column |
| :--- | :--- | :--- | :--- |
| **Model A** | Person 2 | Static geomorphology & regional susceptibility baseline | `H_A` |
| **Model B** | Person 1 | Mean InSAR displacement velocity per `slope_id` | `H_B` |
| **Model C** | Person 1 | Piecewise-linear velocity change-points & seasonal regression | `H_C` |
| **Model D** | Person 1 | Lagged rainfall correlation & Wavelet Transform Coherence (WTC / XWT) | `H_D` |

Final critical road link score (Person 3): **`Risk(edge_id, model) = f(H_model(slope_id), exposure_weight) × LII(edge_id)`**.

---

## Repository Layout

```text
bicaz-lifeline/
├── .github/                  # CI workflow, CODEOWNERS, PR & issue templates
├── configs/
│   └── study_area.yaml       # Bicaz Lake & DN15 AOI, CRS, time window, defaults
├── data/                     # Gitignored data lake (see data/README.md)
│   ├── raw/                  # Immutable downloads (egms/, era5/, dem/, osm/, ghsl/, inventory/)
│   ├── interim/              # Per-role working files
│   ├── processed/            # Per-role clean outputs
│   └── shared/               # Cross-team handoff artifacts (slope_id & edge_id contracts)
├── docs/
│   ├── INTERFACES.md              # Shared schema specs (slope_id, edge_id, H_A–H_D, LII)
│   ├── DELIVERABLES.md            # Project deliverables & workstream progress tracker
│   ├── TEAM_ROLES_AND_NEXT_STEPS.md # Per-role handoffs & remaining integration steps
│   ├── INSAR_HYDRO_WALKTHROUGH.md # InSAR & hydrology walkthrough, milestones & end goal
│   └── PERSON1_TUTORIAL.md        # Radar physics, hydrology & DSP masterclass
├── notebooks/
│   ├── 01_insar_hydro/       # Person 1 exploratory & plotting notebooks
│   ├── 02_geomorph/          # Person 2 GIS / terrain notebooks
│   └── 03_network/           # Person 3 graph & simulation notebooks
├── outputs/
│   ├── figures/              # Publication plots (dual-axis, WTC, sensitivity)
│   ├── maps/                 # Static/interactive maps (EGMS, terrain, network)
│   └── reports/              # Go/no-go verdict, tables, validation reports
├── paper/
│   ├── DN15_RESEARCH_PAPER.pdf  # Final 10-page compiled research manuscript
│   ├── DN15_RESEARCH_PAPER.md   # Markdown manuscript
│   ├── DN15_RESEARCH_PAPER.typ  # Typst manuscript source
│   └── figures/              # Publication figures + build_figures.py
├── presentation/
│   ├── DN15_team_presentation_final1.pptx # Final presentation slides
│   ├── DN15_team_script.md      # Five-minute team talk & demo cues
│   └── bicaz_lifeline_demo_2min.mp4       # Two-minute workflow demo video
├── src/bicaz_lifeline/
│   ├── config.py             # Paths & YAML config loader
│   ├── contracts.py          # Shared interface schemas & lightweight validators
│   ├── insar_hydro/          # Person 1 — InSAR & Hydrological DSP
│   ├── geomorph/             # Person 2 — Geomorphology, Terrain & Validation
│   └── network/              # Person 3 — Road Network Topology & Population Exposure
├── tests/                    # Contract & unit tests
├── CONTRIBUTING.md           # Branch workflow & interface change protocol
├── Makefile                  # Common dev/install/lint/test commands
└── pyproject.toml            # Packaging + role-specific optional dependency groups
```

---

## Quickstart

Each person can install only their own optional dependency group (or `[all]` for the full stack):

```bash
# 1. Clone & configure credentials (never commit .env)
cp .env.example .env

# 2. Install using uv (recommended) or pip
uv venv && source .venv/bin/activate

# Pick your role extra: insar | gis | network | all
uv pip install -e ".[insar,dev]"     # Person 1
# uv pip install -e ".[gis,dev]"     # Person 2
# uv pip install -e ".[network,dev]" # Person 3
# uv pip install -e ".[all,dev]"     # Full stack

# 3. Verify shared contracts & config
pytest
```

---

## Workstream Status & Deliverables

- [x] **Person 1 (InSAR & Hydrology)**: Hybrid Sentinel-1 EGMS L3 2D (`20,925` scatterers) + 49-archive L2B ~20 m LOS (`889,217` QA corridor scatterers) + 6-station ERA5-Land forcing, 38-unit `EPSG:3844` spatial join (`19` InSAR-observed, `19` prior fallback), Models B–D, exploratory Cimpoeșu (2025) comparison (withheld from formal predictive ROC-AUC claims per [paper §5.4](paper/DN15_RESEARCH_PAPER.md#54-why-historical-records-were-withheld-from-predictive-validation) and [`docs/NETWORK_RANKING_REVIEW.md`](docs/NETWORK_RANKING_REVIEW.md)), contract-validated [`data/shared/slope_hazards.parquet`](data/shared/slope_hazards.parquet), report ([`outputs/reports/p1_insar_hazard_report.md`](outputs/reports/p1_insar_hazard_report.md)), paper sections ([`docs/P1_PAPER_SECTIONS.md`](docs/P1_PAPER_SECTIONS.md)), and executed notebook ([`notebooks/01_insar_hydro/01_insar_hydro_analysis.ipynb`](notebooks/01_insar_hydro/01_insar_hydro_analysis.ipynb)).
- [x] **Person 2 (Geomorphology & GIS)**: GLO-30 DEM derivatives, 38 hillslope units (`data/shared/slope_units.gpkg`), crosswalk (`data/shared/slope_edge_links.parquet`), and 73 georeferenced Cimpoeșu (2025) historical DN15 impacts (`cimpoesu_2025_points.csv`, `matched_historical_impacts.csv`) completed; open future work: primary field audit of physical exposure (`direct`/`probable`/`indirect_or_uncertain`) and non-synthetic impact coordinates.
- [x] **Person 3 (Road Network & LII)**: OSMnx road graph (`data/shared/road_edges.gpkg`), GHSL 2020 population allocation, 255-edge `dn15_full` closure sweep ([`docs/NETWORK_DN15_FULL_RESULTS.md`](docs/NETWORK_DN15_FULL_RESULTS.md)), official `Models A–D` rankings ([`data/shared/lii_rankings.parquet`](data/shared/lii_rankings.parquet), [`docs/NETWORK_MODEL_RANKINGS.md`](docs/NETWORK_MODEL_RANKINGS.md)), and comparative figure (`outputs/figures/p3_models_abcd_road_comparison.png`) completed; [`data/shared/lii_rankings.manifest.json`](data/shared/lii_rankings.manifest.json) is intentionally preserved as-audited (all 6 assessed slopes have byte-identical scores across both revisions), and the final paper & slides are archived in [`paper/`](paper/) and [`presentation/`](presentation/).

Track full deliverables in [`docs/DELIVERABLES.md`](docs/DELIVERABLES.md) and per-role next steps in [`docs/TEAM_ROLES_AND_NEXT_STEPS.md`](docs/TEAM_ROLES_AND_NEXT_STEPS.md).

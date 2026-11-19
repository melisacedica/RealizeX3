# Person 3 — Road Network Topology & Population Exposure (`network`)

**Role**: Network Science Lead  
**Focus**: Directed road graphs (`edge_id`), population & emergency overlays, closure simulations, Lifeline Isolation Index (LII), and four-model comparative ranking (Models A–D).

> **Breathing room**: This package is your workspace — feel free to structure graph builders, simulation engines, and evaluation scripts however you see fit. Only the shared handoff files in `data/shared/` need to follow [`docs/INTERFACES.md`](../../../docs/INTERFACES.md).

## Core Responsibilities

1. **Road Graph Construction (`graph.py`)**: Build a directed, travel-time-weighted road graph in OSMnx/NetworkX extending beyond the Bicaz Lake catchment to capture realistic detour routes.
2. **Population & Facility Exposure (`population.py`)**: Map settlements, emergency facilities, and GHSL (`GHS-POP`) population grids onto the road network.
3. **Closure Simulations & LII (`simulation.py`)**: Run single-link and spatially correlated multi-link DN15 closure simulations to compute disconnected settlements, isolated population, travel-time delays, and the Lifeline Isolation Index (LII).
4. **Comparative Model Evaluation (`evaluation.py`)**: Multiply slope hazard scores (`H_A`–`H_D`) by LII across exposure links to rank critical road links and run sensitivity analysis.

## Shared Interface Handoffs

- **Produces**:
  - `data/shared/road_edges.gpkg` (`edge_id` directed road segments for Person 2)
  - `data/shared/lii_rankings.parquet` (final LII + Models A–D criticality rankings)
- **Consumes**:
  - `data/shared/slope_hazards.parquet` (`H_A`–`H_D` per `slope_id` from Person 1)
  - `data/shared/slope_edge_links.parquet` (`slope_id` → `edge_id` + uncertainty from Person 2)

## Week 1 Deliverable

1. Working NetworkX road graph & exported `edge_id` layer (`data/shared/road_edges.gpkg`)
2. Population-weighted network map (`outputs/maps/`)
3. Preliminary DN15 road-closure simulation (`outputs/reports/`)

# Person 2 — Geomorphology, Terrain & Historical Validation (`geomorph`)

**Role**: Spatial GIS Lead  
**Focus**: All static 2D/3D rasters, hillslope polygons (`slope_id`), and historical landslide records around Bicaz Lake & DN15.

> **Breathing room**: This package is your workspace — reorganize modules, add scripts, or run parts of the workflow in QGIS / GRASS / Whitebox / Python as you prefer. Only the shared handoff files in `data/shared/` need to follow [`docs/INTERFACES.md`](../../../docs/INTERFACES.md).

## Core Responsibilities

1. **Terrain Derivatives (`dem.py`)**: Process 30m Copernicus DEM (GLO-30) to derive slope steepness, aspect, curvature, and terrain geometry.
2. **Historical Validation & Model A (`inventory.py`)**: Extract and georeference the 73 documented DN15 impact points (Cimpoeșu, 2025), historical landslide inventories, and regional susceptibility baselines (`H_A`).
3. **Hillslope Units & Exposure Mapping (`slope_units.py`)**: Delineate hillslope units (`slope_id`) and map downslope exposure links to road segments (`edge_id`) with explicit uncertainty categories (`direct`, `probable`, `indirect_or_uncertain`).

## Shared Interface Handoffs

- **Consumes**: `data/shared/road_edges.gpkg` (`edge_id` road network from Person 3)
- **Produces**:
  - `data/shared/slope_units.gpkg` (`slope_id` polygons + `H_A` for Person 1)
  - `data/shared/slope_edge_links.parquet` (`slope_id` → `edge_id` + uncertainty categories for Person 3)

## Week 1 Deliverable

1. Terrain and landslide overview map (`outputs/maps/`)
2. GeoPackage of candidate slope polygons (`slope_id`) and historical impact points (`data/shared/slope_units.gpkg`)
3. Validation dataset table (`outputs/reports/`)

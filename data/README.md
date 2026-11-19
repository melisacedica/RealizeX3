# Data Directory Guide

> **Note**: Everything inside `data/` (except this README and `.gitkeep` files) is **gitignored** so large rasters, NetCDFs, and CSVs stay out of Git history.

## Folder Conventions

| Folder | Purpose | Typical Contents |
| :--- | :--- | :--- |
| `data/raw/egms/` | Person 1 immutable downloads | Sentinel-1 EGMS L2B (LOS) & L3 (V/EW) CSV/GeoPackage tiles |
| `data/raw/era5/` | Person 1 immutable downloads | ERA5-Land daily precipitation & soil moisture NetCDF/GRIB |
| `data/raw/dem/` | Person 2 immutable downloads | Copernicus DEM GLO-30 GeoTIFF tiles |
| `data/raw/inventory/` | Person 2 immutable downloads | Cimpoeșu (2025) 73 DN15 impact records, susceptibility layers |
| `data/raw/osm/` | Person 3 immutable downloads | Cached OSMnx `.graphml` / `.gpkg` extracts |
| `data/raw/ghsl/` | Person 3 immutable downloads | GHSL GHS-POP population rasters & emergency facility tables |
| `data/interim/` | Per-role scratch / intermediate products | Quality-filtered tables, clipped rasters, intermediate graphs |
| `data/processed/` | Per-role clean outputs | Model B/C/D diagnostics, DEM derivatives, simulation sweeps |
| `data/shared/` | **Cross-team handoff zone** | `slope_units.gpkg`, `slope_hazards.parquet`, `road_edges.gpkg`, `slope_edge_links.parquet`, `lii_rankings.parquet` |

See [`docs/INTERFACES.md`](../docs/INTERFACES.md) for the exact schemas expected in `data/shared/`.

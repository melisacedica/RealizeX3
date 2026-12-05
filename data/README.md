# Data Directory Guide

> **Note**: Data is **gitignored by default**. Selected Person 3 computed results and their manifests are explicitly included in version control. Raw inputs, caches, virtual environments, and archived runs remain excluded.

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

The generated Person 2 shared slope units and geometric exposure links are now
available under `shared/`, together with `slope_handoff.manifest.json`. Their
checksums, contract alignment and reproduction are documented in
[the shared slope handoff](../docs/SLOPE_SHARED_HANDOFF.md).

Person 3 commands and snapshot/export instructions are in the
[`network` README](../src/bicaz_lifeline/network/README.md). The canonical saved road
graph is `raw/osm/bicaz_roads.graphml`. `python -m bicaz_lifeline.network export-edges`
creates `shared/road_edges.gpkg` and its checksum manifest; distribute both together.
The tiny, versioned pilot point tables live in `src/bicaz_lifeline/network/pilot/`.

Person 3 scenario sweeps live in `processed/p3_network/scenarios/`; population
allocations will live in `processed/p3_network/population/`. See
[`docs/NETWORK_ANALYSIS.md`](../docs/NETWORK_ANALYSIS.md) for source manifests,
missing-input behavior and the population/LII/model-ranking commands.

The full physical-link follow-up is under `processed/p3_network/dn15_full/`;
see [its results and reproduction commands](../docs/NETWORK_DN15_FULL_RESULTS.md).
Selected summaries, cases and manifests are tracked. The larger per-origin CSV
remains ignored and can be regenerated from the frozen input snapshot.

The provisional slope adapter writes `processed/p3_network/slope_integration/`.
Its compact normalized crosswalk, consequence join, coverage tables and manifests
are allowlisted; the duplicate polygon audit GeoPackage remains ignored. See
[slope integration methods and results](../docs/NETWORK_SLOPE_INTEGRATION.md).
It preserves Person 2's source inputs and does not publish shared model rankings.

The subsequent Models A–D ranking is available as `shared/lii_rankings.parquet`
with a source manifest. Diagnostics and audited physical-link summaries live
under `processed/p3_network/evaluation/`; these compact outputs are allowlisted.
See [computed model-ranking results](../docs/NETWORK_MODEL_RANKINGS.md).

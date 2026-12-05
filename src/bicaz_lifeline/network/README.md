# Person 3 — Road Network & Accessibility

The ROSPIN prototype now runs through this package. It builds or loads a directed,
travel-time-weighted OSMnx graph, simulates a physical DN15 link closure, compares
settlement-to-hospital accessibility, and exports the shared directed road-edge layer.
The original scripts remain compatibility entry points into the same implementation.

## Install and run

From the repository root, in an activated Python environment:

```bash
python -m pip install -e ".[network,dev]"
python -m bicaz_lifeline.network --help
```

Fresh download mode uses the extended `spatial.network_bbox_wgs84` in
[`configs/study_area.yaml`](../../../configs/study_area.yaml), in OSMnx 2 order
`[west, south, east, north]`. It requires internet access:

```bash
MPLBACKEND=Agg python -m bicaz_lifeline.network graph
```

The graph is saved to `data/raw/osm/bicaz_roads.graphml`. Downloading over an existing
graph requires `--overwrite`; use `--graph-output PATH` to keep another snapshot.
`--config PATH` selects another study-area YAML. `--radius-km 30` instead selects
the old pilot area around `(47.02, 26.02)`; it does not use the configured bbox.
The existing pilot graph has a smaller extent than the configured regional network.

Reuse a saved graph completely offline:

```bash
MPLBACKEND=Agg python -m bicaz_lifeline.network graph \
  --load-graph data/raw/osm/bicaz_roads.graphml
MPLBACKEND=Agg python -m bicaz_lifeline.network accessibility
python -m bicaz_lifeline.network export-edges
```

In this migrated workspace the saved ROSPIN graph was copied byte-for-byte to the
canonical raw path; its original file and cache were retained. On another checkout,
obtain that snapshot separately or download a new graph. Data and generated artifacts
are gitignored by default; selected Person 3 computed results and their manifests
are explicitly included in version control. Raw inputs, caches, environments and
archived runs remain excluded. The pilot closure key is specific to the original snapshot; use
`--closure-edge U V KEY` after inspecting a different graph.

## Outputs and inputs

| Workflow | Default artifacts |
|---|---|
| `graph` | GraphML under `data/raw/osm/`; maps under `outputs/maps/p3_network/`; `outputs/reports/p3_preliminary_closure_sim.csv` |
| `accessibility` | CSV tables, snap audits, keyed route GeoJSON and `run.json` under `data/processed/p3_network/accessibility/`; `outputs/maps/p3_accessibility.png`; `outputs/reports/p3_accessibility_summary.csv` |
| `export-edges` | `data/shared/road_edges.gpkg`, layer `road_edges`, and `road_edges.manifest.json` |

`--output DIRECTORY` on `graph` or `accessibility` puts their analysis outputs
together in that directory. `--load-graph` never rewrites the source GraphML.
On `export-edges`, `--output PATH` selects a GeoPackage filename.
`BICAZ_DATA_DIR` changes the data root through the existing `ProjectPaths` interface.

The small, versioned `pilot/settlements.csv` and `pilot/facilities.csv` retain the
five origins, two hospital proxies and their source/qualification metadata.
Override them with `--settlements PATH` and `--facilities PATH`. Each CSV needs
`id,name,lat,lon`; IDs must be nonempty and unique within each file. Coordinates
are WGS84 decimal degrees. Extra metadata survives in the snap audits. Points
outside the graph node envelope or beyond `--max-snap-m` (default 1000 m) fail for
review. These are representative settlement points, not population catchments.

## Shared edge handoff

The export follows [`docs/INTERFACES.md`](../../../docs/INTERFACES.md), without
changing the shared schema. It provides `edge_id`, `u`, `v`, `length_m`,
`travel_time_s`, `geometry`, and the recommended `road_ref`. Additional `key`
and JSON-encoded `osmid` columns support auditing. Missing edge geometries are
constructed from endpoint coordinates by OSMnx. All geometries must be valid
LineStrings, all IDs unique, and lengths/travel times finite and nonnegative.
CRS defaults to the graph's CRS; `--crs EPSG:32635` reprojects the handoff.

`edge_id = "{u}_{v}_{key}"` identifies a **directed** edge, including its parallel
edge key. Reverse directions receive different IDs. CSV closure results and route
GeoJSON use the same identifiers. A physical closure can remove several directed
IDs: matching endpoint pairs and complete OSM way-ID sets in both directions.
Unrelated parallel roads remain open. This is not a landslide-footprint model.

The manifest records the source graph SHA-256, node/edge counts, CRS and package
versions. IDs are stable across reruns and reprojection of a frozen snapshot;
new downloads or topology changes can change them. Give Person 2 the GeoPackage
and manifest together and retain that source GraphML. Exposure tables must refer
to this same snapshot. The exporter refuses existing handoffs unless `--overwrite`
is explicit; coordinate replacement with consumers before remapping exposures.

## Analysis behavior and limits

Stage 1 still closes the middle exact-DN15 edge on the Hangu–Bicaz fastest route.
The accessibility pilot still uses closure `(384754361, 384754401, 0)` by default.
Origins and destinations stay fixed across scenarios. Pair tables report reachability
and travel times separately; unreachable trips have empty travel times and delays.
Settlement summaries choose the fastest available hospital in each scenario, with
ties broken by facility ID. They can therefore show smaller delays than a trip to
the original hospital. The map uses that same deterministic facility selection.

Travel times are OSM speed estimates. Hospital points are provisional access proxies;
exact vehicle entrances and service eligibility need review. A missing route means
unreachable within this graph. Envelope margins only screen boundary proximity;
larger-extent tests and road-passability review remain necessary. The retained
[`docs/NETWORK_PILOT.md`](../../../docs/NETWORK_PILOT.md) documents the original
observations and source limitations.

## Implementation and verification

The next analysis stage is available through `population`, `scenarios`, `sweep`,
`rank`, `case-maps` and `integrate-slopes`.
See [`docs/NETWORK_ANALYSIS.md`](../../../docs/NETWORK_ANALYSIS.md)
for the LII definition, population allocation, exposure assumptions and commands.
Run the current unweighted pilot without external population or hazard inputs:

```bash
MPLBACKEND=Agg python -m bicaz_lifeline.network scenarios
MPLBACKEND=Agg python -m bicaz_lifeline.network sweep
```

| Module | Responsibility |
|---|---|
| `graph.py` | Graph download/load, routing-weight validation, stable IDs, GeoPackage export |
| `population.py` | Point snapping and native population-cell allocation with exclusion audits |
| `simulation.py` | Physical-link closures, reachability, pair routes and service summaries |
| `scenarios.py`, `consequences.py` | Correlated footprints, multi-scenario sweeps and LII sensitivity |
| `workflows.py`, `viz.py`, `cli.py` | File outputs, maps and command-line entry points |
| `assessment.py`, `evaluation.py`, `analysis.py` | Case reviews, validated team joins, model rankings and analysis commands |
| `slope_integration.py` | Provisional P2 crosswalk adaptation, source evidence and consequence coverage |

```bash
pytest
ruff check src tests
# The network regression suite also runs with the standard library test runner:
MPLBACKEND=Agg python -m unittest discover -s tests -p 'test_network*.py' -v
```

The network tests block socket connections and use synthetic directed multigraphs.
They cover keyed/reverse closures, unrelated parallel roads, missing routes,
facility switching/ties, snapping checks, shared route IDs, GraphML/GeoPackage
round trips, reprojection, source preservation and offline command outputs.
CI installs the network extra to run them alongside the existing tests.

## Computed population results

The local GHSL 2020 tile has now been processed: approximately 23,208 estimated
residents were assigned to 961 road-node origins, with approximately 1,198 excluded
beyond the 1 km snap threshold. The population map and all ten scenarios' LII and
30/60/120 minute cap sensitivities have been computed. See
[`docs/NETWORK_POPULATION_RESULTS.md`](../../../docs/NETWORK_POPULATION_RESULTS.md)
and `outputs/reports/p3_preliminary_closure_sim.md` for the results and limitations.
The earlier unweighted run is retained under `data/processed/p3_network/scenarios_unweighted/`.

The follow-up [complete DN15 assessment](../../../docs/NETWORK_DN15_FULL_RESULTS.md)
covers all 131 eligible physical DN15 links in the study bbox on the frozen graph.
It includes a consequence-only ordering and three detailed before/after case maps.
Use `scenarios --all-links --single-only`, `sweep`, then `case-maps` as documented
there; the original five-link/footprint pilot remains a separate result set.

## Remaining data and validation work

The [slope integration](../../../docs/NETWORK_SLOPE_INTEGRATION.md) is computed:
514 pairs connect six slope units to all 255 assessed directed edges. Source
confidence and mixed hazard weights remain available for auditing; adapted links
use a geometry-only proxy and await physical exposure review. The command needs
no Person 1 scores and does not change shared handoffs or compute risk rankings.

- Review provisional exposures and the computed Models A–D rankings.
- Review the proposed LII/exposure assumptions and compare them with historical evidence.
- Validate larger graph extents, road passability, facility entrances and realistic footprints.

The Week 1 graph, population-map and initial closure/LII artifacts are available
for the saved pilot extent. The [computed Models A–D rankings](
../../../docs/NETWORK_MODEL_RANKINGS.md) now cover all 255 assessed directed edges,
with a companion summary for 131 physical links. Exposure-method review and
independent validation remain pending.

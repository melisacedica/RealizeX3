# Road-network Stage 1 prototype

> The implementation now lives in [`bicaz_lifeline.network`](../../README.md).
> These scripts delegate to the package and retain the original command options
> and relative graph/output locations. The saved graph, cache and previous outputs
> remain local historical artifacts. New development belongs in the package.
> Both entry points now use the versioned `network/pilot/` point CSVs by default;
> explicit `--settlements` and `--facilities` paths still override them.

This starter project implements the first feasibility milestone for **Person 3** of the Bicaz Lake / DN15 landslide road-isolation research project.

## Setup (Linux)

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## Run

```bash
python stage1_network.py
```

The download mode uses OpenStreetMap/Overpass with OSMnx caching enabled. Use a separate output directory for another download if you want to keep the existing GraphML.

### Run the Hangu–Bicaz pilot from the saved graph

```bash
MPLBACKEND=Agg .venv/bin/python stage1_network.py \
  --load-graph outputs/bicaz_roads.graphml \
  --output outputs/hangu_bicaz
```

Load mode uses the travel times stored in the unprojected Stage 1 GraphML and makes no Overpass or Nominatim requests. It prints the input coordinates, snapped OSM node IDs and coordinates, distances to those nodes, and incident road names. Both routing scenarios use those same nodes.

Default points are given in latitude, longitude order:

- Hangu: `47.044722 26.061389`, converted from the coordinates in the [Hangu commune development strategy](https://www.comunahangu.ro/dezbateri_publice/sdl_comuna_hangu.pdf).
- Bicaz: `46.911200 26.090300`, the rounded coordinates of the [OSM town point](https://www.openstreetmap.org/node/128659143).

Override either point with `--origin LAT LON` or `--destination LAT LON`. Travel times start and end at the snapped road nodes.

For a quicker graph-only check, skip the town-to-town closure test:

```bash
python stage1_network.py --radius-km 20 --skip-simulation
```

To expand the download for more realistic detours:

```bash
python stage1_network.py --radius-km 60
```

**Important:** This is a bounding-box-like area around an approximate lake centre, not a verified study-area boundary. Increasing radius may cause larger Overpass downloads.

## Outputs

The paths below use the default output directory. With `--output outputs/hangu_bicaz`, the maps and CSV go there. The GraphML is written only in download mode.

- `outputs/bicaz_roads.graphml`: directed, travel-time-weighted OSM road network.
- `outputs/network_overview.png`: map of the network.
- `outputs/baseline_route.png`: shortest-time Hangu–Bicaz route, if available.
- `outputs/closure_prototype.csv`: one illustrative DN15 closure, with input coordinates, snapped node IDs, removed directed edge keys, and travel-time results.

## Scientific limitations

- The scenario selects the middle exact-DN15 link on the shortest-time route. It removes keyed edges between that link’s endpoints with matching OSM way IDs, in both directions where present. The selected link is illustrative and has no assigned landslide footprint.
- A missing path after closure may reflect a graph boundary that cuts off long detours. Compare multiple graph extents before treating it as isolation.
- OSMnx travel times are based on OSM speed tags and inferred defaults; they are **not measured journey times**. Road speeds need review in mountainous terrain.
- The demo compares only two settlements. Population-weighted, service-specific accessibility analysis comes later.
- LII (Lifeline Isolation Index) has not yet been defined. First compute separate indicators: disconnected residents, added travel time, and essential-service accessibility.
- Model A–D rankings require the slope-to-road exposure mapping from Person 2 and hazard scores from Person 1.

## Suggested next milestones

1. Inspect the network map and validate whether important detour roads are present.
2. Choose documented or plausible DN15 closure corridors and remove all graph edges crossing each corridor, in both directions.
3. Create settlement origins and essential-service destinations; compute baseline and post-closure reachability.
4. Attach GHSL population estimates to settlement origins or catchments, carefully avoiding double counting.
5. Integrate Person 2's `edge_id` to `slope_id` mapping, then Persons 1–2's model scores.

## Settlement-to-service pilot

Run from the project root using the installed environment.

```bash
MPLBACKEND=Agg .venv/bin/python stage2_accessibility.py
```

This loads `outputs/bicaz_roads.graphml` and uses the versioned coordinates in `network/pilot/settlements.csv` and `network/pilot/facilities.csv`. Routing runs offline. Each input needs `id,name,lat,lon`, with unique IDs within each file. Additional source and service metadata are retained in the snap outputs. Coordinates use decimal degrees in WGS84. Points outside the graph node envelope or farther than `--max-snap-m` (default 1000 metres) from their nearest road node stop the run for review.

Options include `--graph PATH`, `--settlements PATH`, `--facilities PATH`, `--closure-edge U V KEY`, `--max-snap-m METRES`, and `--output DIRECTORY`. The default closure is the same Stage 1 DN15 link `(384754361, 384754401, 0)`. Matching OSM way IDs identify its parallel and reverse edges. Both scripts share this selection logic.

Files in `outputs/accessibility/` include the following.

- `settlement_facility.csv` contains every settlement–facility pair with baseline and closure reachability, estimated minutes, added minutes, route road references, and approximate distance to the graph node envelope.
- `settlement_summary.csv` contains the fastest reachable pilot hospital in each scenario, its estimated travel time, the change in best available travel time, and reachable hospital counts. Facility ties use the facility ID. Unreachable journeys have empty travel times and delays.
- `settlement_snaps.csv` and `facility_snaps.csv` retain input metadata and record snapped nodes, coordinates, distances, and incident roads.
- `accessibility.png` compares fastest hospital routes before and after closure.
- `routes.geojson` contains all reachable pair routes in both scenarios as ordered keyed edge features for GIS inspection. Coordinates use longitude, latitude order.
- `run.json` records the graph checksum, graph size and bounds, closure keys and OSM ways, and package versions.
- `pilot_notes.md` documents this initial run, source qualifications, and remaining verification.

The hospital points are provisional access proxies. Their coordinate and service sources are recorded separately. The Bicaz directory pin has an older street number than the official hospital address. The Târgu Neamț point represents an administrative building on the hospital campus. Both vehicle entrances need confirmation. The pilot treats the two hospitals as eligible destinations within one service category. Specialist suitability, capacity, opening arrangements, and ambulance response operations require further data.

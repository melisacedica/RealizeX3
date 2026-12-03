# Person 3 — Population-weighted preliminary closure results

This records the original five-link/five-footprint pilot. The subsequent
[complete DN15 assessment](NETWORK_DN15_FULL_RESULTS.md) covers all 131 eligible
physical links and includes detailed case maps; the pilot results below are retained.

The road graph, shared edge layer, population-weighted map and initial closure/LII
outputs have now been computed using the local GHSL 2020 raster. Models A–D risk
rankings remain pending the team's slope hazards and slope-to-edge exposure tables.

## Population allocation

| Measure | Result |
|---|---:|
| Estimated population in study bbox | 24,405.96 |
| Assigned population | 23,207.74 (95.09%) |
| Excluded beyond 1,000 m snap threshold | 1,198.22 |
| Excluded outside graph envelope | 0.00 |
| Positive raster cells considered | 6,375 |
| Assigned positive cells | 5,766 |
| Road-node origins | 961 |
| NoData cells in the study bbox | 0 |

Source: `GHS_POP_E2020_GLOBE_R2023A_54009_100_V1_0_R4_C21.tif`, 2020 epoch, native
100 m cells in ESRI:54009. Values are estimated people per cell,
so fractional totals are retained. Each accepted cell is counted once. The study
bbox is `[25.85, 46.88, 26.20, 47.18]` in WGS84. Excluded residents are not assigned
closure consequences; the results represent the allocated population only.

## Closure and LII results

The saved graph has 5,993 nodes and 13,422 directed
edges. The five individual physical-link scenarios and five 250 m footprint
scenarios use fixed population origins and two eligible hospital access proxies:
Bicaz and Târgu Neamț. All assigned population has baseline access in this graph.

The proposed LII uses a 60 minute cap:

```text
LII = (newly isolated population
       + sum(still-served population * min(added_minutes / delay_cap_minutes, 1)))
      / baseline-served population
```

| Scenario | Closed directed edges | Newly service-isolated residents | Mean added minutes, still served | LII |
|---|---:|---:|---:|---:|
| `single_2262498377_2550938274_0` | 2 | 0.00 | 5.46 | 0.090993 |
| `cluster_2262498377_2550938274_0` | 2 | 0.00 | 5.46 | 0.090993 |
| `single_3605999169_3606000411_0` | 2 | 0.00 | 0.23 | 0.003772 |
| `cluster_3605999169_3606000411_0` | 28 | 176.04 | 41.08 | 0.625886 |
| `single_384754292_384754300_0` | 2 | 0.00 | 5.04 | 0.083949 |
| `cluster_384754292_384754300_0` | 18 | 73.99 | 5.00 | 0.086194 |
| `single_13392715153_8658807949_0` | 2 | 0.00 | 4.16 | 0.069406 |
| `cluster_13392715153_8658807949_0` | 14 | 59.44 | 4.14 | 0.071384 |
| `single_282320568_282320566_0` | 1 | 0.00 | 0.00 | 0.000000 |
| `cluster_282320568_282320566_0` | 29 | 71.75 | 2.27 | 0.040797 |

The mean added time is population-weighted over origins that remain served.
Newly isolated residents have no finite detour time and are counted separately.
"Isolated" here means no route to either eligible hospital inside the modeled
graph, not necessarily disconnection from every other settlement or road.

The strongest assessed scenario is `cluster_3605999169_3606000411_0`: approximately
176 estimated residents lose modeled hospital access and
still-served residents incur a mean delay of 41.08 minutes.
This ranking describes this set of hypothetical scenarios, not landslide risk.

Its LII sensitivity to the delay cap is:

| Delay cap, minutes | LII |
|---:|---:|
| 30 | 0.756662 |
| 60 | 0.625886 |
| 120 | 0.347332 |

None of the five individual physical-link scenarios newly isolates allocated
residents from both hospital proxies, although several increase travel time.
Population-origin results can show access loss absent from the earlier five-point
settlement pilot because the population analysis covers many more origins.

## Artifacts and handoff

- `data/shared/road_edges.gpkg` and `road_edges.manifest.json`: Person 2 edge handoff.
- `outputs/maps/p3_network_population_map.png`: population-weighted network map.
- `outputs/maps/p3_closure_scenarios.png`: hypothetical closure-location map.
- `data/processed/p3_network/population/population_origins.csv` and `run.json`:
  allocation table and exclusion/provenance audit.
- `data/processed/p3_network/scenarios/scenario_metrics.csv`: the table above.
- `data/processed/p3_network/scenarios/edge_metrics.csv`: single-link LII for later joins.
- `data/processed/p3_network/scenarios/lii_sensitivity.csv`: all 30/60/120 minute results.
- `data/processed/p3_network/scenarios/origin_impacts.csv`: per-origin consequences.
- `outputs/reports/p3_lii_scenarios.csv`: report-directory copy of scenario metrics.

The original town-to-town preliminary CSV and five-settlement hospital pilot are
retained. The earlier unweighted scenario run is preserved under
`data/processed/p3_network/scenarios_unweighted/`.
Generated data, maps and reports are gitignored by default. Selected Person 3
computed results and their manifests are explicitly included in version control.
Raw inputs, caches, virtual environments and archived runs remain excluded.

## Reproduce

From the repository root, using the installed network environment:

```bash
MPLBACKEND=Agg .venv/bin/python -m bicaz_lifeline.network population \
  --raster data/raw/ghsl/GHS_POP_E2020_GLOBE_R2023A_54009_100_V1_0_R4_C21.tif \
  --epoch 2020
MPLBACKEND=Agg .venv/bin/python -m bicaz_lifeline.network scenarios
MPLBACKEND=Agg .venv/bin/python -m bicaz_lifeline.network sweep \
  --population-origins data/processed/p3_network/population/population_origins.csv
```

Frozen source checksums:

- Graph SHA-256: `2229e39c986d50f75761cfe6e72efed7b6e2551aea196c31f324ef27c9f61eae`.
- Raster SHA-256: `2711cd38ec2f9a8e880c6bcf6ad6cea1ec77ec80f40dbc81264319757093ce48`.
- Scenario specification SHA-256: `98b6a1b9f7da5a45409b6e6e666571468007b97e6587e69f7c6ecd8b967fbade`.

## Interpretation and remaining work

These are preliminary hypothetical closure estimates using OSM travel times and
two provisional hospital access points. The LII formula and cap are documented
analysis choices. Larger graph extents, omitted/seasonally impassable detours,
nearest-node assignments (including possible cross-lake snaps), service entrances
and realistic landslide footprints still need validation. Counts beyond the snap
threshold are excluded rather than silently treated as served or isolated.

The shared `lii_rankings.parquet` is not generated until real `slope_hazards.parquet`
and `slope_edge_links.parquet` are provided. No placeholder hazard scores are used.
The current full test run passes 39 tests (plus 26 subtests), including the previously
skipped raster and Parquet integration cases. `ruff check src tests` also passes.

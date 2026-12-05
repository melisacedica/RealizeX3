# Person 3 analysis methods and reproducible commands

The local GHSL 2020 tile has now been processed and the population-weighted sweep
has run. See [population results](NETWORK_POPULATION_RESULTS.md) for the actual
outputs, exclusions and initial LII metrics. The unweighted workflow below remains
available; the previous unweighted output is archived under `scenarios_unweighted/`.

The [complete DN15 follow-up](NETWORK_DN15_FULL_RESULTS.md) evaluates all 131
eligible physical links using `scenarios --all-links --single-only` and the same
frozen graph/population. It adds source-checked `case-maps` outputs without
overwriting the original pilot assessment.

The network package implements population allocation, physical-link and footprint
closures, an initial LII definition, and Models A–D ranking. The population and team
inputs may be supplied later. Their absence never creates invented population,
hazard scores or final shared rankings. Synthetic inputs exist only inside tests.

## Current pilot without external inputs

From the repository root after installing `.[network,dev]`:

```bash
MPLBACKEND=Agg python -m bicaz_lifeline.network scenarios
MPLBACKEND=Agg python -m bicaz_lifeline.network sweep
```

The first command samples five DN15 physical links south-to-north inside the
configured study bbox and creates a 250 m circular footprint around each midpoint.
Each footprint removes every intersecting simplified road edge, including other
road references, with matching physical reverse/parallel representations expanded.
An intersecting simplified edge is removed in full. A footprint can affect just
one physical link; larger footprints can affect several. These are hypothetical
geometries, not observed landslides or probabilities of correlated failure.
Use `--max-links`, `--radius-m` and `--config` to change the experiment.

`data/processed/p3_network/scenarios.json` records the graph checksum and exact
directed IDs. `outputs/maps/p3_closure_scenarios.png` shows the selected roads.
The sweep checks that checksum before routing, reuses fixed origin/facility nodes
and writes the following under `data/processed/p3_network/scenarios/`:

| File | Content |
|---|---|
| `scenario_metrics.csv` | Reachability, delays, population totals and LII when available |
| `origin_impacts.csv` | Baseline and post-closure best-service times for each origin |
| `edge_metrics.csv` | Single physical-link consequences expanded to their directed IDs |
| `lii_sensitivity.csv` | Consequences under 30, 60 and 120 minute delay caps |
| `run.json` | Source and output checksums, index definition and data availability |

The default origins are the five versioned pilot settlement points. Without a
population input, `population_basis` is `not_available`, LII and population totals
are empty, and `mean_delay_min_unweighted` is the mean delay across still-served
pilot points. It is not a population-weighted community estimate. The population
weighted `mean_delay_min` remains empty. The `rank` command rejects this run.

The 21 November 2026 run on the retained graph produced ten scenarios. All five
pilot points retained access to at least one of the two hospital proxies in each
scenario. This is a routing result inside this graph; it does not establish
regional robustness or operational service availability.

## Population allocation when the raster is available

```bash
MPLBACKEND=Agg python -m bicaz_lifeline.network population \
  --raster data/raw/ghsl/population_counts.tif --epoch 2020
MPLBACKEND=Agg python -m bicaz_lifeline.network sweep \
  --population-origins data/processed/p3_network/population/population_origins.csv
```

The importer expects native **people-per-cell counts**, not people per square
kilometre. The [official GHS-POP documentation](https://human-settlement.emergency.copernicus.eu/documents/GHSL_Data_Package_2023.pdf)
describes the count grid. Record the chosen product and year using `--source`
and the required `--epoch`; the [dataset description](https://human-settlement.emergency.copernicus.eu/ghs_pop2023.php)
distinguishes historical estimates from the 2025/2030 projections.

The method reads the local raster in blocks, transforms native cell centres to
WGS84 and includes centres inside the explicit study bbox. It does not resample
counts or multiply them by pixel area. The raster must cover the whole bbox;
mosaic adjacent tiles first if needed. NoData cells are counted separately from
known zero-population cells. Negative/unmasked invalid values fail validation.

Each positive cell is allocated once to its nearest road node, provided its
centre lies within the graph envelope and its snap distance is at most
`--max-snap-m` (default 1000 m). Accepted cells are aggregated by node. This avoids
overlapping settlement buffers and duplicate population. Nearest-node snapping
is an approximation: lake barriers, access tracks and long simplified segments
still require spatial review. It does not construct settlement catchments.

The audit separates assigned residents, residents outside the graph envelope,
residents beyond the snap threshold, positive cell counts and NoData coverage.
Those excluded residents are not classified as isolated. The population table
and manifest live under `data/processed/p3_network/population/`. The map is
`outputs/maps/p3_network_population_map.png`. It weights road-node origins;
it is not a traffic-flow or road-use allocation.

The sweep verifies both the allocation's graph checksum and table checksum and
uses its fixed node assignments without resnapping. A replacement graph requires
reallocation. `--facilities PATH` changes the eligible service destinations;
mixed service categories require `--service-type`. Unverified service capacity,
vehicle entrances and road passability remain limitations of the pilot inputs.

## Initial Lifeline Isolation Index

For origin `i`, let `p_i` be its allocated population, `T0_i` its baseline fastest
time to an eligible service, and `T1_i` its fastest time after closure. Let `P0`
be the population with baseline access. At the default delay cap `tau = 60 min`:

```text
burden_i = 1                                      if baseline served, then unreachable
burden_i = min(max(T1_i - T0_i, 0) / tau, 1)       if still served
LII      = sum(p_i * burden_i) / P0
```

LII is in `[0, 1]`. This is a proposed descriptive burden index, not a validated
standard or a failure probability. An origin with no baseline route is excluded
from `P0` and reported under `baseline_unserved_pop`; it is not a new closure
impact. If `P0` is zero or population is unavailable, LII is unavailable.
`isolated_pop` means newly losing access to all eligible destinations **inside
this graph**, rather than necessarily losing every road connection.

`mean_delay_min` weights added travel time by population among origins with
access both before and after closure. Unreachable trips have no finite delay.
Facility switching is allowed. The separate isolation and delay indicators are
retained alongside the composite so its assumptions remain inspectable.

The default cap and sensitivity caps are in `configs/study_area.yaml`; use
`sweep --delay-cap-min` for another primary cap. Sensitivity runs reuse the same
routes. Cluster LII remains a scenario-level result: the full multi-road impact
is never copied onto each affected edge. Per-edge rankings use single physical
link closures only. Reverse edges of that physical link share its consequences.

## Team hazard integration

The [5 December model rankings](NETWORK_MODEL_RANKINGS.md) are computed for all
255 assessed directed edges (131 physical links), using the shared P1 scores
and P2 geometric exposure links. That document records model comparisons,
sensitivity, physical-link summaries, provenance and the remaining validation.

The [slope-data adapter](NETWORK_SLOPE_INTEGRATION.md) now connects Person 2's
canonical-ID crosswalk to the complete DN15 consequences without model scores.
Run `integrate-slopes` with explicit source paths to preserve source confidence
and weights, compute a geometry-only proxy, and report mapping/simulation gaps.
Corrected producer exposure categories pass through unchanged; only legacy
confidence labels use a provisional `indirect_or_uncertain` fallback.
This local preparation does not publish shared risk rankings or replace shared
contracts; see that document for the computed coverage and remaining review.

Once real population consequences, `slope_hazards.parquet`, and
`slope_edge_links.parquet` exist:

```bash
python -m bicaz_lifeline.network rank
```

CSV inputs are also accepted with explicit `--hazards`/`--links` paths for local
experiments. Shared output is always `data/shared/lii_rankings.parquet`, with all
required `risk_A`–`risk_D` and integer `rank_A`–`rank_D` columns. Existing output
requires `--overwrite`. The shared schemas are unchanged.

The default calculation for each model is:

```text
effective_weight(s,e) = exposure_weight(s,e) * uncertainty_weight(s,e)
edge_hazard_m(e)     = max_s(H_m(s) * effective_weight(s,e))
risk_m(e)            = edge_hazard_m(e) * LII(e)
```

If `exposure_weight` is absent it defaults to 1. If present, it must be finite in
`(0, 1]`. The category multipliers are initially direct=1, probable=0.5 and
indirect_or_uncertain=0.25. These are explicit analysis assumptions, not confidence
probabilities. They multiply any supplied numeric weight; confirm the intended
interpretation with Person 2 before using final results. Maximum aggregation
avoids increasing hazard simply because a slope was subdivided into more units.

Duplicate slope/edge pairs, unknown IDs, nonfinite scores or LII, incomplete
exposed-slope scores (including `H_A`) and inconsistent snapshots fail explicitly.
An evaluated edge with no exposure mapping is unassessed and excluded, not given
zero hazard. `coverage.csv` lists ranked, unmapped and not-simulated edges.
Rank ties share the minimum rank; deterministic ID order only resolves displayed
top-k membership. Never interpret the number of ranked edges as full coverage.

Diagnostics under `data/processed/p3_network/evaluation/` include:

- Six pairwise model comparisons, including C versus D, using Spearman rank
  correlation and top-k overlap. Constant ranks have undefined correlation.
- Alternative rankings under direct-only links, equal category multipliers and
  capped-sum slope aggregation, with comparisons against the default.
- Coverage and source/checksum metadata. The final manifest records the graph,
  consequences, hazards, exposures, index cap and aggregation assumptions.

## Verification and outstanding data work

```bash
MPLBACKEND=Agg python -m unittest discover -s tests -p 'test_network*.py' -v
pytest
ruff check src tests
```

Synthetic regressions check population conservation, exclusions, NoData handling,
directed service reachability, isolation versus delay, cap sensitivity, physical
and footprint closures, individual-edge attribution, foreign keys, missing inputs,
rank ties, model comparisons and stale manifests. Raster/Parquet integration tests
require the network dependencies; CI installs them. Tests never publish synthetic
population or hazard values into shared outputs.

The population-based pilot results are now computed using GHSL 2020. Still needed
for final risk rankings and validation: reviewed service/access assumptions, team
hazard/exposure handoffs, historical validation and larger-graph/road-passability
sensitivity. The software supports the missing inputs without replacing them
with placeholder scores.

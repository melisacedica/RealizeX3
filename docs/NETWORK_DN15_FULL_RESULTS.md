# Complete DN15 single-link assessment

This follow-up evaluates **all 131 physical links tagged exactly DN15 that
intersect the configured study bbox**, on the same frozen graph as the earlier
five-link pilot. Graph IDs, population allocation and the earlier pilot outputs
were retained. This is a consequence assessment, independent of Person 2's exposure
mapping and the team's model hazard scores.

See the [computed assessment report](../outputs/reports/p3_dn15_full_assessment.md)
for the top ten links, case selections, artifact links and limitations. The full
[physical-link consequence table](../data/processed/p3_network/dn15_full/cases/consequence_rankings.csv)
retains all 131 links, including ties and repeated impact profiles.

The strongest single-link scenario has LII **0.401357** at the 60 minute cap and
a population-weighted mean added time of **25.89 minutes** among residents who
retain hospital access. It newly isolates no allocated residents from the two
modeled hospital proxies. One other single-link scenario causes new hospital
access loss for approximately **1.55 estimated residents**. That fractional,
small-area result must not be described as isolation of a village.

The report's three detailed maps show the highest LII, the largest isolated
population, and the next distinct high-LII profile. Each has before/after access,
closed road C, an example origin E and its fastest available hospital route.
Population-point and route GeoJSON plus case metadata are included for GIS review.
Repeated closure travel-time profiles are skipped only for displayed maps;
no physical links are dropped from the complete table.

## Reproduce

From the repository root with `.[network,dev]` installed, the frozen graph at
`data/raw/osm/bicaz_roads.graphml`, and the existing population allocation:

```bash
MPLBACKEND=Agg .venv/bin/python -m bicaz_lifeline.network scenarios \
  --all-links --single-only \
  --output data/processed/p3_network/dn15_full/scenarios.json \
  --map-output outputs/maps/p3_dn15_full/coverage.png

MPLBACKEND=Agg .venv/bin/python -m bicaz_lifeline.network sweep \
  --population-origins data/processed/p3_network/population/population_origins.csv \
  --scenarios data/processed/p3_network/dn15_full/scenarios.json \
  --output data/processed/p3_network/dn15_full

MPLBACKEND=Agg .venv/bin/python -m bicaz_lifeline.network case-maps \
  --results data/processed/p3_network/dn15_full \
  --scenarios data/processed/p3_network/dn15_full/scenarios.json \
  --output data/processed/p3_network/dn15_full/cases \
  --map-output outputs/maps/p3_dn15_full \
  --report-output outputs/reports/p3_dn15_full_assessment.md
```

The full per-origin sweep, `dn15_full/origin_impacts.csv`, is approximately 16 MB
and remains gitignored; rerunning `sweep` regenerates it for case-map production.
The selected maps, summaries, case GeoJSON and checksum manifests are explicitly
allowed by `.gitignore`. No raw data, caches, virtual environments or prior pilot
artifacts are added or replaced by this follow-up.

## Interpretation

The assessed population remains approximately 23,208 estimated residents at 961
road nodes; approximately 1,198 residents beyond the 1 km snapping threshold are
excluded. The 30/60/120 minute cap sensitivity is computed for every closure.
Consequences remain conditional on the saved graph and the two selected hospital
access proxies, not all possible services or larger network extents. Inferred
speeds, road passability and snapped access points still require review.

The complete set of per-directed-edge consequences is available in
`data/processed/p3_network/dn15_full/edge_metrics.csv` for later exposure joins.
The subsequent [Models A–D ranking stage](NETWORK_MODEL_RANKINGS.md) joins this
assessment to the shared hazard/exposure tables and publishes
`data/shared/lii_rankings.parquet`. The consequence assessment itself does not
establish landslide hazard or failure probability.

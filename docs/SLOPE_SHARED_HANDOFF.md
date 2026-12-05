# Generated shared slope handoff

On 5 December 2026, the current Person 2 generator was run against the processed
`candidate_slopes` layer and the frozen canonical road edges. Its two missing
shared outputs are now available:

| File | Content |
|---|---|
| `data/shared/slope_units.gpkg` | 38 slope polygons, layer `slope_units`, EPSG:32635, string `slope_id`, static `H_A` and upstream historical-impact flags |
| `data/shared/slope_edge_links.parquet` | 10,817 slope/edge pairs linking 20 slopes to 5,268 distinct canonical directed edges |
| `data/shared/slope_handoff.manifest.json` | Source/output checksums, graph identity, generator adjustment, method and validation summary |

The export CRS was changed from EPSG:3844 to EPSG:32635 in
`src/bicaz_lifeline/05_slope_to_road_crosswalk.py` to follow the existing
[shared contract](INTERFACES.md). Geometric calculations still use the producer's
EPSG:3844 working CRS. Source slope geometries, IDs, terrain scores, road snapshot,
Person 1 hazard scores and existing network results were preserved.

## Validation results

- All 38 slope IDs match Person 1's `slope_hazards.parquet` exactly.
- Exported `H_A` equals the source `morpho_index` and agrees with Person 1's
  static model score for every slope.
- Reprojected polygons are valid and preserve the source boundaries under the
  CRS transform. All slope IDs are unique strings.
- Every crosswalk slope and road ID exists in its canonical table, and every
  `u,v,key` matches its canonical directed edge. No duplicate slope/edge pairs
  are present.
- All distances and contact ratios are finite and in their expected ranges.
  Exposure weights are finite in `(0, 1]` and match the producer's geometric
  formula exactly, rounded to four decimal places:

  ```text
  exposure_weight = round(clip(exp(-dist_to_edge_m / 100)
                              * (0.4 + 0.6 * contact_ratio), 0.01, 1), 4)
  ```

- Categories follow the current producer rule unchanged: `direct=10,801`,
  `probable=12`, `indirect_or_uncertain=4`.
- 514 slope/edge pairs cover all 255 assessed directed edges representing the
  completed 131 physical-link DN15 closures.

These are geometric exposure proxies awaiting physical review. The six slope
units flagged with historical impacts inherit upstream `historical_hits`;
the extraction provenance has not been validated. Matching the shared schemas
does not independently validate the physical exposure or historical inventory.

## Reproduce and consume

With `.[network,dev]` installed, run from the repository root:

```bash
MPLBACKEND=Agg .venv/bin/python src/bicaz_lifeline/05_slope_to_road_crosswalk.py
```

The generator reads `data/shared/road_edges.gpkg` and first looks for
`data/processed/p2_geomorph/dn15_geomorphology_hazard_3844.gpkg`. It overwrites its
two shared outputs and its `outputs/` review CSV/map. For the recorded run it was
executed in an isolated temporary directory with the two source inputs linked in;
only the validated canonical files were copied into the checkout. Existing
review outputs therefore remain unchanged. The manifest records this audited
run; later regeneration requires refreshed checksums and validation.

The [computed Models A–D ranking stage](NETWORK_MODEL_RANKINGS.md) uses these
geometric weights directly with
`data/processed/p3_network/dn15_full/edge_metrics.csv`. Its results and model
comparisons are documented separately from this handoff generation step.

The generated handoffs and their manifest are allowlisted for a future commit;
raw inputs, caches and temporary generation directories remain excluded.

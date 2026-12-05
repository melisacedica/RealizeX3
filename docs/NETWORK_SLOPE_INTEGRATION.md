# Person 3 slope-data integration

Person 2's updated crosswalk now uses the canonical directed road IDs. The network
adapter joins that data to the completed DN15 closure assessment without requiring
Person 1's model scores. It produces provisional exposure inputs and consequence
joins, not landslide risk rankings. Shared interface definitions are unchanged.

The [5 December shared handoff](SLOPE_SHARED_HANDOFF.md) now provides canonical
`data/shared/slope_units.gpkg` and `slope_edge_links.parquet` using Person 2's
updated geometry-only generator. The next ranking stage uses that shared table
directly. The earlier adapter run below remains an auditable historical result.

## Computed integration

The updated 3 December 2026 run uses Person 2's corrected crosswalk generator at
upstream commit `658f0ae27d09698a225e3c29f8565fe32814210f`, its P2
`candidate_slopes` layer, and the frozen graph
`2229e39c986d50f75761cfe6e72efed7b6e2551aea196c31f324ef27c9f61eae`.
That revision fixes category labels, string IDs and the export destination in
the script, but its committed `outputs/slope_edge_links.parquet` still contains
the old integer IDs and low/medium/high labels. The corrected generator was
therefore run unchanged in an isolated temporary workspace. It produced
`direct=10,801`, `probable=12`, `indirect_or_uncertain=4`. The adapter preserves
these producer categories. `run.json` records the regenerated input's checksum,
the producer script's checksum and revision, and all other source/output hashes.

| Measure | Result |
|---|---:|
| Source slope polygons | 38 |
| Slopes with crosswalk mappings anywhere in the graph | 20 |
| Slopes without mappings | 18 |
| Source slope/edge pairs | 10,817 |
| Distinct linked directed edges | 5,268 |
| Individually simulated physical DN15 links | 131 |
| Assessed directed edges with a mapping | 255 / 255 |
| Slope/edge pairs joined to those consequences | 514 |
| Distinct slopes linked to assessed edges | 6 |
| Linked directed edges outside the consequence assessment | 5,013 |

No unknown slope IDs, unknown road IDs, duplicate slope/edge pairs or mismatched
`u,v,key` values were accepted. The incoming crosswalk has no declared graph
checksum; these checks establish compatibility with the current shared snapshot,
not independent provenance of the producer's graph. The original source inputs,
shared road layer, population allocation and DN15 assessment were unchanged.

Complete mapping coverage does not demonstrate physical landslide exposure. The
crosswalk includes other roads and roads outside the assessed DN15 study scope.
The 5,013 linked but unsimulated edges have missing consequences, never zero LII.
The 18 unmapped slopes are unassessed; they are not classified as harmless.

## Adapter decisions

1. **Stable slope IDs.** Integer `7` becomes string `"7"`, without adding a
   prefix or renumbering units. Existing string IDs are preserved verbatim.
   Nulls, floating IDs, whitespace-padded strings and duplicate catalog IDs
   after conversion fail. `source_slope_id` retains the original representation.
   Future hazard tables must use these same string IDs.
2. **Preserve corrected producer categories.** Contract categories `direct`,
   `probable` and `indirect_or_uncertain` pass through unchanged, with
   `category_origin=producer_contract`. The original labels also remain in
   `source_uncertainty_category`. For older exports only, low/medium/high
   confidence labels receive `indirect_or_uncertain` and
   `category_origin=legacy_conservative_fallback`; mixed vocabularies fail.
   The former blanket category replacement no longer applies to corrected
   handoffs. All rows retain `exposure_review_status=pending_physical_exposure_review`:
   the producer's classification still uses EGMS support, distance and terrain;
   its physical interpretation needs review. No extra confidence multiplier is
   applied by this preparation step.
3. **Remove hazard from the exposure proxy.** The source weight already includes
   `hazard_score_100 / 100`, clipped to `[0.05, 1]`, alongside distance and contact
   terms. That score mixes terrain and InSAR information. Multiplying the source
   weight by a future model hazard would count hazard information again. The
   adapter therefore computes the following geometry-only proxy from published
   distance/contact values, without dividing a rounded or clipped source weight:

   ```text
   exposure_weight = clip(exp(-dist_to_edge_m / 100)
                          * (0.4 + 0.6 * contact_ratio), 0.01, 1)
   ```

   The original numeric weight is retained as `source_exposure_weight` and the
   mixed score as `source_hazard_score_100`. Other producer fields, including
   `p2_segment_id` and `clasa_risc`, are retained. The source formula uses rounded
   distance/contact values; the adapter cannot recover unrounded geometry.
4. **Preserve scope and missingness.** Only single-link consequence rows join to
   individual road IDs. The adapter does not copy multi-link footprint LII onto
   individual edges, expand the simulated corridor, or treat a missing mapping
   as zero hazard. Reverse directions keep their canonical IDs and inherit the
   already computed physical-link closure consequences.
5. **Keep the slope catalog local.** `slope_catalog.gpkg` retains all 38 polygons
   in their source CRS (EPSG:3844), with normalized string IDs. The old segmented
   road ID is renamed `p2_segment_id`. This is a local audit layer, not a
   replacement for the shared `slope_units.gpkg` contract: no `H_A` is invented.

The 100 m decay scale, contact term and 0.01 floor are explicit provisional
analysis choices, retaining the producer's geometric factors. Buffers and proximity
do not establish downslope travel, runout, impact probability or closure likelihood.
They need physical review before final scientific use. None of the source scores
is relabeled as Model A, B, C or D.

## Reproduce

Install `.[network,dev]` and run from the repository root. For a corrected source
export supplied by Person 2:

```bash
MPLBACKEND=Agg python -m bicaz_lifeline.network integrate-slopes \
  --source-links data/shared/slope_edge_links.parquet \
  --source-slopes data/processed/p2_geomorph/dn15_geomorphology_hazard_3844.gpkg \
  --source-revision PRODUCER_COMMIT
```

For this run, regenerate the script's corrected export from the fetched revision
without switching branches, merging, or writing to the checkout's shared data:

```bash
P2_WORK=$(mktemp -d /tmp/realizex3-p2-XXXXXX)
P3_PYTHON="$PWD/.venv/bin/python"
git archive 658f0ae27d09698a225e3c29f8565fe32814210f \
  src/bicaz_lifeline/05_slope_to_road_crosswalk.py \
  outputs/dn15_geomorphology_hazard_3844.gpkg data/shared/road_edges.gpkg \
  | tar -x -C "$P2_WORK"
mkdir -p "$P2_WORK/data/processed"
cp "$P2_WORK/outputs/dn15_geomorphology_hazard_3844.gpkg" "$P2_WORK/data/processed/"
(cd "$P2_WORK" && MPLBACKEND=Agg "$P3_PYTHON" src/bicaz_lifeline/05_slope_to_road_crosswalk.py)
MPLBACKEND=Agg "$P3_PYTHON" -m bicaz_lifeline.network integrate-slopes \
  --source-links "$P2_WORK/data/shared/slope_edge_links.parquet" \
  --source-slopes "$P2_WORK/data/processed/dn15_geomorphology_hazard_3844.gpkg" \
  --source-script "$P2_WORK/src/bicaz_lifeline/05_slope_to_road_crosswalk.py" \
  --source-revision 658f0ae27d09698a225e3c29f8565fe32814210f
```

The source checksum is independent of the extraction filename. `--source-script`
records provenance only; `integrate-slopes` does not execute producer scripts.
The upstream GeoPackage has the same slope IDs and geometries as the retained
P2 catalog; these were checked before regeneration. `--slope-layer`
defaults to `candidate_slopes`; all input paths are explicit or configurable.
The default consequences are `data/processed/p3_network/dn15_full/edge_metrics.csv`.
Their population status, graph identity, table checksum and per-row graph IDs are
checked against the road/sweep manifests before joining. No GraphML, GHSL raster,
network request or hazard-score input is needed for this integration step.

Outputs default to `data/processed/p3_network/slope_integration/`. Existing nonempty
output directories require `--overwrite`; `--output PATH` creates another run.
Inputs are never overwritten, including when `--overwrite` is used.

| Artifact | Content |
|---|---|
| `slope_edge_links.parquet` | All 10,817 normalized provisional links with original evidence fields |
| `assessed_slope_links.parquet` | 514 pairs joined to existing per-edge consequences; no risk scores |
| `edge_coverage.csv` | All 13,422 canonical edges, mapping counts, simulation status and available LII |
| `slope_coverage.csv` | All 38 slopes, mapped/assessed edge counts and explicit missing coverage |
| `summary.json` | Integration totals, source/adapted category counts and category origins |
| `run.json` | Input/output hashes, source revision, ID policy and exposure assumptions |
| `slope_catalog.gpkg` | Regenerated local audit layer; duplicate polygon data stays gitignored |

Compact tables and manifests are allowlisted for a future commit. The catalog is
regenerated from the existing P2 GeoPackage. The source crosswalk remains owned by
Person 2; no shared artifact is replaced by this command.

## Later model integration

Person 1's shared hazard table and the canonical P2 handoff have now been used
for the [5 December Models A–D rankings](NETWORK_MODEL_RANKINGS.md). The existing
`rank` workflow consumes the shared geometric links explicitly:

```bash
python -m bicaz_lifeline.network rank \
  --edge-metrics data/processed/p3_network/dn15_full/edge_metrics.csv \
  --links data/shared/slope_edge_links.parquet
```

This command requires real `H_A`–`H_D` and EGMS counts. It was run in the later
ranking stage. The current ranking engine applies its existing category
multipliers to the preserved producer categories. For legacy inputs with the
conservative fallback only, its direct-only sensitivity has no contributing
exposures. Keep original P2 weights
for a deliberate future comparison; they are not used in the adapted join.

## Verification

Offline synthetic tests cover stable IDs, source preservation, geometry-only
weight invariance to source hazard/confidence, corrected-category preservation,
legacy fallback, invalid inputs,
coverage gaps, single-link attribution, CLI round trips and stale provenance.
Run `pytest` and `ruff check src tests` from the repository root.

# Full DN15 single-link consequence assessment

Assessed **131 physical DN15 links** in the configured study bbox using the frozen graph. Selection mode: `all`.
This is a consequence-only ordering, not a landslide hazard or risk ranking.

Study bbox (WGS84, west/south/east/north): `[25.85, 46.88, 26.2, 47.18]`.
Population: 23,207.74 estimated residents at fixed road-node origins. Source: GHSL GHS-POP; people per cell; epoch: 2020.
Excluded beyond the allocation threshold: 1,198.22 estimated residents. Excluded residents are not classified as served or isolated.
Destinations: the two Bicaz and Târgu Neamț hospital access proxies. Primary LII delay cap: 60 minutes.

## Results

- Links with a nonzero modeled consequence: 125 of 131.
- Links causing new loss of access to both hospitals: 1.
- Distinct closure travel-time profiles: 126.
- Highest LII: 0.401357; mean added time among still-served residents: 25.89 minutes.

| LII rank | Scenario | LII | Newly service-isolated residents | Mean added minutes |
|---:|---|---:|---:|---:|
| 1 | `single_11599876643_4856079971_0` | 0.401357 | 0.00 | 25.89 |
| 2 | `single_11599876643_384755230_0` | 0.400130 | 0.00 | 25.80 |
| 3 | `single_384755229_384755230_0` | 0.355440 | 0.00 | 22.72 |
| 4 | `single_1812937442_2886965911_0` | 0.203861 | 0.00 | 12.57 |
| 5 | `single_384755228_4856079959_0` | 0.190644 | 0.00 | 12.38 |
| 6 | `single_2749489038_384755121_0` | 0.176640 | 0.00 | 10.76 |
| 7 | `single_2749488992_2749489038_0` | 0.172181 | 0.00 | 10.46 |
| 8 | `single_3605999157_384755019_0` | 0.156728 | 0.00 | 9.96 |
| 9 | `single_2886966186_384755164_0` | 0.141610 | 0.00 | 8.50 |
| 10 | `single_1804028866_3605999157_0` | 0.132141 | 0.00 | 7.99 |

Ties share the minimum rank. Mean delay is population-weighted over residents with access before and after closure. Unreachable trips have no finite delay.

## Detailed cases

- [Case 1: Highest LII](../maps/p3_dn15_full/case_01.png) — `single_11599876643_4856079971_0`, LII 0.401357, 0.00 estimated residents newly without modeled hospital access.
- [Case 2: Largest newly service-isolated population](../maps/p3_dn15_full/case_02.png) — `single_282320566_6333478821_0`, LII 0.003285, 1.55 estimated residents newly without modeled hospital access.
- [Case 3: Next highest LII with a distinct impact profile](../maps/p3_dn15_full/case_03.png) — `single_11599876643_384755230_0`, LII 0.400130, 0.00 estimated residents newly without modeled hospital access.

Case selection takes the highest LII, then the largest isolated population if different, then remaining high-LII profiles. Duplicate travel-time profiles are skipped only for display, using closure times rounded to 1e-6 minutes. All physical links remain in the complete consequence table.

The maps show baseline hospital access, added travel time, newly unreachable population origins, closure location C and a representative route from E. For an isolation case E is the largest newly isolated origin; otherwise E is the retained origin with largest population-times-delay burden.

## Artifacts and provenance

- [All physical-link consequences](../../data/processed/p3_network/dn15_full/cases/consequence_rankings.csv).
- [Selected cases](../../data/processed/p3_network/dn15_full/cases/selected_cases.csv).
- [Case metadata and checksums](../../data/processed/p3_network/dn15_full/cases/case_maps_manifest.json).
- Each case also includes population-point GeoJSON, route GeoJSON and metrics JSON.
- Graph SHA-256: `2229e39c986d50f75761cfe6e72efed7b6e2551aea196c31f324ef27c9f61eae`.
- Scenario SHA-256: `b3cf55b88b69c75735b4126b3aedfcff750079282ee39aebb91da52a9c8b5087`.

## Limits

Coverage is complete for physical links tagged exactly DN15 intersecting the configured bbox in this saved graph. It is not coverage of all regional roads, Person 2's full corridor, or larger graph extents. A whole simplified edge and its matching physical representations are removed per scenario.

The two-hospital destination set, access points, inferred road speeds, population snapping and possible missing detours still need validation. Fractional estimates below a few residents must not be described as an isolated village. The proposed LII is not a probability. Population, graph and pilot outputs were retained; no slope hazard or final Models A–D ranking was fabricated.

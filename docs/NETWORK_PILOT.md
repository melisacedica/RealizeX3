# Initial settlement-to-hospital pilot

This records the original ROSPIN run. For the refactored commands and shared
road-edge export, see the [network README](../src/bicaz_lifeline/network/README.md).
The command below was run from the original starter directory. The pilot inputs
are now versioned under `src/bicaz_lifeline/network/pilot/`.

Run on 19 November 2026 with OSMnx 2.2.0 and NetworkX 3.7 against the saved graph of 5,993 nodes and 13,422 directed edges.

```bash
MPLBACKEND=Agg MPLCONFIGDIR=/tmp/bicaz-mpl .venv/bin/python stage2_accessibility.py
```

The scenario closes DN15 edges `(384754361, 384754401, 0)` and `(384754401, 384754361, 0)`, corresponding to OSM way IDs 934271736 and 934272695. This reuses the Stage 1 hypothetical physical link. Origins and facility snaps remain fixed across scenarios.

## Results

Estimated minutes refer to travel between snapped road nodes. Added time uses unrounded seconds.

| Settlement | Baseline hospital | Baseline minutes | Closure hospital | Closure minutes | Added minutes |
|---|---|---:|---|---:|---:|
| Poiana Largului | Bicaz | 41.20 | Târgu Neamț | 49.06 | 7.87 |
| Hangu | Bicaz | 27.62 | Târgu Neamț | 64.02 | 36.40 |
| Buhalnița | Bicaz | 21.58 | Târgu Neamț | 69.20 | 47.62 |
| Ruginești | Bicaz | 18.26 | Bicaz | 18.26 | 0.00 |
| Bicaz | Bicaz | 1.43 | Bicaz | 1.43 | 0.00 |

All ten settlement–hospital pairs remain reachable in both scenarios. Three settlements change fastest hospital. For a fixed destination at Bicaz hospital, Hangu increases from 27.62 to 75.51 minutes and Buhalnița from 21.58 to 80.69 minutes. Their summary delays are smaller because Târgu Neamț becomes the fastest available destination.

## Endpoint review

The five origins span both sides of the selected DN15 link. The Hangu and Bicaz representative points are retained from Stage 1. OSM place points provide Poiana Largului, Buhalnița, and Ruginești. Their source URLs are in `src/bicaz_lifeline/network/pilot/settlements.csv` and the snap audit. Origin snap distances range from 45.8 to 145.5 metres. Review used input coordinates, snapped coordinates, incident road tags, and the generated network map.

Bicaz hospital snaps 36.3 metres to node 3605999169 beside Strada Barajului. Its location is a provisional directory map pin. That directory lists number 45, while the hospital lists number 31. The exact vehicle entrance needs verification. The hospital's official site documents emergency reception. [Coordinate directory](https://bicaz.cylex.ro/firma/spitalul+bicaz-559056.html) · [Official hospital address](https://www.spitalbicaz.ro/?page_id=37) · [Emergency reception](https://www.spitalbicaz.ro/?page_id=438)

Târgu Neamț hospital snaps 38.9 metres to node 635904167 on a residential access link. The mapped point represents its administrative building at Ștefan cel Mare 35, matching the official campus address. The exact emergency vehicle entrance needs verification. The hospital lists medical and surgical emergency services. [Mapped campus building](https://mapcarta.com/W1476177822) · [Official address](https://spital-tirguneamt.ro/contact) · [Medical services](https://spital-tirguneamt.ro/servicii-medicale)

## Detours and boundary review

The graph node envelope spans longitude 25.6245701–26.4157394 and latitude 46.7560523–47.2874835. Map and keyed route inspection show the northern alternative through DN15B and DN15C toward Târgu Neamț. The post-closure routes from the northern origins to Bicaz hospital include DJ155F. Some eastern pair routes use DC147, DC163, DJ156A, and DJ157D.

Across all pair routes, the smallest approximate distance to an envelope side is 2.16 km. Fastest post-closure journeys to Târgu Neamț stay at least 4.18 km from the envelope sides. The calculation screens proximity to the node envelope. Larger-extent sensitivity and omitted road corridors still need checking. Road condition, seasonal restrictions, speed assumptions, and physical passability of DJ155F and the eastern local-road alternatives require review before interpreting these estimates as operational accessibility.

## Verification

The normal Stage 2 entry point completed with HTTP requests blocked. All ten pair travel times were independently compared against NetworkX shortest-path lengths, and exported closure route edge keys were checked against the removed edges. A temporary two-node directed graph verified separate unreachable status and empty post-closure travel times and delays. A temporary parallel edge with a different OSM way ID was preserved by closure selection.

Stage 1 load mode was re-run into a temporary directory after sharing the closure helper. It reproduced the previous 29.05-minute baseline and 76.93-minute closure result. SHA-256 checks confirmed the saved graph and cache responses were preserved. Fresh download mode and graph extent sensitivity were outside this run.

Population weighting and exposed-slope scenarios can follow after endpoint and road reviews. These results describe five representative settlement points and two provisional hospital access points. Service capacity and specialist eligibility have yet to be modelled.

# ROSPIN — Bicaz road-network workstream

## Research scope

We are studying landslide-related road disruption around Bicaz Lake (Izvorul Muntelui) and DN15 in Neamț County, Romania. The team is testing whether rainfall–deformation relationships derived from Sentinel-1 InSAR add information to road monitoring priorities. This workstream builds the road network and estimates the consequences of hypothetical closures. Teammates own EGMS deformation analysis, rainfall analysis, and the mapping of exposed slopes to roads.

## Working with the prototype

- Start with README.md and stage1_network.py. Use the project virtual environment and its installed OSMnx and NetworkX versions.
- Treat the graph as a directed, travel-time-weighted MultiDiGraph. Preserve edge keys when identifying road links, and represent a physical closure by removing the affected edges in both directions where applicable. Check parallel links before removing them.
- Reuse saved GraphML for routing and closure experiments. Preserve existing graph files and Overpass cache responses when debugging. Keep a fresh download available as a separate option.
- Use documented endpoint coordinates for reproducible experiments. OSMnx takes X as longitude and Y as latitude for an unprojected graph. Check the snapped locations before interpreting results.
- Keep changes small and verify the normal entry point with available data. Report exactly what was run and any cases that still need verification.

## Research interpretation

- Start with baseline and post-closure reachability and travel time. Keep origins and destinations fixed across scenarios, and report unreachable destinations separately from detour delays.
- Treat a missing route as unreachable within the modelled graph. Check the graph extent and plausible alternate corridors before interpreting it as settlement isolation.
- Describe travel times as estimates and closures as scenarios. The pilot Hangu–Bicaz route is a routing demonstration. Subsequent analysis can use service locations and population data to estimate community consequences.

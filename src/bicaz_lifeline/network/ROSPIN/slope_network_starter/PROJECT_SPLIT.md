Proposed division — Stage 1

Person 1 — Satellite data and InSAR feasibility

Highest-priority technical uncertainty

Investigate EGMS data availability around Bicaz Lake and DN15.
- Learn how to access and download EGMS L2B data.
- Identify measurement points near documented landslide locations.
- Inspect displacement time series, dates, gaps and quality indicators.
- Determine whether there are enough useful observations for temporal analysis.
Deliverable: A map of EGMS measurement points and 3–5 example displacement time-series plots, with a preliminary judgment on whether Bicaz is viable.




Person 2 — Terrain, rainfall and historical landslides

Establishes the physical and geographical context

Investigate the available environmental datasets and documented landslide activity.
- Obtain Copernicus DEM GLO-30 for the study area.
- Download ERA5-Land precipitation data and establish its temporal coverage.
- Examine the 2025 Cimpoeșu paper's 73 documented DN15 impact points.
- Search for downloadable landslide inventories, susceptibility maps and reservoir-level records.
- Identify candidate slopes and historical impact locations.
Deliverable: A preliminary terrain/landslide map, a sample rainfall time series, and a table of available historical datasets with their limitations.




# This is us: Person 3 — Road network and accessibility

Tests whether the infrastructure component is meaningful

Build a preliminary graph of the regional road network.
- Extract the road network with OSMnx.
- Include roads beyond the immediate lake area so alternative routes are represented.
- Identify settlements and potential essential-service destinations.
- Simulate closing several DN15 segments.
- Measure disconnected destinations and changes in shortest-path travel distances or times.
Deliverable: A working NetworkX graph, a map of the network, and a basic simulation showing the consequences of closing one or more road segments.

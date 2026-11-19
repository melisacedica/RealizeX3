# Contributing & Team Workflow

This repository is structured around **three autonomous workstreams** connected by two shared contracts (`slope_id` and `edge_id`).

## Branching Convention

Use your role prefix so branches stay clean and easy to review:

- **Person 1 (InSAR & Hydrology)**: `p1/<short-topic>` (e.g., `p1/egms-ingest`, `p1/model-d-wtc`)
- **Person 2 (Geomorphology & GIS)**: `p2/<short-topic>` (e.g., `p2/glo30-slope`, `p2/dn15-impacts`)
- **Person 3 (Road Network & LII)**: `p3/<short-topic>` (e.g., `p3/osmnx-graph`, `p3/lii-sim`)
- **Shared contracts / repo setup**: `shared/<short-topic>` (requires review from all 3 leads)

## Keeping Breathing Room

- Inside your own package (`insar_hydro/`, `geomorph/`, or `network/`) and notebook folder, **you own the architecture**. Feel free to reorganize submodules, add helper scripts, or use external tools (e.g., QGIS / GRASS for Person 2) as long as the handoff artifacts in `data/shared/` match [`docs/INTERFACES.md`](docs/INTERFACES.md).
- Keep large raw files out of git (`data/` is gitignored). Document download URLs, bounding boxes, or CLI scripts so results are reproducible.

## Modifying Shared Interfaces

If you need to add/rename a column or change a CRS in `slope_id` or `edge_id` handoffs:
1. Open a PR on a `shared/*` branch updating both `src/bicaz_lifeline/contracts.py` and `docs/INTERFACES.md`.
2. Tag the other two leads for quick sign-off before merging.
3. Run `pytest` to make sure contract tests stay green.

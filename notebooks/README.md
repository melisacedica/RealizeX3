# Notebooks

Organized by role so exploratory analyses stay decoupled:

- `01_insar_hydro/` — **Person 1** ([`01_insar_hydro_analysis.ipynb`](01_insar_hydro/01_insar_hydro_analysis.ipynb): EGMS L3 QA & maps, 6-station ERA5-Land alignment, 38-unit hillslope join, Models B/C/D, WTC scalograms & sensitivity)
- `02_geomorph/` — **Person 2** (Copernicus DEM GLO-30 derivatives, DN15 impacts, hillslope units, Model A)
- `03_network/` — **Person 3** (OSMnx graph checks, GHSL overlays, DN15 closure simulations, LII & Models A–D ranking)

**Tip**: Put reusable logic in `src/bicaz_lifeline/<your_package>/` and keep notebooks lightweight and reproducible.

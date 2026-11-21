import geopandas as gpd
import matplotlib.pyplot as plt
import rasterio
from rasterio.plot import show

fig, ax = plt.subplots(figsize=(12, 7))

with rasterio.open(r"data\processed\dem_dn15_30m_3844.tif") as src:
  show(src, ax=ax, cmap="terrain")

egms = gpd.read_file(r"data\processed\egms_l3_dn15_3844.gpkg")
egms.plot(
    ax=ax,
    column="vel_2d_mm_yr",
    cmap="hot_r",
    markersize=1,
    alpha=0.7,
    legend=True,
)

plt.title("Relief DEM (30m) + Viteza deplasare EGMS L3 (mm/an) - DN15")
plt.tight_layout()
plt.savefig(r"data\processed\preview_harta.png", dpi=200)
print("Salvat! Deschide data\\processed\\preview_harta.png")
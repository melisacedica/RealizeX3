import glob
import os

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.merge import merge
from rasterio.warp import Resampling, calculate_default_transform, reproject
from shapely.geometry import box

DATA_DIR = "data"
OUT_DIR = os.path.join(DATA_DIR, "processed")
os.makedirs(OUT_DIR, exist_ok=True)

# Limitele coridorului DN15 (Toplița - Poiana Largului - Bicaz - Piatra Neamț) în WGS84
BBOX_4326 = box(25.30, 46.85, 26.42, 47.15)
BBOX_3844 = gpd.GeoSeries([BBOX_4326], crs="EPSG:4326").to_crs("EPSG:3844").iloc[0]

# 1. Unire, decupare și reproiectare Copernicus DEM (30m -> EPSG:3844)
dem_3844_path = os.path.join(OUT_DIR, "dem_dn15_30m_3844.tif")
if os.path.exists(dem_3844_path):
    print(f"1/2 DEM deja procesat: {dem_3844_path}")
else:
    print("1/2 Procesare DEM...")
    tif_files = sorted(glob.glob(os.path.join(DATA_DIR, "Copernicus_DSM_*_DEM.tif")))
    if not tif_files:
        raise FileNotFoundError("Nu am găsit fișierele Copernicus_DSM_*_DEM.tif în folderul data/!")

    srcs = [rasterio.open(f) for f in tif_files]
    mosaic, out_trans = merge(srcs, bounds=BBOX_4326.bounds)
    out_meta = srcs[0].meta.copy()
    for s in srcs:
        s.close()

    out_meta.update({"height": mosaic.shape[1], "width": mosaic.shape[2], "transform": out_trans})

    temp_dem = os.path.join(OUT_DIR, "_temp_dem_4326.tif")
    with rasterio.open(temp_dem, "w", **out_meta) as dst:
        dst.write(mosaic)

    with rasterio.open(temp_dem) as src:
        transform, width, height = calculate_default_transform(
            src.crs, "EPSG:3844", src.width, src.height, *src.bounds, resolution=30
        )
        kwargs = src.meta.copy()
        kwargs.update(
            {"crs": "EPSG:3844", "transform": transform, "width": width, "height": height}
        )
        with rasterio.open(dem_3844_path, "w", **kwargs) as dst:
            reproject(
                source=rasterio.band(src, 1),
                destination=rasterio.band(dst, 1),
                src_transform=src.transform,
                src_crs=src.crs,
                dst_transform=transform,
                dst_crs="EPSG:3844",
                resampling=Resampling.bilinear,
            )
    os.remove(temp_dem)
    print(f"   -> Salvat: {dem_3844_path}")

# 2. Procesare EGMS L3 (Est-Vest și Vertical -> EPSG:3844)
print("2/2 Procesare EGMS L3 (poate dura 20-40 secunde)...")
CANDIDATE_COLS = [
    "pid",
    "easting",
    "northing",
    "height",
    "rmse",
    "mean_velocity",
    "mean_velocity_std",
    "acceleration",
    "acceleration_std",
    "seasonality",
]


def load_egms_component(pattern, prefix):
    files = sorted(glob.glob(os.path.join(DATA_DIR, pattern)))
    if not files:
        raise FileNotFoundError(f"Nu am găsit fișiere pentru {pattern} în data/!")
    dfs = []
    for f in files:
        avail_cols = pd.read_csv(f, nrows=0).columns.tolist()
        usecols = [c for c in CANDIDATE_COLS if c in avail_cols]
        df = pd.read_csv(f, usecols=usecols)
        dfs.append(df)
    full = pd.concat(dfs, ignore_index=True)
    gdf = gpd.GeoDataFrame(
        full, geometry=gpd.points_from_xy(full["easting"], full["northing"]), crs="EPSG:3035"
    ).to_crs("EPSG:3844")
    # Decupare pe zona DN15
    gdf = gdf[gdf.within(BBOX_3844)].copy()
    gdf["x_3844"] = gdf.geometry.x.round(1)
    gdf["y_3844"] = gdf.geometry.y.round(1)
    rename_map = {
        c: f"{c}_{prefix}"
        for c in [
            "pid",
            "mean_velocity",
            "mean_velocity_std",
            "acceleration",
            "acceleration_std",
            "seasonality",
            "rmse",
        ]
        if c in gdf.columns
    }
    rename_map["mean_velocity"] = f"vel_{prefix}"
    rename_map["mean_velocity_std"] = f"vel_std_{prefix}"
    rename_map["acceleration"] = f"acc_{prefix}"
    return gdf.rename(columns=rename_map)


gdf_ew = load_egms_component("EGMS_L3_*_E_*.csv", "ew")
gdf_ud = load_egms_component("EGMS_L3_*_U_*.csv", "ud")

ew_cols = [c for c in gdf_ew.columns if c not in ["easting", "northing", "geometry"]]
ud_cols = [c for c in gdf_ud.columns if c not in ["easting", "northing", "geometry", "height"]]

egms_merged = pd.merge(gdf_ew[ew_cols], gdf_ud[ud_cols], on=["x_3844", "y_3844"], how="outer")

egms_gdf = gpd.GeoDataFrame(
    egms_merged,
    geometry=gpd.points_from_xy(egms_merged["x_3844"], egms_merged["y_3844"]),
    crs="EPSG:3844",
)
# Viteza rezultantă 2D (vertical + est-vest) în mm/an
egms_gdf["vel_2d_mm_yr"] = np.hypot(egms_gdf["vel_ew"].fillna(0), egms_gdf["vel_ud"].fillna(0))

egms_out_path = os.path.join(OUT_DIR, "egms_l3_dn15_3844.gpkg")
egms_gdf.to_file(egms_out_path, driver="GPKG")
print(f"   -> Salvat: {egms_out_path} ({len(egms_gdf)} celule de 100m pe coridorul DN15)")

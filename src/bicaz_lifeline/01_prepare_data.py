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

# 1. Mozaicare și reproiectare DEM 30m în Stereo 70 (EPSG:3844)
dem_files = sorted(glob.glob(os.path.join(DATA_DIR, "**", "Copernicus_DSM_*.tif"), recursive=True))
if not dem_files:
    raise FileNotFoundError("Nu am găsit fișierele Copernicus_DSM_*.tif în folderul data/.")

sources = [rasterio.open(fp) for fp in dem_files]
mosaic, mosaic_trans = merge(sources, bounds=(25.25, 46.80, 26.50, 47.20))
src_crs = sources[0].crs
src_nodata = sources[0].nodata
for src in sources:
    src.close()

dst_crs = "EPSG:3844"
height, width = mosaic.shape[1], mosaic.shape[2]
left, top = mosaic_trans * (0, 0)
right, bottom = mosaic_trans * (width, height)

dst_transform, dst_width, dst_height = calculate_default_transform(
    src_crs, dst_crs, width, height, left, bottom, right, top, resolution=30.0
)

dem_3844 = np.full((dst_height, dst_width), -9999.0, dtype=np.float32)
reproject(
    source=mosaic[0],
    destination=dem_3844,
    src_transform=mosaic_trans,
    src_crs=src_crs,
    src_nodata=src_nodata,
    dst_transform=dst_transform,
    dst_crs=dst_crs,
    dst_nodata=-9999.0,
    resampling=Resampling.bilinear,
)

dem_out = os.path.join(OUT_DIR, "dem_dn15_30m_3844.tif")
with rasterio.open(
    dem_out,
    "w",
    driver="GTiff",
    height=dst_height,
    width=dst_width,
    count=1,
    dtype="float32",
    crs=dst_crs,
    transform=dst_transform,
    nodata=-9999.0,
    compress="lzw",
) as dst:
    dst.write(dem_3844, 1)

# 2. Procesare și combinare EGMS L3 (East-West + Vertical) în EPSG:3844
egms_csvs = sorted(glob.glob(os.path.join(DATA_DIR, "**", "EGMS_L3_*.csv"), recursive=True))
if not egms_csvs:
    raise FileNotFoundError("Nu am găsit fișierele EGMS_L3_*.csv în folderul data/.")

bbox_3844 = gpd.GeoSeries([box(25.25, 46.80, 26.50, 47.20)], crs="EPSG:4326").to_crs(dst_crs)
minx, miny, maxx, maxy = bbox_3844.total_bounds


def load_egms_component(file_list, prefix):
    frames = []
    for fp in file_list:
        df = pd.read_csv(fp)
        gdf = gpd.GeoDataFrame(
            df,
            geometry=gpd.points_from_xy(df["easting"], df["northing"]),
            crs="EPSG:3035",
        ).to_crs(dst_crs)
        gdf = gdf.cx[minx:maxx, miny:maxy].copy()
        gdf["x_round"] = gdf.geometry.x.round(0)
        gdf["y_round"] = gdf.geometry.y.round(0)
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
        frames.append(gdf.rename(columns=rename_map))
    return pd.concat(frames, ignore_index=True) if frames else gpd.GeoDataFrame()


ew_files = [f for f in egms_csvs if "_E_" in os.path.basename(f)]
ud_files = [f for f in egms_csvs if "_U_" in os.path.basename(f)]

gdf_ew = load_egms_component(ew_files, "ew")
gdf_ud = load_egms_component(ud_files, "ud")

merged_egms = pd.merge(
    gdf_ew.drop(columns=["geometry"]),
    gdf_ud[["x_round", "y_round", "mean_velocity_ud", "geometry"]],
    on=["x_round", "y_round"],
    how="inner",
)
egms_gdf = gpd.GeoDataFrame(merged_egms, geometry="geometry", crs=dst_crs)
egms_gdf["vel_ew"] = egms_gdf["mean_velocity_ew"]
egms_gdf["vel_ud"] = egms_gdf["mean_velocity_ud"]
egms_gdf["vel_2d_mm_yr"] = np.hypot(egms_gdf["vel_ew"], egms_gdf["vel_ud"])

egms_out = os.path.join(OUT_DIR, "egms_l3_dn15_3844.gpkg")
egms_gdf.to_file(egms_out, driver="GPKG")
print(f"Salvat DEM: {dem_out} și EGMS: {egms_out} ({len(egms_gdf)} puncte)")

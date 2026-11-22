import os

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from matplotlib.colors import LightSource
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from shapely.geometry import Point
from shapely.ops import linemerge

OUT_DIR = os.path.join("data", "processed")
DEM_PATH = os.path.join(OUT_DIR, "dem_dn15_30m_3844.tif")
SLOPES_PATH = os.path.join(OUT_DIR, "hillslopes_hazard_3844.gpkg")
EDGES_PATH = os.path.join(OUT_DIR, "dn15_edges_hazard_3844.gpkg")
POINTS_CSV = os.path.join("data", "cimpoesu_2025_points.csv")

# -------------------------------------------------------------------------
# 1. Încărcare versanți (slope_id) și segmente DN15 (edge_id)
# -------------------------------------------------------------------------
print("1/4 Încărcare straturi procesate (Model A + Segmente DN15)...")
su = gpd.read_file(SLOPES_PATH)
edges = gpd.read_file(EDGES_PATH)

# -------------------------------------------------------------------------
# 2. Atribuire categorii explicite de incertitudine (slope_id -> edge_id)
# -------------------------------------------------------------------------
print("2/4 Calcul categorii explicite de incertitudine...")


def classify_uncertainty(row):
    cells = row["egms_cells"]
    dist = row["dist_to_dn15_m"]
    slope = row["slope_mean_deg"]
    if cells >= 3 and dist <= 250:
        return (
            "1 - Incertitudine Scăzută",
            "Acoperire InSAR >= 3 celule și contact direct cu DN15 (<=250m)",
        )
    elif (cells >= 1 and dist <= 750) or (cells == 0 and dist <= 150 and slope >= 20):
        return (
            "2 - Incertitudine Medie",
            "Acoperire InSAR parțială sau versant abrupt adiacent fără semnal radar",
        )
    else:
        return (
            "3 - Incertitudine Ridicată",
            "Versant împădurit fără semnal InSAR (0 celule) și conectivitate indirectă",
        )


unc_res = su.apply(classify_uncertainty, axis=1)
su["uncertainty_category"] = [r[0] for r in unc_res]
su["uncertainty_reason"] = [r[1] for r in unc_res]

# -------------------------------------------------------------------------
# 3. Georeferențiere puncte istorice (Cimpoeșu, 2025) - GPS sau Km DN15
# -------------------------------------------------------------------------
print("3/4 Verificare și georeferențiere puncte istorice (Cimpoeșu, 2025)...")
if not os.path.exists(POINTS_CSV):
    template_df = pd.DataFrame(
        columns=["point_id", "location_name", "km_dn15", "lat", "lon", "hazard_type", "notes"]
    )
    template_df.to_csv(POINTS_CSV, index=False)
    print(f"   -> Am creat șablonul gol: {POINTS_CSV}")
    print(
        "      (Completează fie lat/lon, fie km_dn15 când ai "
        "tabelul din Cimpoeșu 2025 și re-rulează.)"
    )

pts_df = pd.read_csv(POINTS_CSV)
has_valid_points = False
hist_gdf = gpd.GeoDataFrame(
    columns=[
        "point_id",
        "location_name",
        "hazard_type",
        "matched_slope_id",
        "matched_edge_id",
        "geometry",
    ],
    geometry="geometry",
    crs="EPSG:3844",
)

if len(pts_df) > 0:
    edges_sorted_geo = edges.sort_values("edge_id")
    u_line = (
        edges_sorted_geo.union_all()
        if hasattr(edges_sorted_geo, "union_all")
        else edges_sorted_geo.unary_union
    )
    dn15_line = linemerge(u_line)
    if dn15_line.geom_type == "MultiLineString":
        dn15_line = max(dn15_line.geoms, key=lambda g: g.length)

    geoms = []
    valid_rows = []
    KM_START_TOPLITA = 183.0

    for _, r in pts_df.iterrows():
        geom = None
        if pd.notna(r.get("lat")) and pd.notna(r.get("lon")):
            pt_wgs = (
                gpd.GeoSeries([Point(float(r["lon"]), float(r["lat"]))], crs="EPSG:4326")
                .to_crs("EPSG:3844")
                .iloc[0]
            )
            geom = pt_wgs
        elif pd.notna(r.get("km_dn15")):
            dist_m = max(
                0.0, min(dn15_line.length, (float(r["km_dn15"]) - KM_START_TOPLITA) * 1000.0)
            )
            geom = dn15_line.interpolate(dist_m)
        if geom is not None:
            geoms.append(geom)
            valid_rows.append(r)

    if geoms:
        has_valid_points = True
        hist_gdf = gpd.GeoDataFrame(valid_rows, geometry=geoms, crs="EPSG:3844")
        if "point_id" not in hist_gdf.columns or hist_gdf["point_id"].isna().all():
            hist_gdf["point_id"] = np.arange(1, len(hist_gdf) + 1)

        su_match = (
            gpd.sjoin_nearest(
                hist_gdf[["point_id", "geometry"]],
                su[
                    [
                        "slope_id",
                        "edge_id",
                        "clasa_risc",
                        "hazard_score_100",
                        "uncertainty_category",
                        "geometry",
                    ]
                ],
                how="left",
                distance_col="dist_to_slope_m",
            )
            .drop(columns=["index_right"], errors="ignore")
            .drop_duplicates(subset=["point_id"])
        )

        hist_gdf = hist_gdf.merge(su_match.drop(columns=["geometry"]), on="point_id", how="left")
        hit_counts = hist_gdf.groupby("slope_id").size()
        su["historical_hits"] = su["slope_id"].map(hit_counts).fillna(0).astype(int)

# -------------------------------------------------------------------------
# 4. Generare Tabel de Validare și Pachet GeoPackage Final
# -------------------------------------------------------------------------
print("4/4 Export fișiere finale (GeoPackage + Tabel Validare + Hartă)...")
val_summary = su.groupby(["clasa_risc", "uncertainty_category"], as_index=False).agg(
    numar_versanti=("slope_id", "count"),
    suprafata_totala_ha=("area_m2", lambda s: round(s.sum() / 10000.0, 1)),
    panta_medie_deg=("slope_mean_deg", lambda s: round(s.mean(), 2)),
    viteza_egms_medie_mm_an=("vel_2d_mean", lambda s: round(s.mean(), 2)),
    evenimente_istorice=("historical_hits", "sum"),
)
val_summary["pondere_versanti_pct"] = (val_summary["numar_versanti"] / len(su) * 100.0).round(1)
if has_valid_points and val_summary["evenimente_istorice"].sum() > 0:
    tot_h = val_summary["evenimente_istorice"].sum()
    val_summary["pondere_evenimente_pct"] = (
        val_summary["evenimente_istorice"] / tot_h * 100.0
    ).round(1)
else:
    val_summary["pondere_evenimente_pct"] = np.nan

val_csv_path = os.path.join(OUT_DIR, "dn15_validation_table.csv")
val_summary.to_csv(val_csv_path, index=False)

final_gpkg = os.path.join(OUT_DIR, "dn15_geomorphology_hazard_3844.gpkg")
if os.path.exists(final_gpkg):
    os.remove(final_gpkg)

su.to_file(final_gpkg, layer="candidate_slopes", driver="GPKG")
edges.to_file(final_gpkg, layer="dn15_road_segments", driver="GPKG")
hist_gdf.to_file(final_gpkg, layer="historical_impact_points", driver="GPKG")

# Hartă finală cu relief umbrit (Hillshade) + versanți + drum + puncte istorice
with rasterio.open(DEM_PATH) as src:
    dem = src.read(1).astype(np.float32)
    dem_masked = np.where(dem == src.nodata, np.nan, dem)
    extent = [src.bounds.left, src.bounds.right, src.bounds.bottom, src.bounds.top]

ls = LightSource(azdeg=315, altdeg=45)
hillshade = ls.hillshade(
    np.nan_to_num(dem_masked, nan=np.nanmean(dem_masked)), vert_exag=2.0, dx=30, dy=30
)

color_map = {
    "1 - Foarte scăzut": "#2b83ba",
    "2 - Scăzut": "#abdda4",
    "3 - Mediu": "#ffffbf",
    "4 - Ridicat": "#fdae61",
    "5 - Foarte ridicat": "#d7191c",
}

fig, ax = plt.subplots(figsize=(14, 8))
ax.imshow(hillshade, cmap="gray", extent=extent, alpha=0.55, zorder=1)

su["plot_color"] = su["clasa_risc"].map(color_map).fillna("#cccccc")
su.plot(ax=ax, color=su["plot_color"], edgecolor="#444444", linewidth=0.25, alpha=0.72, zorder=2)

edges.plot(ax=ax, color="#111111", linewidth=2.2, zorder=3)

legend_elements = [
    Patch(facecolor=c, edgecolor="#444444", alpha=0.8, label=lbl) for lbl, c in color_map.items()
]
legend_elements.append(Line2D([0], [0], color="#111111", lw=2.2, label="Traseu DN15 (edge_id)"))

if has_valid_points:
    hist_gdf.plot(ax=ax, color="#00ffff", edgecolor="#000000", markersize=36, marker="^", zorder=4)
    legend_elements.append(
        Line2D(
            [0],
            [0],
            marker="^",
            color="w",
            markerfacecolor="#00ffff",
            markeredgecolor="#000000",
            markersize=8,
            label=f"Puncte istorice ({len(hist_gdf)})",
        )
    )

ax.legend(
    handles=legend_elements,
    title="Clasă Susceptibilitate & Risc DN15",
    loc="lower right",
    framealpha=0.95,
)
ax.set_title(
    "Harta Geomorfologică și a Susceptibilității Versanților DN15 (Toplița – Bicaz – Piatra Neamț)",
    fontsize=13,
    fontweight="bold",
)
ax.set_xlabel("Easting [m] (Stereo 70 / EPSG:3844)")
ax.set_ylabel("Northing [m] (Stereo 70 / EPSG:3844)")
ax.grid(True, linestyle="--", alpha=0.3)
plt.tight_layout()

final_map_png = os.path.join(OUT_DIR, "harta_geomorfologica_risc_dn15.png")
plt.savefig(final_map_png, dpi=240)

print("\n=== FIȘIERE FINALE GENERATE CU SUCCES ===")
print(f"1. Hartă finală (PNG):        {final_map_png}")
print(f"2. GeoPackage complet (GPKG): {final_gpkg}")
print(f"3. Tabel validare (Excel):    {val_csv_path}")

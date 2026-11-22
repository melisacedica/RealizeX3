import glob
import os

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

OUT_DIR = os.path.join("data", "processed")
HILLSLOPES_PATH = os.path.join(OUT_DIR, "hillslopes_dn15_3844.gpkg")
EDGES_PATH = os.path.join(OUT_DIR, "dn15_edges_3844.gpkg")


def robust_norm(series, low_q=0.02, high_q=0.98, hard_cap=None):
    s = series.astype(float).copy()
    if hard_cap is not None:
        s = s.clip(upper=hard_cap)
    lo = np.nanquantile(s, low_q)
    hi = np.nanquantile(s, high_q)
    if hi <= lo:
        return pd.Series(np.zeros(len(s)), index=s.index)
    return ((s - lo) / (hi - lo)).clip(0.0, 1.0)


# -------------------------------------------------------------------------
# 1. Încărcare versanți (slope_id) și segmente DN15 (edge_id)
# -------------------------------------------------------------------------
print("1/4 Încărcare date geomorfologice și InSAR...")
su = gpd.read_file(HILLSLOPES_PATH)
edges = gpd.read_file(EDGES_PATH)

# -------------------------------------------------------------------------
# 2. Calcul indici de susceptibilitate (Geomorfologic + Cinematic EGMS)
# -------------------------------------------------------------------------
print("2/4 Calcul indice de susceptibilitate și expunere DN15...")

# Curățăm eventualele artefacte de margine (>58 grade) la panta maximă
slope_mean_n = robust_norm(su["slope_mean_deg"], 0.02, 0.98)
slope_max_n = robust_norm(su["slope_max_deg"], 0.02, 0.98, hard_cap=58.0)
slope_score = 0.65 * slope_mean_n + 0.35 * slope_max_n

# Umiditate (TWI) și fragmentare/energie de relief (|TPI|)
twi_score = robust_norm(su["twi_mean"], 0.02, 0.98)
tpi_score = robust_norm(su["tpi_mean_m"].abs(), 0.02, 0.98)

# Expoziție: versanții orientați spre Nord (0°/360°) rețin umiditatea și au îngheț-dezgheț intens
northness = (np.cos(np.radians(su["aspect_mean_deg"].fillna(180.0))) + 1.0) / 2.0

# Indice geomorfologic (0 - 1)
su["morpho_index"] = (
    0.50 * slope_score + 0.25 * twi_score + 0.15 * tpi_score + 0.10 * northness
).round(4)

# Indice cinematic EGMS L3 (0 - 1), normalizat față de pragul de 10 mm/an
has_insar = su["egms_cells"] > 0
vel_max_n = (su["vel_2d_max"] / 10.0).clip(0.0, 1.0)
vel_mean_n = (su["vel_2d_mean"] / 4.0).clip(0.0, 1.0)
kin_raw = 0.65 * vel_max_n + 0.35 * vel_mean_n

neutral_kin = float(kin_raw[has_insar].median()) if has_insar.any() else 0.25
su["kinematic_index"] = np.where(has_insar, kin_raw, neutral_kin).round(4)
su["insar_status"] = np.where(has_insar, "Acoperire EGMS", "Fără semnal (pădure)")

# Susceptibilitate combinată (0 - 1)
su["susceptibility_index"] = np.where(
    has_insar,
    0.55 * su["morpho_index"] + 0.45 * su["kinematic_index"],
    0.80 * su["morpho_index"] + 0.20 * su["kinematic_index"],
).round(4)

# Factor de proximitate față de șoseaua DN15 (scade exponențial cu distanța)
prox_factor = np.exp(-su["dist_to_dn15_m"] / 300.0)
raw_hazard = su["susceptibility_index"] * (0.35 + 0.65 * prox_factor)
su["hazard_score_100"] = (robust_norm(raw_hazard, 0.01, 0.99) * 100.0).round(1)

# Clasificare în 5 clase de risc
bins = [-0.1, 20.0, 40.0, 60.0, 80.0, 100.1]
labels = ["1 - Foarte scăzut", "2 - Scăzut", "3 - Mediu", "4 - Ridicat", "5 - Foarte ridicat"]
su["clasa_risc"] = pd.cut(su["hazard_score_100"], bins=bins, labels=labels).astype(str)

# -------------------------------------------------------------------------
# 3. Verificare automată puncte istorice (dacă există în folderul data/)
# -------------------------------------------------------------------------
hist_candidates = [
    f
    for f in glob.glob(os.path.join("data", "*"))
    if os.path.isfile(f)
    and any(
        k in os.path.basename(f).lower()
        for k in ["hist", "istoric", "punct", "cimpoesu", "inventar", "alunec"]
    )
]
su["historical_hits"] = 0
if hist_candidates:
    hfile = hist_candidates[0]
    print(f"   -> Am găsit fișierul cu puncte istorice: {hfile}")
    try:
        if hfile.lower().endswith(".csv"):
            hdf = pd.read_csv(hfile)
            lon_col = next(
                c for c in hdf.columns if c.lower() in ["lon", "lng", "longitude", "x", "easting"]
            )
            lat_col = next(
                c for c in hdf.columns if c.lower() in ["lat", "latitude", "y", "northing"]
            )
            crs_in = "EPSG:3844" if hdf[lon_col].abs().max() > 180 else "EPSG:4326"
            hgdf = gpd.GeoDataFrame(
                hdf, geometry=gpd.points_from_xy(hdf[lon_col], hdf[lat_col]), crs=crs_in
            ).to_crs("EPSG:3844")
        else:
            hgdf = gpd.read_file(hfile).to_crs("EPSG:3844")
        su_buf = su[["slope_id", "geometry"]].copy()
        su_buf["geometry"] = su_buf.geometry.buffer(50)
        hits = gpd.sjoin(hgdf, su_buf, how="inner", predicate="within").groupby("slope_id").size()
        su["historical_hits"] = su["slope_id"].map(hits).fillna(0).astype(int)
        in_high = hgdf.sjoin(
            su[su["hazard_score_100"] >= 60][["geometry"]].assign(geometry=lambda d: d.buffer(50)),
            predicate="within",
        )
        print(
            f"   -> Validare: {len(in_high)}/{len(hgdf)} puncte istorice "
            "pică în clasele Ridicat / Foarte ridicat!"
        )
    except Exception as e:
        print(f"   -> Nu am putut citi automat punctele istorice ({e}), continui fără validare.")

# -------------------------------------------------------------------------
# 4. Agregare risc pe segmentele de șosea DN15 (edge_id) și export
# -------------------------------------------------------------------------
print("3/4 Agregare expunere pe segmentele DN15 (edge_id)...")
edges_buf = edges[["edge_id", "geometry"]].copy()
edges_buf["geometry"] = edges_buf.geometry.buffer(250)

edge_join = gpd.sjoin(
    edges_buf,
    su[
        [
            "slope_id",
            "hazard_score_100",
            "susceptibility_index",
            "slope_mean_deg",
            "vel_2d_max",
            "historical_hits",
            "geometry",
        ]
    ],
    how="left",
    predicate="intersects",
)

edge_stats = (
    edge_join.groupby("edge_id")
    .agg(
        versanti_adiacenti=("slope_id", "count"),
        hazard_max_100=("hazard_score_100", "max"),
        hazard_mean_100=("hazard_score_100", "mean"),
        panta_max_adiacenta=("slope_mean_deg", "max"),
        viteza_egms_max_mm_an=("vel_2d_max", "max"),
        historical_hits=("historical_hits", "sum"),
    )
    .reset_index()
)

edges = edges.merge(edge_stats, on="edge_id", how="left")
edges["hazard_max_100"] = edges["hazard_max_100"].fillna(0).round(1)
edges["hazard_mean_100"] = edges["hazard_mean_100"].fillna(0).round(1)
edges["clasa_risc_drum"] = pd.cut(edges["hazard_max_100"], bins=bins, labels=labels).astype(str)

# Salvare fișiere finale
su_sorted = su.sort_values(
    by=["hazard_score_100", "vel_2d_max"], ascending=[False, False]
).reset_index(drop=True)
edges_sorted = edges.sort_values(by="hazard_max_100", ascending=False).reset_index(drop=True)

su_out_gpkg = os.path.join(OUT_DIR, "hillslopes_hazard_3844.gpkg")
edges_out_gpkg = os.path.join(OUT_DIR, "dn15_edges_hazard_3844.gpkg")
su_out_csv = os.path.join(OUT_DIR, "dn15_final_hazard_ranking.csv")
edges_out_csv = os.path.join(OUT_DIR, "dn15_road_segments_ranking.csv")

su_sorted.to_file(su_out_gpkg, driver="GPKG")
edges_sorted.to_file(edges_out_gpkg, driver="GPKG")
su_sorted.drop(columns=["geometry"]).to_csv(su_out_csv, index=False)
edges_sorted.drop(columns=["geometry"]).to_csv(edges_out_csv, index=False)

# -------------------------------------------------------------------------
# 5. Generare hartă finală de risc (PNG)
# -------------------------------------------------------------------------
print("4/4 Generare hartă finală de risc...")
color_map = {
    "1 - Foarte scăzut": "#2b83ba",
    "2 - Scăzut": "#abdda4",
    "3 - Mediu": "#ffffbf",
    "4 - Ridicat": "#fdae61",
    "5 - Foarte ridicat": "#d7191c",
}

fig, ax = plt.subplots(figsize=(14, 8))
su["plot_color"] = su["clasa_risc"].map(color_map).fillna("#cccccc")
su.plot(ax=ax, color=su["plot_color"], edgecolor="#555555", linewidth=0.2, alpha=0.85)

edges["edge_color"] = edges["clasa_risc_drum"].map(color_map).fillna("#222222")
edges.plot(ax=ax, color="#111111", linewidth=2.6, zorder=4)
edges.plot(ax=ax, color=edges["edge_color"], linewidth=1.6, zorder=5)

legend_elements = [
    Patch(facecolor=c, edgecolor="#555555", label=lbl) for lbl, c in color_map.items()
]
legend_elements.append(
    Line2D([0], [0], color="#111111", lw=2.5, label="Traseu DN15 (segmente 250m)")
)
ax.legend(
    handles=legend_elements,
    title="Clasă Susceptibilitate & Risc DN15",
    loc="lower right",
    framealpha=0.95,
)

ax.set_title(
    "Harta Susceptibilității Versanților și Expunerii DN15 (Toplița – Bicaz – Piatra Neamț)",
    fontsize=13,
    fontweight="bold",
)
ax.set_xlabel("Easting [m] (Stereo 70 / EPSG:3844)")
ax.set_ylabel("Northing [m] (Stereo 70 / EPSG:3844)")
ax.grid(True, linestyle="--", alpha=0.3)
plt.tight_layout()

map_out_png = os.path.join(OUT_DIR, "harta_risc_dn15.png")
plt.savefig(map_out_png, dpi=220)

print("\n=== REZUMAT CLASIFICARE VERSANȚI DN15 ===")
print(su["clasa_risc"].value_counts().sort_index().to_string())
print(f"\n-> Tabel versanți (Excel): {su_out_csv}")
print(f"-> Tabel drum DN15 (Excel): {edges_out_csv}")
print(f"-> Hartă finală (PNG):      {map_out_png}")

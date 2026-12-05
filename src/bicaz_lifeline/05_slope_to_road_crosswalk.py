import os

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np

SHARED_DIR = os.path.join("data", "shared")
SHARED_EDGES_PATH = os.path.join(SHARED_DIR, "road_edges.gpkg")
SLOPES_CANDIDATES = [
    os.path.join("data", "processed", "p2_geomorph", "dn15_geomorphology_hazard_3844.gpkg"),
    os.path.join("data", "processed", "dn15_geomorphology_hazard_3844.gpkg"),
]
SLOPES_GPKG_PATH = next((p for p in SLOPES_CANDIDATES if os.path.exists(p)), SLOPES_CANDIDATES[1])
OUT_DIR = "outputs"
os.makedirs(SHARED_DIR, exist_ok=True)
os.makedirs(OUT_DIR, exist_ok=True)

# -------------------------------------------------------------------------
# 1. Incarcare strat oficial de drumuri (Person 3) si versanti (Person 2)
# -------------------------------------------------------------------------
print("1/4 Incarcare data/shared/road_edges.gpkg si poligoanele de versant...")
if not os.path.exists(SHARED_EDGES_PATH):
    raise FileNotFoundError(
        f"Nu am gasit {SHARED_EDGES_PATH}. Ruleaza 'git pull' inainte."
    )

road_edges = gpd.read_file(SHARED_EDGES_PATH)
if road_edges.index.name or any(n is not None for n in road_edges.index.names):
    road_edges = road_edges.reset_index()

if "edge_id" not in road_edges.columns:
    if {"u", "v", "key"}.issubset(road_edges.columns):
        road_edges["edge_id"] = (
            road_edges["u"].astype(str)
            + "_"
            + road_edges["v"].astype(str)
            + "_"
            + road_edges["key"].astype(str)
        )
    else:
        raise KeyError("Fisierul road_edges.gpkg nu contine 'edge_id' sau '(u, v, key)'.")

road_edges["edge_id"] = road_edges["edge_id"].astype(str)
road_3844 = road_edges.to_crs("EPSG:3844").copy()

slopes = gpd.read_file(SLOPES_GPKG_PATH, layer="candidate_slopes")
if slopes.crs != "EPSG:3844":
    slopes = slopes.to_crs("EPSG:3844")

if "edge_id" in slopes.columns:
    slopes = slopes.rename(columns={"edge_id": "p2_segment_id"})
else:
    slopes["p2_segment_id"] = np.nan

# -------------------------------------------------------------------------
# 2. Filtrare geomorfologica pentru expunere plauzibila (Runout Buffer)
# -------------------------------------------------------------------------
print("2/4 Evaluare expunere plauzibila versant -> arce de rutare...")

nearest_check = gpd.sjoin_nearest(
    slopes[["slope_id", "geometry"]],
    road_3844[["edge_id", "geometry"]],
    how="left",
    distance_col="dist_canonical_road_m",
).drop_duplicates(subset=["slope_id"])

slopes = slopes.merge(
    nearest_check[["slope_id", "dist_canonical_road_m"]], on="slope_id", how="left"
)

plausible_slopes = slopes[slopes["dist_canonical_road_m"] <= 250.0].copy()

runout_m = np.where(plausible_slopes["slope_mean_deg"] >= 20.0, 150.0, 75.0)
slopes_buf = plausible_slopes.copy()
slopes_buf["runout_buffer_m"] = runout_m
slopes_buf["geometry"] = plausible_slopes.geometry.buffer(runout_m)

candidate_cols = ["edge_id", "u", "v", "key", "highway", "ref", "name"]
keep_road_cols = [c for c in candidate_cols if c in road_3844.columns]

crosswalk = gpd.sjoin(
    slopes_buf,
    road_3844[keep_road_cols + ["geometry"]],
    how="inner",
    predicate="intersects",
).drop(columns=["index_right"], errors="ignore")

# -------------------------------------------------------------------------
# 3. Calcul exposure_weight pur geometric + standardizare contract
# -------------------------------------------------------------------------
print("3/4 Calcul pondere geometrica (exposure_weight) si incertitudine...")

orig_slope_geom = plausible_slopes.set_index("slope_id")["geometry"]
orig_road_geom = road_3844.set_index("edge_id")["geometry"]
buf_slope_geom = slopes_buf.set_index("slope_id")["geometry"]

exact_dists = []
contact_ratios = []
for _, row in crosswalk.iterrows():
    s_geom = orig_slope_geom.loc[row["slope_id"]]
    r_geom = orig_road_geom.loc[row["edge_id"]]
    b_geom = buf_slope_geom.loc[row["slope_id"]]

    d_m = float(s_geom.distance(r_geom))
    exact_dists.append(round(d_m, 1))

    r_len = max(float(r_geom.length), 1.0)
    inter_len = float(b_geom.intersection(r_geom).length)
    contact_ratios.append(min(1.0, inter_len / r_len))

crosswalk["dist_to_edge_m"] = exact_dists
crosswalk["contact_ratio"] = np.round(contact_ratios, 3)

# Expunere pur geometrica (independenta de H_A / H_B pentru a evita dubla numarare)
prox_w = np.exp(-crosswalk["dist_to_edge_m"] / 100.0)
contact_w = 0.4 + 0.6 * crosswalk["contact_ratio"]
crosswalk["exposure_weight"] = (prox_w * contact_w).clip(0.01, 1.0).round(4)


def get_agreed_uncertainty(row):
    cells = row["egms_cells"]
    dist = row["dist_to_edge_m"]
    slope = row["slope_mean_deg"]
    if cells >= 3 and dist <= 150:
        return "direct"
    if (cells >= 1 and dist <= 250) or (cells == 0 and dist <= 100 and slope >= 20):
        return "probable"
    return "indirect_or_uncertain"


crosswalk["uncertainty_category"] = crosswalk.apply(get_agreed_uncertainty, axis=1)

ordered_cols = ["slope_id", "edge_id"]
for extra_id in ["u", "v", "key"]:
    if extra_id in crosswalk.columns:
        ordered_cols.append(extra_id)

ordered_cols += [
    "uncertainty_category",
    "exposure_weight",
    "dist_to_edge_m",
    "contact_ratio",
    "p2_segment_id",
]
ordered_cols = [c for c in ordered_cols if c in crosswalk.columns]

links_df = (
    crosswalk[ordered_cols]
    .drop_duplicates(subset=["slope_id", "edge_id"])
    .sort_values(by=["exposure_weight", "slope_id"], ascending=[False, True])
    .reset_index(drop=True)
)
links_df["slope_id"] = links_df["slope_id"].astype(str)
links_df["edge_id"] = links_df["edge_id"].astype(str)

# -------------------------------------------------------------------------
# 4. Export data/shared/slope_edge_links.parquet si data/shared/slope_units.gpkg
# -------------------------------------------------------------------------
print("4/4 Export data/shared/slope_edge_links.parquet si slope_units.gpkg...")
parquet_out = os.path.join(SHARED_DIR, "slope_edge_links.parquet")
slope_units_out = os.path.join(SHARED_DIR, "slope_units.gpkg")
review_csv = os.path.join(OUT_DIR, "slope_edge_links_review.csv")
review_png = os.path.join(OUT_DIR, "harta_verificare_crosswalk.png")

try:
    links_df.to_parquet(parquet_out, index=False)
except ImportError as exc:
    raise ImportError(
        "Lipseste libraria 'pyarrow' pentru export .parquet. Ruleaza: pip install pyarrow"
    ) from exc

links_df.to_csv(review_csv, index=False)

# Pregatire strat canonic slope_units (EPSG:32635) cu slope_id str, H_A si has_historical_impact
su_export = slopes.to_crs("EPSG:32635").copy()
su_export["slope_id"] = su_export["slope_id"].astype(str)
su_export["H_A"] = su_export["morpho_index"].astype(float)
if "historical_hits" in su_export.columns:
    su_export["has_historical_impact"] = su_export["historical_hits"].fillna(0) > 0
else:
    su_export["has_historical_impact"] = False

if os.path.exists(slope_units_out):
    os.remove(slope_units_out)
su_export.to_file(slope_units_out, layer="slope_units", driver="GPKG")

fig, ax = plt.subplots(figsize=(14, 8))
slopes.plot(
    ax=ax,
    color="#e0e0e0",
    edgecolor="#aaaaaa",
    linewidth=0.2,
    label="Versanti exclusi (>250m)",
)
plausible_slopes.plot(
    ax=ax,
    color="#fdae61",
    edgecolor="#666666",
    linewidth=0.3,
    alpha=0.8,
    label="Versanti cu expunere plauzibila",
)
road_3844.plot(
    ax=ax,
    color="#333333",
    linewidth=1.2,
    alpha=0.5,
    label="Retea road_edges.gpkg",
)
exposed_edges = road_3844[road_3844["edge_id"].isin(links_df["edge_id"])]
exposed_edges.plot(
    ax=ax,
    color="#d7191c",
    linewidth=2.4,
    label="Arce expuse (in slope_edge_links)",
)
ax.set_title(
    "Verificare Crosswalk: Versanti (slope_id) -> Arcele Retelei Oficiale (road_edges.gpkg)"
)
ax.set_xlabel("Easting [m] (Stereo 70 / EPSG:3844)")
ax.set_ylabel("Northing [m] (Stereo 70 / EPSG:3844)")
ax.grid(True, linestyle="--", alpha=0.3)
plt.tight_layout()
plt.savefig(review_png, dpi=200)

print("\n=== REZUMAT CONTRACT PARTAJAT PERSON 2 ===")
print(f"slope_edge_links.parquet: {len(links_df)} legaturi | tipuri: {dict(links_df.dtypes)}")
print(f"slope_units.gpkg:         {len(su_export)} versanti | cu impact istoric: "
      f"{int(su_export['has_historical_impact'].sum())}")
print(links_df["uncertainty_category"].value_counts().to_string())

import heapq
import os
import re

import geopandas as gpd
import numpy as np
import rasterio
import requests
from rasterio.features import rasterize, shapes
from scipy.ndimage import label, uniform_filter
from shapely.geometry import LineString, shape
from shapely.ops import linemerge

OUT_DIR = os.path.join("data", "processed")
DEM_PATH = os.path.join(OUT_DIR, "dem_dn15_30m_3844.tif")
EGMS_PATH = os.path.join(OUT_DIR, "egms_l3_dn15_3844.gpkg")
edges_path = os.path.join(OUT_DIR, "dn15_edges_3844.gpkg")


def geom_union(gdf_or_gs):
    return gdf_or_gs.union_all() if hasattr(gdf_or_gs, "union_all") else gdf_or_gs.unary_union


# -------------------------------------------------------------------------
# 1. Descărcare și segmentare traseu DN15 (edge_id)
# -------------------------------------------------------------------------
if os.path.exists(edges_path):
    edges_gdf = gpd.read_file(edges_path)
    print(f"1/4 Traseu DN15 deja descărcat: {edges_path} ({len(edges_gdf)} segmente edge_id)")
else:
    print("1/4 Descărcare traseu DN15 din OpenStreetMap...")
    overpass_query = """
    [out:json][timeout:45];
    way["highway"~"trunk|primary"]["ref"](46.83,25.28,47.17,26.45);
    out body;
    >;
    out skel qt;
    """
    headers = {"User-Agent": "RealizeX3-DN15-LandslideAnalysis/1.0"}
    endpoints = [
        "https://overpass-api.de/api/interpreter",
        "https://overpass.private.coffee/api/interpreter",
        "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    ]
    osm_data = None
    for url in endpoints:
        try:
            resp = requests.post(url, data={"data": overpass_query}, headers=headers, timeout=45)
            resp.raise_for_status()
            osm_data = resp.json()
            break
        except Exception as e:
            print(f"   Server ocupat ({url}): {e}")

    if osm_data is None:
        raise RuntimeError(
            "Nu am putut descărca DN15 din Overpass API. Verifică internetul și reîncearcă."
        )

    nodes = {
        el["id"]: (el["lon"], el["lat"]) for el in osm_data["elements"] if el["type"] == "node"
    }
    ways = []
    for el in osm_data["elements"]:
        if el["type"] == "way" and "nodes" in el:
            ref = str(el.get("tags", {}).get("ref", ""))
            # Păstrăm strict DN15 (inclusiv DN15;E578), fără ramificațiile DN15B, DN15C etc.
            if re.search(r"(^|;|\s)DN15($|;|\s)", ref):
                coords = [nodes[nid] for nid in el["nodes"] if nid in nodes]
                if len(coords) >= 2:
                    ways.append(LineString(coords))

    if not ways:
        raise RuntimeError("Nu s-au găsit segmente cu ref=DN15 în răspunsul OpenStreetMap.")

    dn15_raw = gpd.GeoSeries(ways, crs="EPSG:4326").to_crs("EPSG:3844")
    merged_geom = linemerge(geom_union(dn15_raw))

    # Împărțire în segmente uniforme de ~250 m (edge_id)
    # ordonate Vest -> Est (Toplița -> Piatra Neamț)
    SEGMENT_LEN = 250.0
    lines = list(merged_geom.geoms) if merged_geom.geom_type == "MultiLineString" else [merged_geom]
    lines.sort(key=lambda g: g.centroid.x)

    segments = []
    for line in lines:
        n_segs = max(1, int(np.ceil(line.length / SEGMENT_LEN)))
        for i in range(n_segs):
            d0 = i * (line.length / n_segs)
            d1 = (i + 1) * (line.length / n_segs)
            pts = [
                line.interpolate(d) for d in np.linspace(d0, d1, max(2, int((d1 - d0) / 25) + 2))
            ]
            segments.append(LineString(pts))

    edges_gdf = gpd.GeoDataFrame(
        {"edge_id": np.arange(1, len(segments) + 1)}, geometry=segments, crs="EPSG:3844"
    )
    edges_gdf["length_m"] = edges_gdf.geometry.length.round(1)
    edges_gdf.to_file(edges_path, driver="GPKG")
    print(f"   -> Salvat: {edges_path} ({len(edges_gdf)} segmente edge_id)")

# -------------------------------------------------------------------------
# 2. Calcul parametri morfometrici (Pantă, Expoziție, TPI, TWI)
# -------------------------------------------------------------------------
print("2/4 Calcul indici morfometrici și hidrologie (Priority-Flood + D8)...")
with rasterio.open(DEM_PATH) as src:
    dem = src.read(1).astype(np.float64)
    profile = src.profile.copy()
    transform = src.transform
    nodata = src.nodata

valid_mask = np.isfinite(dem)
if nodata is not None:
    valid_mask &= dem != nodata

# Mască coridor de 2.5 km în jurul DN15 pentru delimitarea versanților
corridor_2500 = geom_union(edges_gdf.buffer(2500))
corridor_mask = (
    rasterize(
        [(corridor_2500, 1)], out_shape=dem.shape, transform=transform, fill=0, dtype=np.uint8
    ).astype(bool)
    & valid_mask
)

# Umplere depresiuni (Priority-Flood) + direcții de scurgere D8
rows, cols = dem.shape
filled = dem.copy()
visited = np.zeros((rows, cols), dtype=bool)
rec_r = np.full((rows, cols), -1, dtype=np.int32)
rec_c = np.full((rows, cols), -1, dtype=np.int32)
heap = []
pop_order = []

for r in range(rows):
    for c in range(cols):
        if not corridor_mask[r, c]:
            continue
        if (
            r == 0
            or r == rows - 1
            or c == 0
            or c == cols - 1
            or not np.all(
                corridor_mask[max(0, r - 1) : min(rows, r + 2), max(0, c - 1) : min(cols, c + 2)]
            )
        ):
            visited[r, c] = True
            heapq.heappush(heap, (filled[r, c], r, c))

neighbors = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
while heap:
    z, r, c = heapq.heappop(heap)
    pop_order.append((r, c))
    for dr, dc in neighbors:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and corridor_mask[nr, nc] and not visited[nr, nc]:
            visited[nr, nc] = True
            if filled[nr, nc] < z:
                filled[nr, nc] = z + 1e-4
            rec_r[nr, nc] = r
            rec_c[nr, nc] = c
            heapq.heappush(heap, (filled[nr, nc], nr, nc))

flow_acc = np.ones((rows, cols), dtype=np.float64)
for r, c in reversed(pop_order):
    rr, cc = rec_r[r, c], rec_c[r, c]
    if rr >= 0:
        flow_acc[rr, cc] += flow_acc[r, c]

cellsize = abs(transform.a)
dy, dx = np.gradient(filled, cellsize, cellsize)
dz_dy = -dy
slope_rad = np.arctan(np.hypot(dx, dz_dy))
slope_deg = np.degrees(slope_rad)
aspect_deg = (np.degrees(np.arctan2(-dx, -dz_dy)) + 360.0) % 360.0

elev_smooth = uniform_filter(filled, size=11, mode="nearest")
tpi = filled - elev_smooth

sca = flow_acc * cellsize
twi = np.log(sca / np.maximum(np.tan(slope_rad), 0.005))

metrics_path = os.path.join(OUT_DIR, "terrain_metrics_30m_3844.tif")
out_prof = profile.copy()
out_prof.update(count=4, dtype="float32", nodata=-9999.0)
with rasterio.open(metrics_path, "w", **out_prof) as dst:
    for idx, arr in enumerate([slope_deg, aspect_deg, tpi, twi], start=1):
        out_arr = np.where(corridor_mask, arr, -9999.0).astype(np.float32)
        dst.write(out_arr, idx)
print(f"   -> Salvat: {metrics_path}")

# -------------------------------------------------------------------------
# 3. Delimitare unități de versant (slope_id = semi-bazine hidrografice)
# -------------------------------------------------------------------------
print("3/4 Delimitare poligoane de versant (slope_id)...")
is_stream = (flow_acc >= 40) & corridor_mask
stream_links, _ = label(is_stream, structure=np.ones((3, 3), dtype=int))

basin_id = stream_links.copy()
stream_vx = np.zeros((rows, cols), dtype=np.float32)
stream_vy = np.zeros((rows, cols), dtype=np.float32)
stream_r = np.full((rows, cols), -1, dtype=np.int32)
stream_c = np.full((rows, cols), -1, dtype=np.int32)

for r in range(rows):
    for c in range(cols):
        if stream_links[r, c] > 0:
            rr, cc = rec_r[r, c], rec_c[r, c]
            stream_vx[r, c] = (cc - c) if cc >= 0 else 0.0
            stream_vy[r, c] = (rr - r) if rr >= 0 else 0.0
            stream_r[r, c] = r
            stream_c[r, c] = c

for r, c in pop_order:
    if basin_id[r, c] == 0:
        rr, cc = rec_r[r, c], rec_c[r, c]
        if rr >= 0 and basin_id[rr, cc] > 0:
            basin_id[r, c] = basin_id[rr, cc]
            stream_vx[r, c] = stream_vx[rr, cc]
            stream_vy[r, c] = stream_vy[rr, cc]
            stream_r[r, c] = stream_r[rr, cc]
            stream_c[r, c] = stream_c[rr, cc]

rel_x = np.arange(cols)[None, :] - stream_c
rel_y = np.arange(rows)[:, None] - stream_r
cross_prod = stream_vx * rel_y - stream_vy * rel_x
side = (cross_prod >= 0).astype(np.int32)

raw_su = np.where((basin_id > 0) & corridor_mask, basin_id * 2 + side, 0).astype(np.int32)

su_records = [
    {"raw_id": int(val), "geometry": shape(geom)}
    for geom, val in shapes(raw_su, mask=(raw_su > 0), transform=transform)
]
su_gdf = gpd.GeoDataFrame(su_records, crs="EPSG:3844")
su_gdf = su_gdf.dissolve(by="raw_id", as_index=False)

corridor_1500 = geom_union(edges_gdf.buffer(1500))
su_gdf = su_gdf[su_gdf.intersects(corridor_1500)].copy()
su_gdf["area_m2"] = su_gdf.geometry.area
su_gdf = su_gdf[su_gdf["area_m2"] >= 9000].reset_index(drop=True)
su_gdf["slope_id"] = np.arange(1, len(su_gdf) + 1)

# -------------------------------------------------------------------------
# 4. Statistici zonale (DEM + EGMS L3) și asociere cu DN15 (edge_id)
# -------------------------------------------------------------------------
print("4/4 Calcul statistici zonale (Relief + EGMS L3) și asociere cu DN15...")
su_raster = rasterize(
    [(geom, sid) for geom, sid in zip(su_gdf.geometry, su_gdf["slope_id"], strict=True)],
    out_shape=dem.shape,
    transform=transform,
    fill=0,
    dtype=np.int32,
)

flat_sid = su_raster.ravel()
valid_px = flat_sid > 0
sids = flat_sid[valid_px]
n_su = len(su_gdf) + 1


def zonal_mean(arr):
    sums = np.bincount(sids, weights=arr.ravel()[valid_px], minlength=n_su)
    cnts = np.bincount(sids, minlength=n_su)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(cnts > 0, sums / cnts, np.nan)[1:]


def zonal_max(arr):
    res = np.full(n_su, -np.inf)
    np.maximum.at(res, sids, arr.ravel()[valid_px])
    return np.where(np.isfinite(res[1:]), res[1:], np.nan)


su_gdf["elev_mean_m"] = zonal_mean(filled).round(1)
su_gdf["elev_max_m"] = zonal_max(filled).round(1)
su_gdf["slope_mean_deg"] = zonal_mean(slope_deg).round(2)
su_gdf["slope_max_deg"] = zonal_max(slope_deg).round(2)
su_gdf["tpi_mean_m"] = zonal_mean(tpi).round(2)
su_gdf["twi_mean"] = zonal_mean(twi).round(2)
su_gdf["twi_max"] = zonal_max(twi).round(2)

sin_asp = zonal_mean(np.sin(np.radians(aspect_deg)))
cos_asp = zonal_mean(np.cos(np.radians(aspect_deg)))
su_gdf["aspect_mean_deg"] = ((np.degrees(np.arctan2(sin_asp, cos_asp)) + 360.0) % 360.0).round(1)

egms_gdf = gpd.read_file(EGMS_PATH)
su_buffered = su_gdf[["slope_id", "geometry"]].copy()
su_buffered["geometry"] = su_buffered.geometry.buffer(50)

joined_egms = gpd.sjoin(egms_gdf, su_buffered, how="inner", predicate="within")
joined_egms["abs_vel_ew"] = joined_egms["vel_ew"].abs()
joined_egms["abs_vel_ud"] = joined_egms["vel_ud"].abs()

egms_stats = (
    joined_egms.groupby("slope_id")
    .agg(
        egms_cells=("vel_2d_mm_yr", "count"),
        vel_ew_mean=("vel_ew", "mean"),
        vel_ew_max_abs=("abs_vel_ew", "max"),
        vel_ud_mean=("vel_ud", "mean"),
        vel_ud_max_abs=("abs_vel_ud", "max"),
        vel_2d_mean=("vel_2d_mm_yr", "mean"),
        vel_2d_max=("vel_2d_mm_yr", "max"),
    )
    .reset_index()
)

su_gdf = su_gdf.merge(egms_stats, on="slope_id", how="left")
su_gdf["egms_cells"] = su_gdf["egms_cells"].fillna(0).astype(int)

su_gdf = gpd.sjoin_nearest(
    su_gdf, edges_gdf[["edge_id", "geometry"]], how="left", distance_col="dist_to_dn15_m"
).drop(columns=["index_right", "raw_id"], errors="ignore")
su_gdf = su_gdf.drop_duplicates(subset=["slope_id"]).reset_index(drop=True)
su_gdf["dist_to_dn15_m"] = su_gdf["dist_to_dn15_m"].round(1)

cols_order = [
    "slope_id",
    "edge_id",
    "dist_to_dn15_m",
    "area_m2",
    "elev_mean_m",
    "elev_max_m",
    "slope_mean_deg",
    "slope_max_deg",
    "aspect_mean_deg",
    "tpi_mean_m",
    "twi_mean",
    "twi_max",
    "egms_cells",
    "vel_ew_mean",
    "vel_ew_max_abs",
    "vel_ud_mean",
    "vel_ud_max_abs",
    "vel_2d_mean",
    "vel_2d_max",
    "geometry",
]
su_gdf = su_gdf[cols_order]

hillslopes_path = os.path.join(OUT_DIR, "hillslopes_dn15_3844.gpkg")
summary_csv_path = os.path.join(OUT_DIR, "dn15_baseline_summary.csv")
su_gdf.to_file(hillslopes_path, driver="GPKG")
su_gdf.drop(columns=["geometry"]).to_csv(summary_csv_path, index=False)

print(f"   -> Salvat hartă versanți: {hillslopes_path} ({len(su_gdf)} unități slope_id)")
print(f"   -> Salvat tabel sumar:    {summary_csv_path}")

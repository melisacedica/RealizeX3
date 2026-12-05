"""Sentinel-1 EGMS Level 2B (LOS) & Level 3 (Vertical / East-West) ingestion and QA filtering."""

from __future__ import annotations

import io
import json
import os
import re
import zipfile
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pandas as pd

EGMSProduct = Literal["L2B_LOS", "L3_VERTICAL", "L3_EAST_WEST", "L3_COMBINED_2D"]

# GRS80 / EPSG:3035 (ETRS89-LAEA) constants
_GRS80_A = 6378137.0
_GRS80_F = 1.0 / 298.257222101
_GRS80_E2 = 2.0 * _GRS80_F - _GRS80_F**2
_GRS80_E = float(np.sqrt(_GRS80_E2))
_LAEA_PHI0 = float(np.radians(52.0))
_LAEA_LAM0 = float(np.radians(10.0))
_LAEA_FE = 4321000.0
_LAEA_FN = 3210000.0

_EPOCH_COL_RE = re.compile(r"^(?:D)?((?:19|20)\d{2})-?(\d{2})-?(\d{2})$")
_TILE_ID_RE = re.compile(r"(E\d{2}N\d{2})", re.IGNORECASE)
_L2B_TRACK_RE = re.compile(r"_L2B_(\d{3})_", re.IGNORECASE)
_SUPPORTED_SUFFIXES = (".csv", ".csv.gz", ".gz", ".zip", ".parquet")


def _authalic_q(sin_phi: np.ndarray) -> np.ndarray:
    e = _GRS80_E
    e2 = _GRS80_E2
    es = np.clip(e * sin_phi, -0.999999, 0.999999)
    return (1.0 - e2) * (
        sin_phi / (1.0 - e2 * sin_phi**2) - (0.5 / e) * np.log((1.0 - es) / (1.0 + es))
    )


def _laea_constants() -> tuple[float, float, float, float]:
    qp = float(_authalic_q(np.array(1.0)))
    sin_phi0 = np.sin(_LAEA_PHI0)
    q0 = float(_authalic_q(np.array(sin_phi0)))
    beta0 = float(np.arcsin(np.clip(q0 / qp, -1.0, 1.0)))
    rq = _GRS80_A * float(np.sqrt(qp / 2.0))
    m0 = float(np.cos(_LAEA_PHI0) / np.sqrt(1.0 - _GRS80_E2 * sin_phi0**2))
    d_scale = _GRS80_A * m0 / (rq * float(np.cos(beta0)))
    return qp, beta0, rq, d_scale


_QP, _BETA0, _RQ, _D_SCALE = _laea_constants()


def _dates_to_days_diff(dates: pd.DatetimeIndex) -> np.ndarray:
    """Return consecutive intervals in days, safe across pandas 2.x/3.x datetime resolutions."""
    if len(dates) < 2:
        return np.array([], dtype=float)
    secs = dates.to_numpy(dtype="datetime64[s]").astype(np.int64)
    return np.diff(secs) / 86400.0


def wgs84_to_epsg3035(
    lon: np.ndarray | float,
    lat: np.ndarray | float,
) -> tuple[np.ndarray, np.ndarray]:
    """Convert WGS84 longitude/latitude (degrees) to ETRS89-LAEA (EPSG:3035) meters."""
    lon_arr = np.asarray(lon, dtype=float)
    lat_arr = np.asarray(lat, dtype=float)
    phi = np.radians(lat_arr)
    lam = np.radians(lon_arr)

    q = _authalic_q(np.sin(phi))
    beta = np.arcsin(np.clip(q / _QP, -1.0, 1.0))

    sin_b0, cos_b0 = np.sin(_BETA0), np.cos(_BETA0)
    sin_b, cos_b = np.sin(beta), np.cos(beta)
    dl = lam - _LAEA_LAM0

    denom = 1.0 + sin_b0 * sin_b + cos_b0 * cos_b * np.cos(dl)
    b_factor = _RQ * np.sqrt(2.0 / np.maximum(denom, 1e-12))

    easting = _LAEA_FE + (b_factor * _D_SCALE) * cos_b * np.sin(dl)
    northing = _LAEA_FN + (b_factor / _D_SCALE) * (cos_b0 * sin_b - sin_b0 * cos_b * np.cos(dl))
    return easting, northing


def epsg3035_to_wgs84(
    easting: np.ndarray | float,
    northing: np.ndarray | float,
) -> tuple[np.ndarray, np.ndarray]:
    """Convert ETRS89-LAEA (EPSG:3035) easting/northing (meters) to WGS84 lon/lat (degrees)."""
    e_arr = np.asarray(easting, dtype=float)
    n_arr = np.asarray(northing, dtype=float)
    dx = e_arr - _LAEA_FE
    dy = n_arr - _LAEA_FN

    rho = np.hypot(dx / _D_SCALE, _D_SCALE * dy)
    safe_rho = np.where(rho > 1e-9, rho, 1.0)
    ce = 2.0 * np.arcsin(np.clip(rho / (2.0 * _RQ), -1.0, 1.0))

    sin_b0, cos_b0 = np.sin(_BETA0), np.cos(_BETA0)
    sin_ce, cos_ce = np.sin(ce), np.cos(ce)

    sin_beta = cos_ce * sin_b0 + (_D_SCALE * dy * sin_ce * cos_b0) / safe_rho
    beta = np.where(rho > 1e-9, np.arcsin(np.clip(sin_beta, -1.0, 1.0)), _BETA0)

    num = dx * sin_ce
    den = _D_SCALE * rho * cos_b0 * cos_ce - (_D_SCALE**2) * dy * sin_b0 * sin_ce
    lam = np.where(rho > 1e-9, _LAEA_LAM0 + np.arctan2(num, den), _LAEA_LAM0)

    # Snyder inverse authalic latitude series (GRS80)
    e2 = _GRS80_E2
    e4 = e2 * e2
    e6 = e4 * e2
    c1 = e2 / 3.0 + 31.0 * e4 / 180.0 + 517.0 * e6 / 5040.0
    c2 = 23.0 * e4 / 360.0 + 251.0 * e6 / 3780.0
    c3 = 761.0 * e6 / 45360.0
    phi = beta + c1 * np.sin(2.0 * beta) + c2 * np.sin(4.0 * beta) + c3 * np.sin(6.0 * beta)

    return np.degrees(lam), np.degrees(phi)


def compute_egms_tiles_for_bbox(bbox_wgs84: tuple[float, float, float, float]) -> list[str]:
    """Return sorted 100 km EGMS tile IDs (e.g. ``E55N27``) intersecting a WGS84 bbox."""
    west, south, east, north = bbox_wgs84
    lons = np.linspace(west, east, 7)
    lats = np.linspace(south, north, 7)
    grid_lon, grid_lat = np.meshgrid(lons, lats)
    e_vals, n_vals = wgs84_to_epsg3035(grid_lon.ravel(), grid_lat.ravel())

    e_min = int(np.floor(e_vals.min() / 100_000.0))
    e_max = int(np.floor(e_vals.max() / 100_000.0))
    n_min = int(np.floor(n_vals.min() / 100_000.0))
    n_max = int(np.floor(n_vals.max() / 100_000.0))
    return sorted(
        f"E{ex:02d}N{ny:02d}"
        for ex in range(e_min, e_max + 1)
        for ny in range(n_min, n_max + 1)
    )


@dataclass(frozen=True)
class EGMSQualityConfig:
    """Quality-filtering thresholds for EGMS persistent/distributed scatterers."""

    min_coherence: float = 0.70
    min_valid_epochs: int = 100
    max_rmse_mm: float = 5.0
    start_date: str = "2020-01-01"
    end_date: str = "2025-12-31"


def extract_epoch_columns(columns: pd.Index | list[str]) -> tuple[list[str], pd.DatetimeIndex]:
    """Identify EGMS acquisition date columns and return them sorted chronologically."""
    pairs: list[tuple[pd.Timestamp, str]] = []
    for col in columns:
        col_str = str(col).strip()
        match = _EPOCH_COL_RE.match(col_str)
        if not match:
            continue
        date_str = "".join(match.groups())
        ts = pd.to_datetime(date_str, format="%Y%m%d", errors="coerce")
        if pd.notna(ts):
            pairs.append((ts, str(col)))

    pairs.sort(key=lambda item: item[0])
    sorted_cols = [col for _, col in pairs]
    sorted_dates = pd.DatetimeIndex([ts for ts, _ in pairs], name="date")
    return sorted_cols, sorted_dates


def discover_egms_files(egms_dir: Path | str) -> list[Path]:
    """Find EGMS CSV/ZIP/Parquet files inside ``egms_dir`` (ignoring hidden and demo files)."""
    root = Path(egms_dir)
    if not root.exists():
        return []
    files: list[Path] = []
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.name.startswith(".") or p.name.startswith("demo_"):
            continue
        lower = p.name.lower()
        if any(lower.endswith(sfx) for sfx in _SUPPORTED_SUFFIXES):
            files.append(p)
    return files


def _infer_product_from_name(path: Path, default: EGMSProduct) -> EGMSProduct:
    upper = path.name.upper()
    if "_UD_" in upper or "_U_" in upper or "VERTICAL" in upper:
        return "L3_VERTICAL"
    if "_EW_" in upper or "_E_" in upper or "EAST_WEST" in upper or "EASTWEST" in upper:
        return "L3_EAST_WEST"
    if "_L2B_" in upper or "LOS" in upper:
        return "L2B_LOS"
    return default


def _filter_files_for_bbox(
    files: list[Path],
    bbox_wgs84: tuple[float, float, float, float] | None,
) -> list[Path]:
    """Skip 100 km tile files whose filename tile ID cannot intersect ``bbox_wgs84``."""
    if bbox_wgs84 is None or len(files) <= 1:
        return files
    valid_tiles = set(compute_egms_tiles_for_bbox(bbox_wgs84))
    kept: list[Path] = []
    for p in files:
        m = _TILE_ID_RE.search(p.name)
        if m is None or m.group(1).upper() in valid_tiles:
            kept.append(p)
    return kept


def _standardize_columns(df: pd.DataFrame, product: EGMSProduct) -> pd.DataFrame:
    alias_map = {
        "latitude": "lat",
        "longitude": "lon",
        "mean_vel": "mean_velocity",
        "vel": "mean_velocity",
        "rmse_ts": "rmse",
        "height_ortho": "height",
        "coherence": "temporal_coherence",
        "temp_coherence": "temporal_coherence",
    }
    rename: dict[str, str] = {}
    existing_lower = {str(c).lower(): str(c) for c in df.columns}
    for col in df.columns:
        low = str(col).strip().lower()
        target = alias_map.get(low, low)
        if not _EPOCH_COL_RE.match(str(col).strip()) and (
            target not in existing_lower or low == target
        ):
            rename[str(col)] = target
    out = df.rename(columns=rename).copy()

    if "easting" in out.columns and "northing" in out.columns:
        if "lon" not in out.columns or "lat" not in out.columns:
            lon_v, lat_v = epsg3035_to_wgs84(out["easting"].to_numpy(), out["northing"].to_numpy())
            out["lon"] = lon_v
            out["lat"] = lat_v
    elif "lon" in out.columns and "lat" in out.columns:
        e_v, n_v = wgs84_to_epsg3035(out["lon"].to_numpy(), out["lat"].to_numpy())
        out["easting"] = e_v
        out["northing"] = n_v

    if "pid" not in out.columns:
        out["pid"] = [f"EGMS_{i:06d}" for i in range(len(out))]
    out["pid"] = out["pid"].astype(str)
    if "product" not in out.columns:
        out["product"] = product
    return out


def _clip_chunk_to_bbox(
    chunk: pd.DataFrame,
    bbox_wgs84: tuple[float, float, float, float] | None,
) -> pd.DataFrame:
    if bbox_wgs84 is None or chunk.empty:
        return chunk

    west, south, east, north = bbox_wgs84
    cols_lower = {str(c).strip().lower(): str(c) for c in chunk.columns}

    lon_col = cols_lower.get("lon") or cols_lower.get("longitude")
    lat_col = cols_lower.get("lat") or cols_lower.get("latitude")
    if lon_col and lat_col:
        mask = (
            (chunk[lon_col] >= west)
            & (chunk[lon_col] <= east)
            & (chunk[lat_col] >= south)
            & (chunk[lat_col] <= north)
        )
        return chunk.loc[mask].copy()

    e_col = cols_lower.get("easting")
    n_col = cols_lower.get("northing")
    if e_col and n_col:
        lons = np.linspace(west, east, 5)
        lats = np.linspace(south, north, 5)
        glon, glat = np.meshgrid(lons, lats)
        eb, nb = wgs84_to_epsg3035(glon.ravel(), glat.ravel())
        pad = 2000.0
        pre = (
            (chunk[e_col] >= eb.min() - pad)
            & (chunk[e_col] <= eb.max() + pad)
            & (chunk[n_col] >= nb.min() - pad)
            & (chunk[n_col] <= nb.max() + pad)
        )
        sub = chunk.loc[pre]
        if sub.empty:
            return sub
        lon_v, lat_v = epsg3035_to_wgs84(sub[e_col].to_numpy(), sub[n_col].to_numpy())
        mask = (lon_v >= west) & (lon_v <= east) & (lat_v >= south) & (lat_v <= north)
        sub = sub.loc[mask].copy()
        sub["lon"] = lon_v[mask]
        sub["lat"] = lat_v[mask]
        return sub

    raise ValueError("EGMS file lacks both (lon, lat) and (easting, northing) coordinate columns.")


def _read_csv_stream_clipped(
    stream: Any,
    product: EGMSProduct,
    bbox_wgs84: tuple[float, float, float, float] | None,
    chunksize: int,
    compression: str | None = "infer",
) -> pd.DataFrame:
    kept: list[pd.DataFrame] = []
    reader = pd.read_csv(stream, chunksize=chunksize, compression=compression, low_memory=False)
    for chunk in reader:
        clipped = _clip_chunk_to_bbox(chunk, bbox_wgs84)
        if not clipped.empty:
            kept.append(_standardize_columns(clipped, product))
    if not kept:
        return pd.DataFrame()
    return pd.concat(kept, ignore_index=True)


def _load_single_egms_file(
    file_path: Path,
    product: EGMSProduct,
    bbox_wgs84: tuple[float, float, float, float] | None,
    chunksize: int,
) -> pd.DataFrame:
    inferred_product = _infer_product_from_name(file_path, product)
    lower = file_path.name.lower()

    if lower.endswith(".parquet"):
        df = pd.read_parquet(file_path)
        clipped = _clip_chunk_to_bbox(df, bbox_wgs84)
        return _standardize_columns(clipped, inferred_product)

    if lower.endswith(".zip"):
        frames: list[pd.DataFrame] = []
        with zipfile.ZipFile(file_path, "r") as zf:
            csv_members = [
                m for m in zf.namelist() if m.lower().endswith(".csv") and not m.startswith("__")
            ]
            if not csv_members:
                raise ValueError(f"No CSV files found inside EGMS zip archive: {file_path}")
            for member in csv_members:
                with zf.open(member) as raw_fh:
                    text_fh = io.TextIOWrapper(raw_fh, encoding="utf-8", errors="replace")
                    part = _read_csv_stream_clipped(
                        text_fh, inferred_product, bbox_wgs84, chunksize, compression=None
                    )
                    if not part.empty:
                        frames.append(part)
        return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()

    return _read_csv_stream_clipped(file_path, inferred_product, bbox_wgs84, chunksize)


def load_egms_points(
    path: Path | str,
    product: EGMSProduct = "L2B_LOS",
    bbox_wgs84: tuple[float, float, float, float] | None = None,
    chunksize: int = 50_000,
) -> pd.DataFrame:
    """Load EGMS displacement CSV/ZIP/Parquet (file or directory) and clip to the Bicaz AOI."""
    target = Path(path)
    if not target.exists():
        raise FileNotFoundError(f"EGMS path does not exist: {target}")

    files = discover_egms_files(target) if target.is_dir() else [target]
    if target.is_dir():
        files = _filter_files_for_bbox(files, bbox_wgs84)
    if not files:
        tiles = compute_egms_tiles_for_bbox(bbox_wgs84) if bbox_wgs84 else ["E55N27", "E55N28"]
        raise FileNotFoundError(
            f"No EGMS files (.csv/.csv.gz/.zip/.parquet) found in {target}. "
            f"Download tiles {tiles} from https://egms.land.copernicus.eu/ into {target}."
        )

    parts: list[pd.DataFrame] = []
    for file_path in files:
        df_part = _load_single_egms_file(file_path, product, bbox_wgs84, chunksize)
        if not df_part.empty:
            df_part["source_file"] = file_path.name
            parts.append(df_part)

    if not parts:
        return pd.DataFrame()
    return pd.concat(parts, ignore_index=True)


def infer_l2b_track_and_orbit(
    file_path: Path | str,
    df: pd.DataFrame | None = None,
) -> tuple[str, str]:
    """Infer Sentinel-1 L2B relative orbit track ID and pass direction (``ASC``/``DESC``)."""
    name = Path(file_path).name
    m = _L2B_TRACK_RE.search(name)
    track = m.group(1) if m else "unknown"

    orbit = "UNKNOWN"
    if df is not None and not df.empty:
        if "los_east" in df.columns and df["los_east"].notna().any():
            med_e = float(pd.to_numeric(df["los_east"], errors="coerce").median())
            orbit = "ASC" if med_e < 0.0 else "DESC"
        elif "track_angle" in df.columns and df["track_angle"].notna().any():
            med_ang = float(pd.to_numeric(df["track_angle"], errors="coerce").median())
            orbit = "ASC" if med_ang > 270.0 or med_ang < 90.0 else "DESC"
    return track, orbit


def load_egms_by_product(
    path: Path | str,
    bbox_wgs84: tuple[float, float, float, float] | None = None,
    chunksize: int = 50_000,
    products: Sequence[EGMSProduct] | None = None,
) -> dict[EGMSProduct, pd.DataFrame]:
    """Load EGMS files grouped separately by product level (L2B, L3_VERTICAL, L3_EAST_WEST)."""
    target = Path(path)
    if not target.exists():
        raise FileNotFoundError(f"EGMS path does not exist: {target}")

    files = discover_egms_files(target) if target.is_dir() else [target]
    if target.is_dir():
        files = _filter_files_for_bbox(files, bbox_wgs84)
    allowed_products = set(products) if products is not None else None
    if allowed_products is not None:
        files = [
            p for p in files if _infer_product_from_name(p, "L2B_LOS") in allowed_products
        ]
    if not files:
        tiles = compute_egms_tiles_for_bbox(bbox_wgs84) if bbox_wgs84 else ["E55N27", "E55N28"]
        raise FileNotFoundError(
            f"No EGMS files (.csv/.csv.gz/.zip/.parquet) found in {target} matching {tiles}."
        )

    grouped_parts: dict[EGMSProduct, list[pd.DataFrame]] = {}
    for file_path in files:
        prod = _infer_product_from_name(file_path, "L2B_LOS")
        df_part = _load_single_egms_file(file_path, prod, bbox_wgs84, chunksize)
        if not df_part.empty:
            df_part["source_file"] = file_path.name
            grouped_parts.setdefault(prod, []).append(df_part)

    out: dict[EGMSProduct, pd.DataFrame] = {}
    for prod, parts in grouped_parts.items():
        merged = pd.concat(parts, ignore_index=True)
        if "pid" in merged.columns:
            merged = merged.drop_duplicates(subset=["pid"], keep="first").reset_index(drop=True)
        out[prod] = merged
    return out


def _geometry_wkbs_wgs84(gdf: Any, buffer_m: float) -> list[bytes]:
    metric = gdf.to_crs("EPSG:3844") if (gdf.crs is None or gdf.crs.is_geographic) else gdf.copy()
    if buffer_m > 0:
        # Simplify raster-staircase polygons before buffering (+25 m margin keeps superset)
        geom = metric.geometry.simplify(25.0, preserve_topology=True).buffer(
            float(buffer_m) + 25.0, quad_segs=4
        )
    else:
        geom = metric.geometry.simplify(10.0, preserve_topology=True)
    wgs = geom.to_crs("EPSG:4326")
    return [g.wkb for g in wgs.values if g is not None and not g.is_empty]


def _filter_l2b_chunk(
    chunk: pd.DataFrame,
    bbox_wgs84: tuple[float, float, float, float] | None,
    qa: EGMSQualityConfig,
    poly_tree: Any,
    extra_tree: Any | None,
) -> tuple[pd.DataFrame, int, int]:
    from shapely import points as shp_points

    clipped = _clip_chunk_to_bbox(chunk, bbox_wgs84)
    n_raw = int(len(clipped))
    if clipped.empty:
        return clipped, 0, 0

    cols_lower = {str(c).strip().lower(): str(c) for c in clipped.columns}
    mask = pd.Series(True, index=clipped.index)
    coh_col = cols_lower.get("temporal_coherence") or cols_lower.get("coherence")
    if coh_col and clipped[coh_col].notna().any():
        mask &= pd.to_numeric(clipped[coh_col], errors="coerce") >= qa.min_coherence
    rmse_col = cols_lower.get("rmse_ts") or cols_lower.get("rmse")
    if rmse_col and clipped[rmse_col].notna().any():
        mask &= pd.to_numeric(clipped[rmse_col], errors="coerce") <= qa.max_rmse_mm

    qa_sub = clipped.loc[mask]
    n_qa = int(len(qa_sub))
    if qa_sub.empty:
        return qa_sub, n_raw, 0

    std_sub = _standardize_columns(qa_sub, "L2B_LOS")
    pts = shp_points(std_sub["lon"].to_numpy(dtype=float), std_sub["lat"].to_numpy(dtype=float))
    keep_idx = set(poly_tree.query(pts, predicate="intersects")[0].tolist())
    if extra_tree is not None:
        keep_idx.update(extra_tree.query(pts, predicate="intersects")[0].tolist())
    if not keep_idx:
        return std_sub.iloc[0:0], n_raw, n_qa

    kept = std_sub.iloc[sorted(keep_idx)].copy().reset_index(drop=True)
    return kept, n_raw, n_qa


def _process_single_l2b_archive(
    task: tuple[
        str,
        list[bytes],
        list[bytes],
        tuple[float, float, float, float] | None,
        EGMSQualityConfig,
        int,
    ],
) -> tuple[str, pd.DataFrame | None, int, int]:
    from shapely import from_wkb
    from shapely.strtree import STRtree

    fp_str, poly_wkbs, extra_wkbs, bbox_wgs84, qa, chunksize = task
    fp = Path(fp_str)
    track, _ = infer_l2b_track_and_orbit(fp)
    poly_tree = STRtree([from_wkb(b) for b in poly_wkbs])
    extra_tree = STRtree([from_wkb(b) for b in extra_wkbs]) if extra_wkbs else None

    parts: list[pd.DataFrame] = []
    n_raw_bbox = 0
    n_qa_bbox = 0
    lower = fp.name.lower()

    if lower.endswith(".parquet"):
        df_raw = pd.read_parquet(fp)
        kept, nr, nq = _filter_l2b_chunk(df_raw, bbox_wgs84, qa, poly_tree, extra_tree)
        n_raw_bbox += nr
        n_qa_bbox += nq
        if not kept.empty:
            kept["source_file"] = fp.name
            parts.append(kept)
    elif lower.endswith(".zip"):
        with zipfile.ZipFile(fp, "r") as zf:
            csv_members = [
                m for m in zf.namelist() if m.lower().endswith(".csv") and not m.startswith("__")
            ]
            for member in csv_members:
                with zf.open(member) as raw_fh:
                    text_fh = io.TextIOWrapper(raw_fh, encoding="utf-8", errors="replace")
                    for chunk in pd.read_csv(
                        text_fh, chunksize=chunksize, compression=None, low_memory=False
                    ):
                        kept, nr, nq = _filter_l2b_chunk(
                            chunk, bbox_wgs84, qa, poly_tree, extra_tree
                        )
                        n_raw_bbox += nr
                        n_qa_bbox += nq
                        if not kept.empty:
                            kept["source_file"] = fp.name
                            parts.append(kept)
    else:
        for chunk in pd.read_csv(fp, chunksize=chunksize, compression="infer", low_memory=False):
            kept, nr, nq = _filter_l2b_chunk(chunk, bbox_wgs84, qa, poly_tree, extra_tree)
            n_raw_bbox += nr
            n_qa_bbox += nq
            if not kept.empty:
                kept["source_file"] = fp.name
                parts.append(kept)

    merged = pd.concat(parts, ignore_index=True) if parts else None
    return track, merged, n_raw_bbox, n_qa_bbox


def load_l2b_tracks_for_geometries(
    egms_dir: Path | str,
    polygons_gdf: Any,
    bbox_wgs84: tuple[float, float, float, float] | None = None,
    qa: EGMSQualityConfig | None = None,
    boundary_buffer_m: float = 50.0,
    extra_points_gdf: Any | None = None,
    extra_buffer_m: float = 250.0,
    cache_dir: Path | str | None = None,
    chunksize: int = 50_000,
) -> tuple[dict[str, pd.DataFrame], dict[str, Any]]:
    """Stream EGMS L2B archives per track and retain scatterers intersecting geometries."""
    qa = qa or EGMSQualityConfig()
    target = Path(egms_dir)
    if not target.exists():
        raise FileNotFoundError(f"EGMS path does not exist: {target}")

    all_files = discover_egms_files(target) if target.is_dir() else [target]
    l2b_files = [p for p in all_files if _infer_product_from_name(p, "L2B_LOS") == "L2B_LOS"]
    if not l2b_files:
        return {}, {"n_files": 0, "n_raw_bbox": 0, "n_qa_bbox": 0, "tracks": {}, "cache_hit": False}

    file_sig = [
        [p.name, p.stat().st_size, p.stat().st_mtime_ns]
        for p in sorted(l2b_files, key=lambda item: item.name)
    ]
    fingerprint = {
        "files": file_sig,
        "bbox_wgs84": [round(float(x), 6) for x in bbox_wgs84] if bbox_wgs84 else None,
        "qa": {
            "min_coherence": qa.min_coherence,
            "min_valid_epochs": qa.min_valid_epochs,
            "max_rmse_mm": qa.max_rmse_mm,
            "start_date": qa.start_date,
            "end_date": qa.end_date,
        },
        "boundary_buffer_m": float(boundary_buffer_m),
        "extra_buffer_m": float(extra_buffer_m),
        "n_polygons": int(len(polygons_gdf)),
        "n_extra_points": int(len(extra_points_gdf)) if extra_points_gdf is not None else 0,
    }

    cache_path = Path(cache_dir) if cache_dir is not None else None
    summary_file = cache_path / "l2b_scan_summary.json" if cache_path is not None else None
    if summary_file is not None and summary_file.exists():
        try:
            cached_summary = json.loads(summary_file.read_text(encoding="utf-8"))
            if cached_summary.get("fingerprint") == fingerprint:
                track_names = list(cached_summary.get("tracks", {}).keys())
                cached_tracks: dict[str, pd.DataFrame] = {}
                all_exist = True
                for tr in track_names:
                    pq = cache_path / f"l2b_track_{tr}.parquet"
                    if not pq.exists():
                        all_exist = False
                        break
                    cached_tracks[tr] = pd.read_parquet(pq)
                if all_exist:
                    cached_summary["cache_hit"] = True
                    return cached_tracks, cached_summary
        except (OSError, ValueError, KeyError):
            pass

    poly_wkbs = _geometry_wkbs_wgs84(polygons_gdf, boundary_buffer_m)
    extra_wkbs = (
        _geometry_wkbs_wgs84(extra_points_gdf, extra_buffer_m)
        if extra_points_gdf is not None and len(extra_points_gdf) > 0
        else []
    )

    by_track_parts: dict[str, list[pd.DataFrame]] = {}
    n_raw_bbox = 0
    n_qa_bbox = 0

    tasks = [
        (str(fp), poly_wkbs, extra_wkbs, bbox_wgs84, qa, chunksize) for fp in l2b_files
    ]
    if len(tasks) > 2:
        max_workers = min(8, os.cpu_count() or 4, len(tasks))
        with ProcessPoolExecutor(max_workers=max_workers) as pool:
            results = list(pool.map(_process_single_l2b_archive, tasks))
    else:
        results = [_process_single_l2b_archive(t) for t in tasks]

    for track, df_part, nr, nq in results:
        n_raw_bbox += nr
        n_qa_bbox += nq
        if df_part is not None and not df_part.empty:
            by_track_parts.setdefault(track, []).append(df_part)

    tracks_out: dict[str, pd.DataFrame] = {}
    track_stats: dict[str, dict[str, Any]] = {}
    for tr, parts in sorted(by_track_parts.items()):
        merged = pd.concat(parts, ignore_index=True)
        if "pid" in merged.columns:
            merged = merged.drop_duplicates(subset=["pid"], keep="first").reset_index(drop=True)
        filtered = quality_filter_egms(merged, qa=qa)
        if filtered.empty:
            continue
        _, orbit = infer_l2b_track_and_orbit(f"EGMS_L2b_{tr}_x.zip", filtered)
        filtered["track"] = tr
        filtered["orbit"] = orbit
        tracks_out[tr] = filtered
        ep_cols, ep_dates = extract_epoch_columns(filtered.columns)
        track_stats[tr] = {
            "orbit": orbit,
            "n_points_kept": int(len(filtered)),
            "n_epochs": int(len(ep_cols)),
            "start_date": ep_dates.min().strftime("%Y-%m-%d") if len(ep_dates) else None,
            "end_date": ep_dates.max().strftime("%Y-%m-%d") if len(ep_dates) else None,
            "median_coherence": (
                round(float(filtered["temporal_coherence"].median()), 3)
                if "temporal_coherence" in filtered.columns
                else None
            ),
            "median_rmse_mm": (
                round(float(filtered["rmse"].median()), 3) if "rmse" in filtered.columns else None
            ),
        }

    summary = {
        "fingerprint": fingerprint,
        "n_files": len(l2b_files),
        "n_raw_bbox": int(n_raw_bbox),
        "n_qa_bbox": int(n_qa_bbox),
        "n_kept_near_geometries": int(sum(len(df) for df in tracks_out.values())),
        "tracks": track_stats,
        "cache_hit": False,
    }

    if cache_path is not None:
        cache_path.mkdir(parents=True, exist_ok=True)
        for tr, df_tr in tracks_out.items():
            df_tr.to_parquet(cache_path / f"l2b_track_{tr}.parquet", index=False)
        (cache_path / "l2b_scan_summary.json").write_text(
            json.dumps(summary, indent=2), encoding="utf-8"
        )

    return tracks_out, summary


def combine_l3_vertical_east_west(
    l3_u: pd.DataFrame,
    l3_e: pd.DataFrame,
) -> pd.DataFrame:
    """Combine matched EGMS L3 Vertical (U) and East-West (E) into 2D along-motion vectors."""
    u_cols, u_dates = extract_epoch_columns(l3_u.columns)
    e_cols, _ = extract_epoch_columns(l3_e.columns)
    e_col_set = set(e_cols)
    common_cols = [c for c, _ in zip(u_cols, u_dates, strict=True) if c in e_col_set]
    if not common_cols:
        raise ValueError("L3 Vertical and L3 East-West tables share no common epoch columns.")

    u_meta_cols = [c for c in l3_u.columns if c not in set(u_cols)]
    u_meta = l3_u[u_meta_cols].drop_duplicates(subset=["pid"]).set_index("pid")
    e_meta_keep = [
        c for c in ("pid", "mean_velocity", "acceleration", "rmse") if c in l3_e.columns
    ]
    e_meta = l3_e[e_meta_keep].drop_duplicates(subset=["pid"]).set_index("pid")

    common_pids = u_meta.index.intersection(e_meta.index)
    if common_pids.empty:
        raise ValueError("No matching pixel IDs (pid) found between L3 Vertical and East-West.")

    u_sub = u_meta.loc[common_pids].copy()
    e_sub = e_meta.loc[common_pids]

    vel_u = pd.to_numeric(u_sub["mean_velocity"], errors="coerce").fillna(0.0).to_numpy()
    vel_e = pd.to_numeric(e_sub["mean_velocity"], errors="coerce").fillna(0.0).to_numpy()
    vel_2d = np.hypot(vel_u, vel_e)

    rmse_u = (
        pd.to_numeric(u_sub["rmse"], errors="coerce").fillna(2.0).to_numpy()
        if "rmse" in u_sub.columns
        else np.full(len(common_pids), 2.0)
    )
    rmse_e = (
        pd.to_numeric(e_sub["rmse"], errors="coerce").fillna(2.0).to_numpy()
        if "rmse" in e_sub.columns
        else np.full(len(common_pids), 2.0)
    )

    u_ts = l3_u.set_index("pid").loc[common_pids, common_cols].apply(pd.to_numeric, errors="coerce")
    e_ts = l3_e.set_index("pid").loc[common_pids, common_cols].apply(pd.to_numeric, errors="coerce")
    du_mat = u_ts.to_numpy(dtype=float)
    de_mat = e_ts.to_numpy(dtype=float)

    active = vel_2d >= 1.0
    safe_v2d = np.where(active, vel_2d, 1.0)[:, None]
    proj_2d = -(vel_u[:, None] * du_mat + vel_e[:, None] * de_mat) / safe_v2d
    combined_ts = np.where(active[:, None], proj_2d, du_mat)

    u_sub = u_sub.reset_index()
    u_sub["vel_u"] = np.round(vel_u, 2)
    u_sub["vel_e"] = np.round(vel_e, 2)
    u_sub["vel_2d"] = np.round(vel_2d, 2)
    u_sub["rmse_u"] = np.round(rmse_u, 2)
    u_sub["rmse_e"] = np.round(rmse_e, 2)
    u_sub["rmse"] = np.round(np.maximum(rmse_u, rmse_e), 2)
    if "acceleration" in u_sub.columns:
        u_sub["acc_u"] = pd.to_numeric(u_sub["acceleration"], errors="coerce")
    if "acceleration" in e_sub.columns:
        u_sub["acc_e"] = pd.to_numeric(e_sub["acceleration"], errors="coerce").to_numpy()
    u_sub["mean_velocity"] = np.round(np.where(active, -vel_2d, vel_u), 2)
    u_sub["dominant_component"] = np.where(np.abs(vel_e) >= np.abs(vel_u), "E", "U")
    u_sub["product"] = "L3_COMBINED_2D"

    ts_df = pd.DataFrame(np.round(combined_ts, 2), columns=common_cols, index=u_sub.index)
    return pd.concat([u_sub, ts_df], axis=1)


def quality_filter_egms(
    df: pd.DataFrame,
    qa: EGMSQualityConfig | None = None,
) -> pd.DataFrame:
    """Filter EGMS scatterers by coherence, RMSE, epoch completeness, and temporal span."""
    if df.empty:
        return df.copy()

    qa = qa or EGMSQualityConfig()
    epoch_cols, epoch_dates = extract_epoch_columns(df.columns)
    if not epoch_cols:
        raise ValueError("EGMS DataFrame does not contain any acquisition date columns.")

    start_ts = pd.Timestamp(qa.start_date)
    end_ts = pd.Timestamp(qa.end_date)
    in_window = (epoch_dates >= start_ts) & (epoch_dates <= end_ts)
    kept_epoch_cols = [c for c, flag in zip(epoch_cols, in_window, strict=True) if flag]
    kept_dates = epoch_dates[in_window]

    if not kept_epoch_cols:
        raise ValueError(f"No EGMS epoch columns fall inside [{qa.start_date}, {qa.end_date}].")

    drop_epochs = [c for c, flag in zip(epoch_cols, in_window, strict=True) if not flag]
    out = df.drop(columns=drop_epochs).copy()

    ts_vals = out[kept_epoch_cols].apply(pd.to_numeric, errors="coerce")
    n_valid = ts_vals.notna().sum(axis=1)
    out["n_valid_epochs"] = n_valid.astype(int)
    out["valid_fraction"] = n_valid / float(len(kept_epoch_cols))
    out["time_span_years"] = (kept_dates.max() - kept_dates.min()).days / 365.25
    revisit_diffs = _dates_to_days_diff(kept_dates)
    out["median_revisit_days"] = float(np.median(revisit_diffs)) if len(revisit_diffs) else np.nan

    mask = out["n_valid_epochs"] >= qa.min_valid_epochs

    if "temporal_coherence" in out.columns and out["temporal_coherence"].notna().any():
        coh = pd.to_numeric(out["temporal_coherence"], errors="coerce")
        mask &= coh >= qa.min_coherence

    if "rmse" in out.columns and out["rmse"].notna().any():
        rmse = pd.to_numeric(out["rmse"], errors="coerce")
        mask &= rmse <= qa.max_rmse_mm

    return out.loc[mask].copy().reset_index(drop=True)


def split_egms_metadata_and_timeseries(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split an EGMS scatterer table into ``(metadata_df, timeseries_df)``."""
    epoch_cols, epoch_dates = extract_epoch_columns(df.columns)
    meta_cols = [c for c in df.columns if c not in set(epoch_cols)]

    out_meta = df[meta_cols].copy()
    if "pid" not in out_meta.columns:
        out_meta["pid"] = [f"EGMS_{i:06d}" for i in range(len(out_meta))]

    ts = df[epoch_cols].apply(pd.to_numeric, errors="coerce").T
    ts.index = epoch_dates
    ts.columns = out_meta["pid"].astype(str).tolist()
    return out_meta, ts


def summarize_egms_qa(
    raw_df: pd.DataFrame,
    filtered_df: pd.DataFrame,
    bbox_wgs84: tuple[float, float, float, float] | None = None,
) -> dict[str, Any]:
    """Summarize EGMS spatial coverage, QA retention, and temporal completeness."""
    n_raw = int(len(raw_df))
    n_filt = int(len(filtered_df))
    retention_pct = (100.0 * n_filt / n_raw) if n_raw > 0 else 0.0

    area_km2 = np.nan
    if bbox_wgs84 is not None:
        west, south, east, north = bbox_wgs84
        mid_lat_rad = np.radians(0.5 * (south + north))
        width_km = (east - west) * 111.320 * np.cos(mid_lat_rad)
        height_km = (north - south) * 110.574
        area_km2 = float(max(width_km * height_km, 1e-6))

    density_pts_km2 = float(n_filt / area_km2) if np.isfinite(area_km2) else np.nan
    _, epoch_dates = extract_epoch_columns(filtered_df.columns if n_filt else raw_df.columns)
    revisit_diffs = _dates_to_days_diff(epoch_dates)
    revisit_days = float(np.median(revisit_diffs)) if len(revisit_diffs) else np.nan

    coh_med = (
        float(filtered_df["temporal_coherence"].median())
        if "temporal_coherence" in filtered_df.columns and n_filt
        else np.nan
    )
    rmse_med = (
        float(filtered_df["rmse"].median())
        if "rmse" in filtered_df.columns and n_filt
        else np.nan
    )
    vel_col = "mean_velocity" if "mean_velocity" in filtered_df.columns else None
    return {
        "n_raw_points": n_raw,
        "n_filtered_points": n_filt,
        "retention_pct": round(retention_pct, 2),
        "aoi_area_km2": round(area_km2, 2) if np.isfinite(area_km2) else None,
        "density_pts_per_km2": round(density_pts_km2, 3) if np.isfinite(density_pts_km2) else None,
        "n_epochs": int(len(epoch_dates)),
        "start_date": epoch_dates.min().strftime("%Y-%m-%d") if len(epoch_dates) else None,
        "end_date": epoch_dates.max().strftime("%Y-%m-%d") if len(epoch_dates) else None,
        "median_revisit_days": revisit_days if np.isfinite(revisit_days) else None,
        "median_coherence": round(coh_med, 3) if np.isfinite(coh_med) else None,
        "median_rmse_mm": round(rmse_med, 3) if np.isfinite(rmse_med) else None,
        "min_velocity_mm_yr": (
            round(float(filtered_df[vel_col].min()), 2) if vel_col and n_filt else None
        ),
        "max_velocity_mm_yr": (
            round(float(filtered_df[vel_col].max()), 2) if vel_col and n_filt else None
        ),
    }


def _sentinel1_revisit_dates(start_date: str, end_date: str) -> pd.DatetimeIndex:
    """Build realistic Sentinel-1 constellation dates (6d -> 12d post-S1B outage -> 6d)."""
    start = pd.Timestamp(start_date)
    end = pd.Timestamp(end_date)
    dates: list[pd.Timestamp] = []
    cur = start + pd.Timedelta(days=2)
    while cur <= end:
        dates.append(cur)
        step = 12 if pd.Timestamp("2021-12-23") <= cur < pd.Timestamp("2024-12-06") else 6
        cur = cur + pd.Timedelta(days=step)
    return pd.DatetimeIndex(dates, name="date")


def generate_demo_egms_dataset(
    era5_daily: pd.DataFrame,
    start_date: str = "2020-01-01",
    end_date: str = "2025-12-31",
    seed: int = 42,
) -> pd.DataFrame:
    """Create a synthetic EGMS L2B demo dataset driven by real Bicaz ERA5-Land hydrology."""
    rng = np.random.default_rng(seed)
    dates = _sentinel1_revisit_dates(start_date, end_date)
    years = (dates - dates[0]).days.to_numpy(dtype=float) / 365.25

    hydro = era5_daily.sort_index().copy()
    rain_30 = hydro["precip_mm"].rolling(30, min_periods=1).sum()
    sm_anom = hydro["soil_moisture_l1"] - hydro["soil_moisture_l1"].mean()

    rain_at_s1 = rain_30.reindex(dates, method="ffill").fillna(0.0).to_numpy(dtype=float)
    rain_lag18 = (
        rain_30.shift(18).bfill().reindex(dates, method="ffill").fillna(0.0).to_numpy(dtype=float)
    )
    sm_at_s1 = sm_anom.reindex(dates, method="ffill").fillna(0.0).to_numpy(dtype=float)

    rain_excess = np.maximum(rain_lag18 - float(np.percentile(rain_lag18, 60)), 0.0)
    cum_hydro_creep = np.cumsum(rain_excess * np.gradient(years)) / 42.0

    clusters = [
        {
            "slope_id": "SU_BICAZ_01",
            "label": "Izvorul Alb (DN15 km 17)",
            "lon": 26.074,
            "lat": 46.968,
            "n_pts": 14,
            "coh_range": (0.76, 0.93),
            "rmse_range": (1.4, 2.9),
            "signal_fn": lambda t: (
                -1.8 * t
                - 14.5 * np.maximum(t - 3.25, 0.0)
                - 1.6 * cum_hydro_creep
                + 1.8 * np.sin(2 * np.pi * t - 0.8)
            ),
        },
        {
            "slope_id": "SU_BICAZ_02",
            "label": "Buhalnița Slope (DN15 km 22)",
            "lon": 26.047,
            "lat": 47.003,
            "n_pts": 14,
            "coh_range": (0.78, 0.94),
            "rmse_range": (1.2, 2.6),
            "signal_fn": lambda t: (
                -11.2 * t - 0.35 * cum_hydro_creep + 1.4 * np.sin(2 * np.pi * t - 0.5)
            ),
        },
        {
            "slope_id": "SU_BICAZ_03",
            "label": "Hangu Reservoir Bank (DN15)",
            "lon": 26.018,
            "lat": 47.044,
            "n_pts": 12,
            "coh_range": (0.74, 0.90),
            "rmse_range": (1.5, 3.1),
            "signal_fn": lambda t: (
                -1.2 * t - 55.0 * sm_at_s1 - 0.03 * (rain_at_s1 - rain_at_s1.mean())
            ),
        },
        {
            "slope_id": "SU_BICAZ_04",
            "label": "Poiana Largului Viaduct Control",
            "lon": 25.972,
            "lat": 47.102,
            "n_pts": 12,
            "coh_range": (0.85, 0.97),
            "rmse_range": (0.7, 1.5),
            "signal_fn": lambda t: -0.3 * t + 0.6 * np.sin(2 * np.pi * t),
        },
        {
            "slope_id": "SU_BICAZ_05",
            "label": "Ceahlău Forested Slope (Low Coh)",
            "lon": 25.995,
            "lat": 47.072,
            "n_pts": 8,
            "coh_range": (0.38, 0.63),
            "rmse_range": (5.8, 8.9),
            "signal_fn": lambda t: -3.5 * t + rng.normal(0.0, 6.5, size=len(t)),
        },
    ]

    date_cols = [d.strftime("%Y%m%d") for d in dates]
    rows: list[dict[str, Any]] = []
    pt_counter = 1

    for cl in clusters:
        base_sig = cl["signal_fn"](years)
        for _ in range(cl["n_pts"]):
            lon = float(cl["lon"] + rng.normal(0.0, 0.0022))
            lat = float(cl["lat"] + rng.normal(0.0, 0.0018))
            e_val, n_val = wgs84_to_epsg3035(lon, lat)
            coh = float(rng.uniform(*cl["coh_range"]))
            rmse = float(rng.uniform(*cl["rmse_range"]))
            scale = float(rng.uniform(0.85, 1.15))
            ts = base_sig * scale + rng.normal(0.0, rmse * 0.65, size=len(dates))
            ts = ts - ts[0]

            vel, _ = np.polyfit(years, ts, 1)
            row: dict[str, Any] = {
                "pid": f"DEMO_{pt_counter:04d}",
                "slope_id": cl["slope_id"],
                "slope_label": cl["label"],
                "easting": float(e_val),
                "northing": float(n_val),
                "lon": lon,
                "lat": lat,
                "height": float(rng.uniform(520.0, 690.0)),
                "mean_velocity": round(float(vel), 2),
                "mean_velocity_std": round(rmse * 0.22, 2),
                "temporal_coherence": round(coh, 3),
                "rmse": round(rmse, 2),
                "los_east": -0.62,
                "los_north": -0.11,
                "los_up": 0.78,
                "product": "L2B_LOS",
                "is_synthetic_demo": True,
            }
            for dc, val in zip(date_cols, ts, strict=True):
                row[dc] = round(float(val), 2)
            rows.append(row)
            pt_counter += 1

    return pd.DataFrame(rows)

"""Settlement/facility inputs, snapping audits and population-cell allocation."""

from __future__ import annotations

import csv
import math
from pathlib import Path

import networkx as nx
import numpy as np
import osmnx as ox
import pandas as pd
from pyproj import CRS

HANGU_POINT = (47.044722, 26.061389)
BICAZ_POINT = (46.9112, 26.0903)
PILOT_DATA = Path(__file__).parent / "pilot"


def graph_bounds(graph: nx.MultiDiGraph) -> tuple[float, float, float, float]:
    return (
        min(d["x"] for _, d in graph.nodes(data=True)),
        min(d["y"] for _, d in graph.nodes(data=True)),
        max(d["x"] for _, d in graph.nodes(data=True)),
        max(d["y"] for _, d in graph.nodes(data=True)),
    )


def incident_roads(graph: nx.MultiDiGraph, node: int) -> list[str]:
    return sorted({
        str(data.get("name") or data.get("ref") or data.get("highway", "unnamed"))
        for _, _, data in [*graph.in_edges(node, data=True), *graph.out_edges(node, data=True)]
    })


def snap_endpoint(graph: nx.MultiDiGraph, label: str, point: tuple[float, float]) -> int:
    lat, lon = point
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Expected latitude and longitude in decimal degrees.")
    node, distance = ox.distance.nearest_nodes(graph, X=lon, Y=lat, return_dist=True)
    location = graph.nodes[node]
    print(
        f"{label}: ({lat:.6f}, {lon:.6f}) → OSM node {node} "
        f"({location['y']:.6f}, {location['x']:.6f}), {distance:.1f} m away. "
        f"Incident roads: {', '.join(incident_roads(graph, node))}"
    )
    return int(node)


def read_points(
    path: Path, kind: str, graph: nx.MultiDiGraph,
    bounds: tuple[float, float, float, float], max_snap_m: float,
) -> list[dict]:
    """Read WGS84 points; preserve source metadata and append fixed snapping diagnostics."""
    if not math.isfinite(max_snap_m) or max_snap_m <= 0:
        raise ValueError("max_snap_m must be a positive finite distance.")
    with path.open(encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        if not {"id", "name", "lat", "lon"}.issubset(reader.fieldnames or []):
            raise ValueError(f"{path} requires id,name,lat,lon columns.")
        points = list(reader)
    if not points or any(not p["id"] for p in points):
        raise ValueError(f"{path} must contain points with unique IDs.")
    if len({p["id"] for p in points}) != len(points):
        raise ValueError(f"{path} must contain points with unique IDs.")
    west, south, east, north = bounds
    for point in points:
        lat, lon = float(point["lat"]), float(point["lon"])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError(f"Invalid WGS84 coordinates for {point['name']}.")
        if not (south <= lat <= north and west <= lon <= east):
            raise ValueError(f"{point['name']} is outside graph bounds.")
        node, distance = ox.distance.nearest_nodes(graph, X=lon, Y=lat, return_dist=True)
        if distance > max_snap_m:
            raise ValueError(
                f"{point['name']} snaps {distance:.0f} m away, exceeding --max-snap-m."
            )
        roads = incident_roads(graph, node)
        point.update(
            kind=kind, node=int(node), snap_lat=graph.nodes[node]["y"],
            snap_lon=graph.nodes[node]["x"], snap_m=round(float(distance), 2),
            incident_roads=" | ".join(roads),
        )
        print(f"{point['name']}: node {node}, snap {distance:.1f} m, {', '.join(roads)}")
    return points


def allocate_population_cells(
    graph: nx.MultiDiGraph, counts: np.ndarray, longitudes: np.ndarray,
    latitudes: np.ndarray, *, max_snap_m: float = 1000,
) -> tuple[pd.DataFrame, dict]:
    """Assign each supplied count cell once; aggregate accepted cells by road node.

    Cells are origins, not settlement catchments. Population outside the graph envelope
    or beyond the snapping threshold is explicitly excluded and remains in the audit.
    """
    counts, longitudes, latitudes = (
        np.asarray(values, dtype=float).reshape(-1)
        for values in (counts, longitudes, latitudes)
    )
    if not CRS(graph.graph.get("crs")).equals("EPSG:4326"):
        raise ValueError("Population allocation requires a WGS84 road graph.")
    if not (len(counts) == len(longitudes) == len(latitudes)):
        raise ValueError("Population counts and coordinate arrays must have equal lengths.")
    if not math.isfinite(max_snap_m) or max_snap_m <= 0:
        raise ValueError("max_snap_m must be positive and finite.")
    if not np.isfinite(counts).all() or (counts < 0).any():
        raise ValueError("Population cell counts must be finite and non-negative.")
    if not (np.isfinite(longitudes).all() and np.isfinite(latitudes).all()):
        raise ValueError("Population cell coordinates must be finite WGS84 coordinates.")
    if (np.abs(longitudes) > 180).any() or (np.abs(latitudes) > 90).any():
        raise ValueError("Population cell coordinates must be finite WGS84 coordinates.")
    west, south, east, north = graph_bounds(graph)
    positive = counts > 0
    inside = (
        positive & (longitudes >= west) & (longitudes <= east)
        & (latitudes >= south) & (latitudes <= north)
    )
    columns = ["id", "name", "lat", "lon", "node", "population", "n_cells", "max_snap_m"]
    frame = pd.DataFrame(columns=columns)
    audit = dict(
        input_population=float(counts.sum()), input_positive_cells=int(positive.sum()),
        outside_graph_population=float(counts[positive & ~inside].sum()),
        beyond_snap_population=0.0, assigned_population=0.0, assigned_cells=0,
    )
    if inside.any():
        nodes, distances = ox.distance.nearest_nodes(
            graph, X=longitudes[inside], Y=latitudes[inside], return_dist=True
        )
        accepted = np.asarray(distances) <= max_snap_m
        inside_counts = counts[inside]
        audit["beyond_snap_population"] = float(inside_counts[~accepted].sum())
        cells = pd.DataFrame(dict(
            node=np.asarray(nodes)[accepted], population=inside_counts[accepted],
            snap_m=np.asarray(distances)[accepted],
        ))
        if not cells.empty:
            frame = cells.groupby("node", sort=True).agg(
                population=("population", "sum"), n_cells=("population", "size"),
                max_snap_m=("snap_m", "max"),
            ).reset_index()
            frame["id"] = frame["node"].map(lambda node: f"POP_NODE_{node}")
            frame["name"] = frame["id"]
            frame["lat"] = frame["node"].map(lambda node: graph.nodes[node]["y"])
            frame["lon"] = frame["node"].map(lambda node: graph.nodes[node]["x"])
            frame = frame[columns]
            audit["assigned_population"] = float(frame.population.sum())
            audit["assigned_cells"] = int(frame.n_cells.sum())
    return frame, audit


def population_from_raster(
    graph: nx.MultiDiGraph, raster_path: Path,
    bbox: tuple[float, float, float, float], *, max_snap_m: float = 1000,
) -> tuple[pd.DataFrame, dict]:
    """Read a local people-per-cell raster in blocks, preserving its native cell counts.

    Only cells whose centres lie in the explicit WGS84 study bbox are considered.
    No raster resampling, area multiplication, catchment overlap or population duplication
    is introduced. NoData is reported separately from known zero-population cells.
    """
    try:
        import rasterio
        from rasterio.warp import transform, transform_bounds
        from rasterio.windows import Window
    except ImportError as exc:
        raise ImportError("Population raster reading requires bicaz-lifeline[network].") from exc
    west, south, east, north = bbox
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError("Expected study bbox [west, south, east, north] in WGS84.")
    frames, audits = [], []
    nodata_cells = considered_cells = 0
    with rasterio.open(raster_path) as dataset:
        if dataset.crs is None or dataset.count != 1:
            raise ValueError("Population raster must have one band and an explicit CRS.")
        if (dataset.transform.b or dataset.transform.d
                or dataset.transform.a <= 0 or dataset.transform.e >= 0):
            raise ValueError("Population raster must use a north-up grid.")
        bounds = transform_bounds("EPSG:4326", dataset.crs, *bbox, densify_pts=21)
        tolerance_x, tolerance_y = (abs(value) * 1e-6 for value in dataset.res)
        if not (
            dataset.bounds.left - tolerance_x <= bounds[0]
            and dataset.bounds.bottom - tolerance_y <= bounds[1]
            and dataset.bounds.right + tolerance_x >= bounds[2]
            and dataset.bounds.top + tolerance_y >= bounds[3]
        ):
            raise ValueError("Raster must cover the full study bbox; mosaic adjacent tiles first.")
        raw_window = dataset.window(*bounds)
        row_start = max(0, math.floor(raw_window.row_off))
        col_start = max(0, math.floor(raw_window.col_off))
        row_end = min(dataset.height, math.ceil(raw_window.row_off + raw_window.height))
        col_end = min(dataset.width, math.ceil(raw_window.col_off + raw_window.width))
        if row_end <= row_start or col_end <= col_start:
            raise ValueError("Population raster does not overlap the study bbox.")
        for row in range(row_start, row_end, 512):
            for col in range(col_start, col_end, 512):
                window = Window(col, row, min(512, col_end - col), min(512, row_end - row))
                values = dataset.read(1, window=window, masked=True)
                rr, cc = np.indices(values.shape)
                xs, ys = rasterio.transform.xy(dataset.transform, rr + row, cc + col)
                lons, lats = transform(dataset.crs, "EPSG:4326", np.ravel(xs), np.ravel(ys))
                lons, lats = np.asarray(lons), np.asarray(lats)
                in_aoi = (lons >= west) & (lons <= east) & (lats >= south) & (lats <= north)
                mask = np.ma.getmaskarray(values).ravel()
                considered_cells += int(in_aoi.sum())
                nodata_cells += int((in_aoi & mask).sum())
                valid = in_aoi & ~mask
                frame, audit = allocate_population_cells(
                    graph, np.asarray(values.data).ravel()[valid], lons[valid], lats[valid],
                    max_snap_m=max_snap_m,
                )
                frames.append(frame)
                audits.append(audit)
        raster_metadata = dict(
            raster_crs=dataset.crs.to_string(), raster_nodata=(
                dataset.nodata if dataset.nodata is None or math.isfinite(dataset.nodata) else "NaN"
            ),
            raster_resolution=list(dataset.res), bbox=list(bbox),
        )
    populated = [frame for frame in frames if not frame.empty]
    if not populated:
        raise ValueError("No positive population could be allocated inside the study area.")
    origins = pd.concat(populated, ignore_index=True).groupby(
        ["id", "name", "lat", "lon", "node"], as_index=False, sort=True
    ).agg(population=("population", "sum"), n_cells=("n_cells", "sum"),
          max_snap_m=("max_snap_m", "max"))
    audit = {key: sum(item[key] for item in audits) for key in audits[0]}
    audit.update(raster_metadata, considered_cells=considered_cells, nodata_cells=nodata_cells)
    audit["interpretation"] = "People per cell; native cell centres; each cell assigned once."
    return origins, audit

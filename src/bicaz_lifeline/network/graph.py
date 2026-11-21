"""Directed road graphs and the Person 3 → Person 2 road-edge handoff."""

from __future__ import annotations

import hashlib
import json
import math
import tempfile
from pathlib import Path

import geopandas as gpd
import networkx as nx
import osmnx as ox

from bicaz_lifeline.contracts import REQUIRED_ROAD_EDGES_COLS

PILOT_CENTER = (47.02, 26.02)


def edge_id(u: int | str, v: int | str, key: int | str) -> str:
    """Identify one directed keyed segment, stable within a frozen graph snapshot."""
    return f"{u}_{v}_{key}"


def road_references(data: dict) -> list[str]:
    """Normalize OSM scalar/list/semicolon-separated road references."""
    refs = data.get("ref") or []
    if isinstance(refs, str):
        refs = [refs]
    elif not isinstance(refs, (list, tuple)):
        refs = []
    return sorted({tag.strip() for ref in refs for tag in str(ref).split(";") if tag.strip()})


def edge_is_dn15(data: dict) -> bool:
    return "DN15" in road_references(data)


def validate_routing_graph(graph: nx.MultiDiGraph) -> None:
    """Prevent NetworkX's implicit unit weights on missing travel-time attributes."""
    if not graph.is_directed() or not graph.is_multigraph() or not graph.number_of_edges():
        raise ValueError("Expected a nonempty directed MultiDiGraph.")
    if not graph.graph.get("crs"):
        raise ValueError("Road graph must have an explicit CRS.")
    for u, v, key, data in graph.edges(keys=True, data=True):
        seconds = data.get("travel_time")
        if not isinstance(seconds, (int, float)) or not math.isfinite(seconds) or seconds < 0:
            raise ValueError(f"Missing or invalid travel_time on {(u, v, key)}")


def load_road_graph(path: Path | str, *, unprojected: bool = True) -> nx.MultiDiGraph:
    graph = ox.load_graphml(Path(path))
    validate_routing_graph(graph)
    if unprojected and not gpd.GeoSeries(crs=graph.graph["crs"]).crs.equals("EPSG:4326"):
        raise ValueError("Routing pilots require an unprojected WGS84 graph.")
    return graph


def download_road_graph(
    bbox: tuple[float, float, float, float],
    *,
    cache_dir: Path,
    radius_km: float | None = None,
    fallback_speed_kph: float = 50,
) -> nx.MultiDiGraph:
    """Download the configured detour bbox, or the legacy pilot's point-radius area."""
    if not math.isfinite(fallback_speed_kph) or fallback_speed_kph <= 0:
        raise ValueError("Fallback speed must be positive and finite.")
    west, south, east, north = bbox
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise ValueError("Expected bbox [west, south, east, north] in WGS84.")
    ox.settings.use_cache = True
    ox.settings.cache_folder = cache_dir
    if radius_km is None:
        graph = ox.graph_from_bbox(bbox, network_type="drive", simplify=True, retain_all=False)
    else:
        if not math.isfinite(radius_km) or radius_km <= 0:
            raise ValueError("Radius must be positive and finite.")
        graph = ox.graph_from_point(
            PILOT_CENTER, dist=round(radius_km * 1000), network_type="drive",
            simplify=True, retain_all=False,
        )
    graph = ox.routing.add_edge_speeds(graph, fallback=fallback_speed_kph)
    graph = ox.routing.add_edge_travel_times(graph)
    validate_routing_graph(graph)
    return graph


def road_edges_from_graph(graph: nx.MultiDiGraph, crs: str | None = None) -> gpd.GeoDataFrame:
    """Build contract columns; OSMnx fills missing geometry from endpoint coordinates."""
    validate_routing_graph(graph)
    edges = ox.convert.graph_to_gdfs(graph, nodes=False, fill_edge_geometry=True).reset_index()
    edges["edge_id"] = [
        edge_id(u, v, key)
        for u, v, key in edges[["u", "v", "key"]].itertuples(index=False, name=None)
    ]
    edges["road_ref"] = [
        ";".join(road_references(data)) for *_, data in graph.edges(keys=True, data=True)
    ]
    edges = edges.rename(columns={"length": "length_m", "travel_time": "travel_time_s"})
    required = REQUIRED_ROAD_EDGES_COLS - set(edges.columns)
    if required:
        raise ValueError(f"road_edges missing required columns: {sorted(required)}")
    # Retain key and normalized OSM way IDs for audits without changing the shared schema.
    if "osmid" in edges:
        edges["osmid"] = edges["osmid"].map(
            lambda value: json.dumps(value if isinstance(value, list) else [value])
        )
    columns = ["edge_id", "u", "v", "key", "road_ref", "length_m", "travel_time_s", "geometry"]
    edges = edges[columns + (["osmid"] if "osmid" in edges else [])].copy()
    if edges["edge_id"].isna().any() or edges["edge_id"].duplicated().any():
        raise ValueError("road_edges requires unique, non-null directed edge IDs.")
    for column in ("length_m", "travel_time_s"):
        if not edges[column].map(
            lambda value: isinstance(value, (int, float)) and math.isfinite(value) and value >= 0
        ).all():
            raise ValueError(f"road_edges requires finite, non-negative {column}.")
    if edges.crs is None:
        raise ValueError("road_edges requires an explicit CRS.")
    if edges.geometry.isna().any() or edges.geometry.is_empty.any():
        raise ValueError("road_edges contains missing or empty geometry.")
    if not edges.geometry.geom_type.eq("LineString").all() or not edges.geometry.is_valid.all():
        raise ValueError("road_edges requires valid LineString geometries.")
    if crs is not None:
        edges = edges.to_crs(crs)
    return edges.sort_values("edge_id").reset_index(drop=True)


def export_road_edges(
    graph_path: Path | str,
    output: Path | str,
    *,
    crs: str | None = None,
    overwrite: bool = False,
) -> Path:
    """Export a frozen GraphML snapshot and checksum manifest without modifying it."""
    graph_path, output = Path(graph_path), Path(output)
    if output.suffix.lower() != ".gpkg":
        raise ValueError("Road-edge output must have a .gpkg extension.")
    if output.resolve() == graph_path.resolve():
        raise ValueError("Road-edge output must differ from the source graph.")
    manifest_path = output.with_suffix(".manifest.json")
    if not overwrite and (output.exists() or manifest_path.exists()):
        raise FileExistsError(f"Handoff already exists: {output}. Use --overwrite to replace it.")
    checksum = hashlib.sha256(graph_path.read_bytes()).hexdigest()
    graph = load_road_graph(graph_path, unprojected=False)
    edges = road_edges_from_graph(graph, crs)
    if hashlib.sha256(graph_path.read_bytes()).hexdigest() != checksum:
        raise ValueError("Source graph changed during export; retry with a frozen snapshot.")
    manifest = {
        "source_graph": str(graph_path.resolve()), "graph_sha256": checksum,
        "nodes": len(graph), "directed_edges": len(edges), "layer": "road_edges",
        "crs": edges.crs.to_string(), "edge_id_format": "{u}_{v}_{key}",
        "id_scope": "Frozen graph snapshot; topology/download changes require exposure remapping.",
        "osmnx_version": ox.__version__, "networkx_version": nx.__version__,
        "graph_created_date": graph.graph.get("created_date"),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="road-edges-", dir=output.parent) as temporary:
        staged = Path(temporary) / output.name
        edges.to_file(staged, layer="road_edges", driver="GPKG", index=False)
        staged_manifest = Path(temporary) / manifest_path.name
        staged_manifest.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        staged.replace(output)
        staged_manifest.replace(manifest_path)
    return output

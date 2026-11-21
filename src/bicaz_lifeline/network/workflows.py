"""Reproducible file-producing workflows built on the network analysis functions."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import networkx as nx
import osmnx as ox

from bicaz_lifeline.network.graph import edge_id, edge_is_dn15, load_road_graph
from bicaz_lifeline.network.population import graph_bounds, read_points, snap_endpoint
from bicaz_lifeline.network.simulation import (
    AccessibilityResult,
    close_physical_link,
    simulate_accessibility,
)
from bicaz_lifeline.network.viz import plot_accessibility, plot_network


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        raise ValueError("Cannot write a table without rows or a column schema.")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def run_stage1(
    graph: nx.MultiDiGraph, origin: tuple[float, float], destination: tuple[float, float],
    *, map_dir: Path, report_path: Path, skip_simulation: bool = False,
) -> dict | None:
    """Retain the Hangu–Bicaz illustrative middle-DN15-link experiment."""
    print(f"Nodes: {graph.number_of_nodes():,}")
    print(f"Directed edges: {graph.number_of_edges():,}")
    print(f"Weakly connected components: {nx.number_weakly_connected_components(graph)}")
    print(f"Strongly connected components: {nx.number_strongly_connected_components(graph)}")
    plot_network(graph, map_dir / "network_overview.png")
    if skip_simulation:
        return None
    origin_node = snap_endpoint(graph, "Hangu, Romania", origin)
    destination_node = snap_endpoint(graph, "Bicaz, Romania", destination)
    if origin_node == destination_node:
        print("Both endpoints snap to the same node. Choose distinct road-network endpoints.")
        return None
    try:
        baseline, route = nx.single_source_dijkstra(
            graph, origin_node, destination_node, weight="travel_time"
        )
    except nx.NetworkXNoPath:
        print("No baseline path exists. Check the network extent.")
        return None
    plot_network(graph, map_dir / "baseline_route.png", route)
    route_edges = ox.routing.route_to_gdf(graph, route, weight="travel_time")
    candidates = [
        (u, v, key) for u, v, key in route_edges.index if edge_is_dn15(graph[u][v][key])
    ]
    if not candidates:
        print("No DN15-tagged edge on the baseline route. Inspect OSM 'ref' tags manually.")
        return None
    closure_edge = candidates[len(candidates) // 2]
    closed, removed = close_physical_link(graph, closure_edge)
    try:
        after = nx.shortest_path_length(closed, origin_node, destination_node, weight="travel_time")
        status = "rerouted"
        closure_minutes = round(after / 60, 2)
        additional_minutes = round((after - baseline) / 60, 2)
    except nx.NetworkXNoPath:
        status = "no_path_within_graph"
        closure_minutes = additional_minutes = ""
    u, v, key = closure_edge
    row = dict(
        origin="Hangu, Romania", destination="Bicaz, Romania",
        origin_lat=origin[0], origin_lon=origin[1],
        destination_lat=destination[0], destination_lon=destination[1],
        origin_node=origin_node, destination_node=destination_node,
        closed_u=u, closed_v=v, closed_key=key, closed_edges=removed,
        removed_directed_edges=len(removed), baseline_minutes=round(baseline / 60, 2),
        closure_minutes=closure_minutes, additional_minutes=additional_minutes, status=status,
        edge_id=edge_id(u, v, key), closed_edge_ids=";".join(edge_id(*edge) for edge in removed),
    )
    write_csv(report_path, [row])
    print(row)
    print(f"Saved {report_path}")
    print("Travel times are OSM estimates; check graph extent before interpreting isolation.")
    return row


def run_accessibility(
    graph_path: Path, settlements_path: Path, facilities_path: Path,
    closure_edge: tuple[int, int, int], *, max_snap_m: float,
    output_dir: Path, map_path: Path, report_path: Path | None = None,
) -> AccessibilityResult:
    graph = load_road_graph(graph_path)
    bounds = graph_bounds(graph)
    origins = read_points(settlements_path, "settlement", graph, bounds, max_snap_m)
    facilities = read_points(facilities_path, "facility", graph, bounds, max_snap_m)
    result = simulate_accessibility(graph, origins, facilities, closure_edge)
    write_csv(output_dir / "settlement_facility.csv", result.pair_rows)
    write_csv(output_dir / "settlement_summary.csv", result.summaries)
    write_csv(output_dir / "settlement_snaps.csv", origins)
    write_csv(output_dir / "facility_snaps.csv", facilities)
    if report_path is not None:
        write_csv(report_path, result.summaries)
    (output_dir / "routes.geojson").write_text(json.dumps(dict(
        type="FeatureCollection", features=result.route_features,
    )), encoding="utf-8")
    u, v, key = closure_edge
    manifest = dict(
        graph=str(graph_path), graph_sha256=hashlib.sha256(graph_path.read_bytes()).hexdigest(),
        nodes=len(graph), directed_edges=graph.number_of_edges(), node_envelope=bounds,
        closure_edge=list(closure_edge), removed_edges=result.removed_edges,
        closed_edge_ids=[edge_id(*edge) for edge in result.removed_edges],
        closure_osmid=graph[u][v][key]["osmid"],
        osmnx_version=ox.__version__, networkx_version=nx.__version__,
        settlements=str(settlements_path), facilities=str(facilities_path),
        settlements_sha256=hashlib.sha256(settlements_path.read_bytes()).hexdigest(),
        facilities_sha256=hashlib.sha256(facilities_path.read_bytes()).hexdigest(),
        max_snap_m=max_snap_m,
        boundary_review="Distance to node envelope is a screening measure. "
        "Graph holes and omitted corridors require map review.",
    )
    (output_dir / "run.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    plot_accessibility(graph, result, origins, facilities, map_path)
    for row in result.summaries:
        print(row)
    print(f"Saved results in {output_dir}")
    return result

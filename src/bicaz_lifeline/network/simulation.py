"""Physical-link closures and settlement-to-service accessibility consequences.

See ``scenarios`` for multi-link footprints and ``consequences`` for population-based LII sweeps.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import networkx as nx
import osmnx as ox

from bicaz_lifeline.network.graph import (
    edge_id,
    edge_is_dn15,
    validate_routing_graph,
)
from bicaz_lifeline.network.population import graph_bounds

PILOT_CLOSURE = (384754361, 384754401, 0)


def physical_link_edges(
    graph: nx.MultiDiGraph, u: int, v: int, key: int,
) -> list[tuple[int, int, int]]:
    """Match both directions and parallel edges by endpoints and complete OSM way IDs."""
    way = graph[u][v][key]["osmid"]
    way_ids = set(way if isinstance(way, list) else [way])
    edges = []
    for a, b in dict.fromkeys(((u, v), (v, u))):
        for edge_key, data in graph.get_edge_data(a, b, default={}).items():
            edge_way = data.get("osmid")
            ids = set(edge_way if isinstance(edge_way, list) else [edge_way])
            if ids == way_ids:
                edges.append((a, b, edge_key))
    return edges


def close_physical_link(
    graph: nx.MultiDiGraph, closure_edge: tuple[int, int, int],
) -> tuple[nx.MultiDiGraph, list[tuple[int, int, int]]]:
    """Copy the baseline; preserve unrelated parallel roads and all node IDs."""
    if not graph.has_edge(*closure_edge):
        raise ValueError("Closure edge is absent from graph.")
    u, v, key = closure_edge
    if not edge_is_dn15(graph[u][v][key]):
        raise ValueError("Choose a DN15 closure edge.")
    removed = physical_link_edges(graph, u, v, key)
    closed = graph.copy()
    closed.remove_edges_from(removed)
    return closed, removed


def boundary_margin_m(
    graph: nx.MultiDiGraph, route: list, bounds: tuple[float, float, float, float],
) -> float:
    """Approximate distance to node-envelope sides, for boundary review only."""
    west, south, east, north = bounds
    margins = []
    for node in route:
        x, y = graph.nodes[node]["x"], graph.nodes[node]["y"]
        margins.append(min(
            (y - south) * 111195, (north - y) * 111195,
            (x - west) * 111195 * math.cos(math.radians(y)),
            (east - x) * 111195 * math.cos(math.radians(y)),
        ))
    return round(min(margins), 1)


@dataclass
class AccessibilityResult:
    closed_graph: nx.MultiDiGraph
    removed_edges: list[tuple[int, int, int]]
    pair_rows: list[dict] = field(default_factory=list)
    summaries: list[dict] = field(default_factory=list)
    routes: dict = field(default_factory=dict)
    route_features: list[dict] = field(default_factory=list)
    best_facilities: dict = field(default_factory=dict)


def simulate_accessibility(
    graph: nx.MultiDiGraph, origins: list[dict], facilities: list[dict],
    closure_edge: tuple[int, int, int] = PILOT_CLOSURE,
) -> AccessibilityResult:
    """Compare fixed snapped origins/destinations, separating unreachable trips and delays."""
    validate_routing_graph(graph)
    if not origins or not facilities:
        raise ValueError("At least one settlement and one facility are required.")
    closed, removed = close_physical_link(graph, closure_edge)
    result = AccessibilityResult(closed, removed)
    bounds = graph_bounds(graph)
    for origin in origins:
        distances, paths = {}, {}
        for scenario, network in (("baseline", graph), ("closure", closed)):
            distances[scenario], paths[scenario] = nx.single_source_dijkstra(
                network, origin["node"], weight="travel_time"
            )
        for facility in facilities:
            times = {s: distances[s].get(facility["node"]) for s in distances}
            row = dict(
                settlement_id=origin["id"], settlement=origin["name"],
                facility_id=facility["id"], facility=facility["name"],
                origin_node=origin["node"], destination_node=facility["node"],
            )
            for scenario, network in (("baseline", graph), ("closure", closed)):
                seconds = times[scenario]
                row[f"{scenario}_reachable"] = seconds is not None
                row[f"{scenario}_minutes"] = "" if seconds is None else round(seconds / 60, 2)
                row[f"{scenario}_boundary_margin_m"] = ""
                row[f"{scenario}_road_refs"] = ""
                if seconds is None:
                    continue
                route = paths[scenario][facility["node"]]
                result.routes[origin["id"], facility["id"], scenario] = route
                row[f"{scenario}_boundary_margin_m"] = boundary_margin_m(network, route, bounds)
                if len(route) > 1:
                    edges = ox.routing.route_to_gdf(network, route, weight="travel_time")
                    # Keep the pilot CSV's original OSM reference strings for compatibility.
                    refs = set()
                    for ref in edges.get("ref", []):
                        if isinstance(ref, list):
                            refs.update(ref)
                        elif isinstance(ref, str):
                            refs.add(ref)
                    row[f"{scenario}_road_refs"] = " | ".join(sorted(refs))
                    for (a, b, edge_key), edge in edges.iterrows():
                        result.route_features.append(dict(
                            type="Feature", geometry=edge.geometry.__geo_interface__,
                            properties=dict(
                                settlement_id=origin["id"], facility_id=facility["id"],
                                scenario=scenario, u=int(a), v=int(b), key=int(edge_key),
                                edge_id=edge_id(a, b, edge_key),
                            ),
                        ))
            row["additional_minutes"] = (
                round((times["closure"] - times["baseline"]) / 60, 2)
                if all(t is not None for t in times.values()) else ""
            )
            result.pair_rows.append(row)
        summary = dict(settlement_id=origin["id"], settlement=origin["name"])
        best = {}
        for scenario in distances:
            reachable = [f for f in facilities if f["node"] in distances[scenario]]
            facility = min(
                reachable,
                key=lambda f, scenario=scenario: (distances[scenario][f["node"]], f["id"]),
            ) if reachable else None
            best[scenario] = facility
            result.best_facilities[origin["id"], scenario] = facility
            summary[f"{scenario}_reachable_facilities"] = len(reachable)
            summary[f"{scenario}_fastest_facility"] = facility["name"] if facility else ""
            summary[f"{scenario}_minutes"] = (
                round(distances[scenario][facility["node"]] / 60, 2) if facility else ""
            )
        summary["additional_minutes"] = ""
        summary["facility_changed"] = ""
        if all(best.values()):
            baseline = distances["baseline"][best["baseline"]["node"]]
            after = distances["closure"][best["closure"]["node"]]
            summary["additional_minutes"] = round((after - baseline) / 60, 2)
            summary["facility_changed"] = best["baseline"]["id"] != best["closure"]["id"]
        summary["status"] = (
            "baseline_unreachable" if best["baseline"] is None
            else "unreachable_after_closure" if best["closure"] is None else "reachable"
        )
        result.summaries.append(summary)
    return result

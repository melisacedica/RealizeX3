"""Reproducible DN15 physical-link closures and spatially correlated footprints."""

from __future__ import annotations

import math
from dataclasses import dataclass

import networkx as nx
import numpy as np
from shapely.geometry import box

from bicaz_lifeline.network.graph import edge_id, edge_is_dn15, road_edges_from_graph
from bicaz_lifeline.network.simulation import physical_link_edges


@dataclass(frozen=True)
class ClosureScenario:
    scenario_id: str
    kind: str
    edge_ids: tuple[str, ...]
    seed_edge_ids: tuple[str, ...] = ()
    radius_m: float | None = None


def graph_edge_index(graph: nx.MultiDiGraph) -> dict[str, tuple[int, int, int]]:
    index = {edge_id(u, v, key): (u, v, key) for u, v, key in graph.edges(keys=True)}
    if len(index) != graph.number_of_edges():
        raise ValueError("Graph has colliding directed edge IDs.")
    return index


def validate_scenarios(graph: nx.MultiDiGraph, scenarios: list[ClosureScenario]) -> None:
    index = graph_edge_index(graph)
    if not scenarios or len({s.scenario_id for s in scenarios}) != len(scenarios):
        raise ValueError("Scenarios must be nonempty and have unique IDs.")
    for scenario in scenarios:
        if not scenario.scenario_id or scenario.kind not in {"single_link", "spatial_cluster"}:
            raise ValueError("Each scenario needs an ID and a supported kind.")
        if not scenario.edge_ids or len(set(scenario.edge_ids)) != len(scenario.edge_ids):
            raise ValueError(f"Scenario {scenario.scenario_id} needs unique, nonempty edge IDs.")
        if set(scenario.edge_ids) - index.keys():
            raise ValueError(
                f"Scenario {scenario.scenario_id} references edges outside this graph."
            )
        if not set(scenario.seed_edge_ids).issubset(scenario.edge_ids):
            raise ValueError("Scenario seed edges must be included among the closed edges.")
        if scenario.kind == "single_link":
            first = index[scenario.edge_ids[0]]
            expected = {edge_id(*edge) for edge in physical_link_edges(graph, *first)}
            if expected != set(scenario.edge_ids):
                raise ValueError("A single-link scenario must close exactly one physical link.")


def build_scenarios(
    graph: nx.MultiDiGraph, *, max_links: int | None = 5, radius_m: float = 250,
    bbox: tuple[float, float, float, float] | None = None,
    projected_crs: str = "EPSG:32635",
    include_footprints: bool = True,
) -> list[ClosureScenario]:
    """Sample DN15 links south-to-north; buffer their midpoints to create footprints.

    Footprints close every intersecting directed road edge, including roads other
    than DN15. They are geometric hypothetical scenarios, not mapped landslides.
    ``max_links=None`` selects every eligible physical link; disabling footprints
    produces only the individual physical-link closures used for per-edge LII.
    """
    if max_links is not None and (max_links < 1 or int(max_links) != max_links):
        raise ValueError("max_links must be a positive integer, or None for all links.")
    if not math.isfinite(radius_m) or radius_m <= 0:
        raise ValueError("Footprint radius must be positive and finite.")
    edges = road_edges_from_graph(graph).set_index("edge_id")
    projected = edges.to_crs(projected_crs)
    if not projected.crs.is_projected or any(
        axis.unit_conversion_factor != 1 for axis in projected.crs.axis_info[:2]
    ):
        raise ValueError("Footprint construction requires a projected CRS in metres.")
    eligible = edges.to_crs("EPSG:4326")
    if bbox is not None:
        west, south, east, north = bbox
        if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
            raise ValueError("Expected study bbox [west, south, east, north].")
        eligible = eligible[eligible.intersects(box(*bbox))]
    groups = {}
    for identity, row in eligible.iterrows():
        u, v, key = int(row.u), int(row.v), int(row.key)
        if not edge_is_dn15(graph[u][v][key]):
            continue
        group = tuple(sorted(edge_id(*edge) for edge in physical_link_edges(graph, u, v, key)))
        if group not in groups:
            centre = projected.loc[identity].geometry.interpolate(0.5, normalized=True)
            groups[group] = (centre.y, centre.x, identity, centre)
    candidates = sorted(groups.items(), key=lambda item: item[1][:3])
    if not candidates:
        raise ValueError("No DN15 physical links intersect the requested study area.")
    positions = (range(len(candidates)) if max_links is None else np.linspace(
        0, len(candidates) - 1, min(max_links, len(candidates)), dtype=int
    ))
    scenarios = []
    index = graph_edge_index(graph)
    for position in positions:
        group, (_, _, seed, centre) = candidates[position]
        scenarios.append(ClosureScenario(f"single_{group[0]}", "single_link", group, (seed,)))
        if not include_footprints:
            continue
        footprint = centre.buffer(radius_m)
        affected = set(projected.index[projected.intersects(footprint)])
        # Keep physical reverse/parallel representations consistent even if geometry differs.
        for identity in tuple(affected):
            affected.update(edge_id(*edge) for edge in physical_link_edges(graph, *index[identity]))
        scenarios.append(ClosureScenario(
            f"cluster_{group[0]}", "spatial_cluster", tuple(sorted(affected)), (seed,), radius_m,
        ))
    validate_scenarios(graph, scenarios)
    return scenarios

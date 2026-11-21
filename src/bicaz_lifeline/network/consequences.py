"""Scenario sweeps and an explicit, parameterized Lifeline Isolation Index."""

from __future__ import annotations

import math
from dataclasses import dataclass

import networkx as nx
import numpy as np
import pandas as pd

from bicaz_lifeline.network.graph import validate_routing_graph
from bicaz_lifeline.network.scenarios import (
    ClosureScenario,
    graph_edge_index,
    validate_scenarios,
)


@dataclass
class ScenarioResults:
    scenarios: pd.DataFrame
    edge_metrics: pd.DataFrame
    sensitivity: pd.DataFrame
    origin_impacts: pd.DataFrame


def consequence_metrics(
    origins: list[dict], baseline: dict, closure: dict, *, delay_cap_min: float = 60,
) -> dict:
    """LII = (newly isolated population + capped population delay burden) / P0.

    P0 contains only residents with baseline access to an eligible service. An origin
    that retains access contributes min(added_minutes / delay_cap_min, 1) per resident.
    This is a proposed descriptive index, not a failure probability or validated standard.
    Without population, LII and population totals remain unavailable, never unit-weighted.
    """
    if not math.isfinite(delay_cap_min) or delay_cap_min <= 0:
        raise ValueError("delay_cap_min must be positive and finite.")
    has_population = ["population" in origin for origin in origins]
    if any(has_population) and not all(has_population):
        raise ValueError("Every origin must have population, or none may have it.")
    before = np.array([baseline.get(origin["node"], np.inf) for origin in origins])
    after = np.array([closure.get(origin["node"], np.inf) for origin in origins])
    served = np.isfinite(before)
    retained = served & np.isfinite(after)
    lost = served & ~np.isfinite(after)
    delays = np.maximum(after[retained] - before[retained], 0) / 60
    metrics = dict(
        delay_cap_min=float(delay_cap_min), baseline_reachable_origins=int(served.sum()),
        baseline_unreachable_origins=int((~served).sum()),
        newly_unreachable_origins=int(lost.sum()),
        mean_delay_min_unweighted=float(delays.mean()) if len(delays) else None,
        lii=None, isolated_pop=None, baseline_served_pop=None, baseline_unserved_pop=None,
        mean_delay_min=None, assessed_population=None, population_basis="not_available",
    )
    if not all(has_population) or not origins:
        return metrics
    population = np.array([float(origin["population"]) for origin in origins])
    if not np.isfinite(population).all() or (population < 0).any():
        raise ValueError("Origin population must be finite and non-negative.")
    eligible_population = population[served].sum()
    isolated = population[lost].sum()
    retained_population = population[retained].sum()
    burden = (population[retained] * np.minimum(delays / delay_cap_min, 1)).sum()
    metrics.update(
        lii=float((isolated + burden) / eligible_population) if eligible_population > 0 else None,
        isolated_pop=float(isolated), baseline_served_pop=float(eligible_population),
        baseline_unserved_pop=float(population[~served].sum()),
        mean_delay_min=(float(np.dot(population[retained], delays) / retained_population)
                        if retained_population > 0 else None),
        assessed_population=float(population.sum()), population_basis="origin_population",
    )
    return metrics


def evaluate_scenarios(
    graph: nx.MultiDiGraph, origins: list[dict], facilities: list[dict],
    scenarios: list[ClosureScenario], *, delay_cap_min: float = 60,
    sensitivity_caps: tuple[float, ...] = (30, 60, 120),
) -> ScenarioResults:
    """Route to the nearest eligible facility using reverse multi-source Dijkstra.

    Baseline is computed once. Cluster consequences remain scenario-level; they are
    never assigned to individual links. Only single physical-link closures produce
    per-edge LII rows for later hazard integration.
    """
    validate_routing_graph(graph)
    validate_scenarios(graph, scenarios)
    for points, name in ((origins, "Origins"), (facilities, "Facilities")):
        if not points or len({p["id"] for p in points}) != len(points):
            raise ValueError(f"{name} must be nonempty and have unique IDs.")
        if any(not isinstance(p["id"], str) or not p["id"].strip() for p in points):
            raise ValueError(f"{name} must have nonempty string IDs.")
        if any(p["node"] not in graph for p in points):
            raise ValueError(f"{name} reference nodes outside the graph.")
    caps = tuple(sorted(set((*sensitivity_caps, delay_cap_min))))
    if any(not math.isfinite(cap) or cap <= 0 for cap in caps):
        raise ValueError("Sensitivity delay caps must be positive and finite.")
    destinations = {facility["node"] for facility in facilities}
    baseline = nx.multi_source_dijkstra_path_length(
        graph.reverse(copy=False), destinations, weight="travel_time"
    )
    index = graph_edge_index(graph)
    rows, edge_rows, sensitivity, impacts = [], [], [], []
    for scenario in scenarios:
        closed = graph.copy()
        closed.remove_edges_from(index[identity] for identity in scenario.edge_ids)
        after = nx.multi_source_dijkstra_path_length(
            closed.reverse(copy=False), destinations, weight="travel_time"
        )
        metrics = consequence_metrics(origins, baseline, after, delay_cap_min=delay_cap_min)
        row = dict(
            scenario_id=scenario.scenario_id, kind=scenario.kind,
            n_closed_edges=len(scenario.edge_ids), **metrics,
        )
        rows.append(row)
        if scenario.kind == "single_link":
            edge_rows.extend(dict(edge_id=identity, **row) for identity in scenario.edge_ids)
        for cap in caps:
            sensitivity.append(dict(
                scenario_id=scenario.scenario_id, kind=scenario.kind,
                **consequence_metrics(origins, baseline, after, delay_cap_min=cap),
            ))
        for origin in origins:
            before_seconds = baseline.get(origin["node"])
            after_seconds = after.get(origin["node"])
            impacts.append(dict(
                scenario_id=scenario.scenario_id, origin_id=origin["id"], node=origin["node"],
                baseline_minutes=before_seconds / 60 if before_seconds is not None else None,
                closure_minutes=after_seconds / 60 if after_seconds is not None else None,
                additional_minutes=(max(after_seconds - before_seconds, 0) / 60
                                    if before_seconds is not None and after_seconds is not None
                                    else None),
                newly_unreachable=before_seconds is not None and after_seconds is None,
                population=origin.get("population"),
            ))
    edge_metrics = pd.DataFrame(edge_rows)
    if not edge_metrics.empty and edge_metrics.edge_id.duplicated().any():
        raise ValueError("Repeated single-link scenarios would duplicate per-edge consequences.")
    return ScenarioResults(
        pd.DataFrame(rows), edge_metrics, pd.DataFrame(sensitivity), pd.DataFrame(impacts)
    )

"""Maps of road topology, pilot routes and hypothetical closures."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import osmnx as ox
import pandas as pd
from matplotlib.colors import LogNorm
from matplotlib.lines import Line2D

from bicaz_lifeline.network.graph import edge_id
from bicaz_lifeline.network.scenarios import ClosureScenario
from bicaz_lifeline.network.simulation import AccessibilityResult


def plot_network(graph: nx.MultiDiGraph, path: Path, route: list | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = ox.plot_graph(
        graph, node_size=0, edge_linewidth=0.45, edge_color="#404040",
        bgcolor="white", show=False, close=False,
    )
    if route is not None and len(route) > 1:
        ox.routing.route_to_gdf(graph, route, weight="travel_time").plot(
            ax=ax, color="red", linewidth=3
        )
    fig.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(fig)


def plot_population(graph: nx.MultiDiGraph, origins: pd.DataFrame, path: Path) -> None:
    fig, ax = ox.plot_graph(
        graph, node_size=0, edge_color="#cccccc", bgcolor="white",
        edge_linewidth=.4, show=False, close=False,
    )
    positive = origins[origins.population > 0]
    minimum, maximum = float(positive.population.min()), float(positive.population.max())
    markers = ax.scatter(
        positive.lon, positive.lat, c=positive.population,
        s=8 + 60 * np.sqrt(positive.population / maximum), cmap="viridis",
        norm=LogNorm(vmin=minimum, vmax=max(maximum, minimum * 1.01)), alpha=.8, zorder=5,
    )
    fig.colorbar(markers, ax=ax, label="Assigned residents per road node")
    ax.set_title("Population-weighted road network — allocated native raster cells")
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(fig)


def plot_scenarios(graph: nx.MultiDiGraph, scenarios: list[ClosureScenario], path: Path) -> None:
    fig, ax = ox.plot_graph(
        graph, node_size=0, edge_color="#cccccc", bgcolor="white",
        edge_linewidth=.4, show=False, close=False,
    )
    edges = ox.convert.graph_to_gdfs(graph, nodes=False)
    edges["edge_id"] = [edge_id(*key) for key in edges.index]
    for kind, color, width in (("spatial_cluster", "#d73027", 2), ("single_link", "#2166ac", 3)):
        ids = {identity for scenario in scenarios if scenario.kind == kind
               for identity in scenario.edge_ids}
        if ids:
            edges[edges.edge_id.isin(ids)].plot(ax=ax, color=color, linewidth=width)
    ax.legend(handles=[
        Line2D([0], [0], color="#2166ac", lw=3, label="Physical-link closures"),
        Line2D([0], [0], color="#d73027", lw=2, label="Roads intersecting circular footprints"),
    ])
    ax.set_title("Hypothetical DN15 closure locations and spatially correlated footprints")
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(fig)


def plot_accessibility(
    graph: nx.MultiDiGraph, result: AccessibilityResult,
    origins: list[dict], facilities: list[dict], path: Path,
) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(16, 9))
    colors = ["#2166ac", "#762a83", "#1b7837", "#bf812d", "#008080"]
    for ax, scenario in zip(axes, ["baseline", "closure"], strict=True):
        ox.plot_graph(
            graph, ax=ax, node_size=0, edge_color="#cccccc", bgcolor="white",
            edge_linewidth=.4, show=False, close=False,
        )
        network = graph if scenario == "baseline" else result.closed_graph
        for index, origin in enumerate(origins):
            color = colors[index % len(colors)]
            facility = result.best_facilities[origin["id"], scenario]
            if facility:
                route = result.routes[origin["id"], facility["id"], scenario]
                if len(route) > 1:
                    ox.routing.route_to_gdf(network, route, weight="travel_time").plot(
                        ax=ax, color=color, linewidth=2
                    )
            ax.scatter(origin["snap_lon"], origin["snap_lat"], color=color, s=28, zorder=5)
            ax.annotate(
                origin["name"], (origin["snap_lon"], origin["snap_lat"]),
                xytext=(5, -12), textcoords="offset points", fontsize=8,
            )
        for facility in facilities:
            ax.scatter(
                facility["snap_lon"], facility["snap_lat"], marker="*",
                color="black", s=100, zorder=6,
            )
            ax.annotate(
                facility["name"], (facility["snap_lon"], facility["snap_lat"]),
                xytext=(5, 8), textcoords="offset points", fontsize=8,
            )
        ox.convert.graph_to_gdfs(graph, nodes=False).loc[result.removed_edges].plot(
            ax=ax, color="red", linewidth=5
        )
        ax.set_title(f"{scenario.capitalize()} — fastest reachable pilot hospital")
    fig.text(
        .5, .02, "Stars = hospital proxies · Red = hypothetical DN15 closure · "
        "Road data © OpenStreetMap contributors", ha="center",
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(fig)

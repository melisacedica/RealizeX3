"""Maps of road topology, pilot routes and hypothetical closures."""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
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
    singles = sum(s.kind == "single_link" for s in scenarios)
    clusters = sum(s.kind == "spatial_cluster" for s in scenarios)
    handles = [Line2D([0], [0], color="#2166ac", lw=3, label="Physical-link closures")]
    if clusters:
        handles.append(Line2D(
            [0], [0], color="#d73027", lw=2, label="Roads intersecting circular footprints"
        ))
    ax.legend(handles=handles)
    ax.set_title(f"DN15 closure coverage — {singles} physical links, {clusters} footprints")
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(fig)


def plot_closure_case(
    roads: gpd.GeoDataFrame, closed_edges: gpd.GeoDataFrame,
    points: gpd.GeoDataFrame, facilities: list[dict], routes: list[dict],
    example: dict, metrics: dict, path: Path, *, context_points: pd.DataFrame | None = None,
    population_epoch: int | None = None,
) -> None:
    """Show population access before closure and added delay/lost access after closure."""
    route_edges = gpd.GeoDataFrame.from_features(routes, crs="EPSG:4326") if routes else None
    bounds = [points.total_bounds, closed_edges.total_bounds]
    bounds.append(np.array([
        min(f["snap_lon"] for f in facilities), min(f["snap_lat"] for f in facilities),
        max(f["snap_lon"] for f in facilities), max(f["snap_lat"] for f in facilities),
    ]))
    if route_edges is not None:
        bounds.append(route_edges.total_bounds)
    bounds = np.asarray(bounds)
    west, south = bounds[:, :2].min(axis=0)
    east, north = bounds[:, 2:].max(axis=0)
    pad_x, pad_y = max((east - west) * .08, .01), max((north - south) * .08, .01)
    fig, axes = plt.subplots(1, 2, figsize=(17, 8))
    lost = points[points.newly_unreachable]
    closure_point = closed_edges.geometry.iloc[0].interpolate(.5, normalized=True)
    pop_max = max(float(points.population.max()), 1)
    for ax, scenario in zip(axes, ("baseline", "closure"), strict=True):
        roads.plot(ax=ax, color="#d6d6d6", linewidth=.5, zorder=1)
        ax.scatter(points.lon, points.lat, s=5, c="#bdbdbd", alpha=.6, zorder=2)
        values = points.baseline_minutes if scenario == "baseline" else points.additional_minutes
        visible = values.notna() if scenario == "baseline" else values.fillna(0) > 1e-6
        if visible.any():
            layer = ax.scatter(
                points.loc[visible, "lon"], points.loc[visible, "lat"], c=values[visible],
                s=6 + 45 * np.sqrt(points.loc[visible, "population"] / pop_max),
                cmap="viridis" if scenario == "baseline" else "YlOrRd",
                vmin=0, vmax=max(float(values[visible].max()), 1), alpha=.85, zorder=3,
            )
            fig.colorbar(layer, ax=ax, shrink=.65, pad=.015, label=(
                "Best hospital travel time (min)" if scenario == "baseline"
                else "Added travel time among still-served origins (min)"
            ))
        if scenario == "closure" and not lost.empty:
            ax.scatter(
                lost.lon, lost.lat, marker="x", c="#b2182b", linewidths=1.3,
                s=18 + 50 * np.sqrt(lost.population / pop_max), zorder=6,
            )
        closed_edges.plot(ax=ax, color="#d73027", linewidth=4, zorder=5)
        ax.scatter(closure_point.x, closure_point.y, marker="D", s=38, c="#d73027",
                   edgecolor="black", linewidth=.6, zorder=10)
        ax.annotate("Closure C", (closure_point.x, closure_point.y), xytext=(15, 18),
                    textcoords="offset points", fontsize=8, color="#b2182b", zorder=11,
                    bbox=dict(facecolor="white", alpha=.85, edgecolor="none", pad=1),
                    arrowprops=dict(arrowstyle="-", color="#b2182b"))
        if route_edges is not None:
            selected = route_edges[route_edges.scenario == scenario]
            if not selected.empty:
                selected.plot(ax=ax, color="#2166ac", linewidth=2.1, zorder=4)
        for facility in facilities:
            ax.scatter(facility["snap_lon"], facility["snap_lat"], marker="*", s=120,
                       color="black", edgecolor="white", linewidth=.5, zorder=8)
            ax.annotate(facility["name"], (facility["snap_lon"], facility["snap_lat"]),
                        xytext=(5, 7), textcoords="offset points", fontsize=8, zorder=9)
        if context_points is not None:
            for point in context_points.itertuples():
                ax.annotate(point.name, (float(point.lon), float(point.lat)),
                            xytext=(4, -9), textcoords="offset points", fontsize=7, color="#444444")
        ax.annotate("E", (example["lon"], example["lat"]), xytext=(-8, 5),
                    textcoords="offset points", fontweight="bold", fontsize=10, zorder=10)
        ax.set(xlim=(west - pad_x, east + pad_x), ylim=(south - pad_y, north + pad_y),
               xlabel="Longitude", ylabel="Latitude",
               title="Baseline access" if scenario == "baseline" else "After physical-link closure")
    fig.suptitle(
        f"DN15 single-link scenario · LII {metrics['lii']:.4f} · "
        f"{metrics['isolated_pop']:,.1f} estimated residents without modeled hospital access\n"
        f"{metrics['scenario_id']}", fontsize=12, y=.98,
    )
    handles = [
        Line2D([0], [0], color="#d73027", lw=4, label="C: scenario closure location"),
        Line2D([0], [0], color="#2166ac", lw=2, label="Example fastest route from E"),
        Line2D([0], [0], marker="*", color="black", lw=0, markersize=10,
               label="Eligible hospital proxy"),
        Line2D([0], [0], marker="x", color="#b2182b", lw=0, markersize=7,
               label="No hospital route after closure"),
    ]
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(.5, .085), ncol=4, fontsize=8)
    descriptions = []
    for scenario in ("baseline", "closure"):
        result = example[scenario]
        descriptions.append(
            f"{scenario}: {result['facility']} ({result['minutes']:.1f} min)"
            if result["minutes"] is not None else f"{scenario}: no hospital route"
        )
    fig.text(.5, .065, "Example E — " + " → ".join(descriptions), ha="center", fontsize=8)
    fig.text(
        .5, .025, f"Population at road nodes (epoch: {population_epoch or 'see manifest'}) · "
        "OSM travel-time estimates · "
        "two hospital proxies · consequence scenario, not landslide risk", ha="center", fontsize=8,
    )
    fig.subplots_adjust(left=.05, right=.98, bottom=.18, top=.88, wspace=.18)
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

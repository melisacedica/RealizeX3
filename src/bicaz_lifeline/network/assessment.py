"""Consequence-only ordering and inspectable case studies for physical-link sweeps."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import geopandas as gpd
import networkx as nx
import numpy as np
import osmnx as ox
import pandas as pd

from bicaz_lifeline.network.graph import edge_id


def rank_link_consequences(metrics: pd.DataFrame, impacts: pd.DataFrame) -> pd.DataFrame:
    """Order single-link consequences; do not interpret LII as landslide risk.

    Impact profiles identify equal per-origin closure travel times after rounding
    to 1e-6 minutes. They deduplicate displayed case maps, never the assessed links.
    """
    required = {"scenario_id", "kind", "lii", "isolated_pop", "mean_delay_min"}
    if not required.issubset(metrics.columns):
        raise ValueError("Scenario metrics lack the population-based consequence columns.")
    rankings = metrics[metrics.kind == "single_link"].copy()
    if rankings.empty or rankings.scenario_id.duplicated().any():
        raise ValueError("Consequence ranking needs unique single-link scenarios.")
    for column in ("lii", "isolated_pop"):
        values = pd.to_numeric(rankings[column], errors="raise")
        if values.isna().any() or not np.isfinite(values).all() or (values < 0).any():
            raise ValueError(f"Consequence ranking requires finite non-negative {column}.")
        rankings[column] = values
    if (rankings.lii > 1).any():
        raise ValueError("LII must be in [0, 1].")
    if not {"scenario_id", "origin_id", "closure_minutes"}.issubset(impacts.columns):
        raise ValueError("Origin impacts lack scenario IDs, origin IDs or closure times.")
    selected = impacts[impacts.scenario_id.isin(rankings.scenario_id)]
    if selected.duplicated(["scenario_id", "origin_id"]).any():
        raise ValueError("Repeated scenario/origin impacts cannot define a case profile.")
    origin_sets = selected.groupby("scenario_id").origin_id.agg(frozenset)
    if set(origin_sets.index) != set(rankings.scenario_id) or len(set(origin_sets)) != 1:
        raise ValueError("All assessed scenarios must contain the same origin IDs.")
    profiles = {}
    for identity, group in selected.groupby("scenario_id"):
        minutes = group.sort_values("origin_id").closure_minutes.to_numpy(dtype=float)
        if np.isinf(minutes).any() or (minutes[np.isfinite(minutes)] < 0).any():
            raise ValueError("Closure minutes must be non-negative or null for unreachable.")
        vector = np.nan_to_num(np.round(minutes, 6), nan=-1).astype("<f8")
        profiles[identity] = hashlib.sha256(vector.tobytes()).hexdigest()
    rankings["impact_profile"] = rankings.scenario_id.map(profiles)
    rankings["rank_lii"] = rankings.lii.rank(ascending=False, method="min").astype(int)
    rankings["rank_isolated_pop"] = rankings.isolated_pop.rank(
        ascending=False, method="min"
    ).astype(int)
    return rankings.sort_values(
        ["lii", "isolated_pop", "mean_delay_min", "scenario_id"],
        ascending=[False, False, False, True], na_position="last",
    ).reset_index(drop=True)


def select_case_studies(rankings: pd.DataFrame, count: int = 3) -> pd.DataFrame:
    if count < 1:
        raise ValueError("At least one case map must be requested.")
    distinct = rankings.drop_duplicates("impact_profile")
    chosen = [distinct.iloc[0].scenario_id]
    reasons = {chosen[0]: "Highest LII"}
    if count > 1 and distinct.isolated_pop.max() > 0:
        most_isolated = distinct.sort_values(
            ["isolated_pop", "lii", "scenario_id"], ascending=[False, False, True]
        ).iloc[0].scenario_id
        if most_isolated not in chosen:
            chosen.append(most_isolated)
            reasons[most_isolated] = "Largest newly service-isolated population"
    for identity in distinct.scenario_id:
        if len(chosen) >= count:
            break
        if identity not in chosen:
            chosen.append(identity)
            reasons[identity] = "Next highest LII with a distinct impact profile"
    result = distinct.set_index("scenario_id").loc[chosen].reset_index()
    result["selection_reason"] = result.scenario_id.map(reasons)
    return result


def case_population(
    origins: pd.DataFrame, impacts: pd.DataFrame, scenario_id: str,
) -> gpd.GeoDataFrame:
    """Attach one scenario's consequences to the fixed population origin locations."""
    rows = impacts[impacts.scenario_id == scenario_id].drop(columns=["population"])
    points = origins.merge(
        rows, left_on="id", right_on="origin_id", validate="one_to_one", how="inner",
        suffixes=("", "_impact"),
    )
    if len(points) != len(origins) or not points.node.eq(points.node_impact).all():
        raise ValueError("Case impacts must match every fixed population origin and node.")
    return gpd.GeoDataFrame(
        points.drop(columns="node_impact"), geometry=gpd.points_from_xy(points.lon, points.lat),
        crs="EPSG:4326",
    )


def representative_routes(
    graph: nx.MultiDiGraph, closed: nx.MultiDiGraph,
    points: gpd.GeoDataFrame, facilities: list[dict],
) -> tuple[dict, list[dict]]:
    """Map a lost origin if available, otherwise a high-burden retained origin's detour."""
    delayed = points[points.additional_minutes.fillna(0) > 1e-6].copy()
    lost = points[points.newly_unreachable]
    if not lost.empty:
        example = lost.sort_values(["population", "id"], ascending=[False, True]).iloc[0]
        selection = "Largest newly service-isolated population origin"
    elif not delayed.empty:
        delayed["burden"] = delayed.population * delayed.additional_minutes
        example = delayed.sort_values(["burden", "id"], ascending=[False, True]).iloc[0]
        selection = "Largest population-times-delay burden among still-served origins"
    else:
        example = points.sort_values(["population", "id"], ascending=[False, True]).iloc[0]
        selection = "Largest population origin; no new loss of access or material delay"
    manifest = dict(
        origin_id=example.id, node=int(example.node),
        lon=float(example.lon), lat=float(example.lat),
        population=float(example.population), selection=selection,
    )
    features = []
    for scenario, network in (("baseline", graph), ("closure", closed)):
        distances, paths = nx.single_source_dijkstra(
            network, int(example.node), weight="travel_time"
        )
        eligible = [facility for facility in facilities if facility["node"] in distances]
        facility = min(
            eligible, key=lambda f, distances=distances: (distances[f["node"]], f["id"])
        ) if eligible else None
        manifest[scenario] = dict(
            facility_id=facility["id"] if facility else None,
            facility=facility["name"] if facility else None,
            minutes=float(distances[facility["node"]] / 60) if facility else None,
        )
        if facility is None:
            continue
        route = paths[facility["node"]]
        if len(route) < 2:
            continue
        edges = ox.routing.route_to_gdf(network, route, weight="travel_time")
        for (u, v, key), edge in edges.iterrows():
            features.append(dict(
                type="Feature", geometry=edge.geometry.__geo_interface__, properties=dict(
                    scenario=scenario, origin_id=example.id, facility_id=facility["id"],
                    u=int(u), v=int(v), key=int(key), edge_id=edge_id(u, v, key),
                ),
            ))
    return manifest, features


def write_assessment_report(
    rankings: pd.DataFrame, selected: pd.DataFrame, sweep: dict,
    scenarios: dict, case_dir: Path, map_dir: Path, path: Path,
) -> None:
    """Write a portable, reproducible summary of the consequence-only assessment."""
    population = sweep["population_manifest"]
    top = rankings.iloc[0]
    isolated = rankings[rankings.isolated_pop > 0]
    positive = rankings[rankings.lii > 1e-12]
    rows = [
        f"| {row.rank_lii} | `{row.scenario_id}` | {row.lii:.6f} | "
        f"{row.isolated_pop:.2f} | {row.mean_delay_min:.2f} |"
        for row in rankings.head(10).itertuples()
    ]

    def link(target: Path) -> str:
        return Path(os.path.relpath(target.resolve(), path.parent.resolve())).as_posix()

    cases = [
        f"- [Case {number}: {row.selection_reason}]({link(map_dir / f'case_{number:02d}.png')}) "
        f"— `{row.scenario_id}`, LII {row.lii:.6f}, "
        f"{row.isolated_pop:.2f} estimated residents newly without modeled hospital access."
        for number, row in enumerate(selected.itertuples(), start=1)
    ]
    lines = [
        "# Full DN15 single-link consequence assessment", "",
        f"Assessed **{len(rankings)} physical DN15 links** in the configured study bbox "
        f"using the frozen graph. Selection mode: `{scenarios.get('selection_mode', 'sampled')}`.",
        "This is a consequence-only ordering, not a landslide hazard or risk ranking.", "",
        f"Study bbox (WGS84, west/south/east/north): `{scenarios.get('study_bbox')}`.",
        f"Population: {population.get('assigned_population', top.baseline_served_pop):,.2f} "
        f"estimated residents at fixed road-node origins. "
        f"Source: {population.get('population_source', 'supplied population counts')}; "
        f"epoch: {population.get('epoch', 'not recorded')}.",
        f"Excluded beyond the allocation threshold: "
        f"{population.get('beyond_snap_population', 0):,.2f} estimated residents. "
        "Excluded residents are not classified as served or isolated.",
        f"Destinations: the two Bicaz and Târgu Neamț hospital access proxies. "
        f"Primary LII delay cap: {sweep['delay_cap_min']:g} minutes.", "",
        "## Results", "",
        f"- Links with a nonzero modeled consequence: {len(positive)} of {len(rankings)}.",
        f"- Links causing new loss of access to both hospitals: {len(isolated)}.",
        f"- Distinct closure travel-time profiles: {rankings.impact_profile.nunique()}.",
        f"- Highest LII: {top.lii:.6f}; mean added time among still-served residents: "
        f"{top.mean_delay_min:.2f} minutes.", "",
        "| LII rank | Scenario | LII | Newly service-isolated residents | Mean added minutes |",
        "|---:|---|---:|---:|---:|", *rows, "",
        "Ties share the minimum rank. Mean delay is population-weighted over residents "
        "with access before and after closure. Unreachable trips have no finite delay.", "",
        "## Detailed cases", "", *cases, "",
        "Case selection takes the highest LII, then the largest isolated population if "
        "different, then remaining high-LII profiles. Duplicate travel-time profiles are "
        "skipped only for display, using closure times rounded to 1e-6 minutes. "
        "All physical links remain in the complete consequence table.", "",
        "The maps show baseline hospital access, added travel time, newly unreachable "
        "population origins, closure location C and a representative route from E. "
        "For an isolation case E is the largest newly isolated origin; otherwise E is "
        "the retained origin with largest population-times-delay burden.", "",
        "## Artifacts and provenance", "",
        f"- [All physical-link consequences]({link(case_dir / 'consequence_rankings.csv')}).",
        f"- [Selected cases]({link(case_dir / 'selected_cases.csv')}).",
        f"- [Case metadata and checksums]({link(case_dir / 'case_maps_manifest.json')}).",
        "- Each case also includes population-point GeoJSON, route GeoJSON and metrics JSON.",
        f"- Graph SHA-256: `{sweep['graph_sha256']}`.",
        f"- Scenario SHA-256: `{sweep['scenarios_sha256']}`.", "",
        "## Limits", "",
        "Coverage is complete for physical links tagged exactly DN15 intersecting the "
        "configured bbox in this saved graph. It is not coverage of all regional roads, "
        "Person 2's full corridor, or larger graph extents. A whole simplified edge "
        "and its matching physical representations are removed per scenario.", "",
        "The two-hospital destination set, access points, inferred road speeds, "
        "population snapping and possible missing detours still need validation. "
        "Fractional estimates below a few residents must not be described as an "
        "isolated village. The proposed LII is not a probability. Population, graph "
        "and pilot outputs were retained; no slope hazard or final Models A–D "
        "ranking was fabricated.", "",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")

"""File-producing population, scenario, consequence and model-ranking workflows."""

from __future__ import annotations

import hashlib
import json
import tempfile
from dataclasses import asdict
from pathlib import Path

import geopandas as gpd
import pandas as pd

from bicaz_lifeline.config import ProjectPaths, load_config
from bicaz_lifeline.contracts import SharedArtifacts
from bicaz_lifeline.network.consequences import evaluate_scenarios
from bicaz_lifeline.network.evaluation import (
    DEFAULT_UNCERTAINTY_WEIGHTS,
    build_rankings,
    compare_models,
    ranking_sensitivity,
)
from bicaz_lifeline.network.graph import load_road_graph
from bicaz_lifeline.network.population import (
    PILOT_DATA,
    graph_bounds,
    population_from_raster,
    read_points,
)
from bicaz_lifeline.network.scenarios import ClosureScenario, build_scenarios, validate_scenarios
from bicaz_lifeline.network.viz import plot_population, plot_scenarios

ANALYSIS_COMMANDS = {"population", "scenarios", "sweep", "rank"}


def checksum(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _write_json(path: Path, document: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def _read_table(path: Path) -> pd.DataFrame:
    if path.suffix.lower() == ".csv":
        return pd.read_csv(path, dtype={"id": str, "edge_id": str, "slope_id": str})
    if path.suffix.lower() == ".parquet":
        return pd.read_parquet(path)
    raise ValueError("Input tables must be .csv or .parquet.")


def _check_graph_hash(manifest: dict, graph_path: Path) -> None:
    if manifest.get("graph_sha256") != checksum(graph_path):
        raise ValueError("Input manifest refers to another graph snapshot; regenerate the input.")


def run_population(args) -> None:
    cfg = load_config(args.config)
    graph = load_road_graph(args.graph)
    bbox = tuple(args.bbox or cfg["spatial"]["aoi_bbox_wgs84"])
    origins, audit = population_from_raster(
        graph, args.raster, bbox, max_snap_m=args.max_snap_m
    )
    args.output.mkdir(parents=True, exist_ok=True)
    table_path = args.output / "population_origins.csv"
    origins.to_csv(table_path, index=False)
    _write_json(args.output / "run.json", dict(
        kind="population", graph_sha256=checksum(args.graph), raster=str(args.raster.resolve()),
        raster_sha256=checksum(args.raster), origins_sha256=checksum(table_path),
        population_source=args.source, epoch=args.epoch, max_snap_m=args.max_snap_m, **audit,
    ))
    plot_population(graph, origins, args.map_output)
    print(f"Allocated {audit['assigned_population']:.2f} residents to {len(origins)} road nodes.")
    print(f"Saved {table_path}; review run.json for excluded population and NoData coverage.")


def run_scenarios(args) -> None:
    cfg = load_config(args.config)
    graph = load_road_graph(args.graph)
    scenarios = build_scenarios(
        graph, max_links=args.max_links, radius_m=args.radius_m,
        bbox=tuple(cfg["spatial"]["aoi_bbox_wgs84"]),
        projected_crs=cfg["spatial"]["crs_projected"],
    )
    _write_json(args.output, dict(
        graph_sha256=checksum(args.graph), graph=str(args.graph.resolve()),
        selection="DN15 links sampled south-to-north in the study bbox",
        study_bbox=cfg["spatial"]["aoi_bbox_wgs84"],
        max_links=args.max_links, radius_m=args.radius_m,
        projected_crs=cfg["spatial"]["crs_projected"],
        scenarios=[asdict(scenario) for scenario in scenarios],
        interpretation="Hypothetical physical-link and circular-footprint closures.",
    ))
    plot_scenarios(graph, scenarios, args.map_output)
    print(f"Saved {len(scenarios)} scenarios to {args.output}")


def run_sweep(args) -> None:
    cfg = load_config(args.config)
    graph = load_road_graph(args.graph)
    document = json.loads(args.scenarios.read_text())
    _check_graph_hash(document, args.graph)
    scenarios = [ClosureScenario(
        item["scenario_id"], item["kind"], tuple(item["edge_ids"]),
        tuple(item.get("seed_edge_ids", ())), item.get("radius_m"),
    ) for item in document["scenarios"]]
    validate_scenarios(graph, scenarios)
    if args.population_origins is None:
        origins = read_points(
            args.settlements, "settlement", graph, graph_bounds(graph), args.max_snap_m
        )
        # Population in an ad-hoc settlement CSV must not bypass raster provenance checks.
        if any("population" in origin for origin in origins):
            raise ValueError("Use --population-origins with its manifest for population weighting.")
        population_manifest = None
    else:
        population_manifest = json.loads(
            args.population_origins.with_name("run.json").read_text()
        )
        _check_graph_hash(population_manifest, args.graph)
        if population_manifest.get("kind") != "population" or (
            population_manifest.get("origins_sha256") != checksum(args.population_origins)
        ):
            raise ValueError("Population table does not match its allocation manifest.")
        table = _read_table(args.population_origins)
        if not {"id", "name", "node", "population", "lat", "lon"}.issubset(table.columns):
            raise ValueError("Population origins are missing required allocation columns.")
        origins = table.to_dict("records")
    facilities = read_points(
        args.facilities, "facility", graph, graph_bounds(graph), args.max_snap_m
    )
    if args.service_type:
        facilities = [f for f in facilities if f.get("service_type") == args.service_type]
    categories = {f.get("service_type") for f in facilities if f.get("service_type")}
    if len(categories) > 1:
        raise ValueError("Choose --service-type; destinations must represent one eligible service.")
    lii_cfg = cfg.get("network", {}).get("lii", {})
    delay_cap = (args.delay_cap_min if args.delay_cap_min is not None
                 else lii_cfg.get("delay_cap_min", 60))
    caps = tuple(lii_cfg.get("sensitivity_delay_caps_min", [30, 60, 120]))
    results = evaluate_scenarios(
        graph, origins, facilities, scenarios, delay_cap_min=delay_cap, sensitivity_caps=caps
    )
    args.output.mkdir(parents=True, exist_ok=True)
    tables = {
        "scenario_metrics.csv": results.scenarios,
        "edge_metrics.csv": results.edge_metrics.assign(graph_sha256=checksum(args.graph)),
        "lii_sensitivity.csv": results.sensitivity, "origin_impacts.csv": results.origin_impacts,
    }
    for name, table in tables.items():
        table.to_csv(args.output / name, index=False)
    _write_json(args.output / "run.json", dict(
        kind="scenario_sweep", graph_sha256=checksum(args.graph),
        scenarios_sha256=checksum(args.scenarios), facilities_sha256=checksum(args.facilities),
        origins_sha256=checksum(args.population_origins or args.settlements),
        population_manifest=population_manifest, service_type=args.service_type,
        max_snap_m=args.max_snap_m, delay_cap_min=delay_cap,
        lii_definition="(newly_isolated_pop + capped_population_delay_burden) "
        "/ baseline_served_pop",
        population_status="available" if population_manifest else "unavailable",
        outputs_sha256={name: checksum(args.output / name) for name in tables},
        interpretation="Unreachable means no eligible service inside this graph.",
    ))
    print(f"Saved {len(scenarios)} scenario results to {args.output}")
    if population_manifest is None:
        print("Population unavailable: LII and population totals remain empty.")


def run_rankings(args) -> None:
    if args.output.suffix.lower() != ".parquet":
        raise ValueError("Shared rankings must use the .parquet contract format.")
    if not args.overwrite and (
        args.output.exists() or args.output.with_suffix(".manifest.json").exists()
    ):
        raise FileExistsError("Rankings already exist; use --overwrite to replace them.")
    metrics = _read_table(args.edge_metrics)
    road_manifest = json.loads(args.road_edges.with_suffix(".manifest.json").read_text())
    sweep_manifest = json.loads(args.edge_metrics.with_name("run.json").read_text())
    expected = road_manifest.get("graph_sha256")
    if not expected or sweep_manifest.get("graph_sha256") != expected:
        raise ValueError("Road handoff and consequence metrics use different graph snapshots.")
    if sweep_manifest.get("population_status") != "available":
        raise ValueError("Population-weighted consequences are required before model rankings.")
    recorded = sweep_manifest.get("outputs_sha256", {}).get(args.edge_metrics.name)
    if recorded != checksum(args.edge_metrics):
        raise ValueError("Per-edge consequence file does not match its sweep manifest.")
    if "graph_sha256" not in metrics or not metrics.graph_sha256.eq(expected).all():
        raise ValueError("Consequence rows must identify the shared graph snapshot.")
    road_edges = gpd.read_file(args.road_edges, layer="road_edges")
    hazards, links = _read_table(args.hazards), _read_table(args.links)
    rankings, coverage = build_rankings(metrics, hazards, links, set(road_edges.edge_id))
    details, comparison = ranking_sensitivity(metrics, hazards, links, set(road_edges.edge_id))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="lii-rankings-", dir=args.output.parent) as temporary:
        staged = Path(temporary) / args.output.name
        rankings.to_parquet(staged, index=False)
        staged.replace(args.output)
    args.diagnostics.mkdir(parents=True, exist_ok=True)
    coverage.to_csv(args.diagnostics / "coverage.csv", index=False)
    details.to_csv(args.diagnostics / "sensitivity_rankings.csv", index=False)
    comparison.to_csv(args.diagnostics / "sensitivity_comparison.csv", index=False)
    compare_models(rankings).to_csv(args.diagnostics / "model_comparison.csv", index=False)
    _write_json(args.output.with_suffix(".manifest.json"), dict(
        graph_sha256=expected, edge_metrics_sha256=checksum(args.edge_metrics),
        slope_hazards_sha256=checksum(args.hazards), slope_edge_links_sha256=checksum(args.links),
        road_edges_sha256=checksum(args.road_edges), delay_cap_min=sweep_manifest["delay_cap_min"],
        aggregation="max", uncertainty_weights=DEFAULT_UNCERTAINTY_WEIGHTS,
        risk_formula="LII * max(H_model * exposure_weight * uncertainty_weight)",
        ranked_edges=len(rankings), coverage=coverage.status.value_counts().to_dict(),
    ))
    print(f"Saved rankings for {len(rankings)} assessed directed edges to {args.output}")


def add_analysis_commands(commands) -> None:
    paths, shared = ProjectPaths(), SharedArtifacts()
    working = paths.processed / "p3_network"
    for name in ("population", "scenarios", "sweep"):
        parser = commands.add_parser(name, help=f"Run the {name} workflow.")
        parser.add_argument("--graph", type=Path, default=paths.raw / "osm/bicaz_roads.graphml")
        parser.add_argument("--config", type=Path)
        if name == "population":
            parser.add_argument("--raster", type=Path, required=True)
            parser.add_argument("--epoch", type=int, required=True)
            parser.add_argument("--source", default="GHSL GHS-POP; people per cell")
            parser.add_argument("--bbox", type=float, nargs=4, metavar=("W", "S", "E", "N"))
            parser.add_argument("--max-snap-m", type=float, default=1000)
            parser.add_argument("--output", type=Path, default=working / "population")
            parser.add_argument("--map-output", type=Path,
                                default=paths.maps / "p3_network_population_map.png")
        elif name == "scenarios":
            parser.add_argument("--max-links", type=int, default=5)
            parser.add_argument("--radius-m", type=float, default=250)
            parser.add_argument("--output", type=Path, default=working / "scenarios.json")
            parser.add_argument("--map-output", type=Path,
                                default=paths.maps / "p3_closure_scenarios.png")
        else:
            parser.add_argument("--scenarios", type=Path, default=working / "scenarios.json")
            parser.add_argument("--population-origins", type=Path)
            parser.add_argument("--settlements", type=Path, default=PILOT_DATA / "settlements.csv")
            parser.add_argument("--facilities", type=Path, default=PILOT_DATA / "facilities.csv")
            parser.add_argument("--service-type")
            parser.add_argument("--max-snap-m", type=float, default=1000)
            parser.add_argument("--delay-cap-min", type=float)
            parser.add_argument("--output", type=Path, default=working / "scenarios")
    parser = commands.add_parser("rank", help="Join team hazard/exposure inputs to per-edge LII.")
    parser.add_argument("--edge-metrics", type=Path, default=working / "scenarios/edge_metrics.csv")
    parser.add_argument("--road-edges", type=Path, default=shared.road_edges)
    parser.add_argument("--hazards", type=Path, default=shared.slope_hazards)
    parser.add_argument("--links", type=Path, default=shared.slope_edge_links)
    parser.add_argument("--output", type=Path, default=shared.lii_rankings)
    parser.add_argument("--diagnostics", type=Path, default=working / "evaluation")
    parser.add_argument("--overwrite", action="store_true")


def run_analysis_command(args) -> None:
    functions = {
        "population": run_population, "scenarios": run_scenarios,
        "sweep": run_sweep, "rank": run_rankings,
    }
    functions[args.command](args)

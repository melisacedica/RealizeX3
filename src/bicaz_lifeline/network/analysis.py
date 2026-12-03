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
from bicaz_lifeline.network.assessment import (
    case_population,
    rank_link_consequences,
    representative_routes,
    select_case_studies,
    write_assessment_report,
)
from bicaz_lifeline.network.consequences import evaluate_scenarios
from bicaz_lifeline.network.evaluation import (
    DEFAULT_UNCERTAINTY_WEIGHTS,
    build_rankings,
    compare_models,
    ranking_sensitivity,
)
from bicaz_lifeline.network.graph import load_road_graph, road_edges_from_graph
from bicaz_lifeline.network.population import (
    PILOT_DATA,
    graph_bounds,
    population_from_raster,
    read_points,
)
from bicaz_lifeline.network.scenarios import (
    ClosureScenario,
    build_scenarios,
    graph_edge_index,
    validate_scenarios,
)
from bicaz_lifeline.network.slope_integration import (
    EXPOSURE_POLICY,
    join_slope_consequences,
    prepare_slope_links,
)
from bicaz_lifeline.network.viz import plot_closure_case, plot_population, plot_scenarios

ANALYSIS_COMMANDS = {"population", "scenarios", "sweep", "rank", "case-maps", "integrate-slopes"}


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
        graph, max_links=None if args.all_links else args.max_links, radius_m=args.radius_m,
        bbox=tuple(cfg["spatial"]["aoi_bbox_wgs84"]),
        projected_crs=cfg["spatial"]["crs_projected"],
        include_footprints=not args.single_only,
    )
    _write_json(args.output, dict(
        graph_sha256=checksum(args.graph), graph=str(args.graph.resolve()),
        selection=("All DN15 physical links intersecting the study bbox" if args.all_links
                   else "DN15 links sampled south-to-north in the study bbox"),
        selection_mode="all" if args.all_links else "sampled",
        study_bbox=cfg["spatial"]["aoi_bbox_wgs84"],
        max_links=None if args.all_links else args.max_links, radius_m=args.radius_m,
        include_footprints=not args.single_only,
        physical_links=sum(s.kind == "single_link" for s in scenarios),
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


def run_case_maps(args) -> None:
    """Inspect an existing population sweep without changing its graph or pilot outputs."""
    graph = load_road_graph(args.graph)
    sweep = json.loads((args.results / "run.json").read_text())
    _check_graph_hash(sweep, args.graph)
    if sweep.get("population_status") != "available":
        raise ValueError("Case maps require population-weighted consequences.")
    scenarios_doc = json.loads(args.scenarios.read_text())
    _check_graph_hash(scenarios_doc, args.graph)
    if checksum(args.scenarios) != sweep["scenarios_sha256"]:
        raise ValueError("Scenario definitions do not match the assessed sweep.")
    for name in ("scenario_metrics.csv", "origin_impacts.csv"):
        if checksum(args.results / name) != sweep["outputs_sha256"][name]:
            raise ValueError(f"{name} does not match the sweep manifest.")
    if checksum(args.population_origins) != sweep["origins_sha256"]:
        raise ValueError("Population origins do not match the assessed sweep.")
    population_manifest = json.loads(args.population_origins.with_name("run.json").read_text())
    if (population_manifest != sweep["population_manifest"]
            or population_manifest.get("origins_sha256") != checksum(args.population_origins)):
        raise ValueError("Population allocation manifest does not match the assessed sweep.")
    if checksum(args.facilities) != sweep["facilities_sha256"]:
        raise ValueError("Facilities do not match the assessed sweep.")
    scenarios = [ClosureScenario(
        item["scenario_id"], item["kind"], tuple(item["edge_ids"]),
        tuple(item.get("seed_edge_ids", ())), item.get("radius_m"),
    ) for item in scenarios_doc["scenarios"]]
    validate_scenarios(graph, scenarios)
    metrics = _read_table(args.results / "scenario_metrics.csv")
    impacts = _read_table(args.results / "origin_impacts.csv")
    rankings = rank_link_consequences(metrics, impacts)
    if scenarios_doc.get("selection_mode") == "all":
        expected = build_scenarios(
            graph, max_links=None, include_footprints=False,
            bbox=tuple(scenarios_doc["study_bbox"]),
            projected_crs=scenarios_doc["projected_crs"],
        )
        if set(rankings.scenario_id) != {s.scenario_id for s in expected}:
            raise ValueError(
                "An all-links assessment must cover every eligible physical DN15 link."
            )
    selected = select_case_studies(rankings, args.count)
    population = _read_table(args.population_origins)
    facilities = read_points(
        args.facilities, "facility", graph, graph_bounds(graph), sweep["max_snap_m"]
    )
    if sweep.get("service_type"):
        facilities = [f for f in facilities if f.get("service_type") == sweep["service_type"]]
    roads = road_edges_from_graph(graph).to_crs("EPSG:4326")
    index = graph_edge_index(graph)
    by_id = {scenario.scenario_id: scenario for scenario in scenarios}
    context = pd.read_csv(PILOT_DATA / "settlements.csv")
    args.output.mkdir(parents=True, exist_ok=True)
    rankings.to_csv(args.output / "consequence_rankings.csv", index=False)
    selected.to_csv(args.output / "selected_cases.csv", index=False)
    artifacts = {}
    for number, (_, row) in enumerate(selected.iterrows(), start=1):
        scenario = by_id[row.scenario_id]
        closed = graph.copy()
        closed.remove_edges_from(index[identity] for identity in scenario.edge_ids)
        points = case_population(population, impacts, scenario.scenario_id)
        example, features = representative_routes(graph, closed, points, facilities)
        prefix = f"case_{number:02d}"
        population_path = args.output / f"{prefix}_population.geojson"
        population_path.write_text(points.to_json(drop_id=True), encoding="utf-8")
        routes_path = args.output / f"{prefix}_routes.geojson"
        _write_json(routes_path, dict(type="FeatureCollection", features=features))
        detail = json.loads(pd.DataFrame([row]).to_json(orient="records", double_precision=15))[0]
        metadata_path = args.output / f"{prefix}.json"
        _write_json(metadata_path, dict(
            graph_sha256=sweep["graph_sha256"], metrics=detail, example_route=example,
            closed_edge_ids=list(scenario.edge_ids), delay_cap_min=sweep["delay_cap_min"],
        ))
        map_path = args.map_output / f"{prefix}.png"
        plot_closure_case(
            roads, roads[roads.edge_id.isin(scenario.edge_ids)], points, facilities,
            features, example, detail, map_path, context_points=context,
            population_epoch=population_manifest.get("epoch"),
        )
        for artifact in (population_path, routes_path, metadata_path, map_path):
            artifacts[str(artifact)] = checksum(artifact)
    _write_json(args.output / "case_maps_manifest.json", dict(
        graph_sha256=sweep["graph_sha256"], scenarios_sha256=checksum(args.scenarios),
        source_outputs_sha256=sweep["outputs_sha256"], physical_links=len(rankings),
        distinct_impact_profiles=rankings.impact_profile.nunique(),
        selection_mode=scenarios_doc.get("selection_mode", "sampled"),
        selection="Highest LII, most isolated population, then next distinct LII profiles",
        profile_time_rounding_minutes=1e-6, artifacts_sha256=artifacts,
        rankings_sha256=checksum(args.output / "consequence_rankings.csv"),
        selected_cases_sha256=checksum(args.output / "selected_cases.csv"),
        interpretation="Consequence-only results; no slope hazard or landslide risk is inferred.",
    ))
    if args.report_output is not None:
        write_assessment_report(
            rankings, selected, sweep, scenarios_doc,
            args.output, args.map_output, args.report_output,
        )
    print(f"Ranked {len(rankings)} physical-link consequences; saved {len(selected)} case maps.")


def run_slope_integration(args) -> None:
    """Prepare a local P3 handoff, leaving source and shared artifacts untouched."""
    if args.output.exists() and any(args.output.iterdir()) and not args.overwrite:
        raise FileExistsError("Integration output already exists; use --overwrite to replace it.")
    inputs = {
        "source_links": args.source_links, "source_slopes": args.source_slopes,
        "road_edges": args.road_edges,
        "road_manifest": args.road_edges.with_suffix(".manifest.json"),
        "edge_metrics": args.edge_metrics,
        "sweep_manifest": args.edge_metrics.with_name("run.json"),
    }
    if args.source_script is not None:
        inputs["source_script"] = args.source_script
    input_hashes = {name: checksum(path) for name, path in inputs.items()}
    road_manifest = json.loads(inputs["road_manifest"].read_text())
    sweep = json.loads(inputs["sweep_manifest"].read_text())
    expected = road_manifest.get("graph_sha256")
    if not expected or sweep.get("graph_sha256") != expected:
        raise ValueError("Road handoff and consequence metrics use different graph snapshots.")
    if sweep.get("population_status") != "available" or (
        sweep.get("outputs_sha256", {}).get(args.edge_metrics.name) != input_hashes["edge_metrics"]
    ):
        raise ValueError("Consequences require population and a matching sweep checksum.")
    metrics = _read_table(args.edge_metrics)
    if "graph_sha256" not in metrics or not metrics.graph_sha256.eq(expected).all():
        raise ValueError("Consequence rows must identify the shared graph snapshot.")
    roads = gpd.read_file(args.road_edges, layer="road_edges")
    links, catalog = prepare_slope_links(
        _read_table(args.source_links),
        gpd.read_file(args.source_slopes, layer=args.slope_layer), roads,
    )
    edges, slopes, assessed = join_slope_consequences(links, catalog, roads, metrics)
    summary = dict(
        slope_units=len(catalog), linked_slopes=links.slope_id.nunique(),
        slopes_without_mapping=int(slopes.linked_edges.eq(0).sum()),
        slope_edge_pairs=len(links), linked_directed_edges=links.edge_id.nunique(),
        road_snapshot_directed_edges=len(roads),
        assessed_directed_edges=len(metrics),
        assessed_physical_links=metrics.scenario_id.nunique(),
        assessed_linked_slopes=assessed.slope_id.nunique(),
        assessed_edges_with_mapping=int(edges.query(
            "consequence_status == 'simulated' and linked_slopes > 0"
        ).shape[0]),
        linked_edges_without_consequences=len(set(links.edge_id) - set(metrics.edge_id)),
        assessed_slope_edge_pairs=len(assessed),
        source_category_counts=links.source_uncertainty_category.value_counts().to_dict(),
        adapted_category_counts=links.uncertainty_category.value_counts().to_dict(),
        category_origins=links.category_origin.value_counts().to_dict(),
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="slope-integration-", dir=args.output.parent) as temp:
        staged = Path(temp)
        links.to_parquet(staged / "slope_edge_links.parquet", index=False)
        catalog.to_file(staged / "slope_catalog.gpkg", layer="slope_catalog", driver="GPKG")
        assessed.to_parquet(staged / "assessed_slope_links.parquet", index=False)
        edges.to_csv(staged / "edge_coverage.csv", index=False)
        slopes.to_csv(staged / "slope_coverage.csv", index=False)
        _write_json(staged / "summary.json", summary)
        _write_json(staged / "run.json", dict(
            kind="slope_integration", graph_sha256=expected,
            source_revision=args.source_revision, source_slope_layer=args.slope_layer,
            source_links_origin=("regenerated_producer_script" if args.source_script
                                 else "supplied_table"),
            inputs={name: dict(file=path.name, sha256=input_hashes[name])
                    for name, path in inputs.items()},
            slope_id_policy="Integers become decimal strings; existing strings stay verbatim.",
            slope_catalog_crs=str(catalog.crs), exposure_policy=EXPOSURE_POLICY,
            source_snapshot_status="No source graph manifest supplied; current foreign keys "
            "and topology fields checked against the shared road snapshot.",
            risk_rankings="not_computed; model hazard scores are not required for this workflow",
            outputs_sha256={path.name: checksum(path) for path in sorted(staged.iterdir())},
        ))
        if any(checksum(path) != input_hashes[name] for name, path in inputs.items()):
            raise ValueError("A source input changed during integration; rerun with fixed inputs.")
        if {path.resolve() for path in inputs.values()} & {
            (args.output / path.name).resolve() for path in staged.iterdir()
        }:
            raise ValueError("Integration output must not overwrite a source input.")
        args.output.mkdir(parents=True, exist_ok=True)
        # Publish the manifest last, after all its referenced artifacts exist.
        for path in sorted(staged.iterdir(), key=lambda path: path.name == "run.json"):
            path.replace(args.output / path.name)
    print(f"Prepared {len(links)} provisional slope/edge pairs in {args.output}")
    print(f"Mapped {summary['assessed_edges_with_mapping']}/{len(metrics)} assessed edges; "
          "no model scores or risk rankings computed.")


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
            selection = parser.add_mutually_exclusive_group()
            selection.add_argument("--max-links", type=int, default=5)
            selection.add_argument("--all-links", action="store_true",
                                   help="Assess every DN15 physical link in the study bbox.")
            parser.add_argument("--single-only", action="store_true",
                                help="Generate physical-link closures without footprints.")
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
    parser = commands.add_parser("case-maps", help="Rank single-link consequences and map cases.")
    parser.add_argument("--graph", type=Path, default=paths.raw / "osm/bicaz_roads.graphml")
    parser.add_argument("--results", type=Path, required=True, help="Population sweep directory.")
    parser.add_argument("--scenarios", type=Path, required=True)
    parser.add_argument("--population-origins", type=Path,
                        default=working / "population/population_origins.csv")
    parser.add_argument("--facilities", type=Path, default=PILOT_DATA / "facilities.csv")
    parser.add_argument("--count", type=int, default=3)
    parser.add_argument("--output", type=Path, required=True, help="Case tables and GIS outputs.")
    parser.add_argument("--map-output", type=Path, required=True)
    parser.add_argument("--report-output", type=Path, help="Optional Markdown assessment report.")
    parser = commands.add_parser(
        "integrate-slopes", help="Adapt the P2 crosswalk and join existing closure consequences."
    )
    parser.add_argument("--source-links", type=Path, required=True)
    parser.add_argument("--source-slopes", type=Path, required=True)
    parser.add_argument("--slope-layer", default="candidate_slopes")
    parser.add_argument("--source-revision", help="Optional producer Git revision for provenance.")
    parser.add_argument("--source-script", type=Path,
                        help="Producer script used to regenerate the source (provenance only).")
    parser.add_argument("--road-edges", type=Path, default=shared.road_edges)
    parser.add_argument("--edge-metrics", type=Path,
                        default=working / "dn15_full/edge_metrics.csv")
    parser.add_argument("--output", type=Path, default=working / "slope_integration")
    parser.add_argument("--overwrite", action="store_true")


def run_analysis_command(args) -> None:
    functions = {
        "population": run_population, "scenarios": run_scenarios,
        "sweep": run_sweep, "rank": run_rankings, "case-maps": run_case_maps,
        "integrate-slopes": run_slope_integration,
    }
    functions[args.command](args)

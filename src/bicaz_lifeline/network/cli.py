"""Command-line workflows for Person 3: graph, accessibility and road-edge export."""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import osmnx as ox

from bicaz_lifeline.config import ProjectPaths, load_config
from bicaz_lifeline.contracts import SharedArtifacts
from bicaz_lifeline.network.analysis import (
    ANALYSIS_COMMANDS,
    add_analysis_commands,
    run_analysis_command,
)
from bicaz_lifeline.network.graph import download_road_graph, export_road_edges, load_road_graph
from bicaz_lifeline.network.population import BICAZ_POINT, HANGU_POINT, PILOT_DATA
from bicaz_lifeline.network.simulation import PILOT_CLOSURE
from bicaz_lifeline.network.workflows import run_accessibility, run_stage1


def _add_graph_options(parser: argparse.ArgumentParser, legacy: bool = False) -> None:
    parser.add_argument("--config", type=Path, help="Study-area YAML configuration.")
    parser.add_argument("--radius-km", type=float, default=30 if legacy else None,
                        help="Override configured bbox with a radius around the pilot centre.")
    parser.add_argument("--load-graph", type=Path, help="Reuse GraphML offline.")
    parser.add_argument("--graph-output", type=Path, help="Destination for a fresh download.")
    parser.add_argument("--overwrite", action="store_true", help="Replace a downloaded graph.")
    parser.add_argument(
        "--origin", type=float, nargs=2, default=HANGU_POINT, metavar=("LAT", "LON")
    )
    parser.add_argument("--destination", type=float, nargs=2, default=BICAZ_POINT,
                        metavar=("LAT", "LON"))
    parser.add_argument("--output", type=Path, default=Path("outputs") if legacy else None,
                        help="Put pilot maps and CSV together in this directory.")
    parser.add_argument("--skip-simulation", action="store_true")
    parser.set_defaults(legacy=legacy)


def _add_accessibility_options(parser: argparse.ArgumentParser, legacy: bool = False) -> None:
    paths = ProjectPaths()
    parser.add_argument("--graph", type=Path, default=(
        Path("outputs/bicaz_roads.graphml") if legacy else paths.raw / "osm/bicaz_roads.graphml"
    ))
    parser.add_argument("--settlements", type=Path, default=PILOT_DATA / "settlements.csv")
    parser.add_argument("--facilities", type=Path, default=PILOT_DATA / "facilities.csv")
    parser.add_argument("--closure-edge", nargs=3, type=int, metavar=("U", "V", "KEY"),
                        default=PILOT_CLOSURE)
    parser.add_argument("--max-snap-m", type=float, default=1000)
    parser.add_argument(
        "--output", type=Path, default=Path("outputs/accessibility") if legacy else None,
        help="Put tables, manifest, GeoJSON and map together in this directory.",
    )
    parser.set_defaults(legacy=legacy)


def _run_graph(args: argparse.Namespace) -> None:
    paths = ProjectPaths()
    for point in (args.origin, args.destination):
        lat, lon = point
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("Endpoints require latitude and longitude in decimal degrees.")
    if args.radius_km is not None and (not math.isfinite(args.radius_km) or args.radius_km <= 0):
        raise ValueError("Radius must be positive and finite.")
    if args.load_graph:
        graph = load_road_graph(args.load_graph)
        print(f"Loaded {args.load_graph}")
    else:
        cfg = load_config(args.config)
        graph_path = args.graph_output or (
            args.output / "bicaz_roads.graphml" if args.legacy
            else paths.raw / "osm/bicaz_roads.graphml"
        )
        if graph_path.exists() and not args.overwrite:
            raise FileExistsError(
                f"Graph already exists: {graph_path}. Use --overwrite to replace it."
            )
        graph = download_road_graph(
            tuple(cfg["spatial"]["network_bbox_wgs84"]),
            cache_dir=Path("cache") if args.legacy else paths.raw / "osm/cache",
            radius_km=args.radius_km,
        )
        graph_path.parent.mkdir(parents=True, exist_ok=True)
        ox.save_graphml(graph, filepath=graph_path)
        print(f"Saved {graph_path}")
    run_stage1(
        graph, tuple(args.origin), tuple(args.destination),
        map_dir=args.output or paths.maps / "p3_network",
        report_path=(args.output / "closure_prototype.csv" if args.output
                     else paths.reports / "p3_preliminary_closure_sim.csv"),
        skip_simulation=args.skip_simulation,
    )


def _run_accessibility(args: argparse.Namespace) -> None:
    paths = ProjectPaths()
    output = args.output or paths.processed / "p3_network/accessibility"
    run_accessibility(
        args.graph, args.settlements, args.facilities, tuple(args.closure_edge),
        max_snap_m=args.max_snap_m, output_dir=output,
        map_path=(output / "accessibility.png" if args.output
                  else paths.maps / "p3_accessibility.png"),
        report_path=None if args.output else paths.reports / "p3_accessibility_summary.csv",
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    _add_graph_options(commands.add_parser("graph", help="Build/load graph and run Stage 1."))
    _add_accessibility_options(commands.add_parser("accessibility", help="Run the service pilot."))
    export = commands.add_parser("export-edges", help="Export the shared directed road-edge layer.")
    export.add_argument(
        "--graph", type=Path, default=ProjectPaths().raw / "osm/bicaz_roads.graphml"
    )
    export.add_argument("--output", type=Path, default=SharedArtifacts().road_edges)
    export.add_argument("--crs", help="Export CRS, e.g. EPSG:32635. Defaults to graph CRS.")
    export.add_argument("--overwrite", action="store_true", help="Replace an existing handoff.")
    add_analysis_commands(commands)
    args = parser.parse_args(argv)
    try:
        if args.command == "graph":
            _run_graph(args)
        elif args.command == "accessibility":
            _run_accessibility(args)
        elif args.command in ANALYSIS_COMMANDS:
            run_analysis_command(args)
        else:
            output = export_road_edges(
                args.graph, args.output, crs=args.crs, overwrite=args.overwrite
            )
            print(f"Saved {output}")
    except (ValueError, OSError, ImportError) as exc:
        parser.error(str(exc))


def stage1_main(argv: list[str] | None = None) -> None:
    """Compatibility entry point with the original script's relative-path defaults."""
    parser = argparse.ArgumentParser(description="Stage 1 graph and illustrative DN15 closure.")
    _add_graph_options(parser, legacy=True)
    try:
        _run_graph(parser.parse_args(argv))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


def stage2_main(argv: list[str] | None = None) -> None:
    """Compatibility entry point with the original script's relative-path defaults."""
    parser = argparse.ArgumentParser(description="Offline settlement-to-hospital routing pilot.")
    _add_accessibility_options(parser, legacy=True)
    try:
        _run_accessibility(parser.parse_args(argv))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))

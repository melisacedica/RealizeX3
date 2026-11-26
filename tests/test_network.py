"""Offline network regression tests using tiny graphs, never downloaded OSM data.

Run with pytest, or ``python -m unittest discover -s tests -p test_network.py``.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import socket
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import geopandas as gpd
import networkx as nx
import osmnx as ox
from shapely.geometry import LineString

from bicaz_lifeline.contracts import REQUIRED_ROAD_EDGES_COLS
from bicaz_lifeline.network.cli import main
from bicaz_lifeline.network.graph import (
    download_road_graph,
    edge_is_dn15,
    export_road_edges,
    load_road_graph,
    road_edges_from_graph,
    validate_routing_graph,
)
from bicaz_lifeline.network.population import graph_bounds, read_points
from bicaz_lifeline.network.simulation import close_physical_link, simulate_accessibility


def make_graph() -> nx.MultiDiGraph:
    graph = nx.MultiDiGraph(crs="EPSG:4326", simplified=True)
    for node, (x, y) in enumerate([
        (26.000, 47.000), (26.001, 47.000), (26.002, 47.001),
        (26.003, 47.000), (26.004, 47.000),
    ], start=1):
        graph.add_node(node, x=x, y=y)
    for u, v, key, way, seconds, ref in [
        (1, 2, 0, [10, 11], 60.0, ["DN15; E578"]),
        (2, 1, 0, [11, 10], 60.0, "DN15"),
        (1, 2, 1, [10, 11], 70.0, "DN15"),
        (1, 2, 2, 99, 240.0, "local"),
        (2, 3, 0, 20, 60.0, None),
        (1, 4, 0, 30, 180.0, "DN15B"),
    ]:
        data = dict(osmid=way, travel_time=seconds, length=100.0, highway="residential")
        if ref is not None:
            data["ref"] = ref
        graph.add_edge(u, v, key=key, **data)
    graph[1][2][0]["geometry"] = LineString([(26, 47), (26.0005, 47.0001), (26.001, 47)])
    return graph


def point(identity: str, node: int) -> dict:
    return dict(id=identity, name=identity, node=node)


class NetworkTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="bicaz-network-test-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.graph = make_graph()
        self.graph_path = self.root / "roads.graphml"
        ox.save_graphml(self.graph, self.graph_path)
        blocker = patch.object(socket.socket, "connect", side_effect=AssertionError("Network used"))
        blocker.start()
        self.addCleanup(blocker.stop)
        self.stdout = redirect_stdout(io.StringIO())
        self.stdout.__enter__()
        self.addCleanup(self.stdout.__exit__, None, None, None)

    def test_export_roundtrip_preserves_directed_keys_geometry_and_source(self) -> None:
        checksum = hashlib.sha256(self.graph_path.read_bytes()).hexdigest()
        output = self.root / "shared/road_edges.gpkg"
        export_road_edges(self.graph_path, output)
        edges = gpd.read_file(output, layer="road_edges")
        self.assertTrue(REQUIRED_ROAD_EDGES_COLS.issubset(edges.columns))
        self.assertEqual(len(edges), self.graph.number_of_edges())
        self.assertEqual(set(edges.edge_id), {
            "1_2_0", "2_1_0", "1_2_1", "1_2_2", "2_3_0", "1_4_0",
        })
        self.assertEqual(edges.edge_id.tolist(), sorted(edges.edge_id))
        self.assertTrue(edges.crs.equals("EPSG:4326"))
        self.assertTrue(edges.geometry.geom_type.eq("LineString").all())
        keyed = edges.set_index("edge_id")
        self.assertEqual(keyed.loc["1_2_0", "road_ref"], "DN15;E578")
        self.assertEqual(keyed.loc["1_2_0", "travel_time_s"], 60)
        self.assertEqual(keyed.loc["1_2_0", "length_m"], 100)
        self.assertTrue(keyed.loc["1_2_0", "geometry"].equals(self.graph[1][2][0]["geometry"]))
        self.assertEqual(
            list(keyed.loc["2_3_0", "geometry"].coords), [(26.001, 47), (26.002, 47.001)]
        )
        self.assertEqual(hashlib.sha256(self.graph_path.read_bytes()).hexdigest(), checksum)
        manifest = json.loads(output.with_suffix(".manifest.json").read_text())
        self.assertEqual(manifest["graph_sha256"], checksum)
        self.assertEqual(manifest["directed_edges"], 6)

    def test_export_reprojection_keeps_ids_and_prevents_accidental_replacement(self) -> None:
        output = self.root / "road_edges.gpkg"
        export_road_edges(self.graph_path, output, crs="EPSG:32635")
        before = output.read_bytes()
        with self.assertRaises(FileExistsError):
            export_road_edges(self.graph_path, output)
        self.assertEqual(output.read_bytes(), before)
        projected = gpd.read_file(output)
        self.assertTrue(projected.crs.equals("EPSG:32635"))
        export_road_edges(self.graph_path, output, overwrite=True)
        geographic = gpd.read_file(output)
        self.assertEqual(projected.edge_id.tolist(), geographic.edge_id.tolist())
        self.assertTrue(geographic.crs.equals("EPSG:4326"))

    def test_ids_survive_insertion_order_and_graphml_reload(self) -> None:
        shuffled = nx.MultiDiGraph(**self.graph.graph)
        shuffled.add_nodes_from(reversed(list(self.graph.nodes(data=True))))
        for u, v, key, data in reversed(list(self.graph.edges(keys=True, data=True))):
            shuffled.add_edge(u, v, key=key, **data)
        expected = road_edges_from_graph(self.graph).set_index("edge_id")
        actual = road_edges_from_graph(shuffled).set_index("edge_id")
        self.assertEqual(expected.index.tolist(), actual.index.tolist())
        self.assertEqual(expected.road_ref.tolist(), actual.road_ref.tolist())
        loaded = road_edges_from_graph(load_road_graph(self.graph_path))
        self.assertEqual(loaded.edge_id.tolist(), expected.index.tolist())

    def test_missing_or_invalid_weights_are_rejected_instead_of_unit_costs(self) -> None:
        for seconds in (None, -1, float("inf"), float("nan")):
            with self.subTest(seconds=seconds):
                graph = self.graph.copy()
                if seconds is None:
                    del graph[1][2][0]["travel_time"]
                else:
                    graph[1][2][0]["travel_time"] = seconds
                with self.assertRaisesRegex(ValueError, "travel_time"):
                    validate_routing_graph(graph)
        graph = self.graph.copy()
        graph[1][2][0]["length"] = float("nan")
        with self.assertRaisesRegex(ValueError, "length_m"):
            road_edges_from_graph(graph)

    def test_physical_closure_preserves_unrelated_parallel_roads_and_baseline(self) -> None:
        closed, removed = close_physical_link(self.graph, (1, 2, 0))
        self.assertEqual(set(removed), {(1, 2, 0), (2, 1, 0), (1, 2, 1)})
        self.assertTrue(closed.has_edge(1, 2, 2))
        self.assertTrue(self.graph.has_edge(1, 2, 0))
        self.assertEqual(self.graph.number_of_edges(), 6)
        self.assertFalse(edge_is_dn15({"ref": "DN15B;DN15C"}))
        self.assertTrue(edge_is_dn15({"ref": ["E578", " DN15 "]}))

    def test_facility_switch_uses_best_available_service_and_keyed_routes(self) -> None:
        result = simulate_accessibility(
            self.graph, [point("village", 1)], [point("hospital_a", 3), point("hospital_b", 4)],
            (1, 2, 0),
        )
        summary = result.summaries[0]
        self.assertEqual(summary["baseline_fastest_facility"], "hospital_a")
        self.assertEqual(summary["closure_fastest_facility"], "hospital_b")
        self.assertEqual(summary["baseline_minutes"], 2)
        self.assertEqual(summary["closure_minutes"], 3)
        self.assertEqual(summary["additional_minutes"], 1)
        self.assertTrue(summary["facility_changed"])
        self.assertEqual(result.pair_rows[0]["closure_minutes"], 5)
        removed_ids = {"1_2_0", "2_1_0", "1_2_1"}
        exported_ids = set(road_edges_from_graph(self.graph).edge_id)
        for feature in result.route_features:
            props = feature["properties"]
            self.assertIn(props["edge_id"], exported_ids)
            if props["scenario"] == "closure":
                self.assertNotIn(props["edge_id"], removed_ids)

    def test_unreachable_cases_keep_empty_times_and_delays(self) -> None:
        graph = self.graph.copy()
        graph.remove_edges_from([(1, 2, 2), (1, 4, 0)])
        result = simulate_accessibility(
            graph, [point("village", 1)], [point("hospital", 3)], (1, 2, 0)
        )
        self.assertEqual(result.summaries[0]["status"], "unreachable_after_closure")
        self.assertEqual(result.summaries[0]["closure_reachable_facilities"], 0)
        for column in ("closure_minutes", "additional_minutes"):
            self.assertEqual(result.pair_rows[0][column], "")
        # Node 5 exists but is unreachable from the origin even before closure.
        baseline_missing = simulate_accessibility(
            graph, [point("village", 1)], [point("remote", 5)], (1, 2, 0)
        )
        self.assertEqual(baseline_missing.summaries[0]["status"], "baseline_unreachable")
        self.assertFalse(baseline_missing.pair_rows[0]["baseline_reachable"])
        self.assertEqual(baseline_missing.pair_rows[0]["baseline_minutes"], "")

    def test_same_node_and_facility_ties_are_deterministic(self) -> None:
        result = simulate_accessibility(
            self.graph, [point("village", 1)], [point("z", 1), point("a", 1)], (1, 2, 0)
        )
        self.assertEqual(result.summaries[0]["baseline_fastest_facility"], "a")
        self.assertEqual(result.summaries[0]["closure_fastest_facility"], "a")
        self.assertEqual(result.summaries[0]["additional_minutes"], 0)
        self.assertEqual(result.route_features, [])

    def test_input_metadata_validation_and_snap_distance(self) -> None:
        path = self.root / "points.csv"
        path.write_text("id,name,lat,lon,source\nv,Village,47,26,documented\n")
        points = read_points(path, "settlement", self.graph, graph_bounds(self.graph), 100)
        self.assertEqual(points[0]["source"], "documented")
        self.assertEqual(points[0]["node"], 1)
        for contents, message in [
            ("id,name,lat,lon\nv,V,47,26\nv,V,47,26\n", "unique IDs"),
            ("id,name,lat,lon\nv,V,48,26\n", "outside graph bounds"),
            ("id,name,lat,lon\nv,V,nan,26\n", "Invalid WGS84"),
            ("id,name\nv,V\n", "requires id,name,lat,lon"),
            ("id,name,lat,lon\nv,V,47.0005,26.0015\n", "exceeding"),
        ]:
            with self.subTest(contents=contents):
                path.write_text(contents)
                with self.assertRaisesRegex(ValueError, message):
                    read_points(path, "settlement", self.graph, graph_bounds(self.graph), 1)

    def test_configured_bbox_download_uses_osmnx2_order_without_network(self) -> None:
        bbox = (25.30, 46.60, 26.65, 47.45)
        with (
            patch.object(ox.settings, "cache_folder", ox.settings.cache_folder),
            patch.object(ox.settings, "use_cache", ox.settings.use_cache),
            patch.object(ox, "graph_from_bbox", return_value=self.graph) as download,
            patch.object(ox.routing, "add_edge_speeds", return_value=self.graph),
            patch.object(ox.routing, "add_edge_travel_times", return_value=self.graph),
        ):
            download_road_graph(bbox, cache_dir=self.root / "cache")
        download.assert_called_once_with(
            bbox, network_type="drive", simplify=True, retain_all=False
        )

    def test_package_commands_produce_offline_artifacts(self) -> None:
        output = self.root / "stage1"
        main([
            "graph", "--load-graph", str(self.graph_path), "--origin", "47", "26",
            "--destination", "47.001", "26.002", "--output", str(output),
        ])
        self.assertTrue((output / "network_overview.png").exists())
        self.assertTrue((output / "baseline_route.png").exists())
        with (output / "closure_prototype.csv").open() as stream:
            self.assertEqual(next(csv.DictReader(stream))["edge_id"], "1_2_0")
        settlements, facilities = self.root / "settlements.csv", self.root / "facilities.csv"
        settlements.write_text("id,name,lat,lon\nv,Village,47,26\n")
        facilities.write_text(
            "id,name,lat,lon\na,Hospital A,47.001,26.002\nb,Hospital B,47,26.003\n"
        )
        output = self.root / "accessibility"
        main([
            "accessibility", "--graph", str(self.graph_path), "--settlements", str(settlements),
            "--facilities", str(facilities), "--closure-edge", "1", "2", "0",
            "--output", str(output),
        ])
        for name in ("settlement_facility.csv", "settlement_summary.csv", "settlement_snaps.csv",
                     "facility_snaps.csv", "routes.geojson", "run.json", "accessibility.png"):
            self.assertTrue((output / name).exists(), name)
        main(["export-edges", "--graph", str(self.graph_path),
              "--output", str(self.root / "handoff.gpkg")])
        self.assertEqual(len(gpd.read_file(self.root / "handoff.gpkg")), 6)


if __name__ == "__main__":
    unittest.main()

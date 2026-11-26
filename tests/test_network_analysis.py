"""Synthetic population, LII, multi-link and four-model integration regressions."""

from __future__ import annotations

import importlib.util
import io
import json
import socket
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import numpy as np
import osmnx as ox
import pandas as pd

from bicaz_lifeline.network.analysis import checksum
from bicaz_lifeline.network.cli import main
from bicaz_lifeline.network.consequences import consequence_metrics, evaluate_scenarios
from bicaz_lifeline.network.evaluation import build_rankings, compare_models, ranking_sensitivity
from bicaz_lifeline.network.graph import export_road_edges
from bicaz_lifeline.network.population import allocate_population_cells, population_from_raster
from bicaz_lifeline.network.scenarios import ClosureScenario, build_scenarios, validate_scenarios
from bicaz_lifeline.network.simulation import simulate_accessibility
from test_network import make_graph, point


class AnalysisTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="bicaz-analysis-test-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.graph = make_graph()
        self.graph_path = self.root / "roads.graphml"
        ox.save_graphml(self.graph, self.graph_path)
        blocker = patch.object(socket.socket, "connect", side_effect=AssertionError("Network used"))
        blocker.start()
        self.addCleanup(blocker.stop)
        output = redirect_stdout(io.StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)

    def test_population_cells_are_assigned_once_and_exclusions_balance(self) -> None:
        origins, audit = allocate_population_cells(
            self.graph, np.array([10, 20, 5, 7, 11]),
            np.array([26, 26, 26.004, 26.0015, 26.009]),
            np.array([47, 47, 47, 47.0005, 47]), max_snap_m=10,
        )
        self.assertEqual(origins.set_index("node").loc[1, "population"], 30)
        self.assertEqual(origins.population.sum(), 35)
        self.assertEqual(origins.n_cells.sum(), 3)
        self.assertEqual(audit["outside_graph_population"], 11)
        self.assertEqual(audit["beyond_snap_population"], 7)
        self.assertEqual(audit["assigned_population"] + audit["outside_graph_population"]
                         + audit["beyond_snap_population"], audit["input_population"])
        self.assertEqual(origins.node.nunique(), len(origins))

    def test_invalid_population_counts_and_projected_graph_fail(self) -> None:
        for counts in ([-1], [float("nan")], [float("inf")]):
            with self.subTest(counts=counts), self.assertRaises(ValueError):
                allocate_population_cells(self.graph, counts, [26], [47])
        with self.assertRaisesRegex(ValueError, "equal lengths"):
            allocate_population_cells(self.graph, [1, 2], [26], [47])
        projected = self.graph.copy()
        projected.graph["crs"] = "EPSG:32635"
        with self.assertRaisesRegex(ValueError, "WGS84"):
            allocate_population_cells(projected, [1], [26], [47])

    def test_lii_uses_baseline_served_population_and_caps_only_retained_delays(self) -> None:
        origins = [dict(point(str(node), node), population=population)
                   for node, population in [(1, 100), (2, 50), (3, 25), (5, 200)]]
        before, after = {1: 600, 2: 600, 3: 600}, {2: 2400, 3: 7800}
        result = consequence_metrics(origins, before, after)
        self.assertAlmostEqual(result["lii"], 150 / 175)
        self.assertEqual(result["baseline_served_pop"], 175)
        self.assertEqual(result["baseline_unserved_pop"], 200)
        self.assertEqual(result["isolated_pop"], 100)
        self.assertEqual(result["newly_unreachable_origins"], 1)
        self.assertEqual(result["mean_delay_min"], 60)
        lower_cap = consequence_metrics(origins, before, after, delay_cap_min=30)
        higher_cap = consequence_metrics(origins, before, after, delay_cap_min=120)
        self.assertEqual(lower_cap["lii"], 1)
        self.assertGreater(result["lii"], higher_cap["lii"])

    def test_population_unavailable_and_baseline_unserved_never_imply_zero_lii(self) -> None:
        self.assertIsNone(consequence_metrics([point("a", 1)], {1: 0}, {})["lii"])
        origins = [dict(point("a", 1), population=100)]
        result = consequence_metrics(origins, {}, {})
        self.assertIsNone(result["lii"])
        self.assertEqual(result["isolated_pop"], 0)
        self.assertEqual(result["baseline_unserved_pop"], 100)
        with self.assertRaises(ValueError):
            consequence_metrics(origins + [point("b", 2)], {}, {})
        with self.assertRaises(ValueError):
            consequence_metrics(origins, {}, {}, delay_cap_min=0)

    def test_spatial_clusters_close_other_roads_without_per_edge_attribution(self) -> None:
        scenarios = build_scenarios(self.graph, max_links=5, radius_m=250)
        self.assertEqual(len(scenarios), 2)
        single, cluster = scenarios
        self.assertEqual(set(single.edge_ids), {"1_2_0", "1_2_1", "2_1_0"})
        self.assertIn("1_4_0", cluster.edge_ids)  # DN15B, intersecting the footprint.
        self.assertIn("1_2_2", cluster.edge_ids)  # Other parallel road inside the footprint.
        origins = [dict(point("v", 1), population=100)]
        facilities = [point("a", 3), point("b", 4)]
        result = evaluate_scenarios(self.graph, origins, facilities, scenarios)
        metrics = result.scenarios.set_index("kind")
        self.assertAlmostEqual(metrics.loc["single_link", "lii"], 1 / 60)
        self.assertEqual(metrics.loc["spatial_cluster", "lii"], 1)
        self.assertEqual(set(result.edge_metrics.edge_id), set(single.edge_ids))
        self.assertTrue(result.edge_metrics.kind.eq("single_link").all())
        self.assertEqual(self.graph.number_of_edges(), 6)
        legacy = simulate_accessibility(self.graph, origins, facilities, (1, 2, 0))
        impact = result.origin_impacts[result.origin_impacts.scenario_id == single.scenario_id]
        self.assertEqual(
            impact.iloc[0].additional_minutes, legacy.summaries[0]["additional_minutes"]
        )

    def test_reverse_service_routing_preserves_one_way_reachability(self) -> None:
        scenarios = build_scenarios(self.graph, max_links=1)
        result = evaluate_scenarios(
            self.graph, [dict(point("v", 3), population=100)], [point("a", 1)], scenarios
        )
        self.assertTrue(result.scenarios.baseline_reachable_origins.eq(0).all())
        self.assertTrue(result.scenarios.newly_unreachable_origins.eq(0).all())
        self.assertTrue(result.scenarios.lii.isna().all())

    def test_scenario_validation_rejects_dangling_and_incomplete_physical_closures(self) -> None:
        for scenario in (
            ClosureScenario("bad", "single_link", ("missing",)),
            ClosureScenario("bad", "single_link", ("1_2_0",)),
            ClosureScenario("bad", "spatial_cluster", ()),
        ):
            with self.subTest(scenario=scenario), self.assertRaises(ValueError):
                validate_scenarios(self.graph, [scenario])

    def _workflow_inputs(self) -> tuple[Path, Path, Path, Path]:
        config = self.root / "config.yaml"
        config.write_text(
            'spatial:\n  aoi_bbox_wgs84: [26, 47, 26.004, 47.001]\n'
            '  crs_projected: "EPSG:32635"\nnetwork:\n  lii:\n    delay_cap_min: 60\n'
        )
        settlements, facilities = self.root / "settlements.csv", self.root / "facilities.csv"
        settlements.write_text("id,name,lat,lon\nv,Village,47,26\n")
        facilities.write_text("id,name,lat,lon\na,Hospital,47.001,26.002\nb,Hospital B,47,26.003\n")
        scenarios = self.root / "scenarios.json"
        main([
            "scenarios", "--graph", str(self.graph_path), "--config", str(config),
            "--output", str(scenarios), "--map-output", str(self.root / "scenarios.png"),
        ])
        return config, settlements, facilities, scenarios

    def test_sweep_writes_unweighted_results_and_blocks_stale_scenario_snapshots(self) -> None:
        config, settlements, facilities, scenarios = self._workflow_inputs()
        output = self.root / "sweep"
        arguments = [
            "sweep", "--graph", str(self.graph_path), "--config", str(config),
            "--scenarios", str(scenarios), "--settlements", str(settlements),
            "--facilities", str(facilities), "--output", str(output),
        ]
        main(arguments)
        table = pd.read_csv(output / "scenario_metrics.csv")
        self.assertTrue(table.lii.isna().all())
        self.assertTrue(table.population_basis.eq("not_available").all())
        self.assertEqual(json.loads((output / "run.json").read_text())["population_status"],
                         "unavailable")
        document = json.loads(scenarios.read_text())
        document["graph_sha256"] = "another_snapshot"
        scenarios.write_text(json.dumps(document))
        with (
            redirect_stdout(io.StringIO()),
            patch("sys.stderr", io.StringIO()),
            self.assertRaises(SystemExit),
        ):
            main(arguments)

    def _weighted_workflow(self) -> Path:
        config, _, facilities, scenarios = self._workflow_inputs()
        population = self.root / "population"
        population.mkdir()
        table = population / "population_origins.csv"
        table.write_text("id,name,node,population,lat,lon\nv,Village,1,100,47,26\n")
        (population / "run.json").write_text(json.dumps(dict(
            kind="population", graph_sha256=checksum(self.graph_path),
            origins_sha256=checksum(table), population_source="synthetic fixture",
        )))
        output = self.root / "weighted_sweep"
        main([
            "sweep", "--graph", str(self.graph_path), "--config", str(config),
            "--scenarios", str(scenarios), "--population-origins", str(table),
            "--facilities", str(facilities), "--output", str(output),
        ])
        return output

    def test_weighted_sweep_checks_population_provenance_and_writes_lii_sensitivity(self) -> None:
        output = self._weighted_workflow()
        table = pd.read_csv(output / "scenario_metrics.csv").set_index("kind")
        self.assertAlmostEqual(table.loc["single_link", "lii"], 1 / 60)
        sensitivity = pd.read_csv(output / "lii_sensitivity.csv")
        self.assertEqual(set(sensitivity.delay_cap_min), {30, 60, 120})
        metadata = json.loads((output / "run.json").read_text())
        self.assertEqual(metadata["population_status"], "available")
        self.assertEqual(metadata["outputs_sha256"]["edge_metrics.csv"],
                         checksum(output / "edge_metrics.csv"))

    def test_modified_population_table_is_rejected_before_writing_sweep(self) -> None:
        self._weighted_workflow()
        table = self.root / "population/population_origins.csv"
        table.write_text(table.read_text().replace(",100,", ",500,"))
        output = self.root / "stale_population"
        with patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit):
            main([
                "sweep", "--graph", str(self.graph_path),
                "--config", str(self.root / "config.yaml"),
                "--scenarios", str(self.root / "scenarios.json"),
                "--population-origins", str(table),
                "--facilities", str(self.root / "facilities.csv"), "--output", str(output),
            ])
        self.assertFalse(output.exists())

    @unittest.skipUnless(importlib.util.find_spec("rasterio"), "rasterio is not installed")
    def test_raster_native_counts_and_nodata_roundtrip(self) -> None:
        import rasterio
        from rasterio.transform import from_origin

        raster = self.root / "synthetic_population.tif"
        with rasterio.open(
            raster, "w", driver="GTiff", width=2, height=2, count=1, dtype="float64",
            crs="EPSG:4326", transform=from_origin(26, 47.001, .001, .0005), nodata=-200,
        ) as dataset:
            dataset.write(np.array([[10, 20], [30, -200]], dtype=float), 1)
        origins, audit = population_from_raster(
            self.graph, raster, (26, 47, 26.002, 47.001), max_snap_m=200
        )
        self.assertEqual(origins.population.sum(), 60)
        self.assertEqual(origins.n_cells.sum(), 3)
        self.assertEqual(audit["nodata_cells"], 1)
        self.assertEqual(audit["considered_cells"], 4)

    @unittest.skipUnless(importlib.util.find_spec("pyarrow"), "pyarrow is not installed")
    def test_rank_command_writes_shared_parquet_and_diagnostics(self) -> None:
        output = self._weighted_workflow()
        road_edges = self.root / "road_edges.gpkg"
        export_road_edges(self.graph_path, road_edges)
        hazards, links = self.root / "hazards.csv", self.root / "links.csv"
        hazards.write_text("slope_id,n_egms_points,H_A,H_B,H_C,H_D\ns,1,0.1,0.2,0.3,0.4\n")
        links.write_text("slope_id,edge_id,uncertainty_category\ns,1_2_0,direct\n")
        rankings = self.root / "shared/lii_rankings.parquet"
        main([
            "rank", "--edge-metrics", str(output / "edge_metrics.csv"),
            "--road-edges", str(road_edges), "--hazards", str(hazards), "--links", str(links),
            "--output", str(rankings), "--diagnostics", str(self.root / "diagnostics"),
        ])
        table = pd.read_parquet(rankings)
        self.assertEqual(table.edge_id.tolist(), ["1_2_0"])
        self.assertAlmostEqual(table.iloc[0].risk_D, .4 / 60)
        self.assertTrue((self.root / "diagnostics/coverage.csv").exists())


class RankingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.metrics = pd.DataFrame(dict(edge_id=["e1", "e2", "e3"], lii=[.5, 1, .1]))
        self.hazards = pd.DataFrame(dict(
            slope_id=["s1", "s2"], n_egms_points=[2, 3], H_A=[.8, .4],
            H_B=[.2, .9], H_C=[.9, .3], H_D=[.4, 1],
        ))
        self.links = pd.DataFrame(dict(
            slope_id=["s1", "s2", "s2", "s1"], edge_id=["e1", "e1", "e2", "e4"],
            uncertainty_category=["direct", "probable", "direct", "direct"],
            exposure_weight=[1, .5, 1, 1],
        ))
        self.ids = {"e1", "e2", "e3", "e4"}

    def test_risk_formula_ties_and_unassessed_coverage(self) -> None:
        rankings, coverage = build_rankings(self.metrics, self.hazards, self.links, self.ids)
        ranked = rankings.set_index("edge_id")
        self.assertAlmostEqual(ranked.loc["e1", "risk_B"], .1125)
        self.assertAlmostEqual(ranked.loc["e1", "risk_C"], .45)
        self.assertEqual(ranked.rank_A.tolist(), [1, 1])
        self.assertEqual(ranked.rank_C.tolist(), [1, 2])
        self.assertEqual(coverage.set_index("edge_id").loc["e3", "status"], "no_exposure_mapping")
        self.assertEqual(coverage.set_index("edge_id").loc["e4", "status"], "not_simulated")
        comparison = compare_models(rankings, top_k=1).set_index(["model_left", "model_right"])
        self.assertEqual(len(comparison), 6)
        self.assertAlmostEqual(comparison.loc[("C", "D"), "spearman"], -1)
        self.assertEqual(comparison.loc[("C", "D"), "top_k_overlap"], 0)

    def test_missing_models_foreign_keys_and_duplicate_links_fail(self) -> None:
        cases = [
            (self.metrics, self.hazards.assign(H_A=np.nan), self.links),
            (self.metrics, self.hazards.assign(n_egms_points=.5), self.links),
            (self.metrics, self.hazards, self.links.assign(slope_id="unknown")),
            (self.metrics, self.hazards, self.links.assign(edge_id="unknown")),
            (self.metrics, self.hazards, pd.concat([self.links, self.links.iloc[:1]])),
            (self.metrics.assign(lii=np.nan), self.hazards, self.links),
            (self.metrics.assign(kind="spatial_cluster"), self.hazards, self.links),
        ]
        for metrics, hazards, links in cases:
            with self.subTest(columns=links.columns.tolist()), self.assertRaises(ValueError):
                build_rankings(metrics, hazards, links, self.ids)
        for value in (-1, 0, float("inf"), float("nan")):
            with self.subTest(weight=value), self.assertRaises(ValueError):
                build_rankings(self.metrics, self.hazards,
                               self.links.assign(exposure_weight=value), self.ids)

    def test_exposure_and_aggregation_sensitivity_produce_distinct_rankings(self) -> None:
        original = self.links.copy(deep=True)
        detail, comparison = ranking_sensitivity(
            self.metrics, self.hazards, self.links, self.ids, top_k=1
        )
        self.assertEqual(set(detail.variant),
                         {"baseline", "direct_only", "equal_uncertainty", "sum_capped"})
        self.assertEqual(len(comparison), 16)
        subset = detail.set_index(["variant", "edge_id"])
        self.assertAlmostEqual(subset.loc[("sum_capped", "e1"), "risk_A"], .45)
        self.assertAlmostEqual(subset.loc[("direct_only", "e1"), "risk_B"], .1)
        pd.testing.assert_frame_equal(original, self.links)


if __name__ == "__main__":
    unittest.main()

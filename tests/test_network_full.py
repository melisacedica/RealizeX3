"""Complete-link selection, consequence ordering and source-checked case-map regressions."""

from __future__ import annotations

import io
import json
import socket
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import osmnx as ox
import pandas as pd

from bicaz_lifeline.network.analysis import checksum
from bicaz_lifeline.network.assessment import (
    case_population,
    rank_link_consequences,
    select_case_studies,
)
from bicaz_lifeline.network.cli import main
from bicaz_lifeline.network.scenarios import build_scenarios
from test_network import make_graph


class FullAssessmentTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="bicaz-full-test-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.graph = make_graph()
        self.graph.add_edge(3, 4, key=0, osmid=70, ref="DN15", length=100., travel_time=120.)
        self.graph.add_edge(4, 3, key=0, osmid=70, ref="DN15", length=100., travel_time=120.)
        blocker = patch.object(socket.socket, "connect", side_effect=AssertionError("Network used"))
        blocker.start()
        self.addCleanup(blocker.stop)
        output = redirect_stdout(io.StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)

    def test_all_links_covers_each_physical_group_once_without_footprints(self) -> None:
        all_links = build_scenarios(self.graph, max_links=None, include_footprints=False)
        sample = build_scenarios(self.graph, max_links=1, include_footprints=False)
        self.assertEqual(len(all_links), 2)
        self.assertEqual(len(sample), 1)
        self.assertTrue(all(s.kind == "single_link" for s in all_links))
        ids = [identity for scenario in all_links for identity in scenario.edge_ids]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(set(ids), {"1_2_0", "1_2_1", "2_1_0", "3_4_0", "4_3_0"})
        self.assertNotIn("1_2_2", ids)  # Unrelated parallel road remains separate.
        again = build_scenarios(self.graph, max_links=None, include_footprints=False)
        self.assertEqual(all_links, again)

    def test_profiles_deduplicate_maps_without_dropping_ranked_links(self) -> None:
        metrics = pd.DataFrame(dict(
            scenario_id=["a", "b", "c", "d"], kind=["single_link"] * 4,
            lii=[.4, .4, .2, .1], isolated_pop=[0, 0, 20, 0], mean_delay_min=[24, 24, 0, 6],
        ))
        impacts = pd.DataFrame([
            dict(scenario_id=identity, origin_id=origin, closure_minutes=value)
            for identity, times in (("a", (24, 24)), ("b", (24, 24)),
                                    ("c", (None, 0)), ("d", (6, 6)))
            for origin, value in zip(("o1", "o2"), times, strict=True)
        ])
        rankings = rank_link_consequences(metrics, impacts)
        self.assertEqual(len(rankings), 4)
        self.assertEqual(rankings.rank_lii.tolist(), [1, 1, 3, 4])
        self.assertEqual(rankings.impact_profile.nunique(), 3)
        selected = select_case_studies(rankings, 3)
        self.assertEqual(selected.scenario_id.tolist(), ["a", "c", "d"])
        self.assertEqual(selected.iloc[1].selection_reason,
                         "Largest newly service-isolated population")
        shuffled = rank_link_consequences(metrics.iloc[::-1], impacts.iloc[::-1])
        pd.testing.assert_frame_equal(rankings, shuffled)
        with self.assertRaises(ValueError):
            rank_link_consequences(metrics, impacts.iloc[1:])
        with self.assertRaises(ValueError):
            rank_link_consequences(metrics.assign(lii=float("nan")), impacts)

    def test_case_locations_reject_changed_node_assignments(self) -> None:
        origins = pd.DataFrame(dict(id=["v"], node=[1], population=[100], lon=[26], lat=[47]))
        impacts = pd.DataFrame(dict(
            scenario_id=["a"], origin_id=["v"], node=[2], population=[100],
            baseline_minutes=[1], closure_minutes=[2], additional_minutes=[1],
            newly_unreachable=[False],
        ))
        with self.assertRaisesRegex(ValueError, "fixed population"):
            case_population(origins, impacts, "a")

    def test_full_commands_create_reviewable_cases_and_preserve_sources(self) -> None:
        graph = self.root / "roads.graphml"
        ox.save_graphml(self.graph, graph)
        original_graph = checksum(graph)
        config = self.root / "config.yaml"
        config.write_text(
            'spatial:\n  aoi_bbox_wgs84: [26, 47, 26.004, 47.001]\n'
            '  crs_projected: "EPSG:32635"\nnetwork:\n  lii:\n    delay_cap_min: 60\n'
        )
        population = self.root / "population"
        population.mkdir()
        origins = population / "population_origins.csv"
        origins.write_text("id,name,node,population,lat,lon\nv,Village,1,100,47,26\n")
        (population / "run.json").write_text(json.dumps(dict(
            kind="population", graph_sha256=original_graph, origins_sha256=checksum(origins),
            population_source="synthetic fixture",
        )))
        facilities = self.root / "facilities.csv"
        facilities.write_text(
            "id,name,lat,lon\na,Hospital A,47.001,26.002\nb,Hospital B,47,26.003\n"
        )
        results = self.root / "results"
        scenarios = results / "scenarios.json"
        main([
            "scenarios", "--graph", str(graph), "--config", str(config),
            "--all-links", "--single-only", "--output", str(scenarios),
            "--map-output", str(self.root / "coverage.png"),
        ])
        self.assertEqual(json.loads(scenarios.read_text())["physical_links"], 2)
        main([
            "sweep", "--graph", str(graph), "--config", str(config),
            "--scenarios", str(scenarios), "--population-origins", str(origins),
            "--facilities", str(facilities), "--output", str(results),
        ])
        original_sweep = checksum(results / "run.json")
        cases = self.root / "cases"
        maps = self.root / "maps"
        arguments = [
            "case-maps", "--graph", str(graph), "--scenarios", str(scenarios),
            "--results", str(results), "--population-origins", str(origins),
            "--facilities", str(facilities), "--output", str(cases), "--map-output", str(maps),
            "--report-output", str(self.root / "report.md"),
        ]
        main(arguments)
        manifest = json.loads((cases / "case_maps_manifest.json").read_text())
        self.assertEqual(manifest["physical_links"], 2)
        self.assertEqual(manifest["selection_mode"], "all")
        self.assertIn("2 physical DN15 links", (self.root / "report.md").read_text())
        selected = pd.read_csv(cases / "selected_cases.csv")
        self.assertEqual(len(selected), 2)
        for number, row in enumerate(selected.itertuples(), start=1):
            prefix = f"case_{number:02d}"
            self.assertTrue((maps / f"{prefix}.png").exists())
            details = json.loads((cases / f"{prefix}.json").read_text())
            routes = json.loads((cases / f"{prefix}_routes.geojson").read_text())["features"]
            closed_ids = set(details["closed_edge_ids"])
            for feature in routes:
                props = feature["properties"]
                if props["scenario"] == "closure":
                    self.assertNotIn(props["edge_id"], closed_ids)
            points = json.loads((cases / f"{prefix}_population.geojson").read_text())["features"]
            self.assertEqual(len(points), 1)
            self.assertEqual(points[0]["properties"]["scenario_id"], row.scenario_id)
        first = json.loads((cases / "case_01.json").read_text())["example_route"]
        self.assertEqual(first["baseline"]["facility_id"], "a")
        self.assertEqual(first["closure"]["facility_id"], "b")
        self.assertEqual(checksum(graph), original_graph)
        self.assertEqual(checksum(results / "run.json"), original_sweep)
        # A stale or manually changed origin-impact file must fail before producing new maps.
        with (results / "origin_impacts.csv").open("a") as stream:
            stream.write("\n")
        with patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit):
            main(arguments)


if __name__ == "__main__":
    unittest.main()

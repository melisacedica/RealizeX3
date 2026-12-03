"""Offline crosswalk adaptation: provenance, unknown IDs and missing coverage."""

from __future__ import annotations

import io
import json
import math
import socket
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import geopandas as gpd
import pandas as pd
from shapely.geometry import box

from bicaz_lifeline.contracts import validate_slope_edge_links
from bicaz_lifeline.network.analysis import checksum
from bicaz_lifeline.network.cli import main
from bicaz_lifeline.network.graph import road_edges_from_graph
from bicaz_lifeline.network.slope_integration import (
    join_slope_consequences,
    prepare_slope_links,
    string_slope_ids,
)
from test_network import make_graph


class SlopeIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="bicaz-slopes-test-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        blocker = patch.object(socket.socket, "connect", side_effect=AssertionError("Network used"))
        blocker.start()
        self.addCleanup(blocker.stop)
        output = redirect_stdout(io.StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)
        self.roads = road_edges_from_graph(make_graph())
        self.slopes = gpd.GeoDataFrame(dict(
            slope_id=[7, 8, 9], edge_id=[701, 801, 901],
            uncertainty_category=["source note"] * 3, hazard_score_100=[60., 80., 90.],
        ), geometry=[box(i, i, i + 1, i + 1) for i in range(3)], crs="EPSG:3844")
        self.source = pd.DataFrame(dict(
            slope_id=[7, 8], edge_id=["1_2_0", "1_4_0"], u=[1, 1], v=[2, 4], key=[0, 0],
            uncertainty_category=["low", "high"], exposure_weight=[.12, .3],
            dist_to_edge_m=[100., 0.], contact_ratio=[.5, 1.], hazard_score_100=[60., 80.],
            p2_segment_id=[701, 801],
        ))
        self.metrics = pd.DataFrame(dict(
            edge_id=["1_2_0", "2_1_0"], scenario_id=["single_a"] * 2,
            kind=["single_link"] * 2, lii=[.4, .4], isolated_pop=[0., 0.],
            mean_delay_min=[24., 24.], graph_sha256=["snapshot"] * 2,
        ))

    def test_adapter_preserves_evidence_and_removes_hazard_from_exposure(self) -> None:
        original = self.source.copy(deep=True)
        links, catalog = prepare_slope_links(self.source, self.slopes, self.roads)
        validate_slope_edge_links(links)
        self.assertEqual(links.slope_id.tolist(), ["7", "8"])
        self.assertEqual(links.source_slope_id.tolist(), [7, 8])
        self.assertEqual(links.source_uncertainty_category.tolist(), ["low", "high"])
        self.assertEqual(links.source_exposure_weight.tolist(), [.12, .3])
        self.assertEqual(links.source_hazard_score_100.tolist(), [60., 80.])
        self.assertEqual(set(links.uncertainty_category), {"indirect_or_uncertain"})
        self.assertEqual(set(links.exposure_review_status), {"pending_physical_exposure_review"})
        self.assertAlmostEqual(links.exposure_weight.iloc[0], math.exp(-1) * .7)
        self.assertEqual(links.exposure_weight.iloc[1], 1.)
        different_hazard = self.source.assign(
            hazard_score_100=[1., 99.], exposure_weight=[.01, .99],
            uncertainty_category=["medium", "low"],
        )
        other, _ = prepare_slope_links(different_hazard, self.slopes, self.roads)
        pd.testing.assert_series_equal(links.exposure_weight, other.exposure_weight)
        pd.testing.assert_frame_equal(original, self.source)
        self.assertEqual(catalog.p2_segment_id.tolist(), [701, 801, 901])
        self.assertNotIn("edge_id", catalog)
        self.assertNotIn("H_A", catalog)
        self.assertEqual(catalog.crs, self.slopes.crs)

    def test_coverage_keeps_unmapped_and_unsimulated_inputs_without_zero_filling(self) -> None:
        links, catalog = prepare_slope_links(self.source, self.slopes, self.roads)
        edges, slopes, assessed = join_slope_consequences(
            links, catalog, self.roads, self.metrics
        )
        self.assertEqual(len(edges), len(self.roads))
        self.assertEqual(len(slopes), 3)
        self.assertEqual(assessed.edge_id.tolist(), ["1_2_0"])
        self.assertEqual(assessed.lii.tolist(), [.4])
        edge = edges.set_index("edge_id")
        self.assertEqual(edge.loc["1_4_0", "consequence_status"], "not_simulated")
        self.assertTrue(pd.isna(edge.loc["1_4_0", "lii"]))
        self.assertEqual(edge.loc["2_1_0", "mapping_status"], "no_mapping")
        self.assertEqual(slopes.mapping_status.tolist(), [
            "mapped_to_assessed_edges", "linked_outside_assessed_edges", "no_mapping",
        ])
        self.assertFalse(any(column.startswith("risk_") for column in assessed))

    def test_corrected_producer_labels_and_string_ids_pass_through(self) -> None:
        source = self.source.assign(slope_id=["7", "8"],
                                    uncertainty_category=["direct", "probable"])
        links, _ = prepare_slope_links(source, self.slopes, self.roads)
        self.assertEqual(links.uncertainty_category.tolist(), ["direct", "probable"])
        self.assertEqual(links.source_uncertainty_category.tolist(), ["direct", "probable"])
        self.assertEqual(links.source_slope_id.tolist(), ["7", "8"])
        self.assertEqual(set(links.category_origin), {"producer_contract"})
        self.assertAlmostEqual(links.exposure_weight.iloc[0], math.exp(-1) * .7)
        legacy, _ = prepare_slope_links(self.source, self.slopes, self.roads)
        pd.testing.assert_series_equal(links.exposure_weight, legacy.exposure_weight)
        self.assertEqual(set(legacy.category_origin), {"legacy_conservative_fallback"})
        uncertain = source.assign(uncertainty_category="indirect_or_uncertain")
        result, _ = prepare_slope_links(uncertain, self.slopes, self.roads)
        self.assertTrue(result.uncertainty_category.eq("indirect_or_uncertain").all())
        self.assertTrue(result.category_origin.eq("producer_contract").all())

    def test_invalid_crosswalks_fail_before_join(self) -> None:
        invalid = [
            self.source.assign(edge_id=["unknown", "1_4_0"]),
            self.source.assign(slope_id=[999, 8]),
            self.source.assign(u=[999, 1]),
            self.source.assign(key=[0., 0.]),
            self.source.assign(contact_ratio=[1.1, 1.]),
            self.source.assign(contact_ratio=[float("nan"), 1.]),
            self.source.assign(dist_to_edge_m=[-1., 0.]),
            self.source.assign(dist_to_edge_m=[float("inf"), 0.]),
            self.source.assign(exposure_weight=[0., .3]),
            self.source.assign(uncertainty_category=["direct", "low"]),
            self.source.assign(uncertainty_category=[None, "low"]),
            pd.concat([self.source, self.source.iloc[:1]], ignore_index=True),
        ]
        for index, frame in enumerate(invalid):
            with self.subTest(case=index), self.assertRaises(ValueError):
                prepare_slope_links(frame, self.slopes, self.roads)
        with self.assertRaisesRegex(ValueError, "duplicate IDs"):
            prepare_slope_links(
                self.source, self.slopes.assign(slope_id=[7, "7", 9]), self.roads
            )
        with self.assertRaisesRegex(ValueError, "CRS"):
            prepare_slope_links(self.source, self.slopes.set_crs(None, allow_override=True),
                                self.roads)
        links, _ = prepare_slope_links(self.source, self.slopes, self.roads)
        with self.assertRaisesRegex(ValueError, "Reserved adapter"):
            prepare_slope_links(links, self.slopes, self.roads)

    def test_ids_are_stable_and_ambiguous_values_fail(self) -> None:
        self.assertEqual(string_slope_ids(pd.Series([7, "007", "SU_7"])).tolist(),
                         ["7", "007", "SU_7"])
        for value in (None, float("nan"), 7., True, "", " 7", "7 "):
            with self.subTest(value=value), self.assertRaises(ValueError):
                string_slope_ids(pd.Series([value]))

    def test_consequence_join_rejects_footprints_and_missing_or_duplicate_lii(self) -> None:
        links, catalog = prepare_slope_links(self.source, self.slopes, self.roads)
        for metrics in (
            self.metrics.assign(kind="footprint"), self.metrics.assign(lii=float("nan")),
            pd.concat([self.metrics, self.metrics.iloc[:1]], ignore_index=True),
            self.metrics.assign(edge_id=["unknown", "2_1_0"]),
        ):
            with self.subTest(columns=metrics.to_dict()), self.assertRaises(ValueError):
                join_slope_consequences(links, catalog, self.roads, metrics)

    def test_offline_cli_writes_local_artifacts_and_checks_provenance(self) -> None:
        source = self.root / "source.parquet"
        units = self.root / "slopes.gpkg"
        roads = self.root / "roads.gpkg"
        metrics = self.root / "edge_metrics.csv"
        producer = self.root / "producer.py"
        producer.write_text("raise RuntimeError('Provenance scripts must never be executed')\n")
        self.source.assign(slope_id=["7", "8"], uncertainty_category=["direct", "probable"]
                           ).to_parquet(source, index=False)
        self.slopes.to_file(units, layer="candidate_slopes", driver="GPKG")
        self.roads.to_file(roads, layer="road_edges", driver="GPKG")
        self.metrics.to_csv(metrics, index=False)
        roads.with_suffix(".manifest.json").write_text(json.dumps({"graph_sha256": "snapshot"}))
        sweep = dict(graph_sha256="snapshot", population_status="available",
                     outputs_sha256={metrics.name: checksum(metrics)})
        metrics.with_name("run.json").write_text(json.dumps(sweep))
        originals = {path: checksum(path) for path in self.root.iterdir()}
        out = self.root / "integration"
        command = ["integrate-slopes", "--source-links", str(source), "--source-slopes", str(units),
                   "--road-edges", str(roads), "--edge-metrics", str(metrics),
                   "--source-revision", "producer-commit", "--source-script", str(producer),
                   "--output", str(out)]
        main(command)
        manifest = json.loads((out / "run.json").read_text())
        self.assertEqual(manifest["source_revision"], "producer-commit")
        self.assertEqual(manifest["inputs"]["source_links"]["sha256"], originals[source])
        self.assertEqual(manifest["inputs"]["source_script"]["sha256"], originals[producer])
        self.assertEqual(manifest["source_links_origin"], "regenerated_producer_script")
        for name, digest in manifest["outputs_sha256"].items():
            self.assertEqual(checksum(out / name), digest)
        for path, digest in originals.items():
            self.assertEqual(checksum(path), digest)
        actual = gpd.read_file(out / "slope_catalog.gpkg", layer="slope_catalog")
        self.assertEqual(actual.slope_id.tolist(), ["7", "8", "9"])
        actual_links = pd.read_parquet(out / "slope_edge_links.parquet")
        self.assertEqual(actual_links.uncertainty_category.tolist(), ["direct", "probable"])
        self.assertEqual(pd.read_parquet(out / "assessed_slope_links.parquet").lii.tolist(), [.4])
        with redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
            main(command)
        main([*command, "--overwrite"])
        protected = {path.name: checksum(path) for path in out.iterdir()}
        # Reject a changed table before replacing any existing integration artifacts.
        self.metrics.assign(lii=.9).to_csv(metrics, index=False)
        with self.assertRaises(SystemExit):
            main([*command, "--overwrite"])
        self.assertEqual(protected, {path.name: checksum(path) for path in out.iterdir()})
        self.metrics.to_csv(metrics, index=False)
        roads.with_suffix(".manifest.json").write_text(json.dumps({"graph_sha256": "new-graph"}))
        with self.assertRaises(SystemExit):
            main([*command, "--overwrite"])


if __name__ == "__main__":
    unittest.main()

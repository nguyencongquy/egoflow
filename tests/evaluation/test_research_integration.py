from contextlib import closing
from dataclasses import replace
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from n1_02b.config import AppConfig
from n1_02b.guided_review import endpoint_provenance, suggest_check_frame
from n1_02b.research_compare import ResearchBench
from n1_02b.service import StudioService
from n1_02b.store import StudioStore


class TestDemoCatalog(unittest.TestCase):
    def test_qc_and_legacy_cases_keep_independent_anchor_plans(self):
        from scripts.prepare_research_demo import QC, case_specs

        roster = json.loads((QC / "roster.json").read_text(encoding="utf-8"))
        cases = {c["id"]: c for c in case_specs(roster)}
        self.assertEqual(len(cases), 16)
        for row in roster:
            qc, legacy = cases[row["id"]], cases["legacy-" + row["id"]]
            self.assertEqual(qc["seeds"], [row["a"]])
            self.assertEqual(qc["reference_source"], "lidar_qc")
            self.assertEqual(legacy["reference_source"], "nuscenes")
            self.assertEqual(legacy["seeds"], legacy["used"])
        self.assertEqual({k: v["outer"] for k, v in cases.items() if v["outer"]},
                         {"legacy-03": [7, 24], "legacy-04": [3, 21]})
        self.assertEqual(cases["legacy-07"]["used"], [15, 17, 19])
        self.assertEqual(cases["07"]["used"], [19, 20])
        self.assertEqual(cases["05"]["outside"], [[4, 5]])
        self.assertEqual(cases["legacy-05"]["outside"], [])

    def test_launcher_refuses_to_replace_an_existing_single_suite(self):
        from scripts.start_demo import DB, check_demo

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / DB).parent.mkdir()
            (root / DB).write_bytes(b"existing labels")
            (root / "scenarios").mkdir()
            (root / "scenarios/catalog.json").write_text('{"cases": [{"id": "01"}]}')
            with self.assertRaisesRegex(SystemExit, "--demo"):
                check_demo(root, root)
            self.assertEqual((root / DB).read_bytes(), b"existing labels")


class TestResearchIntegration(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db_path = self.root / "store.sqlite3"
        self.store = StudioStore(self.db_path)
        self.addCleanup(self.store.close)
        self.service = StudioService(self.store, AppConfig(db_path=self.db_path))
        self.store.insert_batch(batch_id="mini", name="Fixture", source_type="test", source_path="")
        identity = {"translation":[0,0,0],"rotation":[1,0,0,0]}
        self.store.insert_scene_with_frames(
            scene_token="s",batch_id="mini",name="fixture",description="",dataroot=str(self.root),
            frames=[
                {"frame_index":i,"sample_token":f"sample-{i}","timestamp_us":t,
                 "lidar_calib":identity,"lidar_ego_pose":identity,"lidar_filename":f"{i}.bin"}
                for i,t in enumerate([1_000_000,1_510_000,1_960_000,2_280_000,3_020_000,3_440_000,3_990_000])
            ],
        )

    def anchor(self, frame, x, actor="alice", attributes=None):
        self.service.upsert_box("s", {
            "actor":actor,"role":"labeler","base_revision":self.store.get_scene("s").revision,"frame_index":frame,"frame":"global","track_id":"car-a",
            "nuscenes_category":"vehicle.car","center_xyz":[x,0,0],"size_wlh":[2,4,1.5],
            "rotation_wxyz":[1,0,0,0],"attributes":attributes or {},
        })
        return self.store.get_box("s",frame,"car-a")

    def test_provenance_refuses_defaulted_keyframe_and_research_anchor(self):
        real=self.anchor(0,0)
        self.assertEqual(endpoint_provenance(real),"human_confirmed")
        self.assertEqual(endpoint_provenance(replace(real,attributes={})),"missing_endpoint_provenance")
        self.assertEqual(endpoint_provenance(replace(real,attributes={
            "provenance":{"source_kind":"detector_prelabel"},"human_edited":True,
        })),"untrusted_endpoint_provenance")
        seeded=self.anchor(2,0.02,actor="research-seed",attributes={"research_seed":True})
        self.assertEqual(endpoint_provenance(seeded),"untrusted_endpoint_provenance")

    def test_cache_defends_nested_payloads_and_sees_external_commit_and_rollback(self):
        self.anchor(0,1)
        self.store.list_boxes("s")[0].attributes["provenance"]["source_kind"]="corrupt"
        self.assertEqual(self.store.list_boxes("s")[0].attributes["provenance"]["source_kind"],"confirmed_anchor")
        with closing(sqlite3.connect(self.db_path)) as external, external:
            external.execute("UPDATE boxes SET center_x=2 WHERE scene_token='s'")
        self.assertEqual(self.store.list_boxes("s")[0].center_xyz[0],2)
        with self.assertRaises(RuntimeError):
            with self.store.tx() as conn:
                conn.execute("UPDATE boxes SET center_x=9 WHERE scene_token='s'")
                self.assertEqual(self.store.list_boxes("s")[0].center_xyz[0],9)
                raise RuntimeError()
        self.assertEqual(self.store.list_boxes("s")[0].center_xyz[0],2)

    def test_guidance_requires_two_mature_anchors_and_uses_actual_times(self):
        first=self.anchor(0,0)
        last=self.anchor(2,2)
        target=self.store.list_frames("s")[3:]
        self.assertEqual(suggest_check_frame([last],target,supported=True,calibrated_gap_s=None)["status"],
                         "insufficient_evidence")
        actual=suggest_check_frame([first,last],target,supported=True,calibrated_gap_s=None)
        self.assertEqual(actual["status"],"inspection_only")
        self.assertEqual(actual["frame_index"],4)
        self.assertAlmostEqual(actual["elapsed_s"],1.06)

    def test_legacy_outer_anchors_are_optional_and_reference_only(self):
        case = dict(id="legacy-03", scene_token="s", range=[1, 5], track_id="car-a",
                    anchors=[1, 5], outer_anchors=[0, 6], category="vehicle.car",
                    methods=["linear", "dynamic", "c07_ma", "c09_ma"])
        anchors = [self.anchor(i, i) for i in (1, 5)]
        bundle = [dict(b.to_snapshot_dict(), scene_token="s") for b in anchors]
        for i, box in [(0, bundle[0]), (6, bundle[1])]:
            frame = self.store.list_frames("s")[i]
            bundle.append(dict(box, frame_index=i, timestamp_us=frame.timestamp_us,
                               sample_token=frame.sample_token, center_xyz=[i, 1, 0]))
        (self.root / "anchors").mkdir()
        (self.root / "references").mkdir()
        (self.root / "catalog.json").write_text(json.dumps({"cases": [case]}))
        (self.root / "anchors/legacy-03.json").write_text(json.dumps({"anchors": bundle}))
        (self.root / "references/legacy-03.json").write_text("[]")
        bench = ResearchBench(self.root)
        for method in case["methods"]:
            with self.subTest(method=method):
                two = bench.compare(case["id"], method, self.store)
                four = bench.compare(case["id"], method, self.store, outer=True)
                saved = bench.compare(case["id"], method, self.store, input_kind="workspace", outer=True)
                self.assertEqual(two["anchor_frames"], [1, 5])
                self.assertEqual(saved["anchor_frames"], [1, 5])
                self.assertEqual(four["anchor_frames"], [1, 5] if method == "linear" else [0, 1, 5, 6])
                self.assertEqual([row["frame"] for row in four["rows"]], list(range(1, 6)))
                if method != "linear":
                    self.assertFalse(two["case_diagnostics"][0]["neighbor_coupled"])
                    self.assertTrue(four["case_diagnostics"][0]["neighbor_coupled"])

    def test_multi_anchor_comparison_isolates_both_sides_of_outside(self):
        anchors = [self.anchor(i, i) for i in (0, 2, 4, 6)]
        case = dict(id="05", scene_token="s", range=[0, 6], track_id="car-a",
                    anchors=[0], benchmark_anchors=[0, 2, 4, 6], outside=[[3, 3]],
                    category="vehicle.car", methods=["dynamic", "c07_ma", "c09_ma"])
        (self.root/"anchors").mkdir()
        (self.root/"references").mkdir()
        (self.root/"catalog.json").write_text(json.dumps({"cases": [case]}))
        bundle = [dict(b.to_snapshot_dict(), scene_token="s") for b in anchors]
        (self.root/"anchors/05.json").write_text(json.dumps({"anchors": bundle}))
        (self.root/"references/05.json").write_text("[]")
        bench = ResearchBench(self.root)
        for source in ("seeded", "workspace"):
            if source == "workspace":
                bench.cases["05"]["outside"] = []
                self.service.apply_track_op("s", dict(
                    actor="alice", role="labeler", base_revision=self.store.get_scene("s").revision,
                    track_id="car-a", op="mark_absence", start_frame=3, end_frame=3, reason="outside",
                ))
            for method in case["methods"]:
                with self.subTest(source=source, method=method):
                    result = bench.compare("05", method, self.store, input_kind=source)
                    self.assertEqual([r["frame"] for r in result["rows"] if r["prediction"]], [1, 5])
                    self.assertEqual([d["neighbor_coupled"] for d in result["case_diagnostics"]],
                                     [False, False])

    def test_workspace_comparison_does_not_use_later_forward_keyframe(self):
        first=self.anchor(0,0)
        last=self.anchor(2,2)
        self.anchor(5,100)
        (self.root/"anchors").mkdir()
        (self.root/"references").mkdir()
        case={"id":"07","scene_token":"s","range":[2,5],"cutoff":2,"track_id":"car-a",
              "anchors":[0,2],"category":"vehicle.car","outer_anchors":[],"methods":["cv"]}
        (self.root/"catalog.json").write_text(json.dumps({"cases":[case]}))
        bundle=[dict(b.to_snapshot_dict(),scene_token="s") for b in [first,last]]
        (self.root/"anchors/07.json").write_text(json.dumps({"anchors":bundle}))
        (self.root/"references/07.json").write_text("[]")
        bench=ResearchBench(self.root)
        before=[b.to_snapshot_dict() for b in self.store.list_boxes("s")]
        data=bench.compare("07","cv",self.store,input_kind="workspace")
        self.assertEqual(data["excluded_later_anchors"],1)
        self.assertEqual(data["anchor_frames"],[0,2])
        self.assertEqual(data["rows"][-1]["status"],"missing_reference")
        self.assertAlmostEqual(data["rows"][-1]["prediction"]["center_xyz"][0], 2+2*1.48/.96)
        self.assertEqual(before,[b.to_snapshot_dict() for b in self.store.list_boxes("s")])

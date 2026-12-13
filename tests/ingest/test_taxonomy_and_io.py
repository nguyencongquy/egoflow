"""Tests for taxonomy mapping, sample dataset, nuScenes ingest, pre-labels, export, and offline eval."""

from __future__ import annotations

from contextlib import ExitStack

import json
import math
from pathlib import Path
import tempfile
import unittest

from n1_02b.config import load_config
from n1_02b.io_formats import (
    evaluate_export_against_nuscenes,
    ingest_nuscenes_into_store,
)
from n1_02b.nuscenes_mini import NuScenesMiniDataset, read_pcd_bin_xyz
from n1_02b.sample_data import generate_sample_dataset
from n1_02b.service import StudioService
from n1_02b.store import StudioStore
from n1_02b.taxonomy import normalize_class_name, to_nuscenes_category


class TestTaxonomyAndIO(unittest.TestCase):
    def test_taxonomy_aliases_and_lossless_round_trip(self) -> None:
        self.assertEqual(normalize_class_name("car"), "car")
        self.assertEqual(normalize_class_name("vehicle.car"), "car")
        self.assertEqual(normalize_class_name("ped"), "pedestrian")
        self.assertEqual(normalize_class_name("human.pedestrian.child"), "pedestrian")
        self.assertEqual(normalize_class_name("vehicle.trailer"), "truck")
        self.assertEqual(normalize_class_name("vehicle.bus.bendy"), "bus")
        self.assertEqual(normalize_class_name("cone"), "traffic_cone")
        self.assertEqual(to_nuscenes_category("car", "vehicle.car"), "vehicle.car")
        self.assertEqual(to_nuscenes_category("bus", "vehicle.bus.bendy"), "vehicle.bus.bendy")
        self.assertEqual(to_nuscenes_category("car", "ped"), "vehicle.car")
        with self.assertRaises(ValueError):
            normalize_class_name("spaceship")

    def test_sample_generation_ingest_without_gt_prelabels_and_eval(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as resources:
            root = Path(tmp)
            sample_dir = root / "sample"
            info = generate_sample_dataset(sample_dir)
            self.assertEqual(len(info["scenes"]), 3)

            # Verify .pcd.bin validity
            pts = read_pcd_bin_xyz(sample_dir / "samples" / "LIDAR_TOP" / "sample-urban-intersection_f000.pcd.bin")
            self.assertGreater(len(pts), 500)

            # Remove GT tables from a copy to prove runtime works with sensor-only data
            sensor_only = root / "sensor_only"
            sensor_only.mkdir()
            (sensor_only / "v1.0-mini").mkdir()
            (sensor_only / "samples").symlink_to(sample_dir / "samples")
            for tbl in ("scene.json", "sample.json", "sample_data.json", "ego_pose.json", "calibrated_sensor.json", "sensor.json"):
                (sensor_only / "v1.0-mini" / tbl).write_text(
                    (sample_dir / "v1.0-mini" / tbl).read_text(encoding="utf-8"),
                    encoding="utf-8",
                )

            ds_no_gt = NuScenesMiniDataset(sensor_only, require_annotations=False)
            self.assertEqual(len(ds_no_gt.all_scenes()), 3)
            self.assertEqual(len(ds_no_gt.ground_truth_store().all_boxes()), 0)

            db_path = root / "studio.sqlite3"
            cfg = load_config(db_path=db_path, sample_dir=sample_dir)
            store = StudioStore(db_path)
            svc = StudioService(store, cfg)
            resources.callback(svc.close)

            ing = ingest_nuscenes_into_store(store, sensor_only, batch_name="Sensor Batch")
            self.assertEqual(len(ing["ingested"]), 3)
            # Idempotent re-ingest skips existing
            ing2 = ingest_nuscenes_into_store(store, sensor_only, batch_name="Sensor Batch")
            self.assertEqual(len(ing2["ingested"]), 0)
            self.assertEqual(len(ing2["skipped"]), 3)

            # Test Format A (standard) prelabel import
            pre_raw = json.loads(Path(info["prelabels_path"]).read_text(encoding="utf-8"))
            res_a = svc.import_prelabels(None, {"prelabels": pre_raw, "mode": "merge", "min_score": 0.5})
            self.assertGreater(res_a["imported"], 0)
            self.assertGreater(res_a["skipped"], 0)  # ghost box at score 0.38 filtered out

            # Promote one keyframe, then import Format B (nuScenes results) in merge mode -> keyframe preserved
            sc0 = store.resolve_scene("sample-urban-intersection")
            assert sc0 is not None
            frames0 = store.list_frames(sc0.scene_token)
            svc.upsert_box(
                sc0.scene_token,
                {
                    "base_revision": sc0.revision,
                    "frame_index": 0,
                    "track_id": "human-keep-1",
                    "class_name": "car",
                    "frame": "lidar",
                    "center_xyz": [12.0, 0.0, 0.0],
                    "size_wlh": [1.9, 4.6, 1.7],
                    "yaw_deg": 0.0,
                },
            )
            results_payload = {
                "results": {
                    frames0[0].sample_token: [
                        {
                            "sample_token": frames0[0].sample_token,
                            "translation": [99.0, 99.0, 1.0],
                            "size": [1.9, 4.6, 1.7],
                            "rotation": [1.0, 0.0, 0.0, 0.0],
                            "tracking_id": "human-keep-1",
                            "tracking_name": "car",
                            "tracking_score": 0.99,
                        },
                        {
                            "sample_token": frames0[0].sample_token,
                            "translation": [15.0, 2.0, 0.85],
                            "size": [0.7, 0.7, 1.7],
                            "rotation": [1.0, 0.0, 0.0, 0.0],
                            "tracking_id": "det-ped-9",
                            "tracking_name": "pedestrian",
                            "tracking_score": 0.88,
                        },
                    ]
                }
            }
            res_b = svc.import_prelabels(None, {"prelabels": results_payload, "mode": "merge"})
            self.assertEqual(res_b["imported"], 1)
            kept = store.get_box(sc0.scene_token, 0, "human-keep-1")
            assert kept is not None
            self.assertEqual(kept.source, "keyframe")

            # Format A lidar + yaw_deg on parking lot scene
            sc2 = store.resolve_scene("sample-parking-lot")
            assert sc2 is not None
            svc.import_prelabels(
                sc2.scene_token,
                {
                    "prelabels": [
                        {
                            "frame_index": 0,
                            "track_id": "lidar-cone-1",
                            "class_name": "cone",
                            "frame": "lidar",
                            "center_xyz": [5.0, 1.0, -1.3],
                            "size_wlh": [0.42, 0.42, 1.05],
                            "yaw_deg": 30.0,
                        }
                    ],
                    "mode": "replace_prelabels",
                },
            )
            cone = store.get_box(sc2.scene_token, 0, "lidar-cone-1")
            assert cone is not None
            self.assertEqual(cone.class_name, "traffic_cone")

            # Export standard & nuscenes & verify deterministic SHA-256 and offline eval
            std_p1, sha1 = svc.export_scene(sc2.scene_token, fmt="standard")
            std_p2, sha2 = svc.export_scene(sc2.scene_token, fmt="standard")
            self.assertEqual(sha1, sha2)
            self.assertEqual(std_p1["schema_version"], "1.0")

            nus_p, _ = svc.export_scene(sc0.scene_token, fmt="nuscenes")
            self.assertEqual(nus_p["schema_version"], "nuscenes-compat-1.0")
            eval_rep = evaluate_export_against_nuscenes(nus_p, sample_dir)
            self.assertGreater(eval_rep["overall"]["tp"], 0)
            self.assertIsNotNone(eval_rep["overall"]["mean_bev_iou"])
            self.assertFalse(math.isnan(eval_rep["overall"]["precision"]))


if __name__ == "__main__":
    unittest.main()

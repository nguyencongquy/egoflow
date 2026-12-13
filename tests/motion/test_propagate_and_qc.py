"""Tests for track auto-interpolation, bidirectional propagation, and label-free Auto-QC."""

from __future__ import annotations

from contextlib import ExitStack

import math
from pathlib import Path
import tempfile
import unittest

from n1_02b.config import load_config
from n1_02b.contract import quat_from_yaw
from n1_02b.propagate import compute_track_interpolation, compute_track_propagation
from n1_02b.quality import run_auto_qc
from n1_02b.sample_data import generate_sample_dataset
from n1_02b.service import StudioService
from n1_02b.store import StudioStore


class TestPropagateAndQC(unittest.TestCase):
    def test_auto_interpolation_hermite_vs_linear_and_orphan_cleanup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as resources:
            root = Path(tmp)
            sample_info = generate_sample_dataset(root / "sample")
            cfg = load_config(db_path=root / "studio.sqlite3", sample_dir=root / "sample")
            store = StudioStore(cfg.db_path)
            svc = StudioService(store, cfg)
            resources.callback(svc.close)

            svc.ingest_nuscenes(sample_info["dataroot"])
            sc = store.resolve_scene("sample-arterial-cruise")
            assert sc is not None

            # Create turning keyframes at F0 and F4 -> auto-interpolates F1..F3 with Hermite
            r1 = svc.upsert_box(
                sc.scene_token,
                {
                    "base_revision": sc.revision,
                    "frame_index": 0,
                    "track_id": "car-curve",
                    "class_name": "car",
                    "frame": "global",
                    "center_xyz": [0.0, 0.0, 0.85],
                    "size_wlh": [1.9, 4.6, 1.7],
                    "yaw_deg": 0.0,
                },
            )
            r2 = svc.upsert_box(
                sc.scene_token,
                {
                    "base_revision": r1["revision"],
                    "frame_index": 4,
                    "track_id": "car-curve",
                    "class_name": "car",
                    "frame": "global",
                    "center_xyz": [4.0, 4.0, 0.85],
                    "size_wlh": [1.9, 4.6, 1.7],
                    "yaw_deg": 90.0,
                },
            )
            self.assertEqual(r2["changed_frames"], [1, 2, 3, 4])

            f2 = store.get_box(sc.scene_token, 2, "car-curve")
            assert f2 is not None
            self.assertEqual(f2.source, "interpolated")
            self.assertEqual(f2.method_used, "hermite")
            self.assertAlmostEqual(f2.center_xyz[0], 2.7071, places=3)
            self.assertAlmostEqual(f2.center_xyz[1], 1.2929, places=3)

            # Switch curve_mode to linear and re-interpolate
            frames = store.list_frames(sc.scene_token)
            tboxes = store.list_track_boxes(sc.scene_token, "car-curve")
            ups, dels = compute_track_interpolation(frames, tboxes, curve_mode="linear")
            self.assertEqual(dels, [])
            self.assertEqual(len(ups), 3)
            mid_lin = next(u for u in ups if u.frame_index == 2)
            self.assertEqual(mid_lin.method_used, "linear")
            self.assertAlmostEqual(mid_lin.center_xyz[0], 2.0, places=3)
            self.assertAlmostEqual(mid_lin.center_xyz[1], 2.0, places=3)

            # Delete F4 keyframe -> F1..F3 orphaned interpolated boxes are cleaned up
            r3 = svc.delete_box(sc.scene_token, 4, "car-curve", base_revision=r2["revision"])
            self.assertIsNone(store.get_box(sc.scene_token, 2, "car-curve"))
            self.assertIsNotNone(store.get_box(sc.scene_token, 0, "car-curve"))
            self.assertIn(2, r3["changed_frames"])

    def test_forward_and_backward_propagation_cv_and_hold(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as resources:
            root = Path(tmp)
            sample_info = generate_sample_dataset(root / "sample")
            cfg = load_config(db_path=root / "studio.sqlite3", sample_dir=root / "sample")
            store = StudioStore(cfg.db_path)
            svc = StudioService(store, cfg)
            resources.callback(svc.close)

            svc.ingest_nuscenes(sample_info["dataroot"])
            sc = store.resolve_scene("sample-arterial-cruise")
            assert sc is not None
            frames = store.list_frames(sc.scene_token)

            # Single keyframe at F5 -> forward uses hold, backward uses hold
            r1 = svc.upsert_box(
                sc.scene_token,
                {
                    "base_revision": sc.revision,
                    "frame_index": 5,
                    "track_id": "car-prop",
                    "class_name": "car",
                    "frame": "global",
                    "center_xyz": [20.0, 0.0, 0.85],
                    "size_wlh": [1.9, 4.6, 1.7],
                    "yaw_deg": 0.0,
                },
            )
            t1 = store.list_track_boxes(sc.scene_token, "car-prop")
            fwd_hold = compute_track_propagation(frames, t1, from_frame_index=5, direction="forward", steps=2)
            self.assertEqual([b.frame_index for b in fwd_hold], [6, 7])
            self.assertTrue(all(b.method_used == "hold" for b in fwd_hold))

            # Add second keyframe at F7 moving +4m/s (24.0 at t+1s) -> F8..F9 uses CV; backward from F5 uses CV
            r2 = svc.upsert_box(
                sc.scene_token,
                {
                    "base_revision": r1["revision"],
                    "frame_index": 7,
                    "track_id": "car-prop",
                    "class_name": "car",
                    "frame": "global",
                    "center_xyz": [24.0, 0.0, 0.85],
                    "size_wlh": [1.9, 4.6, 1.7],
                    "yaw_deg": 0.0,
                },
            )
            t2 = store.list_track_boxes(sc.scene_token, "car-prop")
            fwd_cv = compute_track_propagation(frames, t2, from_frame_index=7, direction="forward", steps=2)
            self.assertEqual([b.method_used for b in fwd_cv], ["cv", "cv"])
            self.assertAlmostEqual(fwd_cv[0].center_xyz[0], 26.0, places=3)
            self.assertAlmostEqual(fwd_cv[1].center_xyz[0], 28.0, places=3)

            bwd_cv = compute_track_propagation(frames, t2, from_frame_index=5, direction="backward", steps=2)
            self.assertEqual([b.frame_index for b in bwd_cv], [3, 4])
            self.assertEqual([b.method_used for b in bwd_cv], ["cv", "cv"])
            self.assertAlmostEqual(bwd_cv[0].center_xyz[0], 16.0, places=3)
            self.assertAlmostEqual(bwd_cv[1].center_xyz[0], 18.0, places=3)
            self.assertGreater(r2["revision"], r1["revision"])

    def test_auto_qc_catches_sample_imperfections_and_point_support(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as resources:
            root = Path(tmp)
            cfg = load_config(db_path=root / "studio.sqlite3", sample_dir=root / "sample")
            store = StudioStore(cfg.db_path)
            svc = StudioService(store, cfg)
            resources.callback(svc.close)

            svc.ingest_sample()
            sc = store.resolve_scene("sample-urban-intersection")
            assert sc is not None

            # Inject an overlapping box on frame 0 to trigger box_overlap too
            svc.upsert_box(
                sc.scene_token,
                {
                    "base_revision": sc.revision,
                    "frame_index": 0,
                    "track_id": "overlap-car",
                    "class_name": "car",
                    "frame": "global",
                    "center_xyz": [18.1, -0.3, 0.86],
                    "size_wlh": [1.92, 4.62, 1.72],
                    "rotation_wxyz": list(quat_from_yaw(0.0)),
                },
            )
            sc_fresh = store.get_scene(sc.scene_token)
            assert sc_fresh is not None
            qc = run_auto_qc(
                sc_fresh,
                store.list_frames(sc.scene_token),
                store.list_boxes(sc.scene_token),
                check_points=True,
            )
            codes = {w["code"] for w in qc["warnings"]}
            self.assertIn("yaw_jump", codes)
            self.assertIn("size_drift", codes)
            self.assertIn("short_track", codes)
            self.assertIn("unreviewed_prelabel", codes)
            self.assertIn("box_overlap", codes)
            self.assertIn("low_lidar_points", codes)
            self.assertTrue(qc["summary"]["checked_points"])


if __name__ == "__main__":
    unittest.main()

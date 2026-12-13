"""Unit and integration tests for Turn 2: live detection association, tracker anti-merge physics,
human-edit preservation, exact keyframe confirmation, farthest-pair rules, and deployable recommendation.
"""

from __future__ import annotations

import ast
import json
import math
from pathlib import Path
import tempfile
import unittest

from tests import REPO_ROOT
from n1_02b.config import AppConfig
from n1_02b.contract import AnchorBox, PoseTransform, quat_from_yaw
from n1_02b.farthest_pair_eval import (
    evaluate_single_interval,
    find_farthest_valid_pair_for_track,
    summarize_farthest_pair_results,
)
from n1_02b.gap_calibration import recommend_deployable_interval
from n1_02b.independent_scorer import ScorerBox
from n1_02b.production_contract import CanonicalBoxState, CategoryRecord, ProvenanceRecord, UncertaintyRecord
from n1_02b.service import StudioService
from n1_02b.store import StudioStore
from n1_02b.track_lifecycle import associate_proposals_across_frames


def _make_frames(n: int = 12, dt_us: int = 500_000) -> list[dict]:
    t0 = 1_700_000_000_000_000
    return [
        {
            "scene_token": "sc_test",
            "sample_token": f"samp_{i:03d}",
            "frame_index": i,
            "timestamp_us": t0 + i * dt_us,
            "lidar_filename": "",
            "lidar_calib": {"translation": [0.0, 0.0, 1.8], "rotation": [1.0, 0.0, 0.0, 0.0]},
            "lidar_ego_pose": {"translation": [0.0, 0.0, 0.0], "rotation": [1.0, 0.0, 0.0, 0.0]},
            "cameras": {},
        }
        for i in range(n)
    ]


def _make_prop(
    frame_index: int,
    center_xyz: tuple[float, float, float],
    *,
    yaw_rad: float = 0.0,
    size_wlh: tuple[float, float, float] = (1.9, 4.6, 1.7),
    det_id: str | None = None,
    velocity_xy: list[float] | None = None,
    ts_us: int | None = None,
) -> CanonicalBoxState:
    t0 = 1_700_000_000_000_000
    did = det_id or f"det-test-f{frame_index:04d}-0000"
    attrs: dict = {"has_native_tracking_id": False}
    if velocity_xy is not None:
        attrs["velocity_xy"] = list(velocity_xy)
    return CanonicalBoxState(
        scene_token="sc_test",
        sample_token=f"samp_{frame_index:03d}",
        frame_index=frame_index,
        timestamp_us=ts_us if ts_us is not None else (t0 + frame_index * 500_000),
        track_id=did,
        category=CategoryRecord(
            native_category="vehicle.car",
            project_class="car",
            granularity="detector_coarse",
            needs_categorization=False,
            parent_coarse_label="car",
        ),
        center_xyz=center_xyz,
        size_wlh=size_wlh,
        rotation_wxyz=quat_from_yaw(yaw_rad),
        confirmed_anchor=False,
        score=0.82,
        visibility="full",
        provenance=ProvenanceRecord(
            source_kind="detector_prelabel",
            review_state="unreviewed_draft",
            detector_track_id=did,
            model_id="test_det",
            method_requested="detector:test_det",
            method_used="detector:test_det",
        ),
        uncertainty=UncertaintyRecord(risk_score=0.2),
        attributes=attrs,
    )


def _make_scorer_box(
    frame_index: int,
    center_xyz: tuple[float, float, float],
    *,
    size_wlh: tuple[float, float, float] = (2.0, 4.0, 1.6),
    yaw_rad: float = 0.0,
    track_id: str = "trk-1",
    scene_name: str = "scene-test",
    native_category: str = "vehicle.car",
    ts_us: int | None = None,
) -> ScorerBox:
    t0 = 1_700_000_000_000_000
    return ScorerBox(
        scene_token="sc_test",
        scene_name=scene_name,
        frame_index=frame_index,
        sample_token=f"samp_{frame_index:03d}",
        timestamp_us=ts_us if ts_us is not None else (t0 + frame_index * 500_000),
        track_id=track_id,
        native_category=native_category,
        center_xyz=center_xyz,
        size_wlh=size_wlh,
        rotation_wxyz=quat_from_yaw(yaw_rad),
        granularity="fine_confirmed",
        confirmed_anchor=True,
        source_kind="gt",
    )


class TestTrackerAntiMergeAndLiveImport(unittest.TestCase):
    def test_parked_180_flip_occlusion_no_neighbor_hijack(self) -> None:
        """Two parked cars 3.2 m apart occluded 4 frames with a 180-deg LiDAR flip keep exact separate IDs."""
        frames = _make_frames(12)
        props_by_f: dict[int, list[CanonicalBoxState]] = {}
        for f in (0, 1, 2, 3, 7, 8, 9, 10):
            # Car A at (10, 0) with 0.15 m jitter and 180-deg yaw flip after occlusion
            yaw_a = 0.0 if f <= 3 else math.pi
            jx = 0.12 * ((f % 2) * 2 - 1)
            # Car B parked 3.2 m laterally away at (10, 3.2), reappearing 1 frame EARLIER at F6!
            props_by_f.setdefault(f, []).append(
                _make_prop(f, (10.0 + jx, 0.0, 0.8), yaw_rad=yaw_a, det_id=f"det-A-{f}", velocity_xy=[0.0, 0.0])
            )
        for f in (0, 1, 2, 3, 6, 7, 8, 9, 10):
            props_by_f.setdefault(f, []).append(
                _make_prop(f, (10.0, 3.2, 0.8), yaw_rad=0.0, det_id=f"det-B-{f}", velocity_xy=[0.0, 0.0])
            )

        res = associate_proposals_across_frames(frames, props_by_f)
        self.assertEqual(len(res["tracks"]), 2, f"Expected exactly 2 pure tracks, got {list(res['tracks'].keys())}")
        for tid, obs in res["tracks"].items():
            ys = [b.center_xyz[1] for b in obs]
            # Every box in each track must stay strictly at y≈0 OR y≈3.2 (zero cross-car merge!)
            self.assertTrue(all(abs(y - ys[0]) < 0.5 for y in ys), f"Track {tid} merged cars: ys={ys}")

    def test_adjacent_lane_opposing_and_fast_velocity_init(self) -> None:
        """Two fast cars (12 m/s) in adjacent opposing lanes 3.3 m apart keep separate IDs from step 1."""
        frames = _make_frames(10)
        props_by_f: dict[int, list[CanonicalBoxState]] = {}
        for f in range(10):
            t = f * 0.5
            # Car 1 moving +X at 12 m/s on y=0
            props_by_f.setdefault(f, []).append(
                _make_prop(f, (0.0 + 12.0 * t, 0.0, 0.8), yaw_rad=0.0, det_id=f"det-E-{f}", velocity_xy=[12.0, 0.0])
            )
            # Car 2 moving -X at 12 m/s on y=3.3 (crosses Car 1 around F4!)
            props_by_f.setdefault(f, []).append(
                _make_prop(f, (48.0 - 12.0 * t, 3.3, 0.8), yaw_rad=math.pi, det_id=f"det-W-{f}", velocity_xy=[-12.0, 0.0])
            )

        res = associate_proposals_across_frames(frames, props_by_f)
        self.assertEqual(len(res["tracks"]), 2)
        for tid, obs in res["tracks"].items():
            self.assertEqual(len(obs), 10)
            ys = {round(b.center_xyz[1], 1) for b in obs}
            self.assertEqual(len(ys), 1, f"Track {tid} swapped lanes: {ys}")

    def test_live_import_detections_associates_preserves_edits_and_zero_duplicates(self) -> None:
        """import_detections on untracked JSON associates tracks, preserves edits, and creates 0 duplicates."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            db_path = root / "test.sqlite3"
            store = StudioStore(db_path)
            svc = StudioService(store, AppConfig(db_path=db_path, sample_dir=root / "sample"))
            try:
                frames = _make_frames(8)
                store.insert_batch(batch_id="b1", name="Batch 1", source_type="nuscenes", source_path=str(root))
                store.insert_scene_with_frames(
                    scene_token="sc_test",
                    batch_id="b1",
                    name="scene-unit",
                    description="unit",
                    dataroot=str(root),
                    frames=frames,
                    status="todo",
                )
                # Untracked raw detections file (no tracking_id!), 2 cars across 8 frames = 16 boxes
                raw_results = {}
                for f in range(8):
                    t = f * 0.5
                    raw_results[f"samp_{f:03d}"] = [
                        {
                            "sample_token": f"samp_{f:03d}",
                            "detection_name": "car",
                            "detection_score": 0.88,
                            "translation": [10.0 + 4.0 * t, 0.0, 0.8],
                            "size": [1.9, 4.6, 1.7],
                            "rotation": list(quat_from_yaw(0.0)),
                            "velocity": [4.0, 0.0],
                        },
                        {
                            "sample_token": f"samp_{f:03d}",
                            "detection_name": "car",
                            "detection_score": 0.85,
                            "translation": [20.0, 8.0, 0.8],
                            "size": [1.85, 4.5, 1.65],
                            "rotation": list(quat_from_yaw(0.0)),
                            "velocity": [0.0, 0.0],
                        },
                    ]
                det_file = root / "untracked_dets.json"
                det_file.write_text(json.dumps({"results": raw_results}), encoding="utf-8")

                r1 = svc.import_detections(
                    "scene-unit",
                    {"file": str(det_file), "model_id": "unit_cp", "min_score": 0.30},
                )
                self.assertEqual(r1["imported"], 16)
                boxes1 = store.list_boxes("sc_test")
                tids = sorted({b.track_id for b in boxes1})
                self.assertEqual(len(boxes1), 16)
                self.assertEqual(len(tids), 2, f"Expected 2 associated tracks, got {tids}")

                # Confirm 2 keyframes on track 0 (F0 and F6) using confirm_keyframe (exact geometry!)
                t0 = tids[0]
                t1 = tids[1]
                orig_f0 = store.get_box("sc_test", 0, t0)
                t1_before = store.list_track_boxes("sc_test", t1)
                sc = store.get_scene("sc_test")
                assert sc is not None and orig_f0 is not None
                svc.apply_track_op(
                    "sc_test",
                    {"op": "confirm_keyframe", "track_id": t0, "frame_index": 0, "base_revision": sc.revision},
                )
                sc = store.get_scene("sc_test")
                assert sc is not None
                svc.apply_track_op(
                    "sc_test",
                    {"op": "confirm_keyframe", "track_id": t0, "frame_index": 6, "base_revision": sc.revision},
                )
                after_f0 = store.get_box("sc_test", 0, t0)
                assert after_f0 is not None
                # Exact float64 preservation on confirm_keyframe!
                self.assertEqual(after_f0.center_xyz, orig_f0.center_xyz)
                self.assertEqual(after_f0.rotation_wxyz, orig_f0.rotation_wxyz)
                self.assertEqual(after_f0.source, "keyframe")
                # Intermediate frames F1..F5 must now be interpolated!
                t0_boxes = store.list_track_boxes("sc_test", t0)
                self.assertEqual([b.frame_index for b in t0_boxes if b.source == "interpolated"], [1, 2, 3, 4, 5])

                # Neighboring track t1 must be 100% untouched!
                t1_after = store.list_track_boxes("sc_test", t1)
                self.assertEqual([(b.frame_index, b.center_xyz, b.source) for b in t1_before], [(b.frame_index, b.center_xyz, b.source) for b in t1_after])

                # Normal replay (force=False): idempotent skip, 0 duplicates
                r2 = svc.import_detections(
                    "scene-unit",
                    {"file": str(det_file), "model_id": "unit_cp", "min_score": 0.30, "force": False},
                )
                self.assertEqual(r2["idempotent_skips"], 1)
                self.assertEqual(len(store.list_boxes("sc_test")), 16)

                # Forced replay (force=True): 0 duplicates, keyframes & interpolated boxes preserved!
                r3 = svc.import_detections(
                    "scene-unit",
                    {"file": str(det_file), "model_id": "unit_cp", "min_score": 0.30, "force": True},
                )
                self.assertEqual(len(store.list_boxes("sc_test")), 16)
                t0_after_force = store.list_track_boxes("sc_test", t0)
                self.assertEqual([b.frame_index for b in t0_after_force if b.source == "keyframe"], [0, 6])
                self.assertEqual([b.frame_index for b in t0_after_force if b.source == "interpolated"], [1, 2, 3, 4, 5])
                self.assertEqual(r3["duplicates_created"], 0)
            finally:
                svc.close()


class TestFarthestPairAndDeployableRecommendation(unittest.TestCase):
    def test_descending_elapsed_search_boundary_and_endpoint_exclusion(self) -> None:
        """Both endpoints vary; exact IoU == 0.95 passes while 0.9499 fails; endpoints excluded."""
        # Stationary car F0..F6 (0.5 s cadence) except F1 has a large shift (breaks any pair spanning F1)
        # while F2..F6 is exact static -> farthest valid pair MUST be (F2, F6), elapsed = 2.0 s!
        boxes = [
            _make_scorer_box(0, (0.0, 0.0, 0.8)),
            _make_scorer_box(1, (0.60, 0.0, 0.8)),  # bad interior frame
            _make_scorer_box(2, (0.0, 0.0, 0.8)),
            _make_scorer_box(3, (0.0, 0.0, 0.8)),
            _make_scorer_box(4, (0.0, 0.0, 0.8)),
            _make_scorer_box(5, (0.0, 0.0, 0.8)),
            _make_scorer_box(6, (0.0, 0.0, 0.8)),
        ]
        res = find_farthest_valid_pair_for_track(boxes, curve_mode="auto")
        self.assertTrue(res["eligible"])
        self.assertTrue(res["has_passing_pair"])
        self.assertEqual((res["left_frame"], res["right_frame"]), (2, 6))
        self.assertAlmostEqual(res["elapsed_s"], 2.0, places=6)
        self.assertEqual(res["intermediate_frame_count"], 3)
        self.assertAlmostEqual(res["min_iou_3d"], 1.0, places=6)

        # Boundary check on a 3-frame track: shift middle frame along X (length=4.0)
        # IoU = (4 - d) / (4 + d) -> 0.95 iff d = 4 * 0.05 / 1.95 = 0.20 / 1.95
        d_exact_095 = (4.0 * 0.05) / 1.95
        b_pass = [
            _make_scorer_box(0, (0.0, 0.0, 0.8)),
            _make_scorer_box(1, (d_exact_095 - 1e-6, 0.0, 0.8)),
            _make_scorer_box(2, (0.0, 0.0, 0.8)),
        ]
        b_fail = [
            _make_scorer_box(0, (0.0, 0.0, 0.8)),
            _make_scorer_box(1, (d_exact_095 + 1e-4, 0.0, 0.8)),
            _make_scorer_box(2, (0.0, 0.0, 0.8)),
        ]
        rp = find_farthest_valid_pair_for_track(b_pass, curve_mode="auto")
        rf = find_farthest_valid_pair_for_track(b_fail, curve_mode="auto")
        self.assertTrue(rp["has_passing_pair"])
        self.assertGreaterEqual(rp["min_iou_3d"], 0.95)
        self.assertFalse(rf["has_passing_pair"])
        self.assertLess(rf["best_failed_min_iou_3d"], 0.95)

    def test_discontinuous_excluded_and_missing_evidence_separated(self) -> None:
        """Missing intermediate frames are excluded as discontinuous; <3 contiguous frames = missing evidence."""
        # Track annotated on F0, F1, F4, F5 -> 0 contiguous 3-frame spans, discontinuous pairs excluded!
        short_discont = [
            _make_scorer_box(0, (0.0, 0.0, 0.8)),
            _make_scorer_box(1, (0.0, 0.0, 0.8)),
            _make_scorer_box(4, (0.0, 0.0, 0.8)),
            _make_scorer_box(5, (0.0, 0.0, 0.8)),
        ]
        res = find_farthest_valid_pair_for_track(short_discont, curve_mode="auto")
        self.assertFalse(res["eligible"])
        self.assertEqual(res["missing_evidence_reason"], "no_contiguous_3frame_span")
        self.assertGreater(res["discontinuous_pairs_excluded"], 0)
        self.assertIsNone(res["has_passing_pair"])

        # Direct single-interval check on discontinuous pair (0, 4)
        ev = evaluate_single_interval({b.frame_index: b for b in short_discont}, 0, 4)
        self.assertEqual(ev["status"], "excluded_discontinuous")
        self.assertEqual(ev["missing_intermediate_frames"], [2, 3])

        summary = summarize_farthest_pair_results([res], group_key="native_category")
        self.assertEqual(summary[0]["n_missing_evidence_tracks"], 1)
        self.assertEqual(summary[0]["n_eligible_tracks"], 0)

    def test_midpoint_early_abort_matches_exhaustive(self) -> None:
        """Midpoint pre-screen & branch-and-bound match exhaustive evaluation on passing and failing tracks."""
        # Passing track with a curved bend at F0-F3 and straight tail F3-F9
        boxes_pass = [
            _make_scorer_box(0, (0.0, 0.0, 0.8), yaw_rad=0.0),
            _make_scorer_box(1, (2.0, 0.4, 0.8), yaw_rad=0.25),
            _make_scorer_box(2, (4.0, 1.3, 0.8), yaw_rad=0.55),
            _make_scorer_box(3, (6.0, 2.0, 0.8), yaw_rad=0.0),
            _make_scorer_box(4, (8.0, 2.0, 0.8), yaw_rad=0.0),
            _make_scorer_box(5, (10.0, 2.0, 0.8), yaw_rad=0.0),
            _make_scorer_box(6, (12.0, 2.0, 0.8), yaw_rad=0.0),
            _make_scorer_box(7, (14.0, 2.0, 0.8), yaw_rad=0.0),
            _make_scorer_box(8, (16.0, 2.0, 0.8), yaw_rad=0.0),
        ]
        # Failing track where every 3-frame span has a distinct lateral jerk > 0.25 m (no ties)
        boxes_fail = [
            _make_scorer_box(f, (float(f) * 2.0, (0.28 + 0.03 * f) * ((f % 2) * 2 - 1), 0.8), yaw_rad=0.0)
            for f in range(8)
        ]
        for track_boxes in (boxes_pass, boxes_fail):
            fast = find_farthest_valid_pair_for_track(track_boxes, curve_mode="auto")
            by_f = {b.frame_index: b for b in track_boxes}
            fks = sorted(by_f)
            pairs = [
                ((by_f[fj].timestamp_us - by_f[fi].timestamp_us) / 1_000_000.0, fi, fj)
                for idx_i, fi in enumerate(fks)
                for fj in fks[idx_i + 1 :]
                if fj - fi >= 2
            ]
            pairs.sort(key=lambda t: (-t[0], -(t[2] - t[1]), t[1], t[2]))
            ex_pass = None
            ex_best_fail = None
            for _dt, fi, fj in pairs:
                ev = evaluate_single_interval(by_f, fi, fj, curve_mode="auto", early_abort_below=None)
                if ev["pass_iou_095"] and ex_pass is None:
                    ex_pass = ev
                    break
                if ex_best_fail is None or ev["min_iou_3d"] > ex_best_fail["min_iou_3d"]:
                    ex_best_fail = ev
            if ex_pass is not None:
                self.assertTrue(fast["has_passing_pair"])
                self.assertEqual((fast["left_frame"], fast["right_frame"]), (ex_pass["left_frame"], ex_pass["right_frame"]))
                self.assertEqual(fast["min_iou_3d"], ex_pass["min_iou_3d"])
                self.assertEqual(fast["worst_frame"], ex_pass["worst_frame"])
            else:
                assert ex_best_fail is not None
                self.assertFalse(fast["has_passing_pair"])
                self.assertEqual(fast["best_failed_min_iou_3d"], ex_best_fail["min_iou_3d"])
                self.assertEqual(fast["best_failed_worst_frame"], ex_best_fail["worst_frame"])

    def test_deployable_recommendation_label_free_guards(self) -> None:
        """Deployable recommender accepts exact_static road_vehicle <= 4s, requests KF on motion/residuals/no-sensor."""
        t0 = 1_700_000_000_000_000
        a_l = AnchorBox("sc", 0, "s0", t0, "t1", (10.0, 0.0, 0.8), (1.9, 4.6, 1.7), quat_from_yaw(0.0), True)
        a_r_static = AnchorBox("sc", 4, "s4", t0 + 2_000_000, "t1", (10.0, 0.0, 0.8), (1.9, 4.6, 1.7), quat_from_yaw(0.0), True)
        a_r_moving = AnchorBox("sc", 4, "s4", t0 + 2_000_000, "t1", (18.0, 0.0, 0.8), (1.9, 4.6, 1.7), quat_from_yaw(0.0), True)

        rec_ok = recommend_deployable_interval(a_l, a_r_static, category_name="vehicle.car")
        self.assertTrue(rec_ok["recommend_interval"])
        self.assertEqual(rec_ok["action"], "accept_interval")

        rec_mov = recommend_deployable_interval(a_l, a_r_moving, category_name="vehicle.car")
        self.assertFalse(rec_mov["recommend_interval"])
        self.assertTrue(rec_mov["request_keyframe"])
        self.assertEqual(rec_mov["suggested_review_frame"], 2)

        rec_res = recommend_deployable_interval(
            a_l, a_r_static, category_name="vehicle.car", sensor_residuals=[0.05, 0.30, 0.05]
        )
        self.assertFalse(rec_res["recommend_interval"])
        self.assertIn("high_sensor_residual", rec_res["reasons"])

        rec_nosens = recommend_deployable_interval(
            a_l, a_r_static, category_name="vehicle.car", has_sensor_coverage=False, require_sensor_coverage=True
        )
        self.assertFalse(rec_nosens["recommend_interval"])
        self.assertIn("coverage_gap_no_sensor", rec_nosens["reasons"])

    def test_runtime_modules_pure_stdlib_and_zero_gt_leakage(self) -> None:
        """Verify Studio runtime modules never import offline GT evaluators or third-party packages."""
        pkg_dir = REPO_ROOT / "backend" / "n1_02b"
        offline_only = {"independent_scorer.py", "farthest_pair_eval.py", "equal_budget_and_cvat.py"}
        forbidden_runtime_imports = {
            "n1_02b.independent_scorer",
            "n1_02b.farthest_pair_eval",
            "numpy",
            "scipy",
            "sklearn",
            "torch",
        }
        for py_path in sorted(pkg_dir.rglob("*.py")):
            if py_path.name in offline_only:
                continue
            tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        self.assertNotIn(alias.name, forbidden_runtime_imports, f"{py_path.name} imports {alias.name}")
                        self.assertNotIn(top, forbidden_runtime_imports, f"{py_path.name} imports {top}")
                elif isinstance(node, ast.ImportFrom) and node.module:
                    top = node.module.split(".")[0]
                    self.assertNotIn(node.module, forbidden_runtime_imports, f"{py_path.name} imports {node.module}")
                    self.assertNotIn(top, forbidden_runtime_imports, f"{py_path.name} imports {top}")


if __name__ == "__main__":
    unittest.main()

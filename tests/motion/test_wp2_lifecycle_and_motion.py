"""Unit tests for WP2: track lifecycle, class-aware motion adapters, LiDAR refinement & gap calibration."""

from __future__ import annotations

import ast
import math
from pathlib import Path
import tempfile
import unittest

from tests import REPO_ROOT
from n1_02b.contract import AnchorBox, PoseTransform, ProposalBox, TargetQuery, quat_from_yaw, yaw_from_quat
from n1_02b.gap_calibration import (
    MINI_TRAIN_CALIBRATION_TABLE,
    estimate_segment_uncertainty,
    select_active_review_frames,
)
from n1_02b.metrics import box_3d_iou
from n1_02b.motion_adapters import (
    DEFAULT_CURVE_MODE,
    SUPPORTED_CURVE_MODES,
    affected_anchor_window_span,
    predict_segment_boxes,
    predict_segment_boxes_with_diagnostics,
    refine_segment_with_lidar,
)
from n1_02b.production_contract import (
    AbsenceInterval,
    CanonicalBoxState,
    CategoryRecord,
    ProvenanceRecord,
    SegmentRiskSummary,
    UncertaintyRecord,
)
from n1_02b.track_lifecycle import (
    are_categories_compatible,
    associate_proposals_across_frames,
    linear_sum_assignment_min_cost,
)
from tests.fixtures.shared_contract_fixture import build_acceptance_16f_fixture

_WP2_RUNTIME_FILES = (
    REPO_ROOT / "backend" / "n1_02b" / "track_lifecycle.py",
    REPO_ROOT / "backend" / "n1_02b" / "motion_adapters.py",
    REPO_ROOT / "backend" / "n1_02b" / "gap_calibration.py",
)
_FORBIDDEN_IMPORTS = frozenset({"numpy", "scipy", "sklearn", "torch", "mmdet3d", "pandas", "cv2"})
_FORBIDDEN_GT_TOKENS = ("sample_annotation.json", "instance.json", "ground_truth_store", "GroundTruthStore")


def _mk_anchor(
    fidx: int,
    t_s: float,
    x: float,
    y: float = 0.0,
    z: float = 0.85,
    yaw: float = 0.0,
    size: tuple[float, float, float] = (1.92, 4.62, 1.72),
    track_id: str = "trk-1",
) -> AnchorBox:
    return AnchorBox(
        scene_token="scene_test",
        frame_index=fidx,
        sample_token=f"s_{fidx:03d}",
        timestamp_us=int(round(t_s * 1_000_000)),
        track_id=track_id,
        center_xyz=(x, y, z),
        size_wlh=size,
        rotation_wxyz=quat_from_yaw(yaw),
        confirmed=True,
    )


def _mk_queries(
    f_start: int, f_end: int, dt_s: float = 0.5, track_id: str = "trk-1", include_endpoints: bool = False
) -> list[TargetQuery]:
    lo = f_start if include_endpoints else (f_start + 1)
    hi = (f_end + 1) if include_endpoints else f_end
    return [
        TargetQuery(
            scene_token="scene_test",
            frame_index=f,
            sample_token=f"s_{f:03d}",
            timestamp_us=int(round(f * dt_s * 1_000_000)),
            track_id=track_id,
        )
        for f in range(lo, hi)
    ]


class TestWP2StaticPurityAndZeroLeakage(unittest.TestCase):
    def test_pure_stdlib_and_zero_gt_leakage_ast(self) -> None:
        for path in _WP2_RUNTIME_FILES:
            src = path.read_text(encoding="utf-8")
            tree = ast.parse(src, filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertNotIn(alias.name.split(".")[0], _FORBIDDEN_IMPORTS, f"{path}:{node.lineno}")
                elif isinstance(node, ast.ImportFrom) and node.module:
                    self.assertNotIn(node.module.split(".")[0], _FORBIDDEN_IMPORTS, f"{path}:{node.lineno}")
            for tok in _FORBIDDEN_GT_TOKENS:
                self.assertNotIn(tok, src, f"Forbidden GT token {tok!r} in {path}")


class TestTrackLifecycle(unittest.TestCase):
    def test_hungarian_global_optimum_and_unmatched_threshold(self) -> None:
        # Classic non-greedy trap: greedy picks (0,0)=2 leaving (1,1)=100 -> unmatched;
        # global optimum with unmatched_cost=10 picks (0,1)=5 and (1,0)=5 (savings 10 > 8).
        cost = [[2.0, 5.0], [5.0, 100.0]]
        matches, u_rows, u_cols, total = linear_sum_assignment_min_cost(cost, unmatched_cost=10.0)
        self.assertEqual(matches, [(0, 1), (1, 0)])
        self.assertEqual(u_rows, [])
        self.assertEqual(u_cols, [])
        self.assertAlmostEqual(total, 10.0, places=9)

        # Tighten unmatched_cost to 7.0 -> matching only (0,0)=2 (saving 5) beats 5+5 (saving 4)
        matches2, u_rows2, u_cols2, total2 = linear_sum_assignment_min_cost(cost, unmatched_cost=7.0)
        self.assertEqual(matches2, [(0, 0)])
        self.assertEqual(u_rows2, [1])
        self.assertEqual(u_cols2, [1])
        self.assertAlmostEqual(total2, 2.0, places=9)

        # Rectangular 3x2 without threshold
        rect = [[10.0, 1.0], [2.0, 9.0], [100.0, 100.0]]
        m_rect, ur, uc, tot = linear_sum_assignment_min_cost(rect)
        self.assertEqual(m_rect, [(0, 1), (1, 0)])
        self.assertEqual(ur, [2])
        self.assertEqual(uc, [])
        self.assertAlmostEqual(tot, 3.0, places=9)

    def test_class_compatibility_matrix(self) -> None:
        self.assertEqual(are_categories_compatible("vehicle.car", "vehicle.car"), (True, 0.0))
        ok_ped, pen_ped = are_categories_compatible("pedestrian", "human.pedestrian.adult")
        self.assertTrue(ok_ped)
        self.assertGreater(pen_ped, 0.0)
        ok_bus, _ = are_categories_compatible("bus", "vehicle.bus.rigid")
        self.assertTrue(ok_bus)
        ok_ag, _ = are_categories_compatible("proposal.class_agnostic", "vehicle.motorcycle")
        self.assertTrue(ok_ag)
        # Forbidden cross-family merges
        self.assertFalse(are_categories_compatible("vehicle.car", "human.pedestrian.adult")[0])
        self.assertFalse(are_categories_compatible("vehicle.car", "vehicle.bicycle")[0])
        self.assertFalse(are_categories_compatible("movable_object.barrier", "vehicle.car")[0])
        self.assertFalse(are_categories_compatible("vehicle.motorcycle", "human.pedestrian.adult")[0])

    def test_full_lifecycle_acceptance_fixture_and_edge_events(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fx = build_acceptance_16f_fixture(td)
            frames = [
                {
                    "scene_token": fx["scene_token"],
                    "sample_token": f"sample_accept_{i:04d}",
                    "frame_index": i,
                    "timestamp_us": 1_700_000_000_000_000 + i * 500_000,
                }
                for i in range(fx["frame_count"])
            ]
            # Existing confirmed anchors at endpoints only (car F1/F16, moto F2/F10, ped F2/F12, cross A/B F0/F16)
            existing_anchors = [b for b in fx["canonical_boxes"] if b.confirmed_anchor]
            proposals_by_frame: dict[int, list[CanonicalBoxState]] = {i: [] for i in range(fx["frame_count"])}
            for b in fx["canonical_boxes"]:
                if not b.confirmed_anchor:
                    proposals_by_frame[b.frame_index].append(b)

            # Inject a same-frame high-IoU duplicate on F4 for car-001
            car_f4 = next(b for b in proposals_by_frame[4] if b.track_id == "car-001")
            dup_car_f4 = CanonicalBoxState(
                scene_token=car_f4.scene_token,
                sample_token=car_f4.sample_token,
                frame_index=4,
                timestamp_us=car_f4.timestamp_us,
                track_id="det-dup-001",
                category=car_f4.category,
                center_xyz=(car_f4.center_xyz[0] + 0.08, car_f4.center_xyz[1] - 0.05, car_f4.center_xyz[2]),
                size_wlh=car_f4.size_wlh,
                rotation_wxyz=car_f4.rotation_wxyz,
                score=0.51,
                provenance=ProvenanceRecord(
                    source_kind="detector_prelabel",
                    review_state="unreviewed_draft",
                    detector_track_id="det-dup-001",
                ),
            )
            proposals_by_frame[4].append(dup_car_f4)

            # Inject an unexplained class-agnostic LiDAR cluster on interior frame F7
            proposals_by_frame[7].append(
                CanonicalBoxState(
                    scene_token=fx["scene_token"],
                    sample_token="sample_accept_0007",
                    frame_index=7,
                    timestamp_us=1_700_000_000_000_000 + 7 * 500_000,
                    track_id="",
                    category=CategoryRecord(
                        native_category="proposal.class_agnostic",
                        project_class="unknown",
                        granularity="class_agnostic",
                        needs_categorization=True,
                    ),
                    center_xyz=(50.0, 15.0, 0.9),
                    size_wlh=(1.1, 1.4, 1.3),
                    rotation_wxyz=(1.0, 0.0, 0.0, 0.0),
                    score=0.62,
                    visibility="unknown",
                    provenance=ProvenanceRecord(
                        source_kind="lidar_proposal",
                        review_state="needs_categorization",
                        detector_track_id="lidar-clus-7",
                    ),
                )
            )

            # Mark F15 as missing sensor coverage
            sensor_avail = {i: (i != 15) for i in range(fx["frame_count"])}
            res = associate_proposals_across_frames(
                frames,
                proposals_by_frame,
                existing_tracks=existing_anchors,
                absence_intervals=fx["absence_intervals"],
                sensor_available_by_frame=sensor_avail,
                anchor_frame_indices=(0, 1, 2, 10, 12, 16),
            )

            # 1. Persistent track_id preserved across crossing cars (0 swaps!)
            cross_a_frames = {b.frame_index: b for b in res["tracks"]["car-cross-A"]}
            cross_b_frames = {b.frame_index: b for b in res["tracks"]["car-cross-B"]}
            self.assertEqual(len(cross_a_frames), 17)
            self.assertEqual(len(cross_b_frames), 17)
            # Check F10 matches true crossing trajectories (A moves +x, B moves -x)
            self.assertGreater(cross_a_frames[10].center_xyz[0], 34.0)
            self.assertLess(cross_b_frames[10].center_xyz[0], 32.0)
            # Crossing ambiguity near F8 flagged for review
            self.assertTrue(len(res["crossing_ambiguities"]) >= 1)
            self.assertTrue(all(ev["needs_review"] for ev in res["crossing_ambiguities"]))

            # 2. Temporary occlusion respected (no boxes on F6..F7, re-associated F8..F12 despite det ID change)
            ped_obs = {b.frame_index: b for b in res["tracks"]["ped-occ-001"]}
            self.assertNotIn(6, ped_obs)
            self.assertNotIn(7, ped_obs)
            self.assertIn(5, ped_obs)
            self.assertIn(8, ped_obs)
            self.assertIn(12, ped_obs)
            ped_reentries = [e for e in res["reentry_candidates"] if e["track_id"] == "ped-occ-001"]
            self.assertTrue(len(ped_reentries) >= 1)
            self.assertTrue(any(e["reassociated"] and e["detector_track_id_changed"] for e in ped_reentries))

            # 3. Intermediate births (bicycle F5..F9 + class-agnostic LiDAR cluster F7)
            inter_cats = {e["category"] for e in res["intermediate_births"]}
            self.assertIn("vehicle.bicycle", inter_cats)
            self.assertIn("proposal.class_agnostic", inter_cats)
            bike_birth = next(e for e in res["intermediate_births"] if e["category"] == "vehicle.bicycle")
            self.assertTrue(bike_birth["appears_only_between_anchors"])
            self.assertEqual(bike_birth["frames"], [5, 6, 7, 8, 9])

            # 4. Motorcycle & primary car associate continuously without tracklet shattering
            moto_frames = [b.frame_index for b in res["tracks"]["moto-001"]]
            self.assertEqual(moto_frames, list(range(2, 11)))
            moto_tracks = [
                tid
                for tid, obs in res["tracks"].items()
                if obs and obs[0].category.native_category == "vehicle.motorcycle"
            ]
            self.assertEqual(moto_tracks, ["moto-001"])
            car_frames = [b.frame_index for b in res["tracks"]["car-001"]]
            self.assertEqual(car_frames, list(range(1, 17)))
            car_tracks = sorted(
                tid
                for tid, obs in res["tracks"].items()
                if obs and obs[0].category.native_category == "vehicle.car"
            )
            self.assertEqual(car_tracks, ["car-001", "car-cross-A", "car-cross-B"])

            # 5. Duplicate suppression, unknown visibility review, and coverage gap
            self.assertTrue(any(d["suppressed_detector_id"] == "det-dup-001" for d in res["duplicate_suppressions"]))
            self.assertEqual(len(res["unknown_visibility_reviews"]), 1)
            self.assertTrue(res["unknown_visibility_reviews"][0]["needs_review"])
            self.assertEqual([g["frame_index"] for g in res["coverage_gaps"]], [15])
            self.assertEqual(res["coverage_gaps"][0]["reason"], "coverage_gap_no_sensor")

    def test_uninitialized_fast_first_step_and_cold_motorcycle_association(self) -> None:
        # 1. Cold-start (existing_tracks=()) on acceptance fixture: moto-001 still associates all 9 frames F2..F10
        with tempfile.TemporaryDirectory() as td:
            fx = build_acceptance_16f_fixture(td)
            frames = [
                {
                    "scene_token": fx["scene_token"],
                    "sample_token": f"sample_accept_{i:04d}",
                    "frame_index": i,
                    "timestamp_us": 1_700_000_000_000_000 + i * 500_000,
                }
                for i in range(fx["frame_count"])
            ]
            proposals_by_frame: dict[int, list[CanonicalBoxState]] = {i: [] for i in range(fx["frame_count"])}
            for b in fx["canonical_boxes"]:
                proposals_by_frame[b.frame_index].append(b)
            cold = associate_proposals_across_frames(
                frames,
                proposals_by_frame,
                existing_tracks=(),
                absence_intervals=fx["absence_intervals"],
            )
            moto_cold = [
                obs for obs in cold["tracks"].values() if obs and obs[0].category.native_category == "vehicle.motorcycle"
            ]
            self.assertEqual(len(moto_cold), 1)
            self.assertEqual([b.frame_index for b in moto_cold[0]], list(range(2, 11)))

        # 2. Newly-born 10 m/s car (5.0 m/step) & 12 m/s motorcycle (6.0 m/step) at 2 Hz (dt=0.5s)
        # must associate on step 0->1 when velocity is uninitialized, while rejecting opposite/lateral/rear decoys.
        fast_frames = [
            {
                "scene_token": "scene_fast",
                "sample_token": f"s_fast_{i:02d}",
                "frame_index": i,
                "timestamp_us": 1_700_000_000_000_000 + i * 500_000,
            }
            for i in range(5)
        ]
        fast_props: dict[int, list[CanonicalBoxState]] = {i: [] for i in range(5)}
        car_cat = CategoryRecord(native_category="vehicle.car", project_class="car", granularity="fine_confirmed")
        moto_cat = CategoryRecord(
            native_category="vehicle.motorcycle", project_class="motorcycle", granularity="fine_confirmed"
        )
        for i in range(5):
            ts = 1_700_000_000_000_000 + i * 500_000
            fast_props[i].append(
                CanonicalBoxState(
                    scene_token="scene_fast",
                    sample_token=f"s_fast_{i:02d}",
                    frame_index=i,
                    timestamp_us=ts,
                    track_id="",
                    category=car_cat,
                    center_xyz=(10.0 + 5.0 * i, 0.0, 0.85),
                    size_wlh=(1.9, 4.6, 1.7),
                    rotation_wxyz=quat_from_yaw(0.0),
                    score=0.9,
                    provenance=ProvenanceRecord(source_kind="detector_prelabel", detector_track_id=f"det-c-{i}"),
                )
            )
            fast_props[i].append(
                CanonicalBoxState(
                    scene_token="scene_fast",
                    sample_token=f"s_fast_{i:02d}",
                    frame_index=i,
                    timestamp_us=ts,
                    track_id="",
                    category=moto_cat,
                    center_xyz=(0.0, 20.0 + 6.0 * i, 0.8),
                    size_wlh=(0.8, 2.1, 1.55),
                    rotation_wxyz=quat_from_yaw(0.5 * math.pi),
                    score=0.85,
                    provenance=ProvenanceRecord(source_kind="detector_prelabel", detector_track_id=f"det-m-{i}"),
                )
            )
        fast_res = associate_proposals_across_frames(fast_frames, fast_props, existing_tracks=())
        self.assertEqual(len(fast_res["tracks"]), 2)
        for obs in fast_res["tracks"].values():
            self.assertEqual([b.frame_index for b in obs], [0, 1, 2, 3, 4])

        # 3. Decoy rejection on uninitialized step 0->1: opposite heading / lateral offset / rear jump stay separate
        decoy_frames = fast_frames[:2]
        seed_car = CanonicalBoxState(
            scene_token="scene_fast",
            sample_token="s_fast_00",
            frame_index=0,
            timestamp_us=1_700_000_000_000_000,
            track_id="car-seed",
            category=car_cat,
            center_xyz=(10.0, 0.0, 0.85),
            size_wlh=(1.9, 4.6, 1.7),
            rotation_wxyz=quat_from_yaw(0.0),
            confirmed_anchor=True,
            provenance=ProvenanceRecord(source_kind="confirmed_anchor"),
        )
        for label, pos, yaw in (
            ("opposite_heading", (15.0, 0.0, 0.85), math.pi),
            ("lateral_offset", (10.0, 5.0, 0.85), 0.0),
            ("rear_jump", (5.0, 0.0, 0.85), 0.0),
        ):
            decoy_box = CanonicalBoxState(
                scene_token="scene_fast",
                sample_token="s_fast_01",
                frame_index=1,
                timestamp_us=1_700_000_000_500_000,
                track_id="",
                category=car_cat,
                center_xyz=pos,
                size_wlh=(1.9, 4.6, 1.7),
                rotation_wxyz=quat_from_yaw(yaw),
                score=0.9,
                provenance=ProvenanceRecord(source_kind="detector_prelabel", detector_track_id=f"decoy-{label}"),
            )
            decoy_res = associate_proposals_across_frames(
                decoy_frames, {0: [], 1: [decoy_box]}, existing_tracks=[seed_car]
            )
            self.assertEqual(
                [b.frame_index for b in decoy_res["tracks"]["car-seed"]],
                [0],
                f"Decoy {label!r} should NOT falsely associate into car-seed",
            )


class TestMotionAdaptersAndLidarRefine(unittest.TestCase):
    def test_supported_modes_and_default_auto(self) -> None:
        self.assertEqual(SUPPORTED_CURVE_MODES, ("auto", "linear", "dynamic", "c09_2a", "c09_ma", "c07_ma"))
        self.assertEqual(DEFAULT_CURVE_MODE, "auto")

    def test_affected_anchor_window_span(self) -> None:
        kfs = [0, 4, 8, 12, 16, 20]
        for m2 in ("auto", "linear", "c09_2a"):
            self.assertEqual(affected_anchor_window_span(kfs, 8, m2), (4, 12))
            self.assertEqual(affected_anchor_window_span(kfs, 0, m2), (0, 4))
            self.assertEqual(affected_anchor_window_span(kfs, 20, m2), (16, 20))
            # Deleted anchor at frame 10 between 8 and 12
            self.assertEqual(affected_anchor_window_span([0, 4, 8, 12, 16], 10, m2), (8, 12))
        for m4 in ("dynamic", "c09_ma", "c07_ma"):
            self.assertEqual(affected_anchor_window_span(kfs, 8, m4), (0, 16))
            self.assertEqual(affected_anchor_window_span(kfs, 4, m4), (0, 12))
            self.assertEqual(affected_anchor_window_span(kfs, 16, m4), (8, 20))

    def test_all_six_modes_and_strict_2a_neighbor_isolation(self) -> None:
        # Smoothly turning & accelerating car window F4..F12 (4s gap) with real outer anchors F0 and F16
        a0 = _mk_anchor(0, 0.0, 0.0, 0.0, yaw=0.0)
        a1 = _mk_anchor(4, 2.0, 8.0, 0.0, yaw=0.0)
        a2 = _mk_anchor(12, 6.0, 32.0, 8.0, yaw=0.55)
        a3 = _mk_anchor(16, 8.0, 46.0, 17.5, yaw=0.65)
        a0_perturbed = _mk_anchor(0, 0.0, -50.0, 0.0, yaw=0.0)
        a3_perturbed = _mk_anchor(16, 8.0, 140.0, 80.0, yaw=0.65)
        qs = _mk_queries(4, 12, include_endpoints=True)

        for mode in SUPPORTED_CURVE_MODES:
            props = predict_segment_boxes(
                a1, a2, qs, curve_mode=mode, category_name="vehicle.car", left_adjacent=a0, right_adjacent=a3
            )
            self.assertEqual(len(props), len(qs))
            # Exact endpoint preservation
            self.assertLess(math.dist(props[0].center_xyz, a1.center_xyz), 1e-12)
            self.assertLess(math.dist(props[-1].center_xyz, a2.center_xyz), 1e-12)
            for p in props:
                self.assertTrue(all(math.isfinite(v) for v in (*p.center_xyz, *p.size_wlh, *p.rotation_wxyz)))
                qnorm = math.sqrt(sum(v * v for v in p.rotation_wxyz))
                self.assertAlmostEqual(qnorm, 1.0, places=9)

        # Strict 0.0m outer-anchor coupling for 2A modes (auto, linear, c09_2a)
        for mode_2a in ("auto", "linear", "c09_2a"):
            p_base = predict_segment_boxes(a1, a2, qs, curve_mode=mode_2a, left_adjacent=a0, right_adjacent=a3)
            p_pert = predict_segment_boxes(
                a1, a2, qs, curve_mode=mode_2a, left_adjacent=a0_perturbed, right_adjacent=a3_perturbed
            )
            max_diff = max(math.dist(x.center_xyz, y.center_xyz) for x, y in zip(p_base, p_pert))
            self.assertEqual(max_diff, 0.0, f"{mode_2a} must have exact 0.0m neighbor coupling")

        # Multi-anchor modes (dynamic, c09_ma, c07_ma) actively use neighbor anchors on acceleration
        b0 = _mk_anchor(0, 0.0, 0.0, 0.0, yaw=0.0)
        b1 = _mk_anchor(4, 2.0, 0.0, 0.0, yaw=0.0)  # stopped -> launch
        b2 = _mk_anchor(12, 6.0, 16.0, 0.0, yaw=0.0)
        b3 = _mk_anchor(16, 8.0, 36.0, 0.0, yaw=0.0)
        q_int = _mk_queries(4, 12, include_endpoints=False)
        for mode_ma in ("dynamic", "c09_ma", "c07_ma"):
            p_no = predict_segment_boxes(b1, b2, q_int, curve_mode=mode_ma)
            p_ma = predict_segment_boxes(b1, b2, q_int, curve_mode=mode_ma, left_adjacent=b0, right_adjacent=b3)
            max_shift = max(math.dist(x.center_xyz, y.center_xyz) for x, y in zip(p_no, p_ma))
            self.assertGreater(max_shift, 0.25, f"{mode_ma} should leverage outer anchors on launch-from-rest")

    def test_per_class_family_kinematics_and_vru_isolation(self) -> None:
        # Stationary barrier within noise floor -> stationary_hold
        st_l = _mk_anchor(0, 0.0, 10.0, 5.0, yaw=0.2, size=(2.4, 0.55, 1.0))
        st_r = _mk_anchor(8, 4.0, 10.01, 5.01, yaw=0.205, size=(2.4, 0.55, 1.0))
        props_st, diag_st = predict_segment_boxes_with_diagnostics(
            st_l, st_r, _mk_queries(0, 8), curve_mode="c09_ma", category_name="movable_object.barrier"
        )
        self.assertEqual(diag_st["method_used"], "stationary_hold")
        self.assertFalse(diag_st["car_prior_applied"])
        self.assertEqual(props_st[0].method_used, "stationary_hold")

        # Non-rigid pedestrian: NEVER applies car turning-radius prior and allows size interpolation
        ped_l = _mk_anchor(0, 0.0, 0.0, 0.0, yaw=0.0, size=(0.62, 0.65, 1.72))
        ped_r = _mk_anchor(8, 4.0, 4.0, 3.0, yaw=1.1, size=(0.74, 0.80, 1.76))
        props_ped, diag_ped = predict_segment_boxes_with_diagnostics(
            ped_l, ped_r, _mk_queries(0, 8), curve_mode="c09_ma", category_name="human.pedestrian.adult"
        )
        self.assertFalse(diag_ped["car_prior_applied"])
        self.assertFalse(diag_ped["rigid_size_lock"])
        self.assertEqual(props_ped[0].method_used, "vru_linear_slerp")
        # Midpoint must lie on linear chord (no Ackermann car bulge!) and size interpolates smoothly
        mid = props_ped[len(props_ped) // 2]
        self.assertAlmostEqual(mid.center_xyz[0], 2.0, places=6)
        self.assertAlmostEqual(mid.center_xyz[1], 1.5, places=6)
        self.assertAlmostEqual(mid.size_wlh[0], 0.68, places=6)

        # Narrow rigid bicycle: rigid size lock + narrow footprint warning, no car prior
        bk_l = _mk_anchor(0, 0.0, 0.0, 0.0, yaw=0.0, size=(0.64, 1.74, 1.34))
        bk_r = _mk_anchor(8, 4.0, 8.0, 4.0, yaw=0.8, size=(0.66, 1.76, 1.36))
        props_bk, diag_bk = predict_segment_boxes_with_diagnostics(
            bk_l, bk_r, _mk_queries(0, 8), curve_mode="c07_ma", category_name="vehicle.bicycle"
        )
        self.assertFalse(diag_bk["car_prior_applied"])
        self.assertTrue(diag_bk["rigid_size_lock"])
        self.assertIn("narrow_footprint_yaw_observability", diag_bk["observability_warnings"])
        self.assertTrue(props_bk[0].needs_review)
        # All interior frames share locked midpoint size
        for p in props_bk:
            self.assertAlmostEqual(p.size_wlh[0], 0.65, places=6)

    def test_lidar_refinement_recovers_perturbed_box_and_decomposes_components(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fx = build_acceptance_16f_fixture(td)
            # Load frame metadata from sensor tables
            frames_by_idx: dict[int, dict] = {}
            for i in range(fx["frame_count"]):
                frames_by_idx[i] = {
                    "frame_index": i,
                    "lidar_filename": f"samples/LIDAR_TOP/{fx['scene_name']}_F{i:02d}.pcd.bin",
                    "lidar_calib": PoseTransform((0.94, 0.0, 1.84), (1.0, 0.0, 0.0, 0.0)),
                    "lidar_ego_pose": PoseTransform((i * 1.5, 0.0, 0.0), (1.0, 0.0, 0.0, 0.0)),
                }
            car_boxes = {b.frame_index: b for b in fx["canonical_boxes"] if b.track_id == "car-001"}
            anc_l = car_boxes[1].to_anchor_box()
            anc_r = car_boxes[16].to_anchor_box()
            # Perturb F8 draft box by +0.36m X, -0.24m Y, +4 deg yaw relative to true LiDAR surface points
            gt_f8 = car_boxes[8]
            perturbed_f8 = ProposalBox(
                scene_token=gt_f8.scene_token,
                frame_index=8,
                sample_token=gt_f8.sample_token,
                timestamp_us=gt_f8.timestamp_us,
                track_id="car-001",
                center_xyz=(gt_f8.center_xyz[0] + 0.36, gt_f8.center_xyz[1] - 0.24, gt_f8.center_xyz[2]),
                size_wlh=gt_f8.size_wlh,
                rotation_wxyz=quat_from_yaw(yaw_from_quat(gt_f8.rotation_wxyz) + math.radians(4.0)),
                branch="interpolation",
                method_requested="auto",
                method_used="linear",
                fallback_reason=None,
                anchor_sample_tokens=(anc_l.sample_token, anc_r.sample_token),
                anchor_frame_indices=(1, 16),
            )
            iou_before = box_3d_iou(
                perturbed_f8.center_xyz, perturbed_f8.size_wlh, perturbed_f8.rotation_wxyz,
                gt_f8.center_xyz, gt_f8.size_wlh, gt_f8.rotation_wxyz,
            )
            res = refine_segment_with_lidar(
                anc_l, anc_r, [perturbed_f8], frames_by_idx, fx["dataroot"], category_name="vehicle.car"
            )
            ref_box = res["refined_boxes"][0]
            iou_after = box_3d_iou(
                ref_box.center_xyz, ref_box.size_wlh, ref_box.rotation_wxyz,
                gt_f8.center_xyz, gt_f8.size_wlh, gt_f8.rotation_wxyz,
            )
            self.assertTrue(res["per_box_diagnostics"][0]["accepted"])
            self.assertGreater(iou_after, iou_before + 0.15)
            # Rigid car size lock strictly preserved on refined box
            self.assertEqual(ref_box.size_wlh, perturbed_f8.size_wlh)
            self.assertEqual(res["per_box_diagnostics"][0]["delta_size_m"], [0.0, 0.0, 0.0])
            # Decomposed outputs present
            self.assertEqual(len(res["center_only_boxes"]), 1)
            self.assertEqual(len(res["orientation_only_boxes"]), 1)
            self.assertEqual(len(res["size_only_boxes"]), 1)

            # Missing sensor file handled cleanly without crash
            res_miss = refine_segment_with_lidar(
                anc_l, anc_r, [perturbed_f8], {}, fx["dataroot"], category_name="vehicle.car"
            )
            self.assertEqual(res_miss["per_box_diagnostics"][0]["abstain_reason"], "missing_sensor_file")
            self.assertEqual(res_miss["refined_boxes"][0], perturbed_f8)


class TestGapCalibrationAndActiveSelection(unittest.TestCase):
    def test_calibrated_uncertainty_stratification_and_guards(self) -> None:
        self.assertGreater(len(MINI_TRAIN_CALIBRATION_TABLE), 25)

        # 1. Exact static road vehicle -> calibrated, high pass prob, 8.0s max gap
        a_l = _mk_anchor(0, 0.0, 10.0, 2.0, yaw=0.0)
        a_r = _mk_anchor(8, 4.0, 10.0, 2.0, yaw=0.0)
        drafts = predict_segment_boxes(a_l, a_r, _mk_queries(0, 8), curve_mode="auto")
        u_stat = estimate_segment_uncertainty(a_l, a_r, drafts, category_name="vehicle.car")
        self.assertEqual(u_stat.calibration_support, "calibrated")
        self.assertIsNotNone(u_stat.est_pass_prob_095)
        self.assertGreaterEqual(u_stat.est_pass_prob_095, 0.95)  # type: ignore[arg-type]
        self.assertEqual(u_stat.recommended_max_gap_s, 8.0)

        # 2. Turning road vehicle -> high_risk, low pass prob, 0.5s max gap
        t_l = _mk_anchor(0, 0.0, 0.0, 0.0, yaw=0.0)
        t_r = _mk_anchor(8, 4.0, 12.0, 10.0, yaw=1.35)
        t_drafts = predict_segment_boxes(t_l, t_r, _mk_queries(0, 8), curve_mode="auto")
        u_turn = estimate_segment_uncertainty(
            t_l,
            t_r,
            t_drafts,
            category_name="vehicle.car",
            association_margins=[2.0, 2.0, 0.15, 2.0, 2.0, 2.0, 2.0],
        )
        self.assertEqual(u_turn.calibration_support, "high_risk")
        self.assertLess(u_turn.est_pass_prob_095, 0.25)  # type: ignore[arg-type]
        self.assertEqual(u_turn.recommended_max_gap_s, 0.5)
        self.assertEqual(u_turn.suggested_review_frame, 3)  # steers directly to low-margin frame F3!
        self.assertIn("ambiguous_association", u_turn.risk_reasons)

        # 3. Missing sensor coverage -> no_sensor_support
        u_nosens = estimate_segment_uncertainty(a_l, a_r, drafts, category_name="vehicle.car", has_sensor_coverage=False)
        self.assertEqual(u_nosens.calibration_support, "no_sensor_support")
        self.assertIsNone(u_nosens.est_pass_prob_095)
        self.assertIn("coverage_gap_no_sensor", u_nosens.risk_reasons)

        # 4. Uncalibrated custom category & low-support VRU exact_static 6s -> insufficient_evidence
        u_custom = estimate_segment_uncertainty(a_l, a_r, drafts, category_name="custom.autonomous_delivery_bot")
        self.assertEqual(u_custom.calibration_support, "insufficient_evidence")
        self.assertIsNone(u_custom.est_pass_prob_095)

        v_l = _mk_anchor(0, 0.0, 5.0, 5.0, yaw=0.0, size=(0.68, 0.72, 1.76))
        v_r = _mk_anchor(12, 6.0, 5.0, 5.0, yaw=0.0, size=(0.68, 0.72, 1.76))
        u_vru_low = estimate_segment_uncertainty(
            v_l, v_r, _mk_queries(0, 12), category_name="human.pedestrian.adult"
        )
        self.assertEqual(u_vru_low.calibration_support, "insufficient_evidence")

    def test_active_review_bisection_spreads_budget_across_high_risk_segments(self) -> None:
        seg_static = SegmentRiskSummary(
            segment_id="seg-static",
            scene_token="sc1",
            track_id="car-parked",
            native_category="vehicle.car",
            project_class="car",
            granularity="fine_confirmed",
            start_frame=0,
            end_frame=8,
            start_timestamp_us=0,
            end_timestamp_us=4_000_000,
            span_s=4.0,
            anchor_frames=(0, 8),
            draft_frames=(1, 2, 3, 4, 5, 6, 7),
            reviewed_frames=(),
            method_used="linear",
            review_state="unreviewed_draft",
            uncertainty=UncertaintyRecord(
                est_pass_prob_095=0.98, calibration_support="calibrated", risk_score=0.02
            ),
        )
        seg_turn_a = {
            "segment_id": "seg-turn-a",
            "scene_token": "sc1",
            "track_id": "car-turn-a",
            "native_category": "vehicle.car",
            "start_frame": 0,
            "end_frame": 8,
            "span_s": 4.0,
            "risk_score": 0.92,
            "est_pass_prob_095": 0.05,
            "calibration_support": "high_risk",
            "risk_reasons": ["turning_maneuver", "high_sensor_residual"],
            "sensor_residual_m": 0.35,
            "residual_by_frame": {4: 0.42},
        }
        seg_turn_b = {
            "segment_id": "seg-turn-b",
            "scene_token": "sc1",
            "track_id": "ped-cross-b",
            "native_category": "human.pedestrian.adult",
            "start_frame": 0,
            "end_frame": 8,
            "span_s": 4.0,
            "risk_score": 0.88,
            "est_pass_prob_095": 0.08,
            "calibration_support": "high_risk",
            "risk_reasons": ["ambiguous_association"],
            "association_margin": 0.12,
            "margin_by_frame": {5: 0.12},
        }

        picks = select_active_review_frames([seg_static, seg_turn_a, seg_turn_b], budget_k=3)
        self.assertEqual(len(picks), 3)
        # First two clicks must target the two high-risk turning/ambiguous segments at their peak-risk frames
        self.assertEqual(
            {(picks[0]["track_id"], picks[0]["frame_index"]), (picks[1]["track_id"], picks[1]["frame_index"])},
            {("car-turn-a", 4), ("ped-cross-b", 5)},
        )
        # Third click bisects one of the high-risk sub-windows rather than wasting budget on 98%-safe parked car
        self.assertNotEqual(picks[2]["track_id"], "car-parked")


if __name__ == "__main__":
    unittest.main()

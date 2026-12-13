"""Unit tests for WP4 independent 3D IoU >= 0.95 scorer, optimal matching, and CVAT protocol."""

from __future__ import annotations

import ast
import itertools
import math
from pathlib import Path
import random
import tempfile
import unittest

from tests import REPO_ROOT
from n1_02b.contract import quat_from_yaw, quat_mul, quat_rotate_vec
from n1_02b.equal_budget_and_cvat import (
    EqualBudgetRecorder,
    export_identical_prelabel_package,
    generate_latin_square_assignments,
    parse_and_validate_timing_logs,
    render_cvat_protocol_markdown,
)
from n1_02b.independent_scorer import (
    ALL_23_NUSCENES_CATEGORIES,
    InterpolationWindowInput,
    ScorerBox,
    box_3d_iou_auto,
    evaluate_anchor_conditioned_interpolation,
    evaluate_detection_and_tracking_tier,
    full_oriented_box_3d_iou,
    optimal_one_to_one_match,
    quat_from_rpy_deg,
    score_box_pair,
    upright_box_3d_iou,
    verify_roll_pitch_convention,
)
from n1_02b.metrics import box_3d_iou as legacy_box_3d_iou


def _make_box(
    *,
    scene_token: str = "sc-1",
    scene_name: str = "scene-test",
    frame_index: int = 0,
    track_id: str = "trk-1",
    native_category: str = "vehicle.car",
    center_xyz: tuple[float, float, float] = (0.0, 0.0, 0.0),
    size_wlh: tuple[float, float, float] = (2.0, 4.0, 1.5),
    rotation_wxyz: tuple[float, float, float, float] = (1.0, 0.0, 0.0, 0.0),
    granularity: str = "fine_confirmed",
    confirmed_anchor: bool = False,
    source_kind: str = "interpolated_draft",
    box_id: str = "",
) -> ScorerBox:
    return ScorerBox(
        scene_token=scene_token,
        scene_name=scene_name,
        frame_index=frame_index,
        sample_token=f"{scene_token}-f{frame_index:03d}",
        timestamp_us=1_700_000_000_000_000 + frame_index * 500_000,
        track_id=track_id,
        native_category=native_category,
        center_xyz=center_xyz,
        size_wlh=size_wlh,
        rotation_wxyz=rotation_wxyz,
        granularity=granularity,
        confirmed_anchor=confirmed_anchor,
        source_kind=source_kind,
        box_id=box_id,
    )


class TestWp4GeometryAndThresholds(unittest.TestCase):
    def test_exact_equality_095_and_just_below_unrounded(self) -> None:
        # Box A: 1 x 1 x 1 at origin; Box B strictly inside with l = 0.95 -> exact IoU = 0.95
        box_gt = _make_box(center_xyz=(0.0, 0.0, 0.0), size_wlh=(1.0, 1.0, 1.0))
        box_eq = _make_box(center_xyz=(0.0, 0.0, 0.0), size_wlh=(1.0, 0.95, 1.0))
        box_below = _make_box(center_xyz=(0.0, 0.0, 0.0), size_wlh=(1.0, 0.949999999, 1.0))
        box_above = _make_box(center_xyz=(0.0, 0.0, 0.0), size_wlh=(1.0, 0.950000001, 1.0))

        sc_eq = score_box_pair(box_eq, box_gt)
        self.assertEqual(sc_eq.iou_3d, 0.95)
        self.assertTrue(sc_eq.pass_iou_095_gte)
        self.assertFalse(sc_eq.pass_iou_095_gt)
        self.assertTrue(sc_eq.pass_c10_strict)
        self.assertTrue(sc_eq.pass_bev_070)

        sc_below = score_box_pair(box_below, box_gt)
        self.assertLess(sc_below.iou_3d, 0.95)
        self.assertAlmostEqual(sc_below.iou_3d, 0.949999999, places=12)
        self.assertFalse(sc_below.pass_iou_095_gte)
        self.assertFalse(sc_below.pass_iou_095_gt)
        self.assertTrue(sc_below.pass_c10_strict)

        sc_above = score_box_pair(box_above, box_gt)
        self.assertGreater(sc_above.iou_3d, 0.95)
        self.assertTrue(sc_above.pass_iou_095_gte)
        self.assertTrue(sc_above.pass_iou_095_gt)

        # Verify numerical stability at large nuScenes Global coordinates (~2000 m)
        box_gt_glob = _make_box(center_xyz=(1842.375, 2419.625, 1.25), size_wlh=(1.0, 1.0, 1.0))
        box_eq_glob = _make_box(center_xyz=(1842.375, 2419.625, 1.25), size_wlh=(1.0, 0.95, 1.0))
        sc_glob = score_box_pair(box_eq_glob, box_gt_glob)
        self.assertEqual(sc_glob.iou_3d, 0.95)
        self.assertTrue(sc_glob.pass_iou_095_gte)
        self.assertFalse(sc_glob.pass_iou_095_gt)

    def test_orientation_rotation_and_c10_strict_decoupling(self) -> None:
        gt = _make_box(size_wlh=(2.0, 4.0, 1.5), rotation_wxyz=quat_from_yaw(0.0))
        rot_90 = _make_box(size_wlh=(2.0, 4.0, 1.5), rotation_wxyz=quat_from_yaw(0.5 * math.pi))
        rot_180 = _make_box(size_wlh=(2.0, 4.0, 1.5), rotation_wxyz=quat_from_yaw(math.pi))
        rot_10 = _make_box(size_wlh=(2.0, 4.0, 1.5), rotation_wxyz=quat_from_yaw(math.radians(10.0)))
        rot_30 = _make_box(size_wlh=(2.0, 4.0, 1.5), rotation_wxyz=quat_from_yaw(math.radians(30.0)))

        # 90-degree rotated 2x4x1.5 box overlaps on 2x2x1.5 = 6; union = 12 + 12 - 6 = 18 -> 1/3
        self.assertAlmostEqual(upright_box_3d_iou(rot_90, gt), 1.0 / 3.0, places=12)
        self.assertAlmostEqual(full_oriented_box_3d_iou(rot_90, gt), 1.0 / 3.0, places=12)

        # 180-degree flip: geometric volume IoU == 1.0, but yaw_err == 180 deg -> fails C10 Strict!
        sc_180 = score_box_pair(rot_180, gt)
        self.assertAlmostEqual(sc_180.iou_3d, 1.0, places=12)
        self.assertAlmostEqual(sc_180.yaw_err_deg, 180.0, places=9)
        self.assertTrue(sc_180.pass_iou_095_gte)
        self.assertFalse(sc_180.pass_c10_strict)

        # Monotonic decrease with rotation angle for elongated box
        iou_10 = upright_box_3d_iou(rot_10, gt)
        iou_30 = upright_box_3d_iou(rot_30, gt)
        self.assertGreater(1.0, iou_10)
        self.assertGreater(iou_10, iou_30)
        self.assertGreater(iou_30, 1.0 / 3.0)

    def test_dimension_order_wlh_swap_sensitivity(self) -> None:
        # nuScenes [w, l, h]: length l along local +X, width w along local +Y
        car_wlh = _make_box(size_wlh=(1.92, 4.62, 1.72), rotation_wxyz=quat_from_yaw(0.0))
        car_lwh_swapped = _make_box(size_wlh=(4.62, 1.92, 1.72), rotation_wxyz=quat_from_yaw(0.0))
        expected = (1.92 * 1.92) / (2.0 * 1.92 * 4.62 - 1.92 * 1.92)
        self.assertAlmostEqual(upright_box_3d_iou(car_wlh, car_lwh_swapped), expected, places=12)
        self.assertAlmostEqual(full_oriented_box_3d_iou(car_wlh, car_lwh_swapped), expected, places=12)
        self.assertLess(expected, 0.30)

    def test_degenerate_zero_negative_nan_boxes_safe_zero(self) -> None:
        valid = ((0.0, 0.0, 0.0), (2.0, 4.0, 1.5), (1.0, 0.0, 0.0, 0.0))
        degenerates = [
            ((0.0, 0.0, 0.0), (0.0, 4.0, 1.5), (1.0, 0.0, 0.0, 0.0)),
            ((0.0, 0.0, 0.0), (2.0, 0.0, 1.5), (1.0, 0.0, 0.0, 0.0)),
            ((0.0, 0.0, 0.0), (2.0, 4.0, 0.0), (1.0, 0.0, 0.0, 0.0)),
            ((0.0, 0.0, 0.0), (-2.0, 4.0, 1.5), (1.0, 0.0, 0.0, 0.0)),
            ((float("nan"), 0.0, 0.0), (2.0, 4.0, 1.5), (1.0, 0.0, 0.0, 0.0)),
            ((0.0, float("inf"), 0.0), (2.0, 4.0, 1.5), (1.0, 0.0, 0.0, 0.0)),
            ((0.0, 0.0, 0.0), (2.0, 4.0, 1.5), (0.0, 0.0, 0.0, 0.0)),
        ]
        for deg in degenerates:
            self.assertEqual(upright_box_3d_iou(valid, deg), 0.0)
            self.assertEqual(upright_box_3d_iou(deg, valid), 0.0)
            self.assertEqual(full_oriented_box_3d_iou(valid, deg), 0.0)
            self.assertEqual(full_oriented_box_3d_iou(deg, valid), 0.0)
            iou_auto, tag = box_3d_iou_auto(valid, deg)
            self.assertEqual(iou_auto, 0.0)
            self.assertEqual(tag, "degenerate")

    def test_upright_vs_full_3d_and_legacy_reference_agreement_under_1e12(self) -> None:
        rng = random.Random(20261208)
        max_diff_full = 0.0
        max_diff_legacy = 0.0

        # Deterministic edge cases: identical, nested, coplanar face-touching, Z-touching, disjoint
        edge_pairs = [
            (
                ((0.0, 0.0, 0.5), (2.0, 4.0, 1.6), quat_from_yaw(0.37)),
                ((0.0, 0.0, 0.5), (2.0, 4.0, 1.6), quat_from_yaw(0.37)),
            ),
            (
                ((0.0, 0.0, 0.5), (4.0, 6.0, 3.0), quat_from_yaw(0.8)),
                ((0.2, -0.1, 0.5), (1.0, 2.0, 1.0), quat_from_yaw(0.8)),
            ),
            (
                ((0.0, 0.0, 0.0), (2.0, 2.0, 2.0), quat_from_yaw(0.0)),
                ((2.0, 0.0, 0.0), (2.0, 2.0, 2.0), quat_from_yaw(0.0)),
            ),
            (
                ((0.0, 0.0, 0.0), (2.0, 2.0, 2.0), quat_from_yaw(0.0)),
                ((0.0, 0.0, 2.0), (2.0, 2.0, 2.0), quat_from_yaw(0.0)),
            ),
            (
                ((0.0, 0.0, 0.0), (2.0, 4.0, 1.5), quat_from_yaw(0.0)),
                ((10.0, 10.0, 0.0), (2.0, 4.0, 1.5), quat_from_yaw(1.2)),
            ),
        ]

        random_pairs = []
        for _ in range(250):
            ca = (rng.uniform(-2.0, 2.0), rng.uniform(-2.0, 2.0), rng.uniform(-0.5, 0.5))
            sa = (rng.uniform(0.4, 3.5), rng.uniform(0.4, 6.0), rng.uniform(0.5, 3.0))
            qa = quat_from_yaw(rng.uniform(-math.pi, math.pi))
            cb = (
                ca[0] + rng.uniform(-2.5, 2.5),
                ca[1] + rng.uniform(-2.5, 2.5),
                ca[2] + rng.uniform(-1.0, 1.0),
            )
            sb = (rng.uniform(0.4, 3.5), rng.uniform(0.4, 6.0), rng.uniform(0.5, 3.0))
            qb = quat_from_yaw(rng.uniform(-math.pi, math.pi))
            random_pairs.append(((ca, sa, qa), (cb, sb, qb)))

        for a, b in edge_pairs + random_pairs:
            u = upright_box_3d_iou(a, b)
            f = full_oriented_box_3d_iou(a, b)
            leg = legacy_box_3d_iou(a[0], a[1], a[2], b[0], b[1], b[2])
            max_diff_full = max(max_diff_full, abs(u - f))
            max_diff_legacy = max(max_diff_legacy, abs(u - leg))

        self.assertLess(max_diff_full, 1e-12)
        self.assertLess(max_diff_legacy, 1e-12)

    def test_analytical_tilted_cuboid_full_3d_iou_and_routing(self) -> None:
        # 1. Identical arbitrary roll/pitch/yaw cuboid -> IoU == 1.0
        q_tilt = quat_from_rpy_deg(23.0, -17.0, 41.0)
        box_a = ((1.2, -3.4, 0.9), (1.8, 4.2, 1.6), q_tilt)
        self.assertAlmostEqual(full_oriented_box_3d_iou(box_a, box_a), 1.0, places=12)

        # 2. Nested half-scale tilted cuboid -> IoU == 1/8 = 0.125
        box_inner = ((1.2, -3.4, 0.9), (0.9, 2.1, 0.8), q_tilt)
        self.assertAlmostEqual(full_oriented_box_3d_iou(box_a, box_inner), 0.125, places=12)

        # 3. Shifted along its own tilted local +X axis by 0.25 * l -> intersection 0.75 V, IoU = 0.75/1.25 = 0.6
        shift_global = quat_rotate_vec(q_tilt, (0.25 * 4.2, 0.0, 0.0))
        box_shifted = (
            (1.2 + shift_global[0], -3.4 + shift_global[1], 0.9 + shift_global[2]),
            (1.8, 4.2, 1.6),
            q_tilt,
        )
        self.assertAlmostEqual(full_oriented_box_3d_iou(box_a, box_shifted), 0.6, places=12)

        # 4. Unit cube rotated 45 deg around X (roll=45 deg) vs unrotated unit cube:
        # Analytical 2D octagon area = 2*(sqrt(2) - 1), exact 3D IoU = 1 / sqrt(2)
        cube_0 = ((0.0, 0.0, 0.0), (1.0, 1.0, 1.0), (1.0, 0.0, 0.0, 0.0))
        cube_roll45 = ((0.0, 0.0, 0.0), (1.0, 1.0, 1.0), quat_from_rpy_deg(45.0, 0.0, 0.0))
        cube_pitch45 = ((0.0, 0.0, 0.0), (1.0, 1.0, 1.0), quat_from_rpy_deg(0.0, 45.0, 0.0))
        expected_45 = 1.0 / math.sqrt(2.0)
        self.assertAlmostEqual(full_oriented_box_3d_iou(cube_0, cube_roll45), expected_45, places=12)
        self.assertAlmostEqual(full_oriented_box_3d_iou(cube_0, cube_pitch45), expected_45, places=12)
        # Upright scorer ignores roll/pitch and wrongly returns 1.0, while box_3d_iou_auto routes to full 3D!
        self.assertAlmostEqual(upright_box_3d_iou(cube_0, cube_roll45), 1.0, places=12)
        iou_auto, routed = box_3d_iou_auto(cube_0, cube_roll45)
        self.assertEqual(routed, "full_oriented_box_3d_iou")
        self.assertAlmostEqual(iou_auto, expected_45, places=12)

        # 5. Symmetry and rigid-transform invariance on doubly-tilted boxes
        q1 = quat_from_rpy_deg(19.0, -12.0, 33.0)
        q2 = quat_from_rpy_deg(-27.0, 31.0, -54.0)
        b1 = ((0.1, -0.2, 0.05), (1.5, 3.2, 1.4), q1)
        b2 = ((0.35, 0.15, -0.1), (1.7, 2.8, 1.6), q2)
        iou_12 = full_oriented_box_3d_iou(b1, b2)
        iou_21 = full_oriented_box_3d_iou(b2, b1)
        self.assertGreater(iou_12, 0.1)
        self.assertAlmostEqual(iou_12, iou_21, places=12)

        q_rig = quat_from_rpy_deg(63.0, -42.0, 117.0)
        t_rig = (150.5, -240.25, 19.75)

        def _transform(box):
            rc = quat_rotate_vec(q_rig, box[0])
            return (
                (rc[0] + t_rig[0], rc[1] + t_rig[1], rc[2] + t_rig[2]),
                box[1],
                quat_mul(q_rig, box[2]),
            )

        self.assertAlmostEqual(full_oriented_box_3d_iou(_transform(b1), _transform(b2)), iou_12, places=12)

        # 6. verify_roll_pitch_convention audit
        audit_upright = verify_roll_pitch_convention([cube_0])
        self.assertEqual(audit_upright["nonzero_count"], 0)
        self.assertTrue(audit_upright["upright_scorer_valid"])
        self.assertEqual(audit_upright["routed_scorer"], "upright_box_3d_iou")

        audit_tilted = verify_roll_pitch_convention([cube_0, cube_roll45])
        self.assertEqual(audit_tilted["nonzero_count"], 1)
        self.assertFalse(audit_tilted["upright_scorer_valid"])
        self.assertEqual(audit_tilted["routed_scorer"], "full_oriented_box_3d_iou")
        self.assertAlmostEqual(audit_tilted["max_abs_roll_deg"], 45.0, places=9)


class TestWp4OptimalMatchingAndLifecycle(unittest.TestCase):
    def test_optimal_1to1_matching_beats_greedy_edge_case(self) -> None:
        # Construct 2 GTs and 2 preds where greedy fails:
        # g0 at x=0.00 (size 10x10x10), g1 at x=0.20 (size 10x10x10)
        # p0 at x=0.00 -> IoU(p0, g0) = 1.00, IoU(p0, g1) = 9.8/10.2 = 0.96078 >= 0.95
        # p1 at x=-0.20 -> IoU(p1, g0) = 9.8/10.2 = 0.96078 >= 0.95, IoU(p1, g1) = 9.6/10.4 = 0.92308 < 0.95
        # Greedy picks (p0, g0) @ 1.00 and leaves p1 and g1 unmatched -> 1 match!
        # Optimal 1-to-1 MUST pick {(p0, g1), (p1, g0)} -> 2 matches!
        g0 = _make_box(track_id="g0", center_xyz=(0.0, 0.0, 0.0), size_wlh=(10.0, 10.0, 10.0))
        g1 = _make_box(track_id="g1", center_xyz=(0.2, 0.0, 0.0), size_wlh=(10.0, 10.0, 10.0))
        p0 = _make_box(track_id="p0", center_xyz=(0.0, 0.0, 0.0), size_wlh=(10.0, 10.0, 10.0))
        p1 = _make_box(track_id="p1", center_xyz=(-0.2, 0.0, 0.0), size_wlh=(10.0, 10.0, 10.0))

        self.assertGreaterEqual(upright_box_3d_iou(p0, g1), 0.95)
        self.assertGreaterEqual(upright_box_3d_iou(p1, g0), 0.95)
        self.assertLess(upright_box_3d_iou(p1, g1), 0.95)

        res = optimal_one_to_one_match([p0, p1], [g0, g1], iou_threshold=0.95)
        self.assertEqual(len(res.matches), 2)
        pairs = {(m.pred_track_id, m.gt_track_id) for m in res.matches}
        self.assertEqual(pairs, {("p0", "g1"), ("p1", "g0")})
        self.assertEqual(res.unmatched_pred_indices, ())
        self.assertEqual(res.unmatched_gt_indices, ())

    def test_optimal_1to1_matches_brute_force_on_random_graphs(self) -> None:
        rng = random.Random(42)
        for trial in range(30):
            n_p = 4
            n_g = 4
            preds = [
                _make_box(
                    track_id=f"p{i}",
                    center_xyz=(rng.uniform(-0.25, 0.25), rng.uniform(-0.25, 0.25), 0.0),
                    size_wlh=(10.0, 10.0, 10.0),
                )
                for i in range(n_p)
            ]
            gts = [
                _make_box(
                    track_id=f"g{j}",
                    center_xyz=(rng.uniform(-0.25, 0.25), rng.uniform(-0.25, 0.25), 0.0),
                    size_wlh=(10.0, 10.0, 10.0),
                )
                for j in range(n_g)
            ]
            mat = [[upright_box_3d_iou(p, g) for g in gts] for p in preds]
            # Brute force max (cardinality, sum_iou)
            best_card = -1
            best_sum = -1.0
            for perm in itertools.permutations(range(n_g), n_p):
                card = 0
                s_iou = 0.0
                for i, j in enumerate(perm):
                    if mat[i][j] >= 0.95:
                        card += 1
                        s_iou += mat[i][j]
                if (card > best_card) or (card == best_card and s_iou > best_sum + 1e-12):
                    best_card = card
                    best_sum = s_iou

            res = optimal_one_to_one_match(preds, gts, iou_threshold=0.95)
            got_card = len(res.matches)
            got_sum = sum(m.score.iou_3d for m in res.matches)
            self.assertEqual(got_card, best_card, f"trial {trial}")
            self.assertAlmostEqual(got_sum, best_sum, places=12, msg=f"trial {trial}")

    def test_error_accounting_coarse_parent_wrong_class_duplicate_and_lifecycle(self) -> None:
        # Build a 5-frame scene (F0..F4) with crafted errors:
        # - gt-car-1 (vehicle.car): F0..F4
        #   - F0: missed (birth error! birth_delay = 1)
        #   - F1: matched by pred-car-A (TP@0.95) + duplicate pred-car-dup (duplicate!)
        #   - F2: missed (fragmentation = 1 because matched at F1 and F3!)
        #   - F3: matched by pred-car-B (ID switch = 1: pred-car-A -> pred-car-B!)
        #   - F4: missed (exit error! exit_early = 1)
        # - gt-truck-1 (vehicle.truck): F1 -> overlapped by pred-wrong-cls labeled vehicle.car (wrong_class!)
        # - gt-ped-1 (human.pedestrian.adult): F1 -> overlapped by coarse "pedestrian" box (coarse_parent_match, NOT exact fine TP!)
        # - gt-bus-1 (vehicle.bus.rigid): F1 -> overlapped by coarse "bus" box (coarse_parent_match, NOT exact fine TP!)
        # - gt-moto-1 (vehicle.motorcycle): F1 -> 0 motorcycle preds (unsupported class!)
        gts: list[ScorerBox] = []
        subs: list[ScorerBox] = []

        for f in range(5):
            gts.append(_make_box(frame_index=f, track_id="gt-car-1", native_category="vehicle.car", center_xyz=(10.0 + f, 0.0, 0.8)))

        # F1: TP + duplicate (using detector_coarse granularity on unambiguous 1-to-1 vehicle.car!)
        subs.append(_make_box(frame_index=1, track_id="pred-car-A", native_category="vehicle.car", granularity="detector_coarse", center_xyz=(11.0, 0.0, 0.8)))
        subs.append(_make_box(frame_index=1, track_id="pred-car-dup", native_category="vehicle.car", granularity="detector_coarse", center_xyz=(11.01, 0.0, 0.8)))
        # F3: ID switch to pred-car-B
        subs.append(_make_box(frame_index=3, track_id="pred-car-B", native_category="vehicle.car", center_xyz=(13.0, 0.0, 0.8)))

        # F1: wrong class (submitted as vehicle.car on top of vehicle.truck)
        gts.append(_make_box(frame_index=1, track_id="gt-truck-1", native_category="vehicle.truck", center_xyz=(30.0, 5.0, 1.4), size_wlh=(2.5, 7.0, 2.8)))
        subs.append(_make_box(frame_index=1, track_id="pred-wrong-cls", native_category="vehicle.car", center_xyz=(30.0, 5.0, 1.4), size_wlh=(2.5, 7.0, 2.8)))

        # F1: coarse parent matches ("pedestrian" on human.pedestrian.adult, "bus" on vehicle.bus.rigid)
        gts.append(_make_box(frame_index=1, track_id="gt-ped-1", native_category="human.pedestrian.adult", center_xyz=(20.0, -5.0, 0.9), size_wlh=(0.7, 0.7, 1.75)))
        subs.append(_make_box(frame_index=1, track_id="pred-coarse-ped", native_category="pedestrian", granularity="detector_coarse", center_xyz=(20.0, -5.0, 0.9), size_wlh=(0.7, 0.7, 1.75)))

        gts.append(_make_box(frame_index=1, track_id="gt-bus-1", native_category="vehicle.bus.rigid", center_xyz=(45.0, -10.0, 1.6), size_wlh=(2.9, 11.0, 3.2)))
        subs.append(_make_box(frame_index=1, track_id="pred-coarse-bus", native_category="bus", granularity="detector_coarse", center_xyz=(45.0, -10.0, 1.6), size_wlh=(2.9, 11.0, 3.2)))

        # F1: unsupported motorcycle GT
        gts.append(_make_box(frame_index=1, track_id="gt-moto-1", native_category="vehicle.motorcycle", center_xyz=(-15.0, 3.0, 0.75), size_wlh=(0.8, 2.1, 1.5)))

        res = evaluate_detection_and_tracking_tier(
            subs,
            gts,
            tier="accepted_automatic_output",
            split_name="mini_val",
            bootstrap_resamples=50,
        )

        # All 23 native categories present
        self.assertTrue(set(ALL_23_NUSCENES_CATEGORIES).issubset(set(res["per_class"].keys())))

        agg = res["aggregate"]
        # Exact fine-class TPs = 2 (gt-car-1 at F1 & F3); coarse pedestrian & bus MUST NOT be fine TPs!
        self.assertEqual(agg["unique_class_matched_gt_at_095"], 2)
        self.assertEqual(agg["eligible_gt"], 9)
        self.assertEqual(agg["all_submitted_boxes"], 6)
        self.assertAlmostEqual(agg["recall_at_095"], 2.0 / 9.0, places=12)
        self.assertAlmostEqual(agg["precision_at_095"], 2.0 / 6.0, places=12)

        self.assertEqual(agg["duplicates_at_095"], 1)
        self.assertEqual(agg["wrong_class_at_095"], 1)
        self.assertEqual(agg["coarse_parent_matches"]["submitted_coarse_boxes"], 2)
        self.assertEqual(agg["coarse_parent_matches"]["matches_at_095"], 2)
        self.assertEqual(res["per_class"]["human.pedestrian.adult"]["unique_class_matched_gt_at_095"], 0)
        self.assertEqual(res["per_class"]["vehicle.bus.rigid"]["unique_class_matched_gt_at_095"], 0)

        # Unsupported & zero-support flags
        self.assertIn("vehicle.motorcycle", agg["unsupported_classes"])
        self.assertIn("animal", agg["zero_support_classes"])
        self.assertTrue(res["per_class"]["animal"]["zero_support"])
        self.assertTrue(res["per_class"]["vehicle.car"]["rare_support"])

        # Lifecycle counts for vehicle.car
        car_lc = res["per_class"]["vehicle.car"]["lifecycle_at_095"]
        self.assertEqual(car_lc["id_switches"], 1)
        self.assertEqual(car_lc["fragmentation"], 1)
        self.assertEqual(car_lc["birth_errors"], 1)
        self.assertEqual(car_lc["exit_errors"], 1)
        self.assertEqual(car_lc["max_birth_delay_frames"], 1)
        self.assertEqual(car_lc["max_exit_early_frames"], 1)


class TestWp4AnchorExclusionAndCvatProtocol(unittest.TestCase):
    def test_manual_anchors_strictly_excluded_from_interior_interpolation_scores(self) -> None:
        # Window F0..F4: anchors at F0 and F4 have perfect IoU=1.0;
        # interior F1 passes (>=0.95), F2 fails (<0.95), F3 fails (<0.95).
        # Even if caller passes F0 and F4 inside pred_boxes & gt_boxes, interior score MUST be 1/3 (NOT 3/5)!
        gts = [
            _make_box(frame_index=f, track_id="trk-1", center_xyz=(float(f), 0.0, 0.0), size_wlh=(1.0, 1.0, 1.0))
            for f in range(5)
        ]
        preds = [
            _make_box(frame_index=0, track_id="trk-1", center_xyz=(0.0, 0.0, 0.0), size_wlh=(1.0, 1.0, 1.0), confirmed_anchor=True, source_kind="confirmed_anchor"),
            _make_box(frame_index=1, track_id="trk-1", center_xyz=(1.0, 0.0, 0.0), size_wlh=(1.0, 0.95, 1.0)),  # exact 0.95 -> PASS >=0.95, FAIL >0.95
            _make_box(frame_index=2, track_id="trk-1", center_xyz=(2.5, 0.0, 0.0), size_wlh=(1.0, 1.0, 1.0)),   # shifted -> FAIL
            _make_box(frame_index=3, track_id="trk-1", center_xyz=(3.5, 0.0, 0.0), size_wlh=(1.0, 1.0, 1.0)),   # shifted -> FAIL
            _make_box(frame_index=4, track_id="trk-1", center_xyz=(4.0, 0.0, 0.0), size_wlh=(1.0, 1.0, 1.0), confirmed_anchor=True, source_kind="confirmed_anchor"),
        ]
        win1 = InterpolationWindowInput(
            scene_token="sc-1",
            scene_name="scene-0103",
            track_id="trk-1",
            native_category="vehicle.car",
            left_anchor_frame=0,
            right_anchor_frame=4,
            anchor_frame_indices=(0, 4),
            gap_s=2.0,
            pred_boxes=tuple(preds),
            gt_boxes=tuple(gts),
            method_requested="auto",
            method_used="auto",
        )
        # Second window where ALL 2 interior frames pass (>0.95)
        gts2 = [
            _make_box(scene_token="sc-2", scene_name="scene-0916", frame_index=f, track_id="trk-2", center_xyz=(float(f), 0.0, 0.0), size_wlh=(1.0, 1.0, 1.0))
            for f in (1, 2)
        ]
        preds2 = [
            _make_box(scene_token="sc-2", scene_name="scene-0916", frame_index=f, track_id="trk-2", center_xyz=(float(f), 0.0, 0.0), size_wlh=(1.0, 0.98, 1.0))
            for f in (1, 2)
        ]
        win2 = InterpolationWindowInput(
            scene_token="sc-2",
            scene_name="scene-0916",
            track_id="trk-2",
            native_category="vehicle.car",
            left_anchor_frame=0,
            right_anchor_frame=3,
            anchor_frame_indices=(0, 3),
            gap_s=1.5,
            pred_boxes=tuple(preds2),
            gt_boxes=tuple(gts2),
        )

        # Strict mode rejects anchor inputs immediately
        with self.assertRaises(ValueError):
            evaluate_anchor_conditioned_interpolation(
                [win1], split_name="mini_val", predictor_name="auto_hermite", strict_reject_anchor_inputs=True
            )

        res = evaluate_anchor_conditioned_interpolation(
            [win1, win2],
            split_name="mini_val",
            predictor_name="auto_hermite",
            bootstrap_seed=20261208,
            bootstrap_resamples=200,
        )
        self.assertTrue(res["manual_anchors_strictly_excluded"])
        self.assertEqual(res["excluded_manual_anchor_pred_boxes"], 2)
        self.assertEqual(res["excluded_manual_anchor_gt_boxes"], 2)

        ov = res["overall"]
        self.assertEqual(ov["sample_sizes"]["n_boxes"], 5)  # 3 interior from win1 + 2 from win2
        self.assertEqual(ov["sample_sizes"]["n_windows"], 2)
        self.assertEqual(ov["sample_sizes"]["n_tracks"], 2)
        self.assertEqual(ov["sample_sizes"]["n_scenes"], 2)
        # Primary IoU >= 0.95: win1 has 1/3 (F1 == 0.95 exact), win2 has 2/2 -> 3/5 per-box, 1/2 window all-pass
        self.assertEqual(ov["per_box"]["pass_iou_095_gte_count"], 3)
        self.assertAlmostEqual(ov["per_box"]["pass_iou_095_gte_rate"], 3.0 / 5.0, places=12)
        self.assertAlmostEqual(ov["all_interior_frames_pass"]["pass_iou_095_gte_rate"], 0.5, places=12)
        # Historical IoU > 0.95: win1 F1 == 0.95 FAILS strict > 0.95 -> 2/5 per-box!
        self.assertEqual(ov["per_box"]["pass_iou_095_gt_count"], 2)
        self.assertAlmostEqual(ov["per_box"]["pass_iou_095_gt_rate"], 2.0 / 5.0, places=12)
        self.assertTrue(ov["small_cluster_warning"])
        self.assertTrue(ov["rare_support"])
        self.assertEqual(res["disclosure"]["exposure_classification"], "retrospective_historical_confirmation_only")

    def test_equal_budget_and_cvat_protocol_guards(self) -> None:
        rec = EqualBudgetRecorder()
        rec.record_run(
            workflow_name="auto_hermite",
            split_name="mini_val",
            scene_names=("scene-0103", "scene-0916"),
            anchors_per_track_counts=(4, 4, 4),
            corrections=0,
            accepted_drafts=30,
            whole_scene_recall_at_095=0.80,
            whole_scene_precision_at_095=0.85,
            interior_only_recall_at_095=0.72,
            gaps_s=(2.0, 2.0, 4.0),
            unit_latencies_ms=(0.05, 0.06, 0.07),
        )
        rec.record_run(
            workflow_name="c09_2a",
            split_name="mini_val",
            scene_names=("scene-0103", "scene-0916"),
            anchors_per_track_counts=(4, 4, 4),
            corrections=0,
            accepted_drafts=30,
            whole_scene_recall_at_095=0.82,
            whole_scene_precision_at_095=0.87,
            interior_only_recall_at_095=0.75,
            gaps_s=(2.0, 2.0, 4.0),
            unit_latencies_ms=(0.45, 0.50, 0.52),
        )
        summary = rec.summarize()
        self.assertTrue(summary["budget_matched_all_splits"])
        self.assertFalse(summary["is_measured_human_time"])
        self.assertFalse(summary["human_superiority_claim_allowed"])

        # Counterbalanced Latin-square assignment check
        plan = generate_latin_square_assignments(
            operators=("op_01", "op_02", "op_03", "op_04"),
            scenes=("scene-0103", "scene-0916"),
        )
        self.assertTrue(plan["balanced_order"])
        self.assertTrue(plan["balanced_scenes"])
        self.assertEqual(len(plan["sessions"]), 8)

        # Identical prelabel package generator
        with tempfile.TemporaryDirectory() as tmpdir:
            pkg = export_identical_prelabel_package(
                scene_name="scene-0103",
                scene_token="sc-0103",
                frames=[{"frame_index": 0, "sample_token": "s0", "timestamp_us": 1000}],
                boxes=[
                    {
                        "frame_index": 0,
                        "sample_token": "s0",
                        "timestamp_us": 1000,
                        "track_id": "trk-1",
                        "native_category": "vehicle.car",
                        "center_xyz": [1.0, 2.0, 0.8],
                        "size_wlh": [1.9, 4.5, 1.6],
                        "rotation_wxyz": [1.0, 0.0, 0.0, 0.0],
                        "score": 0.91,
                    }
                ],
                out_dir=tmpdir,
                model_id="centerpoint-test",
            )
            self.assertTrue(pkg["identical_box_set_verified"])
            self.assertTrue(Path(pkg["studio_prelabel_path"]).is_file())
            self.assertTrue(Path(pkg["cvat_prelabel_path"]).is_file())

            # Scripted-only timing log MUST block superiority claim
            scripted_eval = parse_and_validate_timing_logs(
                [
                    {
                        "operator_id": "scripted_bot",
                        "scene_name": "scene-0103",
                        "tool": "studio_3d",
                        "round_index": 1,
                        "active_wall_time_s": 0.5,
                        "manual_anchors": 10,
                        "corrections": 0,
                        "accepted_drafts": 30,
                        "prelabel_sha256": pkg["canonical_box_sha256"],
                        "is_measured_human_time": False,
                    }
                ]
            )
            self.assertFalse(scripted_eval["is_measured_human_time"])
            self.assertFalse(scripted_eval["human_superiority_claim_allowed"])
            self.assertEqual(scripted_eval["claim_status"], "SCRIPTED_ONLY_NO_HUMAN_CLAIM")

            md = render_cvat_protocol_markdown(
                assignment_plan=plan,
                prelabel_packages=[pkg],
                timing_validation=scripted_eval,
                equal_budget_summary=summary,
                hardware_spec=summary["hardware_spec"],
            )
            self.assertIn("is_measured_human_time: false", md)

    def test_wp4_modules_strictly_pure_stdlib_ast(self) -> None:
        forbidden = {"numpy", "scipy", "sklearn", "torch", "mmdet3d", "pandas"}
        root = REPO_ROOT / "backend" / "n1_02b"
        for fname in ("independent_scorer.py", "equal_budget_and_cvat.py"):
            tree = ast.parse((root / fname).read_text(encoding="utf-8"), filename=fname)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        self.assertNotIn(top, forbidden, f"{fname} imports forbidden {top}")
                elif isinstance(node, ast.ImportFrom) and node.module:
                    top = node.module.split(".")[0]
                    self.assertNotIn(top, forbidden, f"{fname} imports forbidden {top}")


if __name__ == "__main__":
    unittest.main()

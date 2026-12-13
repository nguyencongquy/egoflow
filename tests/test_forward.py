"""Unit tests for n1_02b.forward (Global Hold and Constant Velocity XY)."""

from __future__ import annotations

import math
import unittest

from n1_02b.contract import AnchorBox, InvalidSegmentError, ProposalBox, TargetQuery
from n1_02b.forward import extrapolate_cv, extrapolate_hold, predict_forward


def _make_anchor(
    frame_index: int,
    timestamp_us: int,
    center_xyz: tuple[float, float, float],
    *,
    scene_token: str = "scene-001",
    track_id: str = "car-017",
    size_wlh: tuple[float, float, float] = (1.9, 4.5, 1.5),
    rotation_wxyz: tuple[float, float, float, float] = (1.0, 0.0, 0.0, 0.0),
    confirmed: bool = True,
) -> AnchorBox:
    return AnchorBox(
        scene_token=scene_token,
        frame_index=frame_index,
        sample_token=f"sample-{frame_index}",
        timestamp_us=timestamp_us,
        track_id=track_id,
        center_xyz=center_xyz,
        size_wlh=size_wlh,
        rotation_wxyz=rotation_wxyz,
        confirmed=confirmed,
    )


def _make_target(
    frame_index: int,
    timestamp_us: int,
    *,
    scene_token: str = "scene-001",
    track_id: str = "car-017",
) -> TargetQuery:
    return TargetQuery(
        scene_token=scene_token,
        frame_index=frame_index,
        sample_token=f"sample-{frame_index}",
        timestamp_us=timestamp_us,
        track_id=track_id,
    )


class TestForwardExtrapolation(unittest.TestCase):
    def test_uniform_forward_cv_and_hold(self) -> None:
        f0 = _make_anchor(0, 0, (20.0, 0.0, 0.8))
        f4 = _make_anchor(4, 2_000_000, (28.0, 0.0, 0.8))
        f5 = _make_target(5, 2_500_000)
        f6 = _make_target(6, 3_000_000)

        cv_props = extrapolate_cv([f0, f4], [f5, f6], cutoff_timestamp_us=2_000_000)
        self.assertEqual(len(cv_props), 2)
        self.assertAlmostEqual(cv_props[0].center_xyz[0], 30.0, places=9)
        self.assertAlmostEqual(cv_props[0].center_xyz[1], 0.0, places=9)
        self.assertAlmostEqual(cv_props[0].horizon_s or 0.0, 0.5, places=9)
        self.assertAlmostEqual(cv_props[1].center_xyz[0], 32.0, places=9)
        self.assertAlmostEqual(cv_props[1].center_xyz[1], 0.0, places=9)
        self.assertAlmostEqual(cv_props[1].horizon_s or 0.0, 1.0, places=9)
        self.assertEqual(cv_props[0].branch, "forward")
        self.assertEqual(cv_props[0].method_requested, "cv")
        self.assertEqual(cv_props[0].method_used, "cv")
        self.assertIsNone(cv_props[0].fallback_reason)
        self.assertFalse(cv_props[0].needs_review)
        self.assertEqual(cv_props[0].anchor_sample_tokens, ("sample-0", "sample-4"))
        self.assertEqual(cv_props[0].anchor_frame_indices, (0, 4))
        self.assertAlmostEqual(cv_props[0].anchor_gap_s or 0.0, 2.0, places=9)

        hold_props = extrapolate_hold(f4, [f5, f6], cutoff_timestamp_us=2_000_000)
        self.assertEqual(len(hold_props), 2)
        for prop, exp_h in zip(hold_props, (0.5, 1.0)):
            self.assertAlmostEqual(prop.center_xyz[0], 28.0, places=9)
            self.assertAlmostEqual(prop.center_xyz[1], 0.0, places=9)
            self.assertAlmostEqual(prop.horizon_s or 0.0, exp_h, places=9)
            self.assertEqual(prop.method_requested, "hold")
            self.assertEqual(prop.method_used, "hold")
            self.assertIsNone(prop.fallback_reason)
            self.assertEqual(prop.anchor_sample_tokens, ("sample-4",))
            self.assertEqual(prop.anchor_frame_indices, (4,))
            self.assertIsNone(prop.anchor_gap_s)

    def test_irregular_cadence_timestamps(self) -> None:
        f0 = _make_anchor(0, 0, (20.0, 0.0, 0.5))
        f4 = _make_anchor(4, 2_000_000, (28.0, 0.0, 0.5))
        t_a = _make_target(5, 2_480_000)
        t_b = _make_target(6, 3_040_000)

        props = predict_forward([f0, f4], [t_a, t_b], method="cv")
        self.assertAlmostEqual(props[0].center_xyz[0], 29.92, places=9)
        self.assertAlmostEqual(props[0].center_xyz[1], 0.0, places=9)
        self.assertAlmostEqual(props[0].horizon_s or 0.0, 0.48, places=9)
        self.assertAlmostEqual(props[1].center_xyz[0], 32.16, places=9)
        self.assertAlmostEqual(props[1].center_xyz[1], 0.0, places=9)
        self.assertAlmostEqual(props[1].horizon_s or 0.0, 1.04, places=9)

    def test_preserves_latest_z_size_and_normalized_rotation(self) -> None:
        f0 = _make_anchor(
            0,
            0,
            (10.0, 2.0, 0.4),
            size_wlh=(1.8, 4.2, 1.4),
            rotation_wxyz=(1.0, 0.0, 0.0, 0.0),
        )
        # Unnormalized quaternion (2.0, 0.0, 0.0, 2.0) -> 90 deg yaw normalized
        f4 = _make_anchor(
            4,
            2_000_000,
            (10.0, 6.0, 1.1),
            size_wlh=(2.0, 4.8, 1.6),
            rotation_wxyz=(2.0, 0.0, 0.0, 2.0),
        )
        f5 = _make_target(5, 2_500_000)

        props = predict_forward([f0, f4], [f5], method="cv")
        self.assertAlmostEqual(props[0].center_xyz[0], 10.0, places=9)
        self.assertAlmostEqual(props[0].center_xyz[1], 7.0, places=9)
        self.assertAlmostEqual(props[0].center_xyz[2], 1.1, places=9)
        self.assertEqual(props[0].size_wlh, (2.0, 4.8, 1.6))
        inv_sqrt2 = 1.0 / math.sqrt(2.0)
        self.assertAlmostEqual(props[0].rotation_wxyz[0], inv_sqrt2, places=9)
        self.assertAlmostEqual(props[0].rotation_wxyz[3], inv_sqrt2, places=9)

    def test_multi_anchor_history_uses_nearest_confirmed_pair(self) -> None:
        # F0 -> F4 has vx = 2 m/s, F4 -> F8 has vx = 6 m/s
        f0 = _make_anchor(0, 0, (0.0, 0.0, 0.0))
        f4 = _make_anchor(4, 2_000_000, (4.0, 0.0, 0.0))
        f8 = _make_anchor(8, 4_000_000, (16.0, 0.0, 0.0))
        f9 = _make_target(9, 4_500_000)

        props = predict_forward([f0, f4, f8], [f9], method="cv")
        # Uses (F4, F8): vx = (16 - 4) / 2 = 6 m/s -> 16 + 6 * 0.5 = 19.0
        self.assertAlmostEqual(props[0].center_xyz[0], 19.0, places=9)
        self.assertEqual(props[0].anchor_sample_tokens, ("sample-4", "sample-8"))
        self.assertEqual(props[0].anchor_frame_indices, (4, 8))

    def test_single_anchor_fallback_to_hold(self) -> None:
        f0 = _make_anchor(0, 1_000_000, (12.0, -3.0, 0.7))
        f1 = _make_target(1, 1_500_000)

        props = predict_forward([f0], [f1], method="cv")
        self.assertEqual(len(props), 1)
        self.assertEqual(props[0].center_xyz, (12.0, -3.0, 0.7))
        self.assertEqual(props[0].method_requested, "cv")
        self.assertEqual(props[0].method_used, "hold")
        self.assertEqual(props[0].fallback_reason, "insufficient_history")
        self.assertTrue(props[0].needs_review)
        self.assertEqual(props[0].anchor_sample_tokens, ("sample-0",))
        self.assertEqual(props[0].anchor_frame_indices, (0,))
        self.assertIsNone(props[0].anchor_gap_s)
        self.assertAlmostEqual(props[0].horizon_s or 0.0, 0.5, places=9)

    def test_tiny_anchor_dt_fallback_to_hold(self) -> None:
        f0 = _make_anchor(0, 1_000_000, (10.0, 0.0, 0.0))
        f1 = _make_anchor(1, 1_000_500, (10.5, 0.0, 0.0))  # 0.5 ms < 1 ms
        f2 = _make_target(2, 1_500_000)

        props = predict_forward([f0, f1], [f2], method="cv")
        self.assertEqual(props[0].center_xyz, (10.5, 0.0, 0.0))
        self.assertEqual(props[0].method_requested, "cv")
        self.assertEqual(props[0].method_used, "hold")
        self.assertEqual(props[0].fallback_reason, "tiny_anchor_dt")
        self.assertTrue(props[0].needs_review)

    def test_validation_rejections(self) -> None:
        f0 = _make_anchor(0, 0, (0.0, 0.0, 0.0))
        f4 = _make_anchor(4, 2_000_000, (4.0, 0.0, 0.0))
        f5 = _make_target(5, 2_500_000)

        # Unconfirmed anchor
        f4_draft = _make_anchor(4, 2_000_000, (4.0, 0.0, 0.0), confirmed=False)
        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_forward([f0, f4_draft], [f5])
        self.assertEqual(ctx.exception.reason, "unconfirmed_anchor")

        # Anchor after cutoff
        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_forward([f0, f4], [f5], cutoff_timestamp_us=1_500_000)
        self.assertEqual(ctx.exception.reason, "anchor_after_cutoff")

        # Mismatched scene
        f4_other_scene = _make_anchor(4, 2_000_000, (4.0, 0.0, 0.0), scene_token="scene-999")
        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_forward([f0, f4_other_scene], [f5])
        self.assertEqual(ctx.exception.reason, "mismatched_scene")

        f5_other_scene = _make_target(5, 2_500_000, scene_token="scene-999")
        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_forward([f0, f4], [f5_other_scene])
        self.assertEqual(ctx.exception.reason, "mismatched_scene")

        # Mismatched track_id
        f4_other_track = _make_anchor(4, 2_000_000, (4.0, 0.0, 0.0), track_id="car-999")
        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_forward([f0, f4_other_track], [f5])
        self.assertEqual(ctx.exception.reason, "mismatched_track_id")

        f5_other_track = _make_target(5, 2_500_000, track_id="car-999")
        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_forward([f0, f4], [f5_other_track])
        self.assertEqual(ctx.exception.reason, "mismatched_track_id")

        # Duplicate timestamp
        f4_dup = _make_anchor(4, 0, (4.0, 0.0, 0.0))
        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_forward([f0, f4_dup], [f5])
        self.assertEqual(ctx.exception.reason, "duplicate_anchor_timestamp")

        # Unsorted timestamps
        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_forward([f4, f0], [f5])
        self.assertEqual(ctx.exception.reason, "unsorted_anchor_timestamps")

        # Target at or before last anchor
        f_at_last = _make_target(4, 2_000_000)
        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_forward([f0, f4], [f_at_last])
        self.assertEqual(ctx.exception.reason, "target_not_after_last_anchor")

        f_before_last = _make_target(3, 1_500_000)
        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_forward([f0, f4], [f_before_last])
        self.assertEqual(ctx.exception.reason, "target_not_after_last_anchor")

        # Target at or before cutoff even when strictly after last anchor
        f_at_cutoff = _make_target(5, 2_500_000)
        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_forward([f0, f4], [f_at_cutoff], cutoff_timestamp_us=2_500_000)
        self.assertEqual(ctx.exception.reason, "target_not_after_cutoff")

        # Interpolated ProposalBox cannot be passed as an anchor observation
        interp_prop = ProposalBox(
            scene_token="scene-001",
            frame_index=2,
            sample_token="sample-2",
            timestamp_us=1_000_000,
            track_id="car-017",
            center_xyz=(2.0, 0.0, 0.0),
            size_wlh=(1.9, 4.5, 1.5),
            rotation_wxyz=(1.0, 0.0, 0.0, 0.0),
            branch="interpolation",
            method_requested="hermite",
            method_used="hermite",
            fallback_reason=None,
            anchor_sample_tokens=("sample-0", "sample-4"),
            anchor_frame_indices=(0, 4),
            approved=True,
        )
        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_forward([f0, interp_prop], [f5])  # type: ignore[list-item]
        self.assertEqual(ctx.exception.reason, "proposal_not_confirmed_anchor")

        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_forward(["not-an-anchor"], [f5])  # type: ignore[list-item]
        self.assertEqual(ctx.exception.reason, "invalid_anchor_type")

        # NaN / Inf coordinates, invalid sizes, invalid quaternions, invalid timestamps
        f4_nan = _make_anchor(4, 2_000_000, (math.nan, 0.0, 0.0))
        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_forward([f0, f4_nan], [f5])
        self.assertEqual(ctx.exception.reason, "non_finite_coordinate")

        f4_inf = _make_anchor(4, 2_000_000, (4.0, math.inf, 0.0))
        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_forward([f0, f4_inf], [f5])
        self.assertEqual(ctx.exception.reason, "non_finite_coordinate")

        f4_bad_size = _make_anchor(4, 2_000_000, (4.0, 0.0, 0.0), size_wlh=(1.9, 0.0, 1.5))
        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_forward([f0, f4_bad_size], [f5])
        self.assertEqual(ctx.exception.reason, "non_positive_size")

        f4_zero_q = _make_anchor(4, 2_000_000, (4.0, 0.0, 0.0), rotation_wxyz=(0.0, 0.0, 0.0, 0.0))
        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_forward([f0, f4_zero_q], [f5])
        self.assertEqual(ctx.exception.reason, "zero_norm_quaternion")

        f4_bool_ts = _make_anchor(4, True, (4.0, 0.0, 0.0))  # type: ignore[arg-type]
        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_forward([f0, f4_bool_ts], [f5])
        self.assertEqual(ctx.exception.reason, "invalid_timestamp")

        f5_bool_ts = _make_target(5, True)  # type: ignore[arg-type]
        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_forward([f0, f4], [f5_bool_ts])
        self.assertEqual(ctx.exception.reason, "invalid_target_timestamp")

        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_forward([f0, f4], [f5], cutoff_timestamp_us=True)  # type: ignore[arg-type]
        self.assertEqual(ctx.exception.reason, "invalid_cutoff_timestamp")

        # Empty anchors / unsupported method
        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_forward([], [f5])
        self.assertEqual(ctx.exception.reason, "empty_anchors")

        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_forward([f0, f4], [f5], method="cubic")
        self.assertEqual(ctx.exception.reason, "unsupported_method")

    def test_diagonal_velocity_non_default_anchor_gap_and_hold_equivalence(self) -> None:
        # Anchor gap dt = 1.5s: vx = (16 - 10) / 1.5 = 4.0 m/s, vy = (-1 - 2) / 1.5 = -2.0 m/s
        f1 = _make_anchor(1, 1_000_000, (10.0, 2.0, 0.3))
        f4 = _make_anchor(
            4,
            2_500_000,
            (16.0, -1.0, 0.9),
            rotation_wxyz=(2.0, 0.0, 0.0, 2.0),
        )
        t_a = _make_target(5, 2_980_000)  # +0.48s
        t_b = _make_target(6, 3_540_000)  # +1.04s

        cv_props = extrapolate_cv([f1, f4], [t_a, t_b], cutoff_timestamp_us=2_500_000)
        self.assertAlmostEqual(cv_props[0].anchor_gap_s or 0.0, 1.5, places=9)
        self.assertAlmostEqual(cv_props[0].horizon_s or 0.0, 0.48, places=9)
        self.assertAlmostEqual(cv_props[0].center_xyz[0], 16.0 + 4.0 * 0.48, places=9)
        self.assertAlmostEqual(cv_props[0].center_xyz[1], -1.0 - 2.0 * 0.48, places=9)
        self.assertAlmostEqual(cv_props[0].center_xyz[2], 0.9, places=9)
        self.assertAlmostEqual(cv_props[1].horizon_s or 0.0, 1.04, places=9)
        self.assertAlmostEqual(cv_props[1].center_xyz[0], 16.0 + 4.0 * 1.04, places=9)
        self.assertAlmostEqual(cv_props[1].center_xyz[1], -1.0 - 2.0 * 1.04, places=9)
        self.assertFalse(cv_props[0].approved)

        hold_multi = predict_forward([f1, f4], [t_a, t_b], method="hold", cutoff_timestamp_us=2_500_000)
        hold_single = extrapolate_hold(f4, [t_a, t_b], cutoff_timestamp_us=2_500_000)
        self.assertEqual(hold_multi, hold_single)
        self.assertAlmostEqual(hold_multi[0].horizon_s or 0.0, 0.48, places=9)
        self.assertAlmostEqual(hold_multi[1].horizon_s or 0.0, 1.04, places=9)
        inv_sqrt2 = 1.0 / math.sqrt(2.0)
        self.assertAlmostEqual(hold_multi[0].rotation_wxyz[0], inv_sqrt2, places=9)
        self.assertAlmostEqual(hold_multi[0].rotation_wxyz[3], inv_sqrt2, places=9)

    def test_empty_targets_returns_empty_list(self) -> None:
        f0 = _make_anchor(0, 0, (0.0, 0.0, 0.0))
        self.assertEqual(predict_forward([f0], [], method="cv"), [])


if __name__ == "__main__":
    unittest.main()

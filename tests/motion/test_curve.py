"""Unit tests for N1-02B linear and gated cubic Hermite XY interpolation."""

from __future__ import annotations

import math
import unittest

from n1_02b.contract import (
    AnchorBox,
    InvalidSegmentError,
    TargetQuery,
    quat_from_yaw,
    quat_normalize,
    wrap_angle_rad,
    yaw_from_quat,
)
from n1_02b.curve import (
    HermiteConfig,
    interpolate_hermite,
    interpolate_linear,
    interpolate_shared_attributes,
    predict_interpolation,
)


def _make_anchor(
    *,
    scene_token: str = "scene-001",
    frame_index: int = 0,
    sample_token: str = "sample-0",
    timestamp_us: int = 0,
    track_id: str = "car-017",
    center_xyz: tuple[float, float, float] = (0.0, 0.0, 1.0),
    size_wlh: tuple[float, float, float] = (1.8, 4.5, 1.5),
    yaw_deg: float = 0.0,
    rotation_wxyz: tuple[float, float, float, float] | None = None,
    confirmed: bool = True,
) -> AnchorBox:
    rot = quat_from_yaw(math.radians(yaw_deg)) if rotation_wxyz is None else rotation_wxyz
    return AnchorBox(
        scene_token=scene_token,
        frame_index=frame_index,
        sample_token=sample_token,
        timestamp_us=timestamp_us,
        track_id=track_id,
        center_xyz=center_xyz,
        size_wlh=size_wlh,
        rotation_wxyz=rot,
        confirmed=confirmed,
    )


def _make_target(
    *,
    scene_token: str = "scene-001",
    frame_index: int = 2,
    sample_token: str = "sample-2",
    timestamp_us: int = 1_000_000,
    track_id: str = "car-017",
) -> TargetQuery:
    return TargetQuery(
        scene_token=scene_token,
        frame_index=frame_index,
        sample_token=sample_token,
        timestamp_us=timestamp_us,
        track_id=track_id,
    )


class TestCurveInterpolation(unittest.TestCase):
    def test_spec_left_turn_fixture_endpoints_and_derivatives(self) -> None:
        left = _make_anchor(
            frame_index=0,
            sample_token="s0",
            timestamp_us=0,
            center_xyz=(0.0, 0.0, 1.0),
            size_wlh=(1.8, 4.5, 1.5),
            yaw_deg=0.0,
        )
        right = _make_anchor(
            frame_index=4,
            sample_token="s4",
            timestamp_us=2_000_000,
            center_xyz=(4.0, 4.0, 2.0),
            size_wlh=(2.0, 4.7, 1.7),
            yaw_deg=90.0,
        )
        mid = _make_target(frame_index=2, sample_token="s2", timestamp_us=1_000_000)

        lin = interpolate_linear(left, right, [mid])[0]
        self.assertEqual(lin.branch, "interpolation")
        self.assertEqual(lin.method_requested, "linear")
        self.assertEqual(lin.method_used, "linear")
        self.assertIsNone(lin.fallback_reason)
        self.assertFalse(lin.needs_review)
        self.assertFalse(lin.approved)
        self.assertEqual(lin.anchor_sample_tokens, ("s0", "s4"))
        self.assertEqual(lin.anchor_frame_indices, (0, 4))
        self.assertIsNone(lin.horizon_s)
        self.assertAlmostEqual(lin.anchor_gap_s or 0.0, 2.0, places=9)
        self.assertAlmostEqual(lin.center_xyz[0], 2.0, places=6)
        self.assertAlmostEqual(lin.center_xyz[1], 2.0, places=6)
        self.assertAlmostEqual(lin.center_xyz[2], 1.5, places=6)

        herm = interpolate_hermite(left, right, [mid])[0]
        self.assertEqual(herm.branch, "interpolation")
        self.assertEqual(herm.method_requested, "hermite")
        self.assertEqual(herm.method_used, "hermite")
        self.assertIsNone(herm.fallback_reason)
        self.assertFalse(herm.needs_review)
        self.assertAlmostEqual(herm.center_xyz[0], 2.7071, places=4)
        self.assertAlmostEqual(herm.center_xyz[1], 1.2929, places=4)
        self.assertAlmostEqual(herm.center_xyz[0], 2.0 + math.sqrt(2.0) / 2.0, places=9)
        self.assertAlmostEqual(herm.center_xyz[1], 2.0 - math.sqrt(2.0) / 2.0, places=9)

        # Shared Z, size, and shortest-path quaternion SLERP match Linear identically.
        self.assertEqual(herm.center_xyz[2], lin.center_xyz[2])
        self.assertEqual(herm.size_wlh, lin.size_wlh)
        self.assertEqual(herm.rotation_wxyz, lin.rotation_wxyz)
        self.assertAlmostEqual(math.degrees(yaw_from_quat(herm.rotation_wxyz)), 45.0, places=6)

        # Endpoints preserve exact anchor geometry.
        ep_targets = [
            _make_target(frame_index=0, sample_token="s0", timestamp_us=0),
            _make_target(frame_index=4, sample_token="s4", timestamp_us=2_000_000),
        ]
        ep_props = interpolate_hermite(left, right, ep_targets)
        self.assertEqual(ep_props[0].center_xyz, left.center_xyz)
        self.assertEqual(ep_props[0].size_wlh, left.size_wlh)
        self.assertEqual(ep_props[0].rotation_wxyz, quat_normalize(left.rotation_wxyz))
        self.assertEqual(ep_props[1].center_xyz, right.center_xyz)
        self.assertEqual(ep_props[1].size_wlh, right.size_wlh)
        self.assertEqual(ep_props[1].rotation_wxyz, quat_normalize(right.rotation_wxyz))

        # Endpoint tangents match m_left = (d, 0) and m_right = (0, d) on u in [0, 1].
        eps_us = 2  # du = 1e-6 over 2_000_000 us
        du = eps_us / 2_000_000.0
        d = math.hypot(4.0, 4.0)
        deriv_targets = [
            _make_target(frame_index=0, sample_token="s0", timestamp_us=0),
            _make_target(frame_index=1, sample_token="s0_eps", timestamp_us=eps_us),
            _make_target(frame_index=3, sample_token="s4_eps", timestamp_us=2_000_000 - eps_us),
            _make_target(frame_index=4, sample_token="s4", timestamp_us=2_000_000),
        ]
        dp = interpolate_hermite(left, right, deriv_targets)
        d0_x = (dp[1].center_xyz[0] - dp[0].center_xyz[0]) / du
        d0_y = (dp[1].center_xyz[1] - dp[0].center_xyz[1]) / du
        d1_x = (dp[3].center_xyz[0] - dp[2].center_xyz[0]) / du
        d1_y = (dp[3].center_xyz[1] - dp[2].center_xyz[1]) / du
        self.assertAlmostEqual(d0_x, d, places=4)
        self.assertAlmostEqual(d0_y, 0.0, places=4)
        self.assertAlmostEqual(d1_x, 0.0, places=4)
        self.assertAlmostEqual(d1_y, d, places=4)

    def test_spec_right_turn_fixture(self) -> None:
        left = _make_anchor(
            frame_index=0,
            sample_token="s0",
            timestamp_us=0,
            center_xyz=(0.0, 0.0, 1.0),
            yaw_deg=0.0,
        )
        right = _make_anchor(
            frame_index=4,
            sample_token="s4",
            timestamp_us=2_000_000,
            center_xyz=(4.0, -4.0, 1.0),
            yaw_deg=-90.0,
        )
        mid = _make_target(frame_index=2, sample_token="s2", timestamp_us=1_000_000)

        lin = interpolate_linear(left, right, [mid])[0]
        herm = interpolate_hermite(left, right, [mid])[0]

        self.assertAlmostEqual(lin.center_xyz[0], 2.0, places=6)
        self.assertAlmostEqual(lin.center_xyz[1], -2.0, places=6)
        self.assertEqual(herm.method_used, "hermite")
        self.assertIsNone(herm.fallback_reason)
        self.assertAlmostEqual(herm.center_xyz[0], 2.7071, places=4)
        self.assertAlmostEqual(herm.center_xyz[1], -1.2929, places=4)
        self.assertAlmostEqual(math.degrees(yaw_from_quat(herm.rotation_wxyz)), -45.0, places=6)

    def test_spec_time_and_heading_separation_quarter_point(self) -> None:
        left = _make_anchor(
            frame_index=0,
            sample_token="s0",
            timestamp_us=0,
            center_xyz=(0.0, 0.0, 0.5),
            yaw_deg=0.0,
        )
        right = _make_anchor(
            frame_index=4,
            sample_token="s4",
            timestamp_us=2_000_000,
            center_xyz=(4.0, 4.0, 0.9),
            yaw_deg=90.0,
        )
        q_target = _make_target(frame_index=1, sample_token="s1", timestamp_us=500_000)

        lin = interpolate_linear(left, right, [q_target])[0]
        herm = interpolate_hermite(left, right, [q_target])[0]

        self.assertEqual(herm.method_used, "hermite")
        self.assertAlmostEqual(herm.center_xyz[0], 1.4205, places=4)
        self.assertAlmostEqual(herm.center_xyz[1], 0.3598, places=4)
        self.assertEqual(herm.center_xyz[2], lin.center_xyz[2])
        self.assertEqual(herm.size_wlh, lin.size_wlh)
        self.assertEqual(herm.rotation_wxyz, lin.rotation_wxyz)
        self.assertAlmostEqual(math.degrees(yaw_from_quat(herm.rotation_wxyz)), 22.5, places=6)

    def test_yaw_wrap_across_pi_fallback_and_shortest_path_slerp(self) -> None:
        left = _make_anchor(
            frame_index=0,
            sample_token="s0",
            timestamp_us=0,
            center_xyz=(10.0, 0.0, 1.0),
            yaw_deg=179.0,
        )
        right = _make_anchor(
            frame_index=4,
            sample_token="s4",
            timestamp_us=2_000_000,
            center_xyz=(0.0, 0.0, 1.0),
            yaw_deg=-179.0,
        )
        mid = _make_target(frame_index=2, sample_token="s2", timestamp_us=1_000_000)

        dyaw_deg = math.degrees(
            wrap_angle_rad(yaw_from_quat(right.rotation_wxyz) - yaw_from_quat(left.rotation_wxyz))
        )
        self.assertAlmostEqual(dyaw_deg, 2.0, places=6)

        herm = interpolate_hermite(left, right, [mid])[0]
        lin = interpolate_linear(left, right, [mid])[0]
        self.assertEqual(herm.method_requested, "hermite")
        self.assertEqual(herm.method_used, "linear")
        self.assertEqual(herm.fallback_reason, "small_yaw_change")
        self.assertFalse(herm.needs_review)
        self.assertEqual(herm.center_xyz, lin.center_xyz)
        self.assertEqual(herm.rotation_wxyz, lin.rotation_wxyz)

        # Shortest-path quaternion SLERP must stay near +/-180 deg, never spin through 0 deg.
        mid_yaw_deg = math.degrees(yaw_from_quat(herm.rotation_wxyz))
        self.assertAlmostEqual(abs(mid_yaw_deg), 180.0, places=5)

        # Real 40 deg turn across +/-pi should activate Hermite and SLERP through +/-180 deg.
        left_turn = _make_anchor(
            frame_index=0,
            sample_token="s0",
            timestamp_us=0,
            center_xyz=(10.0, 0.0, 1.0),
            yaw_deg=160.0,
        )
        right_turn = _make_anchor(
            frame_index=4,
            sample_token="s4",
            timestamp_us=2_000_000,
            center_xyz=(0.0, 0.0, 1.0),
            yaw_deg=-160.0,
        )
        turn_prop = interpolate_hermite(left_turn, right_turn, [mid])[0]
        self.assertEqual(turn_prop.method_used, "hermite")
        self.assertIsNone(turn_prop.fallback_reason)
        self.assertAlmostEqual(abs(math.degrees(yaw_from_quat(turn_prop.rotation_wxyz))), 180.0, places=5)

    def test_fallback_short_displacement(self) -> None:
        left = _make_anchor(
            frame_index=0,
            sample_token="s0",
            timestamp_us=0,
            center_xyz=(5.0, 5.0, 1.0),
            yaw_deg=0.0,
        )
        right = _make_anchor(
            frame_index=4,
            sample_token="s4",
            timestamp_us=2_000_000,
            center_xyz=(5.1, 5.0, 1.0),
            yaw_deg=45.0,
        )
        mid = _make_target(frame_index=2, sample_token="s2", timestamp_us=1_000_000)

        prop = interpolate_hermite(left, right, [mid])[0]
        lin = interpolate_linear(left, right, [mid])[0]
        self.assertEqual(prop.method_requested, "hermite")
        self.assertEqual(prop.method_used, "linear")
        self.assertEqual(prop.fallback_reason, "short_displacement")
        self.assertFalse(prop.needs_review)
        self.assertEqual(prop.center_xyz, lin.center_xyz)

        # Identical XY (d == 0) must not divide by zero even with min_displacement_m=0.
        same_xy_right = _make_anchor(
            frame_index=4,
            sample_token="s4",
            timestamp_us=2_000_000,
            center_xyz=(5.0, 5.0, 1.0),
            yaw_deg=45.0,
        )
        prop_zero = interpolate_hermite(
            left,
            same_xy_right,
            [mid],
            config=HermiteConfig(min_displacement_m=0.0),
        )[0]
        self.assertEqual(prop_zero.method_used, "linear")
        self.assertEqual(prop_zero.fallback_reason, "short_displacement")

    def test_fallback_heading_chord_mismatch_reverse_and_uturn(self) -> None:
        # Reverse motion: vehicle translates +X while heading faces ~-X.
        left_rev = _make_anchor(
            frame_index=0,
            sample_token="s0",
            timestamp_us=0,
            center_xyz=(0.0, 0.0, 1.0),
            yaw_deg=170.0,
        )
        right_rev = _make_anchor(
            frame_index=4,
            sample_token="s4",
            timestamp_us=2_000_000,
            center_xyz=(6.0, 0.0, 1.0),
            yaw_deg=-165.0,
        )
        targets = [
            _make_target(frame_index=1, sample_token="s1", timestamp_us=500_000),
            _make_target(frame_index=2, sample_token="s2", timestamp_us=1_000_000),
            _make_target(frame_index=3, sample_token="s3", timestamp_us=1_500_000),
        ]
        props = interpolate_hermite(left_rev, right_rev, targets)
        lins = interpolate_linear(left_rev, right_rev, targets)
        for prop, lin in zip(props, lins):
            self.assertEqual(prop.method_requested, "hermite")
            self.assertEqual(prop.method_used, "linear")
            self.assertEqual(prop.fallback_reason, "heading_chord_mismatch")
            self.assertTrue(prop.needs_review)
            self.assertEqual(prop.center_xyz, lin.center_xyz)
            self.assertEqual(prop.rotation_wxyz, lin.rotation_wxyz)

        # U-turn / flipped heading at right anchor (dot(h_right, e) < 0).
        left_uturn = _make_anchor(
            frame_index=0,
            sample_token="s0",
            timestamp_us=0,
            center_xyz=(0.0, 0.0, 1.0),
            yaw_deg=10.0,
        )
        right_uturn = _make_anchor(
            frame_index=4,
            sample_token="s4",
            timestamp_us=2_000_000,
            center_xyz=(5.0, 0.0, 1.0),
            yaw_deg=170.0,
        )
        uturn_prop = interpolate_hermite(left_uturn, right_uturn, [targets[1]])[0]
        self.assertEqual(uturn_prop.method_used, "linear")
        self.assertEqual(uturn_prop.fallback_reason, "heading_chord_mismatch")
        self.assertTrue(uturn_prop.needs_review)

    def test_fallback_curve_sanity_gates_and_whole_window_consistency(self) -> None:
        targets = [
            _make_target(frame_index=1, sample_token="s1", timestamp_us=500_000),
            _make_target(frame_index=2, sample_token="s2", timestamp_us=1_000_000),
            _make_target(frame_index=3, sample_token="s3", timestamp_us=1_500_000),
        ]

        # 1) chord_bounds_violation: large tangent scale causes s(u) to overshoot [0, d].
        left_s = _make_anchor(
            frame_index=0,
            sample_token="s0",
            timestamp_us=0,
            center_xyz=(0.0, 0.0, 1.0),
            yaw_deg=20.0,
        )
        right_s = _make_anchor(
            frame_index=4,
            sample_token="s4",
            timestamp_us=2_000_000,
            center_xyz=(10.0, 0.0, 1.0),
            yaw_deg=-20.0,
        )
        lins_s = interpolate_linear(left_s, right_s, targets)
        bounds_props = interpolate_hermite(
            left_s,
            right_s,
            targets,
            config=HermiteConfig(tangent_scale_k=10.0),
        )
        for prop, lin in zip(bounds_props, lins_s):
            self.assertEqual(prop.method_used, "linear")
            self.assertEqual(prop.fallback_reason, "chord_bounds_violation")
            self.assertTrue(prop.needs_review)
            self.assertEqual(prop.center_xyz, lin.center_xyz)

        # 2) non_monotonic_chord_progress: stays inside [0, d] but backtracks mid-interval.
        nonmono_props = interpolate_hermite(
            left_s,
            right_s,
            targets,
            config=HermiteConfig(tangent_scale_k=4.0),
        )
        for prop, lin in zip(nonmono_props, lins_s):
            self.assertEqual(prop.method_used, "linear")
            self.assertEqual(prop.fallback_reason, "non_monotonic_chord_progress")
            self.assertTrue(prop.needs_review)
            self.assertEqual(prop.center_xyz, lin.center_xyz)

        # 3) excessive_lateral_deviation: monotonic in chord, but lateral bulge exceeds ratio.
        left_wide = _make_anchor(
            frame_index=0,
            sample_token="s0",
            timestamp_us=0,
            center_xyz=(0.0, 0.0, 1.0),
            yaw_deg=80.0,
        )
        right_wide = _make_anchor(
            frame_index=4,
            sample_token="s4",
            timestamp_us=2_000_000,
            center_xyz=(10.0, 0.0, 1.0),
            yaw_deg=-80.0,
        )
        lins_wide = interpolate_linear(left_wide, right_wide, targets)
        lat_props = interpolate_hermite(
            left_wide,
            right_wide,
            targets,
            config=HermiteConfig(tangent_scale_k=2.5),
        )
        for prop, lin in zip(lat_props, lins_wide):
            self.assertEqual(prop.method_used, "linear")
            self.assertEqual(prop.fallback_reason, "excessive_lateral_deviation")
            self.assertTrue(prop.needs_review)
            self.assertEqual(prop.center_xyz, lin.center_xyz)

    def test_shared_attributes_helper_and_isolation(self) -> None:
        left = _make_anchor(
            frame_index=0,
            sample_token="s0",
            timestamp_us=0,
            center_xyz=(1.0, 2.0, -0.5),
            size_wlh=(1.85, 4.4, 1.48),
            rotation_wxyz=quat_normalize((0.98, 0.05, -0.02, 0.15)),
        )
        right = _make_anchor(
            frame_index=4,
            sample_token="s4",
            timestamp_us=2_000_000,
            center_xyz=(8.0, 9.0, 0.3),
            size_wlh=(1.95, 4.6, 1.56),
            rotation_wxyz=quat_normalize((-0.70, -0.02, 0.04, -0.71)),
        )
        z, size, rot = interpolate_shared_attributes(left, right, 0.25)
        self.assertAlmostEqual(z, -0.3, places=9)
        self.assertAlmostEqual(size[0], 1.875, places=9)
        self.assertAlmostEqual(size[1], 4.45, places=9)
        self.assertAlmostEqual(size[2], 1.50, places=9)
        self.assertAlmostEqual(sum(v * v for v in rot), 1.0, places=9)

        t1 = _make_target(frame_index=1, sample_token="s1", timestamp_us=500_000)
        lin = interpolate_linear(left, right, [t1])[0]
        herm = interpolate_hermite(left, right, [t1])[0]
        self.assertEqual(herm.method_used, "hermite")
        self.assertEqual(herm.center_xyz[2], lin.center_xyz[2])
        self.assertEqual(herm.size_wlh, lin.size_wlh)
        self.assertEqual(herm.rotation_wxyz, lin.rotation_wxyz)
        self.assertNotEqual(herm.center_xyz[:2], lin.center_xyz[:2])

    def test_validation_rejects_extrapolation_and_bad_inputs(self) -> None:
        left = _make_anchor(frame_index=0, sample_token="s0", timestamp_us=1_000_000, yaw_deg=0.0)
        right = _make_anchor(
            frame_index=4,
            sample_token="s4",
            timestamp_us=3_000_000,
            center_xyz=(4.0, 4.0, 1.0),
            yaw_deg=90.0,
        )
        valid_target = _make_target(frame_index=2, sample_token="s2", timestamp_us=2_000_000)

        # Reject targets strictly outside [left, right].
        for bad_ts in (999_999, 3_000_001):
            with self.assertRaises(InvalidSegmentError) as ctx:
                predict_interpolation(
                    left,
                    right,
                    [_make_target(timestamp_us=bad_ts)],
                    method="hermite",
                )
            self.assertEqual(ctx.exception.reason, "target_outside_anchor_interval")

        # Duplicate anchor timestamps.
        dup_right = _make_anchor(
            frame_index=4,
            sample_token="s4",
            timestamp_us=1_000_000,
            center_xyz=(4.0, 4.0, 1.0),
            yaw_deg=90.0,
        )
        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_interpolation(left, dup_right, [valid_target])
        self.assertEqual(ctx.exception.reason, "duplicate_anchor_timestamp")

        # Reversed anchor timestamps.
        rev_right = _make_anchor(
            frame_index=4,
            sample_token="s4",
            timestamp_us=500_000,
            center_xyz=(4.0, 4.0, 1.0),
            yaw_deg=90.0,
        )
        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_interpolation(left, rev_right, [valid_target])
        self.assertEqual(ctx.exception.reason, "invalid_anchor_timestamps")

        # Mismatched scene and track_id on anchors and targets.
        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_interpolation(
                left,
                _make_anchor(scene_token="scene-002", timestamp_us=3_000_000),
                [valid_target],
            )
        self.assertEqual(ctx.exception.reason, "mismatched_scene")

        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_interpolation(
                left,
                right,
                [_make_target(scene_token="scene-002", timestamp_us=2_000_000)],
            )
        self.assertEqual(ctx.exception.reason, "mismatched_scene")

        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_interpolation(
                left,
                _make_anchor(track_id="car-999", timestamp_us=3_000_000),
                [valid_target],
            )
        self.assertEqual(ctx.exception.reason, "mismatched_track_id")

        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_interpolation(
                left,
                right,
                [_make_target(track_id="car-999", timestamp_us=2_000_000)],
            )
        self.assertEqual(ctx.exception.reason, "mismatched_track_id")

        # Unconfirmed anchor.
        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_interpolation(
                _make_anchor(timestamp_us=1_000_000, confirmed=False),
                right,
                [valid_target],
            )
        self.assertEqual(ctx.exception.reason, "unconfirmed_anchor")

        # NaN / Inf coordinate.
        for bad_val in (float("nan"), float("inf")):
            with self.assertRaises(InvalidSegmentError) as ctx:
                predict_interpolation(
                    _make_anchor(timestamp_us=1_000_000, center_xyz=(bad_val, 0.0, 1.0)),
                    right,
                    [valid_target],
                )
            self.assertEqual(ctx.exception.reason, "non_finite_coordinate")

        # Unsupported method & invalid config.
        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_interpolation(left, right, [valid_target], method="cubic_spline")
        self.assertEqual(ctx.exception.reason, "unsupported_method")

        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_interpolation(
                left,
                right,
                [valid_target],
                config=HermiteConfig(grid_steps=0),
            )
        self.assertEqual(ctx.exception.reason, "invalid_config")

        # Empty targets returns empty list for valid anchors.
        self.assertEqual(predict_interpolation(left, right, []), [])

        # Zero-norm quaternion is rejected.
        with self.assertRaises(InvalidSegmentError) as ctx:
            predict_interpolation(
                _make_anchor(timestamp_us=1_000_000, rotation_wxyz=(0.0, 0.0, 0.0, 0.0)),
                right,
                [valid_target],
            )
        self.assertEqual(ctx.exception.reason, "zero_norm_quaternion")

    def test_degenerate_heading_fallback_and_non_unit_quaternion_handling(self) -> None:
        # Pure +90 deg / -90 deg pitch rotates +X=(1,0,0) onto +/-Z with zero XY projection.
        q_pitch_pos90 = (math.cos(math.pi / 4.0), 0.0, math.sin(math.pi / 4.0), 0.0)
        q_pitch_neg90 = (math.cos(-math.pi / 4.0), 0.0, math.sin(-math.pi / 4.0), 0.0)
        targets = [
            _make_target(frame_index=1, sample_token="s1", timestamp_us=500_000),
            _make_target(frame_index=2, sample_token="s2", timestamp_us=1_000_000),
            _make_target(frame_index=3, sample_token="s3", timestamp_us=1_500_000),
        ]

        # Left anchor with degenerate horizontal heading must fall back cleanly to linear.
        left_deg = _make_anchor(
            frame_index=0,
            sample_token="s0",
            timestamp_us=0,
            center_xyz=(0.0, 0.0, 1.0),
            rotation_wxyz=q_pitch_pos90,
        )
        right_ok = _make_anchor(
            frame_index=4,
            sample_token="s4",
            timestamp_us=2_000_000,
            center_xyz=(4.0, 4.0, 1.0),
            yaw_deg=90.0,
        )
        props_left_deg = interpolate_hermite(left_deg, right_ok, targets)
        lins_left_deg = interpolate_linear(left_deg, right_ok, targets)
        for prop, lin in zip(props_left_deg, lins_left_deg):
            self.assertEqual(prop.method_requested, "hermite")
            self.assertEqual(prop.method_used, "linear")
            self.assertEqual(prop.fallback_reason, "degenerate_heading")
            self.assertTrue(prop.needs_review)
            self.assertEqual(prop.center_xyz, lin.center_xyz)
            self.assertEqual(prop.size_wlh, lin.size_wlh)
            self.assertEqual(prop.rotation_wxyz, lin.rotation_wxyz)

        # Right anchor with degenerate horizontal heading must also fall back cleanly.
        left_ok = _make_anchor(
            frame_index=0,
            sample_token="s0",
            timestamp_us=0,
            center_xyz=(0.0, 0.0, 1.0),
            yaw_deg=0.0,
        )
        right_deg = _make_anchor(
            frame_index=4,
            sample_token="s4",
            timestamp_us=2_000_000,
            center_xyz=(4.0, 4.0, 1.0),
            rotation_wxyz=q_pitch_neg90,
        )
        props_right_deg = interpolate_hermite(left_ok, right_deg, [targets[1]])
        lin_right_deg = interpolate_linear(left_ok, right_deg, [targets[1]])[0]
        self.assertEqual(props_right_deg[0].method_used, "linear")
        self.assertEqual(props_right_deg[0].fallback_reason, "degenerate_heading")
        self.assertTrue(props_right_deg[0].needs_review)
        self.assertEqual(props_right_deg[0].center_xyz, lin_right_deg.center_xyz)

        # Non-unit valid quaternions normalize cleanly and match unit-quaternion results.
        q_left_scaled = tuple(3.5 * c for c in left_ok.rotation_wxyz)
        q_right_scaled = tuple(-2.5 * c for c in right_ok.rotation_wxyz)
        left_scaled = _make_anchor(
            frame_index=0,
            sample_token="s0",
            timestamp_us=0,
            center_xyz=(0.0, 0.0, 1.0),
            rotation_wxyz=q_left_scaled,
        )
        right_scaled = _make_anchor(
            frame_index=4,
            sample_token="s4",
            timestamp_us=2_000_000,
            center_xyz=(4.0, 4.0, 1.0),
            rotation_wxyz=q_right_scaled,
        )
        ref = interpolate_hermite(left_ok, right_ok, [targets[1]])[0]
        got = interpolate_hermite(left_scaled, right_scaled, [targets[1]])[0]
        self.assertEqual(got.method_used, "hermite")
        for a, b in zip(got.center_xyz, ref.center_xyz):
            self.assertAlmostEqual(a, b, places=12)
        dot_rot = sum(a * b for a, b in zip(got.rotation_wxyz, ref.rotation_wxyz))
        self.assertAlmostEqual(abs(dot_rot), 1.0, places=12)

    def test_analytical_curve_sanity_gates_between_grid_samples(self) -> None:
        mid = _make_target(frame_index=2, sample_token="s2", timestamp_us=1_000_000)

        # 1) Backtracking strictly between grid_steps=20 samples (u=0.4724..0.5276, drop=3.39 mm)
        # must be caught consistently regardless of queried target subset or coarse grid_steps.
        left_bt = _make_anchor(
            frame_index=0,
            sample_token="s0",
            timestamp_us=0,
            center_xyz=(0.0, 0.0, 1.0),
            yaw_deg=10.0,
        )
        right_bt = _make_anchor(
            frame_index=4,
            sample_token="s4",
            timestamp_us=2_000_000,
            center_xyz=(10.0, 0.0, 1.0),
            yaw_deg=-10.0,
        )
        for cfg in (
            HermiteConfig(tangent_scale_k=3.065),
            HermiteConfig(tangent_scale_k=3.065, grid_steps=1),
        ):
            p_mid = interpolate_hermite(left_bt, right_bt, [mid], config=cfg)[0]
            self.assertEqual(p_mid.method_used, "linear")
            self.assertEqual(p_mid.fallback_reason, "non_monotonic_chord_progress")
            self.assertTrue(p_mid.needs_review)

        # 2) Chord-bounds violation strictly between u=0.0 and u=0.05 (peak at u~0.012, s=-6.5 mm).
        left_cb = _make_anchor(
            frame_index=0,
            sample_token="s0",
            timestamp_us=0,
            center_xyz=(0.0, 0.0, 1.0),
            yaw_deg=93.0,
        )
        right_cb = _make_anchor(
            frame_index=4,
            sample_token="s4",
            timestamp_us=2_000_000,
            center_xyz=(20.0, 0.0, 1.0),
            yaw_deg=0.0,
        )
        p_cb = interpolate_hermite(
            left_cb,
            right_cb,
            [mid],
            config=HermiteConfig(min_heading_chord_cos=-0.5),
        )[0]
        self.assertEqual(p_cb.method_used, "linear")
        self.assertEqual(p_cb.fallback_reason, "chord_bounds_violation")
        self.assertTrue(p_cb.needs_review)

        # 3) Excessive lateral deviation peaking at non-grid u=1/3 between 0.30 and 0.35.
        left_lat = _make_anchor(
            frame_index=0,
            sample_token="s0",
            timestamp_us=0,
            center_xyz=(0.0, 0.0, 1.0),
            yaw_deg=80.0,
        )
        right_lat = _make_anchor(
            frame_index=4,
            sample_token="s4",
            timestamp_us=2_000_000,
            center_xyz=(10.0, 0.0, 1.0),
            yaw_deg=0.0,
        )
        p_lat = interpolate_hermite(
            left_lat,
            right_lat,
            [mid],
            config=HermiteConfig(max_perp_deviation_ratio=0.148 * math.sin(math.radians(80.0))),
        )[0]
        self.assertEqual(p_lat.method_used, "linear")
        self.assertEqual(p_lat.fallback_reason, "excessive_lateral_deviation")
        self.assertTrue(p_lat.needs_review)

    def test_yaw_wrap_reverse_direction_and_antipodal_quaternion_parity(self) -> None:
        mid = _make_target(frame_index=2, sample_token="s2", timestamp_us=1_000_000)

        # Reverse direction wrap: -179 deg -> +179 deg is -2 deg -> small_yaw_change fallback.
        left_neg = _make_anchor(
            frame_index=0,
            sample_token="s0",
            timestamp_us=0,
            center_xyz=(10.0, 0.0, 1.0),
            yaw_deg=-179.0,
        )
        right_pos = _make_anchor(
            frame_index=4,
            sample_token="s4",
            timestamp_us=2_000_000,
            center_xyz=(0.0, 0.0, 1.0),
            yaw_deg=179.0,
        )
        p_wrap = interpolate_hermite(left_neg, right_pos, [mid])[0]
        self.assertEqual(p_wrap.method_used, "linear")
        self.assertEqual(p_wrap.fallback_reason, "small_yaw_change")
        self.assertAlmostEqual(abs(math.degrees(yaw_from_quat(p_wrap.rotation_wxyz))), 180.0, places=5)

        # Antipodal quaternion q vs -q on right anchor must yield identical XY, Z, size, and orientation.
        left = _make_anchor(
            frame_index=0,
            sample_token="s0",
            timestamp_us=0,
            center_xyz=(0.0, 0.0, 1.0),
            size_wlh=(1.8, 4.5, 1.5),
            yaw_deg=0.0,
        )
        q_right = quat_from_yaw(math.radians(90.0))
        right_pos_q = _make_anchor(
            frame_index=4,
            sample_token="s4",
            timestamp_us=2_000_000,
            center_xyz=(4.0, 4.0, 2.0),
            size_wlh=(2.0, 4.7, 1.7),
            rotation_wxyz=q_right,
        )
        right_neg_q = _make_anchor(
            frame_index=4,
            sample_token="s4",
            timestamp_us=2_000_000,
            center_xyz=(4.0, 4.0, 2.0),
            size_wlh=(2.0, 4.7, 1.7),
            rotation_wxyz=tuple(-c for c in q_right),
        )
        ep_and_mid = [
            _make_target(frame_index=0, sample_token="s0", timestamp_us=0),
            mid,
            _make_target(frame_index=4, sample_token="s4", timestamp_us=2_000_000),
        ]
        herm_pos = interpolate_hermite(left, right_pos_q, ep_and_mid)
        herm_neg = interpolate_hermite(left, right_neg_q, ep_and_mid)
        lin_neg = interpolate_linear(left, right_neg_q, ep_and_mid)
        for hp, hn, ln in zip(herm_pos, herm_neg, lin_neg):
            self.assertEqual(hn.method_used, "hermite")
            self.assertEqual(hn.center_xyz[2], ln.center_xyz[2])
            self.assertEqual(hn.size_wlh, ln.size_wlh)
            self.assertEqual(hn.rotation_wxyz, ln.rotation_wxyz)
            for a, b in zip(hp.center_xyz, hn.center_xyz):
                self.assertAlmostEqual(a, b, places=12)
            dot_rot = sum(a * b for a, b in zip(hp.rotation_wxyz, hn.rotation_wxyz))
            self.assertAlmostEqual(abs(dot_rot), 1.0, places=12)


if __name__ == "__main__":
    unittest.main()

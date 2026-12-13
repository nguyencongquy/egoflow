"""Sensor-only proposals. No writes, annotation lookup or knowledge of case IDs."""

from dataclasses import replace
import math
import numpy as np
from n1_02b.contract import box_global_to_lidar, yaw_from_quat
from . import policy, v6, v7
from .assistant3d import cloud

SCAN_ERRORS = (
    OSError,
    ValueError,
    FloatingPointError,
    ArithmeticError,
    np.linalg.LinAlgError,
)


def geom(b):
    return b.center_xyz, b.size_wlh, b.rotation_wxyz


def numbers(x):
    if not all(np.isfinite(v).all() for v in x) or min(x[1]) < 0.05:
        raise ValueError("Invalid draft geometry")
    return tuple(tuple(map(float, v)) for v in x)


def eligible(category):
    return category.startswith(("vehicle.", "human.pedestrian."))


def fit(scene, frame, box, cat):
    try:
        points = cloud(scene, frame, box)
        if not eligible(cat) or policy.support(box, points).sum() < 6:
            return dict(accepted=False, reason="Insufficient LiDAR returns for a fit.")
        candidate, reason = v7.fit_anchor(box, points, cat)
        if reason != "Preview fit" or policy.support(candidate, points).sum() < 6:
            return dict(accepted=False, reason=reason)
        center, size, rotation = numbers(candidate)
        xyz, q = box_global_to_lidar(
            center, rotation, frame.lidar_calib, frame.lidar_ego_pose
        )
        return dict(
            accepted=True,
            center=xyz,
            size=size,
            rotation=q,
            yaw=math.degrees(yaw_from_quat(q)),
            reason="Preview fit V7",
        )
    except SCAN_ERRORS:
        return dict(accepted=False, reason="Scan unavailable. Box unchanged.")


def guide(scene, frames, anchor, stop):
    start = anchor.frame_index
    if stop <= start or not eligible(anchor.nuscenes_category):
        return None
    try:
        clock = lambda i: frames[i].timestamp_us / 1e6

        def scan(i, b):
            return cloud(scene, frames[i], b)

        if policy.support(geom(anchor), scan(start, geom(anchor))).sum() < 6:
            return None
        j, reason, _ = policy.guide(
            geom(anchor), anchor.nuscenes_category, start, stop, clock, scan
        )
        if start < j <= stop:
            return dict(
                status="inspection_only",
                frame_index=j,
                elapsed_s=clock(j) - clock(start),
                reasons=[reason],
                engine="scan_guide",
            )
    except SCAN_ERRORS:
        return None


class Pair:
    def __init__(self, scene, frames, left, right, cat):
        self.scene, self.frames, self.cat = scene, frames, cat
        self.a, self.b = geom(left), geom(right)
        self.left, self.right = left.frame_index, right.frame_index
        p = cloud(scene, frames[self.left], self.a)
        q = cloud(scene, frames[self.right], self.b)
        if min(policy.support(self.a, p).sum(), policy.support(self.b, q).sum()) < 6:
            raise ValueError("Unsupported anchor")
        dt = self.seconds(self.left, self.right)
        if dt <= 0:
            raise ValueError("Invalid timestamps")
        self.state = v6.state(self.a, self.b, dt, p, q, cat)

    def seconds(self, i, j):
        return (self.frames[j].timestamp_us - self.frames[i].timestamp_us) / 1e6

    def compute(self, i, mode, prior=None):
        if mode == "forecast":
            # Causal path reads timestamps only after the last anchor.
            return numbers(
                v6.predict_unseen(
                    self.a, self.b, self.state, self.seconds(self.right, i), self.cat
                )
            )
        points = cloud(
            self.scene, self.frames[i], prior if mode == "interval" else self.b
        )
        if mode == "interval":
            x, status = v7.interval(
                prior,
                points,
                self.a,
                self.b,
                self.cat,
                self.state,
                self.seconds(self.left, i),
            )
        elif mode == "track" and i == self.right + 1:
            x, status = v6.update(
                self.a,
                self.b,
                self.state,
                self.seconds(self.right, i),
                self.cat,
                points,
            )
        else:
            raise ValueError("Invalid task or horizon")
        if status == "scan" and policy.support(x, points).sum() >= 6:
            return numbers(x)
        return None


def refine_specs(scene, frames, boxes, specs, mode):
    anchors = {
        b.frame_index: b
        for b in boxes
        if b.source == "keyframe" and b.review_state == "confirmed"
    }
    pairs = {}
    result = []
    for spec in specs:
        key = tuple(spec.source_anchors)
        cat = spec.nuscenes_category
        if len(key) != 2 or not eligible(cat) or not all(i in anchors for i in key):
            result.append(spec)
            continue
        try:
            if key not in pairs:
                pairs[key] = Pair(scene, frames, anchors[key[0]], anchors[key[1]], cat)
            candidate = pairs[key].compute(spec.frame_index, mode, geom(spec))
        except SCAN_ERRORS:
            candidate = None
        attrs = dict(spec.attributes)
        if candidate is None:
            attrs["lidar_assist"] = "baseline_fallback"
            result.append(replace(spec, attributes=attrs))
        else:
            attrs["lidar_assist"] = (
                "v7_interval" if mode == "interval" else "v6_forecast"
            )
            center, size, rotation = candidate
            result.append(
                replace(
                    spec,
                    center_xyz=center,
                    size_wlh=size,
                    rotation_wxyz=rotation,
                    attributes=attrs,
                )
            )
    return result


def track_hint(scene, frames, boxes, gaps, frame):
    """Only refine the first unreviewed forecast with its newly available scan."""
    i = frame.frame_index
    current = next((b for b in boxes if b.frame_index == i), None)
    if (
        not current
        or current.source != "propagated"
        or current.review_state == "reviewed_accepted"
        or not eligible(current.nuscenes_category)
    ):
        return None
    history = sorted(
        (
            b
            for b in boxes
            if b.source == "keyframe"
            and b.review_state == "confirmed"
            and b.frame_index < i
        ),
        key=lambda b: b.frame_index,
    )
    if len(history) < 2 or history[-1].frame_index != i - 1:
        return None
    left, right = history[-2:]
    if any(g.start_frame <= i and g.end_frame >= left.frame_index for g in gaps):
        return None
    try:
        pair = Pair(scene, frames, left, right, current.nuscenes_category)
        result = pair.compute(i, "track")
        if result:
            center, size, rotation = result
            xyz, q = box_global_to_lidar(
                center, rotation, frame.lidar_calib, frame.lidar_ego_pose
            )
            return dict(
                accepted=True,
                center=xyz,
                size=size,
                rotation=q,
                yaw=math.degrees(yaw_from_quat(q)),
                reason="Scan tracking V6",
            )
    except SCAN_ERRORS:
        return None


def review_hint(scene, frames, boxes, gaps, left, right):
    from .review import review

    a, b = left.frame_index, right.frame_index
    if b <= a + 1 or any(g.start_frame <= b and g.end_frame >= a for g in gaps):
        return None
    window = {box.frame_index: geom(box) for box in boxes if a <= box.frame_index <= b}
    try:
        i = review(a, b, window, lambda j, x: cloud(scene, frames[j], x))
    except SCAN_ERRORS:
        return None
    if i is not None:
        return dict(
            status="inspection_only",
            frame_index=i,
            elapsed_s=(frames[i].timestamp_us - frames[b].timestamp_us) / 1e6,
            reasons=["Review the interpolated segment before adding an anchor."],
            engine="v7_review",
        )

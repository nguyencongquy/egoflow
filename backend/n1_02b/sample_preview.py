"""Read-only scan matching for sparse synthetic LiDAR with repeated surface samples."""

from collections import Counter
from functools import lru_cache
from math import atan2, cos, dist, sin
from pathlib import Path

from .contract import (
    box_global_to_lidar,
    box_lidar_to_global,
    quat_from_yaw,
    yaw_from_quat,
)
from .nuscenes_mini import read_pcd_bin_xyz
from .store import BoxRecord, StoredFrame


class MatchLost(Exception):
    """Previously tracked surface disappeared or became ambiguous."""


@lru_cache(maxsize=40)
def _scan(path: Path, mtime_ns: int):
    return tuple(dict.fromkeys(read_pcd_bin_xyz(path)))


def _match(template, nearby):
    # Vote for horizontal translation, then fit a planar rigid transform to
    # unique correspondences. The sample simulator preserves return heights.
    votes = Counter()
    for x, y, z in template:
        for a, b, h in nearby:
            if abs(z - h) < 0.04 and (a - x) ** 2 + (b - y) ** 2 < 2.0**2:
                votes[round((a - x) * 5), round((b - y) * 5)] += 1
    if not votes:
        return None
    for (u, v), count in votes.most_common(5):
        if count < len(template) * 0.15:
            break
        match = _fit(template, nearby, u / 5, v / 5)
        if match is not None:
            return match
    return None


def _fit(template, nearby, dx, dy):
    pairs = []
    used = set()
    for x, y, z in template:
        close = min(
            (
                ((x + dx - a) ** 2 + (y + dy - b) ** 2, (a, b, h))
                for a, b, h in nearby
                if abs(z - h) < 0.04
            ),
            default=None,
        )
        if close and close[0] < 0.22**2 and close[1] not in used:
            used.add(close[1])
            pairs.append((x, y, *close[1][:2]))
    if len(pairs) < max(8, len(template) * 0.8):
        return None
    mx, my, ma, mb = (sum(col) / len(pairs) for col in zip(*pairs))
    cross = sum((x - mx) * (b - mb) - (y - my) * (a - ma) for x, y, a, b in pairs)
    dot = sum((x - mx) * (a - ma) + (y - my) * (b - mb) for x, y, a, b in pairs)
    angle = atan2(cross, dot)
    return (
        ma - cos(angle) * mx + sin(angle) * my,
        mb - sin(angle) * mx - cos(angle) * my,
        angle,
    )


def follow_sample(anchor: BoxRecord, frames: list[StoredFrame], root: Path, *, centers=None):
    """Follow one sample box through successive scans. Never read annotations."""
    first = frames[0]
    center, rotation = box_global_to_lidar(
        anchor.center_xyz, anchor.rotation_wxyz, first.lidar_calib, first.lidar_ego_pose
    )
    x, y, z = center
    yaw = yaw_from_quat(rotation)
    w, l, h = anchor.size_wlh
    for i, frame in enumerate(frames):
        if frame.frame_index != anchor.frame_index + i:
            return None
        path = root / frame.lidar_filename
        try:
            scan = _scan(path, path.stat().st_mtime_ns)
        except (OSError, ValueError):
            return None
        # Suppress road rings and keep the search local to the previous box.
        radius = (w * w + l * l) ** 0.5 / 2 + 2.3
        nearby = [
            (a - x, b - y, c)
            for a, b, c in scan
            if c > -frame.lidar_calib.translation_xyz[2] + 0.08
            and abs(c - z) < h / 2 + 0.25
            and (a - x) ** 2 + (b - y) ** 2 < radius**2
        ]
        if not i:
            cs, sn = cos(yaw), sin(yaw)
            template = [
                (a, b, c)
                for a, b, c in nearby
                if abs(cs * a + sn * b) < l / 2 + 0.25
                and abs(cs * b - sn * a) < w / 2 + 0.25
            ]
            if not 10 <= len(template) <= 100:
                return None
            for offsets, extent in (
                ([cs * a + sn * b for a, b, _ in template], l),
                ([cs * b - sn * a for a, b, _ in template], w),
            ):
                if min(offsets) > -0.22 * extent or max(offsets) < 0.22 * extent:
                    return None
            continue
        match = _match(template, nearby)
        if match is None:
            if i > 1:
                raise MatchLost
            return None
        dx, dy, angle = match
        x += dx
        y += dy
        yaw += angle
        cs, sn = cos(angle), sin(angle)
        template = [(cs * a - sn * b, sn * a + cs * b, c) for a, b, c in template]
        if centers is not None:
            centers.append(box_lidar_to_global(
                (x, y, z), quat_from_yaw(yaw), frame.lidar_calib, frame.lidar_ego_pose
            )[0])
    return box_lidar_to_global(
        (x, y, z), quat_from_yaw(yaw), frames[-1].lidar_calib, frames[-1].lidar_ego_pose
    )


def straight_sample_motion(left, right, frames, root):
    """Require every scan, including the far anchor, to support linear motion."""
    duration = right.timestamp_us - left.timestamp_us
    if duration <= 0 or len(frames) != right.frame_index - left.frame_index + 1:
        return False
    centers = []
    try:
        if follow_sample(left, frames, root, centers=centers) is None:
            return False
    except MatchLost:
        return False
    for frame, center in zip(frames[1:], centers):
        t = (frame.timestamp_us - left.timestamp_us) / duration
        expected = [a + t * (b - a) for a, b in zip(left.center_xyz, right.center_xyz)]
        if dist(center, expected) > 0.15:
            return False
    return True

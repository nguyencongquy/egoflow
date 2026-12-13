"""Transform a single recorded nuScenes scan to the global coordinate system."""

from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation


def rot(q):
    return Rotation.from_quat(np.roll(q, -1)).as_matrix()


def half(b):
    return np.array(b[1])[[1, 0, 2]] / 2


@lru_cache(12)
def _scan(path, transforms, mtime):
    points = np.fromfile(path, np.float32).reshape(-1, 5)[:, :3]
    for q, t in transforms:
        points = np.einsum("ni,ij->nj", points, rot(q).T) + t
    if not np.isfinite(points).all():
        raise ValueError("Invalid LiDAR scan")
    return points, cKDTree(points[:, :2])


def cloud(scene, frame, box):
    if not frame.lidar_filename or not frame.lidar_calib or not frame.lidar_ego_pose:
        raise ValueError("Missing LiDAR metadata")
    path = Path(scene.dataroot) / frame.lidar_filename
    transforms = tuple(
        (tuple(p.rotation_wxyz), tuple(p.translation_xyz))
        for p in (frame.lidar_calib, frame.lidar_ego_pose)
    )
    points, tree = _scan(path, transforms, path.stat().st_mtime_ns)
    return points[sorted(tree.query_ball_point(box[0][:2], 15))]

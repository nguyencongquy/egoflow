"""Deterministic sensor-backed acceptance and 100-track scale fixtures (software-behavior only).

Synthetic fixtures validate Studio software behavior, lifecycle isolation, counts, batch operations,
and round-trip fidelity only. They are strictly separated from real nuScenes benchmark evaluation.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import struct
from typing import Any

from n1_02b.contract import PoseTransform, box_global_to_lidar, quat_from_yaw, quat_rotate_vec
from n1_02b.production_contract import (
    AbsenceInterval,
    CanonicalBoxState,
    CategoryRecord,
    ProvenanceRecord,
    UncertaintyRecord,
)

ALL_23_NUSCENES_CATEGORIES: tuple[str, ...] = (
    "animal",
    "human.pedestrian.adult",
    "human.pedestrian.child",
    "human.pedestrian.construction_worker",
    "human.pedestrian.personal_mobility",
    "human.pedestrian.police_officer",
    "human.pedestrian.stroller",
    "human.pedestrian.wheelchair",
    "movable_object.barrier",
    "movable_object.debris",
    "movable_object.pushable_pullable",
    "movable_object.trafficcone",
    "static_object.bicycle_rack",
    "vehicle.bicycle",
    "vehicle.bus.bendy",
    "vehicle.bus.rigid",
    "vehicle.car",
    "vehicle.construction",
    "vehicle.emergency.ambulance",
    "vehicle.emergency.police",
    "vehicle.motorcycle",
    "vehicle.trailer",
    "vehicle.truck",
)

_DEFAULT_CALIB = PoseTransform(
    translation_xyz=(0.94, 0.0, 1.84),
    rotation_wxyz=(1.0, 0.0, 0.0, 0.0),
)


def _write_pcd_bin(path: Path, points: list[tuple[float, float, float, float, float]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    buf = bytearray(len(points) * 20)
    for i, rec in enumerate(points):
        struct.pack_into("<5f", buf, i * 20, *rec)
    path.write_bytes(bytes(buf))


def _box_surface_points_lidar(
    center_lidar: tuple[float, float, float],
    size_wlh: tuple[float, float, float],
    rot_lidar: tuple[float, float, float, float],
) -> list[tuple[float, float, float, float, float]]:
    w, l, h = size_wlh
    cx, cy, cz = center_lidar
    pts: list[tuple[float, float, float, float, float]] = []
    for sx in (-0.42, -0.21, 0.0, 0.21, 0.42):
        for sy in (-0.42, 0.0, 0.42):
            for sz in (-0.35, 0.0, 0.35):
                if abs(sx) < 0.4 and abs(sy) < 0.4 and abs(sz) < 0.3:
                    continue
                rx, ry, rz = quat_rotate_vec(rot_lidar, (sx * l, sy * w, sz * h))
                pts.append((cx + rx, cy + ry, cz + rz, 140.0, 8.0))
    return pts


def _ground_ring_points(num_rings: int = 8, num_angles: int = 36) -> list[tuple[float, float, float, float, float]]:
    pts: list[tuple[float, float, float, float, float]] = []
    for r_idx in range(1, num_rings + 1):
        rad = r_idx * 4.5
        for a_idx in range(num_angles):
            ang = 2.0 * math.pi * a_idx / num_angles
            pts.append((rad * math.cos(ang), rad * math.sin(ang), -1.84, 30.0, float(r_idx)))
    return pts


def build_acceptance_16f_fixture(out_dir: str | Path) -> dict[str, Any]:
    """Generate the deterministic 17-frame (F0..F16) WP3 acceptance dataset & scenario spec.

    Includes:
    - ``car-001`` (``vehicle.car``): F1..F16 steady straight + gentle curve
    - ``moto-001`` (``vehicle.motorcycle``): F2..F10
    - ``bike-mid-001`` (``vehicle.bicycle``): F5..F9 (appears ONLY between car F1 and F16 endpoints!)
    - ``ped-occ-001`` (``human.pedestrian.adult``): F2..F5, temporarily occluded/absent F6..F7, re-enters F8..F12
    - ``car-cross-A`` and ``car-cross-B`` (``vehicle.car``): F0..F16 crossing near F8
    """
    root = Path(out_dir).resolve()
    version = "v1.0-acceptance"
    table_dir = root / version
    lidar_dir = root / "samples" / "LIDAR_TOP"
    table_dir.mkdir(parents=True, exist_ok=True)
    lidar_dir.mkdir(parents=True, exist_ok=True)

    scene_token = "scene_accept_16f_0001"
    scene_name = "fixture-acceptance-16f"
    sensor_token = "sensor_lidar_top_accept"
    calib_token = "calib_lidar_top_accept"
    t0_us = 1_700_000_000_000_000
    dt_us = 500_000
    num_frames = 17  # F0..F16

    ego_poses: list[dict[str, Any]] = []
    samples: list[dict[str, Any]] = []
    sample_datas: list[dict[str, Any]] = []
    frame_meta: list[dict[str, Any]] = []

    for idx in range(num_frames):
        ts = t0_us + idx * dt_us
        stoken = f"sample_accept_{idx:04d}"
        ep_token = f"ep_accept_{idx:04d}"
        sd_token = f"sd_accept_{idx:04d}"
        ego_x = idx * 1.5
        ego_pose = PoseTransform(translation_xyz=(ego_x, 0.0, 0.0), rotation_wxyz=(1.0, 0.0, 0.0, 0.0))
        lidar_rel = f"samples/LIDAR_TOP/{scene_name}_F{idx:02d}.pcd.bin"

        ego_poses.append(
            {
                "token": ep_token,
                "timestamp": ts,
                "translation": list(ego_pose.translation_xyz),
                "rotation": list(ego_pose.rotation_wxyz),
            }
        )
        samples.append(
            {
                "token": stoken,
                "timestamp": ts,
                "scene_token": scene_token,
                "prev": f"sample_accept_{idx - 1:04d}" if idx > 0 else "",
                "next": f"sample_accept_{idx + 1:04d}" if idx < num_frames - 1 else "",
            }
        )
        sample_datas.append(
            {
                "token": sd_token,
                "sample_token": stoken,
                "ego_pose_token": ep_token,
                "calibrated_sensor_token": calib_token,
                "timestamp": ts,
                "fileformat": "pcd",
                "is_key_frame": True,
                "filename": lidar_rel,
                "prev": f"sd_accept_{idx - 1:04d}" if idx > 0 else "",
                "next": f"sd_accept_{idx + 1:04d}" if idx < num_frames - 1 else "",
            }
        )
        frame_meta.append(
            {
                "frame_index": idx,
                "sample_token": stoken,
                "timestamp_us": ts,
                "ego_pose": ego_pose,
                "lidar_rel": lidar_rel,
            }
        )

    # Build deterministic object trajectories in Global frame
    canonical_boxes: list[CanonicalBoxState] = []
    by_frame_boxes: dict[int, list[CanonicalBoxState]] = {i: [] for i in range(num_frames)}

    def _add_box(
        fidx: int,
        track_id: str,
        native_cat: str,
        proj_cls: str,
        xyz: tuple[float, float, float],
        wlh: tuple[float, float, float],
        yaw: float,
        *,
        confirmed: bool = False,
        source_kind: str = "detector_prelabel",
        review_state: str = "unreviewed_draft",
        granularity: str = "fine_confirmed",
        detector_track_id: str | None = None,
        visibility: str = "full",
    ) -> None:
        fm = frame_meta[fidx]
        box = CanonicalBoxState(
            scene_token=scene_token,
            sample_token=fm["sample_token"],
            frame_index=fidx,
            timestamp_us=fm["timestamp_us"],
            track_id=track_id,
            category=CategoryRecord(
                native_category=native_cat,
                project_class=proj_cls,
                granularity=granularity,
                needs_categorization=(granularity == "class_agnostic"),
            ),
            center_xyz=xyz,
            size_wlh=wlh,
            rotation_wxyz=quat_from_yaw(yaw),
            confirmed_anchor=confirmed,
            score=0.92 if not confirmed else None,
            visibility=visibility,
            provenance=ProvenanceRecord(
                source_kind=source_kind,
                review_state=review_state,
                detector_track_id=detector_track_id,
                method_requested="fixture",
                method_used="fixture",
            ),
            uncertainty=UncertaintyRecord(
                est_pass_prob_095=0.98 if confirmed else 0.90,
                calibration_support="calibrated",
                risk_score=0.05 if confirmed else 0.25,
            ),
        )
        canonical_boxes.append(box)
        by_frame_boxes[fidx].append(box)

    # 1. Car F1..F16
    for f in range(1, 17):
        t = (f - 1) * 0.5
        _add_box(
            f,
            "car-001",
            "vehicle.car",
            "car",
            (18.0 + 3.0 * t, 2.5, 0.86),
            (1.92, 4.62, 1.72),
            0.0,
            confirmed=(f in (1, 16)),
            source_kind="confirmed_anchor" if f in (1, 16) else "detector_prelabel",
            review_state="confirmed" if f in (1, 16) else "unreviewed_draft",
            detector_track_id="det-car-001",
        )

    # 2. Motorcycle F2..F10
    for f in range(2, 11):
        t = (f - 2) * 0.5
        _add_box(
            f,
            "moto-001",
            "vehicle.motorcycle",
            "motorcycle",
            (12.0 + 4.0 * t, -4.0 + 0.3 * t, 0.75),
            (0.80, 2.15, 1.50),
            math.atan2(0.3, 4.0),
            confirmed=(f in (2, 10)),
            source_kind="confirmed_anchor" if f in (2, 10) else "detector_prelabel",
            review_state="confirmed" if f in (2, 10) else "unreviewed_draft",
            detector_track_id="det-moto-001",
        )

    # 3. Third object appearing ONLY between endpoints (F5..F9)
    for f in range(5, 10):
        t = (f - 5) * 0.5
        _add_box(
            f,
            "bike-mid-001",
            "vehicle.bicycle",
            "bicycle",
            (25.0 + 1.4 * t, 8.5 - 0.6 * t, 0.70),
            (0.65, 1.75, 1.35),
            math.atan2(-0.6, 1.4),
            confirmed=False,
            source_kind="detector_prelabel",
            review_state="unreviewed_draft",
            detector_track_id="det-bike-mid",
        )

    # 4. Temporary occlusion (F2..F5 visible, F6..F7 occluded/absent, F8..F12 re-entry)
    for f in list(range(2, 6)) + list(range(8, 13)):
        t = (f - 2) * 0.5
        _add_box(
            f,
            "ped-occ-001",
            "human.pedestrian.adult",
            "pedestrian",
            (20.0 + 0.6 * t, -9.5 + 0.8 * t, 0.88),
            (0.68, 0.72, 1.76),
            math.atan2(0.8, 0.6),
            confirmed=(f in (2, 12)),
            source_kind="confirmed_anchor" if f in (2, 12) else "detector_prelabel",
            review_state="confirmed" if f in (2, 12) else "unreviewed_draft",
            detector_track_id="det-ped-occ-a" if f <= 5 else "det-ped-occ-b",
            visibility="partial" if f in (5, 8) else "full",
        )

    # 5. Two same-class vehicles crossing near F8 (different velocities and headings)
    for f in range(0, 17):
        s = (f - 8) * 0.5
        # car-cross-A travels +X at +4 m/s along y = -12 + 1.8*s
        _add_box(
            f,
            "car-cross-A",
            "vehicle.car",
            "car",
            (32.0 + 3.6 * s, -12.0 + 2.2 * s, 0.86),
            (1.90, 4.50, 1.68),
            math.atan2(2.2, 3.6),
            confirmed=(f in (0, 16)),
            source_kind="confirmed_anchor" if f in (0, 16) else "detector_prelabel",
            review_state="confirmed" if f in (0, 16) else "unreviewed_draft",
            detector_track_id="det-cross-A",
        )
        # car-cross-B travels perpendicular crossing near (32, -12) offset in time by 0.6 s
        _add_box(
            f,
            "car-cross-B",
            "vehicle.car",
            "car",
            (33.2 - 2.2 * s, -12.8 + 3.4 * s, 0.86),
            (1.96, 4.78, 1.74),
            math.atan2(3.4, -2.2),
            confirmed=(f in (0, 16)),
            source_kind="confirmed_anchor" if f in (0, 16) else "detector_prelabel",
            review_state="confirmed" if f in (0, 16) else "unreviewed_draft",
            detector_track_id="det-cross-B",
        )

    # Write synthetic LiDAR .pcd.bin files matching object geometry
    base_ground = _ground_ring_points()
    for fm in frame_meta:
        pts = list(base_ground)
        for bx in by_frame_boxes[fm["frame_index"]]:
            c_l, q_l = box_global_to_lidar(bx.center_xyz, bx.rotation_wxyz, _DEFAULT_CALIB, fm["ego_pose"])
            pts.extend(_box_surface_points_lidar(c_l, bx.size_wlh, q_l))
        _write_pcd_bin(root / fm["lidar_rel"], pts)

    # Write minimal sensor-only nuScenes JSON tables (NO sample_annotation.json!)
    (table_dir / "sensor.json").write_text(
        json.dumps([{"token": sensor_token, "channel": "LIDAR_TOP", "modality": "lidar"}], indent=2),
        encoding="utf-8",
    )
    (table_dir / "calibrated_sensor.json").write_text(
        json.dumps(
            [
                {
                    "token": calib_token,
                    "sensor_token": sensor_token,
                    "translation": list(_DEFAULT_CALIB.translation_xyz),
                    "rotation": list(_DEFAULT_CALIB.rotation_wxyz),
                    "camera_intrinsic": [],
                }
            ],
            indent=2,
        ),
        encoding="utf-8",
    )
    (table_dir / "ego_pose.json").write_text(json.dumps(ego_poses, indent=2), encoding="utf-8")
    (table_dir / "scene.json").write_text(
        json.dumps(
            [
                {
                    "token": scene_token,
                    "name": scene_name,
                    "description": "Deterministic 17-frame WP3 acceptance fixture (software verification only)",
                    "nbr_samples": num_frames,
                    "first_sample_token": samples[0]["token"],
                    "last_sample_token": samples[-1]["token"],
                }
            ],
            indent=2,
        ),
        encoding="utf-8",
    )
    (table_dir / "sample.json").write_text(json.dumps(samples, indent=2), encoding="utf-8")
    (table_dir / "sample_data.json").write_text(json.dumps(sample_datas, indent=2), encoding="utf-8")

    # Separate prelabel payload containing detector proposals (including intermediate birth & crossing)
    prelabel_items = [
        {
            "frame_index": b.frame_index,
            "sample_token": b.sample_token,
            "track_id": b.track_id,
            "class_name": b.category.project_class,
            "category_name": b.category.native_category,
            "frame": "global",
            "center_xyz": list(b.center_xyz),
            "size_wlh": list(b.size_wlh),
            "rotation_wxyz": list(b.rotation_wxyz),
            "score": b.score if b.score is not None else 0.95,
            "attributes": {
                "visibility": b.visibility,
                "detector_track_id": b.provenance.detector_track_id,
                "granularity": b.category.granularity,
            },
        }
        for b in canonical_boxes
    ]
    prelabels_path = root / "acceptance_prelabels.json"
    prelabels_path.write_text(json.dumps({"scenes": {scene_name: prelabel_items}}, indent=2), encoding="utf-8")

    absence_intervals = [
        AbsenceInterval(
            scene_token=scene_token,
            track_id="ped-occ-001",
            start_frame=6,
            end_frame=7,
            reason="temporary_occlusion",
            note="Pedestrian occluded between F5 and F8",
        )
    ]

    return {
        "dataroot": str(root),
        "version": version,
        "scene_token": scene_token,
        "scene_name": scene_name,
        "frame_count": num_frames,
        "prelabels_path": str(prelabels_path),
        "canonical_boxes": canonical_boxes,
        "absence_intervals": absence_intervals,
    }


def build_100_track_fixture(out_dir: str | Path) -> dict[str, Any]:
    """Generate a deterministic 100-track fixture spanning all 23 native + coarse + unknown categories."""
    root = Path(out_dir).resolve()
    version = "v1.0-scale100"
    table_dir = root / version
    lidar_dir = root / "samples" / "LIDAR_TOP"
    table_dir.mkdir(parents=True, exist_ok=True)
    lidar_dir.mkdir(parents=True, exist_ok=True)

    scene_token = "scene_scale_100_0001"
    scene_name = "fixture-scale-100tracks"
    sensor_token = "sensor_lidar_top_s100"
    calib_token = "calib_lidar_top_s100"
    t0_us = 1_700_001_000_000_000
    dt_us = 500_000
    num_frames = 6  # F0..F5

    ego_poses: list[dict[str, Any]] = []
    samples: list[dict[str, Any]] = []
    sample_datas: list[dict[str, Any]] = []
    base_ground = _ground_ring_points(num_rings=4, num_angles=24)

    for idx in range(num_frames):
        ts = t0_us + idx * dt_us
        stoken = f"sample_s100_{idx:04d}"
        ep_token = f"ep_s100_{idx:04d}"
        sd_token = f"sd_s100_{idx:04d}"
        lidar_rel = f"samples/LIDAR_TOP/{scene_name}_F{idx:02d}.pcd.bin"
        ego_poses.append(
            {
                "token": ep_token,
                "timestamp": ts,
                "translation": [idx * 1.0, 0.0, 0.0],
                "rotation": [1.0, 0.0, 0.0, 0.0],
            }
        )
        samples.append(
            {
                "token": stoken,
                "timestamp": ts,
                "scene_token": scene_token,
                "prev": f"sample_s100_{idx - 1:04d}" if idx > 0 else "",
                "next": f"sample_s100_{idx + 1:04d}" if idx < num_frames - 1 else "",
            }
        )
        sample_datas.append(
            {
                "token": sd_token,
                "sample_token": stoken,
                "ego_pose_token": ep_token,
                "calibrated_sensor_token": calib_token,
                "timestamp": ts,
                "fileformat": "pcd",
                "is_key_frame": True,
                "filename": lidar_rel,
                "prev": f"sd_s100_{idx - 1:04d}" if idx > 0 else "",
                "next": f"sd_s100_{idx + 1:04d}" if idx < num_frames - 1 else "",
            }
        )
        _write_pcd_bin(root / lidar_rel, base_ground)

    (table_dir / "sensor.json").write_text(
        json.dumps([{"token": sensor_token, "channel": "LIDAR_TOP", "modality": "lidar"}], indent=2),
        encoding="utf-8",
    )
    (table_dir / "calibrated_sensor.json").write_text(
        json.dumps(
            [
                {
                    "token": calib_token,
                    "sensor_token": sensor_token,
                    "translation": list(_DEFAULT_CALIB.translation_xyz),
                    "rotation": list(_DEFAULT_CALIB.rotation_wxyz),
                    "camera_intrinsic": [],
                }
            ],
            indent=2,
        ),
        encoding="utf-8",
    )
    (table_dir / "ego_pose.json").write_text(json.dumps(ego_poses, indent=2), encoding="utf-8")
    (table_dir / "scene.json").write_text(
        json.dumps(
            [
                {
                    "token": scene_token,
                    "name": scene_name,
                    "description": "Deterministic 100-track scale & all-category UI fixture (software behavior only)",
                    "nbr_samples": num_frames,
                    "first_sample_token": samples[0]["token"],
                    "last_sample_token": samples[-1]["token"],
                }
            ],
            indent=2,
        ),
        encoding="utf-8",
    )
    (table_dir / "sample.json").write_text(json.dumps(samples, indent=2), encoding="utf-8")
    (table_dir / "sample_data.json").write_text(json.dumps(sample_datas, indent=2), encoding="utf-8")

    # 100 distinct tracks covering all 23 native categories + coarse labels + class-agnostic + custom unknown
    extra_categories = (
        "pedestrian",
        "bus",
        "proposal.class_agnostic",
        "custom.autonomous_delivery_bot",
    )
    category_cycle = ALL_23_NUSCENES_CATEGORIES + extra_categories
    prelabel_items: list[dict[str, Any]] = []
    for t_idx in range(100):
        cat = category_cycle[t_idx % len(category_cycle)]
        tid = f"trk-{t_idx + 1:03d}"
        row = t_idx // 10
        col = t_idx % 10
        x0 = 10.0 + col * 6.5
        y0 = -28.0 + row * 6.0
        # Vary track lifetimes so visible-per-frame count != unique scene track count
        f_start = 0 if t_idx < 70 else 2
        f_end = 5 if t_idx < 85 else 3
        for f in range(f_start, f_end + 1):
            prelabel_items.append(
                {
                    "frame_index": f,
                    "sample_token": samples[f]["token"],
                    "track_id": tid,
                    "category_name": cat,
                    "frame": "global",
                    "center_xyz": [round(x0 + 0.4 * f, 4), round(y0, 4), 0.9],
                    "size_wlh": [1.8, 4.2, 1.6] if "vehicle." in cat else [0.8, 0.9, 1.5],
                    "rotation_wxyz": [1.0, 0.0, 0.0, 0.0],
                    "score": round(0.55 + 0.004 * (t_idx % 100), 3),
                }
            )

    prelabels_path = root / "scale100_prelabels.json"
    prelabels_path.write_text(json.dumps({"scenes": {scene_name: prelabel_items}}, indent=2), encoding="utf-8")

    return {
        "dataroot": str(root),
        "version": version,
        "scene_token": scene_token,
        "scene_name": scene_name,
        "frame_count": num_frames,
        "track_count": 100,
        "box_count": len(prelabel_items),
        "prelabels_path": str(prelabels_path),
        "categories_covered": sorted(set(category_cycle)),
    }

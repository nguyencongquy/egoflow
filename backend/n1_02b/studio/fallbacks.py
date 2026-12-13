"""Fallback segment risk estimation and foreground clustering."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Sequence

from n1_02b.contract import Vec3, box_global_to_lidar, quat_from_yaw, wrap_angle_rad, yaw_from_quat
from n1_02b.metrics import oriented_bev_iou
from n1_02b.nuscenes_mini import read_pcd_bin_xyz
from n1_02b.production_contract import CanonicalBoxState, CategoryRecord, ProvenanceRecord, UncertaintyRecord
from n1_02b.store import BoxRecord, StoredFrame

from .boxes import safe_class_spec

_US_TO_S = 1_000_000.0


def fallback_estimate_segment_uncertainty(
    left_box: BoxRecord,
    right_box: BoxRecord,
    seg_boxes: Sequence[BoxRecord],
    *,
    has_sensor_coverage: bool,
) -> UncertaintyRecord:
    """Observable label-free fallback uncertainty estimate used if gap_calibration is not yet loaded."""
    span_s = max(0.0, (right_box.timestamp_us - left_box.timestamp_us) / _US_TO_S)
    spec = safe_class_spec(left_box.nuscenes_category or left_box.class_name)
    family = getattr(spec, "family", "other")
    if family == "stationary":
        rec_gap = 10.0
    elif family == "road_vehicle":
        rec_gap = 4.0
    elif family == "vru":
        rec_gap = 2.0
    else:
        rec_gap = 2.0

    dyaw_deg = abs(
        math.degrees(
            wrap_angle_rad(
                yaw_from_quat(right_box.rotation_wxyz) - yaw_from_quat(left_box.rotation_wxyz)
            )
        )
    )
    disp_m = math.hypot(
        right_box.center_xyz[0] - left_box.center_xyz[0],
        right_box.center_xyz[1] - left_box.center_xyz[1],
    )
    speed = disp_m / span_s if span_s > 1e-3 else 0.0

    risk = 0.08
    reasons: list[str] = []
    if not has_sensor_coverage:
        risk = max(risk, 0.78)
        reasons.append("coverage_gap_no_sensor")
    if span_s > rec_gap:
        risk = max(risk, min(0.92, 0.35 + 0.08 * (span_s - rec_gap)))
        reasons.append(f"span_exceeds_recommended_gap_{rec_gap:.1f}s")
    if dyaw_deg > 18.0:
        risk = max(risk, min(0.88, 0.30 + dyaw_deg / 120.0))
        reasons.append(f"heading_change_{dyaw_deg:.0f}deg")
    if speed > 0.75 * float(spec.max_speed_mps):
        risk = max(risk, 0.65)
        reasons.append("high_speed")

    anchors = [b for b in seg_boxes if b.source == "keyframe"]
    if not anchors:
        risk = max(risk, 0.62)
        reasons.append("no_confirmed_anchors")

    if any(b.needs_categorization for b in seg_boxes):
        risk = max(risk, 0.88)
        reasons.append("needs_categorization")
    if any(b.visibility == "unknown" for b in seg_boxes):
        risk = max(risk, 0.72)
        reasons.append("unknown_visibility")
    if any(b.granularity == "detector_coarse" and b.review_state != "confirmed" for b in seg_boxes):
        risk = max(risk, 0.52)
        reasons.append("unconfirmed_coarse_class")

    drafts = [b for b in seg_boxes if b.source != "keyframe"]
    if not drafts:
        risk = min(risk, 0.15) if has_sensor_coverage and not any(b.visibility == "unknown" for b in seg_boxes) else risk

    est_prob: float | None = max(0.05, min(0.99, 1.0 - 0.85 * risk)) if has_sensor_coverage else None
    if not has_sensor_coverage:
        cal_support = "no_sensor_support"
    elif family == "other" or left_box.granularity in ("class_agnostic", "custom_unknown"):
        cal_support = "insufficient_evidence"
    elif risk >= 0.55:
        cal_support = "high_risk"
    else:
        cal_support = "calibrated"

    # Pick highest-value suggested review frame inside segment
    suggested: int | None = None
    unk = [b.frame_index for b in seg_boxes if b.visibility == "unknown"]
    nc = [b.frame_index for b in seg_boxes if b.needs_categorization]
    unrev = [b.frame_index for b in seg_boxes if b.review_state in ("unreviewed_draft", "needs_categorization")]
    if nc:
        suggested = nc[len(nc) // 2]
    elif unk:
        suggested = unk[0]
    elif unrev:
        suggested = unrev[len(unrev) // 2]
    elif seg_boxes:
        suggested = seg_boxes[len(seg_boxes) // 2].frame_index

    return UncertaintyRecord(
        est_pass_prob_095=round(est_prob, 4) if est_prob is not None else None,
        calibration_support=cal_support,
        risk_score=round(max(0.0, min(1.0, risk)), 4),
        risk_reasons=tuple(dict.fromkeys(reasons)),
        recommended_max_gap_s=rec_gap,
        suggested_review_frame=suggested,
    )


def fallback_cluster_lidar_proposals(
    frame: StoredFrame,
    pcd_path: Path,
    existing_boxes: Sequence[BoxRecord],
    *,
    ground_z_offset: float = -1.55,
    voxel_m: float = 0.55,
    min_points: int = 8,
    max_proposals: int = 40,
) -> dict[str, Any]:
    """Pure-stdlib 3D grid connected-component foreground clusterer fallback."""
    pts = read_pcd_bin_xyz(pcd_path, stride=1)
    fg_pts: list[Vec3] = []
    cells: dict[tuple[int, int], list[Vec3]] = {}
    for x, y, z in pts:
        if z < ground_z_offset or z > 2.8:
            continue
        r = math.hypot(x, y)
        if r < 2.2 or r > 65.0:
            continue
        fg_pts.append((x, y, z))
        key = (int(math.floor(x / voxel_m)), int(math.floor(y / voxel_m)))
        cells.setdefault(key, []).append((x, y, z))

    visited: set[tuple[int, int]] = set()
    clusters: list[list[Vec3]] = []
    for cell in cells:
        if cell in visited:
            continue
        stack = [cell]
        visited.add(cell)
        comp: list[Vec3] = []
        while stack:
            cx, cy = stack.pop()
            comp.extend(cells[(cx, cy)])
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    if dx == 0 and dy == 0:
                        continue
                    nb = (cx + dx, cy + dy)
                    if nb in cells and nb not in visited:
                        visited.add(nb)
                        stack.append(nb)
        clusters.append(comp)

    existing_lidar: list[tuple[Vec3, Vec3, QuatWXYZ]] = []
    for eb in existing_boxes:
        c_l, q_l = box_global_to_lidar(eb.center_xyz, eb.rotation_wxyz, frame.lidar_calib, frame.lidar_ego_pose)
        existing_lidar.append((c_l, eb.size_wlh, q_l))

    proposals: list[CanonicalBoxState] = []
    sparse_count = 0
    dup_suppressed = 0
    merged_candidates = 0

    for idx_c, comp in enumerate(sorted(clusters, key=len, reverse=True)):
        if len(comp) < min_points:
            sparse_count += 1
            continue
        xs = [p[0] for p in comp]
        ys = [p[1] for p in comp]
        zs = [p[2] for p in comp]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        min_z, max_z = min(zs), max(zs)
        lx = max(0.45, max_x - min_x)
        ly = max(0.45, max_y - min_y)
        lz = max(0.45, max_z - min_z)
        if lx > 16.0 or ly > 16.0 or lz > 5.0:
            merged_candidates += 1
            continue
        c_l: Vec3 = (0.5 * (min_x + max_x), 0.5 * (min_y + max_y), 0.5 * (min_z + max_z))
        # Align length along larger horizontal axis
        if lx >= ly:
            size_wlh: Vec3 = (ly, lx, lz)
            yaw_l = 0.0
        else:
            size_wlh = (lx, ly, lz)
            yaw_l = 0.5 * math.pi
        q_l = quat_from_yaw(yaw_l)

        overlaps_existing = False
        for ec, es, eq in existing_lidar:
            dist = math.hypot(c_l[0] - ec[0], c_l[1] - ec[1])
            if dist <= 1.2 or oriented_bev_iou(c_l, size_wlh, q_l, ec, es, eq) >= 0.15:
                overlaps_existing = True
                break
        if overlaps_existing:
            dup_suppressed += 1
            continue

        prop = CanonicalBoxState.from_lidar_pose(
            scene_token=frame.scene_token,
            sample_token=frame.sample_token,
            frame_index=frame.frame_index,
            timestamp_us=frame.timestamp_us,
            track_id=f"prop-f{frame.frame_index:03d}-{idx_c:02d}",
            category=CategoryRecord(
                native_category="proposal.class_agnostic",
                project_class="unknown_object",
                granularity="class_agnostic",
                needs_categorization=True,
                parent_coarse_label=None,
            ),
            center_lidar_xyz=c_l,
            size_wlh=size_wlh,
            rotation_lidar_wxyz=q_l,
            calibrated_sensor=frame.lidar_calib,
            ego_pose=frame.lidar_ego_pose,
            confirmed_anchor=False,
            score=min(0.95, 0.35 + 0.01 * len(comp)),
            visibility="full",
            provenance=ProvenanceRecord(
                source_kind="lidar_proposal",
                review_state="needs_categorization",
                method_requested="class_agnostic_grid_cluster",
                method_used="class_agnostic_grid_cluster",
            ),
            uncertainty=UncertaintyRecord(
                est_pass_prob_095=None,
                calibration_support="insufficient_evidence",
                risk_score=0.88,
                risk_reasons=("needs_categorization", "class_agnostic_lidar_proposal"),
                suggested_review_frame=frame.frame_index,
                lidar_point_count=len(comp),
            ),
            attributes={
                "granularity": "class_agnostic",
                "needs_categorization": True,
                "review_state": "needs_categorization",
                "lidar_point_count": len(comp),
            },
        )
        proposals.append(prop)
        if len(proposals) >= max_proposals:
            break

    return {
        "proposals": proposals,
        "diagnostics": {
            "points_processed": len(pts),
            "foreground_points": len(fg_pts),
            "point_sparsity_count": sparse_count,
            "merged_cluster_candidates": merged_candidates,
            "duplicate_suppressed_count": dup_suppressed,
            "proposal_count": len(proposals),
        },
    }

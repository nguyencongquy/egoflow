"""Convert stored boxes to canonical model inputs and per-frame API payloads."""

from __future__ import annotations

import math
from typing import Any

from n1_02b import taxonomy
from n1_02b.contract import box_global_to_lidar, quat_normalize, yaw_from_quat
from n1_02b.io_formats import resolve_category_lossless
from n1_02b.production_contract import (
    TAXONOMY_VERSION,
    CanonicalBoxState,
    CategoryRecord,
    ProvenanceRecord,
    UncertaintyRecord,
)
from n1_02b.store import BoxRecord, StoredFrame


def safe_class_spec(category_or_class: str) -> Any:
    getter = getattr(taxonomy, "get_native_class_spec", None)
    if callable(getter):
        return getter(category_or_class)
    try:
        return taxonomy.get_class_spec(category_or_class)
    except Exception:
        return taxonomy.ClassSpec(
            name=str(category_or_class or "custom"),
            label=str(category_or_class or "Custom"),
            nuscenes_category=str(category_or_class or "custom"),
            default_size_wlh=(1.2, 1.8, 1.5),
            rigid=False,
            max_speed_mps=20.0,
            color="#cbd5e1",
        )


def categories_compatible(cat_a: str, cat_b: str) -> bool:
    fn = getattr(taxonomy, "are_categories_compatible", None)
    if callable(fn):
        try:
            return bool(fn(cat_a, cat_b))
        except Exception:
            pass
    ra = resolve_category_lossless(cat_a)
    rb = resolve_category_lossless(cat_b)
    if ra.granularity == "class_agnostic" or rb.granularity == "class_agnostic":
        return True
    if ra.native_category == rb.native_category or ra.project_class == rb.project_class:
        return True
    return False


def box_to_canonical(box: BoxRecord) -> CanonicalBoxState:
    cat = CategoryRecord(
        native_category=box.nuscenes_category,
        project_class=box.class_name,
        granularity=box.granularity,
        needs_categorization=box.needs_categorization,
        parent_coarse_label=box.attributes.get("parent_coarse_label"),
    )
    prov_d = box.provenance
    prov = ProvenanceRecord(
        source_kind=str(prov_d.get("source_kind") or "confirmed_anchor"),
        review_state=box.review_state,
        detector_track_id=box.detector_track_id,
        model_id=prov_d.get("model_id"),
        checkpoint_sha256=prov_d.get("checkpoint_sha256"),
        input_sha256=prov_d.get("input_sha256"),
        taxonomy_version=str(prov_d.get("taxonomy_version") or TAXONOMY_VERSION),
        method_requested=str(prov_d.get("method_requested") or box.method_used),
        method_used=str(prov_d.get("method_used") or box.method_used),
        fallback_reason=prov_d.get("fallback_reason"),
        anchor_frame_indices=tuple(int(i) for i in prov_d.get("anchor_frame_indices", box.source_anchors)),
        anchor_timestamps_us=tuple(int(t) for t in prov_d.get("anchor_timestamps_us", ())),
        prediction_version_id=prov_d.get("prediction_version_id"),
    )
    unc_d = box.uncertainty
    unc = UncertaintyRecord.from_dict(unc_d) if unc_d else UncertaintyRecord()
    return CanonicalBoxState(
        scene_token=box.scene_token,
        sample_token=box.sample_token,
        frame_index=box.frame_index,
        timestamp_us=box.timestamp_us,
        track_id=box.track_id,
        category=cat,
        center_xyz=box.center_xyz,
        size_wlh=box.size_wlh,
        rotation_wxyz=quat_normalize(box.rotation_wxyz),
        confirmed_anchor=(box.source == "keyframe"),
        score=box.score,
        visibility=box.visibility,
        provenance=prov,
        uncertainty=unc,
        attributes=dict(box.attributes),
    )


def serialize_box_for_frame(box: BoxRecord, frame: StoredFrame) -> dict[str, Any]:
    c_lidar, q_lidar = box_global_to_lidar(
        box.center_xyz,
        box.rotation_wxyz,
        frame.lidar_calib,
        frame.lidar_ego_pose,
    )
    rs = box.review_state
    return {
        "box_id": box.box_id,
        "scene_token": box.scene_token,
        "sample_token": box.sample_token,
        "frame_index": box.frame_index,
        "timestamp_us": box.timestamp_us,
        "track_id": box.track_id,
        "class_name": box.class_name,
        "nuscenes_category": box.nuscenes_category,
        "granularity": box.granularity,
        "needs_categorization": box.needs_categorization,
        "source": box.source,
        "review_state": rs,
        "is_reviewed": rs in ("confirmed", "reviewed_accepted"),
        "visibility": box.visibility,
        "detector_track_id": box.detector_track_id,
        "method_used": box.method_used,
        "center_xyz": [float(v) for v in box.center_xyz],
        "size_wlh": [float(v) for v in box.size_wlh],
        "rotation_wxyz": [float(v) for v in box.rotation_wxyz],
        "center_lidar_xyz": [float(v) for v in c_lidar],
        "rotation_lidar_wxyz": [float(v) for v in q_lidar],
        "yaw_lidar_deg": round(math.degrees(yaw_from_quat(q_lidar)), 4),
        "score": box.score,
        "provenance": box.provenance,
        "uncertainty": box.uncertainty,
        "attributes": dict(box.attributes),
        "source_anchors": list(box.source_anchors),
        "updated_by": box.updated_by,
        "updated_at_utc": box.updated_at_utc,
    }

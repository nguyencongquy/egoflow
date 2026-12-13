"""Label-free review advice for the assisted Studio workflow."""
from __future__ import annotations

import math
from collections.abc import Sequence

from .contract import wrap_angle_rad, yaw_from_quat
from .store import BoxRecord, StoredFrame
from .motion_adapters import classify_category_family


def endpoint_provenance(box: BoxRecord) -> str:
    """Read stored lineage, without the legacy BoxRecord.provenance defaults."""
    provenance = box.attributes.get("provenance")
    if not isinstance(provenance, dict):
        return "missing_endpoint_provenance"
    if (
        box.source == "keyframe"
        and box.attributes.get("research_seed") is not True
        and box.review_state == "confirmed"
        and not box.needs_categorization
        and provenance.get("source_kind") == "confirmed_anchor"
        and provenance.get("method_used") == "manual"
        and box.attributes.get("human_edited") is True
    ):
        return "human_confirmed"
    return "untrusted_endpoint_provenance"


def suggest_check_frame(
    history: Sequence[BoxRecord],
    future_frames: Sequence[StoredFrame],
    *,
    supported: bool,
    calibrated_gap_s: float | None,
) -> dict:
    """Suggest an inspection only; no label creation, acceptance, or future geometry."""
    if not history or not future_frames:
        return {"status": "insufficient_evidence", "reasons": ["no_future_frame_or_anchor"]}
    last = history[-1]
    if not supported or len(history) < 2:
        return {"status": "insufficient_evidence", "reasons": ["one_anchor_or_missing_sensor_support"]}
    prior = history[-2]
    if any(endpoint_provenance(b) != "human_confirmed" for b in (prior, last)):
        return {"status": "insufficient_evidence", "reasons": ["need_two_human_confirmed_anchors"]}
    elapsed = (last.timestamp_us - prior.timestamp_us) / 1e6
    if elapsed <= 0:
        return {"status": "insufficient_evidence", "reasons": ["invalid_timestamps"]}
    speed = math.dist(prior.center_xyz, last.center_xyz) / elapsed
    yaw = abs(math.degrees(wrap_angle_rad(yaw_from_quat(last.rotation_wxyz) - yaw_from_quat(prior.rotation_wxyz))))
    family = classify_category_family(last.nuscenes_category)
    size_drift = max(abs(x - y) for x, y in zip(prior.size_wlh, last.size_wlh))
    reasons = []
    if family == "vru":
        reasons.append("small_actor")
    if yaw / elapsed >= 6:
        reasons.append("heading_change")
    if size_drift > 0.10:
        reasons.append("size_change")
    if last.visibility != "full" or prior.visibility != "full":
        reasons.append("limited_visibility")
    acceleration = None
    if len(history) >= 3 and endpoint_provenance(history[-3]) == "human_confirmed":
        older = history[-3]
        dt = (prior.timestamp_us - older.timestamp_us) / 1e6
        if dt > 0:
            acceleration = (speed - math.dist(older.center_xyz, prior.center_xyz) / dt) / ((elapsed + dt) / 2)
            if abs(acceleration) >= 1:
                reasons.append("speed_change")
    if reasons:
        horizon_s = 0.65
    elif speed < 0.25 and calibrated_gap_s is not None:
        # Historical two-anchor calibration only caps an inspection budget.
        horizon_s = min(4.0, max(0.5, calibrated_gap_s * 0.5))
        reasons.append("slow_with_historical_support")
    else:
        horizon_s = min(1.5, max(0.5, 3.0 / max(speed, 0.1)))
        reasons.append("observed_motion_review_budget")
    eligible = [f for f in future_frames if 0 < (f.timestamp_us - last.timestamp_us) / 1e6 <= horizon_s]
    frame = eligible[-1] if eligible else future_frames[0]
    return {
        "status": "inspection_only",
        "frame_index": frame.frame_index,
        "elapsed_s": (frame.timestamp_us - last.timestamp_us) / 1e6,
        "anchor_frames": [prior.frame_index, last.frame_index],
        "speed_m_s": speed,
        "yaw_rate_deg_s": yaw / elapsed,
        "acceleration_m_s2": acceleration,
        "reasons": reasons,
    }

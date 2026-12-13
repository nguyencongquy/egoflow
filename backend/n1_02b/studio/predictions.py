"""Calculate frame previews and plan track changes without writing to SQLite."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any, Sequence

from n1_02b.propagate import (
    BOUNDED_EXTRAPOLATION_METHOD,
    PropagatedBoxSpec,
    bounded_extrapolation_window,
    compute_bounded_extrapolation,
    compute_track_interpolation,
)
from n1_02b.sample_preview import MatchLost, follow_sample
from n1_02b.store import AbsenceIntervalRecord, BoxRecord, SceneRecord, StoredFrame

from .boxes import serialize_box_for_frame


def frame_previews(
    frame: StoredFrame,
    all_boxes: Sequence[BoxRecord],
    stored_tracks: set[str],
    absences: Sequence[AbsenceIntervalRecord],
    frames: list[StoredFrame],
    sample_root: Path | None,
) -> list[dict[str, Any]]:
    anchors: dict[str, BoxRecord] = {}
    confirmed_counts: dict[str, int] = {}
    for box in all_boxes:
        if box.source == "keyframe" and box.review_state == "confirmed":
            confirmed_counts[box.track_id] = confirmed_counts.get(box.track_id, 0) + 1
        if (
            box.track_id in stored_tracks
            or box.frame_index >= frame.frame_index
            or box.source != "keyframe"
            or box.review_state != "confirmed"
        ):
            continue
        previous = anchors.get(box.track_id)
        if previous is None or previous.frame_index < box.frame_index:
            anchors[box.track_id] = box

    previews = []
    for track_id, anchor in sorted(anchors.items()):
        if sample_root is None and confirmed_counts[track_id] != 1:
            continue
        if any(
            ab.track_id == track_id
            and ab.start_frame <= frame.frame_index
            and (ab.contains(frame.frame_index) if ab.reason == "deleted_box" else ab.end_frame >= anchor.frame_index)
            for ab in absences
        ):
            continue
        # Keep the existing world-frame hold for real data. Only the
        # synthetic cruise scans have repeatable surface correspondences.
        pose = None
        if sample_root is not None:
            window = frames[anchor.frame_index:frame.frame_index + 1]
            if window and window[-1].frame_index == frame.frame_index:
                try:
                    pose = follow_sample(anchor, window, sample_root)
                except MatchLost:
                    continue
        candidate = replace(anchor, center_xyz=pose[0], rotation_wxyz=pose[1]) if pose else anchor
        preview = serialize_box_for_frame(candidate, frame)
        preview.update(
            box_id=None,
            sample_token=frame.sample_token,
            frame_index=frame.frame_index,
            timestamp_us=frame.timestamp_us,
            source="preview",
            review_state="unreviewed_draft",
            is_reviewed=False,
            method_used="sample_scan_match" if pose else "hold",
            score=None,
            provenance={"source_kind": "sample_scan_preview" if pose else "ego_pose_preview"},
            uncertainty={},
            attributes={},
            source_anchors=[anchor.frame_index],
            updated_by=None,
            updated_at_utc=None,
        )
        previews.append(preview)
    return previews


def frame_tail_status(
    frames: Sequence[StoredFrame],
    boxes: Sequence[BoxRecord],
    absences: Sequence[AbsenceIntervalRecord],
) -> dict[str, dict[str, Any]]:
    anchors: dict[str, list[BoxRecord]] = {}
    tails: dict[str, list[BoxRecord]] = {}
    for box in boxes:
        if box.source == "keyframe" and box.review_state == "confirmed":
            anchors.setdefault(box.track_id, []).append(box)
        elif box.source == "propagated" and box.method_used == BOUNDED_EXTRAPOLATION_METHOD:
            tails.setdefault(box.track_id, []).append(box)

    status = {}
    for track_id, keyframes in anchors.items():
        if len(keyframes) < 2:
            status[track_id] = {"frames": [], "reason": "needs_anchors"}
            continue
        previous, last = sorted(keyframes, key=lambda box: box.frame_index)[-2:]
        source_anchors = (previous.frame_index, last.frame_index)
        eligible, reason = bounded_extrapolation_window(frames, previous, last, absences)
        matching_tail = [box for box in tails.get(track_id, []) if tuple(box.source_anchors) == source_anchors]
        persisted = sorted(box.frame_index for box in matching_tail if box.review_state != "reviewed_accepted")
        reviewed = sorted(box.frame_index for box in matching_tail if box.review_state == "reviewed_accepted")
        status[track_id] = {
            "anchors": source_anchors,
            "frames": persisted,
            "reviewed_frames": reviewed,
            "reason": "obstructed" if eligible and not persisted else reason,
        }
    return status


def plan_track_predictions(
    scene: SceneRecord,
    frames: Sequence[StoredFrame],
    tboxes: Sequence[BoxRecord],
    absences: Sequence[AbsenceIntervalRecord],
    *,
    edited_frame_index: int | None = None,
    extrapolation_end: int | None = None,
    force_interpolation: bool = False,
) -> tuple[list[PropagatedBoxSpec], list[int], list[int]]:
    to_upsert, to_delete = [], []
    if scene.auto_interpolate or force_interpolation:
        to_upsert, to_delete = compute_track_interpolation(
            frames,
            tboxes,
            curve_mode=scene.curve_mode,
            sample_root=Path(scene.dataroot) if scene.scene_token == "sample-scene-0002" and scene.dataroot else None,
            overwrite_prelabels=True,
            absence_intervals=absences,
            edited_frame_index=edited_frame_index,
        )
    extrapolated = compute_bounded_extrapolation(frames, tboxes, absences, end_frame=extrapolation_end)
    from n1_02b.lidar_assist import enabled
    if scene.curve_mode == "auto" and enabled(scene):
        from egoflow_lidar.runtime import refine_specs
        to_upsert = refine_specs(scene, frames, tboxes, to_upsert, "interval")
        extrapolated = refine_specs(scene, frames, tboxes, extrapolated, "forecast")
    predicted = {spec.frame_index for spec in extrapolated}
    previous = {
        b.frame_index: b for b in tboxes
        if b.source == "propagated" and b.method_used == BOUNDED_EXTRAPOLATION_METHOD
        and b.review_state != "reviewed_accepted"
    }
    stale = sorted(previous.keys() - predicted)
    for spec in extrapolated:
        old = previous.get(spec.frame_index)
        if old is None or (
            old.center_xyz, old.size_wlh, old.rotation_wxyz, old.source_anchors,
            old.class_name, old.nuscenes_category, old.visibility,
        ) != (
            spec.center_xyz, spec.size_wlh, spec.rotation_wxyz, spec.source_anchors,
            spec.class_name, spec.nuscenes_category, spec.attributes["visibility"],
        ):
            to_upsert.append(spec)
    return to_upsert, to_delete, stale

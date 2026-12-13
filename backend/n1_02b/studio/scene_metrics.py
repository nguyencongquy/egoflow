"""Review counts and operator time derived from stored scene records."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Sequence

from n1_02b.store import AuditEventRecord, BoxRecord, QaIssueRecord


def _parse_utc(ts: str) -> datetime:
    text = ts.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_review_summary(boxes: Sequence[BoxRecord]) -> dict[str, int]:
    counts: dict[str, int] = {
        "confirmed": 0,
        "reviewed_accepted": 0,
        "unreviewed_draft": 0,
        "needs_categorization": 0,
        "rejected": 0,
        "absent": 0,
        "reviewed_total": 0,
        "draft_total": 0,
    }
    for b in boxes:
        rs = b.review_state
        if rs in counts:
            counts[rs] += 1
        if rs in ("confirmed", "reviewed_accepted"):
            counts["reviewed_total"] += 1
        elif rs in ("unreviewed_draft", "needs_categorization"):
            counts["draft_total"] += 1
    return counts


def class_counts_unique_tracks(boxes: Sequence[BoxRecord]) -> dict[str, int]:
    """Count unique track IDs per native category across the scene."""
    by_cat: dict[str, set[str]] = {}
    for b in boxes:
        by_cat.setdefault(b.nuscenes_category, set()).add(b.track_id)
    return {cat: len(tids) for cat, tids in sorted(by_cat.items())}


def visible_counts_for_boxes(boxes: Sequence[BoxRecord]) -> dict[str, int]:
    """Count visible boxes per native category on a single frame."""
    counts: dict[str, int] = {}
    for b in boxes:
        if b.visibility == "absent":
            continue
        counts[b.nuscenes_category] = counts.get(b.nuscenes_category, 0) + 1
    return dict(sorted(counts.items()))


def compute_scene_metrics(
    events: Sequence[AuditEventRecord],
    boxes: Sequence[BoxRecord],
    issues: Sequence[QaIssueRecord],
    *,
    idle_gap_s: float = 60.0,
) -> dict[str, Any]:
    """Compute box source breakdown, review counts, open issues, and role-split active working time."""
    tracks: set[str] = set()
    by_source = {"keyframe": 0, "interpolated": 0, "propagated": 0, "prelabel": 0}
    for b in boxes:
        tracks.add(b.track_id)
        if b.source in by_source:
            by_source[b.source] += 1

    total = len(boxes)
    open_issues = sum(1 for i in issues if i.status == "open")
    open_blockers = sum(1 for i in issues if i.status == "open" and i.severity == "blocker")
    rev_summary = compute_review_summary(boxes)

    work_events = [e for e in events if e.role in ("labeler", "reviewer")]
    ordered = sorted(work_events, key=lambda e: (_parse_utc(e.timestamp_utc), e.event_id))

    elapsed_s = 0.0
    active_s = 0.0
    labeler_active_s = 0.0
    reviewer_active_s = 0.0
    labeler_events = sum(1 for e in ordered if e.role == "labeler")
    reviewer_events = sum(1 for e in ordered if e.role == "reviewer")

    if len(ordered) >= 2:
        stamps = [_parse_utc(e.timestamp_utc) for e in ordered]
        elapsed_s = max(0.0, (stamps[-1] - stamps[0]).total_seconds())
        for idx in range(1, len(ordered)):
            gap = max(0.0, (stamps[idx] - stamps[idx - 1]).total_seconds())
            if gap <= idle_gap_s:
                active_s += gap
                if ordered[idx].role == "labeler":
                    labeler_active_s += gap
                elif ordered[idx].role == "reviewer":
                    reviewer_active_s += gap

    return {
        "total_boxes": total,
        "track_count": len(tracks),
        "keyframe_count": by_source["keyframe"],
        "interpolated_count": by_source["interpolated"],
        "propagated_count": by_source["propagated"],
        "prelabel_count": by_source["prelabel"],
        "reviewed_accepted_count": rev_summary["reviewed_accepted"],
        "unreviewed_draft_count": rev_summary["unreviewed_draft"],
        "needs_categorization_count": rev_summary["needs_categorization"],
        "keyframe_ratio": round(by_source["keyframe"] / total, 4) if total > 0 else 0.0,
        "open_issues": open_issues,
        "open_blockers": open_blockers,
        "elapsed_s": round(elapsed_s, 3),
        "active_s": round(active_s, 3),
        "labeler_active_s": round(labeler_active_s, 3),
        "reviewer_active_s": round(reviewer_active_s, 3),
        "labeler_events": labeler_events,
        "reviewer_events": reviewer_events,
    }

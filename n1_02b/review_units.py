"""Segment-level review units for the QC panel (P3).

A raw Auto-QC pass emits one warning per (detector, frame). A labeler looking at
a jittering or mis-aligned track therefore sees a dozen near-identical rows and
has to decide, row by row, that they are one problem. This module groups the
warnings the operator can act on together into *review units*: one card per
(track, defect family, contiguous span) with a representative frame, the frame
interval it covers, and every underlying warning kept intact for drill-in.

Two rules are deliberately conservative:

* Identity / duplicate / missing-annotation warnings are **mandatory** and are
  never merged across codes or spans — a unit is a single warning. They also
  never absorb or get absorbed by geometry units.
* Grouping never removes or rewrites a warning. ``unit["warnings"]`` holds the
  original dicts, so "one card" is a navigation aid, not evidence that every
  frame in the span was inspected. Counting opened frames remains the only
  honest workload measure (see ``reviewed_frames_for_80pct_capture``).

``group_warning_groups`` accepts input from either source: raw per-frame warnings
or ``quality._group_warnings`` groups (which carry ``start_frame_index`` /
``end_frame_index`` and a nested ``warnings`` list). Both are normalized to the
same unit shape.
"""

from __future__ import annotations

import hashlib
from typing import Any, Iterable, Mapping, Sequence

MANDATORY_CODES = frozenset(
    {
        "identity_switch",
        "incorrect_merge",
        "duplicate_object",
        "missing_annotation",
    }
)

# Defects that share a root cause and a repair action when they hit the same track
# over the same span. Merging inside a family keeps the card's advice unambiguous.
_FAMILY_BY_CODE = {
    "geometric_misalignment_xy": "pose_xy",
    "vertical_misalignment_z": "pose_z",
    "incorrect_yaw": "yaw",
    "dimension_inconsistency": "dimensions",
    "implausible_trajectory": "kinematics",
    "unsupported_propagation": "propagation",
    "occlusion_disappearance_error": "visibility",
    "inconsistent_camera_projection": "camera",
}

_SEVERITY_RANK = {"error": 0, "high": 0, "warning": 1, "medium": 1, "info": 2, "low": 2}


def _risk(w: Mapping[str, Any]) -> float:
    try:
        return float(w.get("risk_score"))
    except (TypeError, ValueError):
        sev = str(w.get("severity") or "").lower()
        return 1.0 if sev in ("error", "high") else 0.6


def _severity_rank(w: Mapping[str, Any]) -> int:
    return _SEVERITY_RANK.get(str(w.get("severity") or "").lower(), 3)


def _spans(item: Mapping[str, Any]) -> tuple[int, int]:
    if isinstance(item.get("start_frame_index"), int) and isinstance(item.get("end_frame_index"), int):
        return int(item["start_frame_index"]), int(item["end_frame_index"])
    f = int(item.get("frame_index", 0))
    return f, f


def _leaf_warnings(item: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    nested = item.get("warnings")
    if isinstance(nested, (list, tuple)) and nested:
        return [w for w in nested if isinstance(w, Mapping)]
    return [item]


def _stable_unit_id(track: str | None, start: int, end: int, codes: Sequence[str]) -> str:
    raw = f"{track or '__scene__'}|{start}|{end}|{','.join(sorted(codes))}"
    return "ru_" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def build_review_units(
    items: Iterable[Mapping[str, Any]],
    *,
    max_gap_frames: int = 1,
) -> list[dict[str, Any]]:
    """Group QC warnings (raw or pre-grouped) into operator-facing review units.

    ``max_gap_frames`` allows a unit to bridge a one-frame hole so a defect that
    briefly drops out of the detector output stays one card.
    """
    buckets: dict[tuple[Any, ...], list[dict[str, Any]]] = {}

    for item in items:
        if not isinstance(item, Mapping):
            continue
        leaves = _leaf_warnings(item)
        if not leaves:
            continue
        start, end = _spans(item)
        codes = sorted({str(w.get("code") or "unknown") for w in leaves})
        track = item.get("track_id") if isinstance(item.get("track_id"), str) else None
        mandatory_codes = [c for c in codes if c in MANDATORY_CODES]
        if mandatory_codes:
            # Mandatory defects never merge across codes: one bucket per code, so an
            # identity switch can never be folded into a geometry card.
            entries = [(f"mandatory:{c}", [w for w in leaves if str(w.get("code")) == c]) for c in mandatory_codes]
        else:
            entries = [(",".join(sorted({_FAMILY_BY_CODE.get(c, c) for c in codes})), list(leaves))]

        for family, fam_leaves in entries:
            if not fam_leaves:
                continue
            codes_f = sorted({str(w.get("code") or "unknown") for w in fam_leaves})
            mandatory = family.startswith("mandatory:")
            sev = min(_severity_rank(w) for w in fam_leaves)
            key = (track, family, "mandatory" if mandatory else sev, "")
            buckets.setdefault(key, []).append(
                {
                    "track_id": track,
                    "start": start,
                    "end": end,
                    "codes": codes_f,
                    "severity": str(item.get("severity") or "warning"),
                    "mandatory": mandatory,
                    "max_risk": max(_risk(w) for w in fam_leaves),
                    "warnings": list(fam_leaves),
                }
            )

    units: list[dict[str, Any]] = []
    for (track, family, _sev, _m), spans in buckets.items():
        spans.sort(key=lambda s: (s["start"], s["end"]))
        current: dict[str, Any] | None = None
        merged: list[dict[str, Any]] = []
        for span in spans:
            if current is None or span["start"] > current["end"] + max_gap_frames + 1:
                if current is not None:
                    merged.append(current)
                current = dict(span)
                continue
            current["end"] = max(current["end"], span["end"])
            current["start"] = min(current["start"], span["start"])
            current["codes"] = sorted(set(current["codes"]) | set(span["codes"]))
            current["max_risk"] = max(current["max_risk"], span["max_risk"])
            current["warnings"].extend(span["warnings"])
        if current is not None:
            merged.append(current)

        for m in merged:
            leaves = m["warnings"]
            best = max(
                leaves,
                key=lambda w: (_risk(w), -int(w.get("frame_index", 0))),
            )
            rep = int(best.get("frame_index", m["start"]))
            frames = sorted({int(w.get("frame_index", m["start"])) for w in leaves})
            units.append(
                {
                    "unit_id": _stable_unit_id(m["track_id"], m["start"], m["end"], m["codes"]),
                    "track_id": m["track_id"],
                    "family": family,
                    "codes": m["codes"],
                    "severity": m["severity"],
                    "mandatory": m["mandatory"],
                    "start_frame_index": m["start"],
                    "end_frame_index": m["end"],
                    "frame_count": m["end"] - m["start"] + 1,
                    "representative_frame_index": rep,
                    "warning_count": len(leaves),
                    "distinct_frame_count": len(frames),
                    "max_risk_score": m["max_risk"],
                    "suggested_corrective_action": best.get("suggested_corrective_action"),
                    "warnings": leaves,
                }
            )

    units.sort(
        key=lambda u: (
            0 if u["mandatory"] else 1,
            _SEVERITY_RANK.get(str(u["severity"]).lower(), 3),
            -u["max_risk_score"],
            u["start_frame_index"],
            str(u["track_id"] or ""),
        )
    )
    return units


def summarize_units(units: Sequence[Mapping[str, Any]], warning_total: int | None = None) -> dict[str, Any]:
    """Counts for the QC panel header; ``collapsed`` is navigation saving only."""
    total_warnings = (
        sum(int(u.get("warning_count", 0)) for u in units) if warning_total is None else int(warning_total)
    )
    mandatory_units = sum(1 for u in units if u.get("mandatory"))
    return {
        "unit_count": len(units),
        "warning_count": total_warnings,
        "mandatory_unit_count": mandatory_units,
        "geometry_unit_count": sum(1 for u in units if not u.get("mandatory")),
        "max_span_frames": max((int(u.get("frame_count", 1)) for u in units), default=0),
        # Rows the operator does not have to adjudicate one-by-one; NOT frames inspected.
        "rows_folded_into_cards": max(0, total_warnings - len(units)),
    }

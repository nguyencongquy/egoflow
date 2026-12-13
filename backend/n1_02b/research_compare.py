"""Explicit, read-only research comparison for isolated EgoFlow demos.

Prediction functions take confirmed anchor observations and target metadata.
The independent reference reader is called only after predictions are made.
"""
from __future__ import annotations

from dataclasses import asdict, replace
from pathlib import Path
from time import perf_counter
import json
import math
import os

from .contract import AnchorBox, TargetQuery, box_global_to_lidar, quat_rotate_vec
from .forward import predict_forward
from .independent_scorer import score_box_pair
from .motion_adapters import predict_segment_boxes_with_diagnostics

METHODS = ("linear", "auto", "dynamic", "c07_ma", "c09_2a", "c09_ma", "wp4_2hz", "wp4_20hz")
FORWARD = ("hold", "cv", "imm_adaptive")
THRESHOLDS = (0.50, 0.70, 0.80, 0.90, 0.95)


def count_lidar_support(box, frame, points):
    center, rotation = box_global_to_lidar(box.center_xyz, box.rotation_wxyz, frame.lidar_calib, frame.lidar_ego_pose)
    w, l, h = box.size_wlh
    # Cull first on a bounding sphere before moving points into box axes.
    radius = (w*w + l*l + h*h) / 4
    axes = [quat_rotate_vec(rotation, v) for v in ((1.,0.,0.), (0.,1.,0.), (0.,0.,1.))]
    count = 0
    for point in points:
        dx,dy,dz = (x-y for x,y in zip(point, center))
        if dx*dx + dy*dy + dz*dz > radius:
            continue
        local = [a*dx + b*dy + c*dz for a,b,c in axes]
        count += all(abs(x) <= size/2 for x,size in zip(local, (l,w,h)))
    return count


def as_anchor(row, scene_token=None):
    return AnchorBox(
        scene_token or row["scene_token"], row["frame_index"], row["sample_token"],
        row["timestamp_us"], row["track_id"], tuple(row["center_xyz"]),
        tuple(row["size_wlh"]), tuple(row["rotation_wxyz"]),
    )


def forecast(method, anchors, targets, category):
    if method not in FORWARD:
        raise ValueError("unsupported forward method")
    cutoff = anchors[-1].timestamp_us
    if method != "imm_adaptive":
        return predict_forward(anchors[-2:], targets, method, cutoff), {}
    from .motion_models import predict_causal_motion_with_diagnostics
    result = predict_causal_motion_with_diagnostics(
        anchors, targets, method=method, cutoff_timestamp_us=cutoff, category_name=category,
    )
    stop = result.recommended_stop_horizon_idx
    return result.proposals, {
        "recommended_stop_horizon": stop,
        "horizon_diagnostics": [asdict(x) for x in result.diagnostics],
    }


def interpolate(method, anchors, targets, category, *, neighbors=(), sensor_root=None, frames=None):
    if method not in METHODS:
        raise ValueError("unsupported interpolation method")
    mode = "auto" if method.startswith("wp4_") else method
    left, right = anchors
    left_neighbor, right_neighbor = neighbors or (None, None)
    if mode not in ("dynamic", "c07_ma", "c09_ma"):
        left_neighbor = right_neighbor = None
    predictions, diag = predict_segment_boxes_with_diagnostics(
        left, right, targets, curve_mode=mode, category_name=category,
        left_adjacent=left_neighbor, right_adjacent=right_neighbor,
    )
    if method.startswith("wp4_"):
        from .lidar_refiner import LidarRefinerConfig, get_cached_sweep_index, refine_segment_with_lidar
        if sensor_root is None or frames is None:
            return predictions, {"refinement": "missing_sensor_root"}
        uses_sweeps = method == "wp4_20hz"
        index = get_cached_sweep_index(Path(sensor_root), left.scene_token) if uses_sweeps else None
        if uses_sweeps and (index is None or not index.has_intermediate_sweeps()):
            return predictions, {"refinement": "missing_20hz_sweeps"}
        res = refine_segment_with_lidar(
            left, right, predictions, frames, sensor_root, category_name=category,
            sweep_index=index, config=LidarRefinerConfig(use_20hz_sweeps=uses_sweeps),
        )
        predictions = res["refined_boxes"]
        diag = {"refinement": method, "refined": sum(d.accepted for d in res["diagnostics"]),
                "sweeps_used": sum(d.sweeps_used for d in res["diagnostics"])}
    return predictions, diag


def geometry(box, frame, source):
    if box is None:
        return None
    if not isinstance(box, dict):
        box = asdict(box)
    center, rotation = box_global_to_lidar(
        box["center_xyz"], box["rotation_wxyz"], frame.lidar_calib, frame.lidar_ego_pose
    )
    return {
        "center_xyz": box["center_xyz"],
        "rotation_wxyz": box["rotation_wxyz"],
        "center_lidar_xyz": center,
        "rotation_lidar_wxyz": rotation,
        "size_wlh": box["size_wlh"],
        "track_id": "reference/" + source,
        "source": source,
        "method_requested": box.get("method_requested"),
        "method_used": box.get("method_used") or source,
        "fallback_reason": box.get("fallback_reason"),
        "anchor_frames": box.get("anchor_frame_indices"),
    }


class ResearchBench:
    def __init__(self, root: Path):
        self.root = root
        self.catalog = json.loads((root / "catalog.json").read_text(encoding="utf-8"))
        from .lidar_assist import available
        if not available():
            for case in self.catalog["cases"]:
                case["methods"] = [m for m in case["methods"] if m not in ("v7_interval", "v6_forecast")]
        self.cases = {case["id"]: case for case in self.catalog["cases"]}

    @classmethod
    def configured(cls):
        path = os.environ.get("N1_RESEARCH_DATA")
        return cls(Path(path)) if path else None

    def oracle(self, case_id):
        from .farthest_pair_eval import find_farthest_valid_pair_for_track
        from .independent_scorer import ScorerBox

        case = self.cases[case_id]
        if case.get("outside"):
            raise ValueError("Cannot interpolate across an Outside interval.")
        rows = json.loads((self.root / "references" / f"{case_id}.json").read_text(encoding="utf-8"))
        boxes = [
            ScorerBox(r["scene_token"], r["scene_name"], r["frame_index"], r["sample_token"],
                      r["timestamp_us"], r["track_id"], r["category_name"], tuple(r["center_xyz"]),
                      tuple(r["size_wlh"]), tuple(r["rotation_wxyz"]))
            for r in rows
        ]
        return {"mode": "offline_oracle", **find_farthest_valid_pair_for_track(boxes, curve_mode="auto")}

    def compare(self, case_id, method, store, *, input_kind="seeded", outer=False):
        case = self.cases[case_id]
        scene_token = case["scene_token"]
        scene = store.get_scene(scene_token)
        frames = {f.frame_index: f for f in store.list_frames(scene_token)}
        # The input bundle contains only specifically designated anchor geometry.
        inputs = json.loads((self.root / "anchors" / f"{case_id}.json").read_text(encoding="utf-8"))
        seeded_by_frame = {a["frame_index"]: as_anchor(a) for a in inputs["anchors"]}
        start, end = case["range"]
        cutoff = case.get("cutoff")
        if input_kind == "workspace":
            from .guided_review import endpoint_provenance
            saved = store.list_track_boxes(scene_token, case["track_id"])
            seed_frames = set(case["anchors"])
            anchors = []
            excluded = 0
            for box in saved:
                if box.source != "keyframe":
                    continue
                if cutoff is not None and box.frame_index > cutoff:
                    excluded += 1
                    continue
                is_seed = box.attributes.get("research_seed") is True and box.frame_index in seed_frames
                if not is_seed and endpoint_provenance(box) != "human_confirmed":
                    continue
                anchors.append(as_anchor(box.to_snapshot_dict(), scene_token))
            if cutoff is not None:
                anchors = [a for a in anchors if a.frame_index <= cutoff]
        else:
            frames_for_input = list(case.get("benchmark_anchors", case["anchors"]))
            if outer and method in ("dynamic", "c07_ma", "c09_ma"):
                frames_for_input.extend(case["outer_anchors"])
            anchors = [seeded_by_frame[i] for i in frames_for_input]
            excluded = 0
        current = sorted(anchors, key=lambda box: box.frame_index)
        outside = list(case.get("outside", []))
        if cutoff is None and input_kind == "workspace":
            outside.extend(
                (gap.start_frame, gap.end_frame)
                for gap in store.list_absence_intervals(scene_token, track_id=case["track_id"])
            )

        def connected(a, b):
            return not any(a.frame_index <= hi and b.frame_index >= lo for lo, hi in outside)

        if cutoff is not None:
            if not current or current[-1].frame_index != cutoff:
                raise ValueError(f"An anchor at F{cutoff} is required to lock the forecast time.")
            wanted = list(range(cutoff + 1, end + 1))
        else:
            inside = [a for a in current if start <= a.frame_index <= end]
            if not inside or (inside[0].frame_index, inside[-1].frame_index) != (start, end):
                raise ValueError(f"Anchors required at F{start} and F{end}.")
            wanted = [
                i for a, b in zip(inside, inside[1:])
                if connected(a, b)
                for i in range(a.frame_index + 1, b.frame_index)
            ]
        queries = {
            i: TargetQuery(scene_token, i, frames[i].sample_token, frames[i].timestamp_us, case["track_id"])
            for i in wanted
        }
        category = case["category"]
        info = []
        def assist(rows, pair, mode):
            from .lidar_assist import enabled
            if not enabled(scene) or len(pair) != 2:
                raise ValueError("Enable LiDAR and provide both anchors.")
            from egoflow_lidar.runtime import Pair, SCAN_ERRORS, geom
            try:
                engine = Pair(scene, frames, *pair, category)
            except SCAN_ERRORS:
                engine = None
            for row in rows:
                try:
                    result = engine and engine.compute(row.frame_index, mode, geom(row))
                except SCAN_ERRORS:
                    result = None
                if result:
                    yield replace(row, center_xyz=result[0], size_wlh=result[1], rotation_wxyz=result[2],
                                  method_requested=method, method_used=method, fallback_reason=None)
                else:
                    yield replace(row, method_requested=method, fallback_reason="insufficient_scan_support")

        def run(which):
            if cutoff is not None:
                output, diag = forecast("cv" if which == "v6_forecast" else which, current, list(queries.values()), category)
                if which == "v6_forecast":
                    output = list(assist(output, current[-2:], "forecast"))
                if which == method:
                    info.append(diag)
                return output
            output = []
            left_outer = [a for a in current if a.frame_index < start]
            right_outer = [a for a in current if a.frame_index > end]
            for k, (left,right) in enumerate(zip(inside, inside[1:])):
                ts = [q for i,q in queries.items() if left.frame_index < i < right.frame_index]
                if not ts:
                    continue
                previous = inside[k-1] if k else (left_outer[-1] if left_outer else None)
                following = inside[k+2] if k+2 < len(inside) else (right_outer[0] if right_outer else None)
                neighbors = (
                    previous if previous and connected(previous, left) else None,
                    following if following and connected(right, following) else None,
                )
                sensor_root = scene.dataroot
                refinement_anchors = [left, right]
                if which == "wp4_20hz":
                    sensor_root = os.environ.get("N1_RESEARCH_SWEEPS") or sensor_root
                    # Sweep index keys are the original nuScenes scene tokens.
                    original = case["original_scene_token"]
                    refinement_anchors = [replace(a, scene_token=original) for a in refinement_anchors]
                    ts = [replace(q, scene_token=original) for q in ts]
                preds, diag = interpolate("auto" if which == "v7_interval" else which, refinement_anchors, ts, category,
                                          neighbors=neighbors, sensor_root=sensor_root, frames=frames)
                if which == "v7_interval":
                    preds = list(assist(preds, refinement_anchors, "interval"))
                output.extend(preds)
                if which == method:
                    info.append(diag)
            return output

        baseline_method = "cv" if cutoff is not None else "linear"
        start_time = perf_counter()
        prediction = {p.frame_index: p for p in run(method)}
        latency_ms = (perf_counter() - start_time) * 1000
        baseline = {p.frame_index: p for p in run(baseline_method)}
        # Held-out boxes are first accessed here, strictly for scoring and disclosed overlays.
        held_out = json.loads((self.root / "references" / f"{case_id}.json").read_text(encoding="utf-8"))
        refs = {b["frame_index"]: b for b in held_out}
        anchors_by_frame = {a.frame_index: a for a in current}
        display_start = cutoff if cutoff is not None else start
        rows = []
        for i in range(display_start, end+1):
            p, b, g = prediction.get(i), baseline.get(i), refs.get(i)
            status = "anchor" if i in anchors_by_frame else "missing_reference" if g is None else (
                "scored" if p is not None else "missing_prediction")
            score = score_box_pair(p, g) if p is not None and g is not None else None
            score_baseline = score_box_pair(b, g) if b is not None and g is not None else None
            stop = info[0].get("recommended_stop_horizon") if cutoff is not None and info else None
            rows.append({
                "beyond_recommended_stop": stop is not None and i > cutoff + stop,
                "frame": i, "sample_token": frames[i].sample_token, "timestamp_us": frames[i].timestamp_us,
                "status": status, "visibility": g.get("visibility") if g else None,
                "score": score.to_dict() if score else None,
                "baseline_score": score_baseline.to_dict() if score_baseline else None,
                "gt": geometry(g, frames[i], "gt"),
                "prediction": geometry(p, frames[i], "prediction"),
                "baseline": geometry(b, frames[i], "baseline"),
                "anchor": geometry(anchors_by_frame.get(i), frames[i], "reference_anchor"),
            })
        scored = [r for r in rows if r["score"] and r["status"] == "scored"]
        worst_row = min(scored, key=lambda r: r["score"]["iou_3d"]) if scored else None
        return {
            "case": case, "mode": "offline_reference", "method": method, "input_kind": input_kind,
            "baseline_method": baseline_method, "anchor_frames": list(anchors_by_frame),
            "excluded_later_anchors": excluded, "latency_ms": latency_ms,
            "case_diagnostics": info, "rows": rows, "worst_frame": worst_row["frame"] if worst_row else None,
            "scored": len(scored), "targets": len(wanted),
        }

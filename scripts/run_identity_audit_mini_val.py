#!/usr/bin/env python3
"""Part 1 & Part 2: Apply association fix on a DB copy & audit identity before/after on mini_val.

Strictly offline GT scoring (`load_nuscenes_all23_gt_offline`) — NEVER touches Studio runtime.
Never modifies the original `studio_production_demo.sqlite3` database; writes to a copy
(`studio_production_fixed.sqlite3`) and verifies SHA-256 immutability of the original demo DB.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "backend"))

from n1_02b.config import AppConfig
from n1_02b.independent_scorer import load_nuscenes_all23_gt_offline
from n1_02b.metrics import box_3d_iou, oriented_bev_iou
from n1_02b.service import StudioService
from n1_02b.store import BoxRecord, StudioStore

DEFAULT_DEMO_DB = Path(
    "artifacts/outputs/G05-Studio-Production/db/studio_production_demo.sqlite3"
)
DEFAULT_FIXED_DB = Path(
    "artifacts/outputs/G05-Studio-Production/db/studio_production_fixed.sqlite3"
)
DEFAULT_MINI_ROOT = Path("data/nuscenes-mini-rgb")
DEFAULT_DET_PATH = Path(
    "artifacts/imports/n1_02b_production_ml_architecture_upgrade/results/ml_prelabel/detections/mini_val_car_dets.json.gz"
)
DEFAULT_OUT_DIR = Path("artifacts/outputs/G05-Studio-Production")
KHOA_MODEL_ID = "centerpoint_voxel0075_second_secfpn_head-dcn-circlenms_8xb4-cyclic-20e_nus-3d"
KHOA_CHECKPOINT_SHA256 = "657f67e049c40d6b3c293133bed0e29693aad4095938904fb4d83dc57dc9aca0"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _percentile(sorted_vals: list[float], q: float) -> float | None:
    if not sorted_vals:
        return None
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    pos = q * (len(sorted_vals) - 1)
    lo = int(math.floor(pos))
    hi = min(len(sorted_vals) - 1, lo + 1)
    frac = pos - lo
    return float(sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac)


def _length_stats(track_lengths: list[int]) -> dict[str, Any]:
    if not track_lengths:
        return {
            "n_tracks": 0,
            "singletons": 0,
            "min": 0,
            "p25": 0.0,
            "median": 0.0,
            "mean": 0.0,
            "p90": 0.0,
            "max": 0,
            "buckets": {},
            "exact_histogram": {},
        }
    s = sorted(track_lengths)
    hist = Counter(s)
    buckets = {
        "len_1_singleton": sum(1 for x in s if x == 1),
        "len_2_3": sum(1 for x in s if 2 <= x <= 3),
        "len_4_9": sum(1 for x in s if 4 <= x <= 9),
        "len_10_19": sum(1 for x in s if 10 <= x <= 19),
        "len_20_plus": sum(1 for x in s if x >= 20),
    }
    return {
        "n_tracks": len(s),
        "singletons": hist.get(1, 0),
        "min": s[0],
        "p25": round(_percentile([float(x) for x in s], 0.25) or 0.0, 2),
        "median": round(_percentile([float(x) for x in s], 0.50) or 0.0, 2),
        "mean": round(sum(s) / len(s), 3),
        "p90": round(_percentile([float(x) for x in s], 0.90) or 0.0, 2),
        "max": s[-1],
        "buckets": buckets,
        "exact_histogram": {str(k): int(v) for k, v in sorted(hist.items())},
    }


def _match_boxes_to_gt(
    boxes: list[BoxRecord],
    gt_car_boxes: list[Any],
    *,
    metric: str = "iou3d",
    threshold: float = 0.30,
) -> dict[str, Any]:
    """Deterministic greedy 1-to-1 per-frame matching of car predictions against car GT (offline)."""
    pred_by_f: dict[int, list[BoxRecord]] = defaultdict(list)
    for b in boxes:
        pred_by_f[b.frame_index].append(b)
    gt_by_f: dict[int, list[Any]] = defaultdict(list)
    for g in gt_car_boxes:
        gt_by_f[g.frame_index].append(g)

    pred_to_gt_seq: dict[str, list[tuple[int, str, float]]] = defaultdict(list)
    gt_to_pred_seq: dict[str, list[tuple[int, str, float]]] = defaultdict(list)
    frame_matches: dict[int, list[dict[str, Any]]] = defaultdict(list)

    all_frames = sorted(set(pred_by_f.keys()) | set(gt_by_f.keys()))
    total_matched = 0
    for fidx in all_frames:
        plist = pred_by_f.get(fidx, [])
        glist = gt_by_f.get(fidx, [])
        pairs: list[tuple[float, str, int, Any, BoxRecord]] = []
        for pb in plist:
            for gi, gb in enumerate(glist):
                if metric == "bev":
                    val = oriented_bev_iou(
                        pb.center_xyz, pb.size_wlh, pb.rotation_wxyz,
                        gb.center_xyz, gb.size_wlh, gb.rotation_wxyz,
                    )
                else:
                    val = box_3d_iou(
                        pb.center_xyz, pb.size_wlh, pb.rotation_wxyz,
                        gb.center_xyz, gb.size_wlh, gb.rotation_wxyz,
                    )
                if val >= threshold:
                    pairs.append((val, pb.track_id, gi, gb, pb))
        pairs.sort(key=lambda x: (-x[0], x[1], x[2]))
        used_p: set[str] = set()
        used_g: set[int] = set()
        for val, ptid, gi, gb, pb in pairs:
            if ptid in used_p or gi in used_g:
                continue
            used_p.add(ptid)
            used_g.add(gi)
            total_matched += 1
            pred_to_gt_seq[ptid].append((fidx, gb.track_id, val))
            gt_to_pred_seq[gb.track_id].append((fidx, ptid, val))
            frame_matches[fidx].append(
                {
                    "frame_index": fidx,
                    "pred_track_id": ptid,
                    "gt_instance_token": gb.track_id,
                    "score": round(val, 4),
                    "pred_center": [round(v, 3) for v in pb.center_xyz],
                    "gt_center": [round(v, 3) for v in gb.center_xyz],
                }
            )

    gt_id_switches = 0
    gt_fragmentations = 0
    gt_dominant_matched = 0
    gt_perfect_1to1 = 0
    for gtid, seq in gt_to_pred_seq.items():
        seq.sort()
        for k in range(1, len(seq)):
            if seq[k][1] != seq[k - 1][1]:
                gt_id_switches += 1
        distinct_preds = {p for _, p, _ in seq}
        gt_fragmentations += len(distinct_preds) - 1
        if len(distinct_preds) == 1:
            gt_perfect_1to1 += 1
        dom_cnt = Counter(p for _, p, _ in seq).most_common(1)[0][1]
        gt_dominant_matched += dom_cnt

    incorrect_merges: list[dict[str, Any]] = []
    pred_id_switches = 0
    pred_dominant_matched = 0
    impure_boxes = 0
    for ptid, seq in sorted(pred_to_gt_seq.items()):
        seq.sort()
        gt_counts = Counter(g for _, g, _ in seq)
        dom_gt, dom_cnt = gt_counts.most_common(1)[0]
        pred_dominant_matched += dom_cnt
        for k in range(1, len(seq)):
            if seq[k][1] != seq[k - 1][1]:
                pred_id_switches += 1
        if len(gt_counts) > 1:
            impure = len(seq) - dom_cnt
            impure_boxes += impure
            incorrect_merges.append(
                {
                    "pred_track_id": ptid,
                    "distinct_gt_instances": list(dict.fromkeys(g for _, g, _ in seq)),
                    "gt_box_counts": dict(gt_counts),
                    "impure_box_count": impure,
                    "frames_detail": [
                        {"frame": f, "gt_instance": g, "iou": round(v, 4)} for f, g, v in seq
                    ],
                }
            )

    by_pred_track: dict[str, list[BoxRecord]] = defaultdict(list)
    for b in boxes:
        by_pred_track[b.track_id].append(b)
    matched_singletons = sum(
        1 for tid, blist in by_pred_track.items() if len(blist) == 1 and tid in pred_to_gt_seq
    )
    unmatched_fp_singletons = sum(
        1 for tid, blist in by_pred_track.items() if len(blist) == 1 and tid not in pred_to_gt_seq
    )

    return {
        "metric": metric,
        "threshold": threshold,
        "matched_boxes": total_matched,
        "matched_gt_instances": len(gt_to_pred_seq),
        "total_gt_car_instances": len({g.track_id for g in gt_car_boxes}),
        "total_gt_car_boxes": len(gt_car_boxes),
        "gt_single_id_instances": gt_perfect_1to1,
        "gt_id_switches": gt_id_switches,
        "gt_fragmentations": gt_fragmentations,
        "incorrect_merge_tracks": len(incorrect_merges),
        "incorrect_merge_switches": pred_id_switches,
        "incorrect_merge_impure_boxes": impure_boxes,
        "gt_dominant_track_purity": round(gt_dominant_matched / total_matched, 4) if total_matched else 0.0,
        "pred_track_purity": round(pred_dominant_matched / total_matched, 4) if total_matched else 0.0,
        "matched_singletons": matched_singletons,
        "unmatched_fp_singletons": unmatched_fp_singletons,
        "incorrect_merges_detail": incorrect_merges,
        "gt_to_pred_seq": {k: sorted(v) for k, v in gt_to_pred_seq.items()},
        "pred_to_gt_seq": {k: sorted(v) for k, v in pred_to_gt_seq.items()},
        "frame_matches": frame_matches,
    }


def _audit_scene_in_db(
    db_path: Path,
    scene_name: str,
    gt_car_boxes: list[Any],
) -> dict[str, Any]:
    store = StudioStore(db_path)
    try:
        sc = store.get_scene_by_name(scene_name)
        assert sc is not None, f"Scene {scene_name} missing in {db_path}"
        all_boxes = store.list_boxes(sc.scene_token)
        car_det_boxes = [b for b in all_boxes if b.method_used == "detector_import"]
        other_boxes = [b for b in all_boxes if b.method_used != "detector_import"]

        all_by_tid: dict[str, list[BoxRecord]] = defaultdict(list)
        for b in all_boxes:
            all_by_tid[b.track_id].append(b)
        car_by_tid: dict[str, list[BoxRecord]] = defaultdict(list)
        for b in car_det_boxes:
            car_by_tid[b.track_id].append(b)

        m_3d_030 = _match_boxes_to_gt(car_det_boxes, gt_car_boxes, metric="iou3d", threshold=0.30)
        m_3d_050 = _match_boxes_to_gt(car_det_boxes, gt_car_boxes, metric="iou3d", threshold=0.50)
        m_bev_050 = _match_boxes_to_gt(car_det_boxes, gt_car_boxes, metric="bev", threshold=0.50)

        return {
            "scene_name": scene_name,
            "scene_token": sc.scene_token,
            "frame_count": sc.frame_count,
            "revision": sc.revision,
            "status": sc.status,
            "all_boxes_count": len(all_boxes),
            "car_detector_boxes_count": len(car_det_boxes),
            "other_method_boxes_count": len(other_boxes),
            "by_method_counts": dict(Counter(b.method_used for b in all_boxes)),
            "all_tracks_length_stats": _length_stats([len(v) for v in all_by_tid.values()]),
            "car_tracks_length_stats": _length_stats([len(v) for v in car_by_tid.values()]),
            "identity_iou3d_030": {k: v for k, v in m_3d_030.items() if k not in ("gt_to_pred_seq", "pred_to_gt_seq", "frame_matches")},
            "identity_iou3d_050": {k: v for k, v in m_3d_050.items() if k not in ("gt_to_pred_seq", "pred_to_gt_seq", "frame_matches")},
            "identity_bev_050": {k: v for k, v in m_bev_050.items() if k not in ("gt_to_pred_seq", "pred_to_gt_seq", "frame_matches")},
            "_internal": {
                "m_3d_030": m_3d_030,
                "car_by_tid": car_by_tid,
                "all_boxes": all_boxes,
            },
        }
    finally:
        store.close()


def _extract_case_studies(
    scene_name: str,
    after_audit: dict[str, Any],
    gt_car_boxes: list[Any],
    frame_count: int,
) -> dict[str, Any]:
    """Extract concrete close-passing, temporary-occlusion, and entry/exit case studies."""
    m = after_audit["_internal"]["m_3d_030"]
    gt_to_pred = m["gt_to_pred_seq"]
    pred_to_gt = m["pred_to_gt_seq"]
    frame_matches = m["frame_matches"]

    gt_by_id_frame: dict[str, dict[int, Any]] = defaultdict(dict)
    for g in gt_car_boxes:
        gt_by_id_frame[g.track_id][g.frame_index] = g

    # 1. Vehicles passing close together (two distinct GT cars within <= 6.0 m on the same frame)
    close_pairs: dict[tuple[str, str], dict[str, Any]] = {}
    for fidx, mlist in sorted(frame_matches.items()):
        for i in range(len(mlist)):
            a = mlist[i]
            for j in range(i + 1, len(mlist)):
                b = mlist[j]
                if a["gt_instance_token"] == b["gt_instance_token"]:
                    continue
                dist = math.hypot(
                    a["gt_center"][0] - b["gt_center"][0],
                    a["gt_center"][1] - b["gt_center"][1],
                )
                if dist <= 6.0:
                    key = tuple(sorted((a["gt_instance_token"], b["gt_instance_token"])))
                    prev = close_pairs.get(key)
                    if prev is None or dist < prev["min_distance_m"]:
                        seq_a = gt_to_pred[a["gt_instance_token"]]
                        seq_b = gt_to_pred[b["gt_instance_token"]]
                        pids_a = sorted({p for _, p, _ in seq_a})
                        pids_b = sorted({p for _, p, _ in seq_b})
                        shared_pid = sorted(set(pids_a) & set(pids_b))
                        # Estimate speed of both objects across scene
                        def _max_disp(gt_id: str) -> float:
                            fm = gt_by_id_frame[gt_id]
                            ks = sorted(fm.keys())
                            if len(ks) < 2:
                                return 0.0
                            return round(
                                math.hypot(
                                    fm[ks[-1]].center_xyz[0] - fm[ks[0]].center_xyz[0],
                                    fm[ks[-1]].center_xyz[1] - fm[ks[0]].center_xyz[1],
                                ),
                                2,
                            )

                        close_pairs[key] = {
                            "scene_name": scene_name,
                            "closest_frame": fidx,
                            "min_distance_m": round(dist, 3),
                            "gt_a": a["gt_instance_token"],
                            "gt_b": b["gt_instance_token"],
                            "gt_a_displacement_m": _max_disp(a["gt_instance_token"]),
                            "gt_b_displacement_m": _max_disp(b["gt_instance_token"]),
                            "pred_ids_a": pids_a,
                            "pred_ids_b": pids_b,
                            "kept_distinct_ids": len(shared_pid) == 0,
                            "both_single_consistent_id": len(pids_a) == 1 and len(pids_b) == 1 and len(shared_pid) == 0,
                            "frames_a": [seq_a[0][0], seq_a[-1][0], len(seq_a)],
                            "frames_b": [seq_b[0][0], seq_b[-1][0], len(seq_b)],
                        }
    # Sort favoring moving close-pass pairs first, then smallest distance
    close_list = sorted(
        close_pairs.values(),
        key=lambda x: (
            0 if max(x["gt_a_displacement_m"], x["gt_b_displacement_m"]) >= 3.0 else 1,
            0 if x["both_single_consistent_id"] else 1,
            x["min_distance_m"],
        ),
    )

    # 2. Occlusions / detection gaps: GT car disappears for >= 1 frame then reappears
    occlusions_preserved: list[dict[str, Any]] = []
    occlusions_split: list[dict[str, Any]] = []
    for gtid, seq in sorted(gt_to_pred.items()):
        for k in range(1, len(seq)):
            f_prev, pid_prev, _ = seq[k - 1]
            f_cur, pid_cur, _ = seq[k]
            gap_frames = f_cur - f_prev - 1
            if gap_frames >= 1:
                entry = {
                    "scene_name": scene_name,
                    "gt_instance_token": gtid,
                    "last_before_gap_frame": f_prev,
                    "first_after_gap_frame": f_cur,
                    "missing_frames_count": gap_frames,
                    "pred_id_before": pid_prev,
                    "pred_id_after": pid_cur,
                    "same_id_kept": pid_prev == pid_cur,
                    "pred_track_is_pure": len({g for _, g, _ in pred_to_gt.get(pid_cur, ())}) == 1,
                }
                if pid_prev == pid_cur:
                    occlusions_preserved.append(entry)
                else:
                    occlusions_split.append(entry)
    occlusions_preserved.sort(key=lambda x: (-x["missing_frames_count"], x["last_before_gap_frame"]))
    occlusions_split.sort(key=lambda x: (-x["missing_frames_count"], x["last_before_gap_frame"]))

    # 3. Scene entries (birth_frame >= 3) and exits (end_frame <= frame_count - 4) with clean single persistent ID
    entries_exits: list[dict[str, Any]] = []
    for gtid, seq in sorted(gt_to_pred.items()):
        first_f = seq[0][0]
        last_f = seq[-1][0]
        pids = list(dict.fromkeys(p for _, p, _ in seq))
        gt_frames = sorted(gt_by_id_frame[gtid].keys())
        is_mid_entry = first_f >= 3
        is_early_exit = last_f <= frame_count - 4
        if (is_mid_entry or is_early_exit) and len(seq) >= 5:
            kind = (
                "mid_scene_entry_and_exit"
                if (is_mid_entry and is_early_exit)
                else ("mid_scene_entry" if is_mid_entry else "early_scene_exit")
            )
            pure = all(len({g for _, g, _ in pred_to_gt.get(p, ())}) == 1 for p in pids)
            entries_exits.append(
                {
                    "scene_name": scene_name,
                    "kind": kind,
                    "gt_instance_token": gtid,
                    "gt_span": [gt_frames[0], gt_frames[-1], len(gt_frames)],
                    "matched_span": [first_f, last_f, len(seq)],
                    "pred_ids": pids,
                    "single_consistent_id": len(pids) == 1,
                    "no_false_merge": pure,
                }
            )
    entries_exits.sort(
        key=lambda x: (
            0 if (x["single_consistent_id"] and x["no_false_merge"]) else 1,
            0 if x["kind"] == "mid_scene_entry_and_exit" else 1,
            -x["matched_span"][2],
        )
    )

    return {
        "close_passing_total_pairs": len(close_list),
        "close_passing_kept_distinct": sum(1 for c in close_list if c["kept_distinct_ids"]),
        "close_passing_examples": close_list[:8],
        "occlusions_preserved_count": len(occlusions_preserved),
        "occlusions_split_count": len(occlusions_split),
        "occlusions_preserved_examples": occlusions_preserved[:8],
        "occlusions_split_examples": occlusions_split[:6],
        "entries_exits_total": len(entries_exits),
        "entries_exits_clean_count": sum(1 for e in entries_exits if e["single_consistent_id"] and e["no_false_merge"]),
        "entries_exits_examples": entries_exits[:8],
    }


def _verify_human_edits_and_idempotence(fixed_db: Path, det_path: Path) -> dict[str, Any]:
    """On a temp copy of fixed_db, verify 0 duplicates on re-import AND full human keyframe preservation."""
    with tempfile.TemporaryDirectory(prefix="g05_idemp_check_") as td:
        tmp_db = Path(td) / "verify_copy.sqlite3"
        shutil.copy2(fixed_db, tmp_db)
        store = StudioStore(tmp_db)
        svc = StudioService(store, AppConfig(db_path=tmp_db, sample_dir=Path(td) / "sample"))
        try:
            sc0103 = store.get_scene_by_name("scene-0103")
            assert sc0103 is not None
            before_0103_count = len(store.list_boxes(sc0103.scene_token))

            # 1. Re-import with force=False -> import_ledger idempotent skip
            rep_no_force = svc.import_detections(
                None,
                {
                    "file": str(det_path),
                    "model_id": KHOA_MODEL_ID,
                    "checkpoint_sha256": KHOA_CHECKPOINT_SHA256,
                    "min_score": 0.30,
                    "force": False,
                },
            )
            after_no_force_0103 = len(store.list_boxes(sc0103.scene_token))

            # 2. Pick a multi-frame car track on scene-0103, confirm 2 keyframes & edit geometry on 1 frame
            all_boxes = store.list_boxes(sc0103.scene_token)
            by_tid: dict[str, list[BoxRecord]] = defaultdict(list)
            for b in all_boxes:
                if b.method_used == "detector_import":
                    by_tid[b.track_id].append(b)
            chosen_tid, chosen_boxes = max(by_tid.items(), key=lambda kv: len(kv[1]))
            chosen_boxes.sort(key=lambda b: b.frame_index)
            kf_left = chosen_boxes[0]
            kf_right = chosen_boxes[min(len(chosen_boxes) - 1, 6)]

            sc_cur = store.get_scene(sc0103.scene_token)
            assert sc_cur is not None
            svc.apply_track_op(
                sc0103.scene_token,
                {
                    "op": "confirm_keyframe",
                    "track_id": chosen_tid,
                    "frame_index": kf_left.frame_index,
                    "base_revision": sc_cur.revision,
                    "actor": "qa-tester",
                    "role": "labeler",
                },
            )
            sc_cur = store.get_scene(sc0103.scene_token)
            assert sc_cur is not None
            # Edit kf_right slightly in global coordinates to prove custom human geometry survives re-import
            edited_center = (
                kf_right.center_xyz[0] + 0.12345,
                kf_right.center_xyz[1] - 0.06789,
                kf_right.center_xyz[2] + 0.015,
            )
            svc.upsert_box(
                sc0103.scene_token,
                {
                    "frame_index": kf_right.frame_index,
                    "track_id": chosen_tid,
                    "nuscenes_category": "vehicle.car",
                    "frame": "global",
                    "center_xyz": list(edited_center),
                    "size_wlh": list(kf_right.size_wlh),
                    "rotation_wxyz": list(kf_right.rotation_wxyz),
                    "base_revision": sc_cur.revision,
                    "actor": "qa-tester",
                    "role": "labeler",
                },
            )
            boxes_before_force = store.list_boxes(sc0103.scene_token)
            count_before_force = len(boxes_before_force)
            kf_left_before = store.get_box(sc0103.scene_token, kf_left.frame_index, chosen_tid)
            kf_right_before = store.get_box(sc0103.scene_token, kf_right.frame_index, chosen_tid)
            interp_before = [
                b for b in store.list_track_boxes(sc0103.scene_token, chosen_tid)
                if b.source == "interpolated"
            ]

            # 3. Re-import same detections with force=True -> MUST create 0 duplicates and preserve keyframes & edits!
            rep_force = svc.import_detections(
                "scene-0103",
                {
                    "file": str(det_path),
                    "model_id": KHOA_MODEL_ID,
                    "checkpoint_sha256": KHOA_CHECKPOINT_SHA256,
                    "min_score": 0.30,
                    "force": True,
                },
            )
            boxes_after_force = store.list_boxes(sc0103.scene_token)
            count_after_force = len(boxes_after_force)
            kf_left_after = store.get_box(sc0103.scene_token, kf_left.frame_index, chosen_tid)
            kf_right_after = store.get_box(sc0103.scene_token, kf_right.frame_index, chosen_tid)
            interp_after = [
                b for b in store.list_track_boxes(sc0103.scene_token, chosen_tid)
                if b.source == "interpolated"
            ]

            # Verify no duplicate box on edited keyframes' frames
            def _max_overlap_other_boxes(fidx: int, tid: str, target_box: BoxRecord) -> float:
                best = 0.0
                for b in store.list_boxes(sc0103.scene_token, frame_index=fidx):
                    if b.track_id == tid or b.method_used != "detector_import":
                        continue
                    best = max(
                        best,
                        oriented_bev_iou(
                            b.center_xyz, b.size_wlh, b.rotation_wxyz,
                            target_box.center_xyz, target_box.size_wlh, target_box.rotation_wxyz,
                        ),
                    )
                return best

            assert kf_left_before is not None and kf_left_after is not None
            assert kf_right_before is not None and kf_right_after is not None
            left_preserved = (
                kf_left_after.source == "keyframe"
                and kf_left_after.center_xyz == kf_left_before.center_xyz
                and kf_left_after.rotation_wxyz == kf_left_before.rotation_wxyz
            )
            right_preserved = (
                kf_right_after.source == "keyframe"
                and kf_right_after.center_xyz == kf_right_before.center_xyz
                and kf_right_after.rotation_wxyz == kf_right_before.rotation_wxyz
            )
            interp_preserved = len(interp_after) == len(interp_before) and all(
                a.center_xyz == b.center_xyz and a.frame_index == b.frame_index
                for a, b in zip(interp_after, interp_before)
            )
            dup_overlap_left = _max_overlap_other_boxes(kf_left.frame_index, chosen_tid, kf_left_after)
            dup_overlap_right = _max_overlap_other_boxes(kf_right.frame_index, chosen_tid, kf_right_after)

            return {
                "normal_replay_idempotent_skips": rep_no_force["idempotent_skips"],
                "normal_replay_imported": rep_no_force["imported"],
                "normal_replay_box_count_before": before_0103_count,
                "normal_replay_box_count_after": after_no_force_0103,
                "normal_replay_duplicates_created": after_no_force_0103 - before_0103_count,
                "tested_human_track_id": chosen_tid,
                "tested_keyframe_frames": [kf_left.frame_index, kf_right.frame_index],
                "force_replay_box_count_before": count_before_force,
                "force_replay_box_count_after": count_after_force,
                "force_replay_duplicates_created": max(0, count_after_force - count_before_force),
                "human_left_keyframe_preserved": left_preserved,
                "human_right_edited_keyframe_preserved": right_preserved,
                "human_interpolated_boxes_preserved": interp_preserved,
                "interpolated_box_count": len(interp_after),
                "max_duplicate_bev_iou_on_edited_frames": round(max(dup_overlap_left, dup_overlap_right), 6),
                "force_replay_skipped_count": rep_force["skipped"],
            }
        finally:
            svc.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo-db", type=Path, default=DEFAULT_DEMO_DB)
    parser.add_argument("--fixed-db", type=Path, default=DEFAULT_FIXED_DB)
    parser.add_argument("--mini-root", type=Path, default=DEFAULT_MINI_ROOT)
    parser.add_argument("--det-path", type=Path, default=DEFAULT_DET_PATH)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args()

    demo_sha_before = _sha256_file(args.demo_db)

    # 1. Copy demo DB -> fixed DB and apply live detection import fix on the copy
    args.fixed_db.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(args.demo_db, args.fixed_db)

    store = StudioStore(args.fixed_db)
    svc = StudioService(store, AppConfig(db_path=args.fixed_db, sample_dir=args.fixed_db.parent / "_sample"))
    try:
        # Preserve fixture-acceptance-16f and fixture-scale-100tracks untouched while fixing scene-0103 & scene-0916
        fix_reports = {}
        for sname in ("scene-0103", "scene-0916"):
            fix_reports[sname] = svc.import_detections(
                sname,
                {
                    "file": str(args.det_path),
                    "model_id": KHOA_MODEL_ID,
                    "checkpoint_sha256": KHOA_CHECKPOINT_SHA256,
                    "min_score": 0.30,
                    "force": True,
                    "actor": "track-assoc-fix",
                    "role": "system",
                },
            )
    finally:
        svc.close()

    demo_sha_after = _sha256_file(args.demo_db)
    assert demo_sha_before == demo_sha_after, "FATAL: original studio_production_demo.sqlite3 changed!"

    # 2. Load offline GT for mini_val (strictly offline scoring)
    gt_all = load_nuscenes_all23_gt_offline(args.mini_root, version="v1.0-mini", scene_names=["scene-0103", "scene-0916"])["gt_boxes"]

    scenes_out: dict[str, Any] = {}
    for sname in ("scene-0103", "scene-0916"):
        gt_car = [g for g in gt_all if g.scene_name == sname and g.native_category == "vehicle.car"]
        before_a = _audit_scene_in_db(args.demo_db, sname, gt_car)
        after_a = _audit_scene_in_db(args.fixed_db, sname, gt_car)
        cases = _extract_case_studies(sname, after_a, gt_car, after_a["frame_count"])
        before_clean = {k: v for k, v in before_a.items() if k != "_internal"}
        after_clean = {k: v for k, v in after_a.items() if k != "_internal"}
        scenes_out[sname] = {
            "before": before_clean,
            "after": after_clean,
            "case_studies": cases,
        }

    # 3. Verify idempotence and human-edit preservation on a temp copy of fixed_db
    idemp_verify = _verify_human_edits_and_idempotence(args.fixed_db, args.det_path)

    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "demo_db": str(args.demo_db),
        "demo_db_sha256_before": demo_sha_before,
        "demo_db_sha256_after": demo_sha_after,
        "demo_db_untouched": demo_sha_before == demo_sha_after,
        "fixed_db": str(args.fixed_db),
        "fixed_db_sha256": _sha256_file(args.fixed_db),
        "det_file": str(args.det_path),
        "idempotence_and_human_preservation": idemp_verify,
        "scenes": scenes_out,
    }

    out_json = args.out_dir / "IDENTITY_VERIFICATION_REPORT.json"
    out_md = args.out_dir / "IDENTITY_VERIFICATION_REPORT.md"
    out_json.write_text(json.dumps(report, indent=2), encoding="utf-8")

    # Render concise Markdown report
    lines = [
        "# Track Fragmentation Root Cause & Identity Verification Report (`scene-0103`, `scene-0916`)",
        "",
        f"- **Original Demo DB (preserved untouched)**: `{args.demo_db}` (`sha256={demo_sha_before[:16]}...`, verified identical before & after)",
        f"- **Fixed DB Copy**: `{args.fixed_db}` (`sha256={report['fixed_db_sha256'][:16]}...`)",
        "",
        "## 1. Before-and-After Summary Table (All Scene Boxes & Car Detector Tracks)",
        "",
        "| Scene | Scope | Boxes (Before → After) | Track IDs (Before → After) | Singletons (Before → After) | Matched GT Singletons / FP Blips (After) | Median / Max Track Len (After) | GT ID Switches @0.30 (Before → After) | Incorrect Merge Tracks @0.30 (Before → After) | Track Purity @0.30 (After) |",
        "|---|---|---:|---:|---:|---|---:|---:|---:|---:|",
    ]
    for sname in ("scene-0103", "scene-0916"):
        b = scenes_out[sname]["before"]
        a = scenes_out[sname]["after"]
        b_car = b["car_tracks_length_stats"]
        a_car = a["car_tracks_length_stats"]
        b_all = b["all_tracks_length_stats"]
        a_all = a["all_tracks_length_stats"]
        bi = b["identity_iou3d_030"]
        ai = a["identity_iou3d_030"]
        lines.append(
            f"| `{sname}` | All DB boxes | {b['all_boxes_count']} → {a['all_boxes_count']} | "
            f"{b_all['n_tracks']} → {a_all['n_tracks']} | {b_all['singletons']} → {a_all['singletons']} | "
            f"- | {a_all['median']} / {a_all['max']} | - | - | - |"
        )
        lines.append(
            f"| `{sname}` | `detector_import` cars | {b['car_detector_boxes_count']} → {a['car_detector_boxes_count']} | "
            f"{b_car['n_tracks']} → {a_car['n_tracks']} | {b_car['singletons']} → {a_car['singletons']} | "
            f"{ai['matched_singletons']} GT / {ai['unmatched_fp_singletons']} FP | {a_car['median']} / {a_car['max']} | "
            f"{bi['gt_id_switches']} → {ai['gt_id_switches']} | {bi['incorrect_merge_tracks']} → {ai['incorrect_merge_tracks']} | "
            f"{ai['pred_track_purity']*100:.2f}% |"
        )

    lines.extend([
        "",
        "## 2. Re-Import Idempotence & Human-Edit Preservation Check",
        "",
        f"- Normal re-import (`force=False`): `idempotent_skips={idemp_verify['normal_replay_idempotent_skips']}`, `imported={idemp_verify['normal_replay_imported']}`, `duplicates_created={idemp_verify['normal_replay_duplicates_created']}`.",
        f"- Forced re-import (`force=True`) after confirming 2 keyframes (`F{idemp_verify['tested_keyframe_frames'][0]}`, `F{idemp_verify['tested_keyframe_frames'][1]}`) and editing geometry on `{idemp_verify['tested_human_track_id']}`: "
        f"`duplicates_created={idemp_verify['force_replay_duplicates_created']}`, `human_left_keyframe_preserved={idemp_verify['human_left_keyframe_preserved']}`, "
        f"`human_right_edited_keyframe_preserved={idemp_verify['human_right_edited_keyframe_preserved']}`, `human_interpolated_boxes_preserved={idemp_verify['human_interpolated_boxes_preserved']}` (`{idemp_verify['interpolated_box_count']}` interpolated boxes intact), "
        f"`max_duplicate_bev_iou_on_edited_frames={idemp_verify['max_duplicate_bev_iou_on_edited_frames']}`.",
        "",
        "## 3. Concrete Case Inspections (Close Passing, Occlusions, Entry/Exit)",
        "",
    ])
    for sname in ("scene-0103", "scene-0916"):
        cs = scenes_out[sname]["case_studies"]
        a = scenes_out[sname]["after"]
        ai = a["identity_iou3d_030"]
        lines.append(f"### `{sname}`")
        lines.append(
            f"- **Close-passing vehicle pairs (`<= 6.0 m` same-frame)**: `{cs['close_passing_kept_distinct']}/{cs['close_passing_total_pairs']}` distinct GT pairs kept separate predicted `track_id`s."
        )
        for ex in cs["close_passing_examples"][:4]:
            lines.append(
                f"  - F{ex['closest_frame']} (`d={ex['min_distance_m']} m`): GT `{ex['gt_a'][:8]}` (disp `{ex['gt_a_displacement_m']} m`, pred `{ex['pred_ids_a']}`) vs GT `{ex['gt_b'][:8]}` (disp `{ex['gt_b_displacement_m']} m`, pred `{ex['pred_ids_b']}`) -> kept distinct: `{ex['kept_distinct_ids']}`."
            )
        lines.append(
            f"- **Temporary occlusions / detection dropouts**: `{cs['occlusions_preserved_count']}` gaps bridged with identical persistent `track_id` vs `{cs['occlusions_split_count']}` split into new tracks (surfaced to Studio Re-ID review)."
        )
        for ex in cs["occlusions_preserved_examples"][:4]:
            lines.append(
                f"  - Preserved: GT `{ex['gt_instance_token'][:8]}` absent `{ex['missing_frames_count']}` frame(s) (`F{ex['last_before_gap_frame']} -> F{ex['first_after_gap_frame']}`), kept `{ex['pred_id_before']}` (pure=`{ex['pred_track_is_pure']}`)."
            )
        for ex in cs["occlusions_split_examples"][:3]:
            lines.append(
                f"  - Split (long/hard occlusion): GT `{ex['gt_instance_token'][:8]}` absent `{ex['missing_frames_count']}` frame(s) (`F{ex['last_before_gap_frame']} -> F{ex['first_after_gap_frame']}`), `{ex['pred_id_before']}` -> `{ex['pred_id_after']}`."
            )
        lines.append(
            f"- **Mid-scene entries & early exits (`>= 5` matched frames)**: `{cs['entries_exits_clean_count']}/{cs['entries_exits_total']}` maintained one pure, consistent `track_id`."
        )
        for ex in cs["entries_exits_examples"][:4]:
            lines.append(
                f"  - `{ex['kind']}`: GT `{ex['gt_instance_token'][:8]}` matched F{ex['matched_span'][0]}–F{ex['matched_span'][1]} (`{ex['matched_span'][2]}` frames) -> `{ex['pred_ids']}` (pure=`{ex['no_false_merge']}`)."
            )
        if ai["incorrect_merges_detail"]:
            lines.append(f"- **Remaining Incorrect Merges (`{len(ai['incorrect_merges_detail'])}` track(s))**:")
            for mg in ai["incorrect_merges_detail"]:
                lines.append(
                    f"  - `{mg['pred_track_id']}` merged GT instances `{[g[:8] for g in mg['distinct_gt_instances']]}` (`impure_boxes={mg['impure_box_count']}`)."
                )
        else:
            lines.append("- **Remaining Incorrect Merges**: `0` (100.0% predicted track purity!).")
        lines.append("")

    out_md.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {out_json} and {out_md}")
    for sname in ("scene-0103", "scene-0916"):
        b = scenes_out[sname]["before"]
        a = scenes_out[sname]["after"]
        print(
            f"[{sname}] ALL: boxes {b['all_boxes_count']}->{a['all_boxes_count']}, "
            f"tracks {b['all_tracks_length_stats']['n_tracks']}->{a['all_tracks_length_stats']['n_tracks']}, "
            f"singletons {b['all_tracks_length_stats']['singletons']}->{a['all_tracks_length_stats']['singletons']} | "
            f"CARS: tracks {b['car_tracks_length_stats']['n_tracks']}->{a['car_tracks_length_stats']['n_tracks']}, "
            f"singletons {b['car_tracks_length_stats']['singletons']}->{a['car_tracks_length_stats']['singletons']}, "
            f"switches@0.30 {b['identity_iou3d_030']['gt_id_switches']}->{a['identity_iou3d_030']['gt_id_switches']}, "
            f"merges@0.30 {b['identity_iou3d_030']['incorrect_merge_tracks']}->{a['identity_iou3d_030']['incorrect_merge_tracks']}, "
            f"purity@0.30 {a['identity_iou3d_030']['pred_track_purity']:.4f}"
        )
    print("IDEMPOTENCE:", json.dumps(idemp_verify))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

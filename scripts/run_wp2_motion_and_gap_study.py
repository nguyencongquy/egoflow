#!/usr/bin/env python3
"""Reproducible CPU benchmark for WP2: motion adapters, LiDAR refinement, calibration & active anchors.

Evaluates on real local `work/nuscenes-mini` (all native categories):
1. Equal-input 2A comparison: `auto` (`auto_hermite`) vs `c09_2a` (+ `linear` reference).
2. Equal-input MA comparison (where real neighboring confirmed anchors exist):
   `dynamic` (`phase_b_ma`) vs `c09_ma` vs `c07_ma`.
   All stratified separately by `stationary`, `road_vehicle`, and `vru` (`pedestrian`, `bicycle`, `motorcycle`)
   at exact unrounded `3D IoU >= 0.95` (plus `3D IoU > 0.95` and `C10 Strict` separately named).
3. Multi-frame LiDAR foreground refinement vs unchanged baseline decomposing **center**, **orientation**,
   and **size** impact separately on real `.pcd.bin` point clouds.
4. `mini_train` (8 scenes) open-dev calibration of `P(3D IoU >= 0.95)` evaluated on held-out `mini_val`
   (2 scenes; small-cluster & retrospective confirmation explicitly disclosed).
5. Active extra human anchor selection (`select_active_review_frames`, strictly label-free) vs
   equal-budget fixed/uniform grid vs offline GT oracle maximum (reported strictly separately!).

Writes:
- `artifacts/outputs/G05-Studio-Production/WP2_MOTION_AND_GAP_REPORT.json`
- `artifacts/outputs/G05-Studio-Production/WP2_MOTION_AND_GAP_REPORT.md`
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import platform
import sys
import time
from typing import Any, Sequence

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "backend"))

from n1_02b.contract import AnchorBox, ProposalBox, TargetQuery, wrap_angle_rad, yaw_from_quat
from n1_02b.gap_calibration import (
    MINI_TRAIN_CALIBRATION_TABLE,
    calibrate_lookup_table_from_observations,
    classify_observable_motion_bucket,
    estimate_segment_uncertainty,
    gap_s_to_bucket,
    select_active_review_frames,
)
from n1_02b.metrics import box_3d_iou, oriented_bev_iou
from n1_02b.motion_adapters import (
    SUPPORTED_CURVE_MODES,
    predict_segment_boxes,
    refine_segment_with_lidar,
)
from n1_02b.nuscenes_mini import GroundTruthBox, NuScenesMiniDataset, SceneTimeline
from n1_02b.track_lifecycle import classify_category_family

DEFAULT_DATAROOT = Path("data/nuscenes-mini")
DEFAULT_OUT_DIR = Path("artifacts/outputs/G05-Studio-Production")
_US_TO_S = 1_000_000.0


def _vru_subbucket(category_name: str) -> str | None:
    key = category_name.strip().lower()
    if key.startswith("human.pedestrian.") or key == "pedestrian":
        return "pedestrian"
    if key in ("vehicle.bicycle", "bicycle"):
        return "bicycle"
    if key in ("vehicle.motorcycle", "motorcycle"):
        return "motorcycle"
    if key == "animal":
        return "animal"
    return None


def _eval_box_vs_gt(pred: ProposalBox, gt: GroundTruthBox) -> dict[str, Any]:
    dx = float(pred.center_xyz[0]) - float(gt.center_xyz[0])
    dy = float(pred.center_xyz[1]) - float(gt.center_xyz[1])
    dz = float(pred.center_xyz[2]) - float(gt.center_xyz[2])
    xyz_err = math.sqrt(dx * dx + dy * dy + dz * dz)
    yaw_err = math.degrees(abs(wrap_angle_rad(yaw_from_quat(pred.rotation_wxyz) - yaw_from_quat(gt.rotation_wxyz))))
    size_err = (
        abs(float(pred.size_wlh[0]) - float(gt.size_wlh[0]))
        + abs(float(pred.size_wlh[1]) - float(gt.size_wlh[1]))
        + abs(float(pred.size_wlh[2]) - float(gt.size_wlh[2]))
    ) / 3.0
    bev_iou = oriented_bev_iou(
        pred.center_xyz, pred.size_wlh, pred.rotation_wxyz, gt.center_xyz, gt.size_wlh, gt.rotation_wxyz
    )
    iou_3d = box_3d_iou(
        pred.center_xyz, pred.size_wlh, pred.rotation_wxyz, gt.center_xyz, gt.size_wlh, gt.rotation_wxyz
    )
    return {
        "xyz_err_m": xyz_err,
        "yaw_err_deg": yaw_err,
        "size_err_m": size_err,
        "bev_iou": bev_iou,
        "iou_3d": iou_3d,
        "pass_iou_095_gte": iou_3d >= 0.95,
        "pass_iou_095_gt": iou_3d > 0.95,
        "pass_c10_strict": (xyz_err <= 0.30 and yaw_err <= 5.0 and iou_3d >= 0.70),
        "pass_bev_070": bev_iou >= 0.70,
    }


def _summarize_eval_rows(rows: Sequence[dict[str, Any]], *, n_windows: int | None = None, all_pass_windows: int | None = None) -> dict[str, Any]:
    n = len(rows)
    if n == 0:
        return {
            "n_boxes": 0,
            "n_windows": n_windows or 0,
            "pass_rate_iou_095_gte": None,
            "pass_rate_iou_095_gt": None,
            "pass_rate_c10_strict": None,
            "bev_recall_070": None,
            "mean_iou_3d": None,
            "median_xyz_err_m": None,
            "median_yaw_err_deg": None,
            "mean_size_err_m": None,
            "all_interior_pass_095_rate": None,
        }
    xyzs = sorted(r["xyz_err_m"] for r in rows)
    yaws = sorted(r["yaw_err_deg"] for r in rows)
    mid = n // 2
    out: dict[str, Any] = {
        "n_boxes": n,
        "n_windows": n_windows if n_windows is not None else len({r.get("window_id") for r in rows}),
        "pass_count_iou_095_gte": sum(1 for r in rows if r["pass_iou_095_gte"]),
        "pass_rate_iou_095_gte": round(sum(1 for r in rows if r["pass_iou_095_gte"]) / n, 6),
        "pass_rate_iou_095_gt": round(sum(1 for r in rows if r["pass_iou_095_gt"]) / n, 6),
        "pass_rate_c10_strict": round(sum(1 for r in rows if r["pass_c10_strict"]) / n, 6),
        "bev_recall_070": round(sum(1 for r in rows if r["pass_bev_070"]) / n, 6),
        "mean_iou_3d": round(sum(r["iou_3d"] for r in rows) / n, 6),
        "median_xyz_err_m": round(xyzs[mid], 6),
        "median_yaw_err_deg": round(yaws[mid], 6),
        "mean_size_err_m": round(sum(r["size_err_m"] for r in rows) / n, 6),
    }
    if n_windows is not None and all_pass_windows is not None and n_windows > 0:
        out["all_interior_pass_095_rate"] = round(all_pass_windows / n_windows, 6)
    return out


def _collect_split_tracks(
    dataset: NuScenesMiniDataset,
    split: str,
) -> list[tuple[SceneTimeline, dict[str, dict[int, GroundTruthBox]]]]:
    """Group all native-category GT tracks per scene strictly for offline evaluation."""
    gt_store = dataset.ground_truth_store()
    out: list[tuple[SceneTimeline, dict[str, dict[int, GroundTruthBox]]]] = []
    for scene in dataset.split_scenes(split):
        tracks_by_id: dict[str, dict[int, GroundTruthBox]] = {}
        for fr in scene.frames:
            for tid, gt in gt_store.frame_tracks(scene.scene_token, fr.frame_index).items():
                tracks_by_id.setdefault(tid, {})[fr.frame_index] = gt
        out.append((scene, tracks_by_id))
    return out


def _build_fixed_stride_windows(
    scene_tracks: Sequence[tuple[SceneTimeline, dict[str, dict[int, GroundTruthBox]]]],
    stride: int,
) -> list[dict[str, Any]]:
    """Build clean-contiguous track-fixed-grid windows with optional outer scheduled anchors."""
    windows: list[dict[str, Any]] = []
    for scene, tracks_by_id in scene_tracks:
        frames_by_idx = {f.frame_index: f for f in scene.frames}
        for tid in sorted(tracks_by_id):
            by_f = tracks_by_id[tid]
            fs = sorted(by_f)
            if len(fs) < 3:
                continue
            kfs = [f for f in fs if f % stride == 0]
            if len(kfs) < 2:
                continue
            for i in range(len(kfs) - 1):
                fl, fr_i = kfs[i], kfs[i + 1]
                if fr_i - fl != stride:
                    continue
                if any(fm not in by_f for fm in range(fl + 1, fr_i)):
                    continue
                l_gt = by_f[fl]
                r_gt = by_f[fr_i]
                l_adj = NuScenesMiniDataset.confirmed_anchor_from_gt(by_f[kfs[i - 1]]) if i > 0 else None
                r_adj = NuScenesMiniDataset.confirmed_anchor_from_gt(by_f[kfs[i + 2]]) if (i + 2) < len(kfs) else None
                la = NuScenesMiniDataset.confirmed_anchor_from_gt(l_gt)
                ra = NuScenesMiniDataset.confirmed_anchor_from_gt(r_gt)
                queries = [
                    NuScenesMiniDataset.make_target_query(frames_by_idx[fm], tid)
                    for fm in range(fl + 1, fr_i)
                ]
                gts = [by_f[fm] for fm in range(fl + 1, fr_i)]
                cat = l_gt.category_name
                fam = classify_category_family(cat)
                d_xy = math.hypot(r_gt.center_xyz[0] - l_gt.center_xyz[0], r_gt.center_xyz[1] - l_gt.center_xyz[1])
                dz = abs(r_gt.center_xyz[2] - l_gt.center_xyz[2])
                dyaw_deg = abs(
                    math.degrees(wrap_angle_rad(yaw_from_quat(r_gt.rotation_wxyz) - yaw_from_quat(l_gt.rotation_wxyz)))
                )
                windows.append(
                    {
                        "window_id": f"{scene.scene_name}:{tid[:8]}:F{fl}-F{fr_i}",
                        "scene": scene,
                        "scene_name": scene.scene_name,
                        "scene_token": scene.scene_token,
                        "track_id": tid,
                        "category_name": cat,
                        "class_family": fam,
                        "vru_subbucket": _vru_subbucket(cat),
                        "motion_bucket": classify_observable_motion_bucket(d_xy, dz, dyaw_deg),
                        "is_moving": (d_xy >= 0.25 or dyaw_deg >= 10.0),
                        "dt_s": (ra.timestamp_us - la.timestamp_us) / _US_TO_S,
                        "left_anchor": la,
                        "right_anchor": ra,
                        "left_adjacent": l_adj,
                        "right_adjacent": r_adj,
                        "has_neighbor_anchor": (l_adj is not None or r_adj is not None),
                        "queries": queries,
                        "gts": gts,
                    }
                )
    return windows


def run_motion_comparison(
    scene_tracks: Sequence[tuple[SceneTimeline, dict[str, dict[int, GroundTruthBox]]]],
    *,
    split_name: str,
    strides: Sequence[int] = (2, 4, 8),
) -> dict[str, Any]:
    """Compare equal-input 2A (auto vs c09_2a) and MA (dynamic vs c09_ma vs c07_ma) stratified by family."""
    out: dict[str, Any] = {"split": split_name, "by_stride": {}}
    modes = ("linear", "auto", "c09_2a", "dynamic", "c09_ma", "c07_ma")

    for stride in strides:
        windows = _build_fixed_stride_windows(scene_tracks, stride)
        ma_eligible_windows = [w for w in windows if w["has_neighbor_anchor"]]
        stride_key = f"S{stride:02d}_{stride * 0.5:.1f}s"

        def _eval_subset(win_list: Sequence[dict[str, Any]], mode_subset: Sequence[str]) -> dict[str, Any]:
            mode_out: dict[str, Any] = {}
            for mode in mode_subset:
                all_rows: list[dict[str, Any]] = []
                by_fam: dict[str, list[dict[str, Any]]] = defaultdict(list)
                by_vru: dict[str, list[dict[str, Any]]] = defaultdict(list)
                by_motion: dict[str, list[dict[str, Any]]] = defaultdict(list)
                win_all_pass = 0
                fam_win_pass: dict[str, int] = defaultdict(int)
                fam_win_tot: dict[str, int] = defaultdict(int)

                t0 = time.perf_counter()
                for w in win_list:
                    props = predict_segment_boxes(
                        w["left_anchor"],
                        w["right_anchor"],
                        w["queries"],
                        curve_mode=mode,
                        category_name=w["category_name"],
                        left_adjacent=w["left_adjacent"],
                        right_adjacent=w["right_adjacent"],
                    )
                    w_pass = True
                    for p, gt in zip(props, w["gts"]):
                        ev = _eval_box_vs_gt(p, gt)
                        ev["window_id"] = w["window_id"]
                        all_rows.append(ev)
                        by_fam[w["class_family"]].append(ev)
                        if w["vru_subbucket"]:
                            by_vru[w["vru_subbucket"]].append(ev)
                        by_motion["moving" if w["is_moving"] else "stationary"].append(ev)
                        if not ev["pass_iou_095_gte"]:
                            w_pass = False
                    fam_win_tot[w["class_family"]] += 1
                    if w_pass:
                        win_all_pass += 1
                        fam_win_pass[w["class_family"]] += 1
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                mean_lat_ms = elapsed_ms / max(1, len(win_list))

                mode_out[mode] = {
                    "overall": _summarize_eval_rows(
                        all_rows, n_windows=len(win_list), all_pass_windows=win_all_pass
                    ),
                    "by_class_family": {
                        fam: _summarize_eval_rows(
                            by_fam.get(fam, ()),
                            n_windows=fam_win_tot.get(fam, 0),
                            all_pass_windows=fam_win_pass.get(fam, 0),
                        )
                        for fam in ("stationary", "road_vehicle", "vru")
                    },
                    "by_vru_subclass": {
                        sub: _summarize_eval_rows(by_vru.get(sub, ()))
                        for sub in ("pedestrian", "bicycle", "motorcycle")
                    },
                    "by_motion": {
                        m: _summarize_eval_rows(by_motion.get(m, ()))
                        for m in ("stationary", "moving")
                    },
                    "mean_window_latency_ms": round(mean_lat_ms, 4),
                    "total_elapsed_ms": round(elapsed_ms, 2),
                }
            return mode_out

        out["by_stride"][stride_key] = {
            "n_windows_all": len(windows),
            "n_windows_with_real_neighbors": len(ma_eligible_windows),
            "equal_input_2a_all_windows": _eval_subset(windows, ("linear", "auto", "c09_2a")),
            "equal_input_ma_with_neighbors": _eval_subset(
                ma_eligible_windows, ("auto", "dynamic", "c09_ma", "c07_ma")
            ),
            "all_modes_on_all_windows": _eval_subset(windows, modes),
        }
    return out


def run_lidar_refinement_study(
    scene_tracks: Sequence[tuple[SceneTimeline, dict[str, dict[int, GroundTruthBox]]]],
    dataroot: Path,
    *,
    split_name: str,
    strides: Sequence[int] = (4, 8),
) -> dict[str, Any]:
    """Compare multi-frame LiDAR refinement vs baseline decomposing center, orientation, and size."""
    pcd_cache: dict[str, list[tuple[float, float, float]]] = {}
    out: dict[str, Any] = {"split": split_name, "by_stride": {}}

    for stride in strides:
        windows = _build_fixed_stride_windows(scene_tracks, stride)
        # Focus on hard / moving segments (d_xy >= 0.25m or dyaw >= 10deg) where refinement matters
        hard_windows = [w for w in windows if w["is_moving"]]
        stride_key = f"S{stride:02d}_{stride * 0.5:.1f}s"

        arm_names = ("unchanged_baseline", "center_only", "orientation_only", "size_only", "full_refined")
        rows_by_arm: dict[str, list[dict[str, Any]]] = {a: [] for a in arm_names}
        fam_rows_by_arm: dict[str, dict[str, list[dict[str, Any]]]] = {
            a: defaultdict(list) for a in arm_names
        }

        n_accepted = 0
        n_total_boxes = 0
        sum_dc = sum_dyaw = sum_dsize = sum_pts = 0.0
        t0 = time.perf_counter()

        for w in hard_windows:
            frames_by_idx = {f.frame_index: f for f in w["scene"].frames}
            base_props = predict_segment_boxes(
                w["left_anchor"],
                w["right_anchor"],
                w["queries"],
                curve_mode="auto",
                category_name=w["category_name"],
            )
            ref = refine_segment_with_lidar(
                w["left_anchor"],
                w["right_anchor"],
                base_props,
                frames_by_idx,
                dataroot,
                category_name=w["category_name"],
                enable_size_check=True,
                pcd_cache=pcd_cache,
            )
            arm_boxes = {
                "unchanged_baseline": base_props,
                "center_only": ref["center_only_boxes"],
                "orientation_only": ref["orientation_only_boxes"],
                "size_only": ref["size_only_boxes"],
                "full_refined": ref["refined_boxes"],
            }
            for diag in ref["per_box_diagnostics"]:
                n_total_boxes += 1
                if diag["accepted"]:
                    n_accepted += 1
                sum_dc += diag["delta_center_m"]
                sum_dyaw += abs(diag["delta_yaw_deg"])
                sum_dsize += sum(abs(v) for v in diag["delta_size_m"]) / 3.0
                sum_pts += diag["point_support"]

            for arm in arm_names:
                for p, gt in zip(arm_boxes[arm], w["gts"]):
                    ev = _eval_box_vs_gt(p, gt)
                    ev["window_id"] = w["window_id"]
                    rows_by_arm[arm].append(ev)
                    fam_rows_by_arm[arm][w["class_family"]].append(ev)

        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        def _paired_flips(base_list: Sequence[dict[str, Any]], cand_list: Sequence[dict[str, Any]]) -> dict[str, Any]:
            f2p_095 = sum(1 for b, c in zip(base_list, cand_list) if (not b["pass_iou_095_gte"]) and c["pass_iou_095_gte"])
            p2f_095 = sum(1 for b, c in zip(base_list, cand_list) if b["pass_iou_095_gte"] and (not c["pass_iou_095_gte"]))
            f2p_str = sum(1 for b, c in zip(base_list, cand_list) if (not b["pass_c10_strict"]) and c["pass_c10_strict"])
            p2f_str = sum(1 for b, c in zip(base_list, cand_list) if b["pass_c10_strict"] and (not c["pass_c10_strict"]))
            n_c = max(1, len(base_list))
            return {
                "iou_095_fail_to_pass": f2p_095,
                "iou_095_pass_to_fail": p2f_095,
                "iou_095_net_gain": f2p_095 - p2f_095,
                "c10_strict_fail_to_pass": f2p_str,
                "c10_strict_pass_to_fail": p2f_str,
                "c10_strict_net_gain": f2p_str - p2f_str,
                "delta_mean_iou_3d": round(
                    (sum(c["iou_3d"] for c in cand_list) - sum(b["iou_3d"] for b in base_list)) / n_c, 6
                ),
                "delta_mean_xyz_err_m": round(
                    (sum(c["xyz_err_m"] for c in cand_list) - sum(b["xyz_err_m"] for b in base_list)) / n_c, 6
                ),
                "delta_mean_yaw_err_deg": round(
                    (sum(c["yaw_err_deg"] for c in cand_list) - sum(b["yaw_err_deg"] for b in base_list)) / n_c, 6
                ),
            }

        arm_summary: dict[str, Any] = {}
        for arm in arm_names:
            arm_summary[arm] = {
                "overall": _summarize_eval_rows(rows_by_arm[arm]),
                "paired_vs_baseline": (
                    None if arm == "unchanged_baseline" else _paired_flips(rows_by_arm["unchanged_baseline"], rows_by_arm[arm])
                ),
                "by_class_family": {
                    fam: _summarize_eval_rows(fam_rows_by_arm[arm].get(fam, ()))
                    for fam in ("stationary", "road_vehicle", "vru")
                },
            }

        out["by_stride"][stride_key] = {
            "n_hard_moving_windows": len(hard_windows),
            "n_boxes": n_total_boxes,
            "n_refined_accepted": n_accepted,
            "accept_rate": round(n_accepted / max(1, n_total_boxes), 6),
            "mean_delta_center_m": round(sum_dc / max(1, n_total_boxes), 6),
            "mean_delta_yaw_deg": round(sum_dyaw / max(1, n_total_boxes), 6),
            "mean_delta_size_m": round(sum_dsize / max(1, n_total_boxes), 6),
            "mean_point_support": round(sum_pts / max(1, n_total_boxes), 3),
            "total_elapsed_ms": round(elapsed_ms, 2),
            "mean_ms_per_box": round(elapsed_ms / max(1, n_total_boxes), 4),
            "decomposed_arms": arm_summary,
        }
    return out


def run_calibration_verification(
    train_tracks: Sequence[tuple[SceneTimeline, dict[str, dict[int, GroundTruthBox]]]],
    val_tracks: Sequence[tuple[SceneTimeline, dict[str, dict[int, GroundTruthBox]]]],
) -> dict[str, Any]:
    """Fit lookup table strictly on `mini_train` (8 scenes) and evaluate held-out `mini_val` calibration."""
    train_obs: list[dict[str, Any]] = []
    for stride in (2, 4, 8, 12, 16):
        for w in _build_fixed_stride_windows(train_tracks, stride):
            props = predict_segment_boxes(
                w["left_anchor"], w["right_anchor"], w["queries"], curve_mode="auto", category_name=w["category_name"]
            )
            gb = gap_s_to_bucket(w["dt_s"])
            for p, gt in zip(props, w["gts"]):
                iou = box_3d_iou(p.center_xyz, p.size_wlh, p.rotation_wxyz, gt.center_xyz, gt.size_wlh, gt.rotation_wxyz)
                train_obs.append(
                    {
                        "class_family": w["class_family"],
                        "motion_bucket": w["motion_bucket"],
                        "gap_bucket": gb,
                        "pass_iou_095": iou >= 0.95,
                    }
                )
    fitted_table = calibrate_lookup_table_from_observations(train_obs)
    matches_baked = fitted_table == MINI_TRAIN_CALIBRATION_TABLE

    # Evaluate held-out mini_val calibration (strictly unseen during table fit)
    val_preds: list[tuple[float, float, str]] = []
    support_counts: dict[str, int] = defaultdict(int)
    fam_preds: dict[str, list[tuple[float, float]]] = defaultdict(list)

    for stride in (2, 4, 8):
        for w in _build_fixed_stride_windows(val_tracks, stride):
            props = predict_segment_boxes(
                w["left_anchor"], w["right_anchor"], w["queries"], curve_mode="auto", category_name=w["category_name"]
            )
            unc = estimate_segment_uncertainty(
                w["left_anchor"],
                w["right_anchor"],
                props,
                category_name=w["category_name"],
                left_adjacent=w["left_adjacent"],
                right_adjacent=w["right_adjacent"],
                calibration_table=fitted_table,
            )
            support_counts[unc.calibration_support] += len(props)
            if unc.est_pass_prob_095 is None:
                continue
            for p, gt in zip(props, w["gts"]):
                iou = box_3d_iou(p.center_xyz, p.size_wlh, p.rotation_wxyz, gt.center_xyz, gt.size_wlh, gt.rotation_wxyz)
                y = 1.0 if iou >= 0.95 else 0.0
                val_preds.append((float(unc.est_pass_prob_095), y, w["class_family"]))
                fam_preds[w["class_family"]].append((float(unc.est_pass_prob_095), y))

    def _brier_ece(pairs: Sequence[tuple[float, float]]) -> dict[str, Any]:
        n = len(pairs)
        if n == 0:
            return {"n": 0, "brier": None, "ece": None, "mean_pred": None, "empirical_rate": None}
        brier = sum((p - y) ** 2 for p, y in pairs) / n
        bins = [[] for _ in range(10)]
        for p, y in pairs:
            bi = min(9, int(p * 10.0))
            bins[bi].append((p, y))
        ece = sum((len(b) / n) * abs(sum(p for p, _ in b) / len(b) - sum(y for _, y in b) / len(b)) for b in bins if b)
        return {
            "n": n,
            "brier": round(brier, 6),
            "ece": round(ece, 6),
            "mean_pred": round(sum(p for p, _ in pairs) / n, 6),
            "empirical_rate": round(sum(y for _, y in pairs) / n, 6),
        }

    return {
        "calibrated_on_split": "mini_train (8 scenes; 0 mini_val / 0 official_val exposure)",
        "n_calibration_observations": len(train_obs),
        "matches_runtime_baked_table": matches_baked,
        "held_out_mini_val": {
            "overall": _brier_ece([(p, y) for p, y, _ in val_preds]),
            "by_class_family": {fam: _brier_ece(fam_preds.get(fam, ())) for fam in ("stationary", "road_vehicle", "vru")},
            "support_level_box_counts": dict(sorted(support_counts.items())),
        },
        "recommended_max_gap_s_at_iou_095": {
            f"{fam}:{mb}": _rec_gap_summary(fam, mb, fitted_table)
            for fam in ("stationary", "road_vehicle", "vru")
            for mb in ("exact_static", "jitter_static", "moving_straight", "turn")
        },
    }


def _rec_gap_summary(fam: str, mb: str, table: dict[tuple[str, str, str], tuple[int, int]]) -> dict[str, Any]:
    bins_info = {}
    rec_gap: float | None = None
    first_ok = False
    stopped = False
    for bname, g_s in (("1s", 1.0), ("2s", 2.0), ("4s", 4.0), ("6s", 6.0), ("8s+", 8.0)):
        rec = table.get((fam, mb, bname))
        if rec is None:
            bins_info[bname] = {"n": 0, "p_095": None}
            stopped = True
            continue
        p = rec[0] / rec[1] if rec[1] > 0 else None
        bins_info[bname] = {"n": rec[1], "p_095": round(p, 4) if p is not None else None}
        if not stopped:
            if rec[1] >= 15:
                if bname == "1s":
                    first_ok = True
                if p is not None and p >= 0.95:
                    rec_gap = g_s
                else:
                    stopped = True
            else:
                stopped = True
    return {
        "recommended_max_gap_s": rec_gap if rec_gap is not None else (0.5 if first_ok else None),
        "bins": bins_info,
    }


def run_active_anchor_study(
    scene_tracks: Sequence[tuple[SceneTimeline, dict[str, dict[int, GroundTruthBox]]]],
    *,
    split_name: str,
    base_stride: int = 8,
    budgets: Sequence[int] = (10, 20, 40),
    curve_mode: str = "auto",
) -> dict[str, Any]:
    """Compare active +1/budget anchor selection vs equal-budget uniform grid vs offline GT oracle."""
    # Build continuous track chains anchored initially at base_stride (S08 = 4s)
    track_items: list[dict[str, Any]] = []
    for scene, tracks_by_id in scene_tracks:
        frames_by_idx = {f.frame_index: f for f in scene.frames}
        for tid in sorted(tracks_by_id):
            by_f = tracks_by_id[tid]
            fs = sorted(by_f)
            if len(fs) < 3:
                continue
            init_kfs = sorted({f for f in fs if f % base_stride == 0 or f == fs[0] or f == fs[-1]})
            if len(init_kfs) < 2:
                continue
            cat = by_f[fs[0]].category_name
            track_items.append(
                {
                    "scene": scene,
                    "scene_token": scene.scene_token,
                    "scene_name": scene.scene_name,
                    "frames_by_idx": frames_by_idx,
                    "track_id": tid,
                    "category_name": cat,
                    "class_family": classify_category_family(cat),
                    "by_f": by_f,
                    "init_kfs": init_kfs,
                }
            )

    def _eval_track_anchor_map(anchors_by_key: dict[tuple[str, str], list[int]]) -> dict[str, Any]:
        interior_pass = 0
        interior_tot = 0
        whole_pass = 0
        whole_tot = 0
        manual_anchors_total = 0
        fam_int: dict[str, list[int]] = defaultdict(lambda: [0, 0])

        for item in track_items:
            key = (item["scene_token"], item["track_id"])
            kfs = sorted(set(anchors_by_key[key]))
            by_f = item["by_f"]
            frs = item["frames_by_idx"]
            manual_anchors_total += len(kfs)
            whole_pass += len(kfs)
            whole_tot += len(kfs)
            for i in range(len(kfs) - 1):
                fl, fr_i = kfs[i], kfs[i + 1]
                if fr_i - fl <= 1:
                    continue
                inter_fs = [fm for fm in range(fl + 1, fr_i) if fm in by_f]
                if not inter_fs:
                    continue
                la = NuScenesMiniDataset.confirmed_anchor_from_gt(by_f[fl])
                ra = NuScenesMiniDataset.confirmed_anchor_from_gt(by_f[fr_i])
                qs = [NuScenesMiniDataset.make_target_query(frs[fm], item["track_id"]) for fm in inter_fs]
                props = predict_segment_boxes(la, ra, qs, curve_mode=curve_mode, category_name=item["category_name"])
                for p in props:
                    gt = by_f[p.frame_index]
                    iou = box_3d_iou(p.center_xyz, p.size_wlh, p.rotation_wxyz, gt.center_xyz, gt.size_wlh, gt.rotation_wxyz)
                    ok = 1 if iou >= 0.95 else 0
                    interior_pass += ok
                    interior_tot += 1
                    whole_pass += ok
                    whole_tot += 1
                    fam_int[item["class_family"]][0] += ok
                    fam_int[item["class_family"]][1] += 1

        return {
            "manual_anchors_total": manual_anchors_total,
            "interior_boxes_evaluated": interior_tot,
            "interior_pass_095_count": interior_pass,
            "interior_pass_095_rate": round(interior_pass / max(1, interior_tot), 6),
            "whole_track_boxes_total": whole_tot,
            "whole_track_recall_095": round(whole_pass / max(1, whole_tot), 6),
            "interior_by_family": {
                fam: {
                    "n_boxes": fam_int[fam][1],
                    "pass_095_rate": round(fam_int[fam][0] / max(1, fam_int[fam][1]), 6),
                }
                for fam in ("stationary", "road_vehicle", "vru")
            },
        }

    # Build Stage A strictly label-free segments from initial S08 grid anchors
    init_anchors_map: dict[tuple[str, str], list[int]] = {}
    stage_a_segments: list[dict[str, Any]] = []
    # Also precompute offline GT oracle gains per (track, window, candidate_frame) — STRICTLY OFFLINE ONLY!
    oracle_candidates: list[dict[str, Any]] = []

    for item in track_items:
        key = (item["scene_token"], item["track_id"])
        kfs = list(item["init_kfs"])
        init_anchors_map[key] = kfs
        by_f = item["by_f"]
        frs = item["frames_by_idx"]
        for i in range(len(kfs) - 1):
            fl, fr_i = kfs[i], kfs[i + 1]
            if fr_i - fl <= 1:
                continue
            inter_fs = [fm for fm in range(fl + 1, fr_i) if fm in by_f]
            if not inter_fs:
                continue
            la = NuScenesMiniDataset.confirmed_anchor_from_gt(by_f[fl])
            ra = NuScenesMiniDataset.confirmed_anchor_from_gt(by_f[fr_i])
            l_adj = NuScenesMiniDataset.confirmed_anchor_from_gt(by_f[kfs[i - 1]]) if i > 0 else None
            r_adj = NuScenesMiniDataset.confirmed_anchor_from_gt(by_f[kfs[i + 2]]) if (i + 2) < len(kfs) else None
            qs = [NuScenesMiniDataset.make_target_query(frs[fm], item["track_id"]) for fm in range(fl + 1, fr_i)]
            props_auto = predict_segment_boxes(la, ra, qs, curve_mode="auto", category_name=item["category_name"])
            props_lin = predict_segment_boxes(la, ra, qs, curve_mode="linear", category_name=item["category_name"])
            props_ma = predict_segment_boxes(
                la, ra, qs, curve_mode="dynamic", category_name=item["category_name"], left_adjacent=l_adj, right_adjacent=r_adj
            )
            dis_by_f = {
                pa.frame_index: max(
                    math.hypot(pa.center_xyz[0] - pl.center_xyz[0], pa.center_xyz[1] - pl.center_xyz[1]),
                    math.hypot(pm.center_xyz[0] - pa.center_xyz[0], pm.center_xyz[1] - pa.center_xyz[1]),
                )
                for pa, pl, pm in zip(props_auto, props_lin, props_ma)
            }
            unc = estimate_segment_uncertainty(
                la,
                ra,
                props_auto,
                category_name=item["category_name"],
                left_adjacent=l_adj,
                right_adjacent=r_adj,
            )
            span_s = (ra.timestamp_us - la.timestamp_us) / _US_TO_S
            seg_id = f"{item['scene_name']}:{item['track_id'][:8]}:F{fl}-F{fr_i}"
            stage_a_segments.append(
                {
                    "segment_id": seg_id,
                    "scene_token": item["scene_token"],
                    "track_id": item["track_id"],
                    "native_category": item["category_name"],
                    "start_frame": fl,
                    "end_frame": fr_i,
                    "span_s": span_s,
                    "uncertainty": unc,
                    "disagreement_by_frame": dis_by_f,
                    "has_sensor_coverage": True,
                }
            )

            # Offline GT oracle upper-bound gain for splitting (fl, fr_i) at best single interior frame fm
            base_pass = 0
            for p in props_auto:
                if p.frame_index in by_f:
                    gt = by_f[p.frame_index]
                    if box_3d_iou(p.center_xyz, p.size_wlh, p.rotation_wxyz, gt.center_xyz, gt.size_wlh, gt.rotation_wxyz) >= 0.95:
                        base_pass += 1
            best_gain = -1
            best_fm = inter_fs[len(inter_fs) // 2]
            for fm in inter_fs:
                ma = NuScenesMiniDataset.confirmed_anchor_from_gt(by_f[fm])
                left_int = [f for f in inter_fs if f < fm]
                right_int = [f for f in inter_fs if f > fm]
                new_pass = 1  # confirmed fm itself passes whole-track recall
                for anc_a, anc_b, sub_fs in ((la, ma, left_int), (ma, ra, right_int)):
                    if not sub_fs:
                        continue
                    sub_qs = [NuScenesMiniDataset.make_target_query(frs[f], item["track_id"]) for f in sub_fs]
                    for p in predict_segment_boxes(anc_a, anc_b, sub_qs, curve_mode=curve_mode, category_name=item["category_name"]):
                        gt = by_f[p.frame_index]
                        if box_3d_iou(p.center_xyz, p.size_wlh, p.rotation_wxyz, gt.center_xyz, gt.size_wlh, gt.rotation_wxyz) >= 0.95:
                            new_pass += 1
                gain = new_pass - base_pass
                if gain > best_gain:
                    best_gain = gain
                    best_fm = fm
            oracle_candidates.append(
                {
                    "scene_token": item["scene_token"],
                    "track_id": item["track_id"],
                    "frame_index": best_fm,
                    "oracle_whole_gain": best_gain,
                    "start_frame": fl,
                    "end_frame": fr_i,
                }
            )

    baseline_eval = _eval_track_anchor_map(init_anchors_map)

    # Uniform/fixed-grid baseline ordering: longest spans in deterministic round-robin order (no risk ranking)
    uniform_segs = sorted(
        stage_a_segments,
        key=lambda s: (-int(s["end_frame"] - s["start_frame"]), s["scene_token"], s["track_id"], s["start_frame"]),
    )
    # Offline GT oracle ordering (STRICTLY OFFLINE UPPER BOUND!)
    oracle_ranked = sorted(
        oracle_candidates,
        key=lambda c: (-c["oracle_whole_gain"], c["scene_token"], c["track_id"], c["frame_index"]),
    )

    budget_results: dict[str, Any] = {}
    for b in budgets:
        # 1. Achievable label-free active selection (`select_active_review_frames`)
        active_picks = select_active_review_frames(stage_a_segments, budget_k=b)
        active_map = {k: list(v) for k, v in init_anchors_map.items()}
        active_applied = 0
        for pk in active_picks:
            key = (pk["scene_token"], pk["track_id"])
            fidx = int(pk["frame_index"])
            if fidx not in active_map[key]:
                # Reveal GT only if object actually exists at that frame (else wasted click like real labeling!)
                item_match = next(it for it in track_items if (it["scene_token"], it["track_id"]) == key)
                if fidx in item_match["by_f"]:
                    active_map[key].append(fidx)
                    active_applied += 1
        active_eval = _eval_track_anchor_map(active_map)

        # 2. Equal-budget fixed/uniform midpoint policy (no kinematic/uncertainty ranking)
        unif_map = {k: list(v) for k, v in init_anchors_map.items()}
        unif_applied = 0
        for seg in uniform_segs:
            if unif_applied >= b:
                break
            key = (seg["scene_token"], seg["track_id"])
            mid_f = (int(seg["start_frame"]) + int(seg["end_frame"])) // 2
            item_match = next(it for it in track_items if (it["scene_token"], it["track_id"]) == key)
            if mid_f not in unif_map[key] and mid_f in item_match["by_f"]:
                unif_map[key].append(mid_f)
                unif_applied += 1
        unif_eval = _eval_track_anchor_map(unif_map)

        # 3. Offline GT Oracle Upper Bound (NEVER used at runtime!)
        oracle_map = {k: list(v) for k, v in init_anchors_map.items()}
        oracle_applied = 0
        for cand in oracle_ranked:
            if oracle_applied >= b:
                break
            key = (cand["scene_token"], cand["track_id"])
            fidx = int(cand["frame_index"])
            if fidx not in oracle_map[key]:
                oracle_map[key].append(fidx)
                oracle_applied += 1
        oracle_eval = _eval_track_anchor_map(oracle_map)

        budget_results[f"budget_{b}"] = {
            "budget_k": b,
            "equal_budget_uniform_fixed_grid": {
                "clicks_applied": unif_applied,
                **unif_eval,
            },
            "achievable_label_free_active": {
                "clicks_applied": active_applied,
                **active_eval,
                "delta_interior_095_pp_vs_uniform": round(
                    (active_eval["interior_pass_095_rate"] - unif_eval["interior_pass_095_rate"]) * 100.0, 3
                ),
                "delta_whole_recall_095_pp_vs_uniform": round(
                    (active_eval["whole_track_recall_095"] - unif_eval["whole_track_recall_095"]) * 100.0, 3
                ),
            },
            "offline_gt_oracle_upper_bound_NEVER_production": {
                "clicks_applied": oracle_applied,
                **oracle_eval,
                "achievable_fraction_of_oracle_gain": round(
                    (
                        (active_eval["whole_track_recall_095"] - baseline_eval["whole_track_recall_095"])
                        / max(1e-9, oracle_eval["whole_track_recall_095"] - baseline_eval["whole_track_recall_095"])
                    ),
                    4,
                ),
            },
        }

    return {
        "split": split_name,
        "base_stride": base_stride,
        "curve_mode": curve_mode,
        "n_tracks": len(track_items),
        "n_initial_segments": len(stage_a_segments),
        "baseline_b0": baseline_eval,
        "by_budget": budget_results,
    }


def _render_markdown_report(report: dict[str, Any]) -> str:
    lines: list[str] = [
        "# WP2 Motion Adapters, LiDAR Refinement & Calibrated Gap/Active-Anchor Report",
        "",
        f"- **Generated UTC:** `{report['generated_at_utc']}`",
        f"- **Hardware / Python:** `{report['runtime']['platform']}` / `Python {report['runtime']['python_version']}` (pure Python stdlib CPU, zero NumPy/Torch)",
        f"- **Dataset:** `{report['dataset']['dataroot']}` (`v1.0-mini`, all native categories preserved)",
        f"- **Default Curve Mode:** `{report['default_curve_mode']}` (unchanged; opt-in modes: `{', '.join(report['supported_curve_modes'])}`)",
        "- **Disclosure:** `mini_train` (8 scenes) is used strictly for open-dev calibration; `mini_val` (`scene-0103`, `scene-0916`, `k=2` scenes, `small_cluster_warning=True`, retrospective historical confirmation) is strictly held out from calibration and zero GT ever enters runtime prediction, refinement, or active anchor selection.",
        "",
        "## 1. Equal-Input 2-Anchor Comparison (`auto_hermite` vs `c09_2a`, Held-out `mini_val`)",
        "",
        "| Stride | Mode | Overall `IoU>=0.95` | `C10 Strict` | `road_vehicle` `IoU>=0.95` | `stationary` `IoU>=0.95` | `vru` `IoU>=0.95` | `pedestrian` | `bicycle` | `motorcycle` | Latency (ms/win) |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]

    def _fmt_pct(v: float | None) -> str:
        return "N/A" if v is None else f"{100.0 * v:.2f}%"

    val_motion = report["motion_comparison"]["mini_val"]["by_stride"]
    for skey, sdata in val_motion.items():
        for mode, mdata in sdata["equal_input_2a_all_windows"].items():
            ov = mdata["overall"]
            bf = mdata["by_class_family"]
            bv = mdata["by_vru_subclass"]
            lines.append(
                f"| `{skey}` | `{mode}` | {_fmt_pct(ov['pass_rate_iou_095_gte'])} ({ov['n_boxes']}) | "
                f"{_fmt_pct(ov['pass_rate_c10_strict'])} | "
                f"{_fmt_pct(bf['road_vehicle']['pass_rate_iou_095_gte'])} | "
                f"{_fmt_pct(bf['stationary']['pass_rate_iou_095_gte'])} | "
                f"{_fmt_pct(bf['vru']['pass_rate_iou_095_gte'])} | "
                f"{_fmt_pct(bv['pedestrian']['pass_rate_iou_095_gte'])} | "
                f"{_fmt_pct(bv['bicycle']['pass_rate_iou_095_gte'])} | "
                f"{_fmt_pct(bv['motorcycle']['pass_rate_iou_095_gte'])} | "
                f"{mdata['mean_window_latency_ms']:.3f} |"
            )

    lines.extend(
        [
            "",
            "## 2. Equal-Input Multi-Anchor Comparison (`dynamic` vs `c09_ma` vs `c07_ma`, Real Neighbor Windows, Held-out `mini_val`)",
            "",
            "| Stride | Mode | Overall `IoU>=0.95` | `C10 Strict` | Moving `IoU>=0.95` | `road_vehicle` `IoU>=0.95` | `stationary` `IoU>=0.95` | `vru` `IoU>=0.95` | Latency (ms/win) |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for skey, sdata in val_motion.items():
        for mode, mdata in sdata["equal_input_ma_with_neighbors"].items():
            ov = mdata["overall"]
            bf = mdata["by_class_family"]
            bm = mdata["by_motion"]
            lines.append(
                f"| `{skey}` | `{mode}` | {_fmt_pct(ov['pass_rate_iou_095_gte'])} ({ov['n_boxes']}) | "
                f"{_fmt_pct(ov['pass_rate_c10_strict'])} | "
                f"{_fmt_pct(bm['moving']['pass_rate_iou_095_gte'])} | "
                f"{_fmt_pct(bf['road_vehicle']['pass_rate_iou_095_gte'])} | "
                f"{_fmt_pct(bf['stationary']['pass_rate_iou_095_gte'])} | "
                f"{_fmt_pct(bf['vru']['pass_rate_iou_095_gte'])} | "
                f"{mdata['mean_window_latency_ms']:.3f} |"
            )

    lines.extend(
        [
            "",
            "## 3. Multi-Frame LiDAR Box Refinement Decomposition (Center vs Orientation vs Size, Held-out `mini_val` Hard Moving Segments)",
            "",
            "| Stride | Arm | `IoU>=0.95` | `C10 Strict` | Mean 3D IoU | Median XYZ (m) | Median Yaw (deg) | Mean Size Err (m) | Net `0.95` Gain | Net `Strict` Gain |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for skey, sdata in report["lidar_refinement"]["mini_val"]["by_stride"].items():
        for arm, adata in sdata["decomposed_arms"].items():
            ov = adata["overall"]
            pv = adata["paired_vs_baseline"]
            g95 = "—" if pv is None else f"{pv['iou_095_net_gain']:+d} (+{pv['iou_095_fail_to_pass']}/-{pv['iou_095_pass_to_fail']})"
            gstr = "—" if pv is None else f"{pv['c10_strict_net_gain']:+d} (+{pv['c10_strict_fail_to_pass']}/-{pv['c10_strict_pass_to_fail']})"
            lines.append(
                f"| `{skey}` | `{arm}` | {_fmt_pct(ov['pass_rate_iou_095_gte'])} ({ov['n_boxes']}) | "
                f"{_fmt_pct(ov['pass_rate_c10_strict'])} | {ov['mean_iou_3d'] or 0.0:.4f} | "
                f"{ov['median_xyz_err_m'] or 0.0:.4f} | {ov['median_yaw_err_deg'] or 0.0:.3f} | "
                f"{ov['mean_size_err_m'] or 0.0:.4f} | {g95} | {gstr} |"
            )

    cal = report["gap_calibration"]
    lines.extend(
        [
            "",
            "## 4. Calibrated `P(3D IoU >= 0.95)` Verification (`mini_train` Fit -> Held-out `mini_val`)",
            "",
            f"- Open-dev calibration split: `{cal['calibrated_on_split']}` (`{cal['n_calibration_observations']}` observations, matches baked runtime table: `{cal['matches_runtime_baked_table']}`)",
            f"- Held-out `mini_val` overall: Brier = `{cal['held_out_mini_val']['overall']['brier']}`, ECE = `{cal['held_out_mini_val']['overall']['ece']}`, mean predicted = `{cal['held_out_mini_val']['overall']['mean_pred']}` vs empirical = `{cal['held_out_mini_val']['overall']['empirical_rate']}`",
            "",
            "| Class Family | Held-out `n` | Brier | ECE | Mean Pred `P(0.95)` | Empirical `IoU>=0.95` |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for fam in ("stationary", "road_vehicle", "vru"):
        fc = cal["held_out_mini_val"]["by_class_family"][fam]
        lines.append(
            f"| `{fam}` | {fc['n']} | {fc['brier']} | {fc['ece']} | {fc['mean_pred']} | {fc['empirical_rate']} |"
        )

    act = report["active_anchor_study"]["mini_val"]
    lines.extend(
        [
            "",
            "## 5. Active Extra Human Anchor Selection vs Equal-Budget Fixed Grid vs Offline GT Oracle (`mini_val`, Base `S08` 4s Grid)",
            "",
            f"- Baseline (`B=0`, `S08` 4s fixed grid, `{act['n_tracks']}` tracks): interior `IoU>=0.95` = **{_fmt_pct(act['baseline_b0']['interior_pass_095_rate'])}**, whole-track recall@0.95 = **{_fmt_pct(act['baseline_b0']['whole_track_recall_095'])}** (`{act['baseline_b0']['manual_anchors_total']}` manual anchors).",
            "- **Strict Separation:** `achievable_label_free_active` uses ZERO GT; `offline_gt_oracle_upper_bound_NEVER_production` is an offline-only theoretical upper bound.",
            "",
            "| Extra Budget `B` | Policy | Interior `IoU>=0.95` (Excl. Anchors) | Whole-Track Recall@0.95 | Gain vs Uniform (Whole pp) |",
            "|---|---|---:|---:|---:|",
        ]
    )
    for bkey, bdata in act["by_budget"].items():
        u = bdata["equal_budget_uniform_fixed_grid"]
        a = bdata["achievable_label_free_active"]
        o = bdata["offline_gt_oracle_upper_bound_NEVER_production"]
        lines.append(
            f"| `+{bdata['budget_k']}` | Equal-budget Uniform Fixed Grid | {_fmt_pct(u['interior_pass_095_rate'])} | {_fmt_pct(u['whole_track_recall_095'])} | `0.000` |"
        )
        lines.append(
            f"| `+{bdata['budget_k']}` | **Achievable Label-Free Active (`select_active_review_frames`)** | **{_fmt_pct(a['interior_pass_095_rate'])}** | **{_fmt_pct(a['whole_track_recall_095'])}** | `{a['delta_whole_recall_095_pp_vs_uniform']:+.3f}` |"
        )
        lines.append(
            f"| `+{bdata['budget_k']}` | *Offline GT Oracle Upper Bound (never production)* | {_fmt_pct(o['interior_pass_095_rate'])} | {_fmt_pct(o['whole_track_recall_095'])} | achievable captures `{100.0 * o['achievable_fraction_of_oracle_gain']:.1f}%` of oracle gain |"
        )

    lines.append("")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run WP2 CPU motion, LiDAR refinement, calibration & active-anchor study")
    parser.add_argument("--dataroot", type=Path, default=DEFAULT_DATAROOT)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args(argv)

    t_start = time.perf_counter()
    ds = NuScenesMiniDataset(
        dataroot=args.dataroot,
        version="v1.0-mini",
        category_name=None,
        require_annotations=True,
        preserve_native_categories=True,
    )
    train_tracks = _collect_split_tracks(ds, "mini_train")
    val_tracks = _collect_split_tracks(ds, "mini_val")

    motion_train = run_motion_comparison(train_tracks, split_name="mini_train", strides=(2, 4, 8))
    motion_val = run_motion_comparison(val_tracks, split_name="mini_val", strides=(2, 4, 8))
    lidar_val = run_lidar_refinement_study(val_tracks, args.dataroot, split_name="mini_val", strides=(4, 8))
    lidar_train = run_lidar_refinement_study(train_tracks, args.dataroot, split_name="mini_train", strides=(4, 8))
    calibration = run_calibration_verification(train_tracks, val_tracks)
    active_val = run_active_anchor_study(val_tracks, split_name="mini_val", base_stride=8, budgets=(10, 20, 40))
    active_train = run_active_anchor_study(train_tracks, split_name="mini_train", base_stride=8, budgets=(20, 40, 80))

    report: dict[str, Any] = {
        "schema_version": "g05-wp2-motion-and-gap-report-1.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "default_curve_mode": "auto",
        "supported_curve_modes": list(SUPPORTED_CURVE_MODES),
        "runtime": {
            "platform": platform.platform(),
            "python_version": platform.python_version(),
            "total_benchmark_elapsed_s": round(time.perf_counter() - t_start, 3),
            "pure_python_stdlib": True,
        },
        "dataset": {
            "dataroot": str(args.dataroot),
            "version": "v1.0-mini",
            "preserve_native_categories": True,
            "mini_train_scenes": [s.scene_name for s, _ in train_tracks],
            "mini_val_scenes": [s.scene_name for s, _ in val_tracks],
            "mini_val_disclosure": "k=2 scenes (small_cluster_warning=True); retrospective historical confirmation; strictly excluded from gap calibration.",
        },
        "motion_comparison": {
            "mini_train": motion_train,
            "mini_val": motion_val,
        },
        "lidar_refinement": {
            "mini_train": lidar_train,
            "mini_val": lidar_val,
        },
        "gap_calibration": calibration,
        "active_anchor_study": {
            "mini_train": active_train,
            "mini_val": active_val,
        },
    }

    args.out_dir.mkdir(parents=True, exist_ok=True)
    json_path = args.out_dir / "WP2_MOTION_AND_GAP_REPORT.json"
    md_path = args.out_dir / "WP2_MOTION_AND_GAP_REPORT.md"

    tmp_j = json_path.with_suffix(".json.tmp")
    tmp_j.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp_j, json_path)

    tmp_m = md_path.with_suffix(".md.tmp")
    tmp_m.write_text(_render_markdown_report(report) + "\n", encoding="utf-8")
    os.replace(tmp_m, md_path)

    print(f"Wrote {json_path}")
    print(f"Wrote {md_path}")
    print(f"Total benchmark runtime: {report['runtime']['total_benchmark_elapsed_s']:.2f} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

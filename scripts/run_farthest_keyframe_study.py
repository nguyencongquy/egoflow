#!/usr/bin/env python3
"""Part 4: All-Pairs Farthest Valid Keyframe Study (`min intermediate 3D IoU >= 0.95`),
Historical `scene-1100 F8–F38` & `scene-0061 F7–F17` Re-Scoring, and Held-Out Deployable
Label-Free Studio Interval Recommendation Audit.

Pure Python 3.10+ stdlib. Ground truth is used strictly offline for evaluation.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sys
import time
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "backend"))

from n1_02b.farthest_pair_eval import (
    PRIMARY_IOU_THRESHOLD,
    evaluate_deployable_recommendation_heldout,
    evaluate_single_interval,
    find_farthest_valid_pair_for_track,
    summarize_farthest_pair_results,
)
from n1_02b.independent_scorer import (
    ALL_23_NUSCENES_CATEGORIES,
    load_nuscenes_all23_gt_offline,
)
from n1_02b.nuscenes_mini import (
    MINI_TRAIN_SCENES,
    MINI_VAL_SCENES,
    NuScenesMiniDataset,
    read_pcd_bin_xyz,
)
from n1_02b.track_lifecycle import classify_category_family

DEFAULT_MINI_ROOT = Path("data/nuscenes-mini-rgb")
DEFAULT_TRAINVAL_ROOT = Path("data/nuscenes-trainval")
DEFAULT_SPLITS_JSON = Path(
    "artifacts/outputs/G05-PHASE-C/C10/results/exposure_splits.json"
)
DEFAULT_OUT_DIR = Path("artifacts/outputs/G05-Studio-Production")

SCENARIO_ORDER: tuple[str, ...] = (
    "exact_stationary",
    "jitter_stationary",
    "steady_straight",
    "ordinary_turn",
    "sharp_turn",
    "accel_or_brake",
    "stop_and_go",
    "turn_with_speed_change",
    "insufficient_span",
)

STUDIO_EXTRA_NON_NATIVE_CLASSES: tuple[tuple[str, str, str], ...] = (
    ("pedestrian", "vru", "coarse_parent_detector_label_manual_or_colab_handoff"),
    ("bus", "road_vehicle", "coarse_parent_detector_label_manual_or_colab_handoff"),
    ("proposal.class_agnostic", "class_agnostic", "local_lidar_proposal_requires_categorization"),
    ("custom.*", "other", "manual_labeling_lossless_roundtrip_only_no_gt_eval_data"),
)


def _run_split_farthest_pairs(
    gt_boxes: list[Any],
    *,
    split_name: str,
    curve_mode: str = "auto",
) -> tuple[list[dict[str, Any]], float]:
    t0 = time.perf_counter()
    by_track: dict[tuple[str, str], list[Any]] = defaultdict(list)
    for g in gt_boxes:
        by_track[(g.scene_name, g.track_id)].append(g)

    rows: list[dict[str, Any]] = []
    for (_sname, _tid), tboxes in sorted(by_track.items()):
        rec = find_farthest_valid_pair_for_track(
            tboxes,
            curve_mode=curve_mode,
            iou_threshold=PRIMARY_IOU_THRESHOLD,
        )
        rec["split"] = split_name
        rows.append(rec)
    elapsed_s = round(time.perf_counter() - t0, 3)
    return rows, elapsed_s


def _rescore_historical_window(
    gt_boxes: list[Any],
    scene_name: str,
    left_frame: int,
    right_frame: int,
) -> dict[str, Any]:
    """Re-score every track present at both endpoints in a specific historical window."""
    by_trk: dict[str, dict[int, Any]] = defaultdict(dict)
    for g in gt_boxes:
        if g.scene_name == scene_name:
            by_trk[g.track_id][g.frame_index] = g

    continuous_results: list[dict[str, Any]] = []
    discontinuous_tracks: list[dict[str, Any]] = []

    for tid, fmap in sorted(by_trk.items()):
        if left_frame not in fmap or right_frame not in fmap:
            continue
        missing = [f for f in range(left_frame + 1, right_frame) if f not in fmap]
        if missing:
            discontinuous_tracks.append(
                {
                    "track_id": tid,
                    "native_category": fmap[left_frame].native_category,
                    "missing_intermediate_frames": missing,
                    "missing_count": len(missing),
                }
            )
            continue

        gl, gr = fmap[left_frame], fmap[right_frame]
        disp_m = round(math.dist(gl.center_xyz, gr.center_xyz), 4)
        res_auto = evaluate_single_interval(fmap, left_frame, right_frame, curve_mode="auto")
        res_c09_2a = evaluate_single_interval(fmap, left_frame, right_frame, curve_mode="c09_2a")

        # Multi-anchor disclosure: nearest available outer confirmed anchors outside [left_frame, right_frame]
        prev_f = max((f for f in fmap if f < left_frame), default=None)
        next_f = min((f for f in fmap if f > right_frame), default=None)
        res_c09_ma = evaluate_single_interval(
            fmap,
            left_frame,
            right_frame,
            curve_mode="c09_ma",
            left_adjacent_frame=prev_f,
            right_adjacent_frame=next_f,
        )

        continuous_results.append(
            {
                "scene_name": scene_name,
                "track_id": tid,
                "native_category": gl.native_category,
                "class_family": classify_category_family(gl.native_category),
                "endpoint_displacement_m": disp_m,
                "elapsed_s": res_auto["elapsed_s"],
                "intermediate_frame_count": res_auto["intermediate_frame_count"],
                "auto_hermite_2a": {
                    "additional_anchors_used": [],
                    "pass_iou_095": res_auto["pass_iou_095"],
                    "historical_strict_pass_all": res_auto["historical_strict_pass_all"],
                    "min_iou_3d": res_auto["min_iou_3d"],
                    "worst_frame": res_auto["worst_frame"],
                    "worst_xyz_err_m": res_auto["worst_xyz_err_m"],
                    "worst_yaw_err_deg": res_auto["worst_yaw_err_deg"],
                },
                "c09_2a": {
                    "additional_anchors_used": [],
                    "pass_iou_095": res_c09_2a["pass_iou_095"],
                    "historical_strict_pass_all": res_c09_2a["historical_strict_pass_all"],
                    "min_iou_3d": res_c09_2a["min_iou_3d"],
                    "worst_frame": res_c09_2a["worst_frame"],
                },
                "c09_ma_disclosed_outer_anchors": {
                    "additional_anchors_used": res_c09_ma["additional_anchors_used"],
                    "pass_iou_095": res_c09_ma["pass_iou_095"],
                    "historical_strict_pass_all": res_c09_ma["historical_strict_pass_all"],
                    "min_iou_3d": res_c09_ma["min_iou_3d"],
                    "worst_frame": res_c09_ma["worst_frame"],
                },
            }
        )

    continuous_results.sort(
        key=lambda r: (
            0 if r["auto_hermite_2a"]["pass_iou_095"] else 1,
            0 if r["auto_hermite_2a"]["historical_strict_pass_all"] else 1,
            -r["auto_hermite_2a"]["min_iou_3d"],
        )
    )

    n_cont = len(continuous_results)
    return {
        "scene_name": scene_name,
        "left_frame": left_frame,
        "right_frame": right_frame,
        "expected_intermediate_frames": right_frame - left_frame - 1,
        "elapsed_s": continuous_results[0]["elapsed_s"] if continuous_results else None,
        "n_tracks_with_both_endpoints": n_cont + len(discontinuous_tracks),
        "n_discontinuous_excluded": len(discontinuous_tracks),
        "n_continuous_evaluated": n_cont,
        "n_pass_iou_095_auto_2a": sum(1 for r in continuous_results if r["auto_hermite_2a"]["pass_iou_095"]),
        "n_pass_historical_strict_auto_2a": sum(
            1 for r in continuous_results if r["auto_hermite_2a"]["historical_strict_pass_all"]
        ),
        "n_pass_iou_095_c09_2a": sum(1 for r in continuous_results if r["c09_2a"]["pass_iou_095"]),
        "n_pass_iou_095_c09_ma": sum(
            1 for r in continuous_results if r["c09_ma_disclosed_outer_anchors"]["pass_iou_095"]
        ),
        "n_pass_historical_strict_c09_ma": sum(
            1 for r in continuous_results if r["c09_ma_disclosed_outer_anchors"]["historical_strict_pass_all"]
        ),
        "n_cars_continuous": sum(1 for r in continuous_results if r["native_category"] == "vehicle.car"),
        "n_cars_pass_iou_095_auto_2a": sum(
            1 for r in continuous_results
            if r["native_category"] == "vehicle.car" and r["auto_hermite_2a"]["pass_iou_095"]
        ),
        "n_cars_pass_historical_strict_auto_2a": sum(
            1 for r in continuous_results
            if r["native_category"] == "vehicle.car" and r["auto_hermite_2a"]["historical_strict_pass_all"]
        ),
        "n_cars_pass_historical_strict_c09_ma": sum(
            1 for r in continuous_results
            if r["native_category"] == "vehicle.car" and r["c09_ma_disclosed_outer_anchors"]["historical_strict_pass_all"]
        ),
        "discontinuous_tracks": discontinuous_tracks,
        "continuous_tracks": continuous_results,
    }


def _load_mini_val_lidar_frames(mini_root: Path) -> dict[str, dict[int, tuple[Any, list[tuple[float, float, float]]]]]:
    ds = NuScenesMiniDataset(mini_root, version="v1.0-mini", category_name=None, preserve_native_categories=True)
    out: dict[str, dict[int, tuple[Any, list[tuple[float, float, float]]]]] = {}
    for sname in MINI_VAL_SCENES:
        sc = ds.scene(sname)
        fmap: dict[int, tuple[Any, list[tuple[float, float, float]]]] = {}
        for fr in sc.frames:
            pcd = mini_root / fr.lidar_filename
            pts = read_pcd_bin_xyz(pcd, stride=1, max_points=40000) if pcd.is_file() else []
            fmap[fr.frame_index] = (fr, pts)
        out[sname] = fmap
    return out


def _fmt_opt(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, float):
        return f"{val:.4f}"
    return str(val)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mini-root", type=Path, default=DEFAULT_MINI_ROOT)
    parser.add_argument("--trainval-root", type=Path, default=DEFAULT_TRAINVAL_ROOT)
    parser.add_argument("--splits-json", type=Path, default=DEFAULT_SPLITS_JSON)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args()

    t_all = time.perf_counter()
    args.out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load GT offline for v1.0-mini (all 10 scenes) and v1.0-trainval val_113 (113 log-disjoint scenes)
    mini_gt = load_nuscenes_all23_gt_offline(args.mini_root, version="v1.0-mini")["gt_boxes"]
    mini_train_gt = [g for g in mini_gt if g.scene_name in set(MINI_TRAIN_SCENES)]
    mini_val_gt = [g for g in mini_gt if g.scene_name in set(MINI_VAL_SCENES)]

    splits_data = json.loads(args.splits_json.read_text(encoding="utf-8"))
    val113_names = list(splits_data["splits"]["confirm_val_113"]["scenes"])
    val113_gt = load_nuscenes_all23_gt_offline(
        args.trainval_root,
        version="v1.0-trainval",
        scene_names=val113_names,
    )["gt_boxes"]

    print(
        f"Loaded GT offline: mini_all={len(mini_gt)} boxes (mini_train={len(mini_train_gt)}, mini_val={len(mini_val_gt)}), "
        f"val_113={len(val113_gt)} boxes across {len(val113_names)} scenes",
        flush=True,
    )

    # 2. Retrospective farthest valid pair per object (`auto_hermite` pure 2A primary; `c09_2a` on mini)
    mini_rows_auto, t_mini = _run_split_farthest_pairs(mini_gt, split_name="v1.0-mini_all10", curve_mode="auto")
    mini_val_rows_auto = [r for r in mini_rows_auto if r["scene_name"] in set(MINI_VAL_SCENES)]
    mini_rows_c09_2a, t_mini_c09 = _run_split_farthest_pairs(mini_gt, split_name="v1.0-mini_all10", curve_mode="c09_2a")
    print(f"Finished v1.0-mini farthest pairs: auto={t_mini}s ({len(mini_rows_auto)} tracks), c09_2a={t_mini_c09}s", flush=True)

    val113_rows_auto, t_val113 = _run_split_farthest_pairs(val113_gt, split_name="val_113", curve_mode="auto")
    print(f"Finished val_113 farthest pairs: auto={t_val113}s ({len(val113_rows_auto)} tracks)", flush=True)

    # Summaries by class (all 23 native categories) & motion scenario
    mini_by_class = summarize_farthest_pair_results(
        mini_rows_auto, group_key="native_category", expected_groups=ALL_23_NUSCENES_CATEGORIES
    )
    val113_by_class = summarize_farthest_pair_results(
        val113_rows_auto, group_key="native_category", expected_groups=ALL_23_NUSCENES_CATEGORIES
    )
    mini_by_scenario = summarize_farthest_pair_results(
        mini_rows_auto, group_key="motion_scenario", expected_groups=SCENARIO_ORDER
    )
    val113_by_scenario = summarize_farthest_pair_results(
        val113_rows_auto, group_key="motion_scenario", expected_groups=SCENARIO_ORDER
    )
    mini_c09_by_scenario = summarize_farthest_pair_results(
        mini_rows_c09_2a, group_key="motion_scenario", expected_groups=SCENARIO_ORDER
    )

    # Overall aggregates
    mini_overall = summarize_farthest_pair_results(mini_rows_auto, group_key="split")[0]
    mini_val_overall = summarize_farthest_pair_results(mini_val_rows_auto, group_key="split")[0]
    mini_c09_overall = summarize_farthest_pair_results(mini_rows_c09_2a, group_key="split")[0]
    val113_overall = summarize_farthest_pair_results(val113_rows_auto, group_key="split")[0]

    # 3. Specific historical re-scoring: scene-1100 F8-F38 & scene-0061 F7-F17
    rescore_1100 = _rescore_historical_window(mini_gt, "scene-1100", 8, 38)
    rescore_0061 = _rescore_historical_window(mini_gt, "scene-0061", 7, 17)
    print(
        f"Re-scored scene-1100 F8-F38: cont={rescore_1100['n_continuous_evaluated']}, "
        f"strict_pass={rescore_1100['n_pass_historical_strict_auto_2a']}, pass_095={rescore_1100['n_pass_iou_095_auto_2a']} | "
        f"scene-0061 F7-F17: cont={rescore_0061['n_continuous_evaluated']}, "
        f"strict_pass={rescore_0061['n_pass_historical_strict_auto_2a']}, pass_095={rescore_0061['n_pass_iou_095_auto_2a']}",
        flush=True,
    )

    # 4. Separate held-out deployable label-free Studio interval recommendation audit (ZERO intermediate GT)
    mini_val_sensors = _load_mini_val_lidar_frames(args.mini_root)
    dep_mini_val_sensor = evaluate_deployable_recommendation_heldout(
        mini_val_gt,
        split_name="heldout_mini_val_with_lidar_sensor",
        strides=(2, 4, 8, 12),
        include_full_span=True,
        target_all_pass_prob=0.95,
        curve_mode="auto",
        sensor_frames_by_scene=mini_val_sensors,
    )
    dep_mini_val_kin = evaluate_deployable_recommendation_heldout(
        mini_val_gt,
        split_name="heldout_mini_val_kinematic_only",
        strides=(2, 4, 8, 12),
        include_full_span=True,
        target_all_pass_prob=0.95,
        curve_mode="auto",
        sensor_frames_by_scene=None,
    )
    dep_val113_kin = evaluate_deployable_recommendation_heldout(
        val113_gt,
        split_name="heldout_val_113_kinematic_only",
        strides=(2, 4, 8, 12),
        include_full_span=True,
        target_all_pass_prob=0.95,
        curve_mode="auto",
        sensor_frames_by_scene=None,
    )
    print(
        f"Held-out deployable recommendation: "
        f"mini_val(sensor) rec={dep_mini_val_sensor['overall']['recommend_rate']}, "
        f"all_pass_prec={dep_mini_val_sensor['overall']['recommended_all_pass_095_precision']}, "
        f"req_kf={dep_mini_val_sensor['overall']['request_keyframe_rate']} | "
        f"val_113(kin) rec={dep_val113_kin['overall']['recommend_rate']}, "
        f"all_pass_prec={dep_val113_kin['overall']['recommended_all_pass_095_precision']}, "
        f"req_kf={dep_val113_kin['overall']['request_keyframe_rate']}",
        flush=True,
    )

    # 5. Write CSV tables
    per_track_csv = args.out_dir / "FARTHEST_VALID_KEYFRAME_PAIRS_PER_TRACK.csv"
    per_track_fields = [
        "split", "curve_mode", "scene_name", "track_id", "native_category", "class_family",
        "motion_scenario", "total_gt_frames", "observed_span_s", "eligible", "missing_evidence_reason",
        "continuous_pairs_count", "discontinuous_pairs_excluded", "pairs_evaluated",
        "has_passing_pair", "left_frame", "right_frame", "elapsed_s", "intermediate_frame_count",
        "min_iou_3d", "worst_frame", "worst_xyz_err_m", "worst_yaw_err_deg",
        "best_failed_min_iou_3d", "best_failed_pair", "best_failed_worst_frame",
    ]
    with per_track_csv.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=per_track_fields, extrasaction="ignore")
        w.writeheader()
        for row in mini_rows_auto + val113_rows_auto:
            w.writerow(row)

    by_class_csv = args.out_dir / "FARTHEST_KEYFRAME_SUMMARY_BY_CLASS.csv"
    by_class_fields = [
        "split", "native_category", "class_family", "studio_support_status",
        "n_total_tracks", "n_missing_evidence_tracks", "n_eligible_tracks", "n_eligible_scenes",
        "n_passing_tracks", "n_no_passing_pair_tracks", "pass_track_rate",
        "discontinuous_pairs_excluded", "median_elapsed_s_passing", "mean_elapsed_s_passing",
        "p90_elapsed_s_passing", "max_elapsed_s_passing",
        "median_elapsed_s_all_eligible", "p90_elapsed_s_all_eligible",
        "median_inter_frames_passing", "max_inter_frames_passing", "zero_evidence_in_split",
    ]
    with by_class_csv.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=by_class_fields)
        w.writeheader()
        for split_label, rows_cls in (("v1.0-mini_all10", mini_by_class), ("val_113", val113_by_class)):
            for r in rows_cls:
                cat = r["native_category"]
                if r["zero_evidence_in_split"]:
                    status = "manual_supported_no_eval_data_in_split"
                elif cat == "vehicle.car" and split_label == "v1.0-mini_all10":
                    status = "measured_detector_association_and_interpolation"
                elif split_label == "v1.0-mini_all10":
                    status = "measured_interpolation_manual_or_colab_detection"
                else:
                    status = "measured_interpolation_metadata_only_no_sensor"
                w.writerow(
                    {
                        **r,
                        "split": split_label,
                        "class_family": classify_category_family(cat),
                        "studio_support_status": status,
                    }
                )
        for extra_cat, extra_fam, extra_status in STUDIO_EXTRA_NON_NATIVE_CLASSES:
            w.writerow(
                {
                    "split": "studio_taxonomy_extension",
                    "native_category": extra_cat,
                    "class_family": extra_fam,
                    "studio_support_status": extra_status,
                    "n_total_tracks": 0,
                    "n_missing_evidence_tracks": 0,
                    "n_eligible_tracks": 0,
                    "n_eligible_scenes": 0,
                    "n_passing_tracks": 0,
                    "n_no_passing_pair_tracks": 0,
                    "pass_track_rate": "",
                    "discontinuous_pairs_excluded": 0,
                    "median_elapsed_s_passing": "",
                    "mean_elapsed_s_passing": "",
                    "p90_elapsed_s_passing": "",
                    "max_elapsed_s_passing": "",
                    "median_elapsed_s_all_eligible": "",
                    "p90_elapsed_s_all_eligible": "",
                    "median_inter_frames_passing": "",
                    "max_inter_frames_passing": "",
                    "zero_evidence_in_split": True,
                }
            )

    by_scen_csv = args.out_dir / "FARTHEST_KEYFRAME_SUMMARY_BY_SCENARIO.csv"
    by_scen_fields = [
        "split", "curve_mode", "motion_scenario",
        "n_total_tracks", "n_missing_evidence_tracks", "n_eligible_tracks", "n_eligible_scenes",
        "n_passing_tracks", "n_no_passing_pair_tracks", "pass_track_rate",
        "discontinuous_pairs_excluded", "median_elapsed_s_passing", "mean_elapsed_s_passing",
        "p90_elapsed_s_passing", "max_elapsed_s_passing",
        "median_elapsed_s_all_eligible", "p90_elapsed_s_all_eligible",
        "median_inter_frames_passing", "max_inter_frames_passing", "zero_evidence_in_split",
    ]
    with by_scen_csv.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=by_scen_fields)
        w.writeheader()
        for split_label, mode_label, rows_sc in (
            ("v1.0-mini_all10", "auto", mini_by_scenario),
            ("v1.0-mini_all10", "c09_2a", mini_c09_by_scenario),
            ("val_113", "auto", val113_by_scenario),
        ):
            for r in rows_sc:
                w.writerow({**r, "split": split_label, "curve_mode": mode_label})

    # Selected passing & non-passing track examples from val_113 (moving & stationary)
    val113_passing_moving = sorted(
        [
            r for r in val113_rows_auto
            if r["eligible"] and r["has_passing_pair"] and r["motion_scenario"] not in ("exact_stationary", "jitter_stationary")
        ],
        key=lambda r: (-r["elapsed_s"], -r["min_iou_3d"]),
    )[:10]
    val113_no_pass_examples = sorted(
        [
            r for r in val113_rows_auto
            if r["eligible"] and (not r["has_passing_pair"]) and r["total_gt_frames"] >= 10
        ],
        key=lambda r: (r["best_failed_min_iou_3d"] if r["best_failed_min_iou_3d"] is not None else 1.0, -r["total_gt_frames"]),
    )[:10]

    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_runtime_s": round(time.perf_counter() - t_all, 3),
        "primary_criterion": {
            "rule": "Unrounded 3D IoU >= 0.95 on EVERY expected intermediate frame strictly between (left_frame, right_frame); endpoints excluded; discontinuous intervals excluded; missing evidence recorded separately from measured failures.",
            "primary_method": "auto_hermite (Studio default curve_mode='auto', pure 2-anchor, 0 additional anchors)",
            "secondary_2a_method": "c09_2a (pure 2-anchor, 0 additional anchors)",
            "multi_anchor_disclosure": "c09_ma uses up to 2 outer adjacent confirmed anchors outside (left_frame, right_frame); reported strictly separately with outer anchor indices disclosed.",
            "historical_strict_pass_difference": "Phase C C10 strict_pass used xyz_err <= 0.30 m AND yaw_err <= 5.0 deg AND upright_3d_iou >= 0.70, NOT min intermediate 3D IoU >= 0.95.",
        },
        "retrospective_farthest_valid_pairs": {
            "v1_0_mini_all10_auto_2a": {
                "runtime_s": t_mini,
                "overall": mini_overall,
                "mini_val_subset_overall": mini_val_overall,
                "by_class": mini_by_class,
                "by_scenario": mini_by_scenario,
            },
            "v1_0_mini_all10_c09_2a": {
                "runtime_s": t_mini_c09,
                "overall": mini_c09_overall,
                "by_scenario": mini_c09_by_scenario,
            },
            "val_113_auto_2a": {
                "runtime_s": t_val113,
                "overall": val113_overall,
                "by_class": val113_by_class,
                "by_scenario": val113_by_scenario,
                "selected_moving_passing_examples": val113_passing_moving,
                "selected_no_passing_pair_examples": val113_no_pass_examples,
            },
        },
        "historical_window_rescoring": {
            "scene_1100_F8_F38": rescore_1100,
            "scene_0061_F7_F17": rescore_0061,
        },
        "deployable_label_free_recommendation_heldout": {
            "distinction_note": "Strictly separated from retrospective GT-oracle longest passing pairs above. Zero intermediate GT is ever provided to Studio's recommender.",
            "heldout_mini_val_with_lidar_sensor": dep_mini_val_sensor,
            "heldout_mini_val_kinematic_only": dep_mini_val_kin,
            "heldout_val_113_kinematic_only": dep_val113_kin,
        },
        "artifacts": {
            "per_track_csv": str(per_track_csv),
            "by_class_csv": str(by_class_csv),
            "by_scenario_csv": str(by_scen_csv),
        },
    }

    out_json = args.out_dir / "FARTHEST_KEYFRAME_AND_RECOMMENDATION_REPORT.json"
    out_md = args.out_dir / "FARTHEST_KEYFRAME_AND_RECOMMENDATION_REPORT.md"
    out_json.write_text(json.dumps(report, indent=2), encoding="utf-8")

    # Render Markdown summary
    md = [
        "# Farthest Valid Keyframe Pair Study (`min intermediate 3D IoU >= 0.95`) & Held-Out Deployable Recommendation Audit",
        "",
        "> **Strict Methodological Separation**:",
        "> 1. **Part A (Retrospective Oracle Farthest Passing Pair)** evaluates all continuous candidate endpoint pairs `(i, j)` in descending actual elapsed time `(ts_j - ts_i) / 1e6` against offline reference GT (endpoints strictly excluded; discontinuous intervals excluded; tracks with `< 3` contiguous frames recorded separately as missing evidence).",
        "> 2. **Part B (Deployable Label-Free Studio Recommendation)** evaluates what Studio can actually recommend during live labeling when **intermediate GT is unavailable**, calibrated strictly on `mini_train` (`8` scenes) and tested on held-out `mini_val` (`2` sensor-backed scenes) and `val_113` (`113` log-disjoint scenes).",
        "",
        "## Part A — Retrospective Farthest Valid Keyframe Pair (`auto_hermite`, Pure 2-Anchor, 0 Additional Anchors)",
        "",
        "### A1. Overall Split Summary",
        "",
        "| Split | Predictor | Total Tracks | Missing Evidence (`<3` cont. frames) | Eligible Tracks | Tracks With Passing Pair (`min IoU >= 0.95`) | Tracks With NO Passing Pair | Pass Track Rate | Discontinuous Pairs Excluded | Median Passing Span (s) | Median All-Eligible Span (s) | Max Passing Span (s) |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for label, mode, ov in (
        ("`v1.0-mini` (all 10 scenes)", "`auto_hermite` (2A)", mini_overall),
        ("`v1.0-mini` (`mini_val` 2 scenes)", "`auto_hermite` (2A)", mini_val_overall),
        ("`v1.0-mini` (all 10 scenes)", "`c09_2a` (2A)", mini_c09_overall),
        ("`v1.0-trainval` `val_113` (113 scenes)", "`auto_hermite` (2A)", val113_overall),
    ):
        md.append(
            f"| {label} | {mode} | {ov['n_total_tracks']} | {ov['n_missing_evidence_tracks']} | "
            f"{ov['n_eligible_tracks']} | {ov['n_passing_tracks']} | {ov['n_no_passing_pair_tracks']} | "
            f"{ov['pass_track_rate']*100:.2f}% | {ov['discontinuous_pairs_excluded']} | "
            f"{_fmt_opt(ov['median_elapsed_s_passing'])} | {_fmt_opt(ov['median_elapsed_s_all_eligible'])} | "
            f"{_fmt_opt(ov['max_elapsed_s_passing'])} |"
        )

    md.extend([
        "",
        "### A2. Summary by Motion Scenario (`val_113`, 113 log-disjoint scenes, `auto_hermite` 2A)",
        "",
        "| Motion Scenario | Total | Missing Evid. | Eligible | Passing Tracks | No Passing Pair | Pass Rate | Median Passing (s) | Median All-Elig. (s) | P90 Passing (s) | Max Passing (s) | Max Inter. Frames |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for r in val113_by_scenario:
        if r["n_total_tracks"] == 0:
            continue
        pr = f"{r['pass_track_rate']*100:.2f}%" if r["pass_track_rate"] is not None else "N/A"
        md.append(
            f"| `{r['motion_scenario']}` | {r['n_total_tracks']} | {r['n_missing_evidence_tracks']} | {r['n_eligible_tracks']} | "
            f"{r['n_passing_tracks']} | {r['n_no_passing_pair_tracks']} | {pr} | "
            f"{_fmt_opt(r['median_elapsed_s_passing'])} | {_fmt_opt(r['median_elapsed_s_all_eligible'])} | "
            f"{_fmt_opt(r['p90_elapsed_s_passing'])} | {_fmt_opt(r['max_elapsed_s_passing'])} | "
            f"{_fmt_opt(r['max_inter_frames_passing'])} |"
        )

    md.extend([
        "",
        "### A3. Summary by Native Category — All 23 nuScenes Classes (`val_113` & `v1.0-mini`, `auto_hermite` 2A)",
        "",
        "| Native Category | Family | `val_113` Elig. / Total | `val_113` Pass / No-Pass (Rate) | `val_113` Med Pass / Med All-Elig / Max (s) | `mini` Elig. / Total | `mini` Pass Rate | `mini` Max (s) |",
        "|---|---|---:|---|---:|---:|---:|---:|",
    ])
    mini_cls_map = {r["native_category"]: r for r in mini_by_class}
    for r in val113_by_class:
        cat = r["native_category"]
        mr = mini_cls_map[cat]
        pr_v = f"{r['pass_track_rate']*100:.1f}%" if r["pass_track_rate"] is not None else "N/A (0 elig)"
        pr_m = f"{mr['pass_track_rate']*100:.1f}%" if mr["pass_track_rate"] is not None else "No data (0)"
        md.append(
            f"| `{cat}` | `{classify_category_family(cat)}` | {r['n_eligible_tracks']} / {r['n_total_tracks']} | "
            f"{r['n_passing_tracks']} / {r['n_no_passing_pair_tracks']} ({pr_v}) | "
            f"{_fmt_opt(r['median_elapsed_s_passing']) or '-'} / {_fmt_opt(r['median_elapsed_s_all_eligible']) or '-'} / {_fmt_opt(r['max_elapsed_s_passing']) or '-'} | "
            f"{mr['n_eligible_tracks']} / {mr['n_total_tracks']} | {pr_m} | {_fmt_opt(mr['max_elapsed_s_passing']) or '-'} |"
        )

    md.extend([
        "",
        "### A4. Exact Re-Scoring of `scene-1100` `F8–F38` and `scene-0061` `F7–F17`",
        "",
        "> Historical Phase C `strict_pass` checked `xyz_err <= 0.30 m AND yaw_err <= 5.0 deg AND 3D IoU >= 0.70`, which is far looser than `min intermediate 3D IoU >= 0.95`.",
        "",
        "| Historical Window | Actual Δt (s) | Interior Frames | Both Endpoints Present | Discontinuous Excluded | Continuous Evaluated | `auto_hermite` 2A: Old `strict_pass` / New `min IoU >= 0.95` | `c09_2a` 2A: New `0.95` | `c09_ma` (4A, outer anchors disclosed): Old `strict_pass` / New `0.95` |",
        "|---|---:|---:|---:|---:|---:|---|---:|---|",
        f"| `scene-1100` `F8–F38` | {rescore_1100['elapsed_s']} | {rescore_1100['expected_intermediate_frames']} | {rescore_1100['n_tracks_with_both_endpoints']} | {rescore_1100['n_discontinuous_excluded']} | {rescore_1100['n_continuous_evaluated']} | **{rescore_1100['n_pass_historical_strict_auto_2a']}** / **{rescore_1100['n_pass_iou_095_auto_2a']}** (cars: {rescore_1100['n_cars_pass_historical_strict_auto_2a']} / {rescore_1100['n_cars_pass_iou_095_auto_2a']}) | {rescore_1100['n_pass_iou_095_c09_2a']} | {rescore_1100['n_pass_historical_strict_c09_ma']} / {rescore_1100['n_pass_iou_095_c09_ma']} |",
        f"| `scene-0061` `F7–F17` | {rescore_0061['elapsed_s']} | {rescore_0061['expected_intermediate_frames']} | {rescore_0061['n_tracks_with_both_endpoints']} | {rescore_0061['n_discontinuous_excluded']} | {rescore_0061['n_continuous_evaluated']} | **{rescore_0061['n_pass_historical_strict_auto_2a']}** / **{rescore_0061['n_pass_iou_095_auto_2a']}** (cars: {rescore_0061['n_cars_pass_historical_strict_auto_2a']} / {rescore_0061['n_cars_pass_iou_095_auto_2a']}) | {rescore_0061['n_pass_iou_095_c09_2a']} | {rescore_0061['n_pass_historical_strict_c09_ma']} / {rescore_0061['n_pass_iou_095_c09_ma']} |",
        "",
        "Key individual tracks illustrating the gap between old `strict_pass` and new `min intermediate 3D IoU >= 0.95`:",
        "",
    ])
    for wlabel, wobj in (("`scene-1100 F8–F38`", rescore_1100), ("`scene-0061 F7–F17`", rescore_0061)):
        interesting = [
            t for t in wobj["continuous_tracks"]
            if t["auto_hermite_2a"]["pass_iou_095"]
            or t["auto_hermite_2a"]["historical_strict_pass_all"]
            or t["c09_ma_disclosed_outer_anchors"]["historical_strict_pass_all"]
            or (t["native_category"] == "vehicle.car" and t["endpoint_displacement_m"] > 5.0)
        ][:8]
        for t in interesting:
            a2 = t["auto_hermite_2a"]
            ma = t["c09_ma_disclosed_outer_anchors"]
            md.append(
                f"- {wlabel} `{t['track_id'][:12]}` (`{t['native_category']}`, disp `{t['endpoint_displacement_m']} m`): "
                f"2A `auto_hermite` old `strict_pass={a2['historical_strict_pass_all']}` vs new `min IoU >= 0.95={a2['pass_iou_095']}` "
                f"(`min_iou={a2['min_iou_3d']:.6f}` @ `F{a2['worst_frame']}`, `xyz={a2['worst_xyz_err_m']} m`, `yaw={a2['worst_yaw_err_deg']}°`); "
                f"4A `c09_ma` (outer anchors `{ma['additional_anchors_used']}`): old `strict_pass={ma['historical_strict_pass_all']}`, new `0.95={ma['pass_iou_095']}` (`min_iou={ma['min_iou_3d']:.6f}`)."
            )

    md.extend([
        "",
        "## Part B — Deployable Label-Free Studio Interval Recommendation (Held-Out Scenes, Zero Intermediate GT)",
        "",
        "> Calibrated strictly on `mini_train` (`8` scenes) via `MINI_TRAIN_WINDOW_CALIBRATION_TABLE` (`target_all_pass_prob = 0.95`). Zero intermediate GT is ever passed to `recommend_deployable_interval`.",
        "",
        "| Held-Out Evaluation Regime | Candidate Intervals | Baseline All-Pass@0.95 | Recommends Interval (`n`, `%`) | **Empirical All-Intermediate-Pass@0.95 Precision When Recommended** | Requests Another Keyframe (`n`, `%`) | True `<0.95` Failure Rate Among Keyframe Requests |",
        "|---|---:|---:|---|---:|---|---:|",
    ])
    for label, dep in (
        ("`mini_val` (2 scenes, **with real LiDAR sensor**)", dep_mini_val_sensor),
        ("`mini_val` (2 scenes, kinematic-only)", dep_mini_val_kin),
        ("`val_113` (113 log-disjoint scenes, kinematic-only)", dep_val113_kin),
    ):
        o = dep["overall"]
        prec = f"**{o['recommended_all_pass_095_precision']*100:.2f}%** ({o['n_recommended_all_pass_095']}/{o['n_recommended']})" if o["recommended_all_pass_095_precision"] is not None else "N/A (0 rec)"
        md.append(
            f"| {label} | {o['n_intervals']} | {o['baseline_all_pass_095_rate']*100:.2f}% | "
            f"{o['n_recommended']} ({o['recommend_rate']*100:.2f}%) | {prec} | "
            f"{o['n_request_keyframe']} ({o['request_keyframe_rate']*100:.2f}%) | "
            f"{o['request_keyframe_true_failure_rate']*100:.2f}% |"
        )

    md.extend([
        "",
        "### B2. Held-Out `val_113` Deployable Recommendation Breakdown by Candidate Schedule",
        "",
        "| Candidate Schedule | Intervals | Baseline All-Pass@0.95 | Recommend Rate | All-Pass Precision When Recommended | Request Keyframe Rate |",
        "|---|---:|---:|---:|---:|---:|",
    ])
    for sched, b in dep_val113_kin["by_schedule"].items():
        prec = f"{b['recommended_all_pass_095_precision']*100:.2f}% ({b['n_recommended_all_pass_095']}/{b['n_recommended']})" if b["recommended_all_pass_095_precision"] is not None else "N/A (0 rec)"
        md.append(
            f"| `{sched}` | {b['n_intervals']} | {b['baseline_all_pass_095_rate']*100:.2f}% | "
            f"{b['recommend_rate']*100:.2f}% | {prec} | {b['request_keyframe_rate']*100:.2f}% |"
        )

    out_md.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"Wrote {out_json}, {out_md}, {per_track_csv}, {by_class_csv}, {by_scen_csv} in {report['total_runtime_s']}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

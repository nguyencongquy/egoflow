"""Fixed retrospective nuScenes audit. No tuning or target labels in predictors."""
from __future__ import annotations

import argparse
import csv
import gzip
from collections import defaultdict
from dataclasses import replace
import json
from pathlib import Path
import math
import random
from time import perf_counter
from hashlib import sha256

from n1_02b.contract import wrap_angle_rad, yaw_from_quat
from n1_02b.forward import predict_forward
from n1_02b.independent_scorer import score_box_pair
from n1_02b.motion_adapters import predict_segment_boxes
from n1_02b.nuscenes_mini import NuScenesMiniDataset

GAPS = (2, 4, 8, 12, 16, 20, 30, 40)
MODES = ("linear", "auto", "dynamic", "c07_ma", "c09_2a", "c09_ma")
FIELDS = ("variant","protocol","condition","scene","scene_token","track_id","category","motion","window_id",
          "requested","actual","fallback","anchor_frames","frame","sample_token","timestamp_us","visibility",
          "horizon","gap","elapsed_s","status","iou_3d","iou_bev","xyz_m","yaw_deg","wlh_l1_m","segment_latency_ms",
          "stop_horizon")

def load_data(data):
    ds = NuScenesMiniDataset(data, category_name=None, preserve_native_categories=True, require_annotations=True)
    by_track = defaultdict(dict)
    for box in ds.ground_truth_store().all_boxes():
        by_track[box.scene_token, box.track_id][box.frame_index] = box
    visibility = {row["token"]:row["visibility_token"] for row in json.loads((ds.table_dir/"sample_annotation.json").read_text())}
    return ds, by_track, visibility


def motion_label(track, indices):
    boxes = [track[i] for i in indices if i in track]
    heading = sum(abs(math.degrees(wrap_angle_rad(yaw_from_quat(b.rotation_wxyz)-yaw_from_quat(a.rotation_wxyz)))) for a,b in zip(boxes, boxes[1:]))
    speeds = [math.dist(a.center_xyz,b.center_xyz)/((b.timestamp_us-a.timestamp_us)/1e6) for a,b in zip(boxes,boxes[1:])]
    if not speeds:
        return "insufficient_reference"
    if max(speeds) <= .30:
        return "near_stationary"
    if heading >= 20:
        return "turn"
    if max(speeds) - min(speeds) >= 1.5:
        return "speed_change"
    return "steady"


def add_rows(out, *, variant, protocol, condition, scene, tid, track, fps, anchors, predicted, method,
             elapsed_ms, visibility, stop=None):
    anchor_indices = [a.frame_index for a in anchors]
    query_indices = [f.frame_index for f in fps]
    category = track[anchor_indices[-1]].category_name
    motions = motion_label(track, sorted(set([*query_indices,*anchor_indices])))
    key = "/".join((scene.scene_name,tid,str(anchor_indices[0]),str(query_indices[-1]),str(len(query_indices))))
    is_forward = protocol == "forward"
    gap = anchor_indices[-1] - anchor_indices[0]
    anchor_time = anchors[-1 if is_forward else 0].timestamp_us
    for step, frame in enumerate(fps, start=1):
        i = frame.frame_index
        gt,p = track.get(i),predicted.get(i)
        status = "missing_reference" if gt is None else "missing_prediction" if p is None else "scored"
        reason = p.fallback_reason if p else None
        if is_forward and stop is not None and step > stop and status == "scored":
            status = "abstained_after_stop"
        score = score_box_pair(p,gt) if status=="scored" else None
        dims = sum(abs(a-b) for a,b in zip(p.size_wlh,gt.size_wlh)) if score else None
        out.writerow(dict(variant=variant,protocol=protocol,condition=condition,scene=scene.scene_name,
                          scene_token=scene.scene_token,track_id=tid,category=category,motion=motions,window_id=key,
                          requested=method,actual=p.method_used if p else "",fallback=reason,
                          anchor_frames=";".join(map(str,p.anchor_frame_indices if p else anchor_indices)),
                          frame=i,sample_token=frame.sample_token,timestamp_us=frame.timestamp_us,
                          visibility=visibility.get(gt.annotation_token) if gt else None,
                          horizon=step if is_forward else None,gap=gap,elapsed_s=(frame.timestamp_us-anchor_time)/1e6,
                          status=status,iou_3d=score.iou_3d if score else None,iou_bev=score.bev_iou if score else None,
                          xyz_m=score.xyz_err_m if score else None,yaw_deg=score.yaw_err_deg if score else None,
                          wlh_l1_m=dims,segment_latency_ms=elapsed_ms,stop_horizon=stop))


def noisy(anchor, tid):
    rng = random.Random(int.from_bytes(sha256((tid+"/"+str(anchor.frame_index)).encode()).digest()[:8], "big"))
    delta = [rng.gauss(0,x) for x in (.06,.06,.03)]
    return replace(anchor, center_xyz=tuple(a+b for a,b in zip(anchor.center_xyz,delta)))


def run(root, variant, output, long_modes):
    ds, by_track, visibility = load_data(root)
    opener = gzip.open if output.suffix == ".gz" else open
    with opener(output,"wt",newline="") as f:
        out=csv.DictWriter(f,fieldnames=FIELDS)
        out.writeheader()
        for scene in sorted(ds.all_scenes(),key=lambda s:s.scene_name):
            for (scene_token,tid),track in sorted(by_track.items()):
                if scene_token!=scene.scene_token or len(track)<3:
                    continue
                first, last = min(track), max(track)
                cat = track[first].category_name
                for gap in GAPS:
                    # One window per gap/track, median valid endpoint pair. Missing interior labels are reported.
                    pairs = [i for i in sorted(track) if i+gap in track]
                    if not pairs:
                        continue
                    left = pairs[len(pairs)//2]
                    right = left+gap
                    anchors = [ds.confirmed_anchor_from_gt(track[i]) for i in (left,right)]
                    fs = scene.frames[left+1:right]
                    qs = [ds.make_target_query(q,tid) for q in fs]
                    neighbor_ids = [left-gap if left-gap in track else None,right+gap if right+gap in track else None]
                    neighbor_anchors = [ds.confirmed_anchor_from_gt(track[i]) if i is not None else None for i in neighbor_ids]
                    for mode in long_modes:
                        budgets = [("gt_seeded_2a",(None,None))]
                        if mode in ("dynamic","c07_ma","c09_ma") and all(neighbor_anchors):
                            budgets.append(("gt_seeded_4a",neighbor_anchors))
                        for condition,(left_neighbor,right_neighbor) in budgets:
                            start = perf_counter()
                            props = predict_segment_boxes(*anchors,qs,curve_mode=mode,category_name=cat,
                                                          left_adjacent=left_neighbor,right_adjacent=right_neighbor)
                            ms=(perf_counter()-start)*1000
                            add_rows(out,variant=variant,protocol="interpolation",condition=condition,
                                     scene=scene,tid=tid,track=track,fps=fs,anchors=anchors,
                                     predicted={p.frame_index:p for p in props},method=mode,
                                     elapsed_ms=ms,visibility=visibility)
                # Fixed earliest three consecutive prefix anchors with ten scene frames after them.
                cut = next((i for i in sorted(track) if i-1 in track and i-2 in track and
                            i+10 < len(scene.frames)),None)
                if cut is None:
                    continue
                fs = scene.frames[cut+1:cut+11]
                qs = [ds.make_target_query(q,tid) for q in fs]
                exact = [ds.confirmed_anchor_from_gt(track[i]) for i in (cut-2,cut-1,cut)]
                for cond, anchors in (("gt_seeded_history",exact),
                                      ("simulated_center_noise",[noisy(a,tid) for a in exact])):
                    for method in ("hold","cv","imm_adaptive","imm_selective"):
                        if method.startswith("imm") and variant=="baseline":
                            continue
                        start=perf_counter()
                        stop=None
                        if method.startswith("imm"):
                            from n1_02b.motion_models import predict_causal_motion_with_diagnostics
                            r=predict_causal_motion_with_diagnostics(anchors,qs,category_name=cat,cutoff_timestamp_us=anchors[-1].timestamp_us)
                            props=r.proposals
                            if method=="imm_selective":
                                stop=r.recommended_stop_horizon_idx
                        else:
                            props=predict_forward(anchors[-2:],qs,method,anchors[-1].timestamp_us)
                        ms=(perf_counter()-start)*1000
                        add_rows(out,variant=variant,protocol="forward",condition=cond,
                                 scene=scene,tid=tid,track=track,fps=fs,anchors=anchors,
                                 predicted={p.frame_index:p for p in props},method=method,elapsed_ms=ms,
                                 visibility=visibility,stop=stop)
            print(scene.scene_name,flush=True)


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--data",type=Path,required=True)
    ap.add_argument("--variant",choices=("baseline","research","integrated"),required=True)
    ap.add_argument("--output",type=Path,required=True)
    ap.add_argument("--modes",nargs="+",choices=MODES,default=MODES)
    args=ap.parse_args()
    run(args.data,args.variant,args.output,args.modes)

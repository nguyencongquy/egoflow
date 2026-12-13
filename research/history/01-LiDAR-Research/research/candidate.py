from __future__ import annotations

import math
from dataclasses import replace

import numpy as np

from common import MANUAL, clock, local_rotation, obs_path, predicted, q, raw_scan, scan, sensor_pose, tuple_q, xyz_box
from n1_02b.contract import quat_from_yaw, quat_mul, wrap_angle_rad, yaw_from_quat
from research_experimental.lidar_tracking import OnlineTrack, plane_ground, pose, pure_tail, register_box, reliable_dimensions, select_motion, sensor_size_consensus
from n1_02b.lidar_refiner import LidarRefinerConfig, refine_forward_predictions_with_lidar
from run import interp


def tracking(anchors, ff, base, targets, *, config=None, backwards=False, blocked=()):
    config=config or {}
    start=anchors[0]
    state=OnlineTrack(xyz_box(start), -start.timestamp_us if backwards else start.timestamp_us, **config)
    initial=obs_path(base,ff[start.frame_index])
    state.init_scan(scan(initial,ff[start.frame_index]))
    exhausted=False
    rows={}
    interrupted=False
    for i in targets:
        interrupted = interrupted or i in blocked
        if interrupted:
            rows[i]=dict(method="missing",reason="known_track_boundary")
            continue
        read=clock()
        f=ff[i]
        now=-f.timestamp_us if backwards else f.timestamp_us
        points=None if exhausted else scan(obs_path(base,f),f)
        sensor=sensor_pose(f)[1] if points is not None else None
        read_ms=clock()-read
        begin=clock()
        if exhausted:
            box,ok,reason,conf,count=state.anchor,False,"track_lost_add_anchor",0.,0
        else:
            box,ok,reason,conf,count=state.step(points,sensor,now)
            exhausted=state.misses>=2
        rows[i]=predicted(box,"lidar" if ok else "hold",
                         accepted=ok,reason=reason,confidence=conf,read_ms=read_ms,algo_ms=clock()-begin,
                         support=count)
    return rows


def wp4(start, ff, base, targets, category):
    # Existing WP4 implementation, no adjacent/camera searches, only keyframe files.
    drafts=[dict(**xyz_box(start),method_used="hold",track_id=start.track_id,
                 frame_index=i,timestamp_us=ff[i].timestamp_us,sample_token=ff[i].sample_token) for i in targets]
    begin=clock()
    result=refine_forward_predictions_with_lidar([start],drafts,{i:ff[i] for i in [start.frame_index,*targets]},
       base,category_name=category,cutoff_timestamp_us=start.timestamp_us,
       config=LidarRefinerConfig(use_20hz_sweeps=False,use_adjacent_keyframes=False,use_camera_check=False))
    per=(clock()-begin)/len(targets)
    return {i: predicted(box,"wp4-keyframe",accepted=diag["accepted"],reason=diag["rejection_reason"],algo_ms=per)
            for i,box,diag in zip(targets,result["combined_boxes"],result["per_box_diagnostics"])}


def smooth(anchors, ff, base, targets, baseline):
    forward=tracking([anchors[0]],ff,base,range(anchors[0].frame_index+1,anchors[-1].frame_index))
    reverse=tracking([anchors[-1]],ff,base,range(anchors[-1].frame_index-1,anchors[0].frame_index,-1),backwards=True)
    outputs={}
    duration=anchors[-1].timestamp_us-anchors[0].timestamp_us
    for i in targets:
        f,r=forward[i],reverse[i]
        if f["accepted"] and r["accepted"] and math.dist(f["center_xyz"],r["center_xyz"])<1.9:
            time=(ff[i].timestamp_us-anchors[0].timestamp_us)/duration
            yaw=wrap_angle_rad(yaw_from_quat(r["rotation_wxyz"])-yaw_from_quat(f["rotation_wxyz"]))
            center=(1-time)*np.array(f["center_xyz"])+time*np.array(r["center_xyz"])
            box=pose(f,center,yaw*time,baseline[i]["size_wlh"])
            outputs[i]=predicted(box,"bidirectional",accepted=True,
                                 algo_ms=f["algo_ms"]+r["algo_ms"],read_ms=f["read_ms"]+r["read_ms"])
        else:
            outputs[i]=predicted(baseline[i],"auto-fallback",accepted=False,reason="tracks_disagree",
                                 algo_ms=f["algo_ms"]+r["algo_ms"],read_ms=f["read_ms"]+r["read_ms"])
    return outputs,{i:forward[i] for i in targets}


def fitting(case, anchors, ff, base, initial, tools):
    arms={}
    for i,initial_box in initial.items():
        f=ff[i]
        read=clock()
        path=obs_path(base,f)
        if not path.is_file():
            for label in (["B-Fit-XY","B-Fit-XYYaw"] if "fit" in tools else []) + (
                          ["B-Z22","B-Z-uncertainty"] if "ground" in tools else []) + (
                          ["B-Fit-full"] if {"fit","ground"} <= tools else []):
                arms.setdefault(label,{})[i]=predicted(initial_box,label,accepted=False,reason="sensor_missing")
            continue
        sensor_rotation,sensor=sensor_pose(f)
        raw=np.einsum("ij,nj->ni",sensor_rotation.as_matrix(),np.round(raw_scan(path).astype(float),3),
                      optimize=False)+sensor
        center=np.asarray(initial_box["center_xyz"])
        radius=math.hypot(*initial_box["size_wlh"][:2])/2+3.0
        points=raw[((raw[:,0]-center[0])**2+(raw[:,1]-center[1])**2<=radius**2)]
        read_ms=clock()-read
        def call(label, op):
            begin=clock()
            box,ok,reason,*_=op()
            arms.setdefault(label,{})[i]=predicted(box,label,accepted=ok,reason=reason,read_ms=read_ms,
                                                   algo_ms=clock()-begin)
            return box,ok,reason
        if "size" in tools:
            def size():
                observations=[(xyz_box(a),scan(obs_path(base,ff[a.frame_index]),ff[a.frame_index])) for a in anchors]
                return sensor_size_consensus(initial_box,[*observations,(initial_box,points)],case["category"])
            call("B-size-LiDAR",size)
        if "fit" in tools:
            call("B-Fit-XY",lambda:register_box(initial_box,points,sensor,[center],fitting=True,yaw_enabled=False))
            xy,fit_ok,_=call("B-Fit-XYYaw",lambda:register_box(initial_box,points,sensor,[center],fitting=True))
        else:
            xy,fit_ok=initial_box,False
        if "ground" in tools:
            call("B-Z22",lambda:plane_ground(initial_box,points,cap=.22))
            call("B-Z-uncertainty",lambda:plane_ground(initial_box,points))
            def combine():
                box,ok,why=plane_ground(xy,points)
                return box,(ok or fit_ok),"xy+yaw+"+why
            if "fit" in tools:
                call("B-Fit-full",combine)
    return arms


def candidate_case(case,anchors,ff,base,tools,first):
    rows={}
    task=case["task"]
    manual=case["scene"]==MANUAL
    if task=="track" and "track" in tools:
        arm_params={
          "B-track":{},
          "B-no-template":{"template_enabled":False},
          "B-track-xy":{"yaw_enabled":False},
          "B-track-no-z":{"ground_enabled":False},
          "B-track-cv":{"motion":"cv"},
          "B-track-ctrv":{"motion":"ctrv"},
        }
        if case["targets"]:
            for label,config in arm_params.items():
                rows[label]=tracking(anchors,ff,base,case["targets"],config=config)
            rows["B-track-stop"]={i:(box if box["accepted"] else dict(method="missing",reason=box["reason"],
                                     read_ms=box["read_ms"],algo_ms=box["algo_ms"]))
                                  for i,box in rows["B-track"].items()}
            if "wp4" in tools and len(case["targets"])>=3 and (manual or first("wp4",case["scene"])):
                rows["WP4-causal"]=wp4(anchors[0],ff,base,case["targets"],case["category"])
    if task=="interp":
        if "selector" in tools:
            rows["B-selector"]=interp(case,anchors,ff,"auto",select_motion)
        if "size" in tools:
            for arm, original in (("B-size",interp(case,anchors,ff,"auto")),("B-selector-size",rows.get("B-selector"))):
                if original is not None:
                    rows[arm]={}
                    for i,box in original.items():
                        new,ok,reason=reliable_dimensions(anchors,box,case["category"])
                        rows[arm][i]=predicted(new,box["method"],accepted=ok,reason=reason)
        if manual and "smooth" in tools:
            initial=interp(case,anchors,ff,"auto")
            smooth_pred,causal={},{}
            for left,right in zip(anchors,anchors[1:]):
                targets=[i for i in case["targets"] if left.frame_index<i<right.frame_index]
                if targets:
                    smooth_arm,causal_arm=smooth([left,right],ff,base,targets,initial)
                    smooth_pred.update(smooth_arm)
                    causal.update(causal_arm)
            rows.update({"B-smooth":smooth_pred,"B-smooth-online":causal})
    if task=="forward" and "forward" in tools:
        for mode in ("cv","ctrv"):
            begin=clock()
            policy={}
            outputs=pure_tail(anchors,[ff[i] for i in case["targets"]],mode,policy=policy)
            elapsed=clock()-begin
            rows["B-adaptive-"+mode]={i:(predicted(outputs[i],mode,algo_ms=elapsed/max(1,len(outputs)),**policy)
                                       if i in outputs else dict(method="missing",**policy)) for i in case["targets"]}
    if task=="fit":
        initial=interp(case,anchors,ff,"auto")
        rows.update(fitting(case,anchors,ff,base,initial,tools))
        if "smooth" in tools and (manual or first("smooth",case["scene"],case["track"])):
            smooth_arm,causal_arm=smooth(anchors,ff,base,case["targets"],initial)
            rows.update({"B-smooth":smooth_arm,"B-smooth-online":causal_arm})
    return rows

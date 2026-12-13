"""Replay policy decisions, then release a single simulated anchor to that policy."""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
from time import perf_counter_ns

import numpy as np
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression

from n1_02b.contract import yaw_from_quat, wrap_angle_rad
from n1_02b.gap_calibration import recommend_deployable_interval
from io_data import ROOT, anchor, dump, mini, noise

FIXED=[f"frames-{i}" for i in (2,4,6,10,15,20)]+[f"time-{i}" for i in (1,2,4,8)]
BASE=FIXED+["scene-end","scene-midpoint","speed-yaw","58942-proxy"]

def load_runs(out):
    tracks=[]
    for file in sorted(out.glob("edges-scene-*.jsonl.gz")):
        with gzip.open(file,"rt") as rows:
            tracks.extend(map(json.loads,rows))
    return tracks

def yaw_speed(a,b,t):
    return abs(math.degrees(wrap_angle_rad(yaw_from_quat(b[2])-yaw_from_quat(a[2]))))/t

def policy_base(name,ts,history,category,scene,handle):
    current,box=history[-1]
    count=len(ts)
    indices=list(range(current+1,count))
    if not indices:
        return None,False,"end_scene_clock"
    if name.startswith("frames-"):
        return min(count-1,current+int(name.split("-")[1])),False,"fixed_steps"
    if name=="scene-end":
        return count-1,False,"scene_end_clock"
    if name=="scene-midpoint":
        t=(ts[current]+ts[-1])/2
        return min(indices,key=lambda i:(abs(ts[i]-t),i)),False,"scene_clock_midpoint"
    if name.startswith("time-"):
        # Restart a fixed duration budget from the last labeled frame.
        t=ts[current]+int(name.split("-")[1])*1e6
        return min(indices,key=lambda i:(abs(ts[i]-t),i)),False,"fixed_seconds"
    if len(history)<2:
        return current+1,True,"first_anchor_motion_unknown"
    i,a=history[-2]
    dt=(ts[current]-ts[i])/1e6
    speed=math.dist(a[0],box[0])/dt
    yaw=yaw_speed(a,box,dt)
    if name=="speed-yaw":
        budget=4 if speed<.3 and yaw<5 else 1 if yaw>=10 else 2
    else:
        # Report explicitly as a synthetic mechanics-only proxy. No forged provenance.
        p=anchor(scene,handle,i,a); b=anchor(scene,handle,current,box)
        recommended=recommend_deployable_interval(p,b,category_name=category)
        gap=recommended.get("recommended_max_gap_s")
        dimension=max(abs(x-y) for x,y in zip(a[1],box[1]))
        accel=0.
        if len(history)>=3:
            e,c=history[-3]
            earlier=(ts[i]-ts[e])/1e6
            accel=(speed-math.dist(a[0],c[0])/earlier)/((dt+earlier)/2)
        if category.startswith("human.") or category in ("vehicle.bicycle","vehicle.motorcycle") or yaw>=6 or dimension>.10 or abs(accel)>=1:
            budget=.65
        elif speed<.25 and gap is not None:
            budget=min(4,max(.5,gap/2))
        else:
            budget=min(1.5,max(.5,3/max(speed,.1)))
    eligible=[i for i in indices if ts[i]-ts[current]<=budget*1e6]
    return eligible[-1] if eligible else indices[0],False,"observed_motion_budget"

def get_boxes(t, ds):
    track=ds[t["scene"]]["truth"][t["track"]]
    return {i:(track[i][0] if t["condition"]=="clean" else noise(track[i][0],t["scene"]+t["handle"],i))
            for i in t["frames"]}

def observe(O, scene,t,i,box):
    fr=scene["frames"][i]
    return O(i,fr["ts"],tuple(box[0]),tuple(box[1]),tuple(box[2]),math.dist(box[0],fr["ego"]["translation"]),t["category"])

def train_records(tracks,ds, policy):
    packed=defaultdict(list)
    for t in tracks:
        if t["condition"]!="clean":
            continue
        scene=ds[t["scene"]]
        boxes=get_boxes(t,ds)
        observations={i:observe(policy.Observation,scene,t,i,box) for i,box in boxes.items()}
        for e in t["edges"]:
            i,j=e["a"],e["b"]
            if e["n"]==0:
                continue
            cur=observations[i]
            if i==t["frames"][0]:
                contexts=[None]
            else:
                contexts=[observations[max(t["frames"][0],i-4)]]
            for prev in contexts:
                right=scene["frames"][j]
                f=policy.features(cur,prev,j,right["ts"])
                b=policy.bucket(cur,prev,j,right["ts"])
                packed[t["log"]].append((f,b,not e["strict"]))
    return packed

def fit_fold(train, outer):
    available=sorted(set(train)-{outer})
    if len(available)<2:
        return None,{},dict(train=available,calibration=None,outer=outer,n=0)
    cal=available[int(hashlib.sha256((outer+"20261213").encode()).hexdigest(),16)%len(available)]
    tr=[g for g in available if g!=cal]
    data=[r for g in tr for r in train[g]]
    cal_data=train[cal]
    X=np.array([x[0] for x in data]); y=np.array([x[2] for x in data])
    Xc=np.array([x[0] for x in cal_data]); yc=np.array([x[2] for x in cal_data])
    raw=make_pipeline(StandardScaler(),LogisticRegression(C=1,max_iter=300)).fit(X,y)
    calibrator=LogisticRegression(C=1,max_iter=300).fit(raw.decision_function(Xc).reshape(-1,1),yc)
    lookup=defaultdict(lambda:[0,0,set()])
    for log in tr:
        for _,key,bad in train[log]:
            group=lookup[key]
            group[0]+=1
            group[1]+=int(bad)
            group[2].add(log)
    table={k:(n,bad,len(logs)) for k,(n,bad,logs) in lookup.items()}
    def risk(values):
        return calibrator.predict_proba(raw.decision_function(values).reshape(-1,1))[:,1]
    return risk,table,dict(train=tr,calibration=cal,outer=outer,n=len(data),calibration_n=len(cal_data),
                           raw_coefficients=raw[-1].coef_.tolist(),raw_intercept=raw[-1].intercept_.tolist(),
                           mean=raw[0].mean_.tolist(),scale=raw[0].scale_.tolist(),
                           calibration_coefficients=calibrator.coef_.tolist(),calibration_intercept=calibrator.intercept_.tolist())

def run_one(t, scene, boxes, name, recommendations, policy=None, fold=(None,{},{})):
    ts=[f["ts"] for f in scene["frames"]]
    left,end=t["frames"][0],t["frames"][-1]
    history=[(left,boxes[left])]
    edges={(e["a"],e["b"]):e for e in t["edges"]}
    logged=[]
    while left<end:
        before=perf_counter_ns()
        if name.startswith(("B-","oracle")):
            if name.startswith("oracle"):
                path=t["oracle95"] if name=="oracle95" else t["oracle"]
                chosen=path[path.index(left)+1]
                rec=dict(frame=chosen,reason="offline_uses_reference",abstained=False,candidates=[])
            else:
                kind,prob=name.split("-")[1:]
                current=observe(policy.Observation,scene,t,left,history[-1][1])
                prev=observe(policy.Observation,scene,t,*history[-2]) if len(history)>1 else None
                options=[(i,ts[i]) for i in range(left+1,len(ts))]
                rec=policy.choose(current,prev,options,*fold[:2],mode=kind,threshold=float(prob))
        else:
            i,abstained,reason=policy_base(name,ts,history,t["category"],scene,t["handle"])
            rec=dict(frame=i,abstained=abstained,reason=reason,candidates=[])
        ms=(perf_counter_ns()-before)/1e6
        proposed=rec["frame"]
        assert proposed is not None and proposed>left
        right=min(proposed,end)
        edge=edges[left,right]
        row=dict(scene=t["scene"],track=t["track"],segment_start=t["frames"][0],method="Auto",
                 scope="offline_oracle" if name.startswith("oracle") else "inspection_only",
                 condition=t["condition"],policy=name,stage="before_right_anchor",known_anchors=[i for i,_ in history],
                 start=left,requested_frame=proposed,steps=proposed-left,seconds=(ts[proposed]-ts[left])/1e6,
                 interior=proposed-left-1,target="EgoProp strict",latency_ms=ms,
                 **{k:v for k,v in rec.items() if k!="frame"})
        if recommendations is not None:
            recommendations.write(json.dumps(row,separators=(",",":"))+"\n")
        logged.append((edge,rec.get("abstained",False),proposed>end,ms,rec.get("risk")))
        # Evaluator releases the inspected right anchor after logging.
        history.append((right,boxes[right]))
        left=right
    n=len(t["frames"])
    ok=sum(e["ok"] for e,_,_,_,_ in logged)
    predicted=sum(e["n"] for e,_,_,_,_ in logged)
    scored=[e for e,_,_,_,_ in logged if e["n"]]
    risk_pairs=[(risk,int(not e["strict"])) for e,_,over,_,risk in logged if e["n"] and not over and risk is not None]
    outcome=dict(scene=t["scene"],log=t["log"],track=t["track"],case_start=t["frames"][0],condition=t["condition"],
                 motion=t["motion"],category=t["category"],policy=name,total=n,anchors=len(history),
                 jumps=len(logged)+sum(x[2] for x in logged),overshoot=sum(x[2] for x in logged),
                 auto_ok=ok,predicted=predicted,edit=n-len(history)-ok,
                 anchor_plus_edit=n-ok,declined=sum(x[1] for x in logged),
                 count_edges=len(scored),pass_edges=sum(e["strict"] for e in scored),pass095_edges=sum(e["hq"] for e in scored),
                 iou_sum=sum(e["iou_sum"] for e in scored),oracle_steps=t["from_start"]["b"]-t["frames"][0] if t["from_start"] else 0,
                 first_steps=logged[0][0]["b"]-logged[0][0]["a"],schedule=[i for i,_ in history],latency=[x[3] for x in logged])
    return outcome,logged,risk_pairs

def main(out, enabled):
    runs=load_runs(out)
    ds=mini({t["scene"] for t in runs})
    if enabled:
        from research_experimental import keyframe_policy as policy
        training=train_records(runs,ds,policy)
        folds={g:fit_fold(training,g) for g in training}
        dump(out/"folds.json",{g:fit[2] for g,fit in folds.items()})
        modes=["B-logistic-0.05","B-logistic-0.1","B-logistic-0.2","B-table-0.1","B-cost-0.1"]
    else:
        policy=None
        folds={}
        modes=BASE+["oracle","oracle95"]
    stage="B" if enabled else "A"
    with (out/f"rollout-{stage}.jsonl").open("w") as records, (out/f"recommendations-{stage}.jsonl").open("w") as recs, gzip.open(out/f"rollout-frames-{stage}.csv.gz","wt") as fs, gzip.open(out/f"policy-calibration-{stage}.jsonl.gz","wt") as cal:
        writer=csv.writer(fs)
        writer.writerow(["scene","log","track","case_start","condition","policy","left","right","frame","sample","timestamp_us","status","strict","method"])
        for t in runs:
            scene=ds[t["scene"]]
            boxes=get_boxes(t,ds)
            for name in modes:
                outcome,logged,pairs=run_one(t,scene,boxes,name,recs,policy,folds.get(t["log"],(None,{},{})))
                records.write(json.dumps(outcome,separators=(",",":"))+"\n")
                for e,*_ in logged:
                    for i,bit in zip(range(e["a"]+1,e["b"]),e["strict_bits"]):
                        f=scene["frames"][i]
                        writer.writerow([t["scene"],t["log"],t["track"],t["frames"][0],t["condition"],name,e["a"],e["b"],i,f["sample"],f["ts"],"predicted",bit,e["method"]])
                for risk,outcome in pairs:
                    cal.write(json.dumps(dict(scene=t["scene"],log=t["log"],condition=t["condition"],policy=name,risk=risk,failure=outcome))+"\n")
    print(stage,len(runs),len(modes),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=ROOT/"results")
    p.add_argument("--experiment",action="store_true")
    a=p.parse_args()
    main(a.out,a.experiment)

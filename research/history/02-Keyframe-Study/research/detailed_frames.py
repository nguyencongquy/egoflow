"""Independent post-score for the main A/B schedules, including common held-out frames."""
import argparse
from collections import defaultdict
import csv
import gzip
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from n1_02b.contract import quat_rotate_vec
from n1_02b.independent_scorer import score_box_pair
from geometry import measure,predict
from io_data import ROOT, mini, noise, ref_row
from rollout import load_runs

def metrics(b, ref, cat, neighbors):
    row=measure(b,ref,cat)
    z_pred=b.center_xyz[2]+quat_rotate_vec(b.rotation_wxyz,(0,0,-b.size_wlh[2]/2))[2]
    z_gt=ref[0][2]+quat_rotate_vec(ref[2],(0,0,-ref[1][2]/2))[2]
    tree,keys,shapes,max_radius=neighbors
    radius=math.hypot(*b.size_wlh)/2
    best=(row["iou"],"")
    ids=tree.query_ball_point(b.center_xyz[:2],r=radius+max_radius) if tree is not None else []
    for j in ids:
        uid=keys[j]
        if uid==b.track_id:
            continue
        if math.dist(b.center_xyz[:2],shapes[j][0][:2])>radius+math.hypot(*shapes[j][1])/2:
            continue
        other=score_box_pair(b,ref_row(shapes[j])).iou_3d
        if other>best[0]+1e-9:
            best=(other,uid)
    row.update(bottom=z_pred-z_gt,w=b.size_wlh[0]-ref[1][0],l=b.size_wlh[1]-ref[1][1],h=b.size_wlh[2]-ref[1][2],
               wrong=best[1],wrong_iou=best[0] if best[1] else None,flip=row["yaw"]>150)
    return row

def run(out):
    df=pd.read_csv(out/"paired-rollout.csv",low_memory=False)
    which=["fixed-development","B-logistic-0.1"]
    main=df[df.policy.isin(which)].copy()
    archive=load_runs(out)
    runs={(t["scene"],t["track"],t["frames"][0],t["condition"]):t for t in archive}
    ds=mini(set(main.scene))
    neighboring={}
    for key,s in ds.items():
        per=defaultdict(list)
        for uid,track in s["truth"].items():
            for i,b in track.items():
                per[i].append((uid,b[0]))
        for i,pairs in per.items():
            keys,shapes=list(zip(*pairs))
            tree=cKDTree([b[0][:2] for b in shapes])
            neighboring[key,i]=(tree,keys,shapes,max(math.hypot(*box[1])/2 for box in shapes))
    records=[]
    for row in main.itertuples():
        s=ds[row.scene]
        labels=s["truth"][row.track]
        t=runs[row.scene,row.track,row.case_start,row.condition]
        planned=json.loads(row.schedule)
        preds={}
        for a,b in zip(planned,planned[1:]):
            left=labels[a][0];right=labels[b][0]
            if row.condition=="noise":
                left=noise(left,row.scene+t["handle"],a)
                right=noise(right,row.scene+t["handle"],b)
            produced,_=predict(s,row.track,row.category,a,b,left,right)
            preds.update({pred.frame_index:pred for pred in produced})
        n=0
        for i in t["frames"]:
            f=s["frames"][i]
            x=dict(scene=row.scene,log=row.log,track=row.track,condition=row.condition,frame=i,case_start=row.case_start,
                   policy=row.policy,sample=f["sample"],timestamp_us=f["ts"],category=row.category)
            if i in planned:
                x["status"]="manual_anchor"
            elif i in preds:
                x.update(metrics(preds[i],labels[i][0],row.category,neighboring[row.scene,i]))
                x["status"]="predicted"
                n+=int(x["strict"])
            else:
                x["status"]="missing"
            records.append(x)
        assert n==row.auto_ok,(row.scene,row.track,row.policy,n,row.auto_ok)
    pd.DataFrame(records).to_csv(out/"primary-per-frame.csv.gz",index=False)
    df=pd.DataFrame(records)
    predicate=df[df.status.eq("predicted")]
    columns=["scene","log","track","condition","frame","case_start"]
    a=predicate[predicate.policy.eq(which[0])]
    b=predicate[predicate.policy.eq(which[1])]
    pairs=a.merge(b,on=columns,suffixes=("_A","_B"),validate="one_to_one")
    output=[]
    for condition,g in pairs.groupby("condition"):
        result={"condition":condition,"n_common":len(g)}
        for col in ("iou","bev","xyz","yaw","bottom"):
            for arm in ("A","B"):
                vals=g[f"{col}_{arm}"].abs()
                result[f"{col}_{arm}_mean"]=vals.mean()
                result[f"{col}_{arm}_p95"]=vals.quantile(.95)
        result.update(strict_A=g.strict_A.sum(),strict_B=g.strict_B.sum(),wrong_A=g.wrong_A.ne("").sum(),
                      wrong_B=g.wrong_B.ne("").sum(),flip_A=g.flip_A.sum(),flip_B=g.flip_B.sum())
        output.append(result)
    pd.DataFrame(output).to_csv(out/"primary-common.csv",index=False)
    df[df.status.eq("predicted")].groupby(["condition","policy"]).agg(n=("iou","size"),wrong=("wrong",lambda c:c.ne("").sum()),
        flip=("flip","sum"),center=("xyz","mean"),iou=("iou","mean"),yaw=("yaw","mean"),bottom=("bottom",lambda c:c.abs().mean())).to_csv(out/"primary-identity-overlap.csv")
    main[main.policy.eq(which[1])].nsmallest(10,"delta").to_csv(out/"worst-B-ten.csv",index=False)
    print("detailed",len(records),"common",len(pairs))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=ROOT/"results")
    run(p.parse_args().out)

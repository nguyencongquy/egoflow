"""Retrospective motion and visibility strata. These fields never enter a policy."""
import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from n1_02b.contract import yaw_from_quat,wrap_angle_rad
from io_data import ROOT, mini

def report(out):
    table=pd.read_csv(out/"qc-frames.csv")
    scenes=mini(set(table.scene))
    neighbors={}
    for label,scene in scenes.items():
        local=defaultdict(list)
        for uid,track in scene["truth"].items():
            for i,b in track.items():
                if b[1].startswith("vehicle."):
                    local[i].append((uid,b[0][0][:2]))
        neighbors[label]={i:(cKDTree([b[1] for b in vals]),[row[0] for row in vals]) for i,vals in local.items()}
    rows=[]
    for x in table.itertuples():
        if not x.scorable:
            rows.append("")
            continue
        scene=scenes[x.scene]
        track=scene["truth"][x.track]
        i=x.frame
        ts=scene["frames"]
        box=track[i]
        c=np.asarray(box[0][0])
        tags=[]
        if int(box[2])<=2:
            tags.append("occluded")
        if box[3]<=10:
            tags.append("sparse")
        if i in neighbors[x.scene]:
            tree,ids=neighbors[x.scene][i]
            if any(ids[j]!=x.track for j in tree.query_ball_point(c[:2],5)):
                tags.append("crowded")
        if i-1 in track:
            prev=track[i-1]
            dt=(ts[i]["ts"]-ts[i-1]["ts"])/1e6
            v=np.linalg.norm(c[:2]-np.asarray(prev[0][0][:2]))/dt
            angle=abs(np.degrees(wrap_angle_rad(yaw_from_quat(box[0][2])-yaw_from_quat(prev[0][2]))))/dt
            tags.append("stationary" if v<.3 else "moving")
            if angle>=10:
                tags.append("turn")
            if i-2 in track:
                dt2=(ts[i-1]["ts"]-ts[i-2]["ts"])/1e6
                v2=np.linalg.norm(np.asarray(prev[0][0][:2])-np.asarray(track[i-2][0][0][:2]))/dt2
                a=(v-v2)/((dt+dt2)/2)
                if abs(a)>=1.5:
                    tags.append("accel" if a>0 else "brake")
        rows.append(";".join(tags))
    table["scoring_groups"]=rows
    base=table[table.condition.eq("clean")].copy()
    total=len(base)
    for method in ("midpoint","58942-gap","motion","combined","benefit","post_prob"):
        selected=base.sort_values([method,"case","frame"],ascending=[False,True,True]).head(int(np.ceil(.2*total))).index
        base[method+"_flag"]=base.index.isin(selected)
    grouped=base.assign(group=base.scoring_groups.str.split(";")).explode("group")
    result=[]
    for name,g in grouped.groupby("group"):
        if not name:
            continue
        for method in ("midpoint","58942-gap","motion","combined","benefit","post_prob"):
            flags=g[method+"_flag"]
            bad=g.bad.eq(1)
            result.append(dict(group=name,method=method,targets=len(g),bad=int(sum(bad)),flagged=int(sum(flags)),
                               caught=int(sum(flags&bad)),missed=int(sum(~flags&bad))))
    pd.DataFrame(result).to_csv(out/"qc-by-situation.csv",index=False)
    table.to_csv(out/"qc-frames.csv",index=False)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=ROOT/"results")
    report(p.parse_args().out)

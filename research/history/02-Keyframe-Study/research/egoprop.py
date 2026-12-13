"""Independent reproduction of historical global linear C; inspect later archives without execution."""
import argparse
import bisect
import csv
import hashlib
import json
import math
from pathlib import Path
from time import perf_counter
from zipfile import ZipFile

import numpy as np
from n1_02b.contract import quat_from_yaw, wrap_angle_rad, yaw_from_quat
from n1_02b.independent_scorer import score_box_pair
from geometry import strict
from io_data import NAMES, ROOT, STATIC, dump, mini, ref_row

ZIP=Path.home()/"Downloads/Cao-Tu-Dong-main (2).zip"
PREFIX="Cao-Tu-Dong-main/"

def schedule(times, gap):
    if gap<=.5:
        return list(range(len(times)))
    result={0,len(times)-1}
    step=1
    while times[0]+step*gap<times[-1]-1e-6:
        target=times[0]+step*gap
        r=bisect.bisect_left(times,target)
        result.add(min((r-1,r),key=lambda i:(abs(times[i]-target),times[i])))
        step+=1
    return sorted(result)

def yaw_box(box):
    c,wlh,q=box
    return (tuple(c),tuple(wlh),quat_from_yaw(yaw_from_quat(q)))

def blend(l,r,t,s):
    dyaw=wrap_angle_rad(yaw_from_quat(r[2])-yaw_from_quat(l[2]))
    return (tuple(a+t*(b-a) for a,b in zip(l[0],r[0])),s,quat_from_yaw(yaw_from_quat(l[2])+t*dyaw))

def parse_geometry(b):
    return (tuple(b[f"center_{c}"] for c in "xyz"),
            tuple(b[f"dimension_{c}"] for c in ("width","length","height")),
            quat_from_yaw(b["yaw"]))

def score(p,t):
    return score_box_pair(ref_row(p),ref_row(t))

def historical(track,frames,indices):
    keys=[frames[i] for i in indices]
    pred={}
    for l,r in zip(keys,keys[1:]):
        for i in frames:
            if l<i<r:
                p=(track[i][1]-track[l][1])/(track[r][1]-track[l][1])
                pred[i]=blend(track[l][0],track[r][0],p,track[keys[0]][0][1])
    return pred

def main(out):
    ds=mini(NAMES)
    output=[]
    for name,s in sorted(ds.items()):
        f=s["frames"]
        totals={j:dict(scene=name,seconds=j,tracks=0,reference=0,anchors=0,auto_ok=0,missing=0,ghost=0,iou_sum=0.) for j in (.5,1,2,4,8)}
        for ref in s["truth"].values():
            t={i:(yaw_box(row[0]),f[i]["lidar_ts"]/1e6) for i,row in ref.items()}
            frames=sorted(t)
            times=[t[i][1] for i in frames]
            cat=ref[frames[0]][1]
            for gap,total in totals.items():
                indices=schedule(times,gap)
                pred=historical(t,frames,indices)
                total["tracks"]+=1
                total["reference"]+=len(frames)
                total["anchors"]+=len(indices)
                total["missing"]+=len(frames)-len(indices)-len(pred)
                for i,p in pred.items():
                    got=score(p,t[i][0])
                    total["auto_ok"]+=strict(got,cat)
                    total["iou_sum"]+=got.iou_3d
        output.extend(totals.values())
    with (out/"egoprop-five-scenes.csv").open("w") as f:
        writer=csv.DictWriter(f,output[0].keys());writer.writeheader();writer.writerows(output)
    with ZipFile(ZIP) as archive:
        handoff=PREFIX+"results/binhan-track41-final/"
        inputs=json.loads(archive.read(handoff+"keyframe_boxes.json"))
        gt=json.loads(archive.read(PREFIX+"results/t02-scene-0655-41/gt.json"))
        keys=[f["sample"] for f in ds["scene-0655"]["frames"]]
        key_to_index={s:i for i,s in enumerate(keys)}
        archive_mapped={key_to_index[b["frame_id"]]:parse_geometry(b) for b in inputs}
        timeline={key_to_index[b["frame_id"]]:(parse_geometry(b),b["timestamp"]) for b in gt if b["object_id"]==STATIC}
        assert len(timeline)==41 and len(archive_mapped)==11 and 17 in archive_mapped
        archive_members=[n for n in archive.namelist() if "binhan-track41-final" in n and n.endswith("pred_C.json")]
        saved=[]
        if archive_members:
            rows=json.loads(archive.read(archive_members[0]))
            saved=[(key_to_index[b["frame_id"]],parse_geometry(b)) for b in rows if b["object_id"]==STATIC
                   and key_to_index[b["frame_id"]] not in archive_mapped]
        model_sha=hashlib.sha256(archive.read(PREFIX+"src/propagation/methods.py")).hexdigest()
    archive_cases={}
    for label,anchor_frames in (("two",[0,40]),("three",[0,20,40]),("eleven",sorted(archive_mapped))):
        use={i:(archive_mapped.get(i,b),timestamp) for i,(b,timestamp) in timeline.items()}
        pred=historical(use,list(range(41)),anchor_frames)
        raw=[(i,score(b,timeline[i][0])) for i,b in sorted(pred.items())]
        archive_cases[label]=dict(anchors=anchor_frames,n=len(raw),strict=sum(strict(x,"vehicle.car") for _,x in raw),
            mean_iou=float(np.mean([x.iou_3d for _,x in raw])),
            frames=[dict(frame=i,iou=x.iou_3d,center=x.xyz_err_m,yaw=x.yaw_err_deg) for i,x in raw])
    if saved:
        raw=[score(b,timeline[i][0]) for i,b in saved]
        archive_cases["saved_C"]=dict(n=len(raw),strict=sum(strict(x,"vehicle.car") for x in raw),
                                     mean_iou=float(np.mean([x.iou_3d for x in raw])))
    for gap in (.5,1,2,4,8):
        rows=[x for x in output if x["seconds"]==gap]
        print(gap,{k:sum(x[k] for x in rows) for k in ("tracks","reference","anchors","auto_ok","missing","ghost")},flush=True)
    dump(out/"egoprop-track41.json",dict(source_sha=model_sha,classic_source_sha="ff5961e02ee14049886f6f06d2a8f8f813deb91b514253d62d7dac38a633f125",
         cases=archive_cases,max_displacement_m=max(math.dist(b[0],timeline[0][0][0]) for b,_ in timeline.values())))
    print({k:(v["n"],v["strict"],v["mean_iou"]) for k,v in archive_cases.items()})

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=ROOT/"results")
    main(p.parse_args().out)

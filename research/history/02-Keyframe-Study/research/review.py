"""Offline two-anchor triage and atomic simulated review replay."""
import argparse
from collections import defaultdict
import csv
from dataclasses import asdict
from functools import lru_cache
import gzip
import json
import math
from pathlib import Path
from time import perf_counter_ns

import numpy as np
from scipy.spatial.transform import Rotation

from n1_02b.contract import yaw_from_quat, wrap_angle_rad
from n1_02b.gap_calibration import recommend_deployable_interval, select_active_review_frames
from geometry import measure, predict, is_vehicle
from io_data import ROOT, anchor, dump, mini, ref_row, runs, special_cases
from research_experimental.qc_signals import local_crop, fit_observability, ranks

REVIEW_ARMS=("midpoint","58942-gap","58942-ranker","motion","points","icp","combined","benefit")

@lru_cache(maxsize=24)
def array_scan(path, calib_q, calib_t, ego_q, ego_t):
    points=np.fromfile(path,dtype="<f4").reshape(-1,5)[:50000,:3]
    points=points[np.isfinite(points).all(axis=1)]
    first=Rotation.from_quat([*calib_q[1:],calib_q[0]])
    second=Rotation.from_quat([*ego_q[1:],ego_q[0]])
    matrix=(second*first).as_matrix()
    return np.einsum("ij,nj->ni",matrix,points,optimize=False)+second.apply(calib_t)+np.asarray(ego_t)

def load_scan(scene,i):
    f=scene["frames"][i]
    p=Path(scene["root"])/f["path"]
    if not p.is_file():
        return None
    return array_scan(p,tuple(f["calib"]["rotation"]),tuple(f["calib"]["translation"]),
                      tuple(f["ego"]["rotation"]),tuple(f["ego"]["translation"]))

def shape(box):
    return box.center_xyz,box.size_wlh,box.rotation_wxyz

def build(scene,handle,category,known, sensors=True, modes=("linear","dynamic","c07_ma","c09_2a","c09_ma")):
    features={}
    keys=sorted(known)
    for k,(l,r) in enumerate(zip(keys,keys[1:])):
        if r==l+1:
            continue
        old=anchor(scene,handle,keys[k-1],known[keys[k-1]]) if k else None
        nxt=anchor(scene,handle,keys[k+2],known[keys[k+2]]) if k+2<len(keys) else None
        basic,diag=predict(scene,handle,category,l,r,known[l],known[r],outer=(old,nxt))
        alternate=[predict(scene,handle,category,l,r,known[l],known[r],mode,(old,nxt))[0] for mode in modes]
        left=anchor(scene,handle,l,known[l])
        right=anchor(scene,handle,r,known[r])
        guidance=recommend_deployable_interval(left,right,basic,category_name=category,require_sensor_coverage=True,
                    has_sensor_coverage=bool(sensors and all((Path(scene["root"])/scene["frames"][i]["path"]).is_file() for i in range(l,r+1))))
        _rank=select_active_review_frames([dict(segment_id=f"{l}-{r}",scene_token=scene["token"],track_id=handle,
                    category=category,start_frame=l,end_frame=r,span_s=(right.timestamp_us-left.timestamp_us)/1e6,
                    risk_score=max(.05,1-(guidance.get("est_all_pass_prob_095") or 0.)),
                    suggested_review_frame=guidance.get("suggested_review_frame"),risk_reasons=guidance.get("reasons",[]))],1)
        ranks_frame=_rank[0]["frame_index"] if _rank else None
        times=[f["ts"] for f in scene["frames"]]
        for pos,b in enumerate(basic):
            i=b.frame_index
            start=perf_counter_ns()
            ps=[alt[pos] for alt in alternate if len(alt)==len(basic)]
            err=max((math.dist(x.center_xyz,b.center_xyz) for x in ps),default=0.)
            theta=max((abs(math.degrees(wrap_angle_rad(yaw_from_quat(x.rotation_wxyz)-yaw_from_quat(b.rotation_wxyz)))) for x in ps),default=0.)
            # T15 motion disagreement against neighboring confirmed-anchor velocity, if available.
            constraints=[]
            for aa,bb in ((old,left),(right,nxt)):
                if aa is None or bb is None:
                    continue
                dt=(bb.timestamp_us-aa.timestamp_us)/1e6
                offset=(b.timestamp_us-bb.timestamp_us)/1e6
                projected=np.array(bb.center_xyz)+offset/dt*(np.array(bb.center_xyz)-aa.center_xyz)
                constraints.append(math.dist(projected,b.center_xyz))
            if constraints:
                err=max(err,min(constraints))
            points=load_scan(scene,i) if sensors else None
            shift=yaw=margin=None
            support=None
            reason="sensor_unavailable"
            if points is not None:
                support=len(local_crop(points,shape(b)))
                nearest=min((l,r),key=lambda idx:(abs(times[i]-times[idx]),idx))
                source=load_scan(scene,nearest)
                if source is not None:
                    shift,yaw,margin,reason=fit_observability(local_crop(source,known[nearest]),local_crop(points,shape(b),1.5))
            obs_risk=max(shift/.3,yaw/5) if shift is not None else 1.
            point_risk=1. if support is None else 2/(1+support/5)
            features[i]=dict(box=b,err=err,theta=theta,motion_risk=min(10.,max(err/.30,theta/5)),
                point_risk=point_risk,icp_risk=min(10.,obs_risk),shift=shift,icp_yaw=yaw,margin=margin,
                support=support,icp_reason=reason,span=(l,r),
                prod=guidance.get("suggested_review_frame"),prod_prob=guidance.get("est_all_pass_prob_095"),
                prod_rank=ranks_frame,ms=(perf_counter_ns()-start)/1e6)
    if not features:
        return features
    ii=sorted(features)
    ranking=ranks(features,[f["ts"] for f in scene["frames"]],np.array([features[i]["point_risk"] for i in ii]),
                  np.array([features[i]["motion_risk"] for i in ii]),keys,np.array([features[i]["icp_risk"] for i in ii]))
    for ix,i in enumerate(ii):
        rec=features[i]
        l,r=rec["span"]
        scores={k:float(x[ix]) for k,x in ranking.items()}
        scores["58942-gap"]=float(i==rec["prod"])*(scene["frames"][r]["ts"]-scene["frames"][l]["ts"])/1e6
        scores["58942-ranker"]=float(i==rec["prod_rank"])*(scene["frames"][r]["ts"]-scene["frames"][l]["ts"])/1e6
        rec["scores"]=scores
    return features

def rank(data, policy):
    return sorted(data,key=lambda i:(-data[i]["scores"][policy],i))

def _serialize(data, scene, case, iteration):
    for i,value in sorted(data.items()):
        row={k:v for k,v in value.items() if k!="box"}
        b=value["box"]
        yield dict(**row,scene=case["scene"],track=case["track"],case=case["id"],condition=case["reference_source"],
                   stage="two_anchors_review_only",iteration=iteration,frame=i,sample=b.sample_token,ts=b.timestamp_us,
                   box=dict(center_xyz=b.center_xyz,size_wlh=b.size_wlh,rotation_wxyz=b.rotation_wxyz,
                            method=b.method_used,fallback=b.fallback_reason),log=scene["log"])

def main(out,small):
    ds=mini({"scene-0655","scene-0916","scene-0103"} if small else None)
    specials=special_cases(ds)
    cases=list(specials)
    if not small:
        for name,scene in ds.items():
            for idx,(token,track) in enumerate(sorted(scene["truth"].items())):
                cat=track[min(track)][1]
                if not is_vehicle(cat):
                    continue
                for span in runs(track):
                    if len(span)<5:
                        continue
                    l,r=span[0],span[min(8,len(span)-1)]
                    cases.append(dict(id=f"{name}/{idx}/{l}",scene=name,track=token,left=l,right=r,category=cat,
                                 anchors={l:track[l][0],r:track[r][0]},reference_source="clean"))
    dump(out/"review-manifest.json",cases)
    initial_file=out/"review-observations.jsonl.gz"
    scores=out/"review-reference-scores.jsonl.gz"
    with gzip.open(initial_file,"wt") as data, gzip.open(scores,"wt") as truth, (out/"recommendations-review.jsonl").open("w") as decisions, (out/"review-replay.jsonl").open("w") as results:
        for case in cases:
            scene=ds[case["scene"]]
            ref=scene["truth"][case["track"]]
            handle=hashlib_handle(case["id"])
            cur=build(scene,handle,case["category"],case["anchors"])
            for row in _serialize(cur,scene,case,0):
                data.write(json.dumps(row)+"\n")
                i=row["frame"]
                score=measure(cur[i]["box"],ref[i][0],ref[i][1]) if i in ref else None
                truth.write(json.dumps(dict(case=case["id"],frame=i,score=score,ref=ref_row(ref[i][0]) if i in ref else None))+"\n")
            snapshots={tuple(sorted(case["anchors"])):cur}
            for method in REVIEW_ARMS:
                known=dict(case["anchors"])
                cache=cur
                n=case["right"]-case["left"]+1
                for k in range(4):
                    ordering=rank(cache,method)
                    scores_now=[measure(v["box"],ref[i][0],ref[i][1]) for i,v in cache.items() if i in ref]
                    results.write(json.dumps(dict(case=case["id"],scene=case["scene"],log=scene["log"],track=case["track"],
                       condition=case["reference_source"],policy=method,review=k,anchors=len(known),total=n,
                       required_ref=sum(i in ref for i in range(case["left"],case["right"]+1)),
                       covered=len(scores_now),missing_ref=len(cache)-len(scores_now),auto_ok=sum(x["strict"] for x in scores_now),
                       iou_sum=sum(x["iou"] for x in scores_now),edit=len(scores_now)-sum(x["strict"] for x in scores_now),
                       timeline=dict(anchors=sorted(known),failed=[i for i,v in cache.items() if i in ref and not measure(v["box"],ref[i][0],ref[i][1])["strict"]],
                                     passed=[i for i,v in cache.items() if i in ref and measure(v["box"],ref[i][0],ref[i][1])["strict"]])))+"\n")
                    if k==3 or not ordering:
                        break
                    i=ordering[0]
                    decisions.write(json.dumps(dict(case=case["id"],scene=case["scene"],track=case["track"],policy=method,
                        stage="after_two_anchors",iteration=k,known_anchors=sorted(known),candidates=ordering,frame=i,
                        steps=i-min(known),seconds=(scene["frames"][i]["ts"]-scene["frames"][min(known)]["ts"])/1e6,
                        interior=len(cache),target="EgoProp strict",risk=None,n=None,status="inspection_only",
                        method=cache[i]["box"].method_used,reason=cache[i]["icp_reason"],score=cache[i]["scores"][method]))+"\n")
                    # Reveal only the selected held-out cuboid after persisting the decision.
                    if i not in ref:
                        # This fixture cannot supply an anchor at this point.
                        break
                    known[i]=ref[i][0]
                    signature=tuple(sorted(known))
                    if signature not in snapshots:
                        snapshots[signature]=build(scene,handle,case["category"],known)
                    cache=snapshots[signature]
    print("review cases",len(cases), "policies",len(REVIEW_ARMS))

def hashlib_handle(x):
    import hashlib
    return "manual-replay-"+hashlib.sha256(x.encode()).hexdigest()[:10]

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=ROOT/"results")
    p.add_argument("--small",action="store_true")
    a=p.parse_args()
    main(a.out,a.small)

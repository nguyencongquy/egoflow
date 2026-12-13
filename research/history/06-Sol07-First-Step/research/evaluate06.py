"""Score sealed outputs and report paired log-level uncertainty, failures and coverage."""
from collections import Counter,defaultdict
import argparse,csv,gzip,json,math
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

from archive06 import records
from io_data import ROOT, dump, load, mini
from geometry import _score
from n1_02b.contract import yaw_from_quat, wrap_angle_rad

EXPOSED="53cf9c55dd8644bea67b9f009fc1ee38"
TAGS=(4,8,16)

def tuples(x):
    return tuple(map(tuple,x))

def bottom(box):
    axis=abs(Rotation.from_quat(box[2],scalar_first=True).as_matrix()[2])
    w,l,h=box[1]
    return box[0][2]-float(np.dot(axis,(l,w,h)))/2

@lru_cache(maxsize=60000)
def score(b,r):
    s=_score(b,r)
    bot=bottom(b)-bottom(r)
    return dict(ok=s.xyz_err_m<=.30 and s.yaw_err_deg<=5 and s.iou_3d>=.70,
                iou=s.iou_3d,bev=s.bev_iou,xy=s.xy_err_m,xyz=s.xyz_err_m,yaw=s.yaw_err_deg,
                z=b[0][2]-r[0][2],bottom=bot,dim=max(abs(a-b) for a,b in zip(b[1],r[1])))


def motion(t,f,frames):
    if len(f)<3:
        return ["short_reference"]
    xyz=np.array([t[i][0][0] for i in f])
    yaw=np.unwrap([yaw_from_quat(t[i][0][2]) for i in f])
    dt=np.diff([frames[i]["ts"] for i in f])/1e6
    vec=np.diff(xyz[:,:2],axis=0)/dt[:,None]
    speed=np.linalg.norm(vec,axis=1)
    projection=vec[:,0]*np.cos(yaw[:-1])+vec[:,1]*np.sin(yaw[:-1])
    along=xyz[-1,:2]-xyz[0,:2]; norm=np.linalg.norm(along)
    lateral=float(np.max(abs((xyz[:,:2]-xyz[0,:2])@np.array([-along[1],along[0]])/norm))) if norm>.2 else 0.
    tags=[]
    if max(np.linalg.norm(xyz-xyz[0],axis=1))<.5: tags.append("stationary")
    if min(speed)>1 and np.ptp(speed)<1.5: tags.append("steady")
    if speed[-1]-speed[0]>2: tags.append("accelerates")
    if speed[0]-speed[-1]>2: tags.append("brakes")
    if any(min(speed[i:i+2])<.25 and max(speed[:i],default=0)>1 and max(speed[i+2:],default=0)>1 for i in range(1,len(speed)-2)):
        tags.append("stop_restart")
    if np.ptp(yaw)>=np.deg2rad(20): tags.append("turn")
    if np.ptp(yaw)<np.deg2rad(30) and lateral>1: tags.append("lateral_deviation")
    if min(projection)<-1 and max(projection)>1: tags.append("reversal")
    if min(t[i][3] for i in f)<=5: tags.append("sparse")
    return tags


def limits(m,records,reqs,bylog):
    r={}
    for q in reqs:
        frames=[x for x in records if x["h"]<=q]
        ok=len(frames)==q and all(x["class"]=="in_life" and x["ok"] for x in frames)
        eligible=len(frames)==q and all(x["class"]=="in_life" for x in frames)
        r[f"eligible{q}"]=int(eligible)
        r[f"pass{q}"]=int(ok)
    return r


def report(path):
    ds=mini()
    req={r["id"]:r for r in load(path/"requests.json")}
    lookup={}
    for name,s in ds.items():
        candidates=defaultdict(list)
        for token,track in s["truth"].items():
            if track[min(track)][1].startswith("vehicle."):
                for j,t in track.items():
                    candidates[j].append((token,tuples(t[0])))
        lookup[name]=candidates
    episodes=[]; horizons=defaultdict(Counter); metrics=defaultdict(list); diagnostic=[]; cache={}
    gate_causes=defaultdict(Counter)
    with gzip.open(path/"frame-scores.jsonl.gz","wt",compresslevel=3) as handle:
        for raw in records(path/"predictions.jsonl.gz"):
            c=req[raw["id"]]
            scene=ds[c["scene"]]; f=scene["frames"]; track=scene["truth"][c["track"]]
            a,b=c["a"],c["b"]
            gt_frames=[i for i in range(a,b+1) if i in track]
            tags=motion(track,gt_frames,f)
            if any(math.dist(track[i][0][0],bx[0])<5 for i in gt_frames for tid,bx in lookup[c["scene"]][i] if tid!=c["track"]):
                tags.append("nearby")
            by_mode={}
            for mode,arms in raw["modes"].items():
                by_mode[mode]={}
                for method,ff in arms.items():
                    vals=[]
                    incident_count=0; previous=0; rival_prev=None
                    for v in ff:
                        i=v["f"]
                        box=tuples(v["box"]) if v["box"] is not None else None
                        ref=tuples(track[i][0]) if i in track else None
                        origin=f[i]["ts"]-f[a]["ts"]
                        state="in_life" if ref else ("post_lifetime" if i>max(track) else "annotation_gap")
                        geom=score(box,ref) if ref and box else dict(ok=False,iou=0.)
                        rival=None
                        if ref and box and geom["iou"]<.70:
                            k=(c["scene"],i,c["track"],box)
                            if k not in cache:
                                cache[k]=max([(score(box,b2)["iou"],t) for t,b2 in lookup[c["scene"]][i]
                                              if t!=c["track"] and math.dist(box[0],b2[0])<5.],default=(0,None))
                            overlap,token=cache[k]
                            if overlap>.25 and overlap>geom["iou"]:
                                rival=token
                        if rival and (rival!=rival_prev or i!=previous+1):
                            incident_count+=1
                        rival_prev=rival; previous=i
                        detail=v.get("diag",{})
                        r=dict(id=raw["id"],mode=mode,method=method,panel=c["panel"],condition=c["condition"],
                               log=c["log"],scene=c["scene"],frame=i,h=i-a,seconds=origin/1e6,box=box,ref=ref,**geom,
                               tag=c["tag"],**{"class":state},rival=rival,
                               reason=v.get("reason",v.get("state",detail.get("state",detail.get("fallback_reason")))))
                        vals.append(r)
                        handle.write(json.dumps(r,separators=(",",":"),allow_nan=False)+"\n")
                        key=(mode,c["panel"],c["condition"],method,i-a)
                        horizons[key].update(required=int(bool(ref)),emitted=int(bool(box) and bool(ref)),strict=int(geom["ok"]),
                              post_ref_emit=int(bool(box) and state=="post_lifetime"), eligible_clock=1,
                              outside_ref=int(state=="post_lifetime"),rival=int(bool(rival)),lost=int(v.get("state")=="lost_review"),
                              reacquired=int(v.get("state")=="reacquired"))
                        if ref and box:
                            metrics[key[:-1]].append(tuple(geom[t] for t in ("xy","xyz","z","bottom","yaw","dim","iou")))
                        if state=="in_life" and not geom["ok"]:
                            gate_causes[key[:-1]][str(r["reason"])]+=1
                    considered=[v for v in vals if v["ref"]]
                    wrong=[r for r in considered if not r["ok"]]
                    prefix=0
                    for v in vals:
                        if not v["ok"]:
                            break
                        prefix+=1
                    worst=min(considered,key=lambda r:r["iou"],default=None)
                    e={"id":raw["id"],"log":c["log"],"scene":c["scene"],"mode":mode,"method":method,"panel":c["panel"],
                       "condition":c["condition"],"gap":b-a,"tag":c["tag"],"required":len(considered),
                       "emitted":sum(v["box"] is not None for v in considered),"strict":sum(v["ok"] for v in considered),
                       "whole":int(bool(considered) and len(considered)==len(vals) and not wrong),
                       "first_bad":wrong[0]["frame"] if wrong else None,"first_bad_reason":wrong[0]["reason"] if wrong else None,
                       "first_bad_cause":None if not wrong else ("missing" if wrong[0]["box"] is None else
                           max(("xy","z","yaw","iou"),key=lambda t:{"xy":wrong[0]["xy"]/.3,"z":abs(wrong[0]["z"])/.30,
                                          "yaw":wrong[0]["yaw"]/5,"iou":max(0,1-wrong[0]["iou"]/.7)}[t])),
                       "worst":worst["frame"] if worst else None,"min_iou":worst["iou"] if worst else None,
                       "recovery":next((x["frame"] for x in considered if wrong and x["frame"]>wrong[0]["frame"] and x["ok"]),None),
                       "outside":sum(v["box"] is not None and v["class"]=="post_lifetime" for v in vals),
                       "prefix":prefix,"prefix_s":vals[prefix-1]["seconds"] if prefix else 0.,
                       "rival_frames":sum(bool(v["rival"]) for v in vals),"rival_events":incident_count,
                       "bottom_pass":sum(abs(v.get("bottom",1e9))<=.1 for v in considered),"tags":tags}
                    if mode!="I":
                        e.update(limits(method,vals,TAGS,c["log"]))
                        e["common_start20"]=int(len(vals)==20 and len(considered)==20)
                    else:
                        e["min095"]=int(bool(considered) and all(v["iou"]>=.95 for v in considered))
                    episodes.append(e)
                    by_mode[mode][method]=vals
            if c["panel"] in ("I-named","I-control") and "I" in by_mode:
                table=by_mode["I"]
                for name in ("auto","B0-multi","B3","B4","Combined","Ground","Combined-Z"):
                    for o in table.get(name,()):
                        if not o["ref"] or not o["box"]:
                            continue
                        p,r=o["box"],o["ref"]
                        variants={
                            "XY":((r[0][0],r[0][1],p[0][2]),p[1],p[2]),
                            "Z":((p[0][0],p[0][1],r[0][2]),p[1],p[2]),
                            "yaw":(p[0],p[1],r[2]),
                            "size":(p[0],r[1],p[2]),
                            "XY_yaw":((r[0][0],r[0][1],p[0][2]),p[1],r[2])}
                        diagnostic.append(dict(tag=c["tag"],id=raw["id"],frame=o["frame"],method=name,base=o,
                            replacements={k:score(tuples(v),r) for k,v in variants.items()},
                            union_strict=any(m[o["h"]-1]["ok"] for m in table.values())))
    dump(path/"segments.json",episodes)
    dump(path/"diagnostic-oracles.json",diagnostic)
    dump(path/"horizons.json",[dict(mode=m,panel=p,condition=c,method=k,h=h,**r) for (m,p,c,k,h),r in sorted(horizons.items())])
    error=[]
    for key,items in metrics.items():
        arr=np.array(items)
        rec={k:np.quantile(abs(arr[:,j]) if k=="z" else arr[:,j], [.5,.95]).tolist()
             for j,k in enumerate(("xy","xyz","z","bottom_signed","yaw","dim","iou"))}
        error.append(dict(zip(("mode","panel","condition","method"),key),n=len(arr),metrics=rec,
                          floating=int(sum(arr[:,3]>.10)),sinking=int(sum(arr[:,3]<-.10))))
    dump(path/"errors.json",error)
    dump(path/"failure-reasons.json",[dict(mode=m,panel=p,condition=c,method=k,counts=r) for (m,p,c,k),r in gate_causes.items()])
    sums=summarize(episodes)
    dump(path/"summary.json",sums)
    print("Scored",len(req),"queries",len(episodes),"episode-arm outcomes")


def summarize(episodes):
    out=[]; rng=np.random.default_rng(20261213)
    by=defaultdict(list)
    for r in episodes:
        key=(r["mode"],r["panel"],r["condition"],r["gap"] if r["mode"]=="I" else 0)
        by[key].append(r)
        if r["mode"]=="I" and r["panel"]=="I-history" and r["tag"]>=21:
            by[key[0],"I-common20",*key[2:]].append(r)
        if r["mode"]!="I" and r["common_start20"]:
            by[key[0],key[1]+"-common20",*key[2:]].append(r)
    for (mode,panel,cond,gap),rr in sorted(by.items()):
        for scope in ("all","outside0103"):
            grouped=defaultdict(dict)
            for r in rr:
                if scope=="outside0103" and r["log"]==EXPOSED:
                    continue
                grouped[r["method"]][r["id"]]=r
            for method,pack in grouped.items():
                rows=list(pack.values())
                o=dict(mode=mode,panel=panel,condition=cond,gap=gap,scope=scope,method=method,n=len(rows))
                for k in ("required","emitted","strict","outside","rival_frames","rival_events","bottom_pass","whole",
                          "eligible4","pass4","eligible8","pass8","eligible16","pass16","min095"):
                    o[k]=sum(r.get(k,0) for r in rows)
                o["prefix_median"]=float(np.median([r["prefix"] for r in rows]))
                o["prefix_seconds_median"]=float(np.median([r["prefix_s"] for r in rows]))
                o["comparisons"]={}
                for base in (("auto","B4") if mode=="I" else ("A","A-uncapped","CV") if mode=="P" else ("A","hold","S02")):
                    if base==method or base not in grouped:
                        continue
                    selected=[r for r in rows if mode=="I" or r["eligible16"]]
                    if not selected:
                        continue
                    tag="whole" if mode=="I" else "pass16"
                    logs=defaultdict(lambda:[0,0])
                    rescued=broken=0
                    for r in selected:
                        b0=grouped[base][r["id"]]
                        delta=r[tag]-b0[tag]
                        logs[r["log"]][0]+=delta
                        logs[r["log"]][1]+=1
                        rescued+=delta>0
                        broken+=delta<0
                    m=np.array(list(logs.values()))
                    sampled=m[rng.integers(len(m),size=(2000,len(m)))].sum(axis=1)
                    o["comparisons"][base]=dict(rescued=rescued,broken=broken,n=len(selected),
                                per_log=dict(logs),ci_pct=(np.quantile(sampled[:,0]/sampled[:,1],[.025,.975])*100).tolist())
                out.append(o)
    return out


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("path",type=Path)
    report(p.parse_args().path)

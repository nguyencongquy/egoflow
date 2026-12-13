"""Independent post-seal scoring, stage losses and log-cluster pairing."""
from collections import defaultdict,Counter
from functools import lru_cache
import argparse,gzip,json,math
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation

from archive06 import records
from archive07 import cohorts
from io_data import ROOT,dump,load,mini
from evaluate06 import score,tuples
from n1_02b.contract import yaw_from_quat,quat_mul,quat_from_yaw

EXPOSED="53cf9c55dd8644bea67b9f009fc1ee38"
def bins(n):
    return "0" if not n else "1–4" if n<5 else "5–11" if n<12 else "12–24" if n<25 else "25+"

def grade(r,reference):
    return score(tuples(r),tuples(reference)) if r is not None and reference is not None else dict(ok=False,iou=0.)

def needs(sample,raw,ref):
    orig=sample
    target=np.asarray(ref[0])
    yaw=yaw_from_quat(orig[2])
    def options(xys,yaws):
        xy=np.asarray(xys)
        yaws=np.asarray(yaws)
        dd=np.linalg.norm(xy-target[:2],axis=1)
        if not len(dd):
            return dict(n=0,strict=0,within_xy=0,best_xy=None)
        nearby=np.flatnonzero(dd<=1.3)
        pairs=[]
        for i in nearby:
            q=quat_mul(quat_from_yaw(yaws[i]-yaw),orig[2])
            b=[(*xy[i],orig[0][2]),orig[1],q]
            pairs.append(grade(b,ref))
        return dict(n=len(dd),strict=sum(x["ok"] for x in pairs),within_xy=int((dd<=.3).sum()),
                    best_xy=float(min(dd)),best_iou=max((x["iou"] for x in pairs),default=None),
                    best_yaw=min((x["yaw"] for x in pairs),default=None))
    parts=[]
    if "coarse" in raw:
        parts.append(("coarse",options(raw["coarse"],raw["coarse_yaw"])))
        parts.append(("coarse_top5",options(np.asarray(raw["coarse"])[raw["finalists_coarse"]],
                                            np.asarray(raw["coarse_yaw"])[raw["finalists_coarse"]])))
        parts.append(("fine_plus_coarse",options(raw["xy"],raw["yaw"])))
        parts.append(("shortlist",options(np.asarray(raw["xy"])[raw["shortlist"]],np.asarray(raw["yaw"])[raw["shortlist"]])))
        if "winner" in raw:
            i=raw["winner"]
            parts.append(("winner",options([raw["xy"][i]],[raw["yaw"][i]])))
    return parts

def choose_cause(row,stages,bound,support):
    if row["ok"]:
        return "strict_pass"
    if bound is not None and bound>.3:
        return "unreachable"
    if support is not None and support<12 and (not stages or stages[0][1]["strict"]==0):
        return "inadequate_ROI"
    s=dict(stages)
    if not s.get("fine_plus_coarse",{}).get("strict",0):
        return "discrete_geometry"
    if not s.get("shortlist",{}).get("strict",0):
        return "pruning"
    if not s.get("winner",{}).get("strict",0):
        return "ranking"
    return "rejection_or_fallback"

def evaluate(section,path):
    ds=mini(); _,hist,obs,all_=cohorts(ds)
    obs_ids={c["id"] for c in obs}
    matching={(c["scene"],c["track"],c["a"]) for c in hist.values()}
    archive=load(ROOT/"results/archive.json")["historical"]
    req={r["id"]:r for r in load(path/(section+"-requests.json"))}
    rivals={}
    for name,s in ds.items():
        index=defaultdict(list)
        for tid,t in s["truth"].items():
            for i,v in t.items():
                if v[1].startswith("vehicle."):
                    index[i].append((tid,v[0]))
        rivals[name]=index
    episodes=[]; stage=[]; frames=[]; timings=defaultdict(list); warm=[]
    for record in records(path/(section+"-predictions.jsonl.gz")):
        c=req[record["id"]]; s=ds[c["scene"]]; t=s["truth"][c["track"]]
        a=c["a"]; token=c["track"]; f=s["frames"]; bb=c["b"]; id=c["id"]
        groups=[]
        if section=="pairs":
            groups=["all_adjacent", "points_"+bins(t[bb][3])]
            if id in obs_ids:
                groups.append("observable")
            if math.dist(t[a][0][0][:2],t[bb][0][0][:2])<.10:
                groups.append("near_static")
        elif section=="roll":
            groups=["historical50" if id in hist else "cold_sample"]
        else:
            groups=[c["panel"]]
            if (c["scene"],token,a) in matching and c["panel"]=="I-history":
                groups.append("historical_overlap50")
        hold_ok=grade(t[a][0],t[a+1][0])["ok"] if a+1 in t else False
        for arm,items in record["modes"].items():
            rows=items["rows"] if isinstance(items,dict) else items
            if isinstance(items,dict) and "ms" in items:
                timings[arm].append([items["ms"],items["reads"]])
            vals=[]; incident=0; prev_rival=None; prev_frame=-1
            for row in rows:
                i=row.get("frame",row.get("f")); reference=t[i][0] if i in t else None
                b=row["box"]; m=grade(b,reference)
                rival=None
                if reference and b and m["iou"]<.70:
                    potential=[(grade(b,rx)["iou"],rid) for rid,rx in rivals[c["scene"]][i] if rid!=token and math.dist(b[0],rx[0])<5]
                    overlap,key=max(potential,default=(0,None))
                    rival=key if overlap>.25 and overlap>m["iou"] else None
                new_incident=bool(rival and (rival!=prev_rival or i!=prev_frame+1))
                incident+=new_incident
                prev_rival=rival;prev_frame=i
                diag=row.get("diag",{})
                v=dict(id=id,arm=arm,frame=i,offset=i-a,seconds=(f[i]["ts"]-f[a]["ts"])/1e6,geometry=b,ref=reference,**m,
                       rival=rival,rival_start=new_incident,post=i>max(t),state=row.get("state",diag.get("state")),reason=diag.get("reason"),
                       support=diag.get("support"),latest=row.get("latest"),scene=c["scene"],track=token,
                       log=c["log"],condition=c.get("condition","clean"),groups=groups)
                if section=="roll" and id in hist and arm=="T2" and i==a+1:
                    frozen=archive[id]["old"]
                    assert all(math.dist(x,y)<1e-8 for x,y in zip(v["geometry"],frozen["box"])),(v,frozen)
                    assert (diag.get("reason") or diag.get("state"))==(frozen.get("reason") or frozen.get("state"))
                if i==a+1 and row.get("audit") is not None and reference is not None:
                    raw=row["audit"]
                    stages=needs(c["anchors"][str(a)],raw,reference)
                    cropped=raw.get("used_roi",[])
                    inside=0
                    if cropped:
                        xyz=np.asarray(cropped)-reference[0]
                        local=Rotation.from_quat(reference[2],scalar_first=True).inv().apply(xyz)
                        dims=np.asarray(reference[1])[[1,0,2]]
                        inside=int(((abs(local)<=dims/2).all(axis=1)).sum())
                    cause=choose_cause(v,stages,archive[id]["bound"] if arm=="T2" else None,raw.get("after_height"))
                    for name,d in [("crop",dict(raw=raw.get("raw"),xy=raw.get("crop_xy"),after_height=raw.get("after_height"),
                                              gt_inside_subsample=inside,native_gt_pts=t[i][3])),*stages,
                                   ("emission",dict(strict=v["ok"],reason=v["reason"],accepted=diag.get("state") in ("observed","reacquired"),
                                                    support=v["support"],cause=cause))]:
                        stage.append(dict(id=id,arm=arm,frame=i,stage=name,**d))
                vals.append(v)
            for i in (1,4,8,16):
                available=[v for v in vals if v["offset"]<=i]
                if section!="intervals":
                    eligible=len(available)==i and all(v["ref"] is not None for v in available)
                    if eligible:
                        episodes.append(dict(id=id,arm=arm,log=c["log"],condition=c.get("condition","clean"),groups=groups,
                          panel=f"prefix{i}",ok=all(v["ok"] for v in available),track=token,
                          pointwise=available[-1]["ok"],accepted=vals[0]["state"] in ("observed","reacquired"),hold_ok=hold_ok,
                          rival_frames=sum(bool(v["rival"]) for v in available),
                          rival_events=sum(v["rival_start"] for v in available)))
            if section=="intervals":
                assert record["endpoints"]==[c["anchors"][str(a)],c["anchors"][str(bb)]]
                bad=[v for v in vals if not v["ok"]]
                worst=min(vals,key=lambda v:v["iou"])
                episodes.append(dict(id=id,arm=arm,log=c["log"],condition=c["condition"],groups=groups,panel=f"gap{bb-a}",
                      ok=not bad,interiors=len(vals),strict=sum(v["ok"] for v in vals),first_bad=bad[0]["frame"] if bad else None,
                      worst=worst["frame"],min_iou=worst["iou"],corrections=len(bad),track=token,tag=c["tag"],
                      rival_events=incident,rival_frames=sum(bool(v["rival"]) for v in vals),
                      changed=sum(v["state"]=="agreement" for v in vals)))
            if section=="pairs":
                v=vals[0]
                episodes.append(dict(id=id,arm=arm,log=c["log"],condition="clean",groups=groups,panel="first_pair",
                     ok=v["ok"],track=token,pointwise=v["ok"],accepted=v["state"] in ("observed","reacquired"),
                     rival_frames=int(bool(v["rival"])),rival_events=int(v["rival_start"]),hold_ok=hold_ok))
            frames.extend(vals)
        for algorithm,forecast in record.get("warm",{}).items():
            origin=a+4
            for method,pp in forecast.items():
                for i,(b,r) in pp.items():
                    i=int(i)
                    ref=t[i][0] if i in t else None
                    warm.append(dict(id=id,tracker=algorithm,method=method,offset=i-origin,frame=i,box=b,ref=ref,
                                      post=i>max(t),**grade(b,ref),origin=origin,log=c["log"]))
    with gzip.open(path/(section+"-scores.jsonl.gz"),"wt") as fd:
        for v in frames: fd.write(json.dumps(v,separators=(",",":"))+"\n")
    dump(path/(section+"-episodes.json"),episodes)
    dump(path/(section+"-summary.json"),aggregate(episodes))
    runtime={k:dict(n=len(v),ms=np.quantile(np.array(v)[:,0],[.50,.95]).tolist(),
                    reads=np.quantile(np.array(v)[:,1],[.50,.95]).tolist()) for k,v in timings.items()}
    dump(path/(section+"-timing.json"),runtime)
    if stage:
        dump(path/"first-stage-ledger.json",stage)
    if warm:
        dump(path/"sensor-warm-scores.json",warm)
    print(section,len(episodes),len(frames),len(stage))

def aggregate(rows):
    by=defaultdict(list)
    for r in rows:
        for g in r["groups"]:
            by[g,r["panel"],r["condition"]].append(r)
    out=[]
    for (group,panel,condition),arms in by.items():
        for view in ("all","exclude0103"):
            data=defaultdict(dict)
            for r in arms:
                if view=="all" or r["log"]!=EXPOSED:
                    data[r["arm"]][r["id"]]=r
            rng=np.random.default_rng(20261213)
            for arm,rr in data.items():
                arr=list(rr.values())
                per=defaultdict(list)
                for t in arr:
                    per[t["track"]].append(t["ok"])
                row=dict(group=group,panel=panel,condition=condition,view=view,arm=arm,n=len(arr),strict=sum(t["ok"] for t in arr),
                         track_average=float(np.mean([np.mean(t) for t in per.values()])),tracks=len(per),
                         pointwise=sum(t.get("pointwise",0) for t in arr),accepted=sum(t.get("accepted",0) for t in arr),
                         accepted_strict=sum(t.get("accepted",False) and t["ok"] for t in arr),
                         rival_frames=sum(t.get("rival_frames",0) for t in arr),rival_events=sum(t.get("rival_events",0) for t in arr),
                         changed=sum(t.get("changed",0) for t in arr))
                row["comparisons"]={}
                for ref in ("hold","T2","auto","B0-multi","Combined"):
                    if ref==arm or ref not in data: continue
                    other=data[ref]
                    logs=defaultdict(lambda:[0,0]); gain=loss=0
                    for i,v in rr.items():
                        delta=int(v["ok"])-int(other[i]["ok"])
                        gain+=delta>0;loss+=delta<0
                        logs[v["log"]][0]+=delta
                        logs[v["log"]][1]+=1
                    l=np.array(list(logs.values()))
                    batch=l[rng.integers(len(l),size=(2000,len(l)))].sum(axis=1)
                    row["comparisons"][ref]=dict(gained=gain,lost=loss,logs=dict(logs),ci_pct=(np.quantile(batch[:,0]/batch[:,1],[.025,.975])*100).tolist())
                out.append(row)
    return out

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("section",choices=("pairs","roll","intervals"))
    p.add_argument("--out",type=Path,default=ROOT/"results")
    a=p.parse_args()
    evaluate(a.section,a.out)

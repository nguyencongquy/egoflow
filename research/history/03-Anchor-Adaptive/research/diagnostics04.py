"""Aggregate secondary outcomes and diagnose named failures without tuning."""
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile
import gzip
import hashlib
import json
import math
import sqlite3

import numpy as np
import pandas as pd

from adaptive04 import local, read_scan
from geometry import predict
from io_data import ROOT, dump, mini, special_cases
from n1_02b.contract import yaw_from_quat
from verify04 import rows


def matched_review(out):
    d=pd.DataFrame(rows(out/"long-review-outcomes.jsonl.gz"))
    methods=sorted(d.policy.unique())
    report={}
    key=["track","scene","start"]
    for noise, k in d.groupby("condition"):
        report[noise]={}
        for step,subset in k.groupby("round"):
            common=subset.groupby(key).filter(lambda x:len(x)==len(methods))
            results={}
            for method, v in common.groupby("policy"):
                v=v.set_index(key)
                mid=common[common.policy=="midpoint"].set_index(key)
                delta=(v.residual-mid.residual).groupby(v.log).sum().to_numpy()
                boot=delta[np.random.default_rng(20261213).integers(len(delta),size=(2000,len(delta)))].sum(axis=1)
                results[method]=dict(checks=int(len(v)*step),episodes=len(v),insertions=int(v.added.sum()),
                   initial=int(v.before.sum()),residual=int(v.residual.sum()),outside_harm=int(v.outside_harm.sum()),
                   delta_vs_mid=int(delta.sum()),cluster_delta_ci=np.quantile(boot,[.025,.975]).tolist(),
                   loo_residual_delta=(delta.sum()-delta).tolist())
            report[noise][str(step)]=results
        # Freeze episode order by seed and consume until a common count of actual insertions.
        finish=k.groupby([*key,"policy"]).tail(1)
        target=int(finish.groupby("policy").added.sum().min())
        report[noise]["equal_anchors"]={}
        identity=finish[key].drop_duplicates().itertuples(index=False,name=None)
        order=sorted(identity,key=lambda k:hashlib.sha256(("20261213"+str(k)).encode()).digest())
        initial=int(k.groupby(key).before.first().sum())
        for method,g in k.groupby("policy"):
            found={i:part.sort_values("round") for i,part in g.groupby(key)}
            n=checks=gain=0
            for i in order:
                if n>=target:
                    break
                if i not in found:
                    continue
                part=found[i]
                best=None
                for r in part.itertuples():
                    checks+=1
                    best=r
                    if n+r.added>=target:
                        break
                if best is not None:
                    n+=best.added
                    gain+=best.before-best.residual
            report[noise]["equal_anchors"][method]=dict(insertions=n,checks=checks,initial=initial,residual=initial-gain)
    return report


def fitting():
    with ZipFile(ROOT.parent/"EgoFlow-Fitting-Research.zip") as package:
        raw=pd.read_csv(package.open("EgoFlow-Fitting-Research/benchmark/baseline/fit-frames.csv"))
    prior=ROOT.parent/"EgoFlow-LiDAR-Research-20261213T0145+0700"/"results"
    d=pd.read_csv(prior/"paired-frames.csv.gz",low_memory=False)
    names=[k for k in d.variant.dropna().unique() if "fit" in k.lower()]
    pick=d[(d.variant=="B-track") & (d.scope=="mini")]
    losses=pick[pick.delta < -1e-6]
    e={"archived_rows":len(raw),"archived":{}, "fit_rows":{},"track_losses":len(losses),
       "track_near_static_losses":int(losses.groups.str.contains("stationary",case=False).sum())}
    for arm,v in raw.groupby("arm"):
        accepted=v[v.accepted]
        e["archived"][arm]=dict(rows=len(v),accepted=len(accepted),worse=int((accepted.change < -1e-6).sum()))
    for key in names:
        for base,v in d[(d.variant==key)&(d.scope=="mini")].groupby("baseline"):
            e["fit_rows"][key+"/"+base]=dict(n=len(v),worse=int((v.delta < -1e-6).sum()))
    bus=pd.read_csv(prior/"0916-by-frame.tsv",sep="\t")
    e["bus_track_F6_F10"]=bus[(bus.condition=="bus-one")&(bus.task=="track")&(bus.arm=="B-track")&
                              bus.frame.isin([6,10])].to_dict("records")
    # pandas represents absent metrics with NaN. Use null in the exported audit.
    return json.loads(json.dumps(e).replace("NaN","null"))


def named_sensor(out):
    ds=mini({"scene-0103","scene-0916"})
    det={r["id"]:r for r in rows(out/"adaptive-decisions.jsonl.gz") if r["condition"]=="manual"}
    result={}
    for c in special_cases(ds):
        r=det[c["id"]]
        scene=ds[c["scene"]]
        truth=scene["truth"][c["track"]]
        left,right=c["left"],c["right"]
        data=[]
        for i in range(left,right+1):
            frame=scene["frames"][i]
            points=read_scan(scene["root"],frame)
            if points is None or i not in truth:
                continue
            p=r["prior"][i-left]
            a=truth[i][0]
            def crop(box):
                c,d,q=box
                t=points-c
                xy=local(t[:,:2],yaw_from_quat(q))
                return int(((abs(xy)<=np.array(d)[[1,0]]/2).all(axis=1)&(abs(t[:,2])<=d[2]/2)).sum())
            neighbor=[]
            for tid,t in scene["truth"].items():
                if tid!=c["track"] and i in t and t[i][1].startswith("vehicle."):
                    neighbor.append(math.dist(p[0],t[i][0][0]))
            data.append(dict(frame=i,auto_support=crop(p),reference_support=crop(a),auto_center_error=math.dist(p[0],a[0]),
                 nearest_neighbor_center=min(neighbor,default=None),candidate_count=len(r["diagnostics"].get("candidates",[[]]*(right-left+1))[i-left]),
                 lidar_minus_sample_ms=(frame["lidar_ts"]-frame["ts"])/1000,
                 ref_speed_m_s=None if i==left or i-1 not in truth else math.dist(truth[i-1][0][0],a[0])/
                                      ((frame["ts"]-scene["frames"][i-1]["ts"])/1e6)))
        d=r["diagnostics"]
        result[c["id"]]=dict(reason=d["reason"],margin=d.get("margin"),selected_support=d.get("support"),
            seen_path=d.get("path"),other_path=d.get("alternate"),direction=d.get("direction_agreement"),frames=data,
            requested="auto",executed=r["curve"],left=left,right=right)
    return result


def schedules(out):
    d=pd.read_csv(out/"jump-by-track.csv")
    base=pd.DataFrame(rows(ROOT/"full/rollout-A.jsonl"))
    base=base.rename(columns={"case_start":"start","total":"n","auto_ok":"ok","overshoot":"overshoots","pass_edges":"whole","count_edges":"nonempty"})
    k=["condition","policy","log","n","ok","anchors","edit","jumps","overshoots","whole","nonempty"]
    view=pd.concat([d[k],base.loc[base.policy.isin(["frames-6","speed-yaw"]),k]])
    view.groupby(["condition","policy","log"]).sum().to_csv(out/"schedules-by-log.csv")
    return view.drop(columns="log").groupby(["condition","policy"]).sum().reset_index().to_dict("records")


def anchors(out):
    d=pd.DataFrame(json.loads((out/"anchor-summary.json").read_text()))
    counts=["segments","required","predictions","passes","actions","gain","false_warning","good_anchors","missed_bad","bad_anchors"]
    for k in counts:
        d[k]=d[k].fillna(0).astype(int)
    return d.groupby(["manual","axis","arm"])[counts].sum().reset_index().to_dict("records")


if __name__=="__main__":
    dest=ROOT/"results"
    dump(dest/"named-sensor-diagnostic.json",named_sensor(dest))
    dump(dest/"retrospective-fitting-audit.json",fitting())
    dump(dest/"work-schedules.json",schedules(dest))
    dump(dest/"review-matched-budgets.json",matched_review(dest))
    dump(dest/"anchor-by-axis.json",anchors(dest))

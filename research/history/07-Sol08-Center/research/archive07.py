"""Replay and audit SOL06 cohort without using evaluator flags for inference."""
from collections import Counter, defaultdict
import math
from pathlib import Path
from archive06 import records
from io_data import ROOT,load,dump,mini
from sensors07 import SweepIndex
S06=ROOT.parent/"EgoFlow-Sol06-Forward-Interpolation-20261213T045513+0700"

def cohorts(ds):
    previous={c["id"]:c for c in load(S06/"results/full/requests.json")}
    chosen={}; observable=[]; universe=[]; hist={}
    cold=[r for r in previous.values() if r["panel"]=="cold" and r["condition"]=="clean"]
    for r in cold:
        t=ds[r["scene"]]["truth"][r["track"]]; a=r["a"]
        if a+16<=r["b"] and all(i in t for i in range(a,a+17)):
            hist[r["id"]]=r
            if max(math.dist(t[a][0][0][:2],t[i][0][0][:2]) for i in range(a+1,a+17))>=2:
                chosen[r["id"]]=r
    assert len(hist)==205 and len(chosen)==50
    for name,sc in ds.items():
        for tid,t in sc["truth"].items():
            for a,v in sorted(t.items()):
                if a+1 not in t or v[1]!="vehicle.car" or t[a+1][1]!="vehicle.car":
                    continue
                s=math.dist(v[0][0][:2],t[a+1][0][0][:2])
                r=dict(scene=name,track=tid,a=a,b=a+1,log=sc["log"],box=v[0],id=f"{name}/{tid}/{a}")
                universe.append(r)
                if s>=.5 and v[3]>=12 and t[a+1][3]>=12:
                    observable.append(r)
    assert len(observable)==602
    return previous,chosen,observable,universe

def main():
    ds=mini()
    _,chosen,obs,uni=cohorts(ds)
    pairs={}; tab=Counter(); reasons=Counter()
    for r in records(S06/"results/full/predictions.jsonl.gz"):
        if r["id"] not in chosen:
            continue
        row=chosen[r["id"]]; sc=ds[row["scene"]]; a=row["a"]; t=sc["truth"][row["track"]]
        old=r["modes"]["T"]["Track"][0]
        left,right=t[a][0][0],t[a+1][0][0]
        dx,dy=[abs(x-y) for x,y in zip(left[:2],right[:2])]
        reach=math.hypot(max(0,dx-2.101),max(0,dy-2.101))
        causes=[reach>.30,t[a+1][3]<12,t[a+1][3]==0,t[a][3]>=12 and t[a+1][3]>=12]
        why=old.get("reason",old["state"])
        tab[tuple(causes[:3])]+=1; reasons[why]+=1
        pairs[r["id"]]=dict(**row,old=old,bound=reach,support0=t[a][3],support1=t[a+1][3],step=math.hypot(dx,dy))
    rows=[r for r in records(S06/"results/full/frame-scores.jsonl.gz") if r["id"] in chosen and r["mode"]=="T" and r["method"]=="Track" and r["h"]==1]
    assert sum(r["ok"] for r in rows)==4 and sum(r["xy"]>.3 for r in rows)==46
    assert sum(v["bound"]>.30 for v in pairs.values())==34
    assert sum(v["support1"]==0 for v in pairs.values())==24
    assert sum(v["support1"]<12 for v in pairs.values())==42
    sw=SweepIndex(); count=sw.inspect()
    for p in pairs.values():
        f=ds[p["scene"]]["frames"]; a=p["a"]
        p["sweeps"]=len(sw.between(f[a]["sample"],f[a+1]["sample"]))-1
    dump(ROOT/"results/archive.json",dict(historical=pairs,first_pass=4,states=reasons,
        cross_tab=[dict(unreachable=k[0],lt12=k[1],zero=k[2],n=v) for k,v in sorted(tab.items())],sweep_inventory=count,
        adjacent={"all":len(uni),"observable":len(obs),"cars":len({(p["scene"],p["track"]) for p in obs}),
                  "scenes":len({p["scene"] for p in obs}),
                  "step2":sum(math.dist(ds[p["scene"]]["truth"][p["track"]][p["a"]][0][0][:2],
                                         ds[p["scene"]]["truth"][p["track"]][p["b"]][0][0][:2])>=2 for p in obs)}))

if __name__=="__main__":
    main()

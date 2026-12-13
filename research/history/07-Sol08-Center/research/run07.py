"""Generate sealed pair/start/segment outputs. Labels are joined in evaluate07."""
import argparse,gzip,hashlib,json
from time import perf_counter
from pathlib import Path

import numpy as np

from archive07 import cohorts,S06
from archive06 import records
from io_data import ROOT,mini,dump,load
from sensors07 import SweepIndex
from motion06 import forecasts,expand
from tracker07 import walk,long_candidate
from n1_02b.contract import yaw_from_quat
from math import cos,sin

def encode(x):
    if isinstance(x,np.generic):
        return x.item()
    if isinstance(x,np.ndarray):
        return x.tolist()
    raise TypeError(type(x))

def run(section,out,small=False):
    ds=mini()
    previous,hist,observable,universe=cohorts(ds)
    native={k:{a:s[a] for a in ("frames","root")} for k,s in ds.items()}
    timeline=SweepIndex()
    out.mkdir(exist_ok=True,parents=True)
    if section=="pairs":
        jobs=universe
        for p in jobs:
            p["b"]=p["a"]+1
        if small:
            jobs=sorted(jobs,key=lambda p:hashlib.sha256(p["id"].encode()).digest())[:10]
    elif section=="roll":
        static=[r for r in previous.values() if r["panel"]=="cold" and r["id"] not in hist]
        ref50=set(hist)
        more=sorted(static,key=lambda p:hashlib.sha256(p["id"].encode()).digest())[:24]
        # Cold starts plus predeclared reference-matched control inputs.
        jobs=[*hist.values(),*more]
    else:
        jobs=[v for v in previous.values() if v["panel"].startswith("I-")]
        if small:
            jobs=[v for v in jobs if v["panel"]=="I-named"]
    dump(out/(section+"-requests.json"),jobs)
    old_path=S06/"results/full/predictions.jsonl.gz"
    if section=="intervals":
        index={r["id"]:r["modes"]["I"] for r in records(old_path) if "I" in r["modes"]}
    else:
        index={}
    with gzip.open(out/(section+"-predictions.jsonl.gz"),"wt",compresslevel=3) as file:
        for ix,p in enumerate(jobs):
            start=perf_counter()
            sc=native[p["scene"]]; a,b=p["a"],p["b"]
            frames=sc["frames"][a:b+1]
            box=p["box"] if section=="pairs" else p["anchors"][str(a)]
            r=dict(id=p["id"],modes={})
            if section=="intervals":
                old=index[p["id"]]
                end=p["anchors"][str(b)]
                r["modes"]={k:old[k] for k in ("linear","auto","B0-multi","B4","Combined")}
                r["modes"]["Bilateral"]=(long_candidate(sc,frames,box,end,old["Combined"]) if p["category"]=="vehicle.car"
                                         else [dict(frame=q["f"],box=q["box"],state="class_ineligible") for q in old["Combined"]])
                r["endpoints"]=[box,end]
            else:
                debug=section=="roll" and p["id"] in hist
                for m in ("T2","B1","T20","T20-time","isotropic") if section=="pairs" else ("T2","B1","T20","T20-time"):
                    t=perf_counter()
                    s,sweeps,n=walk(sc,frames,box,m,timeline,trace=debug)
                    r["modes"][m]=dict(rows=s,intermediate=sweeps,reads=n,ms=(perf_counter()-t)*1000)
                r["modes"]["hold"]=dict(rows=[dict(frame=f["idx"],box=box) for f in frames[1:]])
                if section=="roll":
                    yaw=yaw_from_quat(box[2])
                    r["modes"]["heading"]=dict(rows=[dict(frame=f["idx"],box=expand(box,
                       [box[0][0]+4*(f["ts"]-frames[0]["ts"])/1e6*cos(yaw),box[0][1]+4*(f["ts"]-frames[0]["ts"])/1e6*sin(yaw),box[0][2]]))
                       for f in frames[1:]])
                    warm={}
                    for mode in ("T2","B1","T20-time"):
                        eligible=[(q["frame"],sc["frames"][q["frame"]]["ts"],q["trusted"]) for q in r["modes"][mode]["rows"]
                                  if q["trusted"] and q["frame"]<=a+4]
                        if not eligible or eligible[-1][0]!=a+4:
                            continue
                        k=a+4
                        hist_prefix=[(a,frames[0]["ts"],box),*eligible]
                        offsets=[(f["idx"],f["ts"]) for f in sc["frames"][k+1:min(k+17,len(sc["frames"]))]]
                        warm[mode]=forecasts(hist_prefix,offsets)
                    r["warm"]=warm
            r["ms"]=(perf_counter()-start)*1000
            file.write(json.dumps(r,default=encode,separators=(",",":"),allow_nan=False)+"\n")
            if ix%250==0:
                print(ix,len(jobs),flush=True)
    print("sealed",section,len(jobs),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("section",choices=("pairs","roll","intervals"))
    p.add_argument("--out",type=Path,default=ROOT/"results")
    p.add_argument("--small",action="store_true")
    a=p.parse_args()
    run(a.section,a.out,a.small)

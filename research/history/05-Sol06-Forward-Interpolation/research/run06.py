"""Freeze request ledger; run isolated inference without evaluator labels."""
import argparse
from collections import defaultdict
from functools import lru_cache
import gzip,hashlib,json,math
from pathlib import Path
from time import perf_counter

from io_data import ROOT,dump,load,mini,noise,special_cases
from motion06 import forecasts,stream
from interpolation06 import interpolate
from archive06 import history,records


def build(ds):
    rows=[]
    def append(panel,condition,scene,tid,a,b,known,category,tag=None):
        ident = hashlib.sha256(f"{panel}|{condition}|{scene}|{tid}|{a}|{b}".encode()).hexdigest()[:16]
        o=ds[scene]
        rows.append(dict(id=ident,panel=panel,condition=condition,scene=scene,log=o["log"],track=tid,
                         a=a,b=b,anchors=known,category=category,tag=tag))
    for r in history(ds):
        l=r["left"]; scene=r["scene"]; token=r["track"]
        tr=ds[scene]["truth"][token]
        for g in r["edges"]:
            b=l+g
            anchors={i:tr[i][0] if r["condition"]=="clean" else noise(tr[i][0],scene+r["handle"],i) for i in (l,b)}
            append("I-history",r["condition"],scene,token,l,b,anchors,"vehicle.car",r["span"])
    for c in special_cases(ds):
        append("I-named","reference_seeded" if c["id"]=="0655" else "catalog_or_historical_manual",
               c["scene"],c["track"],c["left"],c["right"],c["anchors"],c["category"],c["id"])
    controls={"scene-0916-14","stress-scene-0103-6346de1c47-15-16","scene-0757-08",
              "stress-scene-0103-dce1fda2d7-9-16","stress-scene-0103-3620feb00d-18-12"}
    prev=ROOT.parent/"EgoFlow-Adaptive-Viterbi-20261213T041035+0700"/"results/full/predictions.jsonl.gz"
    for r in records(prev):
        if r["case"] in controls and r["condition"] in ("clean","noise","stress_clean","stress_noise"):
            append("I-control",r["condition"],r["scene"],r["track"],r["a"],r["b"],
                   {r["a"]:r["prior"][0],r["b"]:r["prior"][-1]},r["category"],r["case"])
    for scene,s in ds.items():
        last=len(s["frames"])-1
        for track,tr in s["truth"].items():
            a=min(tr)
            if tr[a][1]!="vehicle.car" or a==last:
                continue
            b=min(a+20,last)
            append("cold","clean",scene,track,a,b,{a:tr[a][0]},"vehicle.car")
            app=[a,a+2,a+4]
            if a+4<last and all(i in tr for i in app):
                append("warm","clean",scene,track,a+4,min(a+24,last),{i:tr[i][0] for i in app},"vehicle.car")
                append("warm","noise",scene,track,a+4,min(a+24,last),{i:noise(tr[i][0],scene+track,i) for i in app},"vehicle.car")
            if a+16<last and a+16 in tr and all(i in tr for i in range(a,a+17)):
                append("restart","clean",scene,track,a+16,min(a+36,last),{i:tr[i][0] for i in (a,a+16)},"vehicle.car")
    return rows


def infer(request,scene,extended):
    a,b=request["a"],request["b"]
    f=scene["frames"]
    # Explicit projection from request data. No case name, lifetime or instance token in geometry interfaces.
    endpoint={int(k):v for k,v in request["anchors"].items()}
    frames=f[a:b+1]
    if request["panel"].startswith("I-"):
        out=interpolate(frames,scene["root"],request["category"],endpoint[a],endpoint[b],extended)
        last_sensor=frames[-1]["lidar_ts"]
        return dict(I={k:[dict(f=a+i,box=x,read_until=(last_sensor if k not in ("linear","auto","hermite") and
                         not v[i].get("state","").endswith("ineligible") else None),diag=v[i])
                           for i,x in enumerate(p) if i not in (0,len(p)-1)] for k,(p,v) in out.items()})
    hist=[(int(i),f[int(i)]["ts"],v) for i,v in sorted(endpoint.items())]
    clock=[(p["idx"],p["ts"]) for p in frames[1:]]
    arms=forecasts(hist,clock)
    pack=dict(P={k:[dict(f=i,box=p,reason=r,read_until=None) for i,(p,r) in value.items()]
                 for k,value in arms.items() if extended or k in ("A","A-uncapped","hold","CV")})
    if extended:
        updated=stream(hist,frames,scene["root"],legacy=True)
        names=("A","hold","S02","Track","Track-Z")
        pack["T"]={}
        for k in names:
            arr=[]
            for i,t in clock:
                if k in ("A","hold"):
                    box,reason=arms[k][i]
                    record=dict(f=i,box=box,reason=reason,read_until=None,state="no_sensor_read")
                else:
                    box,detail=updated[i][k]
                    record=dict(f=i,box=box,read_until=detail.get("latest_sensor_us"),**detail)
                arr.append(record)
            pack["T"][k]=arr
    return pack


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--mode",choices=("smoke","baseline","full"),required=True)
    p.add_argument("--input",type=Path)
    opts=p.parse_args()
    dest=opts.out
    dest.mkdir(exist_ok=False,parents=True)
    ds=mini()
    req=load(opts.input) if opts.input else build(ds)
    if opts.mode=="smoke":
        req=[r for j,r in enumerate(req) if r["panel"]=="I-named" or j%83==0]
    dump(dest/"requests.json",req)
    views={k:{f:s[f] for f in ("frames","root")} for k,s in ds.items()}
    with gzip.open(dest/"predictions.jsonl.gz","wt",compresslevel=4) as out:
        for i,r in enumerate(req):
            start=perf_counter()
            ret=infer(r,views[r["scene"]],opts.mode!="baseline")
            out.write(json.dumps(dict(id=r["id"],modes=ret,ms=(perf_counter()-start)*1000),separators=(",",":"),allow_nan=False)+"\n")
            if i%100==0:
                print(i,len(req),flush=True)
    print("sealed",len(req))

if __name__=="__main__":
    main()

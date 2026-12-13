"""Sealed inference. Scoring and reference joins run in a separate program."""
import argparse,gzip,hashlib,json,math
from pathlib import Path
from time import perf_counter
from archive06 import records
from archive07 import cohorts
from common08 import S07,single
from io_data import ROOT,dump,load,mini
from motion06 import StepTracker,forecasts
from sensors07 import lidar,SweepIndex
from tracker08 import stream,bilateral
from run07 import encode

def short(row):
    raw=row.pop("audit")
    if raw is None:
        return row
    key=raw.get("winner")
    selection=raw.get("selection") or {}
    fields=("legacy_winner","winner","after_height","crop_xy","priors")
    small={k:raw[k] for k in fields if k in raw}
    small["selection"]={k:x for k,x in selection.items() if k!="candidates"}
    if key is not None and "xy" in raw:
        small["winner_xy"]=raw["xy"][key]
        small["winner_yaw"]=raw["yaw"][key]
        parts=selection.get("candidates",{})
        small["winner_parts"]=parts.get(key)
        small["prior_xy"]=raw["priors"][0]
    row["audit"]=small
    return row

def sample_by_f0(ds):
    for name,s in ds.items():
        for tid,t in s["truth"].items():
            for a in sorted(t):
                f=s["frames"][a]
                if t[a][1]!="vehicle.car" or a>=len(s["frames"])-1:
                    continue
                box=t[a][0]
                state=StepTracker([(a,f["ts"],box)],lidar(s,f))
                if state.template is not None and len(state.template)>=16:
                    yield dict(id=f"F0/{name}/{tid}/{a}",scene=name,track=tid,log=s["log"],a=a,b=min(a+20,len(s["frames"])-1),
                               anchors={str(a):box},panel="f0_supported",support0=len(state.template),category=t[a][1])
                    break

def pairs(jobs,views,extras):
    for i,q in enumerate(jobs):
        sc=views[q["scene"]]
        a=q["a"]
        box=q["box"]
        started=perf_counter()
        rank=short(single(sc,sc["frames"][a:a+2],box,"rank",True))
        delay=(perf_counter()-started)*1000
        selection=rank["audit"]["selection"]
        guard=rank
        if selection.get("guard") in ("ambiguous","missing_template"):
            guard=rank|dict(box=box,trusted=None,diag=dict(state="forecast_only",reason="association_guard",
                             support=rank["diag"]["support"]))
        methods=dict(rank=rank,guard=guard)
        if q["id"] in extras:
            for mode in ("rail","fixed"):
                methods[mode]=short(single(sc,sc["frames"][a:a+2],box,mode,True))
        yield dict(id=q["id"],modes=methods,ms=delay)
        if i%500==0: print(i,len(jobs),flush=True)

def rolling(jobs,views,scope):
    timeline=SweepIndex()
    for i,q in enumerate(jobs):
        sc=views[q["scene"]];a=q["a"];b=q["b"]
        clocks=sc["frames"][a:b+1]
        box=q["anchors"][str(a)]
        out={}
        is_historical=q["id"] in scope
        modes=("B1","rank","guard","guard20") if is_historical or q.get("panel")=="cold" else ("B1","guard","guard20")
        for m in modes:
            t=perf_counter()
            use="baseline" if m=="B1" else "guard" if m=="guard20" else m
            rows,reads=stream(sc,clocks,box,use,timeline if m=="guard20" else None,trace=is_historical)
            out[m]=dict(rows=rows,reads=reads,ms=(perf_counter()-t)*1000)
        out["hold"]=dict(rows=[dict(frame=f["idx"],box=box,diag=dict(state="hold")) for f in clocks[1:]],reads=0)
        warm={}
        if a+4<b:
            for m in ("B1","guard","guard20"):
                prior=[(a,clocks[0]["ts"],box)]
                prior.extend((row["frame"],row["clock"],row["trusted"]) for row in out[m]["rows"][:4] if row["trusted"] is not None)
                if prior[-1][0]!=a+4: continue
                schedule=[(f["idx"],f["ts"]) for f in sc["frames"][a+5:min(a+21,len(sc["frames"]))]]
                warm[m]=forecasts(prior,schedule)
        yield dict(id=q["id"],modes=out,warm=warm)
        if i%50==0: print(i,len(jobs),flush=True)

def intervals(jobs,views):
    archived={r["id"]:r["modes"] for r in records(S07/"results/intervals-predictions.jsonl.gz")}
    for i,q in enumerate(jobs):
        t=perf_counter()
        sc=views[q["scene"]];a=q["a"];b=q["b"]
        left=q["anchors"][str(a)];right=q["anchors"][str(b)]
        old=archived[q["id"]]
        new=bilateral(sc,sc["frames"][a:b+1],left,right,old["Bilateral"],q["category"]=="vehicle.car")
        old={k:v for k,v in old.items() if k in ("auto","B0-multi","Combined","Bilateral")}
        yield dict(id=q["id"],modes=old|{"Center-Bilateral":new},endpoints=[left,right],ms=(perf_counter()-t)*1000)
        if i%100==0: print(i,len(jobs),flush=True)

def run(section,small,out):
    ds=mini()
    prior,hist,observable,universe=cohorts(ds)
    views={name:{k:s[k] for k in ("frames","root")} for name,s in ds.items()}
    if section=="pairs":
        jobs=universe
        if small: jobs=sorted(jobs,key=lambda q:hashlib.sha256(q["id"].encode()).digest())[:10]
        extras={r["id"] for r in observable}
        extras.update(sorted((r["id"] for r in jobs),key=lambda rid:hashlib.sha256(rid.encode()).digest())[:256])
        seq=pairs(jobs,views,extras)
    elif section=="roll":
        jobs=[*load(S07/"results/roll-requests.json"),*sample_by_f0(ds)]
        if small: jobs=jobs[:4]
        seq=rolling(jobs,views,hist)
    elif section=="intervals":
        jobs=load(S07/"results/intervals-requests.json")
        if small: jobs=[q for q in jobs if q["panel"]=="I-named"]
        seq=intervals(jobs,views)
    else:
        raise ValueError(section)
    out.mkdir(parents=True,exist_ok=True)
    dump(out/f"{section}-requests.json",jobs)
    with gzip.open(out/f"{section}-predictions.jsonl.gz","wt",compresslevel=4) as fd:
        for row in seq:
            fd.write(json.dumps(row,default=encode,allow_nan=False,separators=(",",":"))+"\n")
    print("sealed",section,len(jobs),flush=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("section",choices=("pairs","roll","intervals"))
    parser.add_argument("--small",action="store_true")
    parser.add_argument("--out",type=Path,default=ROOT/"results")
    args=parser.parse_args()
    run(args.section,args.small,args.out)

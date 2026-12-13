"""Generate immutable geometry-only decisions, then join withheld inputs in evaluator."""
import argparse
from collections import defaultdict
import gzip
import hashlib
import json
import math
from pathlib import Path
from time import perf_counter

import numpy as np
from scipy.spatial.transform import Rotation

import adaptive04 as old
from geometry import predict
from io_data import ROOT, dump, mini, noise, runs
from run_adaptive04 import as_geometry, cases
from lattice05 import make, record_candidate
from viterbi05 import decode, emit, legacy_decode, trace

GAPS=(4,8,12,15,16,18)
ARMS=("A","B0","B0-single","B0-road","B1-quadratic","B1","B2","B3","B4-smooth","B4-gate","B4-Z")


def ordered(s):
    return hashlib.sha256(("20261213:"+str(s)).encode()).digest()


def stress(ds, previous):
    known=defaultdict(list)
    for row in previous:
        if row["condition"]=="clean":
            known[row["track"]].append((row["left"],row["right"]))
    counts=defaultdict(int)
    pools=defaultdict(list)
    for name,s in ds.items():
        for tid,tt in s["truth"].items():
            if tt[min(tt)][1]!="vehicle.car":
                counts["non_car"]+=1
                continue
            windows={}
            for g in GAPS:
                eligible=[(a,a+g) for span in runs(tt) for a in span if a+g<=span[-1]
                          and all(a+g<l or a>r for l,r in known[tid])]
                if eligible:
                    windows[g]=min(eligible,key=lambda p:ordered((tid,*p)))
            if windows:
                pools[s["log"]].append((bool(known[tid]),ordered(tid),name,tid,windows))
            else:
                counts["no_disjoint_window"]+=1
    out=[]
    for log,pool in sorted(pools.items()):
        pool=sorted(pool)
        chosen=set()
        for g in GAPS:
            available=[r for r in pool if r[3] not in chosen and g in r[4]]
            for intersect,_,name,tid,win in available[:3]:
                left,right=win[g]
                tt=ds[name]["truth"][tid]
                an={i:tt[i][0] for i in (left,right)}
                record=dict(id=f"stress-{name}-{tid[:10]}-{left}-{g}",scene=name,track=tid,left=left,right=right,
                            category="vehicle.car",anchors=an,condition="stress_clean",overlap_instance=intersect)
                out.append(record)
                out.append(record|dict(condition="stress_noise",anchors={i:noise(b,name+tid,i) for i,b in an.items()}))
                chosen.add(tid)
                counts[f"selected_gap_{g}"]+=1
        counts["unused_eligible"]+=len(pool)-len(chosen)
    return out,dict(counts)


def perturb(ds, previous):
    p=[r for r in previous if r["condition"]=="clean"]
    for case in sorted(p,key=lambda r:ordered(r["track"]))[:24]:
        for cond,changes in (("left_only",(.30,0,0)),("right_only",(0,.30,0)),
                             ("shared_bias",(.30,.30,0)),("yaw_only",(0,0,math.radians(6)))):
            anchors={}
            for j,(k,b) in enumerate(sorted(case["anchors"].items())):
                r=Rotation.from_quat(b[2],scalar_first=True)
                vec=r.apply((0,changes[j],0))
                q=(Rotation.from_rotvec((0,0,changes[2]))*r).as_quat(scalar_first=True)
                anchors[k]=[list(np.asarray(b[0])+vec),b[1],list(q)]
            yield case|dict(condition=cond,anchors=anchors)


def prepare(case, scene):
    a,b=case["left"],case["right"]
    sensor={k:v for k,v in scene.items() if k in ("frames","root","token")}
    p,diag=predict(sensor,"target",case["category"],a,b,case["anchors"][a],case["anchors"][b])
    return sensor,[case["anchors"][a],*map(as_geometry,p),case["anchors"][b]],diag


def named_paths(layer,t):
    zeros=(0,)*len(layer)
    base=old.pair_paths(layer,t)
    local=tuple(min(range(len(k)),key=lambda i:k[i].cost) for k in layer)
    with_obs=legacy_decode(layer,t,observed=True)
    def packed(path,cost=None):
        detail=trace(layer,t,path,"legacy")
        total=sum(r["sum"] for r in detail)
        if cost is not None:
            assert math.isclose(total,cost,abs_tol=1e-7)
        return dict(path=path,cost=total,terms=detail)
    result=dict(prior=packed(zeros),local=packed(local),winner=packed(base[0][1],base[0][0]),
                runner=packed(base[1][1],base[1][0]),forced_observed=packed(with_obs[0][1],with_obs[0][0]))
    forced=[]
    for i,k in enumerate(layer[1:-1],1):
        for j,h in enumerate(k[1:],1):
            p=legacy_decode(layer,t,forced=(i,j))[0]
            forced.append(dict(frame_offset=i,id=h.id,marginal=p[0]-base[0][0],**packed(p[1],p[0])))
    return result|dict(forced=forced)


def geometry_run(case,scene,previous=None,named=False):
    start=perf_counter()
    sensor,prior,diag=prepare(case,scene)
    autos=(perf_counter()-start)*1000
    a,b=case["left"],case["right"]
    frames=sensor["frames"][a:b+1]
    category=case["category"]
    st=perf_counter()
    if previous is None:
        baseline,orig=old.solve(frames,prior,sensor["root"],category,use_road=True)
    else:
        assert json.dumps(prior)==json.dumps(previous["prior"])
        baseline,orig=previous["proposals"],previous["diagnostics"]
    elapsed=(perf_counter()-st)*1000
    out={"A":{},"B0":baseline.get("multi",{}),"B0-single":baseline.get("single",{}),"B0-road":baseline.get("multi_road",{})}
    timing=dict(auto=autos,B0=elapsed)
    st=perf_counter()
    data,reason=make(frames,prior,sensor["root"],category,full=named)
    timing["lattices_total"]=(perf_counter()-st)*1000
    decisions={"B0":{"reason":orig["reason"],"path":orig.get("path")}}
    r=dict(case=case["id"],condition=case["condition"],scene=case["scene"],log=scene["log"],track=case["track"],category=category,a=a,b=b,
           prior=prior,timing=timing,curve=diag,decisions=decisions,proposals=out,endpoint_source=case.get("reference_source","nuScenes experimental anchors"),
           endpoints=[frames[0],frames[-1]],review=a+min(range(1,b-a),key=lambda i:(abs(frames[i]["ts"]-(frames[0]["ts"]+frames[-1]["ts"])/2),i)))
    for method in ARMS[4:]:
        out[method]={}
    if data is None:
        r["reason"]=reason
        return r
    r["reason"]="eligible"
    t=data["t"]
    classic,better=data["classic"],data["improved"]
    for i,layer in enumerate(classic):
        before=orig.get("candidates")
        if before:
            assert len(layer)==len(before[i])
            for s,v in zip(layer,before[i]):
                assert np.allclose([s.x,s.y,s.yaw,s.cost],[v[k] for k in ("x","y","yaw","cost")],atol=1e-8,rtol=0),(case["id"],i,s,v)
    def timed(la,mode,action):
        begin=perf_counter()
        p=action()
        assert all(math.isclose(sum(i["sum"] for i in trace(la,t,s,mode)),cost,abs_tol=1e-6) for cost,s in p)
        return p,(perf_counter()-begin)*1000
    q,timing["B1-quadratic"]=timed(classic,"quadratic",lambda:decode(classic,t,"quadratic"))
    v,timing["B1"]=timed(classic,"huber",lambda:decode(classic,t,"huber",top_k=3))
    legacy,timing["B2"]=timed(better,"legacy",lambda:legacy_decode(better,t))
    joint,timing["B3"]=timed(better,"huber",lambda:decode(better,t,"huber",top_k=3))
    ways=[("B1-quadratic",classic,q,"quadratic",False,"legacy",None),
          ("B1",classic,v,"huber",False,"legacy",None),
          ("B2",better,legacy,"legacy",True,"legacy",None),
          ("B3",better,joint,"huber",False,"legacy",None),
          ("B4-smooth",better,joint,"huber",True,"legacy",None),
          ("B4-gate",better,joint,"huber",True,"revised",None),
          ("B4-Z",better,joint,"huber",True,"revised",data["scans"])]
    timing["scan_ms"]=data["scan_ms"]
    timing["legacy_generation_ms"]=sum(f.get("legacy_ms",0) for f in data["ledger"])
    timing["improved_generation_ms"]=sum(f.get("improved_ms",0) for f in data["ledger"])
    for key,h,paths,mode,smooth,gate,scans in ways:
        stamp=perf_counter()
        out[key],decisions[key]=emit(h,paths,t,prior,data["size"],mode,smooth,gate,scans)
        d=decisions[key]
        d.update(winner_cost_terms=trace(h,t,d.get("path"),mode),
                 runner_cost_terms=trace(h,t,d["runner"][1],mode) if d.get("runner") else [])
        timing[key+"-emit"]=(perf_counter()-stamp)*1000
    # Freeze a label-free check of where unsupported tracking or disagreement is largest.
    def ambiguity(i):
        h=better[i]
        pp=decisions["B3"].get("path")
        if pp is None or pp[i]<0:
            return (4.0 if len(h)>1 else 2.0,-abs(t[i]-t[-1]/2),-i)
        r=h[pp[i]]
        competitor=min((np.linalg.norm(r.xy-s.xy) for s in h[1:] if s.id!=r.id),default=5.)
        return (float(np.linalg.norm(r.xy-h[0].xy))+.7/(.3+competitor)+r.tangent,-abs(t[i]-t[-1]/2),-i)
    r["review"]=a+max(range(1,b-a),key=ambiguity)
    r["time"]=t.tolist()
    r["lattice"]={key:[[record_candidate(h,prior[i][0],data["size"],"retained") for h in layer]
                      for i,layer in enumerate(L)] for key,L in (("original",classic),("improved",better))}
    r["stages"]=data["ledger"]
    if named:
        r["legacy_diagnostics"]=named_paths(classic,t)
        one,_=make(frames,prior,sensor["root"],category,scales=(.55,))
        r["one_scale"]= [[record_candidate(h,prior[i][0],one["size"],"retained") for h in layer]
                          for i,layer in enumerate(one["improved"])]
        r["one_scale_timing_ms"]=sum(f.get("improved_ms",0) for f in one["ledger"])
    return r


def read(path):
    with gzip.open(path,"rt") as f:
        yield from map(json.loads,f)


def run(destination,mode):
    destination.mkdir(parents=True,exist_ok=True)
    before=ROOT/"results/before/adaptive-decisions.jsonl.gz"
    prior={(r["id"],r["condition"]):r for r in read(before)}
    ds=mini()
    historical=list(cases(ds,20))
    add,counts=stress(ds,historical)
    selected=[r for r in historical if r["id"] in ("0655","bus","case-03","case-04")] if mode=="named" else [
        *historical,*add,*perturb(ds,historical)]
    dump(destination/"cohort.json",dict(total=len(selected),stress=counts,mode=mode,seed=20261213))
    with gzip.open(destination/"predictions.jsonl.gz","wt",compresslevel=3) as fd:
        for i,case in enumerate(selected):
            r=geometry_run(case,ds[case["scene"]],prior.get((case["id"],case["condition"])),
                           named=case["id"] in ("case-03","case-04"))
            fd.write(json.dumps(r,separators=(",",":"),allow_nan=False)+"\n")
            if i%40==0:
                print(i,len(selected),case["id"],flush=True)
    print("sealed",len(selected),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--mode",choices=("named","full"),required=True)
    a=p.parse_args()
    run(a.out,a.mode)

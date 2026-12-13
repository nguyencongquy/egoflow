"""Post-seal comparisons, archived diagnostic cases, and matched review cost."""
from collections import Counter,defaultdict
import argparse,csv,gzip,json,math
from pathlib import Path
import numpy as np

from archive06 import records
from io_data import ROOT,dump,load,mini
from evaluate06 import score,tuples
from interpolation06 import baseline

def check_baseline(base,full):
    c={}
    for a,b in zip(records(base/"predictions.jsonl.gz"),records(full/"predictions.jsonl.gz"),strict=True):
        assert a["id"]==b["id"]
        for mode,arms in a["modes"].items():
            for k,v in arms.items():
                key=mode+"/"+k
                c[key]=c.get(key,0)+len(v)
                assert v==b["modes"][mode][k]
    return c

def check_history(path):
    d={}
    for r in load(ROOT/"results/historical-panel.json"):
        for gap,e in r["edges"].items():
            d[r["scene"],r["track"],r["condition"],r["left"],int(gap)]=e
    cases={r["id"]:r for r in load(path/"requests.json") if r["panel"]=="I-history"}
    count=0
    reasons=Counter()
    maxabs=0.
    ep={r["id"]:r for r in load(path/"segments.json") if r["panel"]=="I-history" and r["method"]=="auto"}
    h=defaultdict(float)
    for r in records(path/"frame-scores.jsonl.gz"):
        if r["id"] in cases and r["method"]=="auto":
            h[r["id"]]+=r["iou"]
    for r in records(path/"predictions.jsonl.gz"):
        if r["id"] not in cases:
            continue
        c=cases[r["id"]]; g=c["b"]-c["a"]
        e=d[c["scene"],c["track"],c["condition"],c["a"],g]
        s=ep[r["id"]]; a=r["modes"]["I"]["auto"]
        assert s["strict"]==e["ok"] and bool(s["whole"])==e["strict"],(c,s,e)
        w=abs(h[r["id"]]-e["iou_sum"])
        assert w<1e-8,(w,c)
        maxabs=max(maxabs,w)
        if c["condition"]=="clean" and g!=20:
            tag=a[0]["diag"]
            reasons[tag["method_used"]+"/"+str(tag["fallback_reason"])]+=1
        count+=1
    return dict(count=count,iou_sum_max_delta=maxabs,clean_580_method_reasons=reasons)

def matched(path):
    req={r["id"]:r for r in load(path/"requests.json")}
    by=defaultdict(dict)
    result={}
    joined=defaultdict(Counter)
    for r in load(path/"segments.json"):
        k=(r["mode"],r["panel"],r["method"],r["condition"],r["id"])
        by[k[:-1]][r["id"]]=r
    for arm in ("A","CV","Damped","A-uncapped","Track","Track-Z","S02","auto","B4","Combined","Combined-Z"):
        for panel in ("cold","warm","restart","I-history"):
            for cond in ("clean","noise"):
                for mode in ("P","T","I"):
                    group=by.get((mode,panel,arm,cond))
                    if group:
                        result[mode,panel,cond,arm]=group
    for c in req.values():
        if c["panel"]!="I-history" or c["condition"]!="clean" or c["b"]-c["a"]!=16:
            continue
        links={k:[r["id"] for r in req.values() if r["panel"]==k and r["condition"]=="clean" and r["scene"]==c["scene"]
                 and r["track"]==c["track"] and r["a"]==(c["a"] if k=="cold" else c["b"])] for k in ("cold","restart")}
        if not all(links.values()):
            continue
        a=links["cold"][0]; b=links["restart"][0]
        for it,t in (("auto","A"),("B4","S02"),("Combined","Track")):
            left=by["T","cold",t,"clean"][a]
            right=by["T","restart",t,"clean"][b]
            interp=by["I","I-history",it,"clean"][c["id"]]
            d=joined[it,t]
            d["chains"]+=1
            d["whole_I"]+=interp["whole"]
            d["initial16"]+=left["pass16"]
            d["eligible_restart4"]+=right["eligible4"]
            d["I_and_restart4"]+=interp["whole"] and right["pass4"]
            d["all_phases_strict4"]+=left["pass16"] and interp["whole"] and right["pass4"]
            d["matched_ID_confirmed"]=0
    return [dict(I=i,T=t,**v) for (i,t),v in sorted(joined.items())]

def review(path):
    ds=mini()
    req={r["id"]:r for r in load(path/"requests.json")}
    frozen=[]
    for r in records(path/"predictions.jsonl.gz"):
        c=req[r["id"]]
        if c["panel"]!="I-history" or c["b"]-c["a"]!=16:
            continue
        cand=r["modes"]["I"]["Combined"]
        mid=min(cand,key=lambda v:(abs(v["f"]-(c["a"]+c["b"])/2),v["f"]))["f"]
        chosen=max(cand,key=lambda v:(v["diag"].get("xy_distance",-1),-abs(v["f"]-mid),-v["f"]))["f"]
        frozen.append(dict(id=r["id"],midpoint=mid,disagreement=chosen))
    dump(path/"review-frozen.json",frozen)
    count=defaultdict(Counter)
    for z in frozen:
        c=req[z["id"]]
        s=ds[c["scene"]]
        track=s["truth"][c["track"]]
        a,b=c["a"],c["b"]
        left,right=c["anchors"][str(a)],c["anchors"][str(b)]
        for k in ("midpoint","disagreement"):
            m=z[k]; mbox=track[m][0]
            first=baseline(s["frames"][a:m+1],s["root"],c["category"],left,mbox,("auto",))["auto"][0]
            later=baseline(s["frames"][m:b+1],s["root"],c["category"],mbox,right,("auto",))["auto"][0]
            frames=[*zip(range(a+1,m),first[1:-1]),*zip(range(m+1,b),later[1:-1])]
            values=[score(tuples(p),tuples(track[f][0]))["ok"] for f,p in frames]
            count[c["condition"],k].update(interventions=1,required=len(values),strict=sum(values),whole=int(all(values)))
    return [dict(condition=c,method=m,**r) for (c,m),r in sorted(count.items())]

def main(path):
    parity=check_baseline(ROOT/"results/baseline",path)
    d=dict(baseline_parity=parity,history=check_history(path),chain=matched(path),review=review(path))
    dump(path/"validation.json",d)
    print(json.dumps(d,indent=2))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("path",type=Path,nargs="?",default=ROOT/"results/full")
    main(p.parse_args().path)

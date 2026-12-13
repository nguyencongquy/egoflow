"""Freshly regenerate SOL06 reference arms without reaching Studio."""
from collections import Counter
import json, math
from archive06 import records
from archive07 import S06
from io_data import ROOT, dump, load
from motion06 import forecasts
from replay06 import frames_only
from run06 import infer
from run07 import encode

def main():
    out=ROOT/"results"
    scenes=frames_only()
    jobs={r["id"]:r for r in load(out/"intervals-requests.json")}
    cold={r["id"]:r for r in load(out/"roll-requests.json")}
    totals=Counter()
    misses=[]
    for original in records(S06/"results/full/predictions.jsonl.gz"):
        k=original["id"]
        if k in jobs:
            job=jobs[k]
            actual=infer(job,scenes[job["scene"]],True)["I"]
            for arm in ("linear","auto","B0-multi","B4","Combined"):
                totals[arm]+=1
                expected=original["modes"]["I"][arm]
                if json.loads(json.dumps(actual[arm],default=encode))!=expected:
                    max_delta=max(math.dist(xx,yy) for a,b in zip(actual[arm],expected,strict=True)
                                   for xx,yy in zip(a["box"],b["box"],strict=True))
                    misses.append(dict(id=k,arm=arm,max_geometry_delta=max_delta))
        if k in cold:
            job=cold[k]
            frames=scenes[job["scene"]]["frames"]
            a=job["a"]
            clock=[(i,frames[i]["ts"]) for i in range(a+1,job["b"]+1)]
            prepared=forecasts([(a,frames[a]["ts"],job["anchors"][str(a)])],clock)
            for arm in ("A","A-uncapped","hold","CV","Damped"):
                totals["P0/"+arm]+=1
                rows=[dict(f=i,box=b,reason=reason,read_until=None) for i,(b,reason) in prepared[arm].items()]
                assert json.loads(json.dumps(rows,default=encode))==original["modes"]["P"][arm]
    assert all(r["max_geometry_delta"]<1e-8 for r in misses),misses[:5]
    dump(out/"fresh-baselines.json",dict(requests_by_arm=totals,non_exact=misses))

if __name__=="__main__":
    main()

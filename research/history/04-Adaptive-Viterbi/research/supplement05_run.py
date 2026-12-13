"""Run fixed exploratory sensitivity analyses against all recorded baseline arms."""
from collections import Counter, defaultdict
import itertools
import json
import math
from time import perf_counter

import numpy as np
from n1_02b.contract import yaw_from_quat
from io_data import ROOT, dump, mini
from lattice05 import Hyp
from run05 import read
from run_adaptive04 import score
from supplement05 import exact_rival, smooth_joint
from test05 import fixture
from viterbi05 import decode, rot_with_yaw, trace, old


def tests():
    for seed in range(12):
        layers,t=fixture(seed)
        best=decode(layers,t,"huber")[0][1]
        legal=[]
        for mid in itertools.product(*[[-1,*range(1,len(u))] for u in layers[1:-1]]):
            path=(0,*mid,0)
            i=[a for a,x in enumerate(path) if x>=0]
            if not any(v>0 for v in path) or any(t[b]-t[a]>2.25 and b-a>1 for a,b in itertools.pairwise(i)):
                continue
            if not any((v<0)!=(w<0) or (v>=0 and w>=0 and
                np.linalg.norm(layers[j][v].xy-layers[j][w].xy)>.60)
                for j,(v,w) in enumerate(zip(path,best))):
                continue
            legal.append((sum(x["sum"] for x in trace(layers,t,path,"huber")),path))
        actual=exact_rival(layers,t,best)
        expected=min(legal)
        assert np.isclose(actual[0],expected[0],atol=1e-10) and actual[1]==expected[1]
    values=np.array([[0.,0.,12.4],[1.,.1,12.5],[2.,.9,12.6],[3.,.2,12.7]])
    assert np.array_equal(smooth_joint(values,[1.,1.,1.,1.],[0.,.4,1.0,1.55])[[0,-1]],values[[0,-1]])
    print("Exact rival brute-force 12 lattices and fixed endpoints passed")


def reconstruct(row):
    prior=row["prior"]
    if row["reason"]!="eligible":
        return {},{},dict(reason=row["reason"])
    d=row["decisions"]["B3"]
    path=d.get("path")
    if path is None:
        return {},{},dict(reason="no_path")
    t=np.array(row["time"])
    layers=[[Hyp(**{k:h[k] for k in Hyp.__dataclass_fields__}) for h in layer] for layer in row["lattice"]["improved"]]
    stamp=perf_counter()
    competitor=exact_rival(layers,t,path)
    rival_ms=(perf_counter()-stamp)*1000
    margin=competitor[0]-d["best"] if competitor else None
    p=row["proposals"]["B3"]
    exact={} if d["reason"]!="eligible" or (margin is not None and margin<.12) else p
    ids=[i for i,x in enumerate(path) if x>=0]
    chosen=[layers[i][path[i]] for i in ids]
    values=np.column_stack(([x.x for x in chosen],[x.y for x in chosen],np.unwrap([x.yaw for x in chosen])*4))
    sm=smooth_joint(values,[.25 if not x.support else 1. for x in chosen],t[ids])
    joint={}
    if d["reason"]=="eligible":
        for j,i in enumerate(ids[1:-1],1):
            h=chosen[j]
            yaw=sm[j,2]/4
            q=prior[i][2]
            deviation=abs(old.wrap(yaw-yaw_from_quat(q)))
            if h.support<8 or h.cost>=2.4 or deviation>math.radians(40):
                continue
            if np.linalg.norm(sm[j,:2]-np.asarray(prior[i][0][:2]))<.08 and deviation<math.radians(1):
                continue
            joint[str(i)]=[[*sm[j,:2],prior[i][0][2]],prior[i][1],list(rot_with_yaw(q,yaw))]
    detail=dict(reason=d["reason"],rival_margin=margin,rival=competitor,top3_rival=d.get("rival"),rival_ms=rival_ms)
    return exact,joint,detail


def main():
    tests()
    ds=mini()
    output=ROOT/"results/full"
    stats=defaultdict(Counter)
    by_log=defaultdict(Counter)
    import gzip
    with gzip.open(output/"exploratory-predictions.jsonl.gz","wt") as f:
        for r in read(output/"predictions.jsonl.gz"):
            exact,joint,detail=reconstruct(r)
            f.write(json.dumps(dict(id=r["case"],condition=r["condition"],exact=exact,joint=joint,**detail),allow_nan=False)+"\n")
            truth=ds[r["scene"]]["truth"][r["track"]]
            for name,p in (("A",{}),("B0",r["proposals"]["B0"]),("B3",r["proposals"]["B3"]),("B4-smooth",r["proposals"]["B4-smooth"]),
                           ("B3-exact-rival",exact),("B4-joint",joint)):
                v=[score(p.get(str(i),box),truth[r["a"]+i][0],r["category"])
                   for i,box in enumerate(r["prior"][1:-1],1)]
                g=stats[r["condition"],name]
                g.update(boxes=len(v),passes=sum(x["ok"] for x in v),whole=int(all(x["ok"] for x in v)),
                         intervals=1,proposed=len(p))
                by_log[r["condition"],name,r["log"]].update(whole=int(all(x["ok"] for x in v)),intervals=1,passes=sum(x["ok"] for x in v))
    dump(output/"exploratory-summary.json",[dict(condition=c,method=m,**s) for (c,m),s in stats.items()])
    dump(output/"exploratory-by-log.json",[dict(condition=c,method=m,log=l,**s) for (c,m,l),s in by_log.items()])

if __name__=="__main__":
    main()

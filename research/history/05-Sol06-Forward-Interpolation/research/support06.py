"""Audits of inherited references, curve routes and maneuvers."""
from collections import Counter,defaultdict
import csv,json,math
from pathlib import Path
import numpy as np
from archive06 import records
from io_data import ROOT,dump,load,mini

def main():
    path=ROOT/"results/full"
    old=ROOT.parent/"EgoFlow-LiDAR-Research-20261213T0145+0700"/"results"
    keys={}
    for c in load(old/"manifest.json")["cases"]:
        if c["task"]=="track" and c["condition"]=="GT" and c["category"]=="vehicle.car":
            box=c["anchors"][0]; start=box["frame_index"]
            geom=tuple(tuple(box[f]) for f in ("center_xyz","size_wlh","rotation_wxyz"))
            keys[c["scene"],start,geom]=c["key"]
    req={r["id"]:r for r in load(path/"requests.json")}
    controls={}
    strict=defaultdict(lambda:[0,0,0])
    matched={}; max_gap={}; deltas=[]
    route_differences={}
    for r in records(path/"predictions.jsonl.gz"):
        c=req[r["id"]]
        if c["panel"]=="cold":
            key=(c["scene"],c["a"],tuple(map(tuple,c["anchors"][str(c["a"])])))
            if key in keys:
                matched[keys[key]]={str(i["f"]):i for i in r["modes"]["T"]["S02"]}
        if c["panel"]=="I-history" and c["condition"]=="clean" and c["b"]-c["a"]<=16:
            a,b=r["modes"]["I"]["auto"],r["modes"]["I"]["linear"]
            maxd=max(math.dist(x["box"][0],y["box"][0]) for x,y in zip(a,b))
            deltas.append(dict(id=r["id"],gap=c["b"]-c["a"],method=a[0]["diag"]["method_used"],
                               gate=a[0]["diag"]["fallback_reason"],max_center_diff=maxd))
    n=bad=reason_bad=0; worst=0.
    with (old/"B-predictions.jsonl").open() as f:
        for r in map(json.loads,f):
            if r["arm"]!="B-track" or r["case"] not in matched:
                continue
            for i,new in matched[r["case"]].items():
                p=r["boxes"].get(i)
                if not p or "center_xyz" not in p:
                    continue
                arr=[math.dist(new["box"][k],p[field]) for k,field in enumerate(("center_xyz","size_wlh","rotation_wxyz"))]
                worst=max(worst,max(arr))
                n+=1;bad+=max(arr)>1e-7
                why=new["reason"]!=p["reason"]
                reason_bad+=why
                if max(arr)>1e-7 and len(controls)<15:
                    controls[r["case"]+"/"+i]=dict(new=new,old=p,diff=arr)
    out=defaultdict(Counter)
    finals=defaultdict(list)
    for r in load(path/"segments.json"):
        for t in r["tags"]:
            k=(r["mode"],r["panel"],r["condition"],r["method"],t)
            out[k].update(episodes=1,required=r["required"],strict=r["strict"],whole=r["whole"],
                          prefix16=r.get("pass16",0),eligible16=r.get("eligible16",0))
        if r["panel"]=="I-history":
            c=req[r["id"]]
            finals[r["method"],r["condition"],c["scene"],c["a"],c["track"]].append((r["gap"],r["whole"]))
    per_gap=defaultdict(Counter)
    for (m,c,*_), vals in finals.items():
        rightmost=max([g for g,p in vals if p]+[0])
        v=per_gap[m,c]
        v[str(rightmost)]+=1
        v["longer_after_shorter_fail"]+=any(not aok and bok and a<b for a,aok in vals for b,bok in vals)
    paired=[]
    with (old/"paired-summary.tsv").open() as f:
        for r in csv.DictReader(f,delimiter="\t"):
            if r["scope"]=="mini" and r["condition"]=="GT" and r["task"]=="forward" and r["arm"] in ("B-adaptive-cv","B-adaptive-ctrv"):
                paired.append({k:r[k] for k in ("arm","n","common","delta_common","a_predictions","b_predictions")})
    dump(path/"supporting.json",dict(S02_parity=dict(matched_cases=len(matched),matched_frames=n,geometry_mismatch=bad,
         reason_mismatch=reason_bad,worst=worst,examples=controls),S02_common_forward_pairs=paired,
         route_max=deltas,longest_tested_gap=[dict(method=m,condition=c,counts=v) for (m,c),v in per_gap.items()]))
    dump(path/"maneuvers.json",[dict(mode=m,panel=p,condition=c,method=k,tag=t,**v) for (m,p,c,k,t),v in sorted(out.items())])
    print("S02 overlap parity",len(matched),n,bad,reason_bad,worst)
    print("clean routes",Counter(d["method"]+"/"+str(d["gate"]) for d in deltas))
    print("Hermite max differs",max(d["max_center_diff"] for d in deltas if d["method"]=="hermite"))
if __name__=="__main__":
    main()

"""Secondary spatial pruning ablation and case-component diagnostics."""
from collections import Counter,defaultdict
from pathlib import Path
import gzip,hashlib,json,math
import numpy as np
from io_data import ROOT,mini,dump,load
from archive06 import records
from archive07 import cohorts,S06
from run07 import encode
from tracker07 import audit_call,walk
import tracker07
from motion06 import StepTracker,as_box
from sensors07 import lidar,origin
from n1_02b.contract import yaw_from_quat
from lidar_tracking import plane_ground
from evaluate07 import grade

def main():
    ds=mini(); _,hist,_,universe=cohorts(ds)
    source=(ROOT/"candidate/registration07.py").read_text()
    old="    bests=np.argsort(costs)[:5]"
    assert old in source
    alt='''    ordering=np.argsort(costs)
    bests=[]
    for k in ordering:
        if all(float(np.linalg.norm(coarse_xy[k]-coarse_xy[p]))>=1. for p in bests):
            bests.append(k)
        if len(bests)==5:
            break
    bests=np.asarray((bests+[k for k in ordering if k not in bests])[:5])
'''
    ns={}
    exec(compile(source.replace(old,alt),"<spatial-diversity-ablation>","exec"),ns)
    keys=[]
    for p in hist.values():
        a=p["a"]; keys.append((p,p["anchors"][str(a)],"historical50"))
    blind=sorted(universe,key=lambda v:hashlib.sha256(("20261213"+v["id"]).encode()).digest())[:256]
    keys.extend((p,p["box"],"hash256") for p in blind)
    path=ROOT/"results"
    raw=[]
    for p,seed,scope in keys:
        sc=ds[p["scene"]]; a=p["a"]; f=sc["frames"]
        clean={k:sc[k] for k in ("frames","root")}
        for name in ("B1","diverse"):
            original=tracker07.register_box
            try:
                if name=="diverse":
                    tracker07.register_box=ns["register_box"]
                data,_,_=walk(clean,f[a:a+2],seed,"B1",None)
            finally:
                tracker07.register_box=original
            raw.append(dict(id=p["id"],scope=scope,arm=name,value=data[0]))
    with gzip.open(path/"pruning-ablation-predictions.jsonl.gz","wt") as fd:
        for r in raw:
            fd.write(json.dumps(r,default=encode,separators=(",",":"),allow_nan=False)+"\n")
    lookup={p["id"]:p for p,_,_ in keys}
    vals={}
    report=defaultdict(Counter)
    for r in raw:
        p=lookup[r["id"]];ref=ds[p["scene"]]["truth"][p["track"]][p["a"]+1][0]
        v=grade(r["value"]["box"],ref)["ok"]
        vals[r["scope"],r["id"],r["arm"]]=v
        report[r["scope"],r["arm"]].update(n=1,strict=int(v))
    for (scope,k,arm),v in vals.items():
        if arm=="diverse":
            old=vals[scope,k,"B1"]
            report[scope,arm].update(rescued=int(v and not old),broken=int(old and not v))
    dump(path/"pruning-ablation.json",[dict(scope=g,arm=a,**z) for (g,a),z in sorted(report.items())])
    diagnostics=[]
    source={r["id"]:r for r in load(path/"intervals-requests.json") if r["panel"]=="I-named"}
    for row in records(path/"intervals-predictions.jsonl.gz"):
        p=source.get(row["id"])
        if not p or p["tag"] not in ("case-03","case-04"): continue
        truth=ds[p["scene"]]["truth"][p["track"]]
        for name in ("B4","Combined","Bilateral"):
            for v in row["modes"][name]:
                j=v.get("frame",v.get("f")); b=v["box"]; ref=truth[j][0]
                xy=([*ref[0][:2],b[0][2]],b[1],b[2])
                yaw=(b[0],b[1],ref[2])
                zy=([*b[0][:2],ref[0][2]],b[1],b[2])
                joint=(xy[0],b[1],ref[2])
                base=grade(b,ref)
                road=None
                if p["tag"]=="case-04" and base["xy"]<=.30 and base["yaw"]<=5:
                    points=lidar(ds[p["scene"]],ds[p["scene"]]["frames"][j])
                    if points is not None:
                        fit,ok,reason=plane_ground(as_box(b),points,cap=.2)
                        road=dict(accepted=ok,reason=reason,dz=fit["center_xyz"][2]-b[0][2])
                diagnostics.append(dict(case=p["tag"],arm=name,frame=j,geometry=base,gate=v.get("state",v.get("diag",{})),
                    substitutions={k:grade(q,ref) for k,q in (("xy",xy),("yaw",yaw),("z",zy),("xy_yaw",joint))},ground=road))
    dump(path/"named-diagnostics.json",diagnostics)

if __name__=="__main__":
    main()

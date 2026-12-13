"""Run missing moving-50 intervals on matched starts and reuse cached historical outputs."""
from collections import defaultdict
from pathlib import Path
import gzip,hashlib,json
from archive06 import records
from archive07 import cohorts
from evaluate07 import evaluate
from io_data import ROOT,mini,dump,load,noise
from interpolation06 import interpolate
from run07 import encode
from tracker07 import long_candidate

def run():
    ds=mini(); _,hist,_,_=cohorts(ds)
    out=ROOT/"results/moving50"; out.mkdir(exist_ok=True)
    req={(r["scene"],r["track"],r["a"],r["b"],r["condition"]):r for r in load(ROOT/"results/intervals-requests.json")
         if r["panel"]=="I-history"}
    look={(r["scene"],r["track"],r["a"]) for r in hist.values()}
    chosen={r["id"] for k,r in req.items() if k[:3] in look and k[3]-k[2] in (4,8,12,16)}
    baseline={r["id"]:r for r in records(ROOT/"results/intervals-predictions.jsonl.gz") if r["id"] in chosen}
    cases=[]; matches=set(); generated=reused=0
    with gzip.open(out/"intervals-predictions.jsonl.gz","wt") as f:
        for root in hist.values():
            scene=ds[root["scene"]]; track=scene["truth"][root["track"]]; a=root["a"]
            clean=track[a][0]
            view={k:scene[k] for k in ("frames","root")}
            for gap in (4,8,12,16):
                b=a+gap
                for c in ("clean","noise"):
                    key=(root["scene"],root["track"],a,b,c)
                    if key in req:
                        saved=req[key]
                        raw=baseline[saved["id"]]
                        matches.add(key[:3]); reused+=1
                        case=saved|dict(panel="I-moving50")
                    else:
                        tag=root["scene"]+root["track"]
                        right=track[b][0]
                        aa,bb=(clean,right) if c=="clean" else (noise(clean,tag,a),noise(right,tag,b))
                        tagid=hashlib.sha256(str(key).encode()).hexdigest()[:18]
                        case=root|dict(a=a,b=b,anchors={str(a):aa,str(b):bb},condition=c,id=tagid,panel="I-moving50",tag=None)
                        exact=interpolate(view["frames"][a:b+1],view["root"],"vehicle.car",aa,bb)
                        modes={n:[dict(f=a+i,box=p,diag=d) for i,(p,d) in enumerate(zip(v,z)) if 0<i<gap]
                               for n,(v,z) in exact.items() if n in ("linear","auto","B0-multi","B4","Combined")}
                        modes["Bilateral"]=long_candidate(view,view["frames"][a:b+1],aa,bb,modes["Combined"])
                        raw=dict(id=case["id"],modes=modes,endpoints=[aa,bb],ms=0.)
                        generated+=1
                    cases.append(case)
                    f.write(json.dumps(raw,default=encode,allow_nan=False,separators=(",",":"))+"\n")
    dump(out/"intervals-requests.json",cases)
    dump(out/"overlap.json",dict(matched_starts=len(matches),unmatched_starts=50-len(matches),generated=generated,reused=reused,
         noise="SOL03 exact on matched cases, same generator with scene+instance seeds elsewhere"))
    evaluate("intervals",out)

if __name__=="__main__":
    run()

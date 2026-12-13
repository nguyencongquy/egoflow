"""Replay two user-specified anchors with only sensor metadata and scans."""
import argparse,hashlib,json,math
from pathlib import Path
from io_data import ROOT,dump,load
from motion06 import forecasts
from replay06 import frames_only
from tracker08 import stream,bilateral
from run07 import encode

def validate(box):
    assert len(box)==3 and tuple(map(len,box))==(3,3,4)
    assert all(math.isfinite(k) for v in box for k in v)
    assert min(box[1])>0 and abs(math.sqrt(sum(x*x for x in box[2]))-1)<1e-5
    return box

def replay(value):
    sc=frames_only()[value["scene"]]
    a,b=(int(value[k]) for k in ("a","b"))
    assert 0<=a<b<len(sc["frames"]) and set(value["anchors"])=={str(a),str(b)}
    left,right=(validate(value["anchors"][str(i)]) for i in (a,b))
    frames=sc["frames"][a:b+1]
    schedule=[(f["idx"],f["ts"]) for f in frames[1:]]
    p=forecasts([(a,frames[0]["ts"],left)],schedule)
    t,_=stream(sc,frames,left)
    seal=hashlib.sha256(json.dumps(dict(P=p,T=t),default=encode,sort_keys=True).encode()).hexdigest()
    from interpolation06 import interpolate
    priors=interpolate(frames,sc["root"],"vehicle.car",left,right,False)["auto"][0]
    base=[dict(f=f["idx"],box=x) for f,x in zip(frames[1:-1],priors[1:-1],strict=True)]
    i=bilateral(sc,frames,left,right,base)
    return dict(P=p,T=t,I=i,seal=seal,endpoints=[left,right],source=value.get("source","user_supplied"))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("fixture",type=Path)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    path=args.output.resolve()
    if not path.is_relative_to(ROOT/"scratch") or path.exists():
        raise SystemExit("Choose a new output under scratch/")
    dump(path,replay(load(args.fixture)))

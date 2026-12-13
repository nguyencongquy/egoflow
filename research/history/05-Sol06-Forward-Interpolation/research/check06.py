"""Independent frame-count, control scorer and deterministic rerun checker."""
import argparse
from collections import Counter, defaultdict
import gzip,hashlib,json,math
from pathlib import Path

from io_data import ROOT,dump,load,mini
from archive06 import records
from geometry import _score
from n1_02b.contract import quat_from_yaw,yaw_from_quat

def checked(path,base):
    meta=load(path/"requests.json")
    all_req={r["id"]:r for r in meta}
    lookup={r["id"]:r["modes"] for r in records(base/"predictions.jsonl.gz") if r["id"] in all_req}
    count=0
    digest=hashlib.sha256()
    for r in records(path/"predictions.jsonl.gz"):
        assert lookup[r["id"]]==r["modes"],r["id"]
        x=json.dumps(r["modes"],sort_keys=True,separators=(",",":"))
        digest.update(x.encode())
        count+=1
    assert count==len(all_req)==len(lookup)
    return dict(count=count,non_timing_sha256=digest.hexdigest())


def corners(b):
    c,s,q=b
    a=yaw_from_quat(q)
    co,si=math.cos(a),math.sin(a)
    w,l,h=s
    return [(c[0]+co*x-si*y,c[1]+si*x+co*y) for x,y in ((l/2,w/2),(-l/2,w/2),(-l/2,-w/2),(l/2,-w/2))]


def polygon_iou(a,b):
    from shapely.geometry import Polygon
    x,aa,_=a
    y,bb,_=b
    z=max(0,min(x[2]+aa[2]/2,y[2]+bb[2]/2)-max(x[2]-aa[2]/2,y[2]-bb[2]/2))
    i=Polygon(corners(a)).intersection(Polygon(corners(b))).area*z
    return i/(math.prod(aa)+math.prod(bb)-i)


def headline(path):
    req={r["id"]:r for r in load(path/"requests.json")}
    ds=mini()
    n=0
    scores=defaultdict(Counter)
    checks=defaultdict(dict)
    maxabs=0.
    for i,row in enumerate(records(path/"frame-scores.jsonl.gz")):
        if row["method"] in ("auto","Combined","B0-multi","A","Damped","Track","S02"):
            ref=row["ref"]; box=row["box"]
            condition=row["condition"]
            job=req[row["id"]]
            if ref:
                t=ds[row["scene"]]["truth"][job["track"]][row["frame"]][0]
                assert tuple(map(tuple,t))==tuple(map(tuple,ref))
            if ref and box and int(hashlib.sha256(f'{row["id"]}.{row["mode"]}.{row["method"]}.{row["frame"]}'.encode()).hexdigest()[:8],16)%301==0:
                a,r=tuple(map(tuple,box)),tuple(map(tuple,ref))
                native=_score(a,r)
                assert abs(native.iou_3d-row["iou"])<1e-8
                a=(a[0],a[1],quat_from_yaw(yaw_from_quat(a[2])))
                r=(r[0],r[1],quat_from_yaw(yaw_from_quat(r[2])))
                independent=polygon_iou(a,r)
                maxabs=max(maxabs,abs(independent-_score(a,r).iou_3d))
                n+=1
            if row["panel"]=="I-history" and job["b"]-job["a"]==16:
                checks[row["method"],condition].setdefault(row["id"],[]).append(row["ok"])
            if row["panel"]=="cold" and row["mode"] in ("P","T") and row["h"]<=16:
                checks[row["mode"],row["method"]].setdefault(row["id"],[]).append((row["class"],row["ok"]))
    assert maxabs<1e-8
    expected={("auto","clean"):(37,145),("Combined","clean"):(34,145),
              ("auto","noise"):(1,145),("Combined","noise"):(1,145),
              ("P","A"):(43,205),("T","Track"):(32,205),("T","S02"):(32,205)}
    out={}
    for k,v in expected.items():
        vals=list(checks[k].values())
        if k[0] in ("P","T"):
            vals=[[x[1] for x in r] for r in vals if len(r)==16 and all(x[0]=="in_life" for x in r)]
        result=sum(all(x) for x in vals),len(vals)
        assert result==v,(k,result,v)
        out["/".join(k)]=result
    return dict(geometry_rows=n,independent_upright_iou_max_abs=maxabs,headlines=out)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--full",type=Path,default=ROOT/"results/full")
    p.add_argument("--repeat",type=Path,default=ROOT/"results/repeat")
    a=p.parse_args()
    report=headline(a.full)
    report["rerun"]=checked(a.repeat,a.full)
    dump(a.full/"independent-check.json",report)
    print(json.dumps(report,indent=2))

"""Determinism, timing, and offline sensor diagnostics."""
import argparse
from collections import Counter
from dataclasses import replace
import hashlib
import json
import math
from pathlib import Path
from time import perf_counter
import warnings

import numpy as np
from PIL import Image, ImageDraw
from scipy.spatial.transform import Rotation

import adaptive04 as old
from io_data import ROOT, dump, load, mini
from lattice05 import Hyp, make
from run05 import geometry_run, prepare, read
from run_adaptive04 import cases, score
from viterbi05 import decode, emit, trace


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def equal(first,again):
    def sanitize(x):
        if isinstance(x,list):
            return [sanitize(i) for i in x]
        if isinstance(x,dict):
            return {k:sanitize(v) for k,v in x.items() if k!="timing" and not k.endswith("_ms")}
        return x
    a=[sanitize(x) for x in read(first)]
    b=[sanitize(x) for x in read(again)]
    assert a==b
    return dict(rows=len(a),hash=hashlib.sha256(json.dumps(a,sort_keys=True).encode()).hexdigest())


def sensitivity(out, ds, lookup):
    result={}
    for row in read(out/"predictions.jsonl.gz"):
        if row["case"] not in ("case-03","case-04"):
            continue
        case=lookup[row["case"]]
        truth=ds[row["scene"]]["truth"][row["track"]]
        path=row["legacy_diagnostics"]
        sums={}
        for key, v in path.items():
            if key=="forced":
                continue
            bag=Counter()
            for segment in v["terms"]:
                bag.update(segment["terms"])
            sums[key]=dict(cost=v["cost"],obs=sum(i>0 for i in v["path"]),terms=dict(bag))
        diagnostics=[]
        checks=load(out/"named-diagnosis.json")[row["case"]]
        for f in checks["frames"]:
            g=next(x for x in f["groups"] if x["stage"]=="original_retained")
            ids=g["pass_ids"]
            forced={p["id"]:p["marginal"] for p in path["forced"] if p["frame_offset"]==f["frame"]-row["a"]}
            diagnostics.append(dict(frame=f["frame"],points=f["ref_support"],retained=g["n"],xy_ids=ids["xy"],strict_ids=ids["strict"],
                               best_xy_marginal=min((forced[i] for i in ids["xy"]),default=None),
                               best_strict_marginal=min((forced[i] for i in ids["strict"]),default=None)))
        extra={}
        for family,k in (("original","B1"),("improved","B3")):
            dd=row["lattice"][family]
            layer=[[Hyp(**{k:h[k] for k in Hyp.__dataclass_fields__}) for h in layer] for layer in dd]
            for name,indices in (("recorded",( )),("without_prior_distance",(1,)),("without_density_term",(2,)),("without_both",(1,2))):
                changed=[[replace(h,cost=h.cost-sum(h.parts[j] for j in indices)) if h.parts else h for h in layer1] for layer1 in layer]
                p=decode(changed,row["time"],"huber",top_k=3)
                size=dd[1][0]["size"]
                boxes,d=emit(changed,p,np.asarray(row["time"]),row["prior"],np.asarray(size),"huber",False)
                v=[score(boxes.get(i,b),truth[row["a"]+i][0],row["category"])
                   for i,b in enumerate(row["prior"][1:-1],1)]
                extra[family+"/"+name]=dict(cost=d.get("best"),support=d.get("support"),proposed=len(boxes),strict=sum(x["ok"] for x in v),
                                           reason=d["reason"],mean_iou=float(np.mean([x["iou"] for x in v])))
        result[row["case"]]=dict(costs=sums,frame_candidate_recovery=diagnostics,emission_removal_diagnostic=extra)
    return result


def time_trials(ds, sample, out):
    results=[]
    for c in sample:
        scene=ds[c["scene"]]
        sensor,prior,_=prepare(c,scene)
        first,last=c["left"],c["right"]
        frames=sensor["frames"][first:last+1]
        for cache in (False,True):
            for method in ("A","B0","experiment_all_arms"):
                old.scan.cache_clear()
                if cache:
                    [old.read_scan(sensor["root"],f) for f in frames]
                begin=perf_counter()
                if method=="A":
                    prepare(c,scene)
                elif method=="B0":
                    prepare(c,scene)
                    old.solve(frames,prior,sensor["root"],c["category"],use_road=True)
                else:
                    geometry_run(c,scene)
                results.append(dict(case=c["id"],cached=cache,method=method,ms=(perf_counter()-begin)*1000))
    dump(out/"timing-cold-warm-rows.json",results)
    return [dict(method=m,cache=c,n=sum(r["method"]==m and r["cached"]==c for r in results),
                 ms=np.quantile([r["ms"] for r in results if r["method"]==m and r["cached"]==c],[.5,.95]).tolist())
             for m in ("A","B0","experiment_all_arms") for c in (False,True)]


def rotations(ds):
    samples=[]
    for s in ds.values():
        for f in s["frames"][::10]:
            p=Path(s["root"])/f["path"]
            x=np.fromfile(p,dtype="<f4").reshape(-1,5)[:91,:3].astype(float)
            def matrix(q):
                w,a,b,c=np.asarray(q)/np.linalg.norm(q)
                return np.array([[1-2*(b*b+c*c),2*(a*b-c*w),2*(a*c+b*w)],
                                 [2*(a*b+c*w),1-2*(a*a+c*c),2*(b*c-a*w)],
                                 [2*(a*c-b*w),2*(b*c+a*w),1-2*(a*a+b*b)]])
            lc,ego=f["calib"],f["ego"]
            m=matrix(lc["rotation"])
            n=matrix(ego["rotation"])
            shifted=np.einsum("ij,nj->ni",n,np.einsum("ij,nj->ni",m,x)+lc["translation"])+ego["translation"]
            actual=old.read_scan(s["root"],f)[:len(x)]
            err=float(np.max(abs(actual-shifted)))
            sample_t=(f["lidar_ts"]-f["ts"])/1000
            origin=np.einsum("ij,j->i",n,lc["translation"])
            samples.append(dict(scene=s["token"],frame=f["idx"],max_abs=err,
                  lidar_minus_sample_ms=sample_t,origin_separation_m=float(np.linalg.norm(origin))))
    assert max(r["max_abs"] for r in samples)<1e-8
    return samples


EDGES=[(i,j) for i in range(8) for j in range(i) if (i^j).bit_count()==1]

def camera(ds,out,local):
    target=ROOT.parent.parent/"work/nuscenes-mini-rgb"
    gt=target/"v1.0-mini"
    tok={n:{r["token"]:r for r in load(gt/(n+".json"))} for n in ("sensor","calibrated_sensor","ego_pose")}
    inputs={(r["scene"],r["frame"],r["case"],r["method"]):r for r in read(out/"scores-frames.jsonl.gz")
            if r["case"] in ("case-03","case-04") and r["frame"] in (8,12,16,20,21) and r["method"] in ("A","B0","B3")}
    sample_ids={ds[s]["frames"][i]["sample"] for s,i,c,m in inputs}
    sample_map={}
    for row in load(gt/"sample_data.json"):
        if row["sample_token"] in sample_ids and row["is_key_frame"]:
            cal=tok["calibrated_sensor"][row["calibrated_sensor_token"]]
            sensor=tok["sensor"][cal["sensor_token"]]
            if sensor["modality"]=="camera":
                sample_map.setdefault(row["sample_token"],{})[sensor["channel"]]=(row,cal)
    result=[]
    local.mkdir(exist_ok=True)
    for s,i,case in sorted({(s,i,c) for s,i,c,m in inputs}):
        f=ds[s]["frames"][i]
        packet=sample_map.get(f["sample"],{})
        r=inputs[s,i,case,"A"]
        boxes={m:inputs[s,i,case,m]["box"] for m in ("A","B0","B3")}
        boxes["ref"]=r["ref"]
        tiles=[]
        for chan,(im,cal) in sorted(packet.items()):
            pose=tok["ego_pose"][im["ego_pose_token"]]
            pose_q,cal_q=[Rotation.from_quat(row["rotation"],scalar_first=True) for row in (pose,cal)]
            K=np.asarray(cal["camera_intrinsic"])
            def project(box):
                pos,dims,q=box
                w,l,h=dims
                corner=np.array([(x*l/2,y*w/2,z*h/2) for x in (-1,1) for y in (-1,1) for z in (-1,1)])
                glob=Rotation.from_quat(q,scalar_first=True).apply(corner)+pos
                cam=cal_q.inv().apply(pose_q.inv().apply(glob-pose["translation"])-cal["translation"])
                uv=np.einsum("ij,nj->ni",K,cam)
                return [[float(x/z),float(y/z),float(z)] if z>.1 else None for x,y,z in uv]
            pixels={m:project(v) for m,v in boxes.items()}
            path=target/im["filename"]
            result.append(dict(case=case,frame=i,channel=chan,sample_token=f["sample"],
                      sample_data_token=im["token"],timestamp=im["timestamp"],delta_us=im["timestamp"]-f["ts"],
                      pixels=pixels,image_available=path.is_file()))
            if not path.is_file():
                continue
            img=Image.open(path).convert("RGB")
            w,h=img.size
            img.thumbnail((500,280))
            draw=ImageDraw.Draw(img)
            for key,col in (("A","#40d9fb"),("B3","#4dff8a"),("ref","#ff9561")):
                b=pixels[key]
                for a,z in EDGES:
                    if b[a] and b[z]:
                        points=[(b[q][0]*img.width/w,b[q][1]*img.height/h) for q in (a,z)]
                        if any(0<x<img.width and 0<y<img.height for x,y in points):
                            draw.line(points,fill=col,width=2)
            draw.rectangle((3,3,260,20),fill="black")
            draw.text((6,5),f"{chan} / {result[-1]['delta_us']/1000:+.0f} ms",fill="white")
            tiles.append(img)
        if tiles:
            panel=Image.new("RGB",(3*500,2*300+30),"#101a1c")
            draw=ImageDraw.Draw(panel)
            draw.text((8,7),f"{case} F{i} | Auto cyan | B3 green | nuScenes orange",fill="white")
            for j,img in enumerate(tiles):
                panel.paste(img,((j%3)*500,(j//3)*300+30))
            panel.save(local/f"{case}-F{i}.jpg",quality=84)
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--named",type=Path,default=ROOT/"results/named")
    p.add_argument("--repeat",type=Path,default=ROOT/"results/named-rerun")
    args=p.parse_args()
    out=args.named
    dump(out/"determinism.json",equal(out/"predictions.jsonl.gz",args.repeat/"predictions.jsonl.gz"))
    ds=mini()
    catalog=list(cases(ds,20))
    lookup={c["id"]:c for c in catalog}
    dump(out/"root-causes.json",sensitivity(out,ds,lookup))
    dump(out/"transform-check.json",rotations(ds))
    sample=([lookup[i] for i in ("case-03","case-04")] +
            [c for c in catalog if c["condition"]=="clean"][::15])
    dump(out/"timing-cold-warm.json",time_trials(ds,sample,out))
    dump(out/"camera-projection.json",camera(ds,out,ROOT/"local-only"))

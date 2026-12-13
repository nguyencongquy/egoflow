"""Matched synthetic anchor interventions and strictly local sensor checks."""
import argparse
from collections import defaultdict
import gzip
import hashlib
import json
import math
from pathlib import Path
from time import perf_counter

import numpy as np
from adaptive04 import local, read_scan, road_adjust
from geometry import predict
from io_data import ROOT, dump, mini, noise, runs, special_cases
from n1_02b.contract import quat_from_yaw, quat_mul, yaw_from_quat
from run_adaptive04 import as_geometry, score


def check(box, category, frame, root):
    points = read_scan(root, frame)
    if points is None:
        return {"action":"insufficient_evidence","reason":"missing_scan","points":0}
    center, dim, q = map(np.asarray, box)
    yaw = yaw_from_quat(q)
    diff = points - center
    crop = (abs(diff[:,0]) < max(dim)+0.8) & (abs(diff[:,1]) < max(dim)+0.8)
    p = diff[crop]
    half = dim[[1,0]]/2
    xy = local(p[:,:2],yaw)
    valid = (abs(xy) <= half+0.32).all(axis=1) & (p[:,2]>-dim[2]/2+0.25) & (p[:,2]<dim[2]/2+0.22)
    xy = xy[valid]
    plausible = (1.30 <= dim[0] <= 2.65 and 2.8 <= dim[1] <= 6.8 and 1.0 <= dim[2] <= 2.8)
    detail = {"action":"insufficient_evidence","reason":"sparse_support","points":len(xy),
              "range":math.dist(center,frame["ego"]["translation"]),"confidence":None,"dimension":None}
    if category == "vehicle.car" and not plausible:
        return detail | {"action":"inspect","reason":"dimensions_outside_rule","dimension":"WLH"}
    if len(xy) < 12:
        return detail
    side = np.sign(local(np.asarray(frame["ego"]["translation"][:2])-center[:2],yaw))
    residual = half-xy*side
    adjust = np.zeros(2)
    counts = []
    medians = []
    for a in (0,1):
        vals = residual[abs(residual[:,a]) <= .32,a]
        counts.append(len(vals))
        medians.append(float(np.median(vals)) if len(vals) >= 8 else None)
        if len(vals) >= 8 and np.ptp(xy[abs(residual[:,a]) <= .32,1-a]) >= .40*2*half[1-a]:
            adjust[a] = (0.08-np.median(vals))*side[a]
    z, ground = road_adjust(points,center,dim,yaw)
    detail |= {"face_counts":counts,"face_residual":medians,"road_points":ground}
    faces = sum(n>=8 for n in counts)
    if np.linalg.norm(adjust) > .14 or abs(z) >= .09:
        world = local(np.clip(adjust,-.20,.20),-yaw)
        change = [float(world[0]),float(world[1]),float(z)]
        return detail | {"action":"preview_adjustment","reason":"bounded_face_or_road_residual",
                         "dimension":"XY/Z","delta":change}
    if faces == 0:
        return detail | {"action":"inspect","reason":"no_observed_face","dimension":"XY/yaw"}
    return detail | {"action":"keep" if faces == 2 else "inspect",
                     "reason":"two_supported_faces" if faces == 2 else "single_face_weak_tangent",
                     "dimension":None if faces == 2 else "XY/yaw"}


def perturb(box, axis, value):
    c, d, q = map(tuple,box)
    y = yaw_from_quat(q)
    if axis in ("long","side","z"):
        v = {"long":(math.cos(y),math.sin(y),0),"side":(-math.sin(y),math.cos(y),0),"z":(0,0,1)}[axis]
        c = tuple(x+value*y for x,y in zip(c,v))
    elif axis == "yaw":
        q = quat_mul(quat_from_yaw(math.radians(value)),q)
    else:
        j = "wlh".index(axis)
        d = tuple(x*(1+value) if k==j else x for k,x in enumerate(d))
    return c,d,q


def cohort(ds, limit):
    for scene, s in ds.items():
        count = 0
        for tid in sorted(s["truth"],key=lambda t:hashlib.sha256(("20261213"+t).encode()).digest()):
            t = s["truth"][tid]
            span = next((r for r in runs(t) if len(r)>=9),None)
            if span is None or t[span[0]][1] != "vehicle.car":
                continue
            a,b = span[0],span[8]
            yield dict(id=f"{scene}-anchor-{count}",track=tid,scene=scene,left=a,right=b,category=t[a][1],
                       anchors={i:t[i][0] for i in (a,b)}, manual=False)
            count += 1
            if count >= limit:
                break
    for c in special_cases(ds):
        if c["id"]!="0655":
            yield c | {"manual":True}


def variants(c, scene, a, b):
    original = c["anchors"]
    yield "untouched", "none", 0, 0, original, c["category"]
    if c["manual"]:
        return
    yield "combined", "independent", 0, 0, {i:noise(original[i],c["scene"]+c["track"],i) for i in (a,b)}, c["category"]
    yield "class", "shared", 0, 0, original, "vehicle.truck"
    yield "yaw_flip", "left", 180, 0, {a:perturb(original[a],"yaw",180),b:original[b]}, c["category"]
    matches = [(math.dist(t[a][0][0],original[a][0]),t[a][0]) for tid,t in scene["truth"].items()
               if tid!=c["track"] and a in t and t[a][1]=="vehicle.car"]
    if matches:
        dist, other = min(matches,key=lambda t:t[0])
        if dist <= 9:
            yield "neighbor", "left", 0, 0, {a:other,b:original[b]}, c["category"]
    seed = int.from_bytes(hashlib.sha256(("20261213"+c["id"]).encode()).digest()[:8],"big")
    rng = np.random.default_rng(seed)
    for field in ("long","side","z","yaw","w","l","h"):
        thresholds = [2,6,12] if field=="yaw" else [.03,.08,.16] if field in "wlh" else [.10,.30,.60]
        for mag in thresholds:
            for rep in range(2):
                sign = rng.choice([-1,1],size=2)
                for role, values in (("left",(sign[0],0)),("right",(0,sign[0])),
                                     ("shared",(sign[0],sign[0])),("independent",sign)):
                    yield field,role,mag,rep,{i:perturb(original[i],field,mag*float(v)) for i,v in zip((a,b),values)},c["category"]


def main(out, limit):
    ds = mini()
    case_count = 0
    aggregates = defaultdict(lambda: defaultdict(int))
    rows_dump = gzip.open(out/"anchor-frame-outcomes.jsonl.gz","wt")
    decisions = gzip.open(out/"anchor-decisions.jsonl.gz","wt")
    for c in cohort(ds,limit):
        case_count += 1
        scene = ds[c["scene"]]
        truth = scene["truth"][c["track"]]
        a,b = c["left"],c["right"]
        clean = {i:truth[i][0] for i in (a,b)}
        sensor_view = {k:v for k,v in scene.items() if k in ("token","frames","root")}
        references = {i:truth[i][0] for i in range(a+1,b) if i in truth}
        cache = {}
        measures = {}
        for axis,role,mag,rep,boxes,cat in variants(c,scene,a,b):
            start = perf_counter()
            judgments = {i:check(boxes[i],cat,scene["frames"][i],scene["root"]) for i in (a,b)}
            flagged = [i for i,v in judgments.items() if v["action"] in ("inspect","preview_adjustment")]
            before = {"id":c["id"],"axis":axis,"role":role,"magnitude":mag,"rep":rep,"left":a,"right":b,
                      "category":cat,"decisions":judgments,"ms":(perf_counter()-start)*1000}
            decisions.write(json.dumps(before)+"\n")
            preview = boxes.copy()
            for i,v in judgments.items():
                if v["action"] == "preview_adjustment":
                    center,d,q = boxes[i]
                    preview[i] = (tuple(x+y for x,y in zip(center,v["delta"])),d,q)
            corrected = boxes.copy()
            for i in flagged:
                c0,d0,q0 = boxes[i]
                c1,d1,q1 = clean[i]
                angle = ((yaw_from_quat(q1)-yaw_from_quat(q0)+math.pi)%(2*math.pi)-math.pi)/2
                corrected[i] = (tuple((x+y)/2 for x,y in zip(c0,c1)),tuple((x+y)/2 for x,y in zip(d0,d1)),
                                quat_mul(quat_from_yaw(angle),q0))
            arms = [("baseline",boxes,cat,0),("warning",boxes,cat,len(flagged)),
                    ("recheck_half",corrected,cat,len(flagged)),("preview",preview,cat,len(flagged)),
                    ("oracle",clean,c["category"],sum(boxes[i]!=clean[i] for i in (a,b)))]
            for arm,current,category,actions in arms:
                key = (category,tuple(tuple(map(tuple,current[i])) for i in (a,b)))
                if key not in cache:
                    pred,diag = predict(sensor_view,"target",category,a,b,current[a],current[b])
                    cache[key] = (diag,[{"frame":p.frame_index,"box":as_geometry(p),
                                  **score(as_geometry(p),references[p.frame_index],c["category"])}
                                 for p in pred if p.frame_index in references])
                diag, values = cache[key]
                passes = sum(v["ok"] for v in values)
                if arm=="baseline":
                    baseline = passes
                group = c["manual"],axis,role,mag,arm
                record = aggregates[group]
                record["segments"] += 1
                record["required"] += len(references)+2
                record["predictions"] += len(values)
                record["passes"] += passes
                record["whole"] += int(bool(values) and passes==len(references))
                record["actions"] += actions
                record["gain"] += passes-baseline
                if arm=="baseline":
                    for i in (a,b):
                        k = (i,tuple(map(tuple,boxes[i])))
                        if k not in measures:
                            measures[k]=score(boxes[i],clean[i],c["category"])["ok"]
                        good = measures[k] and cat==c["category"]
                        record["false_warning"] += int(good and i in flagged)
                        record["good_anchors"] += int(good)
                        record["missed_bad"] += int(not good and i not in flagged)
                        record["bad_anchors"] += int(not good)
                rows_dump.write(json.dumps({"id":c["id"],"log":scene["log"],"axis":axis,"role":role,
                     "magnitude":mag,"rep":rep,"arm":arm,"diag":diag,"actions":actions,"frames":values},
                     separators=(",",":"))+"\n")
    rows_dump.close()
    decisions.close()
    summary = [dict(manual=m,axis=a,role=r,magnitude=n,arm=p,**stats)
               for (m,a,r,n,p),stats in aggregates.items()]
    dump(out/"anchor-summary.json",summary)
    print(case_count,"base windows",sum(r["segments"] for r in summary if r["arm"]=="baseline"), "paired perturbation trials")


if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=ROOT/"results")
    p.add_argument("--limit",type=int,default=12)
    args=p.parse_args()
    main(args.out,args.limit)

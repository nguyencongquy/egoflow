"""GT joins, quality and uncertainty. This module never chooses a tracking path."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import json
import math
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

from io_data import ROOT, anchor, dump, mini
from geometry import predict
from run05 import ARMS, read
from run_adaptive04 import as_geometry, score

DIAG_LOG="53cf9c55dd8644bea67b9f009fc1ee38"


def compare(before,after):
    return dict(xy=after["xy"]<=.3,xyz=after["xyz"]<=.3,yaw=after["yaw"]<=5,
                iou=after["iou"]>=.70,strict=after["ok"])


def stage_boxes(entries):
    for h in entries:
        yaw=h["yaw"]
        yield h["id"],[[h["x"],h["y"],h["z"]],h["size"],[math.cos(yaw/2),0.,0.,math.sin(yaw/2)]]


def stage_study(row,truth):
    data=[]
    for i,layer in enumerate(row["stages"],1):
        frame=row["a"]+i
        if frame not in truth:
            continue
        ref=truth[frame][0]
        allfit=layer["fitted"]
        improve=layer["improved_fitted"]
        stages={
          "before_legacy_yaw":allfit,
          "after_legacy_yaw":[h for h in allfit if h["stage"]!="yaw_gate"],
          "original_retained":row["lattice"]["original"][i][1:],
          "improved_pre_prune_union":[*row["lattice"]["original"][i][1:],*improve],
          "improved_retained":row["lattice"]["improved"][i][1:]}
        if "one_scale" in row:
            stages["one_scale_retained"]=row["one_scale"][i][1:]
        result=[]
        for tag,ls in stages.items():
            values=[(n,score(b,ref,"vehicle.car")) for n,b in stage_boxes(ls)]
            passes={k:[n for n,v in values if compare(None,v)[k]] for k in ("xy","xyz","yaw","iou","strict")}
            best_xy=min((v["xy"] for n,v in values),default=None)
            result.append(dict(stage=tag,n=len(values),pass_ids=passes,best_xy=best_xy,
                              by_candidate=[dict(id=n,**v) for n,v in values]))
        # Cluster centers are audit proxies only. Geometry scoring begins after fitting.
        clustered=[]
        for c in layer["clusters"]:
            d=math.dist(c["xy"],ref[0][:2])
            if row["case"] in ("case-03","case-04") or d<=1:
                clustered.append(dict(**c,center_distance=d))
        data.append(dict(case=row["case"],condition=row["condition"],frame=frame,groups=result,clusters=clustered,
                         ref_support=truth[frame][3],reference=ref))
    return data


def score_review(row, scene, truth):
    left,right=row["a"],row["b"]
    ts=[d["ts"] for d in scene["frames"]]
    mid=min(range(left+1,right),key=lambda i:(abs(ts[i]-(ts[left]+ts[right])/2),i))
    for method,i in (("midpoint",mid),("ambiguity",row["review"])):
        if i not in truth:
            yield dict(method=method,frame=i,review=1,added=0,eligible=False)
            continue
        cat=row["category"]
        anchors={left:row["prior"][0],right:row["prior"][-1],i:truth[i][0]}
        boxes=[]
        for a,b,outer in [(left,i,(None,anchor(scene,"target",right,anchors[right]))),
                          (i,right,(anchor(scene,"target",left,anchors[left]),None))]:
            boxes.extend(predict(scene,"target",cat,a,b,anchors[a],anchors[b],outer=outer)[0])
        targets=right-left-2
        values=[score(as_geometry(p),truth[p.frame_index][0],cat) for p in boxes if p.frame_index in truth]
        yield dict(method=method,frame=i,review=1,added=1,eligible=True,required=right-left+1,
                   auto_ok=sum(r["ok"] for r in values),fail=targets-sum(r["ok"] for r in values),targets=targets,
                   missing=targets-len(values))


def summarize(segments, frm):
    records=[]
    rng=np.random.default_rng(20261213)
    for condition in sorted({r["condition"] for r in segments}):
        for scope in ("all","outside_scene0103_log"):
            pack=[r for r in segments if r["condition"]==condition and (scope=="all" or r["log"]!=DIAG_LOG)]
            if not pack:
                continue
            logs=sorted({r["log"] for r in pack})
            methods=defaultdict(list)
            for r in pack:
                methods[r["method"]].append(r)
            for name, arm in methods.items():
                target=sum(t["targets"] for t in arm)
                all_metrics={k:sum(v[k] for v in arm) for k in
                  ("whole","whole095","ok","proposed","missing","rescued_A","broken_A","rescued_B0","broken_B0",
                   "drop05_A","drop05_B0","decrease_A","competing","anchors","static_changes")}
                count_by_log=Counter(v["log"] for v in arm)
                diffs={}
                for comparator in ("A","B0"):
                    base={v["case"]:v for v in methods[comparator]}
                    log_rows={log:sum(v["whole"]-base[v["case"]]["whole"] for v in arm if v["log"]==log) for log in logs}
                    grouped=np.array([(v,count_by_log[k]) for k,v in log_rows.items()])
                    draws=grouped[rng.integers(len(logs),size=(2000,len(logs)))].sum(axis=1)
                    positives=[max(0,v["ok"]-base[v["case"]]["ok"]) for v in arm]
                    diffs[comparator]=dict(delta=sum(log_rows.values()),by_log=log_rows,
                          bounds_pct=(100*np.quantile(draws[:,0]/draws[:,1],[.025,.975])).tolist(),
                          leave_out={k:float((sum(log_rows.values())-v)/(len(arm)-count_by_log[k]))
                                     for k,v in log_rows.items() if len(arm)>count_by_log[k]},
                          top_track_positive_share=max(positives)/sum(positives) if sum(positives) else None)
                ff=[v for v in frm[condition,name] if scope=="all" or v["log"]!=DIAG_LOG]
                matched=[v for v in ff if name not in ("A","B0") and v["joint_B0_proposal"]]
                records.append(dict(condition=condition,scope=scope,method=name,intervals=len(arm),targets=target,
                      eligible=sum(v["eligible"] for v in arm),required=target+all_metrics["anchors"],**all_metrics,
                      proposal_only=[sum(v["ok"] for v in ff if v["proposed"]),sum(v["proposed"] for v in ff)],
                      matched_B0=dict(n=len(matched),passes=sum(v["ok"] for v in matched),A=sum(v["A_ok"] for v in matched),
                                     B0=sum(v["B0_ok"] for v in matched)),
                      mean_iou=float(np.mean([v["iou"] for v in ff])),min_iou=min(v["iou"] for v in ff),
                      errors={k:np.quantile([v[k] for v in ff],[.50,.95]).tolist() for k in ("xy","xyz","yaw","bev","iou")},
                      differences=diffs))
    return records


def evaluate(path):
    ds=mini()
    benchmarks=list(read(path/"predictions.jsonl.gz"))
    nearby={}
    for name,s in ds.items():
        near=defaultdict(list)
        for track,labels in s["truth"].items():
            for i,v in labels.items():
                if v[1].startswith("vehicle."):
                    near[i].append((track,v[0]))
        nearby[name]=near
    review_file=path/"review-outcomes.jsonl"
    review_choice=path/"review-choices.jsonl"
    with review_choice.open("w") as ch:
        for r in benchmarks:
            if r["condition"] not in ("clean","noise","manual","stress_clean","stress_noise"):
                continue
            clock=[f["ts"] for f in ds[r["scene"]]["frames"]]
            left,right=r["a"],r["b"]
            mid=min(range(left+1,right),key=lambda i:(abs(clock[i]-(clock[left]+clock[right])/2),i))
            ch.write(json.dumps(dict(id=r["case"],condition=r["condition"],midpoint=mid,ambiguity=r["review"]))+"\n")
    seg=[]
    frame_metrics=defaultdict(list)
    by_stage=defaultdict(Counter)
    gates=defaultdict(Counter)
    named={}
    timings=defaultdict(list)
    review=defaultdict(Counter)
    # Convert each decision record once. No scoring function is used in the inference module.
    with gzip.open(path/"scores-frames.jsonl.gz","wt",compresslevel=3) as scored, gzip.open(path/"stage-scores.jsonl.gz","wt",compresslevel=3) as sf, review_file.open("w") as rf:
        for row in benchmarks:
            cond=row["condition"]; case=row["case"]; log=row["log"]
            scene=ds[row["scene"]]
            truth=scene["truth"][row["track"]]
            orig=row["prior"]
            targets=len(orig)-2
            calc={}
            for arm in ARMS:
                r=row["proposals"][arm]
                vals=[]
                for i,b in enumerate(orig[1:-1],1):
                    frame=row["a"]+i
                    p=r.get(str(i))
                    box=p if p is not None else b
                    ref=truth[frame][0] if frame in truth else None
                    metrics=score(box,ref,row["category"]) if ref is not None else dict(ok=False,iou=0,xy=1e6,xyz=1e6,yaw=180.,bev=0.)
                    competing=False
                    if metrics["iou"]<.70 and p is not None:
                        c=np.asarray(box[0])
                        for track,q in nearby[row["scene"]][frame]:
                            if track==row["track"] or math.dist(c,q[0])>=5:
                                continue
                            overlap=score(box,q,row["category"])["iou"]
                            if overlap>.25 and overlap>metrics["iou"]:
                                competing=True
                                break
                    vals.append(dict(frame=frame,case=case,method=arm,scene=row["scene"],log=log,track=row["track"],
                                     condition=cond,box=box,ref=ref,proposed=p is not None,competing=competing,
                                     missing=ref is None,**metrics))
                calc[arm]=vals
            for arm,ff in calc.items():
                base,b0=calc["A"],calc["B0"]
                for r,a,b in zip(ff,base,b0):
                    r.update(A_ok=a["ok"],B0_ok=b["ok"],joint_B0_proposal=b["proposed"] and r["proposed"])
                    scored.write(json.dumps(r,allow_nan=False,separators=(",",":"))+"\n")
                frame_metrics[cond,arm].extend(ff)
                count=lambda field: sum(r[field] for r in ff)
                seg.append(dict(case=case,condition=cond,method=arm,log=log,scene=row["scene"],track=row["track"],
                    gap=targets+1,targets=targets,anchors=2,eligible=int(row["reason"]=="eligible"),
                    whole=int(all(r["ok"] for r in ff)), whole095=int(all(r["iou"]>=.95 for r in ff)),
                    ok=count("ok"),proposed=count("proposed"),missing=count("missing"),competing=count("competing"),
                    static_changes=count("proposed") if row["reason"]=="static_preserved" else 0,
                    rescued_A=sum(r["ok"] and not a["ok"] for r,a in zip(ff,base)),
                    broken_A=sum(a["ok"] and not r["ok"] for r,a in zip(ff,base)),
                    rescued_B0=sum(r["ok"] and not a["ok"] for r,a in zip(ff,b0)),
                    broken_B0=sum(a["ok"] and not r["ok"] for r,a in zip(ff,b0)),
                    drop05_A=sum(a["iou"]-r["iou"]>.05 for r,a in zip(ff,base)),
                    drop05_B0=sum(a["iou"]-r["iou"]>.05 for r,a in zip(ff,b0)),
                    decrease_A=sum(a["iou"]-r["iou"]>1e-6 for r,a in zip(ff,base))))
            diag_rows=stage_study(row,truth) if row["reason"]=="eligible" else []
            if case in ("case-03","case-04") and diag_rows:
                named[case]={"stage":{}, "frames":diag_rows, "arms":{}}
            for item in diag_rows:
                for g in item["groups"]:
                    v=by_stage[cond,g["stage"]]
                    v["targets"]+=1
                    for k,ids in g["pass_ids"].items():
                        v[k]+=bool(ids)
                    if case in named:
                        v=named[case]["stage"].setdefault(g["stage"],Counter())
                        v["targets"]+=1
                        for k,ids in g["pass_ids"].items():
                            v[k]+=bool(ids)
                sf.write(json.dumps(item,separators=(",",":"))+"\n")
            for arm,d in row["decisions"].items():
                raw=d.get("raw",{})
                smoothed=d.get("smoothed",{})
                reason=gates[cond,arm]
                reason["segment_"+d["reason"]]+=1
                reason.update(d.get("gates",{}).values())
                checks=[]
                for i,b in raw.items():
                    g=truth[row["a"]+int(i)][0]
                    raw_pass=score(b,g,row["category"])["ok"]
                    smooth_pass=score(smoothed[i],g,row["category"])["ok"]
                    reason["raw_strict"]+=raw_pass
                    reason["smoothed_strict"]+=smooth_pass
                    reason["smooth_break"]+=raw_pass and not smooth_pass
                    reason["strict_rejected"]+=smooth_pass and d["gates"].get(i)!="emitted"
                    checks.append(dict(frame=row["a"]+int(i),raw=raw_pass,smoothed=smooth_pass,reason=d["gates"].get(i)))
                if case in named:
                    named[case]["arms"][arm]=dict(reason=d["reason"],proposals=sum(v["proposed"] for v in calc[arm]),
                          strict=sum(v["ok"] for v in calc[arm]),mean_iou=float(np.mean([v["iou"] for v in calc[arm]])),
                          support=d.get("support"),path=d.get("path"),margin=d.get("margin"),raw_vs_smooth=checks)
            for k,v in row["timing"].items():
                if k!="B0":
                    timings[cond,k].append(v)
            if cond in ("clean","noise","manual","stress_clean","stress_noise"):
                for r in score_review(row,scene,truth):
                    rf.write(json.dumps(r|dict(id=case,condition=cond,log=log))+"\n")
                    for k in ("review","added","required","auto_ok","fail","targets","missing"):
                        review[cond,r["method"]][k]+=r.get(k,0)
    with (path/"scores-segments.csv").open("w") as f:
        writer=csv.DictWriter(f,fieldnames=list(seg[0]))
        writer.writeheader()
        writer.writerows(seg)
    dump(path/"summary.json",summarize(seg,frame_metrics))
    dump(path/"stage-recall.json",[dict(condition=c,stage=s,**r) for (c,s),r in by_stage.items()])
    dump(path/"gate-outcomes.json",[dict(condition=c,method=m,counts=r) for (c,m),r in gates.items()])
    dump(path/"review-summary.json",[dict(condition=c,method=m,counts=r) for (c,m),r in review.items()])
    dump(path/"stage-timing.json",[dict(condition=c,stage=m,n=len(v),ms=np.quantile(v,[.5,.95]).tolist()) for (c,m),v in timings.items()])
    dump(path/"named-diagnosis.json",named)
    print("Scored",len(benchmarks),"intervals",sum(map(len,frame_metrics.values())),"frame×arm rows")


def parity():
    from itertools import zip_longest
    prior=ROOT.parent/"EgoFlow-Anchor-Adaptive-20261213T033103+0700"/"results"
    current=ROOT/"results/before"
    links=("adaptive-frames.jsonl.gz","adaptive-decisions.jsonl.gz")
    check={}
    for name in links:
        n=delta=rescore=0
        for a,b in zip_longest(read(prior/name),read(current/name)):
            n+=1
            assert a is not None and b is not None
            for f in ("wall_ms","scan_reads","scan_cache_hits"):
                a.pop(f,None)
                b.pop(f,None)
            if a!=b:
                delta+=1
            if "frames" in name and a.get("ref") is not None:
                s=score(a["box"],a["ref"],"vehicle.car")
                assert abs(s["iou"]-a["iou"])<1e-8 and s["ok"]==a["ok"]
                rescore+=1
        check[name]=dict(n=n,differences=delta,rescored=rescore)
    dump(current/"parity.json",check)
    assert not any(t["differences"] for t in check.values()),check

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path)
    p.add_argument("--parity",action="store_true")
    a=p.parse_args()
    if a.parity:
        parity()
    if a.out:
        evaluate(a.out)

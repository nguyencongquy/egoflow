"""Prospective clock-only jump and retrospective equal-budget review experiments."""
import argparse
from collections import defaultdict
import gzip
import json
import math
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd

from anchor04 import check
from geometry import measure
from io_data import ROOT, dump, mini, noise, runs
from n1_02b.contract import yaw_from_quat
from review import build
from rollout import get_boxes, load_runs, yaw_speed


def advice(clock, history, quality):
    current, box = history[-1]
    candidates = [i for i in range(current+1,len(clock))]
    if not candidates:
        return None, "end_of_scene", "unknown"
    if len(history) == 1:
        return min(current+4, candidates[-1]), "inspect_second_anchor", "unknown"
    i, older = history[-2]
    dt = (clock[current]-clock[i])/1e6
    speed = math.dist(box[0],older[0])/dt
    turn = yaw_speed(older,box,dt)
    state = "moving"
    slow = speed < 0.40 and turn < 4
    if len(history) >= 3:
        j, earlier = history[-3]
        interval = (clock[i]-clock[j])/1e6
        prior = math.dist(older[0],earlier[0])/interval
        if slow and prior < 0.50 and yaw_speed(earlier,older,interval)<5:
            state = "stationary"
    budget = (4 if state=="stationary" else 1.0 if turn>=6 else 2.5)
    if quality in ("inspect","preview_adjustment"):
        budget = min(1,budget)
    if quality=="insufficient_evidence":
        budget = min(2,budget)
    usable = [i for i in candidates if clock[i]-clock[current] <= budget*1e6]
    return usable[-1] if usable else candidates[0], "risk_unknown_inspect", state


def jump_replay(out, base, ds):
    log_rows = []
    with gzip.open(out/"jump-decisions.jsonl.gz","wt") as f:
        for t in load_runs(base):
            scene = ds[t["scene"]]
            ts = [F["ts"] for F in scene["frames"]]
            boxes = get_boxes(t,ds)
            edges = {(e["a"],e["b"]):e for e in t["edges"]}
            left, end = t["frames"][0],t["frames"][-1]
            for policy in ("frames-8","hybrid"):
                current = left
                history = [(left,boxes[left])]
                selected = []
                over = 0
                while current<end:
                    start = perf_counter()
                    action = "not_requested"
                    quality = None
                    if policy=="hybrid":
                        quality = check(history[-1][1],t["category"],scene["frames"][current],scene["root"])
                        action = quality["action"]
                        proposed, reason, state = advice(ts,history,action)
                    else:
                        proposed, reason, state = min(len(ts)-1,current+8),"fixed_steps","unknown"
                    row = dict(scene=t["scene"],log=t["log"],track=t["track"],interval=left,policy=policy,
                               condition=t["condition"],known=[i for i,_ in history],current=current,requested_frame=proposed,
                               steps=proposed-current,seconds=(ts[proposed]-ts[current])/1e6,interior=proposed-current-1,
                               risk=None,quality=quality,anchor_check=action,reason=reason,motion=state,
                               action="inspect",standard="EgoProp strict",ms=(perf_counter()-start)*1000)
                    f.write(json.dumps(row)+"\n")
                    over += int(proposed > end)
                    next_frame = min(proposed,end)
                    selected.append(edges[current,next_frame])
                    history.append((next_frame,boxes[next_frame]))
                    current = next_frame
                n = len(t["frames"])
                ok = sum(e["ok"] for e in selected)
                log_rows.append(dict(policy=policy,condition=t["condition"],log=t["log"],scene=t["scene"],
                                     track=t["track"],start=left,n=n,ok=ok,anchors=len(history),edit=n-len(history)-ok,
                                     jumps=len(selected)+over,overshoots=over,whole=sum(e["strict"] for e in selected),
                                     nonempty=sum(e["n"]>0 for e in selected)))
    data = pd.DataFrame(log_rows)
    data.to_csv(out/"jump-by-track.csv",index=False)
    measures = ["n","ok","anchors","edit","jumps","overshoots","whole","nonempty"]
    data.groupby(["condition","policy","log"])[measures].sum().to_csv(out/"jump-by-log.csv")
    print(data.groupby(["condition","policy"])[measures].sum(),flush=True)


def quotas(sizes, total):
    n = sum(sizes)
    goals = [s*total/n for s in sizes]
    out = [int(g) for g in goals]
    for j in sorted(range(len(out)),key=lambda j:out[j]-goals[j])[:total-sum(out)]:
        out[j] += 1
    return out


def review_ranking(base, out):
    d = pd.read_csv(base/"qc-frames.csv").query('condition=="clean"').reset_index(drop=True)
    cases = json.loads((base/"review-manifest.json").read_text())
    motion = {}
    for case in cases:
        l,r=case["left"],case["right"]
        a,b=[case["anchors"][str(i)] for i in (l,r)]
        motion[case["id"]] = (math.dist(a[0],b[0]),yaw_speed(a,b,1),sum(a[1]))
    d[["displacement","yaw_change","size"]] = d.case.apply(lambda c:pd.Series(motion[c]))
    span = d.groupby("case").ts.transform("max")-d.groupby("case").ts.transform("min")
    d["speed"] = d.displacement / (span/1e6+1)
    d["stage1"] = d.speed.clip(upper=20)/4 + d.yaw_change/15 + (d["size"]-4)/15 + d.groupby("case").motion.transform("max")/2
    d["stage2"] = d.stage1*10 + d.benefit.clip(upper=8)
    methods = ["motion","err","displacement","yaw_change","speed","midpoint","58942-ranker","points","icp","combined","stage2"]
    results = []
    for scope in ("global","log","scene","case"):
        groups = [d] if scope=="global" else [g for _,g in d.groupby(scope)]
        for budget in (.10,.20,.40):
            total = round(len(d)*budget)
            allocation = quotas([len(g) for g in groups],total)
            for method in methods:
                score, expected, tied = 0,0,0
                mid_score = 0
                served = set()
                concentration = defaultdict(int)
                rand_runs = np.zeros(200)
                rng = np.random.default_rng(20261213)
                for g,m in zip(groups,allocation):
                    if not m:
                        continue
                    selected = g.sort_values([method,"case","frame"],ascending=[False,True,True]).head(m)
                    cut = selected[method].iloc[-1]
                    certain = g[g[method]>cut]
                    equal = g[g[method]==cut]
                    take = m-len(certain)
                    tied += len(equal) if len(equal)>take else 0
                    score += int(selected.bad.sum())
                    expected += float(certain.bad.sum()+equal.bad.mean()*take)
                    midpoint_tie = list(dict.fromkeys([method,"midpoint","case","frame"]))
                    mid_score += int(g.sort_values(midpoint_tie,ascending=[p in ("case","frame") for p in midpoint_tie]).head(m).bad.sum())
                    nbad = int(equal.bad.sum())
                    # Permute case IDs, keeping frames ordered inside each case.
                    if take == len(equal) or nbad==0 or nbad==len(equal):
                        rand_runs += certain.bad.sum()+take*(nbad==len(equal))
                        if take == len(equal) and 0 < nbad < len(equal):
                            rand_runs += nbad
                    else:
                        stacks = [x.sort_values("frame").bad.to_numpy() for _,x in equal.groupby("case")]
                        for j in range(len(rand_runs)):
                            reordered = np.concatenate([stacks[i] for i in rng.permutation(len(stacks))])
                            rand_runs[j] += certain.bad.sum()+reordered[:take].sum()
                    served.update(selected.case)
                    for log,n in selected.groupby("log").size().items():
                        concentration[log] += int(n)
                results.append(dict(scope=scope,budget=budget,method=method,inspected=total,caught=score,
                                  midpoint_tie=mid_score,random_expected=expected,
                                  case_tie_p05=float(np.quantile(rand_runs,.05)),case_tie_p95=float(np.quantile(rand_runs,.95)),
                                  tie_pool=tied,served=len(served),unserved=d.case.nunique()-len(served),
                                  remaining=int(d.bad.sum())-score,by_log=dict(concentration)))
    dump(out/"tie-sensitivity.json",results)
    print("Historical ranking:", len(d), int(d.bad.sum()), d.case.nunique(),
          "all-zero", int((d.groupby("case").motion.max()==0).sum()),"/",int((d.motion==0).sum()),flush=True)


def review_windows(out, ds, smoke):
    summaries = []
    with gzip.open(out/"long-review-choices.jsonl.gz","wt") as f, gzip.open(out/"long-review-outcomes.jsonl.gz","wt") as scored:
        for name, scene in ds.items():
            if smoke and name!="scene-0103":
                continue
            sensors = {k:v for k,v in scene.items() if k in ("token","frames","root")}
            clock = [fr["ts"] for fr in scene["frames"]]
            for token, labels in sorted(scene["truth"].items()):
                cat=labels[min(labels)][1]
                if not cat.startswith(("vehicle.car","vehicle.bus","vehicle.truck")):
                    continue
                for indices in runs(labels):
                    keys = indices[::8]
                    if indices[-1]-keys[-1]>=4:
                        keys.append(indices[-1])
                    if len(keys)<2:
                        continue
                    def evaluate(features):
                        return {i:measure(rec["box"],labels[i][0],cat)["strict"] for i,rec in features.items()}
                    for condition in ("clean","noise"):
                        anchors={i:labels[i][0] if condition=="clean" else noise(labels[i][0],name+token,i) for i in keys}
                        cache={tuple(keys):build(sensors,"target",cat,anchors,modes=("linear","dynamic","c09_2a"))}
                        initial=evaluate(cache[tuple(keys)])
                        for pol in ("midpoint","risk","two-stage","two-stage-batch"):
                            known=anchors.copy()
                            already=set()
                            current=cache[tuple(keys)]
                            remaining=initial
                            batch=[]
                            for iteration in range(3):
                                if not batch:
                                    groups=defaultdict(list)
                                    for i,r in current.items():
                                        if i not in already:
                                            groups[r["span"]].append(i)
                                    if not groups:
                                        break
                                    def seg(sp):
                                        a,b=sp
                                        duration=(clock[b]-clock[a])/1e6
                                        speed=math.dist(known[a][0],known[b][0])/duration
                                        turn=yaw_speed(known[a],known[b],duration)
                                        return (duration*(1+min(speed,20)/5+turn/8)+max(current[i]["motion_risk"] for i in groups[sp]),-a)
                                    def mid(i):
                                        a,b=current[i]["span"]
                                        return -abs(clock[i]-(clock[a]+clock[b])/2)
                                    if pol.startswith("two-stage"):
                                        ordered=sorted(groups,key=seg,reverse=True)
                                        for sp in ordered:
                                            best=max(groups[sp],key=lambda i:(current[i]["scores"]["benefit"],mid(i),-i))
                                            batch.append(best)
                                        if pol=="two-stage":
                                            batch=batch[:1]
                                    else:
                                        all_i=[i for g in groups.values() for i in g]
                                        batch=[max(all_i,key=lambda i:(current[i]["scores"]["combined"] if pol=="risk" else
                                                    current[i]["span"][1]-current[i]["span"][0],mid(i),-i))]
                                i=batch.pop(0)
                                if i not in current:
                                    continue
                                interval=current[i]["span"]
                                a,b=interval
                                f.write(json.dumps(dict(scene=name,track=token,log=scene["log"],start=indices[0],
                                       condition=condition,policy=pol,iteration=iteration,frame=i,known=sorted(known),
                                       span=interval,score=current[i]["scores"][("midpoint" if pol=="midpoint" else "combined" if pol=="risk" else "benefit")]))+"\n")
                                already.add(i)
                                before=remaining
                                was_correct=before.get(i,False)
                                if not was_correct:
                                    known[i]=labels[i][0]
                                    tag=tuple(sorted(known))
                                    if tag not in cache:
                                        cache[tag]=build(sensors,"target",cat,known,modes=("linear","dynamic","c09_2a"))
                                    current=cache[tag]
                                    remaining=evaluate(current)
                                outside=sum(bool(v and not remaining[j] and not a<j<b)
                                            for j,v in before.items() if j in remaining)
                                row=dict(log=scene["log"],scene=name,track=token,start=indices[0],condition=condition,
                                         policy=pol,round=iteration+1,n=keys[-1]-keys[0]+1,added=len(known)-len(keys),
                                         before=sum(not v for v in initial.values()),residual=sum(not v for v in remaining.values()),
                                         outside_harm=outside,inserted=not was_correct)
                                summaries.append(row)
                                scored.write(json.dumps(row)+"\n")
    if summaries:
        summary=pd.DataFrame(summaries)
        keys=["condition","policy","round"]
        metrics=["n","added","before","residual","outside_harm"]
        summary.groupby(keys)[metrics].agg(["sum","size"]).to_csv(out/"long-review-summary.csv")
        summary.groupby([*keys,"log"])[metrics].sum().to_csv(out/"long-review-by-log.csv")
        print(summary.groupby(keys)[metrics].sum(),flush=True)


if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=ROOT/"results")
    p.add_argument("--base",type=Path,default=ROOT/"full")
    p.add_argument("--smoke",action="store_true")
    p.add_argument("--stage",choices=("rank","jump","review"))
    a=p.parse_args()
    a.out.mkdir(exist_ok=True,parents=True)
    if a.stage=="rank":
        review_ranking(a.base,a.out)
    elif a.stage=="jump":
        jump_replay(a.out,a.base,mini())
    else:
        review_windows(a.out,mini(),a.smoke)

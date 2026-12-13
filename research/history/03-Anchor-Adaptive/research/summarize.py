from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import gzip
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from io_data import ROOT, dump
from rollout import FIXED, load_runs

def read_jsonl(path):
    with (gzip.open(path,"rt") if path.suffix==".gz" else path.open()) as source:
        return [json.loads(x) for x in source]

def log_ci(row, column="delta"):
    grouped=row.groupby("log").agg(delta=(column,"sum"),n=("total","sum"))
    if len(grouped)<5:
        return [None,None]
    rng=np.random.default_rng(20261213)
    draws=rng.integers(len(grouped),size=(2000,len(grouped)))
    totals=grouped.to_numpy()[draws].sum(axis=1)
    return list(np.quantile(totals[:,0]/totals[:,1],[.025,.975]))

def summary(out):
    tracks=load_runs(out)
    track_by={(t["scene"],t["track"],t["frames"][0],t["condition"]):t for t in tracks}
    oracle=[]; gap=[]
    for t in tracks:
        def detail(key):
            best=t.get(key)
            return (best["b"]-best["a"],best["seconds"]) if best else (0,0)
        oracle.append(dict(scene=t["scene"],log=t["log"],track=t["track"],category=t["category"],condition=t["condition"],
                           motion=t["motion"], start=t["frames"][0],end=t["frames"][-1],n=len(t["frames"]),
                           longest_from_start=detail("from_start")[0],from_start_s=detail("from_start")[1],
                           longest_anywhere=detail("anywhere")[0],anywhere_s=detail("anywhere")[1],
                           from_start95=detail("from_start95")[0],from_start95_s=detail("from_start95")[1],
                           oracle_schedule=" ".join(map(str,t["oracle"])),oracle95_schedule=" ".join(map(str,t["oracle95"])),
                           oracle_anchors=len(t["oracle"]),oracle95_anchors=len(t["oracle95"]),nonmonotone_starts=t["nonmonotone_starts"]))
        for e in t["edges"]:
            if e["n"]:
                gap.append((t["condition"],t["scene"],t["motion"],e["b"]-e["a"],e["seconds"],e["strict"],e["hq"],e["a"]==t["frames"][0],e["n"],e["ok"]))
    pd.DataFrame(oracle).to_csv(out/"oracle-tracks.csv",index=False)
    gaps=pd.DataFrame(gap,columns="condition scene motion gap seconds pass_strict pass095 from_start interiors auto_ok".split())
    gaps.groupby(["condition","gap","from_start"]).agg(targets=("gap","size"),seconds=("seconds","median"),pass_strict=("pass_strict","mean"),
        pass095=("pass095","mean"),frames=("interiors","sum"),auto_ok=("auto_ok","sum")).reset_index().to_csv(out/"gap-curve.csv",index=False)

    records=[]
    for stage in ("A","B"):
        file=out/f"rollout-{stage}.jsonl"
        if not file.exists():
            continue
        for x in read_jsonl(file):
            t=track_by[x["scene"],x["track"],x["case_start"],x["condition"]]
            edge_map={(e["a"],e["b"]):e for e in t["edges"]}
            # Minimum additions with schedule fixed and independent two-anchor edges.
            # The resulting value is an oracle lower bound, not an interactive method.
            costs=[]
            for a,b in zip(x["schedule"],x["schedule"][1:]):
                dist={a:0}
                for j in range(a+1,b+1):
                    dist[j]=min(dist[i]+1 for i in range(a,j) if j==i+1 or edge_map[i,j]["strict"])
                costs.append(dist[b])
            x["oracle_repaired_anchors"]=1+sum(costs)
            x["first_regret_steps"]=x["oracle_steps"]-x["first_steps"]
            x["first_regret_forward"]=max(0,x["first_regret_steps"])
            x["first_too_long"]=x["first_steps"]>x["oracle_steps"] and x["first_steps"]>1
            first=x["schedule"][1]
            e=edge_map[(x["case_start"],first)]
            x["first_seconds"]=e["seconds"]
            x["first_pass"]=e["strict"]
            x["first_pass095"]=e["hq"]
            x["first_interiors"]=e["n"]
            latency=x.pop("latency")
            x["latencyP50"]=float(np.median(latency))
            x["latencyP95"]=float(np.quantile(latency,.95))
            records.append(x)
    df=pd.DataFrame(records)
    best=[]
    for (log,condition), row in df.groupby(["log","condition"]):
        dev=df[(df.log.ne(log)) & df.condition.eq("clean") & df.policy.isin(FIXED)].groupby("policy").sum(numeric_only=True)
        if dev.empty:
            chosen="frames-4"
        else:
            chosen=min(dev.index,key=lambda p:(-dev.loc[p,"auto_ok"]/dev.loc[p,"total"],dev.loc[p,"anchors"],p))
        rf=row[row.policy.eq(chosen)].copy()
        rf["fixed_selected"]=chosen
        rf["policy"]="fixed-development"
        best.append(rf)
    df=pd.concat([df,*best],ignore_index=True)
    keys=["scene","track","case_start","condition"]
    base=df[df.policy.eq("fixed-development")][keys+["auto_ok","anchors","oracle_repaired_anchors","edit"]]
    pairs=df.merge(base,on=keys,suffixes=("","_A"),validate="many_to_one")
    pairs["delta"]=pairs.auto_ok-pairs.auto_ok_A
    pairs["delta_anchors"]=pairs.anchors-pairs.anchors_A
    pairs["delta_repaired"]=pairs.oracle_repaired_anchors-pairs.oracle_repaired_anchors_A
    pairs["delta_edit"]=pairs.edit-pairs.edit_A
    pairs.to_csv(out/"paired-rollout.csv",index=False)
    sumrows=[]
    for (condition, policy), g in pairs.groupby(["condition","policy"]):
        tot=g.total.sum()
        agree=g.count_edges.sum()
        spans=g.first_interiors.gt(0)
        repaired=g.oracle_repaired_anchors.sum()
        first=spans.sum()
        lo,hi=log_ci(g)
        leave=[float(g[g.log.ne(log)].delta.sum()/max(1,g[g.log.ne(log)].total.sum())) for log in g.log.unique()]
        stationary=g[g.motion.eq("stationary")]
        motion=g[g.motion.eq("moving")]
        anchors=g.anchors.sum()
        sumrows.append(dict(condition=condition,policy=policy,logs=g.log.nunique(),tracks=len(g),n=tot,
                            anchors=anchors,auto_ok=g.auto_ok.sum(),auto_rate=g.auto_ok.sum()/tot,
                            coverage=(g.predicted.sum()+anchors)/tot,edit=g.edit.sum(),anchor_plus_edit=g.anchor_plus_edit.sum(),
                            mean_anchors=anchors/len(g),jumps=g.jumps.sum(),overshoot=g.overshoot.sum(),
                            nonempty_edges=agree,pass_edges=g.pass_edges.sum(),pass_rate=g.pass_edges.sum()/max(1,agree),
                            pass095_edges=g.pass095_edges.sum(),repaired_oracle_anchors=repaired,delta_repaired=g.delta_repaired.sum(),
                            decline=g.declined.sum(),first_segments=first,first_all_pass=g.first_pass.sum(),
                            first_high_quality=g.first_pass095.sum(),first_p10=g.first_steps.quantile(.1),
                            first_p50=g.first_steps.quantile(.5),first_p90=g.first_steps.quantile(.9),
                            first_seconds_median=g.first_seconds.median(),missed_steps=g.first_regret_forward.mean(),
                            first_too_long=g.first_too_long.sum(),delta=g.delta.sum()/tot,ci_low=lo,ci_high=hi,
                            loo_min=min(leave),loo_max=max(leave),p50_per_track_median=g.latencyP50.median(),
                            p95_per_track_median=g.latencyP95.median(),
                            static_delta=stationary.delta.sum()/max(1,stationary.total.sum()),
                            moving_delta=motion.delta.sum()/max(1,motion.total.sum())))
    pd.DataFrame(sumrows).to_csv(out/"rollout-summary.csv",index=False)
    pairs.nsmallest(10,"delta").to_csv(out/"worst-rollout.csv",index=False)
    if (out/"review-replay.jsonl").exists():
        reviews(out)
    print("rollout rows",len(df), "oracle",len(oracle),flush=True)

def metrics(frame, priority, fraction=None, recall=None):
    total=len(frame)
    scored=frame[frame.scorable].copy()
    # Budget charged on all frames with a prediction, even if evaluation has missing references.
    ranked=frame.sort_values([priority,"case","frame"],ascending=[False,True,True])
    if fraction:
        selected=ranked.iloc[:math.ceil(total*fraction)]
    else:
        desired=math.ceil(scored.bad.sum()*recall)
        limit=int(np.searchsorted(ranked.bad.fillna(0).to_numpy().cumsum(),desired)+1) if desired else 0
        selected=ranked.iloc[:limit]
    caught=selected.bad.fillna(0).sum()
    bad=scored.bad.sum()
    sel_eligible=selected.scorable.sum()
    n_rest=len(scored)-sel_eligible
    return dict(total=total,scored=len(scored),errors=int(bad),review=len(selected),scored_review=sel_eligible,
                caught=int(caught),missed=int(bad-caught),precision=caught/max(1,sel_eligible),recall=caught/max(1,bad),
                false_green=(bad-caught)/max(1,n_rest),coverage=n_rest/max(1,len(scored)),review_fraction=len(selected)/total)

def reviews(out):
    observations=pd.DataFrame(read_jsonl(out/"review-observations.jsonl.gz"))
    scores=pd.DataFrame(read_jsonl(out/"review-reference-scores.jsonl.gz"))
    df=observations.merge(scores,on=["case","frame"],validate="one_to_one")
    ranks=pd.DataFrame(df.scores.tolist())
    df=pd.concat([df,ranks],axis=1)
    df["scorable"]=df.score.notna()
    df["bad"]=df.score.map(lambda s:int(not s["strict"]) if isinstance(s,dict) else np.nan)
    df["iou"]=df.score.map(lambda s:s["iou"] if isinstance(s,dict) else np.nan)
    df["xyz"]=df.score.map(lambda s:s["xyz"] if isinstance(s,dict) else np.nan)
    df["yaw"]=df.score.map(lambda s:s["yaw"] if isinstance(s,dict) else np.nan)
    df["from_case"]=df.condition.ne("clean")
    df["post_prob"]=np.nan
    train=df[df.scorable & ~df.from_case]
    features=["motion_risk","icp_risk","point_risk","support","err","theta"]
    reports=[]
    for log, test in train.groupby("log"):
        others=sorted(set(train.log)-{log})
        if len(others)<2:
            continue
        cal=others[int.from_bytes(log.encode()[:4],"big")%len(others)]
        tr=train[train.log.isin(set(others)-{cal})]
        ca=train[train.log.eq(cal)]
        if min(tr.bad.nunique(),ca.bad.nunique())<2:
            continue
        model=make_pipeline(StandardScaler(),LogisticRegression(C=1,max_iter=300))
        model.fit(tr[features].fillna(-1),tr.bad)
        calibrate=LogisticRegression(C=1,max_iter=300).fit(model.decision_function(ca[features].fillna(-1)).reshape(-1,1),ca.bad)
        p=calibrate.predict_proba(model.decision_function(test[features].fillna(-1)).reshape(-1,1))[:,1]
        assert np.isfinite(p).all()
        df.loc[test.index,"post_prob"]=p
        reports.append(dict(log=log,fit=sorted(set(others)-{cal}),calibration=cal,n=len(test),baseline_brier=((tr.bad.mean()-test.bad)**2).mean(),brier=float(np.mean((p-test.bad)**2))))
    dump(out/"qc-brier-by-log.json",reports)
    known=df[df.post_prob.notna()].copy()
    known["bin"]=np.minimum(9,(known.post_prob*10).astype(int))
    known.groupby("bin").agg(n=("bad","size"),expected=("post_prob","mean"),observed=("bad","mean")).to_csv(out/"qc-reliability.csv")
    rows=[]
    columns=["midpoint","58942-gap","58942-ranker","motion","points","icp","combined","benefit","post_prob"]
    for name in columns:
        pool=df[df.condition.eq("clean")].copy()
        if name=="post_prob":
            pool=pool[pool[name].notna()]
        if pool.empty:
            continue
        for frac in (.10,.20,.40):
            rows.append(dict(policy=name,kind="budget",level=frac,**metrics(pool,name,fraction=frac)))
        for recall in (.40,.60,.80):
            rows.append(dict(policy=name,kind="recall",level=recall,**metrics(pool,name,recall=recall)))
    pd.DataFrame(rows).to_csv(out/"qc-budget.csv",index=False)
    df.drop(columns=["box","scores","ref","score"]).to_csv(out/"qc-frames.csv",index=False)
    replays=pd.DataFrame(read_jsonl(out/"review-replay.jsonl"))
    replays["scope"]=np.where(replays.condition.eq("clean"),"clean",replays["case"])
    def grp(g):
        return pd.Series(dict(cases=len(g),total=g.required_ref.sum(),anchors=g.anchors.sum(),geometric_coverage=(g.covered.sum()+g.anchors.sum())/max(1,g.required_ref.sum()),
             auto_ok=g.auto_ok.sum(),auto_rate=g.auto_ok.sum()/max(1,g.required_ref.sum()),
             then_edit=g.edit.sum(),cost=g.anchors.sum()+g.edit.sum(),iou_matched=g.iou_sum.sum()/max(1,g.covered.sum())))
    replays.groupby(["scope","policy","review"]).apply(grp,include_groups=False).to_csv(out/"review-summary.csv")
    # Actual same-budget pooled bootstrap against midpoint after a single simulated review.
    one=replays[(replays.condition.eq("clean")) & replays.review.eq(1)]
    paired=[]
    base=one[one.policy.eq("midpoint")][["case","auto_ok","edit","iou_sum"]]
    for name,g in one.groupby("policy"):
        paired_g=g.merge(base,on="case",suffixes=("","_A"),validate="one_to_one")
        paired_g["delta"]=paired_g.auto_ok-paired_g.auto_ok_A
        paired_g["total"]=paired_g.required_ref
        lo,hi=log_ci(paired_g)
        paired.append(dict(policy=name,n=len(paired_g),delta=paired_g.delta.sum()/paired_g.total.sum(),
                        ci_low=lo,ci_high=hi,benefit_count=(paired_g.delta>0).sum(),harm_count=(paired_g.delta<0).sum()))
    pd.DataFrame(paired).to_csv(out/"review-paired.csv",index=False)
    for case,g in df[df.from_case].groupby("case"):
        report=[]
        for col in columns[:-1]:
            ranked=g.sort_values([col,"frame"],ascending=[False,True])
            report.append(dict(case=case,policy=col,frames=ranked.frame.astype(int).tolist(),bad=ranked.bad.fillna(-1).tolist()))
        dump(out/(case+"-rankings.json"),report)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=ROOT/"results")
    summary(p.parse_args().out)

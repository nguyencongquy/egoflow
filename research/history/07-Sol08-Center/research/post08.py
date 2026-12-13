"""Additional post-seal diagnostics, matched warm origins and case checks."""
from collections import Counter,defaultdict
import gzip,math,json
import numpy as np
from archive06 import records
from common08 import S07,independent,pose_at
from evaluate08 import rating,summarize
from io_data import ROOT,load,dump,mini

def shortlist(out):
    index={r["id"]:r for r in load(out/"stage-ledger.json") if "observable" in r["groups"]}
    requests={r["id"]:r for r in load(out/"pairs-requests.json")}
    frozen={r["id"]:r["ref"] for r in records(S07/"results/pairs-scores.jsonl.gz") if r["arm"]=="B1" and r["id"] in index}
    totals=Counter(); strata=defaultdict(Counter); fractions=[]; points=[]; scores=[]
    for row in records(out/"b1-candidates.jsonl.gz"):
        rid=row["id"]
        if rid not in index: continue
        fact=index[rid]; ref=frozen[rid]; log=row["audit"]
        totals.update(tested=1,target_zero=fact["roi_target"]==0,target_lt12=fact["roi_target"]<12,
            sample_lt12=fact["sample_target"]<12,sampled=fact["crop"]["after_height"]>420,
            sample_drops_below12=fact["sample_target"]<12<=fact["roi_target"],
            changed_missing_template=fact["winner_changed"] and fact["has_template"] and fact["winner_missing_template"],
            exact_duplicate_sets=fact["duplicate_shortlist"]>0,
            low_support_winner=fact["winner_support"]<12)
        if fact["roi_target"] and fact["crop"]["after_height"]>420:
            fractions.append(fact["sample_target"]/fact["roi_target"])
        if fact["best_strict_rank"] is not None:
            points.append(fact["best_strict_rank"])
            scores.append(fact["best_strict_gap"])
        pre=fact["stages"]["pre1"]["strict"]>0; post=fact["stages"]["winner"]["strict"]>0
        totals.update(template_strict_gained=post and not pre,template_strict_lost=pre and not post)
        step=fact["actual_step"]; n=fact["points1"]
        for s in (fact["log"],"step_"+("0.5–2" if step<2 else "2–5" if step<5 else "5+"),"points_"+("12–24" if n<25 else "25+")):
            strata[s].update(n=1, **{fact.get("first_loss","pass"):1})
        p=np.asarray(log["xy"]); yaw=np.asarray(log["yaw"])
        idx=[]
        for j in np.argsort(log["cost"]):
            if all(np.linalg.norm(p[j]-p[k])>=.45 or abs(yaw[j]-yaw[k])>=math.radians(6) for k in idx):
                idx.append(int(j))
            if len(idx)==16: break
        anchor=requests[rid]["box"]
        vals=[]
        for j in idx:
            rr=independent(pose_at(anchor,p[j],yaw[j]),ref)
            vals.append(rr.pass_c10_strict)
        old=fact["stages"]["shortlist"]["strict"]>0
        new=any(vals)
        totals.update(spread16_strict=new,spread16_gained=new and not old,spread16_lost=old and not new,
                      spread5_strict=any(vals[:5]))
    dump(out/"selection-diagnostics.json",dict(totals=totals,strata=strata,
        retained_target_fraction_median=float(np.median(fractions)),
        best_strict_rank_quantiles=np.quantile(points,[.5,.95]).tolist(),
        cost_gap_quantiles=np.quantile(scores,[.5,.95]).tolist()))

def warm(out):
    table=defaultdict(dict)
    for e in records(out/"roll-episodes.jsonl.gz"):
        if "_warm_" not in e["group"]: continue
        group,mode=e["group"].split("_warm_")
        table[group,e["h"],e["arm"]].setdefault(mode,{})[e["id"]]=e
    rows=[]
    for (g,h,arm), modes in table.items():
        for m in ("guard","guard20"):
            ref=modes.get("B1",{}); new=modes.get(m,{})
            keys=ref.keys()&new.keys()
            rows.append(dict(group=g,arm=arm,mode=m,h=h,n=len(keys),B1=sum(ref[k]["ok"] for k in keys),
                             new=sum(new[k]["ok"] for k in keys)))
    dump(out/"warm-matched.json",rows)

def cases(out):
    ir={r["id"]:r for r in load(out/"intervals-requests.json") if r["tag"] in ("case-03","case-04")}
    named=[]
    for r in records(out/"intervals-scores.jsonl.gz"):
        if r["id"] not in ir or r["arm"] not in ("auto","Bilateral","Center-Bilateral"): continue
        tag=ir[r["id"]]["tag"]; f=r["frame"]
        if (tag=="case-03" and f not in (15,16)) or (tag=="case-04" and f not in (7,12,16,17,18,19)): continue
        named.append(dict(tag=tag,**{k:r[k] for k in ("arm","frame","xy","xyz","yaw","iou","bottom","ok","state","rival")}))
    rescue=next(r["id"] for r in load(S07/"results/contact-index.json") if r["arm"]=="T20-time")
    logs=[]
    for r in records(out/"roll-scores.jsonl.gz"):
        if r["id"]==rescue and r["offset"]<=4 and r["arm"] in ("T20-time","B1","rank","guard","guard20"):
            logs.append(r)
    dump(out/"case-checks.json",dict(named=named,sweep_rescue=logs))

def main():
    out=ROOT/"results"
    shortlist(out)
    warm(out)
    cases(out)

if __name__=="__main__":
    main()

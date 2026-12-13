"""Post-seal summaries for coverage, first loss, motion controls and box errors."""
from collections import Counter,defaultdict
from pathlib import Path
import math
import numpy as np
from archive06 import records
from archive07 import cohorts,S06
from io_data import ROOT,dump,load,mini
from evaluate07 import grade

def breakdown():
    ds=mini()
    _,hist,_,_=cohorts(ds)
    A=load(ROOT/"results/archive.json")["historical"]
    ledger=load(ROOT/"results/first-stage-ledger.json")
    stages=defaultdict(Counter)
    for r in ledger:
        out=stages[r["arm"],r["stage"]]
        out["rows"]+=1
        out["any_strict"]+=bool(r.get("strict"))
        out["any_xy"]+=bool(r.get("within_xy"))
        if r.get("cause"):
            out[r["cause"]]+=1
        if r["stage"]=="crop":
            out["roi_sparse"]+=0<= (r.get("after_height") if r.get("after_height") is not None else -1)<12
    row={}
    modes=defaultdict(lambda:defaultdict(dict))
    errors=defaultdict(list); pair_acc=defaultdict(Counter)
    horizons=defaultdict(Counter)
    for sec in ("roll","pairs","intervals"):
        p=ROOT/"results"/f"{sec}-scores.jsonl.gz"
        if not p.exists(): continue
        for r in records(p):
            for group in r["groups"]:
                v=horizons[sec,group,r["arm"],r["offset"]]
                v.update(clock=1,required=int(r["ref"] is not None),emitted=int(r["geometry"] is not None),
                    strict=int(r["ok"]),outside=int(r["post"] and r["geometry"] is not None),
                    rival=int(bool(r["rival"])),lost=int(r["state"]=="lost_review"),reacquired=int(r["state"]=="reacquired"))
                if r["ref"] and r["geometry"] and (sec!="pairs" or group in ("observable","near_static","all_adjacent")):
                    errors[sec,group,r["condition"],r["arm"]].append([r[k] for k in ("xy","xyz","yaw","z","bottom","iou")])
            if sec=="roll":
                modes[r["arm"]][r["id"]][r["offset"]]=r
            if sec=="pairs" and r["arm"]!="hold":
                for g in r["groups"]:
                    accepted=r["state"] in ("observed","reacquired")
                    pair_acc[g,r["arm"]].update(accepted=accepted,strict_upd=accepted and r["ok"],
                                                 fallback_strict=(not accepted) and r["ok"])
    for arm,tables in modes.items():
        tt=[r for k,r in tables.items() if k in hist]
        bad=[next((v["seconds"] for v in t.values() if not v["ok"]),None) for t in tt]
        recover=[int(any(v["ok"] for v in list(t.values())[next((j for j,p in enumerate(t.values()) if not p["ok"]),len(t))+1:])) for t in tt]
        row[arm]=dict(n=len(tt),first_failure_median_s=float(np.median([x for x in bad if x is not None])),
                      recovered=sum(recover))
    groups=[]
    for (section,group,condition,arm),vals in errors.items():
        x=np.array(vals)
        groups.append(dict(section=section,group=group,condition=condition,arm=arm,n=len(x),
                           values={k:np.quantile(x[:,j],[.5,.95]).tolist() for j,k in enumerate(("xy","xyz","yaw","z","signed_bottom","iou"))}))
    stats=dict(stage=[dict(arm=a,stage=s,**v) for (a,s),v in sorted(stages.items())],
        first_failure=row,pair_update=[dict(group=g,arm=a,**v) for (g,a),v in sorted(pair_acc.items())],error=groups,
        archive_median_step=float(np.median([r["step"] for r in A.values()])))
    dump(ROOT/"results/details.json",stats)
    dump(ROOT/"results/coverage-horizons.json",[dict(section=s,group=g,arm=a,offset=h,**v) for (s,g,a,h),v in sorted(horizons.items())])

if __name__=="__main__":
    breakdown()

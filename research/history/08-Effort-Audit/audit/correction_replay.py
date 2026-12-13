"""Bounded oracle edits using frozen production Auto interpolation, no trackers."""
from collections import defaultdict
from pathlib import Path
import json
from io_data import mini,load
from interpolation06 import baseline
from n1_02b.independent_scorer import score_box_pair
from archive06 import records

ROOT=Path(__file__).resolve().parents[1]
S06=ROOT.parent/"EgoFlow-Sol06-Forward-Interpolation-20261213T045513+0700"
S03=ROOT.parent/"EgoFlow-Keyframe-Study-20261213T0246+0700/results"

def score(box,ref):
    keys=("center_xyz","size_wlh","rotation_wxyz")
    return score_box_pair(dict(zip(keys,box)),dict(zip(keys,ref)))

def simulate(q,scene,policy):
    a=q["a"];b=q["b"];tr=scene["truth"][q["track"]]
    known={i:q["anchors"][str(i)] for i in (a,b)}
    inspected=set()
    def render():
        result={}
        anchors=sorted(known)
        for l,r in zip(anchors,anchors[1:]):
            v,_=baseline(scene["frames"][l:r+1],scene["root"],q["category"],known[l],known[r],("auto",))["auto"]
            result.update({i:g for i,g in zip(range(l,r+1),v,strict=True)})
        return {i:score(result[i],tr[i][0]) for i in range(a+1,b)}
    before=render()
    info={"before_bad":sum(not d.pass_c10_strict for d in before.values()),"updates":[]}
    for step in range(3):
        remain=[i for i in before if i not in inspected and i not in known]
        if not remain: break
        if policy=="midpoint":
            pairs=list(zip(sorted(known),sorted(known)[1:]))
            l,r=max(pairs,key=lambda lr:(sum(lr[0]<i<lr[1] for i in remain),lr[1]-lr[0]))
            choice=min((i for i in remain if l<i<r),key=lambda i:(abs(i-(l+r)/2),i))
        else:
            choice=min(remain,key=lambda i:(before[i].pass_c10_strict,before[i].iou_3d,i))
        inspected.add(choice)
        edit=not before[choice].pass_c10_strict
        if edit:
            known[choice]=tr[choice][0]
        after=render() if edit else before
        info["updates"].append(dict(step=step+1,frame=choice,oracle_anchor=edit,known=len(known),
            bad=sum(not d.pass_c10_strict for d in after.values()),rescued=sum(after[i].pass_c10_strict and not before[i].pass_c10_strict for i in before),
            regressed=sum(before[i].pass_c10_strict and not after[i].pass_c10_strict for i in before)))
        before=after
    return info

def main():
    ds=mini()
    jobs=[q for q in load(S06/"results/full/requests.json") if q["panel"]=="I-history" and q["condition"]=="clean" and q["b"]-q["a"] in (4,8,16)]
    rows=[]
    for q in jobs:
        for mode in ("midpoint","oracle_worst_first"):
            rows.append(dict(id=q["id"],scene=q["scene"],a=q["a"],b=q["b"],gap=q["b"]-q["a"],mode=mode,
               source_kind="simulated",is_measured_human_time=False,human_superiority_claim_allowed=False,
               **simulate(q,ds[q["scene"]],mode)))
    (ROOT/"results/correction-replay.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2))
    out=[]
    for mode in ("midpoint","oracle_worst_first"):
        for gap in (4,8,16):
            cases=[r for r in rows if r["mode"]==mode and r["gap"]==gap]
            for budget in (0,1,2,3):
                stats=[r["updates"][:budget] for r in cases]
                after=[u[-1]["bad"] if u else r["before_bad"] for u,r in zip(stats,cases)]
                out.append(dict(mode=mode,gap=gap,n=len(cases),review_budget=budget,reviews=sum(map(len,stats)),
                    extra_anchors=sum(x["oracle_anchor"] for u in stats for x in u),
                    remaining_bad=sum(after),whole_strict=sum(n==0 for n in after),
                    repaired=sum(x["rescued"] for u in stats for x in u),
                    broken=sum(x["regressed"] for u in stats for x in u)))
    archived=list(records(S03/"review-selective.jsonl.gz"))
    (ROOT/"results/correction-summary.json").write_text(json.dumps(out,indent=2))
    (ROOT/"results/archived-selective-ledger.json").write_text(json.dumps(archived,indent=2))

if __name__=="__main__": main()

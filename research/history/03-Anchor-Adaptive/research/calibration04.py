"""Evaluate selected edges after policy actions, including reasons not scored."""
from collections import defaultdict
import csv

from io_data import ROOT
from verify04 import rows


def main(base, dest):
    edges={}
    for path in base.glob("edges-*.gz"):
        for t in rows(path):
            index=(t["scene"],t["track"],t["condition"],t["frames"][0])
            edges[index]=(t["log"],t["motion"],t["frames"][-1],
                          {(e["a"],e["b"]):e for e in t["edges"]})
    levels=defaultdict(lambda:[0,0,0,0.,0,0,0,0])
    for r in rows(base/"recommendations-B.jsonl"):
        k=(r["scene"],r["track"],r["condition"],r["segment_start"])
        log,motion,end,matrix=edges[k]
        over=r["requested_frame"]>end
        score=matrix[r["start"],min(r["requested_frame"],end)]
        risk=r.get("risk")
        eligible=not over and score["n"]>0 and risk is not None
        chosen=next((c for c in r["candidates"] if c["frame"]==r["requested_frame"]),{})
        gap="1" if r["steps"]==1 else "2–4" if r["steps"]<=4 else "5–8" if r["steps"]<=8 else "9+"
        history=str(min(len(r["known_anchors"]),3))
        keys={"log":log,"motion_evaluator_only":motion,"gap_steps":gap,"history_count_3_means_3plus":history,
              "condition":r["condition"]}
        for variable,value in keys.items():
            a=levels[r["condition"],r["policy"],variable,value]
            a[0]+=1
            a[1]+=int(eligible)
            a[2]+=int(eligible and not score["strict"])
            a[3]+=float(risk) if eligible else 0
            a[4]+=int(over)
            a[5]+=int(r.get("abstained",False))
            a[6]+=int(score["n"]==0)
            a[7]+=int(eligible and (chosen.get("n",0)<40 or chosen.get("logs",0)<2))
    with (dest/"selected-risk-by-stratum.csv").open("w") as f:
        w=csv.writer(f)
        w.writerow(["condition","policy","stratum","level","decisions","scored","failures","predicted_mean",
                   "observed_failure","overshoots","abstentions","empty_edge","support_violation"])
        for k,(n,e,b,s,o,a,z,v) in sorted(levels.items()):
            w.writerow([*k,n,e,b,s/e if e else "",b/e if e else "",o,a,z,v])
if __name__=="__main__":
    main(ROOT/"full",ROOT/"results")

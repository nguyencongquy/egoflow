"""Build an entirely local, static artifact from locked benchmark outputs."""
import argparse
import json
from pathlib import Path

import pandas as pd

from io_data import ROOT, load

def main(out, dest):
    roll=pd.read_csv(out/"rollout-summary.csv")
    curve=pd.read_csv(out/"gap-curve.csv")
    review=pd.read_json(out/"review-replay.jsonl",lines=True)
    decisions=pd.read_json(out/"recommendations-review.jsonl",lines=True)
    all=load(out/"review-manifest.json")
    shows=dict()
    for case in all:
        ident=case["id"]
        prefix=case["scene"]
        mini=case["reference_source"]=="clean"
        title=(f"{prefix} · {case['track'][:8]} · F{case['left']}–F{case['right']}" if mini else
               {"0655":"0655 · xe gần tĩnh","bus":"0916 · bus-001 vào cua","case-03":"Research 03 · xe rẽ","case-04":"Research 04 · đổi tốc độ"}[ident])
        shows[ident]=dict(title=title,scene=case["scene"],track=case["track"],start=case["left"],end=case["right"],
                       class_name=case["category"],gt=case["reference_source"])
    for ident,group in decisions[decisions.iteration.eq(0)].groupby("case"):
        shows[ident]["proposals"]={g.policy:dict(frame=int(g.frame),reason=g.reason,method=g.method,candidates=g.candidates)
                                 for g in group.itertuples()}
    for ident,group in review.groupby("case"):
        shows[ident]["outcomes"]={f"{g.policy}/{g.review}":dict(ok=int(g.auto_ok),edits=int(g.edit),
          seen=int(g.covered),iou=g.iou_sum/max(1,g.covered),timeline=g.timeline) for g in group.itertuples()}
    key=["fixed-development","frames-2","frames-4","frames-6","frames-10","time-4","time-8","speed-yaw",
         "B-logistic-0.1","B-logistic-0.2","B-table-0.1","oracle"]
    showing=roll[(roll.condition=="clean") & roll.policy.isin(key)][["policy","mean_anchors","auto_rate","anchors","edit","n"]]
    payload=dict(cases=shows, stats=showing.to_dict("records"),gaps=curve[(curve.condition=="clean") & curve.from_start]
                 [["gap","seconds","targets","pass_strict","pass095"]].to_dict("records"))
    template=(ROOT/"research/demo_template.html").read_text()
    dest.write_text(template.replace("%%DATA%%",json.dumps(payload,ensure_ascii=False,separators=(",",":")).replace("</","<\\/")))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=ROOT/"results")
    p.add_argument("--html",type=Path,default=ROOT/"DEMO_VI.html")
    a=p.parse_args()
    main(a.out,a.html)

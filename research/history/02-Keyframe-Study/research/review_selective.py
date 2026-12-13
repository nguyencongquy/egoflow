"""Simulate charging a review even when the inspected cuboid needs no correction."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path

from geometry import measure
from io_data import ROOT, load, mini
from review import build, rank, hashlib_handle

ARMS=("midpoint","58942-gap","motion","benefit")

def replay(out):
    cases=load(out/"review-manifest.json")
    scenes=mini({c["scene"] for c in cases})
    with gzip.open(out/"review-selective.jsonl.gz","wt") as rows:
        for case in cases:
            raw=scenes[case["scene"]]
            scene={k:raw[k] for k in ("token","frames","root")}
            ref=raw["truth"][case["track"]]
            start={int(k):v for k,v in case["anchors"].items()}
            cached={tuple(sorted(start)):build(scene,hashlib_handle(case["id"]),case["category"],start)}
            for arm in ARMS:
                inspected=set()
                known=dict(start)
                before=sorted(known)
                decisions=[]
                no_edit=0
                for step in range(4):
                    signature=tuple(sorted(known))
                    if signature not in cached:
                        cached[signature]=build(scene,hashlib_handle(case["id"]),case["category"],known)
                    predictions=cached[signature]
                    eligible=[i for i in rank(predictions,arm) if i not in inspected]
                    evaluations={i:measure(v["box"],ref[i][0],ref[i][1]) for i,v in predictions.items() if i in ref}
                    rows.write(json.dumps(dict(case=case["id"],scene=case["scene"],log=raw["log"],condition=case["reference_source"],
                       arm=arm,review=step,anchor_count=len(known),new_anchors=len(known)-len(start),
                       no_edit=no_edit,ref_total=sum(i in ref for i in range(case["left"],case["right"]+1)),
                       auto_ok=sum(v["strict"] for v in evaluations.values()),
                       remaining_fails=sum(not v["strict"] for v in evaluations.values()),markers=signature,
                       decisions=decisions,initial_anchors=before))+"\n")
                    if step==3 or not eligible:
                        break
                    i=eligible[0]
                    decisions.append(dict(frame=i,ranked_before_review=eligible,keys_before=signature,status="inspection_only"))
                    inspected.add(i)
                    if i not in evaluations or evaluations[i]["strict"]:
                        no_edit+=1
                    else:
                        known[i]=ref[i][0]

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=ROOT/"results")
    replay(p.parse_args().out)

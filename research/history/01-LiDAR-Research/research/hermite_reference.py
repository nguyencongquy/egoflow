"""Standalone legacy Hermite of curve.py, separate from the Studio Auto policy."""
from common import ROOT, clock, load, make_anchor, predicted, q, restore_frames
from n1_02b.curve import interpolate_hermite
import argparse
import json
from pathlib import Path

p=argparse.ArgumentParser()
p.add_argument("--out",type=Path,default=ROOT/"results")
out=p.parse_args().out
data=load(out/"manifest.json")
frames={name:restore_frames(x) for name,x in data["frames"].items()}
with (out/"Hermite-predictions.jsonl").open("w") as sink:
    for case in data["cases"]:
        if case["task"]!="interp":
            continue
        scene=frames[case["scene"]]
        anchors=[make_anchor(scene[x["frame_index"]],x,case["track"]) for x in case["anchors"]]
        result={}
        for left,right in zip(anchors,anchors[1:]):
            queries=[q(scene[i],case["track"]) for i in case["targets"] if left.frame_index<i<right.frame_index]
            if queries:
                start=clock()
                boxes=interpolate_hermite(left,right,queries)
                ms=(clock()-start)/len(boxes)
                result.update({b.frame_index:predicted(b,requested="hermite",fallback=b.fallback_reason,algo_ms=ms) for b in boxes})
        sink.write(json.dumps(dict(case=case["key"],arm="Hermite-pure",boxes=result))+"\n")

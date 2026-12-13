"""Recompute selected logistic risks in Python scalar arithmetic from frozen coefficients."""
import argparse
import hashlib
import json
import math
from pathlib import Path

from io_data import ROOT, load, mini, noise
from rollout import observe
from research_experimental import keyframe_policy as policy

def risk(f, coefficient):
    scaled=((x-m)/s for x,m,s in zip(f,coefficient["mean"],coefficient["scale"],strict=True))
    raw=math.fsum(x*c for x,c in zip(scaled,coefficient["raw_coefficients"][0],strict=True))+coefficient["raw_intercept"][0]
    calibrated=raw*coefficient["calibration_coefficients"][0][0]+coefficient["calibration_intercept"][0]
    return 1/(1+math.exp(-calibrated))

def run(out):
    ds=mini()
    folds=load(out/"folds.json")
    n=0
    worst=0.
    check=[]
    with (out/"recommendations-B.jsonl").open() as records:
        for index,line in enumerate(records):
            if index%31:
                continue
            row=json.loads(line)
            if not row["policy"].startswith(("B-logistic","B-cost")) or row.get("risk") is None:
                continue
            scene=ds[row["scene"]]
            clock=scene["frames"]
            ref=scene["truth"][row["track"]]
            mapping={key:f"obj-{i:03}" for i,key in enumerate(sorted(scene["truth"]))}
            left, right=row["start"],row["requested_frame"]
            previous=row["known_anchors"][-2] if len(row["known_anchors"])>=2 else None
            def frozen(i):
                box=ref[i][0]
                if row["condition"]=="noise":
                    box=noise(box,row["scene"]+mapping[row["track"]],i)
                return observe(policy.Observation,scene,{"category":ref[min(ref)][1]},i,box)
            now=frozen(left)
            then=frozen(previous) if previous is not None else None
            feature=policy.features(now,then,right,clock[right]["ts"])
            expected=risk(feature,folds[scene["log"]])
            err=abs(row["risk"]-expected)
            assert math.isfinite(expected) and err<1e-10
            worst=max(worst,err)
            n+=1
            check.append((row["scene"],row["condition"],row["policy"],left,right))
    assert len(check)>100,n
    output=dict(n=n,max_abs_delta=worst,subset_digest=hashlib.sha256(repr(check).encode()).hexdigest())
    import pprint
    pprint.pprint(output)
    (out/"probability-verification.json").write_text(json.dumps(output,indent=2)+"\n")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=ROOT/"results")
    run(p.parse_args().out)

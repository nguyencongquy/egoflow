"""Leakage and numerical checks on independently assembled fixtures."""
import argparse
import gzip
import json
import math
from pathlib import Path
import hashlib
import unittest

import numpy as np
from shapely.geometry import Polygon

from n1_02b.contract import quat_from_yaw, yaw_from_quat
from n1_02b.independent_scorer import score_box_pair
from io_data import ROOT, load, mini, ref_row, dump
from baseline import shortest_path
from review import build, rank
from research_experimental.keyframe_policy import Observation, choose, features
from research_experimental.qc_signals import fit_observability

def polygon(box):
    c,s,q=box
    w,l,h=s
    a=yaw_from_quat(q)
    corners=[(c[0]+x*math.cos(a)-y*math.sin(a),c[1]+x*math.sin(a)+y*math.cos(a))
             for x,y in ((l/2,w/2),(-l/2,w/2),(-l/2,-w/2),(l/2,-w/2))]
    return Polygon(corners)

def independent_iou(a,b):
    ca,sa,_=a; cb,sb,_=b
    z=max(0,min(ca[2]+sa[2]/2,cb[2]+sb[2]/2)-max(ca[2]-sa[2]/2,cb[2]-sb[2]/2))
    intersection=polygon(a).intersection(polygon(b)).area*z
    return intersection/(math.prod(sa)+math.prod(sb)-intersection)

def read_filtered(path):
    with gzip.open(path,"rt") as rows:
        for row in rows:
            yield json.loads(row)

def source_hash(path):
    return {str(f.relative_to(path)):hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(path.rglob("*"))
            if f.is_file() and not any(p in ("node_modules","__pycache__") for p in f.parts) and ".sqlite3" not in f.name}

def verify(out):
    baseline={line.split("  ",1)[1]:line.split("  ",1)[0] for line in (ROOT/"logs/live-before.sha").read_text().splitlines()}
    checks={}
    for name,path in (("58942",ROOT.parent/"EgoFlow-CVAT-P0-Recovery/source"),("A",ROOT/"A"),("B",ROOT/"B")):
        after=source_hash(path)
        diff=sorted(k for k in set(after)|set(baseline) if after.get(k)!=baseline.get(k))
        assert not diff if name!="B" else all(k.startswith("research_experimental/") for k in diff)
        checks[name]={"files":len(after),"changes":diff,"ui_changes":[k for k in diff if k.startswith(("frontend/","n1_02b/web/"))]}
    scores=list(read_filtered(out/"review-reference-scores.jsonl.gz"))
    preds=list(read_filtered(out/"review-observations.jsonl.gz"))
    sample=sorted(((p,t) for p,t in zip(preds,scores,strict=True) if t["ref"] is not None),key=lambda b: b[0]["sample"])
    indices=np.linspace(0,len(sample)-1,min(256,len(sample)),dtype=int)
    errors=[]
    for i in indices:
        p,t=sample[i]
        assert (p["case"],p["frame"])==(t["case"],t["frame"])
        def upright(b):
            return (tuple(b["center_xyz"]),tuple(b["size_wlh"]),quat_from_yaw(yaw_from_quat(b["rotation_wxyz"])))
        a,b=upright(p["box"]),upright(t["ref"])
        predicted=score_box_pair(ref_row(a),ref_row(b))
        errors.append(abs(independent_iou(a,b)-predicted.iou_3d))
    assert max(errors)<1e-8

    # The scoring references are intentionally replaced. Advisory input is a
    # sensor-only view with neither reference labels nor identity associations.
    ds=mini({"scene-0103"})
    case=next(x for x in load(out/"review-manifest.json") if x["id"]=="case-03")
    scene=ds[case["scene"]]
    proposed={int(k):v for k,v in case["anchors"].items()}
    original=build(scene,"leak-test",case["category"],proposed)
    randomized={int(f):list(ref) for f,ref in scene["truth"][case["track"]].items()}
    rng=np.random.default_rng(20261213)
    for f,ref in randomized.items():
        if f not in proposed:
            ref[0]=(tuple(rng.normal(0,1e3,3)),ref[0][1],ref[0][2])
    mutated={**scene,"truth":{case["track"]:randomized}}
    blind=build({k:v for k,v in mutated.items() if k in ("token","frames","root")},"leak-test",case["category"],proposed)
    for method in ("motion","combined","benefit","58942-gap"):
        assert rank(original,method)==rank(blind,method)
    assert all(original[i]["box"]==blind[i]["box"] and original[i]["scores"]==blind[i]["scores"] for i in original)
    folds=load(out/"folds.json")
    for log,fold in folds.items():
        assert log not in fold["train"] and log!=fold["calibration"] and fold["calibration"] not in fold["train"]
        for name,v in fold.items():
            if name in ("raw_coefficients","raw_intercept","calibration_coefficients","calibration_intercept"):
                assert np.isfinite(v).all()
    dump(out/"independent-check.json",dict(shapely_n=len(errors),iou_max_abs=max(errors),
       policy_blind_rows=len(original),scope="upright IoU, worst-case hidden labels removed and permuted",
       folds_disjoint=len(folds),source=checks))
    print("Independent upright IoU",len(errors),max(errors),"blind rows",len(original),"folds",len(folds))

class PolicyTests(unittest.TestCase):
    def test_future_mask_and_first_anchor(self):
        a=Observation(0,0,(1,2,3),(2,4,1),(1,0,0,0),15,"vehicle.car")
        frames=[(i,i*500_000) for i in range(1,7)]
        expected=choose(a,None,frames[:3],None,{})
        unobserved={4:object(),5:object(),6:object()}
        unobserved.clear()
        self.assertEqual(expected,choose(a,None,frames[:3],None,{}))
        self.assertEqual(expected["frame"],1)
        self.assertIsNone(expected["risk"])
        self.assertTrue(expected["abstained"])
        self.assertIsNone(choose(a,None,[],None,{})["frame"])

    def test_yaw_wrap(self):
        a=Observation(0,0,(1,2,3),(2,4,1),quat_from_yaw(math.radians(179)),15,"vehicle.car")
        b=Observation(2,1_000_000,(1,2,3),(2,4,1),quat_from_yaw(math.radians(-179)),15,"vehicle.car")
        self.assertAlmostEqual(features(b,a,4,2_000_000)[4],math.log1p(2))

    def test_oracle_requires_all_and_does_not_assume_monotone(self):
        edges={(i,j):{"strict":(i,j)==(0,3)} for i in range(3) for j in range(i+1,4)}
        self.assertEqual(shortest_path([0,1,2,3],edges),[0,3])
        self.assertFalse(edges[0,2]["strict"])

    def test_single_face_refused(self):
        line=np.column_stack((np.linspace(0,4,30),np.zeros(30)))
        self.assertEqual(fit_observability(line,line)[3],"single_face")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=ROOT/"results")
    a=p.parse_args()
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(PolicyTests)
    assert unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful()
    verify(a.out)

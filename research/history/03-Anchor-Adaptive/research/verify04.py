"""Independent artifact-level checks and regression counts."""
import argparse
import csv
import gzip
import itertools
import json
from collections import Counter, defaultdict
from pathlib import Path
import sqlite3
import unittest

import numpy as np
import pandas as pd

from adaptive04 import State, pair_paths, smooth
from geometry import predict
from io_data import ROOT, dump, load, mini, special_cases
from anchor04 import check
from policy04 import advice
from run_adaptive04 import score, as_geometry


def rows(path):
    opener = gzip.open if path.suffix==".gz" else open
    with opener(path,"rt") as file:
        yield from map(json.loads,file)


def parity(historical, generated):
    result={}
    names = ("rollout-summary.csv","oracle-tracks.csv","review-paired.csv","qc-budget.csv",
             "review-summary.csv","egoprop-five-scenes.csv","qc-by-situation.csv",
             "primary-per-frame.csv.gz","review-replay.jsonl","review-selective.jsonl.gz",
             "rollout-A.jsonl","rollout-B.jsonl","folds.json")
    strip = lambda row:{k:v for k,v in row.items() if "latency" not in k and k not in ("ms","wall_ms")}
    for name in names:
        a,b = historical/name,generated/name
        if not a.exists() or not b.exists():
            result[name] = "missing"
        elif ".csv" in name:
            left,right = [pd.read_csv(x,low_memory=False) for x in (a,b)]
            result[name] = dict(rows=[len(left),len(right)],different=[k for k in left
                if "latency" not in k and not k.startswith(("p50_per_track","p95_per_track")) and
                k!="ms" and (k not in right or not left[k].equals(right[k]))])
        elif "jsonl" in name:
            sentinel=object()
            result[name] = sum(x is sentinel or y is sentinel or strip(x)!=strip(y)
                               for x,y in itertools.zip_longest(rows(a),rows(b),fillvalue=sentinel))
        else:
            result[name] = load(a)==load(b)
    result["edges"] = {b.name: sum(x!=y for x,y in itertools.zip_longest(rows(historical/b.name),rows(b)))
                       for b in sorted(generated.glob("edges-*.gz"))}
    return result


def checkpoints(base):
    collect=defaultdict(list)
    static={}
    for path in sorted(base.glob("edges-*.gz")):
        for row in rows(path):
            first=row["frames"][0]
            grouped=defaultdict(list)
            for edge in row["edges"]:
                assert edge["n"] == len(edge["strict_bits"])
                assert edge["ok"] == edge["strict_bits"].count("1")
                if edge["n"]:
                    grouped[edge["a"]].append(edge)
            nonmono=set()
            for a,edges in grouped.items():
                failure=False
                for edge in sorted(edges,key=lambda x:x["b"]):
                    if failure and edge["ok"] == edge["n"]:
                        nonmono.add(a)
                    failure |= edge["ok"] != edge["n"]
            current=[edge for edge in grouped[first] if edge["n"]==edge["ok"]]
            last=max(current,key=lambda e:e["b"]) if current else None
            collect[row["condition"]].append((last["b"]-first if last else 0,last["seconds"] if last else 0,
                                             int(bool(nonmono)),int(first in nonmono),len(row["frames"])))
            if row["track"]=="f15b074ac8ec45f290fc945a9b16ed0d":
                static[row["condition"]]={"first_endpoint":last["b"] if last else None,"optimal":row["oracle"]}
    oracle={k:dict(intervals=len(v),median=np.median(v,axis=0)[:2].tolist(),
                   any_start=int(sum(r[2] for r in v)),first=int(sum(r[3] for r in v)),
                   unavailable=sum(r[0]==0 for r in v),required=sum(r[4] for r in v))
            for k,v in collect.items()}
    b=pd.read_json(base/"policy-calibration-B.jsonl.gz",lines=True)
    calibration=b.groupby(["condition","policy"]).agg(edges=("failure","size"),
             failures=("failure","sum"),observed=("failure","mean"),expected=("risk","mean")).reset_index().to_dict("records")
    q=pd.read_csv(base/"qc-frames.csv").query('condition=="clean"')
    one={}
    for method in ("motion","midpoint","58942-ranker"):
        for tie in ("case_frame","midpoint"):
            order=[method,"case","frame"] if tie=="case_frame" or method=="midpoint" else [method,"midpoint","case","frame"]
            d=q.sort_values(order,ascending=[k in ("case","frame") for k in order]).groupby("case").head(1)
            one[f"{method}/{tie}"]=int(d.bad.sum())
    r=pd.read_json(base/"review-replay.jsonl",lines=True).query('condition=="clean" and review==1')
    forced={k:list(map(int,v)) for k,v in r.groupby("policy")[["auto_ok","edit","total"]].sum().iterrows()}
    return dict(oracle=oracle,static=static,risk=calibration,review_one=one,forced=forced)


def histories():
    out={}
    for name in ("live","snapshot","member-archive-reference"):
        with sqlite3.connect((ROOT/"db"/f"{name}.sqlite3").as_uri()+"?mode=ro",uri=True) as db:
            scen=db.execute("select scene_token,revision,curve_mode from scenes order by scene_token").fetchall()
            edits=[]
            for sid in [r[0] for r in scen]:
                undo=db.execute("select revision_after,action,boxes_before_json,track_ids_json from undo_snapshots where scene_token=? order by revision_after,snapshot_id",(sid,)).fetchall()
                previous = None
                for revision,action,raw,ids in undo:
                    current={ (b["track_id"],b["frame_index"]):b for b in json.loads(raw) if b.get("source")=="keyframe"}
                    if previous and revision==previous[0]+1:
                        for key in previous[2].keys() & current.keys():
                            a,b=previous[2][key],current[key]
                            pa,pb=([a[k] for k in ("center_xyz","size_wlh","rotation_wxyz")],
                                   [b[k] for k in ("center_xyz","size_wlh","rotation_wxyz")])
                            if pa!=pb:
                                category=b.get("nuscenes_category","vehicle.car")
                                edits.append(dict(scene=sid,revision=previous[0],action=previous[1],frame=key[1],
                                                  **score(pa,pb,category)))
                    previous=(revision,action,current,ids)
            out[name] = {"scenes":scen,"consecutive_revision_changes":edits}
    return out


def named(out):
    ds=mini({"scene-0103","scene-0916"})
    reference_dir=ROOT.parent/"G05-EgoFlow-Research-Integrated/demo/scenarios/references"
    summary={}
    selected={x["id"]:x for x in special_cases(ds)}
    arch=load(reference_dir/"03.json")
    case=selected["case-03"]
    scene=ds[case["scene"]]
    lr=case["left"],case["right"]
    arm=load(out/"adaptive-cases.json")
    ars = {r["frame_index"]:r for r in arch}
    summary["case-03_archive"]={}
    for method in ("auto","single","multi"):
        values=[(r["frame"],score(r["box"],[ars[r["frame"]][k] for k in
                        ("center_xyz","size_wlh","rotation_wxyz")],case["category"]))
                for r in arm["case-03"][method] if r["frame"] in ars]
        summary["case-03_archive"][method]=dict(n=len(values),strict=sum(v["ok"] for _,v in values),
                         iou70=sum(v["iou"]>=0.7 for _,v in values),mean=float(np.mean([v["iou"] for _,v in values])),metrics=values)
    case=selected["bus"]
    scene=ds[case["scene"]]
    truth=scene["truth"][case["track"]]
    anc=case["anchors"] | {5:truth[5][0]}
    values=[]
    for a,b in ((0,5),(5,10)):
        boxes,diag=predict(scene,"target",case["category"],a,b,anc[a],anc[b])
        values.extend(score(as_geometry(p),truth[p.frame_index][0],truth[p.frame_index][1]) for p in boxes)
    summary["bus_isolated_split"]=dict(n=len(values),ok=sum(x["ok"] for x in values),mean=float(np.mean([v["iou"] for v in values])),
                                     annotation=case["category"],reference=truth[0][1])
    return summary


class Tests(unittest.TestCase):
    def test_two_paths_forward_reverse(self):
        states=[[State(0,0,0,0)],[State(1,0,0,0),State(1,1,0,0.3)],
            [State(2,0,0,0),State(2,2,0,0.5)],[State(3,0,0,0)]]
        t=np.array([0,0.4,1.4,2.0])
        p=pair_paths(states,t)
        r=pair_paths(states[::-1],t[::-1])
        self.assertEqual(p[0][1],(0,0,0,0))
        self.assertNotEqual(p[0][1],p[1][1])
        self.assertEqual(list(p[0][1]),list(reversed(r[0][1])))
        self.assertAlmostEqual(p[0][0],r[0][0])

    def test_pinned(self):
        x=smooth(np.array([2,7,1,9]),[1,1,1,1],np.array([0,0.45,1.25,1.8]),0.25)
        self.assertEqual((x[0],x[-1]),(2,9))
        self.assertTrue(np.isfinite(x).all())

    def test_first_anchor_ignores_hidden(self):
        h=[(1,((0,0,0),(2,5,2),(1,0,0,0)))]
        self.assertEqual(advice([500000*n for n in range(10)],h,"keep"),(5,"inspect_second_anchor","unknown"))
        self.assertEqual(advice([500000*n for n in range(10)],h,"insufficient_evidence"),(5,"inspect_second_anchor","unknown"))

    def test_no_scan(self):
        fr={"calib":{"translation":[0,0,0],"rotation":[1,0,0,0]},
            "ego":{"translation":[0,0,0],"rotation":[1,0,0,0]},"path":"not-real.bin"}
        self.assertEqual(check(((0,0,0),(2,4,1.3),(1,0,0,0)),"vehicle.car",fr,"/")["action"],
                         "insufficient_evidence")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--base",type=Path,default=ROOT/"full")
    p.add_argument("--out",type=Path,default=ROOT/"results")
    p.add_argument("--tests-only",action="store_true")
    a=p.parse_args()
    assert unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful()
    if not a.tests_only:
        dump(a.out/"checkpoints.json",checkpoints(a.base))
        dump(a.out/"parity.json",parity(ROOT.parent/"EgoFlow-Keyframe-Study-20261213T0246+0700"/"results",a.base))
        dump(a.out/"snapshot-audit.json",histories())
        dump(a.out/"regression-details.json",named(a.out))

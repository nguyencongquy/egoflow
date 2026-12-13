"""Check replay parity, lifecycle evidence and upstream hashes."""
from __future__ import annotations
import argparse
from collections import Counter
import hashlib
import json
import math
import re
from pathlib import Path

from common import ROOT, dump, load

TIMES={"algo_ms","read_ms","fitMs","groundMs"}

def without_timing(x):
    if isinstance(x,dict):
        return {k:without_timing(v) for k,v in x.items() if k not in TIMES}
    if isinstance(x,list):
        return [without_timing(v) for v in x]
    return x

def geometry_delta(a,b):
    return max(math.dist(a["center_xyz"],b["center_xyz"]),math.dist(a["size_wlh"],b["size_wlh"]),
               min(math.dist(a["rotation_wxyz"],b["rotation_wxyz"]),
                   math.dist(a["rotation_wxyz"],[-q for q in b["rotation_wxyz"]])))

def verify(out):
    a,b=(out/"A-predictions.jsonl",out/"B-off-predictions.jsonl")
    count=Counter()
    for row,other in zip(a.open(),b.open(),strict=True):
        aa,bb=json.loads(row),json.loads(other)
        assert (aa["case"],aa["arm"],aa["boxes"].keys()) == (bb["case"],bb["arm"],bb["boxes"].keys())
        for i,box in aa["boxes"].items():
            second=bb["boxes"][i]
            if "center_xyz" in box:
                assert geometry_delta(box,second)<1e-11,(aa["case"],i,aa["arm"])
                count["prediction_geometry_equal"]+=1
            else:
                count["prediction_both_missing"]+=1
            assert without_timing(box)==without_timing(second),(aa["case"],i,aa["arm"])
        count["arm_case_rows_equal"]+=1
    for row,other in zip((out/"service-A.jsonl").open(),(out/"service-B-off.jsonl").open(),strict=True):
        aa,bb=json.loads(row),json.loads(other)
        if (aa["case"],aa["frame"]) != (bb["case"],bb["frame"]):
            raise AssertionError((aa["case"],bb["case"]))
        for value in (aa,bb):
            for item in value["boxes"]:
                item.pop("updated_at_utc",None)
        assert without_timing(aa)==without_timing(bb),(aa["case"],aa["frame"])
        count["service_rows_equal"]+=1
    print("off parity",count)
    dump(out/"off-parity.json",dict(count))

def hash_files(path):
    entries=[]
    for f in sorted(path.rglob("*")):
        if f.is_file() and not any(p in ("node_modules","__pycache__") for p in f.parts) and ".sqlite3" not in f.name:
            with f.open("rb") as handle:
                entries.append((str(f.relative_to(path)),hashlib.file_digest(handle,"sha256").hexdigest()))
    return entries

def provenance(live,out):
    before={line.split("  ",1)[1]:line.split("  ",1)[0] for line in (ROOT/"logs/live-before.sha").read_text().splitlines()}
    sources={}
    for label,path in (("live",live/"source"),("A",ROOT/"A"),("B",ROOT/"B")):
        actual=dict(hash_files(path))
        (out/f"{label}-after.sha").write_text("".join(f"{digest}  {name}\n" for name,digest in actual.items()))
        changes=sorted(name for name in set(before)|set(actual) if before.get(name)!=actual.get(name))
        ui=[name for name in changes if name.startswith(("frontend/","n1_02b/web/"))]
        assert not ui,ui
        assert not changes if label in ("live","A") else all(name.startswith("research_experimental/") for name in changes)
        sources[label]=dict(files=len(actual),changed=changes,ui_changed=ui)
    dump(out/"source-check.json",sources)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=ROOT/"results")
    p.add_argument("--live",type=Path,default=ROOT.parent/"EgoFlow-CVAT-P0-Recovery")
    a=p.parse_args()
    verify(a.out)
    provenance(a.live,a.out)

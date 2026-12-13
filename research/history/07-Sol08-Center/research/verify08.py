"""Determinism check, package evidence, and independent polygon IoU cross-check."""
import hashlib,json
from collections import Counter
from archive06 import records
from common08 import S07
from check06 import polygon_iou
from io_data import ROOT,dump
from n1_02b.contract import yaw_from_quat,quat_from_yaw
from evaluate08 import rating

def stable(row):
    if isinstance(row,dict):
        return {k:stable(x) for k,x in row.items() if k!="ms"}
    if isinstance(row,list):
        return [stable(x) for x in row]
    return row

def main():
    out=ROOT/"results"
    d=hashlib.sha256()
    n=Counter(); m=Counter();pairs=0;worst=0
    for section in ("pairs","roll","intervals"):
        path=f"{section}-predictions.jsonl.gz"
        old={r["id"]:r for r in records(out/path)}
        for r in records(ROOT/"scratch/repeat"/path):
            first=old[r["id"]]
            if section=="pairs":
                kept=first["modes"].keys()&r["modes"].keys()
                first=first|dict(modes={k:first["modes"][k] for k in kept})
                r=r|dict(modes={k:r["modes"][k] for k in kept})
                m[section]+=len(kept)
            assert stable(r)==stable(first),(section,r["id"])
            n[section]+=1
            d.update(json.dumps(stable(r),sort_keys=True,separators=(",",":")).encode())
        del old
        for i,row in enumerate(records(out/f"{section}-scores.jsonl.gz")):
            if i%379 or not row["ref"] or not row["box"]: continue
            upright=lambda b:(b[0],b[1],quat_from_yaw(yaw_from_quat(b[2])))
            a,b=map(upright,(row["box"],row["ref"]))
            v=rating(a,b)
            oracle=polygon_iou(a,b)
            worst=max(worst,abs(v["iou"]-oracle))
            pairs+=1
    assert worst<1e-8
    dump(out/"verification.json",dict(deterministic_requests=n,selected_modes=m,non_timing_sha256=d.hexdigest(),
        independent_upright_boxes=pairs,max_iou_difference=worst))
if __name__=="__main__":
    main()

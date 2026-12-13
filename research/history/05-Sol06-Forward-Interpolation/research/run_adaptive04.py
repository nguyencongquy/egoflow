"""Score-blind inference followed by a separate evaluator pass."""
import argparse
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
from time import perf_counter
import numpy as np

from adaptive04 import scan, solve
from geometry import predict, strict
from io_data import ROOT, dump, load, mini, noise, ref_row, runs, special_cases
from n1_02b.independent_scorer import score_box_pair


def as_geometry(box):
    return box.center_xyz, box.size_wlh, box.rotation_wxyz


def cases(ds, limit):
    for name, scene in ds.items():
        tracks = sorted(scene["truth"], key=lambda t: hashlib.sha256(("20261213" + t).encode()).digest())
        selected = 0
        for tid in tracks:
            truth = scene["truth"][tid]
            if truth[min(truth)][1] != "vehicle.car":
                continue
            interval = next((i for i in runs(truth) if len(i) >= 9), None)
            if interval is None:
                continue
            left, right = interval[0], interval[8]
            anchors = {i: truth[i][0] for i in (left, right)}
            case = dict(id=f"{name}-{selected:02d}", scene=name, left=left, right=right,
                        category="vehicle.car", track=tid, anchors=anchors)
            yield case | {"condition": "clean"}
            yield case | {"condition": "noise", "anchors": {i: noise(b, name+tid, i) for i, b in anchors.items()}}
            selected += 1
            if selected >= limit:
                break
    for case in special_cases(ds):
        yield case | {"condition": "manual" if case["id"] != "0655" else "named_clean"}


def score(box, gt, category):
    s = score_box_pair(ref_row(box), ref_row(gt))
    return dict(ok=strict(s, category), iou=s.iou_3d, bev=s.bev_iou, xyz=s.xyz_err_m, xy=s.xy_err_m,
                yaw=s.yaw_err_deg, z=abs(box[0][2]-gt[0][2]), yaw_flip=s.yaw_err_deg > 90,
                bottom=abs(box[0][2]-box[1][2]/2-gt[0][2]+gt[1][2]/2), size_l1=sum(abs(a-b) for a,b in zip(box[1],gt[1])))


def main(out, limit):
    ds = mini()
    out.mkdir(parents=True, exist_ok=True)
    cohort = list(cases(ds, limit))
    with gzip.open(out/"adaptive-decisions.jsonl.gz", "wt") as fd:
        for case in cohort:
            left, right = case["left"], case["right"]
            scene = {k:v for k,v in ds[case["scene"]].items() if k in ("token","frames","root","log")}
            anchors = case["anchors"]
            begin = perf_counter()
            old, diag = predict(scene, "target", case["category"], left, right, anchors[left], anchors[right])
            prior = [anchors[left], *map(as_geometry, old), anchors[right]]
            before = scan.cache_info()
            proposals, detail = solve(scene["frames"][left:right+1], prior, scene["root"], case["category"], use_road=True)
            after = scan.cache_info()
            elapsed = (perf_counter()-begin)*1000
            row = {**{k:v for k,v in case.items() if k != "track"}, "log": scene["log"],
                   "curve": diag, "prior": prior, "proposals": proposals, "diagnostics": detail,
                   "wall_ms": elapsed, "scan_reads": after.misses-before.misses,
                   "scan_cache_hits": after.hits-before.hits}
            fd.write(json.dumps(row, separators=(",",":"))+"\n")
    lookup = {(c["id"],c["condition"]): c for c in cohort}
    alternatives = {}
    for name, scene in ds.items():
        by_frame = defaultdict(list)
        for track, boxes in scene["truth"].items():
            if boxes[min(boxes)][1].startswith("vehicle."):
                for fr, t in boxes.items():
                    by_frame[fr].append((track,t[0]))
        alternatives[name] = by_frame
    groups = defaultdict(list)
    named = {}
    with gzip.open(out/"adaptive-decisions.jsonl.gz", "rt") as fd, gzip.open(out/"adaptive-frames.jsonl.gz", "wt") as fs:
        for line in fd:
            row = json.loads(line)
            c = lookup[row["id"],row["condition"]]
            truth = ds[c["scene"]]["truth"][c["track"]]
            by_method = defaultdict(list)
            for j, base in enumerate(row["prior"][1:-1],1):
                frame = c["left"]+j
                gt = truth[frame][0] if frame in truth else None
                variants = {method: row["proposals"].get(method,{}).get(str(j)) for method in ("single","multi","multi_road")}
                methods = {"auto":None, **variants}
                base_eval = score(base, gt, c["category"]) if gt is not None else {"ok":False}
                for method, p in methods.items():
                    b = p if p is not None else base
                    checks = score(b,gt,c["category"]) if p is not None and gt is not None else base_eval
                    competing = [other for track, other in alternatives[c["scene"]][frame]
                                 if track != c["track"] and np.linalg.norm(np.subtract(other[0],b[0])) < 5]
                    overlap = max([score_box_pair(ref_row(b),ref_row(other)).iou_3d for other in competing], default=0.)
                    record = dict(id=c["id"],scene=c["scene"],log=row["log"],condition=c["condition"],frame=frame,
                                  method=method, proposed=p is not None, reference_missing=gt is None,box=b,ref=gt,
                                  base_ok=base_eval["ok"],neighbor_iou=overlap, competing=overlap>=0.25 and overlap>checks.get("iou",0),
                                  match_coverage=variants["single"] is not None and variants["multi"] is not None, **checks)
                    fs.write(json.dumps(record,separators=(",",":"))+"\n")
                    by_method[method].append(record)
            for method, rows in by_method.items():
                groups[c["condition"],method].append((row,rows))
            if c["id"] in ("0655","bus","case-03","case-04"):
                named[c["id"]] = by_method

    summaries = []
    log_summaries = []
    details = []
    for (condition, method), data in groups.items():
        rows = [r for _, rr in data for r in rr]
        tallies = {}
        for log in sorted({r["log"] for r in rows}):
            a = [r for r in rows if r["log"]==log]
            tallies[log] = [sum(r["ok"]-r["base_ok"] for r in a),len(a)]
            log_summaries.append(dict(condition=condition,method=method,log=log,
                total=len(a),ok=sum(r["ok"] for r in a),base_ok=sum(r["base_ok"] for r in a),
                proposed=sum(r["proposed"] for r in a)))
        vals = np.array(list(tallies.values()))
        draws = vals[np.random.default_rng(20261213).integers(len(vals),size=(2000,len(vals)))].sum(axis=1)
        loo = [(vals.sum(axis=0)-r).tolist() for r in vals] if len(vals)>1 else []
        m = [r for r in rows if r["match_coverage"]]
        for row, rr in data:
            details.append(dict(id=row["id"],log=row["log"],reason=row["diagnostics"]["reason"],condition=condition,method=method,
                                total=len(rr),pass_count=sum(r["ok"] for r in rr),proposals=sum(r["proposed"] for r in rr)))
        summaries.append(dict(condition=condition,method=method,total=len(rows),anchors=2*len(data),ok=sum(r["ok"] for r in rows),
           whole=sum(all(r["ok"] for r in rr) for _,rr in data),segments=len(data),
           whole095=sum(all(r.get("iou",0)>=0.95 for r in rr) for _,rr in data),
           missing=sum(r["reference_missing"] for r in rows),proposed=sum(r["proposed"] for r in rows),
           harmed=sum(r["base_ok"] and not r["ok"] for r in rows),helped=sum(r["ok"] and not r["base_ok"] for r in rows),
           matched=[sum(r["ok"] for r in m),len(m)],competing=sum(r["competing"] for r in rows),
           error_quantiles={k:np.quantile([r[k] for r in rows if k in r],[.50,.95]).tolist()
                            for k in ("iou","bev","xyz","xy","yaw","z","bottom","size_l1")},
           yaw_flips=sum(r.get("yaw_flip",False) for r in rows),mean_iou=float(np.mean([r.get("iou",0) for r in rows])),
           interval=np.quantile(draws[:,0]/draws[:,1],[.025,.975]).tolist(),leave_one_log_out=loo,
           ms=np.quantile([r["wall_ms"] for r,_ in data],[.50,.95]).tolist()))
    dump(out/"adaptive-summary.json",summaries)
    dump(out/"adaptive-by-log.json",log_summaries)
    dump(out/"adaptive-by-segment.json",details)
    dump(out/"adaptive-cases.json",named)
    print(len(cohort), "segments scored")
    for s in summaries:
        print(s["condition"], s["method"], s["ok"], s["total"], "changed", s["proposed"], "net", s["helped"]-s["harmed"])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=ROOT/"results")
    p.add_argument("--limit", type=int, default=20)
    a = p.parse_args()
    main(a.out,a.limit)

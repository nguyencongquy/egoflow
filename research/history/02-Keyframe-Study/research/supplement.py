"""Small optional B4 and source audit. No product mutation and no reuse of member code."""
import argparse
from dataclasses import asdict
import hashlib
import json
import math
from pathlib import Path
from time import perf_counter
from zipfile import ZipFile

from n1_02b.contract import PoseTransform
from n1_02b.lidar_refiner import LidarRefinerConfig, refine_segment_with_lidar
from n1_02b.store import StoredFrame
from geometry import measure, predict
from io_data import ROOT, anchor, dump, load, mini, noise, special_cases


def frame(scene,i):
    f=scene["frames"][i]
    args=[PoseTransform(tuple(f[k]["translation"]),tuple(f[k]["rotation"])) for k in ("calib","ego")]
    return StoredFrame(scene["token"],f["sample"],i,f["ts"],f["path"],*args,{})

def frame_metrics(items,track,cat):
    return [(b.frame_index,measure(b,track[b.frame_index][0],cat))
              for b in items if b.frame_index in track]

def add_summaries(output, case, label, items, track, cat, dt, orig):
    baseline={i:m for i,m in frame_metrics(orig,track,cat)}
    stats=frame_metrics(items,track,cat)
    output.append(dict(case=case,arm=label,n=len(stats),auto_ok=sum(m["strict"] for _,m in stats),
        high_quality=sum(m["hq"] for _,m in stats),mean_iou= sum(m["iou"] for _,m in stats)/max(1,len(stats)),elapsed_ms=dt,
        wins=sum(m["iou"]-baseline[i]["iou"]>1e-9 for i,m in stats),
        losses=sum(baseline[i]["iou"]-m["iou"]>1e-9 for i,m in stats),
        benchmarks=[dict(frame=i,**m) for i,m in stats]))

def run(out):
    data=mini({"scene-0103","scene-0655","scene-0916"})
    output=[]
    for case in special_cases(data):
        scene=data[case["scene"]]
        ref=scene["truth"][case["track"]]
        l,r=case["left"],case["right"]
        fr={i:frame(scene,i) for i in range(l,r+1)}
        for condition in ("original","noisy-endpoints"):
            geometry={i:b if condition=="original" else noise(b,case["id"],i) for i,b in case["anchors"].items()}
            original,_=predict(scene,"offline",case["category"],l,r,geometry[l],geometry[r])
            for mode in ("auto","c09_2a","c09_ma"):
                t0=perf_counter()
                boxes,diag=predict(scene,"offline",case["category"],l,r,geometry[l],geometry[r],mode)
                add_summaries(output,case["id"],f"{condition}/{mode}",boxes,ref,case["category"],(perf_counter()-t0)*1e3,original)
                output[-1]["diagnostics"]=diag
            if case["id"]!="0655":
                t0=perf_counter()
                boxes=refine_segment_with_lidar(anchor(scene,"offline",l,geometry[l]),anchor(scene,"offline",r,geometry[r]),
                        original,fr,scene["root"],category_name=case["category"],
                        config=LidarRefinerConfig(use_20hz_sweeps=False,use_adjacent_keyframes=False,use_camera_check=False))
                add_summaries(output,case["id"],f"{condition}/wp4-keyframe",boxes["combined_boxes"],ref,case["category"],
                              (perf_counter()-t0)*1e3,original)
                output[-1]["accepted"]=sum(bool(item["accepted"]) for item in boxes["per_box_diagnostics"])
                output[-1]["diagnostics"]=boxes["per_box_diagnostics"]
    dump(out/"B4-limited.json",output)
    zip_path=ROOT.parent/"EgoFlow-Fitting-Research.zip"
    with ZipFile(zip_path) as z:
        names=z.namelist()
        member="EgoFlow-Fitting-Research/benchmark/baseline/unique-summary.csv"
        (out/"member-fitting-archived-summary.csv").write_bytes(z.read(member))
        db_name="EgoFlow-Fitting-Research/demo/demo_database/verified.sqlite3"
        db=ROOT/"db"/"member-archive-reference.sqlite3"
        if not db.exists():
            db.write_bytes(z.read(db_name))
        import sqlite3
        with sqlite3.connect(db.as_uri()+"?mode=ro",uri=True) as conn:
            rows=conn.execute("SELECT scene_token,revision FROM scenes WHERE scene_token IN ('research-03','research-08')").fetchall()
            revs=conn.execute("SELECT scene_token,revision_after,action FROM undo_snapshots WHERE scene_token='research-03' ORDER BY revision_after").fetchall()
        exposure=load(ROOT.parent/"G05-PHASE-C/C10/results/exposure_splits.json")
        dump(out/"member-exposure-audit.json",dict(fitting_archive=str(zip_path),archived_db_revisions=rows,archived_case03_history=revs,
            adaptive_named_members=[i for i in names if "adaptive" in i.lower()],member_report_retained_at="artifacts/imports/EgoFlow-Nghien-cuu-Fitting-va-Noi-suy-3D.md",
            exposure_summary={k:v.get("exposure_notes") for k,v in exposure["splits"].items()},
            mini_logs=exposure["mini_scene_to_log_token"],holdout="Not established by the available split provenance"))
    print("B4 arms",len(output))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=ROOT/"results")
    run(p.parse_args().out)

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import subprocess

import numpy as np

from common import (ROOT, MODES, MANUAL, as_record, build_manifest, clock, dump, global_scan, inside_local, load,
                    local_rotation, make_anchor, obs_path, predicted, q, raw_scan, restore_frames, scan,
                    sensor_pose, snapshot_copy, tuple_q, xyz_box)
from n1_02b.config import load_config
from n1_02b.contract import quat_from_yaw, quat_mul, yaw_from_quat
from n1_02b.motion_adapters import predict_segment_boxes_with_diagnostics
from n1_02b.propagate import bounded_extrapolation_window, compute_bounded_extrapolation
from n1_02b.service import StudioService
from n1_02b.store import StudioStore


class JsFit:
    def __init__(self, source):
        self.proc = subprocess.Popen(["node", str(ROOT/"research/run_fit.mjs"),
                                      str(source/"n1_02b/web/js/lidar-fit.js")],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def run(self, frame, path, box, category):
        if not path.is_file():
            return {}
        read = clock()
        points = np.round(raw_scan(path).astype(float), 3)
        rot, t = sensor_pose(frame)
        local = rot.inv().apply(np.array(box["center_xyz"])-t)
        orientation = rot.inv()*local_rotation(box["rotation_wxyz"])
        local_q = tuple_q(orientation)
        w,l,h = box["size_wlh"]
        points = points[(np.linalg.norm(points[:,:2]-local[:2],axis=1)<=math.hypot(l/2+2,w/2+2))
                        & (np.abs(points[:,2]-local[2])<=h/2+.9)]
        data = {"box":dict(center_lidar_xyz=list(local),size_wlh=[w,l,h],rotation_lidar_wxyz=local_q,
                           yaw_lidar_deg=round(math.degrees(yaw_from_quat(local_q)),4),nuscenes_category=category),
                "samples":points.tolist(),"neighbors":[]}
        read_ms = clock() - read
        self.proc.stdin.write(json.dumps(data)+"\n")
        self.proc.stdin.flush()
        result = json.loads(self.proc.stdout.readline())
        outputs = {}
        for label, field in (("JS-Fit","fit"),("JS-Z22","ground")):
            trial = result[field]
            current = xyz_box(box)
            if trial["accepted"]:
                current["center_xyz"] = tuple(rot.apply(trial["center"])+t)
                yaw_diff = math.radians(trial["yaw"]-data["box"]["yaw_lidar_deg"])
                current["rotation_wxyz"] = tuple_q(rot*local_rotation(quat_mul(quat_from_yaw(yaw_diff),local_q)))
            outputs[label] = predicted(current,label,accepted=trial["accepted"],reason=trial["reason"],
                                       read_ms=read_ms,algo_ms=result[field+"Ms"])
        return outputs

    def close(self):
        self.proc.stdin.close()
        assert self.proc.wait(timeout=5)==0


def interp(case, anchors, frames, mode, selection=None):
    outputs={}
    for i,(left,right) in enumerate(zip(anchors,anchors[1:])):
        start = clock()
        queries = [q(frames[k],left.track_id) for k in case["targets"] if left.frame_index<k<right.frame_index]
        if not queries:
            continue
        requested = selection(left,right,anchors) if selection else mode
        preds, diag = predict_segment_boxes_with_diagnostics(left,right,queries,curve_mode=requested,
            category_name=case["category"],left_adjacent=anchors[i-1] if i else None,
            right_adjacent=anchors[i+2] if i+2<len(anchors) else None)
        per = (clock()-start)/len(queries)
        for b in preds:
            outputs[b.frame_index] = predicted(b,requested=requested, fallback=b.fallback_reason,
                                               checkpoint=diag.get("checkpoint_id"),algo_ms=per)
    return outputs


def baseline_case(case, anchors, frames, base, js):
    task = case["task"]
    if task=="track":
        return {"A-hold":{i:predicted(anchors[0],"hold",algo_ms=0) for i in case["targets"]}}
    if task=="interp":
        return {label:interp(case,anchors,frames,mode) for label,mode in
            [("A-"+m,m) for m in MODES]}
    if task=="forward":
        start = clock()
        records = [as_record(a,case["category"]) for a in anchors]
        boxes = compute_bounded_extrapolation(frames,records,[])
        _, reason = bounded_extrapolation_window(frames,*records[-2:],[])
        elapsed = clock()-start
        return {"A-bounded":{i: next((predicted(b,algo_ms=elapsed/max(1,len(boxes)),reason=reason)
                  for b in boxes if b.frame_index==i),dict(method="missing",reason=reason)) for i in case["targets"]}}
    initial = interp(case,anchors,frames,"auto")
    results = {"A-unfitted":initial}
    for i, box in initial.items():
        for label, item in js.run(frames[i],obs_path(base,frames[i]),box,case["category"]).items():
            results.setdefault(label,{})[i] = item
    return results


def manual_service(case, anchors, out, label):
    db = out/"db"/(label+"-"+case["condition"]+"-"+case["task"]+".sqlite3")
    db.parent.mkdir(exist_ok=True)
    snapshot_copy(db)
    import sqlite3
    with sqlite3.connect(db) as conn:
        for table in ("boxes","absence_intervals","undo_snapshots","qa_issues","audit_events"):
            conn.execute(f"DELETE FROM {table} WHERE scene_token=?",(MANUAL,))
        conn.execute("UPDATE scenes SET curve_mode='auto',auto_interpolate=1 WHERE scene_token=?",(MANUAL,))
    with open(out/(f"service-{label}.jsonl"),"a") as sink:
        service = StudioService(StudioStore(db),load_config(db_path=db))
        for anchor in anchors:
            payload = dict(frame_index=anchor.frame_index,base_revision=service.store.get_scene(MANUAL).revision,
                           track_id=anchor.track_id,nuscenes_category=case["category"],frame="global",
                           auto_extrapolate=True,**xyz_box(anchor))
            service.upsert_box(MANUAL,payload)
        initial = service.store.get_scene(MANUAL).revision
        seq = list(case["targets"])
        if case["task"]=="track":
            seq = [10]+seq
        for nth,i in enumerate(seq):
            start=clock()
            answer=service.get_frame(MANUAL,i,stride=1)
            elapsed=clock()-start
            assert answer["scene"]["revision"]==initial
            item = dict(case=case["key"],frame=i,read_ms=elapsed,order="direct" if nth==0 and case["task"]=="track" else "sequence",
                        timestamp=answer["frame"]["timestamp_us"], points=len(answer["points_xyz"]),
                        boxes=answer["boxes"],previews=answer["previews"],revision=initial)
            sink.write(json.dumps(item)+"\n")
        service.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("arm",choices=("A","B"))
    parser.add_argument("--out",type=Path,default=ROOT/"results")
    parser.add_argument("--modules",default="none",
                        help="all or comma-separated selector,size,track,fit,ground,forward,smooth,wp4")
    parser.add_argument("--scene",help="Run just this manifest scene, with a separate result shard")
    args=parser.parse_args()
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=True)
    manifest=out/"manifest.json"
    if not manifest.exists():
        if args.arm!="A":
            raise RuntimeError("Run A and freeze the manifest first")
        build_manifest(out)
    matrix=load(manifest)
    frames_by_scene={scene:restore_frames(input_frames) for scene,input_frames in matrix["frames"].items()}
    source=ROOT/args.arm
    js=JsFit(source)
    available={"selector","size","track","fit","ground","forward","smooth","wp4"}
    selected=available if args.modules=="all" else set() if args.modules=="none" else set(args.modules.split(","))
    if not selected <= available or (args.arm=="A" and selected):
        parser.error("research modules only run on B")
    if selected:
        from candidate import candidate_case as run_candidate
    seen=set()
    def first(*key):
        if key in seen:
            return False
        seen.add(key)
        return True
    run_label=args.arm+("-off" if args.arm=="B" and not selected else "")
    if not selected:
        (out/(f"service-{run_label}.jsonl")).write_text("")
    suffix="-"+args.scene if args.scene else ""
    chosen=[c for c in matrix["cases"] if args.scene is None or c["scene"]==args.scene]
    with (out/(run_label+suffix+"-predictions.jsonl")).open("w") as rows:
        for number,case in enumerate(chosen):
            ff=frames_by_scene[case["scene"]]
            base=Path(matrix["roots"][case["scene"]])
            anchors=[make_anchor(ff[box["frame_index"]],box,case["track"]) for box in case["anchors"]]
            if not selected and case["scene"]==MANUAL and case["task"]!="fit":
                manual_service(case,anchors,out,run_label)
            arms=(run_candidate(case,anchors,ff,base,selected,first) if selected
                  else baseline_case(case,anchors,ff,base,js))
            for label,predictions in arms.items():
                rows.write(json.dumps(dict(case=case["key"],arm=label,boxes=predictions))+"\n")
            if number%500==0:
                print(args.arm,number,"/",len(chosen),case["scene"],flush=True)
    js.close()


if __name__=="__main__":
    main()

from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import csv
from functools import lru_cache
import gzip
import json
import math
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from common import ROOT, MANUAL, local_rotation, load, dump, xyz_box
from n1_02b.contract import wrap_angle_rad, yaw_from_quat
from n1_02b.independent_scorer import score_box_pair


def bottom(box):
    return box["center_xyz"][2] + local_rotation(box["rotation_wxyz"]).apply([0,0,-box["size_wlh"][2]/2])[2]


def bottom_corners(box):
    w,l,h = box["size_wlh"]
    return np.asarray(box["center_xyz"])[2] + local_rotation(box["rotation_wxyz"]).apply(
        [[x*l/2, y*w/2,-h/2] for x,y in ((-1,-1),(-1,1),(1,-1),(1,1))]
    )[:,2]


def frame_groups(label, i, track, refs, situations, ff):
    rows = refs[label]
    gt = rows[str(i)].get(track)
    if gt is None:
        return ""
    tags = []
    def pos(j):
        a = rows.get(str(j),{}).get(track)
        return np.array(a["center_xyz"]) if a else None
    def time(j):
        return float(ff[label][j]["timestamp_us"])*1e-6
    end = pos(i); start = pos(i-1); pp = pos(i-2)
    if start is not None:
        dt = time(i)-time(i-1)
        speed = np.linalg.norm((end-start)[:2])/dt
        previous = rows[str(i-1)][track]
        turn = abs(math.degrees(wrap_angle_rad(yaw_from_quat(gt["rotation_wxyz"])-yaw_from_quat(previous["rotation_wxyz"]))))/dt
        if speed <.3: tags.append("stationary")
        if speed >=.3 and turn<5: tags.append("straight")
        if turn>=10: tags.append("turn")
        if abs(end[2]-start[2])/max(1,np.linalg.norm((end-start)[:2]))>=.06:
            tags.append("slope")
        if pp is not None:
            old_dt = time(i-1)-time(i-2)
            old_speed = np.linalg.norm((start-pp)[:2])/old_dt
            if abs(speed-old_speed)/((dt+old_dt)/2)>=1.5:
                tags.append("accel" if speed>old_speed else "brake")
    early = pos(i-4)
    if early is not None:
        start_q = rows[str(i-4)][track]["rotation_wxyz"]
        yaw = yaw_from_quat(start_q)
        lateral = abs(np.dot((end-early)[:2],[-math.sin(yaw),math.cos(yaw)]))
        turn = abs(math.degrees(wrap_angle_rad(yaw_from_quat(gt["rotation_wxyz"])-yaw)))
        if lateral>=1 and turn<=10:
            tags.append("lateral_proxy")
    if gt["points"]<=10: tags.append("sparse")
    if int(gt["visibility"])<=2: tags.append("occluded")
    if any(math.dist(gt["center_xyz"][:2],other["center_xyz"][:2])<=5 for ident,other in situations(label,i)[1]
           if ident!=track):
        tags.append("crowded")
    return ";".join(tags)


def score_run(out, arms):
    manifest=load(out/"manifest.json")
    reference=load(out/"reference-only.json")
    cases={c["key"]:c for c in manifest["cases"]}
    ref_rows=reference["frames"]
    bounds={}
    for scene, frame_rows in ref_rows.items():
        for idx, labels in frame_rows.items():
            for inst in labels:
                key=(scene,inst)
                low,high=bounds.get(key,(int(idx),int(idx)))
                bounds[key]=(min(low,int(idx)),max(high,int(idx)))

    @lru_cache(maxsize=500)
    def nearby(scene,i):
        records=list((k,v) for k,v in ref_rows[scene][str(i)].items() if v["category"].startswith("vehicle."))
        tree=cKDTree([v["center_xyz"][:2] for _,v in records]) if records else None
        return tree,records,max((math.hypot(*v["size_wlh"])/2 for _,v in records),default=0)

    @lru_cache(maxsize=100_000)
    def score(scene, i, ident, center, dimensions, rot, check_other):
        gt=ref_rows[scene][str(i)].get(ident)
        box=dict(center_xyz=center,size_wlh=dimensions,rotation_wxyz=rot)
        metrics={}
        if gt:
            obj=score_box_pair(box,gt)
            metrics=dict(iou=obj.iou_3d,xy=obj.xy_err_m,xyz=obj.xyz_err_m,yaw=obj.yaw_err_deg,flip=obj.yaw_err_deg>150,
                         bottom=bottom(box)-bottom(gt),w=dimensions[0]-gt["size_wlh"][0],
                         l=dimensions[1]-gt["size_wlh"][1],h=dimensions[2]-gt["size_wlh"][2],
                         bottom_corner_mae=float(np.mean(np.abs(bottom_corners(box)-bottom_corners(gt)))))
        if check_other:
            tree,records,max_radius=nearby(scene,i)
            threshold=metrics.get("iou",0)
            radius=math.hypot(*dimensions)/2+max_radius
            if tree:
                best = max(((score_box_pair(box,records[j][1]).iou_3d,records[j][0])
                        for j in tree.query_ball_point(center[:2],radius) if records[j][0]!=ident
                        and math.dist(center[:2],records[j][1]["center_xyz"][:2]) <=
                        (math.hypot(*dimensions)+math.hypot(*records[j][1]["size_wlh"]))/2),
                        default=(0,""))
                if best[0]>threshold+1e-10:
                    metrics.update(wrong=best[1],wrong_iou=best[0])
        return metrics

    fields = """case scene track instance condition task gap frame sample timestamp_us horizon horizon_s ref_state scan groups arm method requested checkpoint fallback reason confidence accepted read_ms algo_ms center_x center_y center_z size_w size_l size_h q_w q_x q_y q_z iou xy xyz yaw flip bottom w l h wrong wrong_iou bottom_corner_mae support horizon_frames horizon_seconds speed_mps yaw_rate_deg_s acceleration_proxy_m_s2""".split()
    @lru_cache(maxsize=50000)
    def groups(scene,i,track):
        return frame_groups(scene,i,track,ref_rows,nearby,manifest["frames"])
    for label in arms:
        prediction=out/(label+"-predictions.jsonl")
        print("scoring",label,flush=True)
        with prediction.open() as f, gzip.open(out/(label+"-frames.csv.gz"),"wt",newline="") as sink:
            writer=csv.DictWriter(sink,fields,extrasaction="ignore")
            writer.writeheader()
            for line in f:
                row=json.loads(line)
                c=cases[row["case"]]
                scene=c["scene"]
                ident=reference["lineage"][c["key"]]
                ff=manifest["frames"][scene]
                anchor=c["anchors"][0 if c["task"]=="track" else -1]["frame_index"]
                for i in c["targets"]:
                    state="present" if ident in ref_rows[scene][str(i)] else (
                        "annotation_gap" if bounds[scene,ident][0]<=i<=bounds[scene,ident][1] else "outside_reference_lifespan"
                    )
                    box=row["boxes"].get(str(i),{})
                    record=dict(case=c["key"],scene=scene,track=c["track"],instance=ident,condition=c["condition"],
                        task=c["task"],gap=c["gap"],arm=row["arm"],frame=i,sample=ff[i]["sample_token"],
                        timestamp_us=ff[i]["timestamp_us"],horizon=i-anchor,horizon_s=(ff[i]["timestamp_us"]-ff[anchor]["timestamp_us"])/1e6,
                        scan=(Path(manifest["roots"][scene])/ff[i]["lidar_filename"]).is_file(),ref_state=state,
                        groups=groups(scene,i,ident),**{k:v for k,v in box.items() if k not in ("case","track")})
                    if "center_xyz" in box:
                        center,wlh,rot=(tuple(box[k]) for k in ("center_xyz","size_wlh","rotation_wxyz"))
                        record.update(zip(fields[25:35],(*center,*wlh,*rot)))
                        record.update(score(scene,i,ident,center,wlh,rot,c["task"] in ("track","forward","fit")))
                    writer.writerow(record)
    print("score cache",score.cache_info(),flush=True)


def manual_summary(out):
    with gzip.open(out/"A-frames.csv.gz","rt") as f:
        d=defaultdict(list)
        for row in csv.DictReader(f):
            if row["scene"]==MANUAL and row["iou"]:
                d[(row["condition"],row["task"],row["arm"])].append(float(row["iou"]))
    print("A manual",[(key,len(vals),round(float(np.mean(vals)),4)) for key,vals in sorted(d.items())],flush=True)
    table=defaultdict(dict)
    with (out/"A-predictions.jsonl").open() as f:
        for line in f:
            j=json.loads(line)
            if j["case"].startswith(MANUAL+"/") and j["arm"] in ("A-auto","A-bounded","A-hold"):
                table[j["case"]].update(j["boxes"])
    compare=Counter()
    for line in (out/"service-A.jsonl").open():
        j=json.loads(line)
        pure=table[j["case"]].get(str(j["frame"]),{})
        actual=(j["previews"] if j["case"].split("/")[3]=="track" else j["boxes"])
        if not actual and "center_xyz" not in pure:
            compare["both_absent"]+=1
            continue
        if len(actual)!=1 or "center_xyz" not in pure:
            compare["coverage_mismatch"]+=1
            continue
        opposite=[-x for x in actual[0]["rotation_wxyz"]]
        delta=max(math.dist(actual[0]["center_xyz"],pure["center_xyz"]),math.dist(actual[0]["size_wlh"],pure["size_wlh"]),
                  min(math.dist(actual[0]["rotation_wxyz"],pure["rotation_wxyz"]),math.dist(opposite,pure["rotation_wxyz"])))
        compare["geometry_equal" if delta<1e-8 else "geometry_diff"]+=1
    dump(out/"service-parity.json",dict(compare))
    print("service parity",compare,flush=True)


if __name__ == "__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("arms",nargs="+")
    ap.add_argument("--out",type=Path,default=ROOT/"results")
    args=ap.parse_args()
    score_run(args.out,args.arms)
    if "A" in args.arms:
        manual_summary(args.out)

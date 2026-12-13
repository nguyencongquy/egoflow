"""Evaluator-side input assembly. Policy code has no reference reader."""
import math
import hashlib
import json
import sqlite3
from collections import defaultdict
from pathlib import Path

import numpy as np

from n1_02b.contract import AnchorBox, TargetQuery, quat_from_yaw, quat_mul
from n1_02b.nuscenes_mini import NuScenesMiniDataset

ROOT=Path(__file__).resolve().parent.parent
import os
DATA=Path(os.environ.get("NUSCENES_ROOT", ROOT.parent/"data/nuscenes-mini")).expanduser().resolve()
SCENARIOS=Path(os.environ.get("N1_RESEARCH_DATA",ROOT.parent/"artifacts/demo/scenarios"))
BUS="8a26f7d33ff04b1a8c8679f8c4a7da91"
STATIC="f15b074ac8ec45f290fc945a9b16ed0d"
NAMES={"scene-0655","scene-0796","scene-0103","scene-0061","scene-0553"}

def dump(path,x):
    Path(path).write_text(json.dumps(x,ensure_ascii=False,indent=2)+"\n")

def load(path):
    return json.loads(Path(path).read_text())

def geometry(b):
    return (b.center_xyz,b.size_wlh,b.rotation_wxyz)

def noise(box, name, frame):
    rng=np.random.default_rng(int.from_bytes(hashlib.sha256(f"20261213:{name}:{frame}".encode()).digest()[:8],"big"))
    c,s,q=box
    return (tuple(np.asarray(c)+rng.normal(0,[.25,.25,.10])),
            tuple(np.asarray(s)*np.exp(rng.normal(0,.06,3))),
            quat_mul(quat_from_yaw(rng.normal(0,math.radians(6))),q))

def runs(indices):
    spans=[]
    for f in sorted(indices):
        if not spans or f!=spans[-1][-1]+1:
            spans.append([f])
        else:
            spans[-1].append(f)
    return spans

def pose(p):
    return dict(translation=p.translation_xyz,rotation=p.rotation_wxyz)

def mini(names=None):
    tables=DATA/"v1.0-mini"
    ds=NuScenesMiniDataset(DATA,category_name=None,preserve_native_categories=True,require_annotations=True)
    maps={s["token"]:s["log_token"] for s in load(tables/"scene.json")}
    raw_sd={s["token"]:s["timestamp"] for s in load(tables/"sample_data.json") if s["is_key_frame"]}
    vis={s["token"]:s["visibility_token"] for s in load(tables/"sample_annotation.json")}
    truth=ds.ground_truth_store()
    selected={}
    for scene in ds.all_scenes():
        if names is not None and scene.scene_name not in names:
            continue
        tracks=defaultdict(dict)
        frames=[]
        for f in scene.frames:
            frames.append(dict(idx=f.frame_index,ts=f.timestamp_us,lidar_ts=int(raw_sd[f.lidar_sample_data_token]),
                sample=f.sample_token,path=f.lidar_filename,calib=pose(f.lidar_calibrated_sensor),ego=pose(f.lidar_ego_pose)))
            for inst,b in truth.frame_tracks(scene.scene_token,f.frame_index).items():
                tracks[inst][f.frame_index]=[geometry(b),b.category_name,vis[b.annotation_token],b.num_lidar_pts]
        selected[scene.scene_name]=dict(token=scene.scene_token,log=maps[scene.scene_token],frames=frames,truth=tracks,root=str(DATA))
    return selected

def anchor(scene, track, frame, box):
    return AnchorBox(scene["token"],frame,scene["frames"][frame]["sample"],scene["frames"][frame]["ts"],track,
                     *map(tuple,box))

def query(scene, track, frame):
    return TargetQuery(scene["token"],frame,scene["frames"][frame]["sample"],scene["frames"][frame]["ts"],track)

def ref_row(x):
    return dict(center_xyz=x[0],size_wlh=x[1],rotation_wxyz=x[2])

def special_cases(ds):
    result=[]
    if "scene-0655" in ds:
        scene=ds["scene-0655"]
        labels=scene["truth"][STATIC]
        result.append(dict(id="0655",scene="scene-0655",track=STATIC,left=0,right=40,category=labels[0][1],
                   anchors={i:labels[i][0] for i in (0,40)},reference_source="nuScenes"))
    if "scene-0916" in ds:
        scene=ds["scene-0916"]
        with sqlite3.connect((ROOT/"db/snapshot.sqlite3").as_uri()+"?mode=ro",uri=True) as con:
            decoded={}
            for revision in (26,27):
                row=con.execute("select boxes_before_json from undo_snapshots where scene_token='clean-scene-0916' and revision_after=?",(revision,)).fetchone()
                if row:
                    decoded[revision]=[b for b in json.loads(row[0]) if b["track_id"]=="bus-001" and b["source"]=="keyframe"]
        if 26 in decoded and 27 in decoded:
            assert [b["frame_index"] for b in decoded[26]]==[0]
            m={b["frame_index"]:b for b in decoded[27]}
            assert set(m)=={0,10}
            assert all(scene["frames"][i]["sample"]==b["sample_token"] and scene["frames"][i]["ts"]==b["timestamp_us"] for i,b in m.items())
            result.append(dict(id="bus",scene="scene-0916",track=BUS,left=0,right=10,category=m[0]["nuscenes_category"],
                 anchors={i:[b[k] for k in ("center_xyz","size_wlh","rotation_wxyz")] for i,b in m.items()},
                 reference_source="nuScenes",revision=27))
    for case in load(SCENARIOS/"catalog.json")["cases"]:
        if case["id"] not in ("03","04") or case["scene"] not in ds:
            continue
        left,right=case["range"]
        inputs=load(SCENARIOS/"anchors"/(case["id"]+".json"))
        if isinstance(inputs,dict):
            inputs=inputs.get("anchors",inputs.get("boxes",[]))
        anchors={b["frame_index"]:[b[k] for k in ("center_xyz","size_wlh","rotation_wxyz")] for b in inputs
                 if b["frame_index"] in (left,right)}
        assert set(anchors)=={left,right},(case, inputs)
        result.append(dict(id="case-"+case["id"],scene=case["scene"],track=case["instance_token"],
                           left=left,right=right,category=case["category"],anchors=anchors,
                           reference_source="nuScenes; seed catalog, not member rev20"))
    return result

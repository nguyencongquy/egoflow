from __future__ import annotations

import hashlib
import json
import math
import os
import sqlite3
from dataclasses import asdict, replace
from functools import lru_cache
from pathlib import Path
from time import perf_counter_ns

import numpy as np
from scipy.spatial.transform import Rotation

from n1_02b.contract import AnchorBox, PoseTransform, TargetQuery, quat_from_yaw, quat_mul, wrap_angle_rad, yaw_from_quat
from n1_02b.nuscenes_mini import NuScenesMiniDataset
from n1_02b.store import BoxRecord, StoredFrame, StudioStore

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("EGOFLOW_MINI", "data/nuscenes-mini"))
SEED = 20261213
MODES = ("auto", "linear", "dynamic", "c07_ma", "c09_2a", "c09_ma")
GAPS = (2, 4, 6, 10, 15, 20)
MANUAL = "clean-scene-0916"
INSTANCE = "8a26f7d33ff04b1a8c8679f8c4a7da91"
FIELDS = ("center_xyz", "size_wlh", "rotation_wxyz")


def dump(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def load(path):
    return json.loads(Path(path).read_text())


def xyz_box(obj):
    return {key: tuple(obj[key] if isinstance(obj, dict) else getattr(obj, key)) for key in FIELDS}


def clock():
    return perf_counter_ns() / 1e6


def snapshot_copy(target):
    with sqlite3.connect((ROOT / "db/snapshot.sqlite3").as_uri() + "?mode=ro", uri=True) as src:
        with sqlite3.connect(target) as dst:
            src.backup(dst)


def on_disk_frame(f):
    return StoredFrame(f.scene_token, f.sample_token, f.frame_index, f.timestamp_us, f.lidar_filename,
                       f.lidar_calibrated_sensor, f.lidar_ego_pose, {})


def coordinate_pose(p):
    return Rotation.from_quat([*p.rotation_wxyz[1:], p.rotation_wxyz[0]]), np.array(p.translation_xyz)


def sensor_pose(f):
    calib, lc = coordinate_pose(f.lidar_calib)
    ego, eg = coordinate_pose(f.lidar_ego_pose)
    return ego * calib, ego.apply(lc) + eg


def local_rotation(q):
    return Rotation.from_quat([*q[1:], q[0]])


def tuple_q(rotation):
    q = rotation.as_quat()
    return (float(q[3]), *map(float, q[:3]))


def inside_local(points, box):
    u = local_rotation(box["rotation_wxyz"]).inv().apply(points - box["center_xyz"])
    w, l, h = box["size_wlh"]
    return np.all(np.abs(u) <= [l/2, w/2, h/2], axis=1)


@lru_cache(maxsize=48)
def raw_scan(path):
    points = np.fromfile(path, dtype="<f4").reshape((-1, 5))[:, :3]
    return points[np.isfinite(points).all(axis=1)][:50000]


@lru_cache(maxsize=48)
def global_scan(path, lidar_calib, lidar_ego_pose):
    calib, lc = coordinate_pose(lidar_calib)
    ego, eg = coordinate_pose(lidar_ego_pose)
    matrix = (ego * calib).as_matrix()
    return np.einsum("ij,nj->ni", matrix, raw_scan(path), optimize=False) + ego.apply(lc) + eg


def scan(path, frame):
    if not path.is_file():
        return None
    return global_scan(path, frame.lidar_calib, frame.lidar_ego_pose)


def serialize_manual(store, revision, track):
    with sqlite3.connect((ROOT / "db/snapshot.sqlite3").as_uri() + "?mode=ro", uri=True) as conn:
        raw, = conn.execute(
            "SELECT boxes_before_json FROM undo_snapshots WHERE scene_token=? AND revision_after=?", (MANUAL, revision)
        ).fetchone()
    return [box for box in json.loads(raw) if box["track_id"] == track and box["source"] == "keyframe"
            and box["attributes"]["review_state"] == "confirmed"]


def noisy(box, handle, frame):
    rng = np.random.default_rng(int.from_bytes(hashlib.sha256(f"{SEED}/{handle}/{frame}".encode()).digest()[:8], "big"))
    return dict(center_xyz=np.array(box["center_xyz"]) + rng.normal(0, [0.25,0.25,0.10]),
                size_wlh=np.array(box["size_wlh"]) * np.exp(rng.normal(0, 0.06, 3)),
                rotation_wxyz=quat_mul(quat_from_yaw(rng.normal(0, math.radians(6))), box["rotation_wxyz"]))


def build_manifest(out):
    dataset = NuScenesMiniDataset(DATA, category_name=None, require_annotations=True, preserve_native_categories=True)
    refs = dataset.ground_truth_store()
    visibility = {x["token"]: x["visibility_token"] for x in load(DATA/"v1.0-mini/sample_annotation.json")}
    sample_maps = {}
    scene_paths = {}
    cases, excluded, lineage, reference_frames = [], [], {}, {}

    def add(scene, track, instance, condition, task, gap, anchors, targets, category, subset=None):
        key = f"{scene}/{track}/{condition}/{task}/{gap}/{anchors[0][0]}"
        cases.append(dict(key=key, scene=scene, track=track, condition=condition, task=task, gap=gap,
                          anchors=[dict(frame_index=i, **{k:list(v) for k,v in box.items()}) for i,box in anchors],
                          targets=list(targets), category=category, subset=subset or "all"))
        lineage[key] = instance

    for scene in sorted(dataset.all_scenes(), key=lambda s:s.scene_name):
        label = scene.scene_name
        scene_paths[label] = str(DATA)
        sample_maps[label] = [on_disk_frame(f) for f in scene.frames]
        tracks = {}
        reference_frames[label] = {}
        for frame in scene.frames:
            idx = frame.frame_index
            reference_frames[label][idx] = {}
            for token, gt in sorted(refs.frame_tracks(scene.scene_token, idx).items()):
                reference_frames[label][idx][token] = dict(**xyz_box(gt), category=gt.category_name,
                    points=gt.num_lidar_pts, visibility=visibility[gt.annotation_token])
                if gt.category_name.startswith(("vehicle.car", "vehicle.truck", "vehicle.bus", "vehicle.construction", "vehicle.trailer")):
                    tracks.setdefault(token, {})[idx] = gt
        for tid, (instance, trajectory) in enumerate(sorted(tracks.items())):
            track = f"obj-{tid:04}"
            start = next((i for i in trajectory if (DATA/scene.frames[i].lidar_filename).is_file()), None)
            if start is None:
                excluded.append([label,track,"track_no_initial_scan"])
                continue
            cat = trajectory[start].category_name
            last = len(scene.frames)-1
            add(label,track,instance,"GT","track",20,[(start,xyz_box(trajectory[start]))],range(start+1,min(last,start+20)+1),cat)
            for gap in GAPS:
                forward_done = False
                for lo in range(start,max(trajectory),gap):
                    hi = lo+gap
                    if lo not in trajectory or hi not in trajectory:
                        excluded.append([label,track,"missing_anchor",lo,hi,gap])
                        continue
                    anchors = [(lo,xyz_box(trajectory[lo])),(hi,xyz_box(trajectory[hi]))]
                    add(label,track,instance,"GT","interp",gap,anchors,range(lo+1,hi),cat)
                    if gap == 10:
                        add(label,track,instance,"noise","interp",gap,[(i,noisy(box,track+label,i)) for i,box in anchors],range(lo+1,hi),cat)
                        add(label,track,instance,"GT","fit",gap,anchors,[lo+5],cat)
                    if not forward_done:
                        targets = range(hi+1,min(last,hi+20)+1)
                        if targets:
                            add(label,track,instance,"GT","forward",gap,anchors,targets,cat)
                        forward_done = True

    copy = ROOT/"db/manifest.sqlite3"
    snapshot_copy(copy)
    store = StudioStore(copy)
    stored_frames = store.list_frames(MANUAL)
    sample_maps[MANUAL] = stored_frames
    scene_paths[MANUAL] = store.get_scene(MANUAL).dataroot
    refs_by_sample = {f.sample_token: reference_frames["scene-0916"][f.frame_index] for f in sample_maps["scene-0916"]}
    reference_frames[MANUAL] = {f.frame_index:refs_by_sample[f.sample_token] for f in stored_frames}
    mementos = {
        "bus-one": serialize_manual(store, 26, "bus-001"),
        "bus-two": serialize_manual(store, 27, "bus-001"),
        "bus-many": serialize_manual(store, 33, "bus-001"),
        "p0": [b for b in load(ROOT/"research/p0-anchors.json") if b["source"]=="keyframe" and b["track_id"]=="car-001"],
    }
    assert [sorted(b["frame_index"] for b in seq) for seq in mementos.values()] == [[0],[0,10],[0,3,5,8,10,12,14],[0,10]]
    for condition, seq in mementos.items():
        track = seq[0]["track_id"]
        anchors = sorted((b["frame_index"],xyz_box(b)) for b in seq)
        category = seq[0]["nuscenes_category"]
        assert all(b["sample_token"]==stored_frames[b["frame_index"]].sample_token and
                   b["timestamp_us"]==stored_frames[b["frame_index"]].timestamp_us for b in seq)
        if condition == "bus-one":
            add(MANUAL,track,INSTANCE,condition,"track",10,anchors,range(1,11),category)
        else:
            end = anchors[-1][0]
            interior = sorted(set(range(1,end))-set(i for i,_ in anchors))
            add(MANUAL,track,INSTANCE,condition,"interp",end,anchors,interior,category)
            add(MANUAL,track,INSTANCE,condition,"forward",end,anchors,range(end+1,min(40,end+10)+1),category)
            if condition == "bus-two":
                add(MANUAL,track,INSTANCE,condition,"fit",end,anchors,interior,category)
    store.close()
    frames = {label: [asdict(f) for f in ff] for label,ff in sample_maps.items()}
    dump(out/"manifest.json", dict(cases=cases, frames=frames, roots=scene_paths, excluded=excluded, seed=SEED))
    dump(out/"reference-only.json",dict(frames=reference_frames, lineage=lineage))
    print("manifest", len(cases), "excluded windows",len(excluded),flush=True)


def restore_frames(raw):
    return [StoredFrame(**{**f, "lidar_calib":PoseTransform(tuple(f["lidar_calib"]["translation_xyz"]),tuple(f["lidar_calib"]["rotation_wxyz"])),
               "lidar_ego_pose":PoseTransform(tuple(f["lidar_ego_pose"]["translation_xyz"]),tuple(f["lidar_ego_pose"]["rotation_wxyz"]))}) for f in raw]


def make_anchor(f, item, track):
    return AnchorBox(f.scene_token, f.frame_index, f.sample_token, f.timestamp_us, track, **xyz_box(item))


def as_record(a, cat):
    return BoxRecord(0,a.scene_token,a.sample_token,a.frame_index,a.timestamp_us,a.track_id,cat.split(".")[1],cat,
                     "keyframe","manual",a.center_xyz,a.size_wlh,a.rotation_wxyz,None,
                     {"review_state":"confirmed","auto_extrapolate":True},(a.frame_index,),"analysis","")


def q(f, track):
    return TargetQuery(f.scene_token,f.frame_index,f.sample_token,f.timestamp_us,track)


def predicted(box, method=None, **metadata):
    return {**xyz_box(box), "method":method or box.method_used, **metadata}


def obs_path(base,frame):
    return base / frame.lidar_filename

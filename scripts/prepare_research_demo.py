"""Build a new sensor-backed demo from a read-only nuScenes root."""
from __future__ import annotations

import argparse
from dataclasses import asdict, replace
from n1_02b.lidar_assist import enabled
from pathlib import Path
import hashlib
import json
import math
import shutil

from n1_02b.config import AppConfig
from n1_02b.contract import PoseTransform, box_global_to_lidar, quat_rotate_vec, wrap_angle_rad, yaw_from_quat
from n1_02b.nuscenes_mini import NuScenesMiniDataset, load_scene_sensor_records, read_pcd_bin_xyz
from n1_02b.research_compare import METHODS, FORWARD, count_lidar_support
from n1_02b.service import StudioService
from n1_02b.store import StudioStore

QC = Path(__file__).resolve().parents[1] / "research/yaw_qc"
# Display copy only. Identity, class, interval and geometry come from the QC files.
TITLES = {
    "01": ("Xe tải", "static"), "02": ("Bus NUS", "bus"),
    "03": ("SUV vào cua", "turn"), "04": ("Xe đổi tốc", "speed_change"),
    "05": ("Che khuất", "occlusion"), "06": ("Người đi bộ", "vru"),
    "07": ("Sedan", "forward"), "08": ("Toyota", "long_gap"),
}


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def camera_support(gt, frame, root):
    result = []
    for channel, camera in frame.cameras.items():
        calib, ego = camera["calibrated_sensor"], camera["ego_pose"]
        cvt = lambda x: PoseTransform(tuple(x["translation"]), tuple(x["rotation"]))
        center, rotation = box_global_to_lidar(gt.center_xyz, gt.rotation_wxyz, cvt(calib), cvt(ego))
        k = calib["camera_intrinsic"]
        width, height = camera["width"], camera["height"]
        if not k or not width or not height:
            continue
        w,l,h = gt.size_wlh
        pixels = []
        for x in (-l/2,l/2):
            for y in (-w/2,w/2):
                for z in (-h/2,h/2):
                    u,v,depth = (a+b for a,b in zip(center, quat_rotate_vec(rotation, (x,y,z))))
                    if depth > .1:
                        pixels.append((k[0][0]*u/depth+k[0][2], k[1][1]*v/depth+k[1][2]))
        if center[2] <= .1 or len(pixels) != 8:
            continue
        u = k[0][0]*center[0]/center[2]+k[0][2]
        v = k[1][1]*center[1]/center[2]+k[1][2]
        if 0 <= u < width and 0 <= v < height and (root / camera["filename"]).is_file():
            result.append({"channel": channel, "u": u, "v": v,
                           "bounds_px":[min(q[0] for q in pixels),min(q[1] for q in pixels),
                                        max(q[0] for q in pixels),max(q[1] for q in pixels)],
                           "timestamp_us": camera["timestamp_us"],
                           "dt_ms": (camera["timestamp_us"]-frame.timestamp_us)/1000})
    return result


def build(root, demo):
    db = demo / "demo_database" / "verified.sqlite3"
    if db.exists():
        raise FileExistsError(db)
    ds = NuScenesMiniDataset(root, require_annotations=True, category_name=None, preserve_native_categories=True)
    anno_path = ds.table_dir / "sample_annotation.json"
    anno = {r["token"]: r for r in json.loads(anno_path.read_text(encoding="utf-8"))}
    roster = json.loads((QC / "roster.json").read_text(encoding="utf-8"))
    labels = json.loads((QC / "labels.json").read_text(encoding="utf-8"))
    if len(roster) != 8 or {c["id"] for c in roster} != set(TITLES) or len({c["track"] for c in roster}) != 8:
        raise ValueError("Invalid QC roster")
    named = {c["scene"] for c in roster}
    db.parent.mkdir(parents=True, exist_ok=True)
    raw = {scene["name"]: scene for scene in load_scene_sensor_records(root, scene_names=sorted(named))}
    sensor_root = demo / "sensors"
    for scene in raw.values():
        for frame in scene["frames"]:
            paths = [frame["lidar_filename"], *(c["filename"] for c in frame["cameras"].values())]
            for rel in paths:
                target = sensor_root / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(root / rel,target)
    store = StudioStore(db)
    config = AppConfig(db_path=db)
    svc = StudioService(store, config)
    items = []
    audit = demo / "verified_tracks"
    store.insert_batch(batch_id="research-guide",name="Demo LiDAR · mốc QC",source_type="nuscenes",source_path="verified scenes")
    store.insert_batch(batch_id="research-clean",name="Gán nhãn từ đầu · không có box",source_type="nuscenes",source_path="verified scenes")
    clean = []
    for name in ("scene-0916", "scene-0103"):
        scene = raw[name]
        token = "clean-"+name
        store.insert_scene_with_frames(scene_token=token,batch_id="research-clean",name=token,
                                       description=scene["description"],dataroot=str(sensor_root),frames=scene["frames"])
        clean.append({"scene_token":token,"scene":name})
    for c in roster:
        id, name, tid, start, end = (c[k] for k in ("id", "scene", "track", "a", "b"))
        title, kind = TITLES[id]
        cutoff = start + 1 if kind == "forward" else None
        outer = ()
        outside = [[4, 5]] if id == "05" else []
        used = [start, cutoff] if cutoff else ([0, 2, 8, 13] if outside else [start, end])
        source = raw[name]
        original = source["scene_token"]
        source_refs = ds.ground_truth_store()
        token = "research-"+id
        track_id = "demo-"+tid[:8]
        rec = store.insert_scene_with_frames(scene_token=token,batch_id="research-guide",name=f"{id} · {title}",
                                            description=f"{name} · instance {tid}",dataroot=str(sensor_root),
                                            frames=source["frames"])
        frames = store.list_frames(token)
        all_frames = sorted(set(range(start,end+1)) | set(outer))
        used.sort()
        refs,anchors,detail = [],[],[]
        for idx in all_frames:
            label = labels[id].get(str(idx))
            if not label or not label.get("center_xyz"):
                if idx in used:
                    raise ValueError((id, "missing QC anchor", idx))
                continue
            gt = source_refs.get(original,idx,tid)
            if gt is None:
                raise ValueError((id,"missing source for QC box",idx))
            f = frames[idx]
            item = dict(asdict(gt), scene_token=token, track_id=track_id,
                        visibility=int(anno[gt.annotation_token]["visibility_token"]))
            if gt.category_name != c["cat"]:
                raise ValueError((id, "QC category mismatch"))
            item.update(label)
            item["visibility"] = {"full":4, "partial":3, "heavy":1}[label["visibility"]]
            if idx in used or idx in outer:
                anchors.append(item)
            if start <= idx <= end:
                refs.append(item)
            gt = replace(gt, **{k: tuple(label[k]) for k in ("center_xyz","size_wlh","rotation_wxyz")})
            measured = count_lidar_support(gt, f, read_pcd_bin_xyz(sensor_root / f.lidar_filename))
            cameras = camera_support(gt, f, sensor_root)
            timeline = ds.scene(name)
            detail.append({"frame":idx,"sample_token":f.sample_token,"timestamp_us":f.timestamp_us,
                           "visibility":item["visibility"],"lidar_pts_gt":gt.num_lidar_pts,
                           "lidar_pts_measured":measured,"camera_candidates":cameras,
                           "lidar_center":box_global_to_lidar(gt.center_xyz,gt.rotation_wxyz,f.lidar_calib,f.lidar_ego_pose)[0],
                           "lidar_timestamp_us":source["frames"][idx]["timestamp_us"],
                           "ego_global_center":timeline.frames[idx].lidar_ego_pose.translation_xyz,
                           "size_wlh":gt.size_wlh,"heading_global_deg":math.degrees(yaw_from_quat(gt.rotation_wxyz)),
                           "ground_truth":True})
        for idx in [start]:
            a = next(x for x in anchors if x["frame_index"] == idx)
            result = svc.upsert_box(token, {
                "actor":"research-seed","role":"admin","base_revision":rec.revision,
                "frame_index":idx,"track_id":track_id,"nuscenes_category":a["category_name"],
                "frame":"global","center_xyz":a["center_xyz"],"size_wlh":a["size_wlh"],"rotation_wxyz":a["rotation_wxyz"],
                "visibility":{1:"heavy",2:"partial",3:"partial",4:"full"}[a["visibility"]],
                "attributes":{"research_seed":True,"demo_end":end,"annotation_token":a["annotation_token"]},
            })
            rec = store.get_scene(token)
        for first, last in outside:
            svc.apply_track_op(token, dict(actor="research-seed", role="admin", base_revision=rec.revision,
                track_id=track_id, op="mark_absence", start_frame=first, end_frame=last, reason="outside"))
        dur = (frames[end].timestamp_us-frames[start].timestamp_us)/1e6
        pair = [b for b in refs if start<=b["frame_index"]<=end]
        speeds = [math.dist(l["center_xyz"],r["center_xyz"])/((r["timestamp_us"]-l["timestamp_us"])/1e6)
                  for l,r in zip(pair,pair[1:])]
        yaw = sum(abs(wrap_angle_rad(yaw_from_quat(r["rotation_wxyz"])-yaw_from_quat(l["rotation_wxyz"])))
                  for l,r in zip(pair,pair[1:]))
        profile = {
            "range_seconds":dur, "displacement_m":math.dist(pair[0]["center_xyz"],pair[-1]["center_xyz"]),
            "speed_min_m_s":min(speeds), "speed_max_m_s":max(speeds), "cumulative_heading_deg":math.degrees(yaw),
            "ego_displacement_m":math.dist(frames[start].lidar_ego_pose.translation_xyz,frames[end].lidar_ego_pose.translation_xyz),
            "frames_with_points":sum(d["lidar_pts_measured"]>0 for d in detail if start<=d["frame"]<=end),
            "frames_with_camera_projection":sum(bool(d["camera_candidates"]) for d in detail if start<=d["frame"]<=end),
            "min_visibility":min(x["visibility"] for x in pair),
        }
        case = {"id":id,"title":title,"scene":name,"scene_token":token,"original_scene_token":original,
                "track_id":track_id,"instance_token":tid,"range":[start,end],"anchors":[start],"benchmark_anchors":used,"outside":outside,"reference_source":"lidar_qc",
                "category":refs[0]["category_name"],"kind":kind,"outer_anchors":[i for i in outer if i not in used],
                "cutoff":cutoff,"profile":profile,"gt_seeded":True,
                "methods":FORWARD if cutoff is not None else METHODS}
        items.append(case)
        if enabled(rec):
            case["methods"] = ["v6_forecast" if cutoff else "v7_interval", *case["methods"]]
        write_json(demo/"scenarios"/"anchors"/f"{id}.json",{"anchors":anchors})
        write_json(demo/"scenarios"/"references"/f"{id}.json",refs)
        write_json(audit/f"{id}.json",{"case":case,"frames":detail})
    write_json(demo/"scenarios"/"catalog.json",{"cases":items,"clean":clean,"dataset":"nuScenes v1.0-mini",
               "reference_sha256":hashlib.sha256((QC / "labels.json").read_bytes()).hexdigest()})
    store.close()


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--demo", type=Path, required=True)
    args=parser.parse_args()
    build(args.data.resolve(),args.demo.resolve())

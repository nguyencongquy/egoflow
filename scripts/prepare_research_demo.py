"""Build a new sensor-backed demo from a read-only nuScenes root."""
from __future__ import annotations

import argparse
from dataclasses import asdict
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

CASES = (
    ("01", "Xe tải gần đứng yên · ego di chuyển", "scene-0916", "7a770e392a814e7aa80e6eb74dfa91ef", 12, 33, "static", (), None),
    ("02", "Nội suy dài · xe trôi chậm", "scene-0916", "41b3e689631a41e79d7c803f0765a693", 8, 31, "long_gap", (), None),
    ("03", "Xe vào cua", "scene-0103", "dc762bf1bc694d3e8141bf592f9b1456", 8, 23, "turn", (7,24), None),
    ("04", "Xe đổi tốc độ", "scene-0103", "200c440c0e9b4627ad4f3047227016a2", 4, 20, "speed_change", (3,21), None),
    ("05", "Che khuất và hỗ trợ điểm trở lại", "scene-0916", "6dafc154a9ef43ff8fd680620dc90433", 0, 13, "occlusion", (), None),
    ("06", "Người đi bộ đổi hướng", "scene-0103", "fa107c6dd0dc4d15b94b86cbf5b990c0", 5, 15, "vru", (), None),
    ("07", "Dự đoán tiến F+1 đến F+10", "scene-0103", "045cd82a77a1472499e8c15100cb5ff3", 19, 29, "forward", (15,17), 19),
    ("08", "Chỉnh thêm mốc khi xe vào cua", "scene-0103", "dc762bf1bc694d3e8141bf592f9b1456", 9, 22, "correction", (), None),
)

HISTORICAL = (
    ("293693af6bb54699a63dfb6d8db3504f",10,34,0.998486),
    ("41b3e689631a41e79d7c803f0765a693",8,31,0.998763),
    ("7a770e392a814e7aa80e6eb74dfa91ef",12,33,0.961942),
    ("48a9d21a865e4d10b3cc49cc91227fba",12,24,0.999115),
    ("8a26f7d33ff04b1a8c8679f8c4a7da91",24,40,0.961201),
    ("89eaf741be444d7e8fcc4748482d338d",4,7,0.960462),
)

def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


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
    anno = {r["token"]: r for r in json.loads(anno_path.read_text())}
    named = {"scene-0916", "scene-0103"}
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
    store.insert_batch(batch_id="research-guide",name="Demo nghiên cứu · mốc tham chiếu",source_type="nuscenes",source_path="verified scenes")
    store.insert_batch(batch_id="research-clean",name="Gán nhãn từ đầu · không có box",source_type="nuscenes",source_path="verified scenes")
    clean = []
    for name, scene in raw.items():
        token = "clean-"+name
        store.insert_scene_with_frames(scene_token=token,batch_id="research-clean",name=token,
                                       description=scene["description"],dataroot=str(sensor_root),frames=scene["frames"])
        clean.append({"scene_token":token,"scene":name})
    for id,title,name,tid,start,end,kind,outer,cutoff in CASES:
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
        used = [*outer, cutoff] if cutoff is not None else [start,end]
        used.sort()
        refs,anchors,detail = [],[],[]
        for idx in all_frames:
            gt = source_refs.get(original,idx,tid)
            if gt is None:
                if idx in used:
                    raise ValueError((id,"missing anchor",idx))
                continue
            f = frames[idx]
            item = dict(asdict(gt), scene_token=token, track_id=track_id,
                        visibility=int(anno[gt.annotation_token]["visibility_token"]))
            if idx in used or idx in outer:
                anchors.append(item)
            if start <= idx <= end:
                refs.append(item)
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
        for idx in used:
            a = next(x for x in anchors if x["frame_index"] == idx)
            result = svc.upsert_box(token, {
                "actor":"research-seed","role":"admin","base_revision":rec.revision,
                "frame_index":idx,"track_id":track_id,"nuscenes_category":a["category_name"],
                "frame":"global","center_xyz":a["center_xyz"],"size_wlh":a["size_wlh"],"rotation_wxyz":a["rotation_wxyz"],
                "visibility":{1:"heavy",2:"partial",3:"partial",4:"full"}[a["visibility"]],
                "attributes":{"research_seed":True,"annotation_token":a["annotation_token"]},
            })
            rec = store.get_scene(token)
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
                "track_id":track_id,"instance_token":tid,"range":[start,end],"anchors":used,
                "category":refs[0]["category_name"],"kind":kind,"outer_anchors":[i for i in outer if i not in used],
                "cutoff":cutoff,"profile":profile,"gt_seeded":True,
                "methods":FORWARD if cutoff is not None else METHODS}
        items.append(case)
        write_json(demo/"scenarios"/"anchors"/f"{id}.json",{"anchors":anchors})
        write_json(demo/"scenarios"/"references"/f"{id}.json",refs)
        write_json(audit/f"{id}.json",{"case":case,"frames":detail})
    write_json(demo/"scenarios"/"catalog.json",{"cases":items,"clean":clean,"dataset":"nuScenes v1.0-mini",
               "reference_sha256":hashlib.sha256(anno_path.read_bytes()).hexdigest()})
    store.close()


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--demo", type=Path, required=True)
    args=parser.parse_args()
    build(args.data.resolve(),args.demo.resolve())

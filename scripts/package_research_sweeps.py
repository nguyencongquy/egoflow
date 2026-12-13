"""Copy only sensor tables and 20 Hz LiDAR sweeps for the demo's original scenes."""
import argparse
import json
from pathlib import Path
import shutil

def package(source, target, scene_names):
    src, dst = source / "v1.0-mini", target / "v1.0-mini"
    dst.mkdir(parents=True, exist_ok=True)
    read = lambda name: json.loads((src / (name + ".json")).read_text())
    tables = {"scene": [row for row in read("scene") if row["name"] in scene_names]}
    scene_tokens = {row["token"] for row in tables["scene"]}
    tables["sample"] = [row for row in read("sample") if row["scene_token"] in scene_tokens]
    samples = {row["token"] for row in tables["sample"]}
    tables["sample_data"] = [
        row for row in read("sample_data") if row["sample_token"] in samples
        and (row["is_key_frame"] or row["filename"].startswith("sweeps/LIDAR_TOP/"))
    ]
    sweep_files = 0
    for row in tables["sample_data"]:
        rel = row["filename"]
        if rel.startswith("sweeps/LIDAR_TOP/") and (source / rel).is_file():
            dest = target / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / rel, dest)
            sweep_files += 1
    for table, key in (("calibrated_sensor","calibrated_sensor_token"),("ego_pose","ego_pose_token")):
        ids = {row[key] for row in tables["sample_data"]}
        tables[table] = [row for row in read(table) if row["token"] in ids]
    sensors = {r["sensor_token"] for r in tables["calibrated_sensor"]}
    tables["sensor"] = [r for r in read("sensor") if r["token"] in sensors]
    for name, rows in tables.items():
        (dst / (name + ".json")).write_text(json.dumps(rows,separators=(",",":")))
    print(f"{len(samples)} samples, {sweep_files} sweep files")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("source",type=Path)
    p.add_argument("target",type=Path)
    p.add_argument("scene",nargs="+")
    args=p.parse_args()
    package(args.source,args.target,args.scene)

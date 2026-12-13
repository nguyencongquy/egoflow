"""Audit local inputs, rescore archived fitting geometry, and project named failures."""
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from scipy.spatial.transform import Rotation
from io_data import ROOT, dump, load, mini, ref_row, special_cases
from n1_02b.independent_scorer import score_box_pair
from verify04 import rows


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def archived_fit():
    path=ROOT.parent/"EgoFlow-Fitting-Research.zip"
    with ZipFile(path) as f:
        offsets=json.load(f.open("EgoFlow-Fitting-Research/benchmark/baseline/offset.json"))
        catalog=json.load(f.open("EgoFlow-Fitting-Research/demo/scenarios/catalog.json"))
        samples=json.load(f.open("EgoFlow-Fitting-Research/demo/sensors/v1.0-mini/sample.json"))
    by_case={c["id"]:c for c in catalog["cases"]}
    clocks={scene:sorted((s for s in samples if s["scene_token"]==scene),key=lambda s:s["timestamp"])
            for scene in {s["scene_token"] for s in samples}}
    offset_unique={}
    for r in offsets:
        c=by_case[r["case"]]
        sample=clocks[c["original_scene_token"]][r["frame"]]["token"]
        key=(c["instance_token"], sample, r["arm"], json.dumps(r["base"],sort_keys=True))
        offset_unique.setdefault(key,r)
    count={}
    for r in offset_unique.values():
        k=r["arm"]
        group=count.setdefault(k,{"trials":0,"accepted":0,"worse":0,"better":0})
        if not by_case[r["case"]]["category"].startswith("vehicle."):
            continue
        group["trials"]+=1
        if r["accepted"]:
            group["accepted"]+=1
            scores=[score_box_pair(r[key],r["gt"]).iou_3d for key in ("box","base")]
            group["worse"]+=int(scores[0]<scores[1]-1e-6)
            group["better"]+=int(scores[0]>scores[1]+1e-6)
    return count


def sensor_inventory(data):
    root=ROOT.parent.parent/"work"/data
    tables=next(root.glob("v1.*"))
    checkpoint_dirs=[]
    for directory in sorted(root.glob("checkpoints*")):
        paths=sorted(directory.glob("*.gz"))
        if paths:
            checkpoint_dirs.append({"directory":directory.name,"files":len(paths),"manifest_hash":hashlib.sha256(
                      "\n".join(f"{x.name} {digest(x)}" for x in paths).encode()).hexdigest()})
    return dict(metadata={f.name:digest(f) for f in sorted(tables.glob("*.json"))}, lidars=sum(1 for _ in root.glob("**/*.pcd.bin")),
                rgb=sum(1 for _ in root.glob("**/*.jpg")),checkpoints=checkpoint_dirs)


def projection(out):
    root=ROOT.parent.parent/"work/nuscenes-mini-rgb"
    d=mini({"scene-0103","scene-0916"})
    tables=root/"v1.0-mini"
    mappings={n:{r["token"]:r for r in load(tables/(n+".json"))} for n in ("calibrated_sensor","ego_pose","sensor")}
    sample_data={}
    for row in load(tables/"sample_data.json"):
        if row["is_key_frame"]:
            sample_data.setdefault(row["sample_token"],[]).append(row)
    result=[]
    paths={(r["id"],r["frame"]):r for r in rows(out/"adaptive-frames.jsonl.gz")
           if r["method"]=="auto" and r["id"] in ("case-03","case-04","bus")}
    for case in special_cases(d):
        frames={"case-03":(16,20,21),"case-04":(8,12,16),"bus":(5,6)}[case["id"]]
        for i in frames:
            clock=d[case["scene"]]["frames"][i]
            pair=paths[case["id"],i]
            for row in sample_data.get(clock["sample"],[]):
                calib=mappings["calibrated_sensor"][row["calibrated_sensor_token"]]
                sensor=mappings["sensor"][calib["sensor_token"]]
                if sensor["modality"]!="camera":
                    continue
                ego=mappings["ego_pose"][row["ego_pose_token"]]
                rc,re=[Rotation.from_quat(x["rotation"],scalar_first=True) for x in (calib,ego)]
                matrix=np.asarray(calib["camera_intrinsic"])
                def project(box):
                    c,dim,q=box
                    w,l,h=dim
                    corners=np.array([(x*l/2,y*w/2,z*h/2) for x in (-1,1) for y in (-1,1) for z in (-1,1)])
                    xyz=Rotation.from_quat(q,scalar_first=True).apply(corners)+c
                    xyz=rc.inv().apply(re.inv().apply(xyz-ego["translation"])-calib["translation"])
                    uv=np.einsum("ij,nj->ni",matrix,xyz)
                    return [[float(x/z),float(y/z),float(z)] if z>0.01 else None for x,y,z in uv]
                result.append(dict(case=case["id"],frame=i,channel=sensor["channel"],
                    offset_us=row["timestamp"]-clock["ts"],image_exists=(root/row["filename"]).is_file(),
                    auto=project(pair["box"]),reference=project(pair["ref"])))
    return result


if __name__=="__main__":
    out=ROOT/"results"
    download=Path.home()/"Downloads"
    paths=[ROOT/"db"/f for f in ("snapshot.sqlite3","live.sqlite3","member-archive-reference.sqlite3")]
    paths += [download/f for f in ("Proposal_N1-02B_v0.6.pdf","EgoFlow-Nghien-cuu-Fitting-va-Noi-suy-3D.md","Cao-Tu-Dong-main (2).zip")]
    paths += [ROOT.parent/f for f in ("EgoFlow-Fitting-Research.zip","04_SOL_EgoFlow_Keyframe_Quality_and_Adaptive_Review_EN.md")]
    paths += list((ROOT/"A/n1_02b/data/models").glob("*.json"))
    dump(out/"input-hashes.json", {str(f):digest(f) for f in paths})
    dump(out/"archive-offset-rescore.json",archived_fit())
    dump(out/"sensor-inventory.json",{name:sensor_inventory(name) for name in
                          ("nuscenes-mini","nuscenes-mini-rgb","nuscenes-trainval")})
    dump(out/"named-camera-projection.json",projection(out))

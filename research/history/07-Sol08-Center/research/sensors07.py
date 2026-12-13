"""Sensor-only nuScenes timeline and transformations."""
from collections import Counter
from functools import lru_cache
import hashlib
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation
from adaptive04 import read_scan
from io_data import ROOT,load

FAST=ROOT.parent/"G05-PHASE-C/G05-Production-Algorithms/data/nuscenes_mini_20hz"

class SweepIndex:
    def __init__(self,root=FAST):
        self.root=Path(root)
        meta=self.root/"v1.0-mini"
        maps={k:{r["token"]:r for r in load(meta/(k+".json"))}
              for k in ("calibrated_sensor","ego_pose","sensor")}
        self.packet={}; self.keys={}
        for r in load(meta/"sample_data.json"):
            cal=maps["calibrated_sensor"][r["calibrated_sensor_token"]]
            if maps["sensor"][cal["sensor_token"]]["channel"]!="LIDAR_TOP":
                continue
            def pose(row):
                return {x:row[x] for x in ("rotation","translation")}
            self.packet[r["token"]]=dict(sample=r["sample_token"],key=r["is_key_frame"],
                lidar_ts=r["timestamp"],ts=r["timestamp"],path=r["filename"],next=r["next"],prev=r["prev"],
                calib=pose(cal),ego=pose(maps["ego_pose"][r["ego_pose_token"]]))
            if r["is_key_frame"]:
                self.keys[r["sample_token"]]=r["token"]

    def between(self,left,right):
        start,end=self.keys[left],self.keys[right]
        out=[]
        while start!=end:
            nxt=self.packet[start]["next"]
            if not nxt:
                raise ValueError("Unlinked keyframes")
            a,b=self.packet[start],self.packet[nxt]
            if b["prev"]!=start or not a["lidar_ts"]<b["lidar_ts"]<=self.packet[end]["lidar_ts"]:
                raise ValueError("Broken chronological LiDAR chain")
            out.append(b)
            start=nxt
        return out

    def inspect(self):
        counts=Counter(); digest=hashlib.sha256()
        for key,r in sorted(self.packet.items()):
            path=self.root/r["path"]
            if not path.is_file():
                counts["missing"]+=1
                continue
            raw=path.read_bytes()
            valid=len(raw)>0 and len(raw)%20==0
            counts["keyframes" if r["key"] else "intermediate"]+=1
            counts["bad_size"]+=not valid
            if valid:
                pts=np.frombuffer(raw,dtype="<f4").reshape(-1,5)
                counts["nonfinite"]+=int(not np.isfinite(pts[:,:3]).all())
            digest.update(key.encode()); digest.update(hashlib.sha256(raw).digest())
        return dict(counts,scan_manifest_sha256=digest.hexdigest())

def origin(f):
    return Rotation.from_quat(f["ego"]["rotation"],scalar_first=True).apply(f["calib"]["translation"])+f["ego"]["translation"]

def lidar(scene,f):
    return read_scan(scene["root"],f)

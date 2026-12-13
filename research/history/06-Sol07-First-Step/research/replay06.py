"""Two-anchor offline playback. No annotation database is read by the replay."""
import argparse
import hashlib
import json
from pathlib import Path
from collections import defaultdict

from io_data import ROOT,dump,load
from run06 import infer


def frames_only():
    dataset=ROOT.parent.parent/"work/nuscenes-mini"
    meta=dataset/"v1.0-mini"
    tables={k:{r["token"]:r for r in load(meta/(k+".json"))}
            for k in ("scene","sample","sensor","calibrated_sensor","ego_pose")}
    by_scene=defaultdict(list)
    lidar={}
    for r in load(meta/"sample_data.json"):
        if r["is_key_frame"] and tables["sensor"][tables["calibrated_sensor"][r["calibrated_sensor_token"]]["sensor_token"]]["channel"]=="LIDAR_TOP":
            lidar[r["sample_token"]]=r
    for r in tables["sample"].values():
        by_scene[r["scene_token"]].append(r)
    scenes={}
    for token,part in by_scene.items():
        def p(t,x):
            v=tables[t][x]
            return {k:v[k] for k in ("translation","rotation")}
        frames=[]
        for i,row in enumerate(sorted(part,key=lambda r:r["timestamp"])):
            s=lidar[row["token"]]
            frames.append(dict(idx=i,ts=row["timestamp"],lidar_ts=s["timestamp"],sample=row["token"],path=s["filename"],
                               calib=p("calibrated_sensor",s["calibrated_sensor_token"]),ego=p("ego_pose",s["ego_pose_token"])))
        scenes[tables["scene"][token]["name"]]=dict(root=str(dataset),frames=frames)
    return scenes


def read_two(v,scene,limit=8):
    a,b=v["a"],v["b"]
    assert a<b and set(v["anchors"])=={str(a),str(b)}
    aa,bb=v["anchors"][str(a)],v["anchors"][str(b)]
    req=lambda panel,left,right,known:dict(panel=panel,a=left,b=right,category=v["category"],anchors=known)
    # Seal one-anchor forecasts and streamed drafts before revealing the second box.
    early=infer(req("cold",a,b,{str(a):aa}),scene,True)
    seal=hashlib.sha256(json.dumps(early,sort_keys=True).encode()).hexdigest()
    segment=infer(req("I-replay",a,b,v["anchors"]),scene,True)
    later=infer(req("restart",b,min(b+limit,len(scene["frames"])-1),v["anchors"]),scene,True)
    assert seal==hashlib.sha256(json.dumps(early,sort_keys=True).encode()).hexdigest()
    return dict(first=early,first_hash=seal,interpolation=segment,restart=later,a=a,b=b,source=v["source"],
                anchors=v["anchors"],display_id=v.get("display_id","draft-01"))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("fixture",type=Path)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    data=load(args.fixture)
    if args.output.exists():
        raise SystemExit("Choose a new output")
    dump(args.output,read_two(data,frames_only()[data["scene"]]))

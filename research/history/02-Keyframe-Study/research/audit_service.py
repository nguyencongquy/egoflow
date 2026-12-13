"""Observe baseline product behavior on disposable SQLite only."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import subprocess

import numpy as np
from scipy.spatial.transform import Rotation

from n1_02b.config import load_config
from n1_02b.service import BadRequestError, StudioService
from n1_02b.store import StudioStore
from n1_02b.guided_review import endpoint_provenance, suggest_check_frame
from io_data import ROOT, DATA, dump, load

SCENE="clean-scene-0916"
IDS=("audit-A","audit-B","audit-C")
PORT=58953


def clone(path):
    path.parent.mkdir(exist_ok=True,parents=True)
    with sqlite3.connect((ROOT/"db/snapshot.sqlite3").as_uri()+"?mode=ro",uri=True) as source, sqlite3.connect(path) as db:
        source.backup(db)
        for table in ("boxes","absence_intervals","undo_snapshots","qa_issues","audit_events"):
            db.execute(f"DELETE FROM {table} WHERE scene_token=?",(SCENE,))
        db.execute("UPDATE scenes SET curve_mode='auto',auto_interpolate=1 WHERE scene_token=?",(SCENE,))


def upsert(s,f,track,offset=0.,geo=None):
    if geo is None:
        geo=dict(center_xyz=[703+f*.27,1825+offset,1.5],size_wlh=[1.8+.02*f,4.3,1.6],
                 yaw_deg=20+f*1.1)
    return s.upsert_box(SCENE,dict(frame_index=f,track_id=track,base_revision=s.store.get_scene(SCENE).revision,
                        frame="global",nuscenes_category="vehicle.car",auto_extrapolate=True,**geo))


def db_report(db, out):
    clone(db)
    svc=StudioService(StudioStore(db),load_config(db_path=db))
    facts={}
    def read(i):
        return svc.get_frame(SCENE,i,include_points=False)
    def list_track():
        return svc.store.list_track_boxes(SCENE,IDS[0])
    def revision():
        return svc.store.get_scene(SCENE).revision
    def save_fact(label,frames):
        facts[label]={str(i):dict(boxes=[[b["track_id"],b["source"],b["source_anchors"]] for b in read(i)["boxes"]],
                          previews=[b["track_id"] for b in read(i)["previews"]],revision=read(i)["scene"]["revision"]) for i in frames}

    for k,track in enumerate(IDS):
        upsert(svc,0,track,k*3.2)
    r=revision()
    assert len(svc.store.list_boxes(SCENE))==3
    save_fact("F0_only",range(5))
    assert revision()==r and not read(4)["boxes"] and len(read(4)["previews"])==3
    facts["A-suggest-one"]=svc.suggest_review(SCENE,IDS[0],0)
    assert facts["A-suggest-one"]["status"]=="insufficient_evidence"
    upsert(svc,4,IDS[0])
    save_fact("F0_F4", range(1,13))
    assert all(svc.store.get_box(SCENE,i,IDS[0]).source=="interpolated" for i in range(1,4))
    assert all([b.frame_index for b in svc.store.list_track_boxes(SCENE,other)]==[0] for other in IDS[1:])
    assert IDS[0] not in facts["F0_F4"]["12"]["previews"]
    facts["A-suggest-two"]=svc.suggest_review(SCENE,IDS[0],4)
    upsert(svc,7,IDS[0])
    save_fact("F0_F4_F7",range(4,12))
    upsert(svc,8,IDS[0])
    save_fact("F0_F4_F7_F8",range(7,13))
    assert svc.store.get_box(SCENE,9,IDS[0]).source=="propagated"
    assert svc.store.get_box(SCENE,10,IDS[0]) is None
    for f in (8,7,4):
        svc.delete_box(SCENE,f,IDS[0],base_revision=revision())
    assert [b.frame_index for b in list_track()]==[0]
    save_fact("after_deletes",range(11))
    r=revision()
    payload,sha=svc.export_scene(SCENE)
    assert revision()==r and '"preview"' not in json.dumps(payload)
    facts["export_sha"]=sha
    svc.close()
    svc=StudioService(StudioStore(db),load_config(db_path=db))
    assert [b.frame_index for b in list_track()]==[0]
    assert svc.store.get_scene(SCENE).revision==r
    upsert(svc,4,IDS[0])
    result=svc.apply_track_op(SCENE,dict(op="mark_absence",track_id=IDS[0],start_frame=7,end_frame=40,
                reason="exited_scene",base_revision=revision()))
    assert all(not any(b["track_id"]==IDS[0] for b in read(i)["boxes"]+read(i)["previews"]) for i in (7,12,40))
    facts["end_track_absence"]=result["absence_interval"]
    svc.undo(SCENE,dict(base_revision=revision()))
    assert not svc.store.list_absence_intervals(SCENE,track_id=IDS[0])
    upsert(svc,10,IDS[0])
    try:
        svc.apply_track_op(SCENE,dict(op="mark_absence",track_id=IDS[0],start_frame=7,end_frame=40,
                    reason="exited_scene",base_revision=revision()))
    except BadRequestError as exc:
        facts["end_conflict"]=exc.code
    assert facts["end_conflict"]=="protected_box"
    upsert(svc,4,"audit-late",9)
    assert "audit-late" not in [b["track_id"] for b in read(0)["boxes"]+read(0)["previews"]]
    issue=svc.create_issue(SCENE,dict(frame_index=2,track_id=IDS[0],comment="audit-QC",severity="blocker"))["issue"]
    facts["qc_issue"]=issue
    facts["visible_at_issue"]=read(2)["issues"]
    r1=[b.frame_index for b in list_track() if b.source=="keyframe"]
    for status in ("acknowledged","resolved"):
        try:
            facts["qc_"+status]=svc.update_issue(SCENE,issue["issue_id"],dict(status=status))
        except BadRequestError as exc:
            facts["qc_"+status]=exc.code
    assert r1==[b.frame_index for b in list_track() if b.source=="keyframe"]
    # Untrusted research seed through the actual service.
    seed=svc.store.list_boxes("research-03")
    seed_key=[b for b in seed if b.source=="keyframe"][-1]
    facts["actual_seed_advice"]=svc.suggest_review("research-03",seed_key.track_id,seed_key.frame_index)
    facts["seed_provenance"]=endpoint_provenance(seed_key)
    # Human-confirmed memento preserves actual lineage and measures the three branches independently.
    with sqlite3.connect((ROOT/"db/snapshot.sqlite3").as_uri()+"?mode=ro",uri=True) as conn:
        snap,=conn.execute("SELECT boxes_before_json FROM undo_snapshots WHERE scene_token=? AND revision_after=27",(SCENE,)).fetchone()
    for b in sorted((b for b in json.loads(snap) if b["track_id"]=="bus-001" and b["source"]=="keyframe"),
                    key=lambda b:b["frame_index"]):
        i=b["frame_index"]
        svc.upsert_box(SCENE,dict(base_revision=revision(),frame_index=i,track_id="bus-audit",
                       nuscenes_category=b["nuscenes_category"],frame="global",auto_extrapolate=True,
                       **{key:b[key] for key in ("center_xyz","size_wlh","rotation_wxyz")}))
        facts[f"bus_actual_advice_F{i}"]=svc.suggest_review(SCENE,"bus-audit",i)
    assert facts["bus_actual_advice_F0"]["status"]=="insufficient_evidence"
    assert facts["bus_actual_advice_F10"]["status"]=="inspection_only"
    from dataclasses import replace
    anchors=[b for b in svc.store.list_track_boxes(SCENE,IDS[0]) if b.source=="keyframe"][:2]
    now=anchors[1]
    fs=svc.store.list_frames(SCENE)
    following=[f for f in fs if f.frame_index>now.frame_index]
    branches={
       "conservative_065":[replace(anchors[0],center_xyz=now.center_xyz,size_wlh=now.size_wlh),replace(now,rotation_wxyz=(1,0,0,0))],
       "ordinary_15":[replace(anchors[0],center_xyz=(now.center_xyz[0]-.8,*now.center_xyz[1:]),size_wlh=now.size_wlh,rotation_wxyz=now.rotation_wxyz),now],
       "slow_4":[replace(anchors[0],center_xyz=now.center_xyz,size_wlh=now.size_wlh,rotation_wxyz=now.rotation_wxyz),now],
    }
    facts["branch_fixture"]={k:suggest_check_frame(v,following,supported=True,calibrated_gap_s=10 if k=="slow_4" else None) for k,v in branches.items()}
    facts["memento_sizes"]=[(b["frame_index"],b["size_wlh"]) for b in json.loads(snap) if b["source"]=="keyframe"]
    dump(out/"service-audit.json",facts)
    return svc

def ref_projection(frame,chn,p):
    camera=frame["camera_models"][chn]
    def tf(v):
        w,x,y,z=v["rotation"]; return Rotation.from_quat([x,y,z,w]),np.array(v["translation"])
    lc,le=map(tf,frame["lidar_transforms"])
    cc,ce=map(tf,(camera["calibration"],camera["pose"]))
    g=le[0].apply(lc[0].apply(p)+lc[1])+le[1]
    local=cc[0].inv().apply(ce[0].inv().apply(g-ce[1])-cc[1])
    k=camera["calibration"]["camera_intrinsic"]
    return local.tolist(),(np.asarray(k)@local/local[2])[:2].tolist()

def cameras(svc, out, source):
    samples=[]
    metadata=[]
    raw={x["token"]:x for x in load(DATA/"v1.0-mini/sample_data.json")}
    ego={x["token"]:x for x in load(DATA/"v1.0-mini/ego_pose.json")}
    calib={x["token"]:x for x in load(DATA/"v1.0-mini/calibrated_sensor.json")}
    for i in (0,4,10,21,40):
        data=svc.get_frame(SCENE,i,include_points=False)["frame"]
        stored=svc.store.list_frames(SCENE)[i]
        infos=[]
        for c,m in sorted(data["camera_models"].items()):
            assert len(m["calibration"]["camera_intrinsic"])==3
            assert m["timestamp_us"]==stored.cameras[c]["timestamp_us"]
            assert m["sample_data_token"]==stored.cameras[c]["sample_data_token"]
            assert m["pose"]==stored.cameras[c]["ego_pose"]
            original=raw[m["sample_data_token"]]
            assert original["sample_token"]==data["sample_token"] and original["timestamp"]==m["timestamp_us"]
            assert m["pose"]["translation"]==ego[original["ego_pose_token"]]["translation"]
            assert m["calibration"]["camera_intrinsic"]==calib[original["calibrated_sensor_token"]]["camera_intrinsic"]
            for x in (3.,5.):
                for y in (-1.,1.):
                    for z in (-1.,1.):
                        p=[x,y,z]
                        points,pixel=ref_projection(data,c,p)
                        samples.append(dict(frame=data,channel=c,p=p,xyz=points,uv=pixel))
            infos.append(dict(channel=c,token=m["sample_data_token"],timestamp_us=m["timestamp_us"],
                              delta_us=m["timestamp_us"]-data["timestamp_us"]))
        assert len(infos)==6
        metadata.append(dict(frame=i,channels=infos))
    dump(out/"camera-input.json",samples)
    dump(out/"camera-metadata.json",metadata)
    subprocess.run(["node",str(ROOT/"research/camera_check.mjs"),str(source/"n1_02b/web/js/camera-projection.js"),
                    str(out/"camera-input.json")],check=True)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,default=ROOT/"results")
    opts=p.parse_args()
    database=ROOT/"db"/"baseline-audit.sqlite3"
    service=db_report(database,opts.out)
    cameras(service,opts.out,Path.cwd())
    service.close()
    if not (ROOT/"db"/"browser-audit.sqlite3").exists():
        clone(ROOT/"db"/"browser-audit.sqlite3")

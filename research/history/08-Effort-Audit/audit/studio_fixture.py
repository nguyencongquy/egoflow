"""Disposable service probes. No live configuration or database is used."""
import argparse,json, math, tempfile
from pathlib import Path
from time import perf_counter
from n1_02b.config import load_config
from n1_02b.propagate import compute_bounded_extrapolation
from n1_02b.server import create_server
from n1_02b.service import ApiError,StudioService
from n1_02b.store import StudioStore
from contextlib import closing

ROOT=Path(__file__).resolve().parents[1]
RGB=ROOT.parent.parent/"work/nuscenes-mini-rgb"
SYN="sample-scene-0001"
REAL="scene-0916"
IDS=("AUD-A","AUD-B","AUD-C")

class Trace:
    def __init__(self,svc,scene):
        self.s=svc;self.scene=scene;self.commands=[]
    def rev(self): return self.s.store.get_scene(self.scene).revision
    def action(self,action,*args,**kwargs):
        t=perf_counter()
        try:
            result=getattr(self.s,action)(self.scene,*args,**kwargs)
            self.commands.append(dict(action=action,ms=(perf_counter()-t)*1000,outcome="ok"))
            return result
        except ApiError as err:
            self.commands.append(dict(action=action,ms=(perf_counter()-t)*1000,outcome=err.code))
            return {"error":err.code}
    def frame(self,n): return self.action("get_frame",n,include_points=False)
    def save(self,track,n,x=None):
        i=IDS.index(track)
        return self.action("upsert_box",dict(base_revision=self.rev(),frame_index=n,track_id=track,
            class_name="car",frame="global",center_xyz=[x if x is not None else 8+n*.2,i*3.,.8],
            size_wlh=[1.8,4.4,1.6],yaw_deg=0,auto_extrapolate=True))
    def op(self,track,operation,**kw):
        return self.action("apply_track_op",dict(base_revision=self.rev(),track_id=track,op=operation,**kw))
    def keys(self,tid): return [b.frame_index for b in self.s.store.list_track_boxes(self.scene,tid) if b.source=="keyframe"]
    def labels(self,tid): return [b.frame_index for b in self.s.store.list_track_boxes(self.scene,tid)]
    def previews(self,frame): return sorted(b["track_id"] for b in frame["previews"] if b["track_id"] in IDS)

def measure(z):
    a,b,c=IDS; result={}
    def log(key,checks,**info):
        result[key]=dict(checks=checks,**info)
    z.save(a,0)
    r=z.rev(); f=z.frame(4)
    log("TR-01",dict(preview=a in z.previews(f),nosave=z.labels(a)==[0],same_revision=z.rev()==r),
        preview=z.previews(f),geometry=next((x["center_xyz"] for x in f["previews"] if x["track_id"]==a),None))
    z.save(b,0)
    log("TR-02",dict(independent=z.labels(a)==z.labels(b)==[0]))
    z.save(c,0); f=z.frame(4)
    log("TR-11",dict(api_all=z.previews(f)==list(IDS)),api=z.previews(f))
    s0=z.s.store.get_box(z.scene,0,a)
    z.save(a,4)
    tail=z.labels(a)
    log("TR-03",dict(anchors=z.keys(a)==[0,4],interior=all(i in tail for i in range(1,4)),
                     exact_example=tail==list(range(9)),others=z.labels(b)==z.labels(c)==[0]),labels=tail)
    f=z.frame(12)
    log("TR-12",dict(preview_from_f4=any(x["track_id"]==a and x.get("source_anchors")==[4] for x in f["previews"]),
                     no_saved_9_12=not set(range(9,13))&set(z.labels(a))),
        previews=z.previews(f),saved_tail=f["tail_status"][a]["frames"],prior_frame_4_us=z.frame(4)["frame"]["timestamp_us"],
        frame_8_us=z.frame(8)["frame"]["timestamp_us"])
    z.save(a,7)
    end=z.labels(a)
    log("TR-04",dict(anchors=z.keys(a)==[0,4,7],span=end==list(range(11)),retains_first=z.s.store.get_box(z.scene,0,a)==s0),labels=end)
    z.save(a,8)
    log("TR-05",dict(keys=z.keys(a)==[0,4,7,8],retracts_10=z.labels(a)==list(range(10))),labels=z.labels(a))
    for i in (8,7,4):
        z.action("delete_box",i,a,base_revision=z.rev())
    log("TR-06",dict(retracts=z.labels(a)==[0],others=z.labels(b)==z.labels(c)==[0]),retained=z.labels(a))
    with closing(StudioStore(z.s.config.db_path)) as other:
        k=[v.frame_index for v in other.list_track_boxes(z.scene,a) if v.source=="keyframe"]
    log("TR-07",dict(persists=k==[0]),keys=k)
    z.save(a,4)
    outside=z.op(a,"mark_absence",start_frame=7,end_frame=15,reason="exited_scene")
    after=z.frame(9)
    log("TR-08",dict(retracts=max(z.labels(a))==6,outside=any(x["track_id"]==a for x in after["frame_absences"]),
                     no_reappearance=a not in z.previews(after)),end=z.labels(a),result=outside.get("error"))
    z.action("undo",dict(base_revision=z.rev()))
    z.save(a,8)
    collision=z.op(a,"mark_absence",start_frame=7,end_frame=15,reason="exited_scene")
    log("TR-13",dict(after_end=a not in z.previews(after),marked_conflict="error" in collision,anchor_preserved=8 in z.keys(a)),
        result=collision.get("error"),after=[x["track_id"] for x in after["boxes"] if x["track_id"] in IDS])
    before_start=z.frame(0)
    # A new, distinct target whose first anchor is at F2.
    late=z.action("upsert_box",dict(base_revision=z.rev(),frame_index=2,track_id="AUD-LATE",
        class_name="car",frame="global",center_xyz=[8.,7.,.8],size_wlh=[1.8,4.4,1.6],yaw_deg=0))
    early=z.frame(1)
    result["TR-13"]["checks"]["before_start"]=not any(x["track_id"]=="AUD-LATE" for x in early["boxes"]+early["previews"])
    issued=z.action("create_issue",dict(base_revision=z.rev(),frame_index=4,track_id=a,issue_type="other",severity="blocker",comment="audit stale fixture"))
    iid=issued["issue"]["issue_id"]
    oldkeys=z.keys(a)
    ack=z.action("update_issue",iid,dict(base_revision=z.rev(),status="acknowledged"))
    z.save(a,4,x=9.5)
    state=z.s.store.get_issue(z.scene,iid).to_dict()
    log("TR-09",dict(ack="error" not in ack,no_new_key=z.keys(a)==oldkeys,stale_updated=state.get("status")!="open"),
        ack_result=ack.get("error",ack.get("issue",{}).get("status")),after_revision=state)
    required={(a,i) for i in range(9)}
    z.action("delete_box",3,a,base_revision=z.rev())
    accepted=z.op(a,"accept_segment",start_frame=1,end_frame=8)
    export,sha=z.action("export_scene")
    z.action("reimport_export",dict(export=export))
    persisted={(box.track_id,box.frame_index) for box in z.s.store.list_boxes(z.scene)}
    count=len(z.s.store.list_boxes(z.scene))
    log("TR-10",dict(missing_warning=bool(accepted.get("missing_frames") or accepted.get("error")),
         not_duplicate=len(persisted)==count,not_preview=not any(box.source=="preview" for box in z.s.store.list_boxes(z.scene)),
         missing_stays=(a,3) not in persisted),
         missing=sorted(required-persisted),accept_keys=sorted(accepted),accepted_count=accepted.get("accepted_count"),
         export_sha=sha,export_count=count)
    z.action("update_issue",iid,dict(base_revision=z.rev(),status="resolved"))
    def workflow(name,role):
        return z.action("transition_workflow",dict(base_revision=z.rev(),action=name,role=role))
    if z.s.store.get_scene(z.scene).status in ("todo","pre_labeled"):
        workflow("claim","labeler")
    submitted=workflow("submit_qa","labeler")
    approved=workflow("approve","reviewer")
    released=z.action("release_scene",dict(base_revision=z.rev(),role="reviewer"))
    result["TR-10"].update(workflow=dict(submit=submitted.get("error","ok"),approve=approved.get("error","ok"),
        release=released.get("error","ok"),total_keyframes=len(z.keys(a)),remaining_missing=3 not in z.labels(a)))
    return result

def config(path):
    return load_config(host="127.0.0.1",port=0,db_path=path,data_root=RGB,sample_dir=ROOT/"scratch/sample",
                       allowed_ingest_roots=(RGB,ROOT/"scratch"))

def main(serve):
    with tempfile.TemporaryDirectory(dir=ROOT/"scratch") as tmp:
        cfg=config(Path(tmp)/"fixture.sqlite3")
        if serve:
            server=create_server(cfg,quiet=True)
            svc=server.service
            svc.ingest_nuscenes(RGB,scene_names=(REAL,))
            scene=svc._require_scene(REAL)
            (ROOT/"scratch/browser-target.json").write_text(json.dumps(dict(port=server.server_port,token=scene.scene_token)))
            try: server.serve_forever()
            finally: server.server_close()
        else:
            svc=StudioService(StudioStore(cfg.db_path),cfg)
            svc.ingest_sample()
            svc.ingest_nuscenes(RGB,scene_names=(REAL,))
            tests={}
            for scene in (SYN,REAL):
                tr=Trace(svc,svc._require_scene(scene).scene_token)
                try:
                    tests[scene]=dict(results=measure(tr),commands=tr.commands)
                except Exception as exc:
                    tests[scene]=dict(error=repr(exc),commands=tr.commands)
                    (ROOT/"results/studio-backend.json").write_text(json.dumps(tests,indent=2))
                    raise
            svc.close()
            (ROOT/"results/studio-backend.json").write_text(json.dumps(tests,indent=2))

if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--serve",action="store_true")
    main(parser.parse_args().serve)

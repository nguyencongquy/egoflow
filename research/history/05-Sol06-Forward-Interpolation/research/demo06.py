"""Assemble offline replay and local-only calibrated camera and LiDAR views."""
from collections import defaultdict
import gzip,json,math
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation

from io_data import ROOT,dump,load,mini
from archive06 import records
from adaptive04 import read_scan
from replay06 import frames_only,read_two
from evaluate06 import score,tuples
from n1_02b.contract import yaw_from_quat

PAIRS=[(i,j) for i in range(8) for j in range(i) if (i^j).bit_count()==1]

def camera_index(keys):
    data=ROOT.parent.parent/"work/nuscenes-mini-rgb"
    m=data/"v1.0-mini"
    catalogs={n:{r["token"]:r for r in load(m/(n+".json"))} for n in ("sensor","calibrated_sensor","ego_pose")}
    out=defaultdict(dict)
    for r in load(m/"sample_data.json"):
        if r["sample_token"] not in keys or not r["is_key_frame"]:
            continue
        calib=catalogs["calibrated_sensor"][r["calibrated_sensor_token"]]
        channel=catalogs["sensor"][calib["sensor_token"]]["channel"]
        if channel.startswith("CAM_"):
            out[r["sample_token"]][channel]=(data/r["filename"],calib,catalogs["ego_pose"][r["ego_pose_token"]],r["timestamp"])
    return out


def project(box,K,cam,ego):
    if box is None:
        return None
    xyz,dims,q=box
    w,l,h=dims
    corners=np.array([(x*l/2,y*w/2,z*h/2) for x in (-1,1) for y in (-1,1) for z in (-1,1)])
    world=Rotation.from_quat(q,scalar_first=True).apply(corners)+xyz
    sm,ps=(Rotation.from_quat(s["rotation"],scalar_first=True) for s in (cam,ego))
    loc=sm.inv().apply(ps.inv().apply(world-ego["translation"])-cam["translation"])
    uv=np.einsum("ij,nj->ni",K,loc)
    return [[round(float(x/z),2),round(float(y/z),2)] if z>.2 else None for x,y,z in uv]


def main():
    dest=ROOT/"results/full"
    req={r["id"]:r for r in load(dest/"requests.json")}
    chosen={}
    rr=load(dest/"segments.json")
    good=sorted([r for r in rr if r["panel"]=="I-history" and r["condition"]=="clean" and r["gap"]==16 and
                 r["method"]=="Combined" and r["whole"] and req[r["id"]]["a"]==0],
                key=lambda r:(req[r["id"]]["scene"],req[r["id"]]["track"]))
    severe={r["id"] for r in rr if r["panel"]=="I-history" and r["condition"]=="clean" and r["gap"]==16 and
                 r["method"]=="auto" and r["strict"]<=3 and req[r["id"]]["a"]==0}
    bad=sorted([r for r in rr if r["id"] in severe and r["method"]=="Combined" and r["strict"]<=3],
               key=lambda r:(req[r["id"]]["scene"],req[r["id"]]["track"]))
    chosen={"success":req[good[0]["id"]],"failure":req[bad[0]["id"]]}
    chosen.update({v["tag"]:v for v in req.values() if v["panel"]=="I-named" and v["tag"] in ("case-03","case-04")})
    # Also prepare six-camera evidence on legacy overlap/regression controls, excluded from ZIP.
    evidence={}
    for name in ("scene-0916-14","stress-scene-0103-6346de1c47-15-16","scene-0757-08",
                 "stress-scene-0103-dce1fda2d7-9-16","stress-scene-0103-3620feb00d-18-12"):
        candidates=[v for v in req.values() if v["panel"]=="I-control" and v["tag"]==name]
        pick=next((v for v in candidates if v["condition"]==("clean" if name=="scene-0757-08" else
                   "stress_clean" if "dce1" in name else "stress_noise" if "stress" in name else "noise")),None)
        if pick:
            evidence[name]=pick
    controls={r["id"]:r for r in records(dest/"predictions.jsonl.gz") if r["id"] in {v["id"] for v in evidence.values()}}
    clock=frames_only()
    ds=mini()
    payload={}
    names={"success":"F0/F16 · Thành công nội suy","failure":"F0/F16 · Đoạn trượt nặng","case-03":"03 · Vào cua",
           "case-04":"04 · Giảm tốc"}
    all_items={**chosen,**evidence}
    index= camera_index({f["sample"] for c in all_items.values() for f in clock[c["scene"]]["frames"][
                            c["a"]:min(c["b"]+9,len(clock[c["scene"]]["frames"]))]})
    local=ROOT/"local-only"
    local.mkdir(exist_ok=True)
    projection_packets={}
    for key,c in all_items.items():
        s=clock[c["scene"]]
        a,b=c["a"],c["b"]
        chosen_main=key in chosen
        request={**{k:c[k] for k in ("scene","a","b","category","anchors")},"source":"reference-seeded" if c["condition"]=="clean" else "catalog / archived anchors",
                 "display_id":f"draft-{key}"}
        if chosen_main:
            replay=read_two(request,s)
            phases={
                "P":replay["first"]["P"],
                "T":replay["first"]["T"],
                "I":replay["interpolation"]["I"],
                "P-restart":replay["restart"]["P"],
                "T-restart":replay["restart"]["T"]}
        else:
            phases={"I":controls[c["id"]]["modes"]["I"]}
        frames=[f for f in s["frames"][a:min(b+9,len(s["frames"]))]]
        truth=ds[c["scene"]]["truth"][c["track"]]
        ctr=np.asarray(c["anchors"][str(a)][0])
        cams={}
        phases={mode:{arm:{r["f"]:r for r in rows} for arm,rows in variants.items()}
                for mode,variants in phases.items()}
        def compact(box):
            if box is None:
                return None
            return [*[round(float(x),3) for x in np.asarray(box[0])-ctr],list(box[1]),round(yaw_from_quat(box[2]),5)]
        labels={i:compact(p[0]) for i,p in truth.items() if a<=i<=frames[-1]["idx"]}
        group={"phases":{},"a":a,"b":b,"last":frames[-1]["idx"],"label":names.get(key,key),"source":request["source"],
               "id":request["display_id"],"anchors":{int(i):compact(bx) for i,bx in c["anchors"].items()},
               "gt":labels,"clock":{f["idx"]:[f["ts"],f["lidar_ts"]] for f in frames}}
        mode_draw={"P":("A","Damped"),"T":("S02","Track"),"I":("auto","B0-multi","B4","Combined","Ground","Combined-Z"),
                   "P-restart":("A","Damped"),"T-restart":("S02","Track")}
        for mn,arms in phases.items():
            group["phases"][mn]={}
            for arm in mode_draw[mn]:
                buff={}
                for i,row in arms[arm].items():
                    box=row["box"]
                    v=score(tuples(box),tuples(truth[i][0])) if i in truth and box else None
                    d=row.get("diag",row)
                    buff[i]=dict(box=compact(box),state=d.get("reason",d.get("state",d.get("method_used"))),
                                 support=d.get("support"),ground=d.get("ground",d.get("ground_applied")),
                                 latest=row.get("read_until"),metric={x:v[x] for x in ("ok","iou","xyz","yaw","z","bottom")} if v else None)
                group["phases"][mn][arm]=buff
        points_view={}
        for f in frames:
            i=f["idx"]
            candidate_boxes={}
            for mn,mm in phases.items():
                for arm in mode_draw[mn]:
                    if i in mm[arm]:
                        candidate_boxes[mn+"/"+arm]=mm[arm][i]["box"]
            candidate_boxes["gt"]=truth[i][0] if i in truth else None
            if str(i) in c["anchors"]:
                candidate_boxes["anchor"]=c["anchors"][str(i)]
            base=next((candidate_boxes[k] for k in ("I/auto","P/Damped","T-restart/Track","anchor","gt") if candidate_boxes.get(k)),None)
            pt=read_scan(s["root"],f)
            if pt is not None and base:
                center=np.asarray(base[0])
                clip=pt[(abs(pt[:,0]-center[0])<14)&(abs(pt[:,1]-center[1])<14)&(abs(pt[:,2]-center[2])<2)]
                subset=clip[np.linspace(0,len(clip)-1,min(500,len(clip)),dtype=int)]
                points_view[i]=np.round((subset-ctr)[:,:2],2).tolist()
            info={}
            for ch,(image,cal,ego,ts) in sorted(index.get(f["sample"],{}).items()):
                if not image.exists():
                    continue
                im=Image.open(image).convert("RGB")
                w,h=im.size
                im.thumbnail((384,216))
                name=f"{key}_{i}_{ch}.jpg"
                im.save(local/name,quality=78)
                scale=np.diag([im.width/w,im.height/h,1.])
                K=np.einsum("ij,jk->ik",scale,np.asarray(cal["camera_intrinsic"]))
                info[ch]=dict(img=name,w=im.width,h=im.height,delta_ms=(ts-f["ts"])/1000,
                    boxes={v:project(box,K,cal,ego) for v,box in candidate_boxes.items()})
            cams[i]=info
        projection_packets[key]=dict(cameras=cams,points=points_view,request=request)
        if chosen_main:
            group["first_hash"]=replay["first_hash"]
            payload[key]=group
            if key=="success":
                dump(ROOT/"TWO_ANCHOR_FIXTURE.json",request)
                dump(ROOT/"results/replay-success.json",replay)
    (local/"sensors.js").write_text("window.SOL06_SENSORS="+json.dumps(projection_packets,separators=(",",":"))+";\n")
    dump(ROOT/"results/replay-selection.json",{"main":chosen,"identity_controls":evidence})
    dest=ROOT/"DEMO_VI.html"
    text=(ROOT/"research/demo06.html").read_text()
    dest.write_text(text.replace("%%DATA%%",json.dumps(dict(cases=payload,edges=PAIRS),ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")))
    print("Replay",[(k,x["label"],x["a"],x["b"]) for k,x in payload.items()])

if __name__=="__main__":
    main()

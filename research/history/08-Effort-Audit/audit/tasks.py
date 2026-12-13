"""Freeze real mini task metadata. Expected boxes go to a reviewer-only file."""
from collections import defaultdict,Counter
import csv,hashlib,json,math,random
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT.parent.parent/"work/nuscenes-mini-rgb"
META=DATA/"v1.0-mini"
SEED=20261213
SCENARIOS=("stationary","steady","turn","accelerate","brake","combined","distant_or_occluded")

def read(stem): return json.loads((META/f"{stem}.json").read_text())
def write(path, item): path.write_text(json.dumps(item,indent=2,ensure_ascii=False)+"\n")
def obj(a):
    return dict(center_xyz=a["translation"],size_wlh=a["size"],rotation_wxyz=a["rotation"])

def main():
    tables={k:{r["token"]:r for r in read(k)} for k in ("scene","sample","sensor","calibrated_sensor","ego_pose","category","instance")}
    camera=defaultdict(dict)
    for row in read("sample_data"):
        if row["is_key_frame"]:
            channel=tables["sensor"][tables["calibrated_sensor"][row["calibrated_sensor_token"]]["sensor_token"]]["channel"]
            if (DATA/row["filename"]).is_file(): camera[row["sample_token"]][channel]=row
    byscene=defaultdict(list)
    for row in tables["sample"].values(): byscene[row["scene_token"]].append(row)
    for s in byscene.values(): s.sort(key=lambda f:f["timestamp"])
    track=defaultdict(dict)
    for a in read("sample_annotation"):
        inst=tables["instance"][a["instance_token"]]
        if tables["category"][inst["category_token"]]["name"]=="vehicle.car":
            track[a["instance_token"]][a["sample_token"]]=a
    options=defaultdict(list)
    for sid,frames in byscene.items():
        scene=tables["scene"][sid]; name=scene["name"]; log=scene["log_token"]
        for a in range(len(frames)-8):
            part=frames[a:a+9]
            ids=[p["token"] for p in part]
            if any(len(camera[f])!=7 for f in ids): continue
            for uid,truth in track.items():
                if not all(f in truth for f in ids): continue
                ad=[truth[f] for f in ids]
                if ad[0]["num_lidar_pts"]<3: continue
                xyz=np.array([j["translation"] for j in ad]);step=np.linalg.norm(np.diff(xyz[:,:2],axis=0),axis=1)
                times=np.array([p["timestamp"] for p in part])/1e6
                speed=step/np.diff(times)
                quat=Rotation.from_quat([j["rotation"] for j in ad],scalar_first=True)
                yaw=np.unwrap(quat.as_euler("ZYX")[:,0]); turn=float(np.ptp(yaw)*180/np.pi)
                span=float(np.linalg.norm(xyz[-1,:2]-xyz[0,:2])); acc=float(np.mean(speed[-3:])-np.mean(speed[:3]))
                lidar=[camera[f]["LIDAR_TOP"] for f in ids]
                ego=[tables["ego_pose"][j["ego_pose_token"]] for j in lidar]
                ego_step=float(np.linalg.norm(np.array(ego[-1]["translation"][:2])-ego[0]["translation"][:2]))
                e=ego[0]; c=tables["calibrated_sensor"][lidar[0]["calibrated_sensor_token"]]
                p=Rotation.from_quat(e["rotation"],scalar_first=True).inv().apply(xyz[0]-e["translation"])
                p=Rotation.from_quat(c["rotation"],scalar_first=True).inv().apply(p-c["translation"])
                dist=float(np.linalg.norm(p[:2]))
                if dist>65 or dist<4: continue
                markers={
                    "stationary": (span<.25 and max(step)<.15 and ego_step>2, ego_step),
                    "steady": (span>8 and turn<10 and np.std(speed)<1.3, span),
                    "turn": (span>2 and turn>=15,turn),
                    "accelerate": (acc>=1.5 and turn<17,acc),
                    "brake": (acc<=-1.5 and turn<20,-acc),
                    "combined": (abs(acc)>=1.5 and turn>=15,abs(acc)+turn/15),
                    "distant_or_occluded": (dist>=25 and min(j["num_lidar_pts"] for j in ad)<=4, dist),
                }
                live_after=any(f["token"] in truth for f in frames[a+9:])
                disappeared=(a+9<len(frames) and not live_after and a+9<=len(frames)-2
                              and all(len(camera[f["token"]])==7 for f in frames[a+9:a+11]))
                multi=sum(ids[0] in obj and obj[ids[0]]["num_lidar_pts"]>=12 for obj in track.values())
                stats=dict(step_mean=float(np.mean(speed)),turn_deg=turn,net_speed_delta_mps=acc,ego_translation_m=ego_step,
                           start_distance_m=dist,in_life_min_points=min(j["num_lidar_pts"] for j in ad))
                record=dict(scene=name,log=log,a=a,b=a+8,f0_geom=obj(ad[0]),end=a+8,
                            cues=dict(range_band_m=[5*int(dist/5),5*int(dist/5)+5],direction=
                                ("phía trước" if p[0]>0 else "phía sau")+" · "+("trái" if p[1]>0 else "phải"),
                                vehicle_class="vehicle.car"),stats=stats,multi_available=multi,disappeared=disappeared,
                            frames=part,gt=ad,instances=[uid])
                for st,(condition,score) in markers.items():
                    if condition: options[st].append((float(score),record))
                if disappeared: options["lifecycle"].append((span,record))
                if multi>=3 and ad[0]["num_lidar_pts"]>=12: options["multi"].append((multi,record))
    chosen=[]; seen=set()
    # Choose rare maneuvers first to keep one distinct scene for each scored clip.
    for st in sorted(SCENARIOS,key=lambda s:len({r["scene"] for _,r in options[s]})):
        available=sorted(((-v,r["scene"],r["a"],r["instances"][0],r) for v,r in options[st] if r["scene"] not in seen),key=lambda t:t[:4])
        if not available: continue
        r=available[0][-1];seen.add(r["scene"]);chosen.append((st,r,"blank"))
    for st in ("lifecycle","multi"):
        available=sorted(((-v,r["scene"],r["a"],r["instances"][0],r) for v,r in options[st] if r["scene"] not in seen),key=lambda t:t[:4])
        if not available: continue
        r=available[0][-1]; seen.add(r["scene"]); chosen.append((st,r,"blank"))
    remaining=sorted((r["scene"],r["a"],r["instances"][0],r) for _,r in options["steady"] if r["scene"] not in seen)
    if remaining:
        _,_,_,r=remaining[0]; seen.add(r["scene"]);chosen.append(("second_anchor",r,"seeded"))
    def disjoint(r,selected):
        return all(x["scene"]!=r["scene"] or r["b"]+2<x["a"] or r["a"]>x["b"]+2+(2 if st=="lifecycle" else 0)
                   for st,x,_ in selected)
    steady=sorted((r["scene"],r["a"],r["instances"][0],r) for _,r in options["steady"])
    second=next((t[-1] for t in steady if disjoint(t[-1],chosen)),None)
    if second is not None:
        chosen.append(("second_anchor",second,"seeded"))
    practice=[]
    for arm in ("stationary","turn"):
        pool=sorted((x["scene"],x["a"],x["instances"][0],x) for _,x in options[arm])
        item=next((p[-1] for p in pool if disjoint(p[-1],chosen+practice)),None)
        if item is not None: practice.append((arm,item,"practice"))
    training=[dict(scene=x["scene"],first=x["a"],last=x["b"],cues=x["cues"],scenario=st) for st,x,_ in practice]
    digests={}
    def content_sha(path):
        if path not in digests:
            with (DATA/path).open("rb") as fd: digests[path]=hashlib.file_digest(fd,"sha256").hexdigest()
        return digests[path]
    visible=[]; reviewer={}; assets=[]
    for i,(st,r,arm) in enumerate(chosen,1):
        tid=f"T{i:02d}"
        is_lifecycle=(st=="lifecycle")
        frames=list(r["frames"])
        if is_lifecycle:
            s=next(v for v in byscene.values() if v[0]["scene_token"]==frames[0]["scene_token"])
            frames.extend(s[r["b"]+1:r["b"]+3])
        aliases=["obj-A"]; references={str(r["a"]+j):{"obj-A":obj(g)|{"class":"vehicle.car"}} for j,g in enumerate(r["gt"])}
        cues=[dict(track_alias="obj-A",**r["cues"])]
        if st=="multi":
            sample0=frames[0]["token"]
            choices=sorted((k for k,ts in track.items() if k!=r["instances"][0] and all(f["token"] in ts for f in frames)
                            and ts[sample0]["num_lidar_pts"]>=12),key=lambda k:-track[k][sample0]["num_lidar_pts"])
            for alias,k in zip(("obj-B","obj-C"),choices[:2]):
                aliases.append(alias)
                lidar0=camera[sample0]["LIDAR_TOP"]
                e=tables["ego_pose"][lidar0["ego_pose_token"]]; ca=tables["calibrated_sensor"][lidar0["calibrated_sensor_token"]]
                p=Rotation.from_quat(e["rotation"],scalar_first=True).inv().apply(np.asarray(track[k][sample0]["translation"])-e["translation"])
                p=Rotation.from_quat(ca["rotation"],scalar_first=True).inv().apply(p-ca["translation"])
                q=int(float(np.linalg.norm(p[:2]))/5)*5
                cues.append(dict(track_alias=alias,range_band_m=[q,q+5],direction=("phía trước" if p[0]>0 else "phía sau")+" · "+("trái" if p[1]>0 else "phải"),vehicle_class="vehicle.car"))
                for j,f in enumerate(frames):
                    references[str(r["a"]+j)][alias]=obj(track[k][f["token"]])|{"class":"vehicle.car"}
        asset=[dict(frame=r["a"]+j,sample_token=f["token"],channels={k:dict(
            path=v["filename"],content_sha256=content_sha(v["filename"]),timestamp_us=v["timestamp"],sample_data_token=v["token"],
            calibration=tables["calibrated_sensor"][v["calibrated_sensor_token"]],
            pose=tables["ego_pose"][v["ego_pose_token"]]) for k,v in sorted(camera[f["token"]].items())}) for j,f in enumerate(frames)]
        def sha(value):
            return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":")).encode()).hexdigest()
        visible.append(dict(task_id=tid,scenario=st,mode=arm,scene=r["scene"],driving_log=r["log"],
          first=r["a"],last=r["a"]+len(frames)-1,cues=cues,aliases=aliases,package_sha256=sha(asset),
          seed_sha256=sha(r["f0_geom"] if arm=="seeded" else [])))
        reviewer[tid]=dict(frames=references,end=r["b"],stratum=st,stats=r["stats"],anchors_seeded=r["f0_geom"] if arm=="seeded" else None)
        if is_lifecycle:
            for j in (1,2): reviewer[tid]["frames"][str(r["b"]+j)]={}
        assets.append(dict(task_id=tid,frames=asset))
    write(ROOT/"pilot/tasks.json",dict(seed=SEED,tasks=visible,practice_clips=training,
        missing=[st for st in (*SCENARIOS,"multi","lifecycle","second_anchor") if st not in {r["scenario"] for r in visible}],
        practice_status="frozen disjoint frames; operator sessions not run"))
    write(ROOT/"scratch/reviewer-reference.json",reviewer)
    write(ROOT/"pilot/sensor-manifest.json",assets)
    team=[("P01","novice"),("P02","novice"),("P03","experienced"),("P04","experienced")]
    slots=[]
    for arm in ("blank","seeded"):
        pool=[p for p in visible if p["mode"]==arm]
        random.Random(SEED+int(arm=="seeded")).shuffle(pool)
        # Two mirrored AB/BA sequences within each experience stratum.
        for k,(op,experience) in enumerate(team):
            shift=(k//2)%max(1,len(pool))
            ordered=pool[shift:]+pool[:shift]
            for j,task in enumerate(ordered,1):
                tool="EgoFlow" if (j+k)%2 else "CVAT"
                slots.append(dict(session_id=f"{op}-{task['task_id']}",operator_code=op,experience_band=experience,
                    mode=arm,task_id=task["task_id"],round=j,tool=tool,package_sha256=task["package_sha256"],
                    seed_sha256=task["seed_sha256"],order="AB" if k%2==0 else "BA"))
    counter=Counter((v["task_id"],v["experience_band"],v["tool"]) for v in slots)
    assert len({(v["operator_code"],v["task_id"]) for v in slots})==len(slots)
    assert counter and all(n==1 for n in counter.values())
    with (ROOT/"pilot/assignments.csv").open("w",newline="") as fd:
        cw=csv.DictWriter(fd,fieldnames=slots[0]);cw.writeheader();cw.writerows(slots)
    print(len(visible),len(slots),training)

if __name__=="__main__":
    main()

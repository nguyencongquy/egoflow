"""Secondary endpoint stress and audit diagnostic rendering from local data."""
from collections import Counter,defaultdict
from pathlib import Path
import csv,hashlib,json,math
from PIL import Image,ImageDraw
import numpy as np

from io_data import ROOT,dump,load,mini
from archive06 import records
from run06 import infer
from demo06 import camera_index,project,PAIRS
from evaluate06 import score,tuples
from n1_02b.contract import yaw_from_quat

def perturb(path):
    req=load(path/"requests.json")
    rows=[r for r in req if r["panel"]=="I-history" and r["b"]-r["a"]==16]
    matching={(r["scene"],r["track"],r["a"]):r for r in rows if r["condition"]=="noise"}
    cohort=sorted((r for r in rows if r["condition"]=="clean"),key=lambda r:hashlib.sha256(("20261213"+r["id"]).encode()).digest())[:24]
    cases=[]
    ds=mini()
    for r in cohort:
        n=matching[r["scene"],r["track"],r["a"]]
        a,b=map(str,(r["a"],r["b"]))
        left,right=r["anchors"][a],r["anchors"][b]
        theta=yaw_from_quat(left[2])
        shift=(-.30*math.sin(theta),.30*math.cos(theta),0)
        shared={i:[list(np.asarray(box[0])+shift),box[1],box[2]] for i,box in r["anchors"].items()}
        for label,boxes in (("clean",r["anchors"]),("left_only",{a:n["anchors"][a],b:right}),
                           ("right_only",{a:left,b:n["anchors"][b]}),("shared_bias",shared)):
            cases.append((r|dict(anchors=boxes),label))
    out=ROOT/"results/secondary"
    out.mkdir(exist_ok=True)
    raw=[]
    for r,c in cases:
        ds0=ds[r["scene"]]
        safe={"frames":ds0["frames"],"root":ds0["root"]}
        raw.append(dict(r=r,condition=c,predictions=infer(r,safe,True)["I"]))
    dump(out/"predictions.json",raw)
    totals=defaultdict(Counter)
    for row in raw:
        r=row["r"]
        gt=ds[r["scene"]]["truth"][r["track"]]
        for arm in ("auto","B0-multi","B4","Combined"):
            vals=[score(tuples(v["box"]),tuples(gt[v["f"]][0])) for v in row["predictions"][arm]]
            totals[row["condition"],arm].update(n=1,whole=int(all(v["ok"] for v in vals)),strict=sum(v["ok"] for v in vals),total=len(vals))
    dump(out/"summary.json",[dict(condition=c,arm=a,**v) for (c,a),v in sorted(totals.items())])

def incidents(path):
    selection=load(ROOT/"results/replay-selection.json")["identity_controls"]
    chosen={"scene-0916-14":[6,8,10],"stress-scene-0103-6346de1c47-15-16":[18,22,27],
            "scene-0757-08":[28,30,31],"stress-scene-0103-dce1fda2d7-9-16":[15,20],
            "stress-scene-0103-3620feb00d-18-12":[23,29]}
    rivals={"scene-0916-14":"7a2612095f7840048f58d69a07e836a5","stress-scene-0103-6346de1c47-15-16":"dce1fda2d70945c792dcc27074ec6aa9"}
    ds=mini()
    calibration=camera_index({ds[v["scene"]]["frames"][i]["sample"] for name,v in selection.items() for i in chosen[name]
                              if 0<=i<len(ds[v["scene"]]["frames"])})
    selected={v["id"]:name for name,v in selection.items()}
    packed={}
    local=ROOT/"local-only"
    for r in records(path/"predictions.jsonl.gz"):
        if r["id"] not in selected:
            continue
        name=selected[r["id"]]; q=selection[name]
        sc=ds[q["scene"]]
        words={}
        for i in chosen[name]:
            if not q["a"]<i<q["b"]:
                continue
            f=sc["frames"][i]
            gt=sc["truth"][q["track"]][i][0]
            other=sc["truth"].get(rivals.get(name),{}).get(i)
            p={k:next(v["box"] for v in r["modes"]["I"][k] if v["f"]==i) for k in ("B0-multi","B4","Combined")}
            p["target"]=gt
            if other:
                p["rival"]=other[0]
            group=[]
            panel=Image.new("RGB",(1320,540),"#18272b")
            draw=ImageDraw.Draw(panel)
            draw.text((5,5),f"{name}  F{i} | B4 cyan | Combined green | target orange | rival mauve",fill="white")
            for j,(ch,(image,cal,ego,ts)) in enumerate(sorted(calibration[f["sample"]].items())):
                if not image.is_file():
                    continue
                im=Image.open(image).convert("RGB")
                w,h=im.size
                im.thumbnail((440,247))
                scale=np.diag([im.width/w,im.height/h,1.])
                K=np.einsum("ij,jk->ik",scale,np.asarray(cal["camera_intrinsic"]))
                pts={key:project(b,K,cal,ego) for key,b in p.items()}
                ink=ImageDraw.Draw(im)
                for method,c in (("B4","#4beaff"),("Combined","#53ff95"),("target","#ff935d"),("rival","#f693ff")):
                    v=pts.get(method)
                    if not v:
                        continue
                    for z,k in PAIRS:
                        if v[z] and v[k] and any(0<x<im.width and 0<y<im.height for x,y in (v[z],v[k])):
                            ink.line([tuple(v[z]),tuple(v[k])],fill=c,width=2)
                ink.rectangle((0,0,260,20),fill="black")
                ink.text((4,3),f"{ch}  {(ts-f['ts'])/1000:+.1f}ms",fill="white")
                panel.paste(im,((j%3)*440,(j//3)*256+25))
                group.append(dict(channel=ch,timestamp=ts,delta_ms=(ts-f["ts"])/1000,pixels=pts))
            panel.save(local/f"incident-{name}-F{i}.jpg",quality=84)
            status={}
            for tag,box in p.items():
                if tag in ("B0-multi","B4","Combined"):
                    s=score(tuples(box),tuples(gt))
                    status[tag]=dict(target_iou=s["iou"],strict=s["ok"],xyz=s["xyz"],yaw=s["yaw"],
                            rival_iou=score(tuples(box),tuples(other[0]))["iou"] if other else None)
            words[i]=dict(camera=group,comparison=status)
        packed[name]=words
    dump(ROOT/"results/identity-incident-views.json",packed)

if __name__=="__main__":
    path=ROOT/"results/full"
    perturb(path)
    incidents(path)
